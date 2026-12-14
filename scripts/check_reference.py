"""Self-check for the pure-stdlib reference implementation.

Run: python scripts/check_reference.py

Guards against the bugs found during M0 validation (see dev doc appendix D):
Rodrigues round-trip, LM Jacobian correctness, camera projection round-trip,
landing solve, and a full synthetic calibration->fitting smoke test.
"""

import math
import random

from ref_linalg import (
    rotation_from_axis_angle, axis_angle_from_rotation, reorthonormalize,
)
from ref_calibration import (
    Intrinsics, Camera, KEYPOINTS, POST_Y, calibrate, reprojection_residuals,
)
from ref_fitter import (
    K_DRAG, RADIUS, derivative, rk4_step, propagate, analyze_state,
    fit_trajectory, predict_pixels,
)
from ref_linalg import vsub, vnorm

INTR = Intrinsics(1400.0, 1400.0, 960.0, 540.0,
                  k1=-0.020, k2=0.004, p1=0.0002, p2=-0.0001)


def main():
    failures = []

    def check(ok, name):
        print(("PASS: " if ok else "FAIL: ") + name)
        if not ok:
            failures.append(name)

    # D.1 bug #1: Rodrigues round-trip must be exact
    rng = random.Random(1)
    worst = 0.0
    for _ in range(200):
        w = [rng.uniform(-3, 3) for _ in range(3)]
        R = rotation_from_axis_angle(w)
        R2 = rotation_from_axis_angle(axis_angle_from_rotation(R))
        worst = max(worst, max(abs(R[i][j] - R2[i][j])
                               for i in range(3) for j in range(3)))
    check(worst < 1e-9, "Rodrigues axis-angle round-trip (bug #1)")
    check(abs(POST_Y - 6.399) < 1e-3, "net post outside doubles line")

    # physics sanity: drag ~5g at 180 km/h, plus gravity ~6g total
    check(abs(K_DRAG - 0.0203) < 2e-4, "drag coefficient magnitude")
    d = derivative((0, 0, 1, 0, 0, 50.0))
    check(d[5] < -55.0, "total deceleration ~6g incl. gravity")

    # D.1 bug #4: prediction must honour exact observation times.
    # Compare a state integrated in one shot to the prediction at that time.
    cam = Camera.look_at((-15.0, 0.0, 1.8), (0.0, 0.0, 0.9), INTR)
    theta = [-11.2, 0.0, 2.8, 47.0, 0.0, -5.0]
    t = 0.137  # deliberately off the 1 ms grid
    pred = predict_pixels(cam, theta, [t])[0]
    _, states = propagate(theta, t, [t])
    exact = cam.project(states[0][:3])
    check(abs(pred[0] - exact[0]) < 1e-6 and abs(pred[1] - exact[1]) < 1e-6,
          "exact-time prediction (bug #4)")

    # camera projection / ray round-trip: pixel -> ray -> plane -> pixel
    Xw = [5.0, -2.0, 0.0]
    u, v = cam.project(Xw)
    o, dr = cam.backproject_ray(u, v)
    k = (Xw[2] - o[2]) / dr[2]
    back = [o[i] + k * dr[i] for i in range(3)]
    check(vnorm(vsub(back, Xw)) < 1e-6, "pixel-ray-plane round-trip")

    # full synthetic smoke test: calibration + fit
    rng2 = random.Random(20261214)
    detected = {}
    for key, (_, Xw) in KEYPOINTS.items():
        pu, pv = cam.project(Xw)
        detected[key] = (pu + rng2.gauss(0, 0.5),
                         pv + rng2.gauss(0, 0.5), 0.95)
    cam_est, info = calibrate(INTR, detected, seed=7)
    check(cam_est is not None, "calibration converged")
    if cam_est:
        check(info["reproj_rmse_px"] < 2.0, "calibration RMSE < 2px (bug #1)")
        check(vnorm(vsub(cam_est.C, cam.C)) < 0.15, "camera centre error < 15cm")

        truth = analyze_state(theta, 1 / 60)
        times = [i / 60 for i in range(int(truth["landing_t"] * 60) + 1)]
        _, states = propagate(theta, truth["landing_t"], times)
        obs = []
        for tt, s in zip(times, states):
            if s[2] < RADIUS:
                continue
            pu, pv = cam.project(s[:3])
            obs.append((tt, pu + rng2.gauss(0, 0.3), pv + rng2.gauss(0, 0.3)))
        result = fit_trajectory(cam_est, obs, info["quality"])
        check(result is not None, "trajectory fit converged (bug #2/#5)")
        if result:
            check(result.rmse_px < 1.0, "fit inlier RMSE < 1px")
            speed_err = abs(result.speed_out_kmh - truth["speed_out_kmh"])
            land_err = math.hypot(
                result.landing_xy[0] - truth["landing_xy"][0],
                result.landing_xy[1] - truth["landing_xy"][1])
            check(speed_err < 5.0, "speed error < 5 km/h")
            check(land_err < 0.10, "landing error < 10 cm")

    if failures:
        raise SystemExit("{} check(s) failed: {}".format(len(failures), failures))
    print("\nAll reference checks passed")


if __name__ == "__main__":
    main()
