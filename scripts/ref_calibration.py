"""Reference implementation of camera calibration (stdlib only).

Mirrors core/src/geometry.cpp and development doc section 5.3:
  1. DLT homography from ground-plane key points -> initial R, C
  2. RANSAC rejects key points with reprojection residual > 3 px
  3. Levenberg-Marquardt refines extrinsic params (axis-angle + camera centre)
     with a Huber kernel (delta = 2 px); intrinsics stay fixed
  4. quality score per doc 5.3

World convention (doc section 3): X along court length (+ toward far baseline),
Y across the court, Z up. Origin = net centre on the ground.
Camera convention: X_c = R (X_w - C), rows of R are camera x/y/z axes in
world coordinates; camera y axis points DOWN so that image v grows downward.
"""

from __future__ import annotations

import math
import random
from typing import Dict, List, Sequence, Tuple

from ref_linalg import (
    Vec, Mat, identity, inv, mat_vec, mat_mat, mat_add, mat_scalar,
    vadd, vsub, vscale, vdot, vcross, vnorm, vnormalize,
    solve, least_squares, outer, jtj, jtr,
    rotation_from_axis_angle, axis_angle_from_rotation, reorthonormalize,
)

# ---------------------------------------------------------------------------
# court key points (doc section 3.2)
# ---------------------------------------------------------------------------

COURT_HALF_LENGTH = 11.885
SINGLES_HALF_WIDTH = 4.115
DOUBLES_HALF_WIDTH = 5.485
SERVICE_LINE = 6.40
POST_Y = DOUBLES_HALF_WIDTH + 0.914   # 6.399
POST_Z = 1.07
NET_CENTRE_Z = 0.914

L = COURT_HALF_LENGTH
DS = DOUBLES_HALF_WIDTH
SS = SINGLES_HALF_WIDTH
SL = SERVICE_LINE

KEYPOINTS: Dict[int, Tuple[str, Vec]] = {}
_idx = 0
# K0-K3 doubles corners
for x in (-L, L):
    for y in (-DS, DS):
        KEYPOINTS[_idx] = ("doubles_corner", [x, y, 0.0]); _idx += 1
# K4-K7 singles corners
for x in (-L, L):
    for y in (-SS, SS):
        KEYPOINTS[_idx] = ("singles_corner", [x, y, 0.0]); _idx += 1
# K8-K11 service line x singles sideline
for x in (-SL, SL):
    for y in (-SS, SS):
        KEYPOINTS[_idx] = ("service_singles", [x, y, 0.0]); _idx += 1
# K12-K15 service line x doubles sideline
for x in (-SL, SL):
    for y in (-DS, DS):
        KEYPOINTS[_idx] = ("service_doubles", [x, y, 0.0]); _idx += 1
# K16, K17 centre service line
for x in (-SL, SL):
    KEYPOINTS[_idx] = ("centre_service", [x, 0.0, 0.0]); _idx += 1
# K18, K19 net post tops
for y in (-POST_Y, POST_Y):
    KEYPOINTS[_idx] = ("net_post_top", [0.0, y, POST_Z]); _idx += 1
# K20 net centre top
KEYPOINTS[_idx] = ("net_centre_top", [0.0, 0.0, NET_CENTRE_Z])

GROUND_IDS = tuple(i for i in range(18))   # K0-K17 are on z=0


# ---------------------------------------------------------------------------
# camera model
# ---------------------------------------------------------------------------

class Intrinsics:
    def __init__(self, fx: float, fy: float, cx: float, cy: float,
                 k1: float = 0.0, k2: float = 0.0,
                 p1: float = 0.0, p2: float = 0.0):
        self.fx, self.fy, self.cx, self.cy = fx, fy, cx, cy
        self.k1, self.k2, self.p1, self.p2 = k1, k2, p1, p2

    @property
    def K(self) -> Mat:
        return [[self.fx, 0.0, self.cx],
                [0.0, self.fy, self.cy],
                [0.0, 0.0, 1.0]]

    def distort(self, xn: float, yn: float) -> Tuple[float, float]:
        r2 = xn * xn + yn * yn
        r4 = r2 * r2
        radial = 1.0 + self.k1 * r2 + self.k2 * r4
        xd = xn * radial + 2.0 * self.p1 * xn * yn + self.p2 * (r2 + 2.0 * xn * xn)
        yd = yn * radial + self.p1 * (r2 + 2.0 * yn * yn) + 2.0 * self.p2 * xn * yn
        return xd, yd

    def undistort(self, xd: float, yd: float, iterations: int = 12) -> Tuple[float, float]:
        """Invert Brown-Conrady by fixed-point iteration (accurate to <1e-9)."""
        xn, yn = xd, yd
        for _ in range(iterations):
            r2 = xn * xn + yn * yn
            radial = 1.0 + self.k1 * r2 + self.k2 * r2 * r2
            dx = 2.0 * self.p1 * xn * yn + self.p2 * (r2 + 2.0 * xn * xn)
            dy = self.p1 * (r2 + 2.0 * yn * yn) + 2.0 * self.p2 * xn * yn
            xn_new = (xd - dx) / radial
            yn_new = (yd - dy) / radial
            if abs(xn_new - xn) < 1e-12 and abs(yn_new - yn) < 1e-12:
                return xn_new, yn_new
            xn, yn = xn_new, yn_new
        return xn, yn

    def pixel_to_normalized(self, u: float, v: float) -> Tuple[float, float]:
        return self.undistort((u - self.cx) / self.fx, (v - self.cy) / self.fy)


class Camera:
    def __init__(self, R: Mat, C: Vec, intr: Intrinsics):
        self.R = R
        self.C = C
        self.intr = intr

    @classmethod
    def look_at(cls, C: Vec, target: Vec, intr: Intrinsics) -> "Camera":
        """Build camera axes: x=right, y=down, z=forward (world vectors as rows)."""
        forward = vnormalize(vsub(target, C))
        right = vnormalize(vcross(forward, [0.0, 0.0, 1.0]))
        down = vcross(forward, right)
        R = [right, down, forward]
        return cls(R, list(C), intr)

    def world_to_camera(self, Xw: Sequence[float]) -> Vec:
        d = vsub(Xw, self.C)
        return [vdot(row, d) for row in self.R]

    def project(self, Xw: Sequence[float]) -> Tuple[float, float]:
        Xc = self.world_to_camera(Xw)
        if Xc[2] <= 1e-6:
            raise ValueError("point behind camera")
        xn, yn = Xc[0] / Xc[2], Xc[1] / Xc[2]
        xd, yd = self.intr.distort(xn, yn)
        return self.intr.fx * xd + self.intr.cx, self.intr.fy * yd + self.intr.cy

    def backproject_ray(self, u: float, v: float) -> Tuple[Vec, Vec]:
        """Return (origin, unit direction) of the world ray through a pixel."""
        xn, yn = self.intr.pixel_to_normalized(u, v)
        d_cam = [xn, yn, 1.0]
        d_world = [
            self.R[0][0] * d_cam[0] + self.R[1][0] * d_cam[1] + self.R[2][0] * d_cam[2],
            self.R[0][1] * d_cam[0] + self.R[1][1] * d_cam[1] + self.R[2][1] * d_cam[2],
            self.R[0][2] * d_cam[0] + self.R[1][2] * d_cam[1] + self.R[2][2] * d_cam[2],
        ]
        return list(self.C), vnormalize(d_world)

    def params(self) -> Vec:
        return axis_angle_from_rotation(self.R) + list(self.C)

    @classmethod
    def from_params(cls, theta: Vec, intr: Intrinsics) -> "Camera":
        return cls(rotation_from_axis_angle(theta[:3]), list(theta[3:6]), intr)


def ray_plane_intersection(origin: Sequence[float], direction: Sequence[float],
                           z_plane: float) -> Vec | None:
    if abs(direction[2]) < 1e-9:
        return None
    t = (z_plane - origin[2]) / direction[2]
    if t <= 0.0:
        return None
    return vadd(origin, vscale(direction, t))


# ---------------------------------------------------------------------------
# DLT homography (ground plane z = 0)
# ---------------------------------------------------------------------------

def _normalization(pts: Sequence[Sequence[float]]) -> Tuple[Mat, float, Vec]:
    """Return transform T such that T @ [u,v,1] normalises points."""
    n = len(pts)
    c = [sum(p[i] for p in pts) / n for i in range(2)]
    mean_dist = sum(math.hypot(p[0] - c[0], p[1] - c[1]) for p in pts) / n
    s = math.sqrt(2.0) / mean_dist if mean_dist > 1e-9 else 1.0
    T = [[s, 0.0, -s * c[0]], [0.0, s, -s * c[1]], [0.0, 0.0, 1.0]]
    return T, s, c


def solve_homography(world_xy: Sequence[Sequence[float]],
                     image_uv: Sequence[Sequence[float]]) -> Mat | None:
    """Normalised DLT with h33 = 1. Needs >= 4 non-collinear ground points."""
    if len(world_xy) < 4:
        return None
    Tw, _, _ = _normalization(world_xy)
    Ti, _, _ = _normalization(image_uv)
    wn = [mat_vec(Tw, [p[0], p[1], 1.0]) for p in world_xy]
    un = [mat_vec(Ti, [p[0], p[1], 1.0]) for p in image_uv]

    rows: List[List[float]] = []
    rhs: List[float] = []
    for (X, Y, W), (u, v, _q) in zip(wn, un):
        rows.append([X, Y, W, 0.0, 0.0, 0.0, -u * X, -u * Y])
        rhs.append(u * W)
        rows.append([0.0, 0.0, 0.0, X, Y, W, -v * X, -v * Y])
        rhs.append(v * W)
    try:
        h = least_squares(rows, rhs)
    except ValueError:
        return None
    Hn = [[h[0], h[1], h[2]], [h[3], h[4], h[5]], [h[6], h[7], 1.0]]
    H = mat_mat(mat_mat(inv(Ti), Hn), Tw)
    scale = H[2][2]
    if abs(scale) < 1e-12:
        return None
    return [[x / scale for x in row] for row in H]


def decompose_homography(H: Mat, intr: Intrinsics) -> Tuple[Mat, Vec] | None:
    """K known -> recover R and C from the ground-plane homography."""
    Kinv = inv(intr.K)
    h1 = mat_vec(Kinv, [H[0][0], H[1][0], H[2][0]])
    h2 = mat_vec(Kinv, [H[0][1], H[1][1], H[2][1]])
    h3 = mat_vec(Kinv, [H[0][2], H[1][2], H[2][2]])
    lambda_ = 1.0 / vnorm(h1)
    r1 = vscale(h1, lambda_)
    r2 = vscale(h2, lambda_)
    t = vscale(h3, lambda_)
    r3 = vcross(r1, r2)
    # Degenerate 4-point samples (near-collinear) can make r1 and r2
    # parallel. RANSAC must skip these rather than crash the whole run.
    if vnorm(r3) < 1e-6:
        return None
    R = reorthonormalize([[r1[0], r2[0], r3[0]],
                          [r1[1], r2[1], r3[1]],
                          [r1[2], r2[2], r3[2]]])
    # t = -R C  =>  C = -R^T t
    C = [-sum(R[j][i] * t[j] for j in range(3)) for i in range(3)]
    if not (0.0 < C[2] < 10.0):
        return None
    return R, C


# ---------------------------------------------------------------------------
# robust optimisation
# ---------------------------------------------------------------------------

def reprojection_residuals(cam: Camera, points: Sequence[Vec],
                           observed: Sequence[Sequence[float]]) -> List[Vec]:
    out = []
    for Xw, (u, v) in zip(points, observed):
        try:
            pu, pv = cam.project(Xw)
        except ValueError:
            out.append([1e4, 1e4])
            continue
        out.append([pu - u, pv - v])
    return out


def huber_weight(norm: float, delta: float) -> float:
    if norm <= delta:
        return 1.0
    return delta / norm


def refine_extrinsics(intr: Intrinsics, points: Sequence[Vec],
                      observed: Sequence[Sequence[float]],
                      initial: Camera, iterations: int = 35,
                      delta: float = 2.0, verbose: bool = False) -> Camera:
    """LM refinement of (axis-angle, C) with Huber loss."""
    cam = initial
    theta = cam.params()

    def robust_cost(c: Camera) -> float:
        total = 0.0
        for r in reprojection_residuals(c, points, observed):
            n = math.hypot(r[0], r[1])
            total += n * n if n <= delta else delta * (2.0 * n - delta)
        return total

    cost = robust_cost
    current_cost = cost(cam)
    lambda_ = 1e-3

    for it in range(iterations):
        base = reprojection_residuals(cam, points, observed)
        norms = [math.hypot(r[0], r[1]) for r in base]
        weights = [huber_weight(n, delta) for n in norms]
        jac: List[Mat] = []
        eps = 1e-6
        for k in range(6):
            row: List[Vec] = []
            for i, obs in enumerate(observed):
                tp = list(theta)
                tp[k] += eps
                cp = Camera.from_params(tp, intr)
                tm = list(theta)
                tm[k] -= eps
                cm = Camera.from_params(tm, intr)
                try:
                    up, vp = cp.project(points[i])
                    um, vm = cm.project(points[i])
                except ValueError:
                    up, vp, um, vm = 1e4, 1e4, 1e4, 1e4
                row.append([(up - um) / (2.0 * eps), (vp - vm) / (2.0 * eps)])
            jac.append(row)
        # jac[k][i] holds derivative w.r.t theta[k] for observation i.
        # Convert to jacobians[i][k] (2 rows x 6 cols).
        jacobians = [
            [[jac[k][i][0] for k in range(6)],
             [jac[k][i][1] for k in range(6)]]
            for i in range(len(observed))
        ]
        H = jtj(jacobians, weights)
        g = jtr(jacobians, base, weights)
        improved = False
        for _ in range(12):
            A = [[H[r][c] + (lambda_ * H[r][r] if r == c and H[r][r] > 0 else
                             lambda_ if r == c else 0.0)
                  for c in range(6)] for r in range(6)]
            try:
                step = solve(A, [-x for x in g])
            except ValueError:
                lambda_ *= 10.0
                continue
            trial = Camera.from_params(vadd(theta, step), intr)
            trial_cost = cost(trial)
            if trial_cost < current_cost:
                cam, theta, current_cost = trial, vadd(theta, step), trial_cost
                lambda_ = max(lambda_ / 3.0, 1e-9)
                improved = True
                break
            lambda_ *= 10.0
        if verbose and it % 10 == 0:
            print("  LM iter {:2d} cost={:.3f} lambda={:.1e}".format(
                it, current_cost, lambda_))
        if not improved or lambda_ > 1e12:
            break
    return cam


def calibrate(intr: Intrinsics, detected: Dict[int, Tuple[float, float, float]],
              seed: int = 0, verbose: bool = False) -> Tuple[Camera | None, Dict]:
    """Full pipeline: RANSAC + LM. `detected` maps key point id to (u,v,conf)."""
    rng = random.Random(seed)
    usable = [k for k in detected if detected[k][2] > 0.5]
    ground = [k for k in usable if k in GROUND_IDS]
    if len(ground) < 4:
        return None, {"reason": "insufficient ground points", "n_ground": len(ground)}

    best_inliers: List[int] = []
    best_cam: Camera | None = None
    for _ in range(120):
        sample = rng.sample(ground, 4)
        # reject near-collinear quadruples
        p = [detected[k] for k in sample]
        area = abs((p[2][0] - p[0][0]) * (p[1][1] - p[0][1]) -
                   (p[1][0] - p[0][0]) * (p[2][1] - p[0][1]))
        if area < 200.0:
            continue
        try:
            H = solve_homography(
                [[KEYPOINTS[k][1][0], KEYPOINTS[k][1][1]] for k in sample],
                [[q[0], q[1]] for q in p])
            if H is None:
                continue
            dec = decompose_homography(H, intr)
        except (ValueError, ZeroDivisionError):
            # degenerate sample: normal equations singular, skip it
            continue
        if dec is None:
            continue
        R, C = dec
        cand = Camera(R, C, intr)
        inliers = []
        for k in usable:
            try:
                u, v = cand.project(KEYPOINTS[k][1])
            except ValueError:
                continue
            if math.hypot(u - detected[k][0], v - detected[k][1]) <= 3.0:
                inliers.append(k)
        if len(inliers) > len(best_inliers):
            best_inliers, best_cam = inliers, cand

    if best_cam is None or len(best_inliers) < 6:
        return None, {"reason": "RANSAC failed", "n_inliers": len(best_inliers)}

    # Re-estimate H using all inlier ground points, then refine with all points.
    try:
        H = solve_homography(
            [[KEYPOINTS[k][1][0], KEYPOINTS[k][1][1]] for k in best_inliers if k in GROUND_IDS],
            [[detected[k][0], detected[k][1]] for k in best_inliers if k in GROUND_IDS])
        if H is not None:
            dec = decompose_homography(H, intr)
            if dec is not None:
                best_cam = Camera(dec[0], dec[1], intr)
    except (ValueError, ZeroDivisionError):
        pass  # keep the RANSAC winner if re-estimation is degenerate

    pts = [KEYPOINTS[k][1] for k in best_inliers]
    obs = [[detected[k][0], detected[k][1]] for k in best_inliers]
    refined = refine_extrinsics(intr, pts, obs, best_cam, verbose=verbose)

    residuals = reprojection_residuals(refined, pts, obs)
    rmse = math.sqrt(sum(r[0] * r[0] + r[1] * r[1] for r in residuals) / len(residuals))
    height = refined.C[2]
    height_score = max(0.0, 1.0 - max(0.0, 1.2 - height) / 0.9 - max(0.0, height - 2.5) / 1.5)
    # camera optical axis is row 2 of R; tilt downward is negative z component
    tilt_deg = math.degrees(math.asin(max(-1.0, min(1.0, refined.R[2][2]))))
    tilt_score = max(0.0, 1.0 - max(0.0, -2.0 - tilt_deg) / 18.0 -
                     max(0.0, tilt_deg + 20.0) / 20.0)
    quality = max(0.0, min(1.0,
                           0.40 * max(0.0, 1.0 - rmse / 3.0) +
                           0.30 * min(1.0, len(best_inliers) / 12.0) +
                           0.15 * height_score + 0.15 * tilt_score))
    info = {
        "n_inliers": len(best_inliers),
        "reproj_rmse_px": rmse,
        "quality": quality,
        "camera_height_m": height,
        "tilt_deg": tilt_deg,
    }
    return refined, info
