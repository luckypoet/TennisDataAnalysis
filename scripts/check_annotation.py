#!/usr/bin/env python3
"""Validate court-point annotations via homography reprojection residual.

World coords from geometry.cpp / constants.h (X length, Y width, origin=net center).
Finds the best homography with RANSAC, reports per-point residual so mislabeled
points stand out objectively.
"""
import json
import os
import sys

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANN = os.path.join(ROOT, "datasets", "annotations", "德约科维奇训练2.annotation.json")

# world (X,Y) metres -> label
WORLD = {
    "K0": (-11.885, -5.485), "K1": (-11.885, 5.485),
    "K2": (11.885, 5.485),   "K3": (11.885, -5.485),
    "K4": (-11.885, -4.115), "K5": (-11.885, 4.115),
    "K6": (11.885, 4.115),   "K7": (11.885, -4.115),
    "K8": (-6.40, -4.115),   "K9": (-6.40, 4.115),
    "K10": (6.40, 4.115),    "K11": (6.40, -4.115),
}


def main():
    ann = json.load(open(ANN, encoding="utf-8"))
    pts = ann["court_points"]
    labels = [k for k in WORLD if k in pts]
    src = np.array([WORLD[k] for k in labels], dtype=np.float32).reshape(-1, 1, 2)
    dst = np.array([pts[k] for k in labels], dtype=np.float32).reshape(-1, 1, 2)

    H, mask = cv2.findHomography(src, dst, cv2.RANSAC, 6.0)
    if H is None:
        print("FAIL: homography could not be solved")
        return
    mask = mask.ravel().astype(bool)
    print(f"total points: {len(labels)}, RANSAC inliers: {mask.sum()}, outliers: {(~mask).sum()}")
    print(f"H =\n{np.array2string(H, precision=5)}")

    projected = cv2.perspectiveTransform(src, H)
    residuals = np.linalg.norm(projected.reshape(-1, 2) - dst.reshape(-1, 2), axis=1)
    print("\nper-point reprojection residual (px):")
    for k, r, ok in sorted(zip(labels, residuals, mask), key=lambda t: -t[1]):
        print(f"  {k:>3}: {r:7.1f} px  {'INLIER' if ok else 'OUTLIER <<< suspect'}")

    # Try leave-one-out: solve with all inliers and test geometry consistency.
    print("\ninlier-only reprojection:")
    s2, d2 = src[mask], dst[mask]
    H2, _ = cv2.findHomography(s2, d2, cv2.LMEDS)
    if H2 is not None:
        p2 = cv2.perspectiveTransform(s2, H2)
        r2 = np.linalg.norm(p2.reshape(-1, 2) - d2.reshape(-1, 2), axis=1)
        print(f"  inlier count {mask.sum()}, median residual {np.median(r2):.2f} px, max {r2.max():.2f} px")


if __name__ == "__main__":
    main()
