"""Reference implementation of the core physics, using only the stdlib.

Mirrors core/src/trajectory.cpp and core/src/analyzer.cpp so the formulas can be
verified on machines without a C++ toolchain. Run: python scripts/check_physics.py
"""

import math

G = 9.80665
RHO = 1.21
MASS = 0.0577
RADIUS = 0.0335
AREA = math.pi * RADIUS * RADIUS
CD = 0.55
K_DRAG = RHO * CD * AREA / (2.0 * MASS)

COURT_HALF_LENGTH = 11.885
SINGLES_HALF_WIDTH = 4.115
DOUBLES_HALF_WIDTH = 5.485
SERVICE_LINE = 6.40
POST_Y = DOUBLES_HALF_WIDTH + 0.914


def derivative(s, omega, drag_k=K_DRAG):
    x, y, z, vx, vy, vz = s
    speed = math.sqrt(vx * vx + vy * vy + vz * vz)
    ax = -drag_k * speed * vx
    ay = -drag_k * speed * vy
    az = -G - drag_k * speed * vz
    if omega is not None:
        wx, wy, wz = omega
        ax += wy * vz - wz * vy
        ay += wz * vx - wx * vz
        az += wx * vy - wy * vx
    return (vx, vy, vz, ax, ay, az)


def rk4_step(s, dt, omega=None, drag_k=K_DRAG):
    k1 = derivative(s, omega, drag_k)
    s2 = tuple(s[i] + 0.5 * dt * k1[i] for i in range(6))
    k2 = derivative(s2, omega, drag_k)
    s3 = tuple(s[i] + 0.5 * dt * k2[i] for i in range(6))
    k3 = derivative(s3, omega, drag_k)
    s4 = tuple(s[i] + dt * k3[i] for i in range(6))
    k4 = derivative(s4, omega, drag_k)
    return tuple(
        s[i] + (dt / 6.0) * (k1[i] + 2 * k2[i] + 2 * k3[i] + k4[i])
        for i in range(6)
    )


def integrate(initial, duration=3.0, dt=0.001, drag_k=K_DRAG):
    samples = [(0.0, initial)]
    s = initial
    n = int(math.ceil(duration / dt))
    for i in range(1, n + 1):
        s = rk4_step(s, dt, drag_k=drag_k)
        samples.append((i * dt, s))
    return samples


def find_landing(samples):
    for i in range(1, len(samples)):
        t0, s0 = samples[i - 1]
        t1, s1 = samples[i]
        if s0[2] > RADIUS >= s1[2]:
            alpha = (s0[2] - RADIUS) / (s0[2] - s1[2])
            t = t0 + alpha * (t1 - t0)
            pos = tuple(s0[j] + alpha * (s1[j] - s0[j]) for j in range(3))
            vel = tuple(s0[j + 3] + alpha * (s1[j + 3] - s0[j + 3])
                        for j in range(3))
            return t, pos, vel
    return None


def classify_bounds(x, y, singles=True, target_sign=0):
    y_limit = SINGLES_HALF_WIDTH if singles else DOUBLES_HALF_WIDTH
    ax, ay = abs(x), abs(y)
    if target_sign:
        sx = x * target_sign
        inside = 0 <= sx <= SERVICE_LINE and ay <= y_limit
        if inside:
            dx, dy = min(sx, SERVICE_LINE - sx), y_limit - ay
        else:
            vx = -sx if sx < 0 else max(0.0, sx - SERVICE_LINE)
            vy = max(0.0, ay - y_limit)
            dist = min(v for v in (vx, vy) if v > 0) if (vx > 0 or vy > 0) else 0.0
            return ("uncertain" if dist <= 0.05 else "out"), dist
    else:
        inside = ax <= COURT_HALF_LENGTH and ay <= y_limit
        if inside:
            dx, dy = COURT_HALF_LENGTH - ax, y_limit - ay
        else:
            vx = max(0.0, ax - COURT_HALF_LENGTH)
            vy = max(0.0, ay - y_limit)
            dist = min(v for v in (vx, vy) if v > 0) if (vx > 0 or vy > 0) else 0.0
            return ("uncertain" if dist <= 0.05 else "out"), dist
    dist = min(dx, dy)
    if inside and dist > 0.15 and dx > 0.15:
        return "in", dist
    return "uncertain", dist


def main():
    failures = []

    def check(ok, name):
        print(("PASS: " if ok else "FAIL: ") + name)
        if not ok:
            failures.append(name)

    check(abs(K_DRAG - 0.0203) < 0.0002, "drag coefficient magnitude")
    check(abs(POST_Y - 6.399) < 1e-3, "net post outside doubles line")

    v = 50.0
    d = derivative((0, 0, 1, 0, 0, v), None)
    expected = -G - K_DRAG * v * v
    check(abs(d[5] - expected) < 1e-9, "drag magnitude at 180 km/h")
    check(-65.0 < expected < -55.0, "total deceleration ~6g incl. gravity")

    h0 = 1.5
    samples = integrate((0, 0, h0, 0, 0, 0), 0.6, 0.001, drag_k=0.0)
    landing = find_landing(samples)
    expected_t = math.sqrt(2.0 * (h0 - RADIUS) / G)
    check(landing is not None, "landing found")
    if landing:
        check(abs(landing[0] - expected_t) < 0.002, "RK4 vs analytic landing")

    serve = classify_bounds(3.0, 0.0, True, 1)
    serve_long = classify_bounds(7.0, 0.0, True, 1)
    check(serve[0] == "in", "serve inside service box")
    check(serve_long[0] == "out", "serve long is out")
    check(classify_bounds(10.0, 3.0, True, 0)[0] == "in",
          "singles groundstroke inside")
    check(classify_bounds(11.85, 3.0, True, 0)[0] == "uncertain",
          "near baseline uncertain")

    # 典型发球：从 2.8m 高度向前击出。
    serve_samples = integrate((-11.0, 0.0, 2.8, 30.0, 0.0, -2.0), 2.0)
    serve_landing = find_landing(serve_samples)
    if serve_landing:
        t, p, vel = serve_landing
        speed = math.sqrt(sum(c * c for c in vel)) * 3.6
        print("  sample serve: landing=({:.2f}, {:.2f}) t={:.3f}s "
              "pre-land={:.1f} km/h".format(p[0], p[1], t, speed))
        check(-11.0 < p[0] < 12.0, "serve trajectory lands on court")
    else:
        check(False, "serve trajectory lands on court")

    if failures:
        raise SystemExit("{} check(s) failed".format(len(failures)))
    print("\nAll checks passed")


if __name__ == "__main__":
    main()
