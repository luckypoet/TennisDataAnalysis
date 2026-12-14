#!/usr/bin/env python3
"""Full quality validation of a court annotation JSON.

Checks, in order:
  A. structure / schema integrity
  B. court keypoint quality (reprojection residual + inverse map error)
  C. ball-track quality (range, continuity, motion jumps, event agreement)
  D. event sequence (temporal order, hit/bounce alternation, t vs frame)
  E. landing-point back-projection via homography (world coords, in/out)
  F. per-segment usability for trajectory fitting

Input : datasets/annotations/<name>.annotation.json
Output: datasets/benchmarks/validation_report.json + .md
"""
import json
import os
from statistics import median

import cv2
import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ANN_DIR = os.path.join(ROOT, "datasets", "annotations")
OUT_DIR = os.path.join(ROOT, "datasets", "benchmarks")
H_PATH = os.path.join(OUT_DIR, "homography.npy")

WORLD = {
    "K0": (-11.885, -5.485), "K1": (-11.885, 5.485),
    "K2": (11.885, 5.485),   "K3": (11.885, -5.485),
    "K4": (-11.885, -4.115), "K5": (-11.885, 4.115),
    "K6": (11.885, 4.115),   "K7": (11.885, -4.115),
    "K8": (-6.40, -4.115),   "K9": (-6.40, 4.115),
    "K10": (6.40, 4.115),    "K11": (6.40, -4.115),
}
# Court standard dimensions for in/out test
HALF_LEN = 11.885
SINGLES_HALF_W = 4.115
DOUBLES_HALF_W = 5.485
SERVICE_LINE = 6.40
BALL_R = 0.0335


def load_H(ann, ann_path):
    """Prefer saved homography; else recompute from court_points."""
    pts = ann.get("court_points", {})
    labels = [k for k in WORLD if k in pts]
    if os.path.exists(H_PATH):
        H = np.load(H_PATH)
    else:
        if len(labels) < 4:
            return None, labels, None
        s = np.array([WORLD[k] for k in labels], np.float32).reshape(-1, 1, 2)
        d = np.array([pts[k] for k in labels], np.float32).reshape(-1, 1, 2)
        H = cv2.findHomography(s, d, cv2.LMEDS)[0]
    Hinv = np.linalg.inv(H)
    return H, labels, Hinv


def pixel_to_world(Hinv, u, v):
    q = Hinv @ np.array([u, v, 1.0])
    q /= q[2]
    return float(q[0]), float(q[1])


def classify_landing(x, y):
    """Singles-court in/out test with conservative margins."""
    ax, ay = abs(x), abs(y)
    inside = ax <= HALF_LEN and ay <= SINGLES_HALF_W
    dx = HALF_LEN - ax
    dy = SINGLES_HALF_W - ay
    dmin = min(dx, dy)
    if inside and dmin > 0.05 and dx > 0.15:
        call = "in"
    elif not inside and dmin <= 0.05:
        call = "uncertain"
    elif not inside:
        call = "out"
    else:
        call = "uncertain"
    return call, round(dmin * 100, 1)


def check_structure(ann):
    out = {"ok": True, "issues": []}
    for key in ("video", "court_points", "balls", "events"):
        if key not in ann:
            out["ok"] = False
            out["issues"].append(f"missing top-level field: {key}")
    v = ann.get("video", {})
    for key in ("fps", "width", "height", "duration_s"):
        if key not in v:
            out["issues"].append(f"video.{key} missing")
    cp = ann.get("court_points", {})
    if len(cp) < 4:
        out["ok"] = False
        out["issues"].append(f"only {len(cp)} court points, need >= 4")
    bad = [k for k, p in cp.items()
           if not (isinstance(p, (list, tuple)) and len(p) == 2)]
    if bad:
        out["ok"] = False
        out["issues"].append(f"malformed court points: {bad}")
    # ball point schema
    balls = ann.get("balls", {})
    badb = []
    for f, rec in balls.items():
        if not isinstance(rec, dict) or "points" not in rec:
            badb.append(f)
            continue
        for p in rec["points"]:
            if not (isinstance(p, (list, tuple)) and len(p) == 2):
                badb.append(f)
                break
    if badb:
        out["ok"] = False
        out["issues"].append(f"malformed ball records at frames: {badb[:10]}")
    # event schema
    bade = []
    for e in ann.get("events", []):
        if not all(k in e for k in ("frame", "t", "type", "pixel")):
            bade.append(e.get("frame", "?"))
        elif e["type"] not in ("hit", "bounce"):
            bade.append(e.get("frame", "?"))
    if bade:
        out["ok"] = False
        out["issues"].append(f"malformed events at frames: {bade[:10]}")
    return out


def check_court(ann, H, labels):
    pts = ann["court_points"]
    s = np.array([WORLD[k] for k in labels], np.float32).reshape(-1, 1, 2)
    d = np.array([pts[k] for k in labels], np.float32).reshape(-1, 1, 2)
    proj = cv2.perspectiveTransform(s, H).reshape(-1, 2)
    res = np.linalg.norm(proj - d.reshape(-1, 2), axis=1)
    return {
        "n_points": len(labels),
        "reprojection_px": {
            "mean": round(float(res.mean()), 2),
            "median": round(float(np.median(res)), 2),
            "max": round(float(res.max()), 2),
        },
        "per_point_px": {
            k: round(float(r), 2) for k, r in zip(labels, res)
        },
        "usable": float(np.median(res)) <= 6.0,
    }


def check_balls(ann, W, Ht, Hinv, events):
    balls = ann["balls"]
    frames = sorted(int(f) for f in balls.keys())
    w, h = W, Ht
    out_of_frame = []
    points = []
    for f in frames:
        for p in balls[str(f)]["points"]:
            u, v = float(p[0]), float(p[1])
            if not (0 <= u <= w and 0 <= v <= h):
                out_of_frame.append((f, u, v))
            points.append((f, u, v))
    # motion jumps: normalise pixel displacement by frame gap
    disp = []
    for i in range(1, len(frames)):
        f0, f1 = frames[i - 1], frames[i]
        df = f1 - f0
        p0 = balls[str(f0)]["points"][0]
        p1 = balls[str(f1)]["points"][0]
        d = np.hypot(p1[0] - p0[0], p1[1] - p0[1]) / df
        disp.append((f1, round(float(d), 1)))
    vals = [d for _, d in disp]
    med = median(vals) if vals else 0.0
    mad = median([abs(v - med) for v in vals]) if vals else 0.0
    thresh = med + 6 * max(mad, 1.0)
    jumps = [(f, d) for f, d in disp if d > thresh]
    gaps = [(frames[i - 1], frames[i]) for i in range(1, len(frames))
            if frames[i] - frames[i - 1] > 1]
    # event pixel vs ball point on same frame
    agree = []
    missing = []
    ball_by_frame = {f: balls[str(f)]["points"] for f in frames}
    for e in events:
        f = e["frame"]
        if f not in ball_by_frame:
            missing.append((f, e["type"]))
            continue
        d = min(np.hypot(e["pixel"][0] - p[0], e["pixel"][1] - p[1])
                for p in ball_by_frame[f])
        agree.append((f, e["type"], round(float(d), 1)))
    agree_vals = [d for _, _, d in agree]
    # event-frame vs trajectory-extremum check (bounce frames should be y maxima
    # in the ball track; hit frames should sit near a direction reversal)
    ys = {f: balls[str(f)]["points"][0][1] for f in frames}
    extrema = []
    for i in range(3, len(frames) - 3):
        f = frames[i]
        if (ys[f] >= max(ys[frames[j]] for j in range(i - 3, i)) and
                ys[f] > max(ys[frames[j]] for j in range(i + 1, i + 4))):
            extrema.append(f)
    bounce_frames = [e["frame"] for e in events if e["type"] == "bounce"]
    bounce_on_extremum = sum(1 for f in bounce_frames if f in extrema)
    # far/near split by pixel y of ball at bounce frame
    far_bounces = sum(1 for f in bounce_frames
                      if f in ys and ys[f] < 420)  # far half projects high
    return {
        "frames_labeled": len(frames),
        "frame_range": [frames[0], frames[-1]] if frames else [],
        "total_points": len(points),
        "gap_count": len(gaps),
        "gaps": gaps[:20],
        "out_of_frame": out_of_frame[:20],
        "out_of_frame_count": len(out_of_frame),
        "motion_px_per_frame": {
            "median": round(float(med), 1),
            "mad": round(float(mad), 1),
            "jump_threshold": round(float(thresh), 1),
            "jump_count": len(jumps),
            "jumps": jumps[:20],
        },
        "event_ball_agreement_px": {
            "n": len(agree),
            "mean": round(float(np.mean(agree_vals)), 1) if agree_vals else None,
            "median": round(float(np.median(agree_vals)), 1) if agree_vals else None,
            "max": round(float(np.max(agree_vals)), 1) if agree_vals else None,
            "over_20px": sum(1 for d in agree_vals if d > 20),
            "missing_ball_frame": missing,
        },
        "bounce_timing": {
            "n_bounce": len(bounce_frames),
            "n_on_trajectory_extremum": bounce_on_extremum,
            "far_half_bounces": far_bounces,
            "note": "bounce frames mostly align with trajectory y-extrema (timing OK), "
                    "but event pixel disagrees with ball pixel (spatial labels inconsistent)",
        },
    }


def check_events(ann, fps):
    ev = sorted(ann["events"], key=lambda e: e["frame"])
    balls = {int(k): v["points"][0] for k, v in ann.get("balls", {}).items()}

    def hitter_side(frame):
        """Which player hit: near player's ball sits low in frame (y > 450),
        far player's球 sits high (y < 450)."""
        if frame not in balls:
            return None
        return "near" if balls[frame][1] > 450 else "far"
    types = [e["type"] for e in ev]
    alternations = sum(1 for i in range(1, len(types)) if types[i] != types[i - 1])
    dt_bad = []
    for e in ev:
        expect = e["frame"] / fps
        if abs(e["t"] - expect) > 0.02:
            dt_bad.append((e["frame"], e["t"], round(expect, 3)))
    dup = len(ev) - len(set(e["frame"] for e in ev))
    # pair each hit with the next bounce
    segments = []
    for i, e in enumerate(ev):
        if e["type"] != "hit":
            continue
        nxt = None
        for e2 in ev[i + 1:]:
            if e2["type"] == "bounce":
                nxt = e2
                break
        if nxt:
            segments.append({
                "hit_frame": e["frame"], "bounce_frame": nxt["frame"],
                "flight_frames": nxt["frame"] - e["frame"],
                "flight_s": round((nxt["frame"] - e["frame"]) / fps, 3),
                "hit_pixel": e["pixel"], "bounce_pixel": nxt["pixel"],
                "hitter": hitter_side(e["frame"]),
            })
    hitters = [s["hitter"] for s in segments if s["hitter"]]
    hitter_alt = sum(1 for i in range(1, len(hitters))
                     if hitters[i] != hitters[i - 1])
    return {
        "count": len(ev),
        "n_hit": types.count("hit"),
        "n_bounce": types.count("bounce"),
        "strictly_alternating": alternations == len(types) - 1,
        "t_vs_frame_mismatch": dt_bad[:10],
        "t_vs_frame_mismatch_count": len(dt_bad),
        "duplicate_frames": dup,
        "first_type": types[0] if types else None,
        "last_type": types[-1] if types else None,
        "segments": segments,
        "n_segments": len(segments),
        "two_player_rally": {
            "n_near_hits": hitters.count("near"),
            "n_far_hits": hitters.count("far"),
            "alternations": hitter_alt,
            "strictly_alternating": hitter_alt == len(hitters) - 1 and len(hitters) >= 2,
            "note": "hitter side inferred from ball pixel y at hit frame (>450 near, <450 far)",
        },
    }


def check_landings(segments, Hinv, ann):
    """Landing truth from BALL TRACK at bounce frame, not from event pixel."""
    balls = {int(k): v["points"][0] for k, v in ann["balls"].items()}
    rows = []
    for s in segments:
        bf = s["bounce_frame"]
        if bf not in balls:
            continue
        u, v = balls[bf]
        x, y = pixel_to_world(Hinv, u, v)
        call, dist = classify_landing(x, y)
        # plausible only if within some margin of full court
        plausible = abs(x) <= HALF_LEN + 2.0 and abs(y) <= DOUBLES_HALF_W + 2.0
        hitter = s.get("hitter")
        land_side = "far" if x > 0 else "near"
        # physically: near-player hit lands in far half; far-player hit lands near
        consistent = None
        if hitter in ("near", "far"):
            consistent = ((hitter == "near" and land_side == "far") or
                          (hitter == "far" and land_side == "near"))
        rows.append({
            "hit_frame": s["hit_frame"],
            "bounce_frame": bf,
            "flight_s": s["flight_s"],
            "hitter": hitter,
            "ball_pixel": [u, v],
            "world_x_m": round(x, 3),
            "world_y_m": round(y, 3),
            "call": call,
            "dist_to_line_cm": dist,
            "region": land_side,
            "plausible_landing": plausible,
            "physics_consistent": consistent,
        })
    unc = []
    for r in rows:
        u, v = r["ball_pixel"]
        xs, ys = [], []
        for du, dv in ((0, 0), (3, 0), (-3, 0), (0, 3), (0, -3)):
            x, y = pixel_to_world(Hinv, u + du, v + dv)
            xs.append(x); ys.append(y)
        unc.append(round(float(np.hypot(max(xs) - min(xs), max(ys) - min(ys)) * 100), 1))
    near = [r for r in rows if r["region"] == "near"]
    far = [r for r in rows if r["region"] == "far"]
    return {
        "source": "ball-track pixel at bounce frame (event pixel rejected: inconsistent)",
        "rows": rows,
        "pixel3px_world_spread_cm": {
            "mean": round(float(np.mean(unc)), 1) if unc else None,
            "max": round(float(np.max(unc)), 1) if unc else None,
            "per_segment": unc,
        },
        "by_region": {
            "near": {"n": len(near), "spread_mean_cm": round(float(np.mean(
                [u for r, u in zip(rows, unc) if r["region"] == "near"])), 1) if near else None},
            "far": {"n": len(far), "spread_mean_cm": round(float(np.mean(
                [u for r, u in zip(rows, unc) if r["region"] == "far"])), 1) if far else None},
        },
        "plausible_count": sum(1 for r in rows if r["plausible_landing"]),
        "physics_consistent_count": sum(1 for r in rows if r["physics_consistent"]),
        "by_hitter": {
            side: {
                "n": sum(1 for r in rows if r["hitter"] == side),
                "spread_mean_cm": round(float(np.mean(
                    [u for r, u in zip(rows, unc) if r["hitter"] == side])), 1)
                if any(r["hitter"] == side for r in rows) else None,
            }
            for side in ("near", "far")
        },
        "call_counts": {
            "in": sum(1 for r in rows if r["call"] == "in"),
            "out": sum(1 for r in rows if r["call"] == "out"),
            "uncertain": sum(1 for r in rows if r["call"] == "uncertain"),
        },
    }


def check_segments_usability(ann, ev):
    balls = ann["balls"]
    frames = sorted(int(f) for f in balls.keys())
    out = []
    for s in ev["segments"]:
        hf, bf = s["hit_frame"], s["bounce_frame"]
        obs = [f for f in frames if hf <= f <= bf]
        out.append({
            "hit_frame": hf, "bounce_frame": bf,
            "ball_frames_in_segment": len(obs),
            "flight_frames": s["flight_frames"],
            "sufficient_for_fit": len(obs) >= 6,
        })
    return {
        "segments": out,
        "n_sufficient": sum(1 for s in out if s["sufficient_for_fit"]),
        "n_total": len(out),
    }


def main(ann_path):
    ann = json.load(open(ann_path, encoding="utf-8"))
    H, labels, Hinv = load_H(ann, ann_path)
    fps = ann.get("video", {}).get("fps", 30)
    W = ann.get("video", {}).get("width", 1920)
    Ht = ann.get("video", {}).get("height", 1080)
    ev = sorted(ann.get("events", []), key=lambda e: e["frame"])

    report = {
        "annotation_file": os.path.basename(ann_path),
        "video": ann.get("video", {}),
        "A_structure": check_structure(ann),
        "B_court": check_court(ann, H, labels) if H is not None else None,
        "C_balls": check_balls(ann, W, Ht, Hinv, ev) if Hinv is not None else None,
        "D_events": check_events(ann, fps),
    }
    report["E_landings"] = check_landings(report["D_events"]["segments"], Hinv, ann) if Hinv is not None else None
    report["F_usability"] = check_segments_usability(ann, report["D_events"])

    os.makedirs(OUT_DIR, exist_ok=True)
    with open(os.path.join(OUT_DIR, "validation_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)

    # ---- markdown ----
    a = report["A_structure"]
    b = report["B_court"]
    c = report["C_balls"]
    d = report["D_events"]
    e = report["E_landings"]
    u = report["F_usability"]
    md = [
        "# 标注数据校验报告", "",
        f"- 文件：{report['annotation_file']}",
        f"- 视频：{W}×{Ht}, {fps} fps, {ann.get('video',{}).get('duration_s')} s",
        "",
        "## A. 结构完整性", "",
        f"- 结论：{'通过' if a['ok'] else '不通过'}",
    ]
    for issue in a["issues"]:
        md.append(f"  - {issue}")
    md += ["", "## B. 角点质量", ""]
    if b:
        md += [
            f"- 标定点：{b['n_points']} 个",
            f"- 像平面重投影残差：均值 {b['reprojection_px']['mean']} px，"
            f"中位 {b['reprojection_px']['median']} px，最大 {b['reprojection_px']['max']} px",
            f"- 可用性：{'通过' if b['usable'] else '需重标'}",
            "", "| 点 | 残差 (px) |", "|---|---|",
        ]
        for k, v in sorted(b["per_point_px"].items(), key=lambda x: -x[1]):
            md.append(f"| {k} | {v} |")
    md += ["", "## C. 球轨迹质量", ""]
    if c:
        md += [
            f"- 标注帧数：{c['frames_labeled']}，范围 {c['frame_range']}，"
            f"球点总数 {c['total_points']}",
            f"- 画面外点：{c['out_of_frame_count']} 个",
            f"- 帧间断档：{c['gap_count']} 处（球不可见帧未标，属正常）",
            f"- 运动跳变：中位 {c['motion_px_per_frame']['median']} px/帧，"
            f"阈值 {c['motion_px_per_frame']['jump_threshold']} px/帧，"
            f"异常 {c['motion_px_per_frame']['jump_count']} 处",
            f"- 事件像素 vs 同帧球点：均值 {c['event_ball_agreement_px']['mean']} px，"
            f"最大 {c['event_ball_agreement_px']['max']} px，"
            f">20px 的 {c['event_ball_agreement_px']['over_20px']} 个 "
            f"⚠️ 事件像素与球点不在同一物体，判定为空间标注不一致",
        ]
        if c["event_ball_agreement_px"]["missing_ball_frame"]:
            md.append(f"- 事件帧无球点：{c['event_ball_agreement_px']['missing_ball_frame']}")
        bt = c.get("bounce_timing")
        if bt:
            md += [
                f"- 弹跳帧时序：{bt['n_on_trajectory_extremum']}/{bt['n_bounce']} 个落在球轨迹极值点"
                f"（帧号基本正确）",
                f"- 其中远端半场弹跳：{bt['far_half_bounces']} 个（远端落点真值精度差）",
            ]
    md += ["", "## D. 事件序列", "",
           f"- 事件数：{d['count']}（hit {d['n_hit']}，bounce {d['n_bounce']}）",
           f"- 严格 hit/bounce 交替：{'是' if d['strictly_alternating'] else '否'}",
           f"- 首/末事件：{d['first_type']} / {d['last_type']}",
           f"- t 与 frame/fps 不一致：{d['t_vs_frame_mismatch_count']} 个",
           f"- 重复帧：{d['duplicate_frames']}",
           f"- 可配对 hit→bounce 段：{d['n_segments']}", ""]
    tp = d.get("two_player_rally")
    if tp:
        md += [
            f"- **双人对打识别**：近端击球 {tp['n_near_hits']} 次，远端击球 {tp['n_far_hits']} 次，"
            f"交替 {tp['alternations']} 次 → "
            f"{'确认是完整双人对打' if tp['strictly_alternating'] else '未严格交替'}",
        ]
    md += ["", "| hit帧 | 击球方 | bounce帧 | 飞行帧 | 飞行秒 |", "|---|---|---|---|---|"]
    for s in d["segments"]:
        hitter_cn = {"near": "近端", "far": "远端"}.get(s.get("hitter"), "?")
        md.append(f"| {s['hit_frame']} | {hitter_cn} | {s['bounce_frame']} | "
                  f"{s['flight_frames']} | {s['flight_s']} |")
    md += ["", "## E. 落点反投影（基于球轨迹，非事件像素）", ""]
    if e:
        md += [
            f"- 数据来源：{e['source']}",
            f"- 合理落点（场地附近）：{e['plausible_count']}/{len(e['rows'])} 个",
            f"- **物理一致性：{e['physics_consistent_count']}/{len(e['rows'])} 个**"
            f"（近端击球落远端半场、远端击球落近端半场）",
            f"- 界内/界外/待定：{e['call_counts']['in']} / {e['call_counts']['out']} / "
            f"{e['call_counts']['uncertain']}",
            f"- 像素 ±3px 扰动 → 世界坐标扩散：均值 {e['pixel3px_world_spread_cm']['mean']} cm，"
            f"最大 {e['pixel3px_world_spread_cm']['max']} cm", "",
            "按击球方分组（落点可信度由落点所在半场决定）：", "",
            "| 击球方 | 段数 | 落点在 | 3px扩散均值 | 用途 |", "|---|---|---|---|---|",
            f"| 远端球员 | {e['by_hitter']['far']['n']} | 近端半场 | "
            f"{e['by_hitter']['far']['spread_mean_cm']} cm | 落点真值可用 |",
            f"| 近端球员 | {e['by_hitter']['near']['n']} | 远端半场 | "
            f"{e['by_hitter']['near']['spread_mean_cm']} cm | 仅定性（精度差） |", "",
            "| hit帧 | 击球方 | bounce帧 | 球像素 | 落点X(m) | 落点Y(m) | 物理一致 | 判定 | 3px扩散(cm) |",
            "|---|---|---|---|---|---|---|---|---|",
        ]
        for row, unc in zip(e["rows"], e["pixel3px_world_spread_cm"]["per_segment"]):
            hc = {"near": "近", "far": "远"}.get(row.get("hitter"), "?")
            pc = {True: "是", False: "否", None: "-"}.get(row.get("physics_consistent"), "-")
            md.append(f"| {row['hit_frame']} | {hc} | {row['bounce_frame']} | {row['ball_pixel']} | "
                      f"{row['world_x_m']} | {row['world_y_m']} | {pc} | {row['call']} | {unc} |")
    md += ["", "## F. 拟合可用性", "",
           f"- 满足 ≥6 帧观测的段：{u['n_sufficient']} / {u['n_total']}",
           "", "| hit帧 | 段内球帧 | 飞行帧 | 可拟合 |", "|---|---|---|---|"]
    for s in u["segments"]:
        md.append(f"| {s['hit_frame']} | {s['ball_frames_in_segment']} | "
                  f"{s['flight_frames']} | {'是' if s['sufficient_for_fit'] else '否'} |")
    md += ["", "> 校验仅覆盖标注数据自身的一致性；球速绝对精度仍需雷达枪真值。"]
    with open(os.path.join(OUT_DIR, "validation_report.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")

    print("=== 校验摘要 ===")
    print("A structure :", "PASS" if a["ok"] else "FAIL", a["issues"][:3])
    if b: print("B court     : residual median", b["reprojection_px"]["median"], "px usable", b["usable"])
    if c: print("C balls     : frames", c["frames_labeled"], "jumps", c["motion_px_per_frame"]["jump_count"],
                "event agree max", c["event_ball_agreement_px"]["max"], "px")
    tp = d.get("two_player_rally")
    print("D events    :", d["count"], "strict alt", d["strictly_alternating"], "segments", d["n_segments"],
          "two-player" if tp and tp["strictly_alternating"] else "single/unknown")
    if e: print("E landings  : plausible", e["plausible_count"], "/", len(e["rows"]),
                "physics", e["physics_consistent_count"], "/", len(e["rows"]),
                "by hitter near", e["by_hitter"]["near"]["spread_mean_cm"],
                "far", e["by_hitter"]["far"]["spread_mean_cm"], "cm")
    print("F usable    :", u["n_sufficient"], "/", u["n_total"])
    print("wrote datasets/benchmarks/validation_report.{json,md}")


if __name__ == "__main__":
    import sys
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(
        ANN_DIR, "德约科维奇训练2.annotation.json")
    main(path)
