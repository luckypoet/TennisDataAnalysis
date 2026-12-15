"""Minimal numerical linear algebra on Python lists (stdlib only).

The build machine has no numpy/scipy. These helpers are sufficient for the
small dense systems in calibration (<= 9x9) and trajectory fitting (6x6).
Mirrors the operations that will be performed by Eigen in C++.

Conventions:
  - vectors are 1-D lists of float
  - matrices are 2-D lists (list of rows), row-major

All solvers use partial pivoting. `solve_spd` exploits symmetry only in that
the input is expected to be positive definite; it still uses pivoted gaussian
elimination for robustness.
"""

from __future__ import annotations

import math
from typing import List, Sequence

Vec = List[float]
Mat = List[List[float]]


# ---------------------------------------------------------------------------
# vector helpers
# ---------------------------------------------------------------------------

def vadd(a: Sequence[float], b: Sequence[float]) -> Vec:
    return [x + y for x, y in zip(a, b)]


def vsub(a: Sequence[float], b: Sequence[float]) -> Vec:
    return [x - y for x, y in zip(a, b)]


def vscale(a: Sequence[float], s: float) -> Vec:
    return [s * x for x in a]


def vdot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(x * y for x, y in zip(a, b))


def vcross(a: Sequence[float], b: Sequence[float]) -> Vec:
    return [
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    ]


def vnorm(a: Sequence[float]) -> float:
    return math.sqrt(vdot(a, a))


def vnormalize(a: Sequence[float]) -> Vec:
    n = vnorm(a)
    if n < 1e-15:
        raise ValueError("cannot normalize zero vector")
    return [x / n for x in a]


# ---------------------------------------------------------------------------
# matrix helpers
# ---------------------------------------------------------------------------

def mat_from_rows(rows: Sequence[Sequence[float]]) -> Mat:
    return [list(r) for r in rows]


def identity(n: int) -> Mat:
    return [[1.0 if i == j else 0.0 for j in range(n)] for i in range(n)]


def transpose(a: Mat) -> Mat:
    return [list(col) for col in zip(*a)]


def mat_vec(a: Mat, x: Sequence[float]) -> Vec:
    return [vdot(row, x) for row in a]


def mat_mat(a: Mat, b: Mat) -> Mat:
    bt = transpose(b)
    return [[vdot(row, col) for col in bt] for row in a]


def mat_add(a: Mat, b: Mat) -> Mat:
    return [[x + y for x, y in zip(ra, rb)] for ra, rb in zip(a, b)]


def mat_scalar(a: Mat, s: float) -> Mat:
    return [[s * x for x in row] for row in a]


def solve(a: Mat, b: Sequence[float]) -> Vec:
    """Solve A x = b by gaussian elimination with partial pivoting."""
    n = len(a)
    if n == 0:
        return []
    aug = [list(row) + [float(rhs)] for row, rhs in zip(a, b)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-14:
            raise ValueError("singular matrix in solve")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        piv = aug[col][col]
        for r in range(col + 1, n):
            factor = aug[r][col] / piv
            if factor == 0.0:
                continue
            for c in range(col, n + 1):
                aug[r][c] -= factor * aug[col][c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        s = aug[r][n] - sum(aug[r][c] * x[c] for c in range(r + 1, n))
        x[r] = s / aug[r][r]
    return x


def solve_many(a: Mat, rhs_cols: Mat) -> Mat:
    """Solve A X = B where B contains one right-hand side per column."""
    n = len(a)
    m = len(rhs_cols[0]) if rhs_cols else 0
    aug = [list(row) + list(rhs) for row, rhs in zip(a, rhs_cols)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(aug[r][col]))
        if abs(aug[pivot][col]) < 1e-14:
            raise ValueError("singular matrix in solve_many")
        aug[col], aug[pivot] = aug[pivot], aug[col]
        piv = aug[col][col]
        for r in range(col + 1, n):
            factor = aug[r][col] / piv
            if factor == 0.0:
                continue
            for c in range(col, n + m):
                aug[r][c] -= factor * aug[col][c]
    out = [[0.0] * m for _ in range(n)]
    for r in range(n - 1, -1, -1):
        for c in range(m):
            s = aug[r][n + c] - sum(aug[r][k] * out[k][c] for k in range(r + 1, n))
            out[r][c] = s / aug[r][r]
    return out


def inv(a: Mat) -> Mat:
    n = len(a)
    return solve_many(a, identity(n))


def least_squares(a: Mat, b: Sequence[float]) -> Vec:
    """Solve min ||A x - b||^2 via the normal equations."""
    at = transpose(a)
    return solve(mat_mat(at, a), mat_vec(at, b))


def outer(a: Sequence[float], b: Sequence[float]) -> Mat:
    return [[x * y for y in b] for x in a]


def jtj(jacobians: Sequence[Mat], weights: Sequence[float] | None = None) -> Mat:
    """Accumulate sum_i w_i J_i^T J_i."""
    if not jacobians:
        return [[0.0]]
    n = len(jacobians[0][0])
    out = [[0.0] * n for _ in range(n)]
    for idx, j in enumerate(jacobians):
        w = 1.0 if weights is None else weights[idx]
        if w == 0.0:
            continue
        jt = transpose(j)
        jj = mat_mat(jt, j)
        for r in range(n):
            for c in range(n):
                out[r][c] += w * jj[r][c]
    return out


def jtr(jacobians: Sequence[Mat], residuals: Sequence[Sequence[float]],
        weights: Sequence[float] | None = None) -> Vec:
    """Accumulate sum_i w_i J_i^T r_i."""
    n = len(jacobians[0][0])
    out = [0.0] * n
    for idx, (j, r) in enumerate(zip(jacobians, residuals)):
        w = 1.0 if weights is None else weights[idx]
        if w == 0.0:
            continue
        jt = transpose(j)
        contrib = mat_vec(jt, r)
        for k in range(n):
            out[k] += w * contrib[k]
    return out


def rotation_from_axis_angle(w: Sequence[float]) -> Mat:
    """Rodrigues formula: axis-angle -> 3x3 rotation matrix."""
    theta = vnorm(w)
    if theta < 1e-12:
        return identity(3)
    axis = vnormalize(w)
    kx, ky, kz = axis
    k = [[0.0, -kz, ky], [kz, 0.0, -kx], [-ky, kx, 0.0]]
    k2 = mat_mat(k, k)
    c, s = math.cos(theta), math.sin(theta)
    # Rodrigues: R = I + sin(theta)*K + (1-cos(theta))*K^2.
    # The first term is I, NOT cos(theta)*I -- using c*I makes trace(R)
    # equal 5c-2 instead of 1+2c and breaks axis-angle round trips.
    r = identity(3)
    for i in range(3):
        for j in range(3):
            r[i][j] = r[i][j] + s * k[i][j] + (1.0 - c) * k2[i][j]
    return r


def axis_angle_from_rotation(r: Mat) -> Vec:
    """Inverse Rodrigues; handles the near-identity case."""
    cos_theta = (r[0][0] + r[1][1] + r[2][2] - 1.0) / 2.0
    cos_theta = max(-1.0, min(1.0, cos_theta))
    theta = math.acos(cos_theta)
    if theta < 1e-8:
        # small angle: r - r^T ~= 2 theta [w]_x
        return [
            (r[2][1] - r[1][2]) / 2.0,
            (r[0][2] - r[2][0]) / 2.0,
            (r[1][0] - r[0][1]) / 2.0,
        ]
    sin_theta = math.sin(theta)
    if abs(sin_theta) < 1e-10:
        # theta ~ pi: recover axis from diagonal terms
        axis = [
            math.sqrt(max(0.0, (r[0][0] + 1.0) / 2.0)),
            math.sqrt(max(0.0, (r[1][1] + 1.0) / 2.0)),
            math.sqrt(max(0.0, (r[2][2] + 1.0) / 2.0)),
        ]
        if axis[0] >= axis[1] and axis[0] >= axis[2]:
            axis = [axis[0], (r[0][1] + r[1][0]) / (2 * axis[0]),
                    (r[0][2] + r[2][0]) / (2 * axis[0])]
        elif axis[1] >= axis[2]:
            axis = [(r[0][1] + r[1][0]) / (2 * axis[1]), axis[1],
                    (r[1][2] + r[2][1]) / (2 * axis[1])]
        else:
            axis = [(r[0][2] + r[2][0]) / (2 * axis[2]),
                    (r[1][2] + r[2][1]) / (2 * axis[2]), axis[2]]
        return vscale(vnormalize(axis), theta)
    axis = [
        (r[2][1] - r[1][2]) / (2.0 * sin_theta),
        (r[0][2] - r[2][0]) / (2.0 * sin_theta),
        (r[1][0] - r[0][1]) / (2.0 * sin_theta),
    ]
    return vscale(axis, theta)


def reorthonormalize(r: Mat) -> Mat:
    """Project a noisy rotation matrix back onto SO(3) via Gram-Schmidt."""
    r1 = vnormalize([r[0][0], r[1][0], r[2][0]])
    r2_raw = [r[0][1], r[1][1], r[2][1]]
    proj = vdot(r2_raw, r1)
    r2 = vnormalize([r2_raw[i] - proj * r1[i] for i in range(3)])
    r3 = vcross(r1, r2)
    return [[r1[0], r2[0], r3[0]],
            [r1[1], r2[1], r3[1]],
            [r1[2], r2[2], r3[2]]]
