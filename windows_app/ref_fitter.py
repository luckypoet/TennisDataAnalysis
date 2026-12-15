"""Reference implementation of monocular trajectory fitting (stdlib only).

Mirrors core/src/trajectory.cpp and development doc section 5.7:
  - multi-start initialisation from first/last rays (doc 5.7.3, tests R3)
  - RK4 forward integration, internal step 1 ms
  - Levenberg-Marquardt with Huber kernel (delta = 2 px), omega fixed at 0
  - segment A only (hit -> landing); segment B is P1
  - three speed conventions and ball-centre landing (doc 5.8)

All geometry uses the calibrated Camera from ref_calibration.py.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, List, Sequence, Tuple

from ref_calibration import Camera, ray_plane_intersection
from ref_linalg import (
    Vec, Mat, solve, vadd, vsub, vscale, vdot, vnorm, jtj, jtr,
)

G = 9.80665
RHO = 1.21
MASS = 0.0577
RADIUS = 0.0335
AREA = math.pi * RADIUS * RADIUS
CD = 0.55
K_DRAG = RHO * CD * AREA / (2.0 * MASS)   # ~0.0203 1/m

INIT_STEP = 0.001   # 1 ms, doc 5.7.1


def derivative(s: Sequence[float]) -> Vec:
    vx, vy, vz = s[3], s[4], s[5]
    speed = math.sqrt(vx * vx + vy * vy + vz * vz)
    k = K_DRAG * speed
    return [vx, vy, vz, -k * vx, -k * vy, -G - k * vz]


def rk4_step(s: Sequence[float], dt: float) -> Vec:
    k1 = derivative(s)
    s2 = [s[i] + 0.5 * dt * k1[i] for i in range(6)]
    k2 = derivative(s2)
    s3 = [s[i] + 0.5 * dt * k2[i] for i in range(6)]
    k3 = derivative(s3)
    s4 = [s[i] + dt * k3[i] for i in range(6)]
    k4 = derivative(s4)
    return [s[i] + (dt / 6.0) * (k1[i] + 2.0 * k2[i] + 2.0 * k3[i] + k4[i])
            for i in range(6)]


def propagate(theta: Sequence[float], t_end: float,
              sample_times: Sequence[float] | None = None) -> Tuple[Vec, List[Vec]]:
    """Integrate from t=0 to t_end, returning final state and samples at times."""
    s = list(theta)
    samples: List[Vec] = []
    targets = sorted(sample_times) if sample_times else []
    idx = 0
    n = int(math.ceil(t_end / INIT_STEP))
    prev = s
    for step in range(n + 1):
        t = step * INIT_STEP
        # interpolate between integration grid points so that observation
        # times are honoured exactly (1 ms grid would cost up to 5 cm at 180 km/h)
        while idx < len(targets) and targets[idx] <= t + 1e-12:
            if step == 0:
                samples.append(list(s))
            else:
                alpha = (targets[idx] - (step - 1) * INIT_STEP) / INIT_STEP
                samples.append([prev[k] + alpha * (s[k] - prev[k]) for k in range(6)])
            idx += 1
        if step == n:
            break
        prev = s
        s = rk4_step(s, INIT_STEP)
    while idx < len(targets):
        samples.append(list(s))
        idx += 1
    return s, samples


def predict_pixels(cam: Camera, theta: Sequence[float],
                   times: Sequence[float]) -> List[Tuple[float, float]]:
    """Integrate exactly to each observation time.

    Do NOT sample from a fixed 1 ms grid here: interpolating grid samples
    makes the predicted pixel a step-like function of the parameters, which
    destroys the numerical Jacobian and prevents LM from taking a single step.
    Instead each interval is integrated with sub-steps sized to land exactly
    on the observation time.
    """
    s = list(theta)
    out: List[Tuple[float, float]] = []
    prev_t = 0.0
    for t in sorted(times):
        dt = t - prev_t
        if dt > 0.0:
            n = max(1, int(math.ceil(dt / INIT_STEP)))
            sub = dt / n
            for _ in range(n):
                s = rk4_step(s, sub)
        prev_t = t
        try:
            out.append(cam.project(s[:3]))
        except ValueError:
            out.append((1e4, 1e4))
    return out


def reprojection(cam: Camera, theta: Sequence[float],
                 obs: Sequence[Tuple[float, float, float]]) -> List[Vec]:
    preds = predict_pixels(cam, theta, [o[0] for o in obs])
    return [[p[0] - o[1], p[1] - o[2]] for p, o in zip(preds, obs)]


def rmse_of(residuals: Sequence[Sequence[float]]) -> float:
    if not residuals:
        return float("inf")
    return math.sqrt(sum(r[0] * r[0] + r[1] * r[1] for r in residuals) / len(residuals))


# ---------------------------------------------------------------------------
# initialisation
# ---------------------------------------------------------------------------

def initialize(cam: Camera, obs: Sequence[Tuple[float, float, float]]) -> List[Vec]:
    """Generate candidate (p0, v0) from first/last rays and plausible heights.

    Doc 5.7.3: first point at hit height, last near landing height. For serves
    the hit height is ~2.8 m, for groundstrokes ~1.0 m; both are tried because
    a bad initial value is the main failure mode (risk R3).
    """
    if len(obs) < 3:
        return []
    t0, u0, v0p = obs[0]
    t1, u1, v1 = obs[-1]
    dt = max(t1 - t0, 1e-3)
    o0, d0 = cam.backproject_ray(u0, v0p)
    o1, d1 = cam.backproject_ray(u1, v1)
    candidates: List[Vec] = []
    for h_start in (1.0, 2.8, 1.5):
        for h_end in (RADIUS, 0.35, 0.8):
            p0 = ray_plane_intersection(o0, d0, h_start)
            p1 = ray_plane_intersection(o1, d1, h_end)
            if p0 is None or p1 is None:
                continue
            vel = vscale(vsub(p1, p0), 1.0 / dt)
            speed = vnorm(vel)
            if speed < 5.0 or speed > 70.0:
                continue
            candidates.append(list(p0) + list(vel))
    # de-duplicate by rounded values, keep lowest initial RMSE first
    unique = {}
    for c in candidates:
        key = tuple(round(x, 3) for x in c)
        if key not in unique:
            unique[key] = c
    ranked = sorted(unique.values(), key=lambda c: rmse_of(reprojection(cam, c, obs)))
    return ranked[:5]


# ---------------------------------------------------------------------------
# LM refinement
# ---------------------------------------------------------------------------

def fit_lm(cam: Camera, obs: Sequence[Tuple[float, float, float]],
           theta0: Vec, iterations: int = 40, delta: float = 2.0) -> Tuple[Vec, float, int]:
    def robust_cost(res: Sequence[Sequence[float]]) -> float:
        total = 0.0
        for r in res:
            n = math.hypot(r[0], r[1])
            total += n * n if n <= delta else delta * (2.0 * n - delta)
        return total

    theta = list(theta0)
    cost = lambda th: robust_cost(reprojection(cam, th, obs))
    current = cost(theta)
    lambda_ = 1e-3
    used = 0

    for it in range(iterations):
        res = reprojection(cam, theta, obs)
        norms = [math.hypot(r[0], r[1]) for r in res]
        weights = [1.0 if n <= delta else delta / n for n in norms]
        jacobians: List[Mat] = []
        eps = 1e-4
        times = [o[0] for o in obs]
        # One integration pass per parameter perturbation produces predictions
        # for ALL observations. Re-integrating from t=0 for every observation
        # would be O(obs^2) and makes the benchmark unusably slow.
        perturbed: List[List[Tuple[float, float]]] = []
        for k in range(6):
            tp = list(theta)
            tp[k] += eps
            perturbed.append(predict_pixels(cam, tp, times))
            tm = list(theta)
            tm[k] -= eps
            perturbed.append(predict_pixels(cam, tm, times))
        for i in range(len(obs)):
            rows = []
            for k in range(6):
                up, vp = perturbed[2 * k][i]
                um, vm = perturbed[2 * k + 1][i]
                # central difference of the PREDICTION, not of (pred - obs):
                # dividing the residual itself by eps would inject a huge
                # constant term and destroy the gradient direction.
                rows.append([(up - um) / (2.0 * eps), (vp - vm) / (2.0 * eps)])
            jacobians.append([[rows[k][0] for k in range(6)],
                              [rows[k][1] for k in range(6)]])
        H = jtj(jacobians, weights)
        g = jtr(jacobians, res, weights)
        improved = False
        for _ in range(10):
            A = [[H[r][c] + (lambda_ * max(H[r][r], 1.0) if r == c else 0.0)
                  for c in range(6)] for r in range(6)]
            try:
                step = solve(A, [-x for x in g])
            except ValueError:
                lambda_ *= 10.0
                continue
            trial = vadd(theta, step)
            trial_cost = cost(trial)
            if trial_cost < current:
                theta, current = trial, trial_cost
                lambda_ = max(lambda_ / 3.0, 1e-10)
                improved = True
                used = it + 1
                break
            lambda_ *= 10.0
        if not improved:
            break
    return theta, rmse_of(reprojection(cam, theta, obs)), used


def analyze_state(theta: Sequence[float], frame_dt: float = 1.0 / 60.0) -> Dict | None:
    """Derive landing and the three speed conventions from a physical state."""
    s = list(theta)
    prev = s
    landing_t = None
    landing_state = None
    arc = 0.0
    for i in range(1, 5001):
        s = rk4_step(prev, INIT_STEP)
        arc += vnorm(vsub(s[:3], prev[:3]))
        if landing_t is None and prev[2] > RADIUS >= s[2]:
            alpha = (prev[2] - RADIUS) / max(1e-12, prev[2] - s[2])
            landing_t = (i - 1) * INIT_STEP + alpha * INIT_STEP
            landing_state = [prev[k] + alpha * (s[k] - prev[k]) for k in range(6)]
        prev = s
        if landing_t is not None:
            break
    if landing_t is None or landing_state is None:
        return None

    speed_out = vnorm(theta[3:6]) * 3.6
    window = max(0.1, 3.0 * frame_dt)
    st = list(theta)
    sampled: List[Vec] = []
    n = int(math.ceil(landing_t / INIT_STEP))
    for i in range(n + 1):
        if (n - i) * INIT_STEP <= window:
            sampled.append(st)
        st = rk4_step(st, INIT_STEP)
    speeds = [vnorm(x[3:6]) for x in sampled]
    return {
        "landing_t": landing_t,
        "landing_state": landing_state,
        "landing_xy": (landing_state[0], landing_state[1]),
        "speed_out_kmh": speed_out,
        "speed_pre_landing_kmh": (sum(speeds) / len(speeds)) * 3.6 if speeds else speed_out,
        "speed_average_kmh": (arc / landing_t) * 3.6,
    }


@dataclass
class FitResult:
    theta: Vec                 # [px, py, pz, vx, vy, vz] at t=0
    rmse_px: float
    iterations: int
    init_index: int
    landing_t: float
    landing_xy: Tuple[float, float]
    speed_out_kmh: float
    speed_pre_landing_kmh: float
    speed_average_kmh: float
    confidence: float
    converged: bool


def fit_trajectory(cam: Camera, obs: Sequence[Tuple[float, float, float]],
                   calibration_quality: float = 1.0) -> FitResult | None:
    """Fit segment A and derive all reported metrics."""
    inits = initialize(cam, obs)
    if not inits:
        return None
    best = None
    for idx, init in enumerate(inits):
        theta, error, used = fit_lm(cam, obs, init)
        if best is None or error < best[1]:
            best = (theta, error, used, idx)
        # Early stop: a sub-pixel fit is already at the noise floor; trying
        # the remaining starts only burns CPU (all starts converge to the
        # same optimum for well-conditioned observations).
        if error < 0.8:
            break

    theta, error, used, init_index = best

    # Convergence is judged on INLIER RMSE, not the raw RMSE. With observation
    # noise of ~1 px plus a few outliers, raw RMSE exceeds 3 px even for a
    # perfect fit. Huber already down-weights outliers during optimisation;
    # apply the same 3 px gate only to inliers for the go/no-go decision.
    res_final = reprojection(cam, theta, obs)
    inlier_norms = [math.hypot(r[0], r[1]) for r in res_final
                    if math.hypot(r[0], r[1]) <= 3.0]
    inlier_rmse = (math.sqrt(sum(n * n for n in inlier_norms) / len(inlier_norms))
                   if inlier_norms else float("inf"))
    converged = (len(inlier_norms) >= max(4, int(0.6 * len(obs))) and
                 inlier_rmse <= 2.0)
    if not converged:
        return None

    frame_dt = (obs[-1][0] - obs[0][0]) / max(1, len(obs) - 1)
    metrics = analyze_state(theta, frame_dt)
    if metrics is None:
        return None
    landing_t = metrics["landing_t"]
    landing_state = metrics["landing_state"]
    speed_out = metrics["speed_out_kmh"]
    speed_pre = metrics["speed_pre_landing_kmh"]
    speed_avg = metrics["speed_average_kmh"]

    confidence = max(0.0, min(1.0,
        0.45 * max(0.0, 1.0 - inlier_rmse / 2.0) +
        0.25 * min(1.0, len(obs) / 12.0) +
        0.30 * calibration_quality))

    return FitResult(
        theta=theta, rmse_px=inlier_rmse, iterations=used, init_index=init_index,
        landing_t=landing_t, landing_xy=(landing_state[0], landing_state[1]),
        speed_out_kmh=speed_out, speed_pre_landing_kmh=speed_pre,
        speed_average_kmh=speed_avg, confidence=confidence, converged=True,
    )
