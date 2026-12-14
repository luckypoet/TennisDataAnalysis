"""Diagnostic helper: inspect initialisation and LM convergence for one trial."""
import math
import random
import sys

from bench_e2e import INTR, CAMERAS, NOISE, generate_shot, generate_observations, generate_keypoints
from ref_calibration import Camera, calibrate
from ref_fitter import initialize, fit_lm, reprojection, analyze_state
from ref_linalg import vsub, vnorm


def main():
    seed = int(sys.argv[1]) if len(sys.argv) > 1 else 20261214
    rng = random.Random(seed)
    cfg = CAMERAS["standard"]
    cam_true = Camera.look_at(cfg["C"], cfg["target"], INTR)
    shot = generate_shot(rng, "serve")
    theta_true, t_land, truth = shot
    obs = generate_observations(cam_true, theta_true, t_land, NOISE["clean"], rng)
    kps = generate_keypoints(cam_true, NOISE["clean"], rng)
    cam_est, info = calibrate(INTR, kps, seed=seed)
    print("truth theta:", [round(x, 3) for x in theta_true])
    print("truth landing:", truth["landing_xy"], "t=", round(truth["landing_t"], 3))
    print("cam C err:", round(vnorm(vsub(cam_est.C, cam_true.C)), 3))
    print("obs n=", len(obs), "first=", obs[0], "last=", obs[-1])
    inits = initialize(cam_est, obs)
    print("n initial candidates:", len(inits))
    for i, th in enumerate(inits):
        r = reprojection(cam_est, th, obs)
        rmse = math.sqrt(sum(x[0]**2 + x[1]**2 for x in r) / len(r))
        print("  init", i, "rmse", round(rmse, 2), "theta", [round(x, 2) for x in th])
        fit, err, used = fit_lm(cam_est, obs, th)
        print("     -> fit rmse", round(err, 2), "iters", used,
              "theta", [round(x, 2) for x in fit])
        m = analyze_state(fit, 1/60)
        if m:
            print("     -> landing", tuple(round(x,2) for x in m["landing_xy"]),
                  "speed", round(m["speed_out_kmh"],1))


if __name__ == "__main__":
    main()
