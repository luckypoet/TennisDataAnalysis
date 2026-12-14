"""生成方格图高保真界面稿（HTML，可直接预览，数据来自真实拟合）。

用法: python scripts/build_court_mockup.py
输出: tools/方格图界面稿.html
"""
from __future__ import annotations

import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "datasets", "benchmarks", "court_view_data.json")
OUT = os.path.join(ROOT, "tools", "方格图界面稿.html")

TEMPLATE = r"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>网球数据板 · 方格图高保真稿</title>
<style>
  :root {
    --bg: #e9eef5;
    --card: #ffffff;
    --ink: #111827;
    --muted: #6b7280;
    --line: #d8dee8;
    --near: #2f6fed;
    --far: #0aa6a0;
    --accent: #f59e0b;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; padding: 32px 20px 64px;
    background: var(--bg); color: var(--ink);
    font-family: -apple-system, BlinkMacSystemFont, "PingFang SC",
                 "Microsoft YaHei", "Segoe UI", sans-serif;
  }
  .page { max-width: 1120px; margin: 0 auto; }
  .header { margin-bottom: 24px; }
  .header h1 { font-size: 22px; margin: 0 0 6px; letter-spacing: .3px; }
  .header p { margin: 0; color: var(--muted); font-size: 13px; line-height: 1.7; }
  .layout { display: flex; gap: 36px; align-items: flex-start; flex-wrap: wrap; }

  .phone {
    width: 390px; height: 844px; flex: 0 0 auto;
    background: var(--card); border-radius: 46px;
    box-shadow: 0 24px 70px rgba(24, 39, 75, .18), 0 0 0 10px #f8fafc;
    overflow: hidden; display: flex; flex-direction: column;
    position: relative;
  }
  .statusbar {
    height: 44px; padding: 14px 24px 0;
    display: flex; justify-content: space-between; align-items: center;
    font-size: 13px; font-weight: 600;
  }
  .statusbar .icons { display: flex; gap: 6px; align-items: center; }
  .navbar {
    height: 44px; display: flex; align-items: center; justify-content: center;
    font-size: 16px; font-weight: 600; border-bottom: 1px solid #f0f2f6;
  }
  .segment {
    margin: 12px 16px 4px; padding: 3px; background: #eef1f6;
    border-radius: 10px; display: flex; font-size: 13px;
  }
  .segment div {
    flex: 1; text-align: center; padding: 7px 0; border-radius: 8px;
    color: var(--muted);
  }
  .segment div.on { background: #fff; color: var(--ink); font-weight: 600;
                    box-shadow: 0 1px 4px rgba(0,0,0,.08); }
  .court-wrap { padding: 4px 12px 0; }
  #court { width: 100%; height: 466px; display: block; }
  .controls {
    display: flex; gap: 18px; justify-content: center;
    font-size: 12px; color: var(--muted); padding: 2px 0 8px;
  }
  .controls label { display: flex; gap: 5px; align-items: center; cursor: pointer; }
  .card {
    margin: 0 16px; padding: 12px 14px; border-radius: 14px;
    background: #f5f7fb; border: 1px solid #e8edf4;
  }
  .card .head { display: flex; justify-content: space-between; align-items: center; }
  .card .head b { font-size: 14px; }
  .card .head span { font-size: 11px; color: var(--muted); }
  .speeds { display: flex; margin-top: 10px; }
  .speed { flex: 1; text-align: center; }
  .speed .k { font-size: 11px; color: var(--muted); }
  .speed .v { font-size: 21px; font-weight: 700; font-variant-numeric: tabular-nums; }
  .speed .u { font-size: 10px; color: var(--muted); }
  .meta {
    display: flex; justify-content: space-between;
    margin-top: 10px; font-size: 11px; color: var(--muted);
    font-variant-numeric: tabular-nums;
  }
  .disclaimer { margin-top: 8px; font-size: 10px; color: #9aa2af; line-height: 1.5; }
  .tabbar {
    margin-top: auto; height: 62px; border-top: 1px solid #eceff4;
    display: flex; padding: 8px 0 16px;
  }
  .tabbar div { flex: 1; text-align: center; font-size: 10px; color: var(--muted); }
  .tabbar div.on { color: var(--near); font-weight: 600; }
  .tabbar .sym { display: block; font-size: 20px; line-height: 24px; }

  .notes { flex: 1 1 360px; max-width: 560px; }
  .notes h2 { font-size: 16px; margin: 0 0 12px; }
  .note {
    background: var(--card); border-radius: 14px; padding: 14px 16px;
    margin-bottom: 12px; box-shadow: 0 2px 10px rgba(24,39,75,.05);
  }
  .note h3 { margin: 0 0 6px; font-size: 13px; }
  .note p { margin: 0; font-size: 12px; color: var(--muted); line-height: 1.75; }
  .legend { display: flex; gap: 16px; font-size: 12px; margin-top: 8px; }
  .legend i { width: 10px; height: 10px; border-radius: 50%; display: inline-block;
              margin-right: 5px; }
  .stat { display: flex; gap: 14px; font-size: 12px; margin-top: 8px; flex-wrap: wrap; }
  .stat b { font-size: 16px; display: block; }
  .warn { border-left: 3px solid var(--accent); }
</style>
</head>
<body>
<div class="page">
  <div class="header">
    <h1>口袋球场数据板 · 方格图高保真稿</h1>
    <p>数据来自真实素材「德约科维奇训练2.mp4」：单机位 30fps、人工标注、9 段收敛拟合。
       点击球场上的落点可切换选中拍；开关可控制轨迹与热力图。</p>
  </div>

  <div class="layout">
    <div class="phone">
      <div class="statusbar">
        <span>9:41</span>
        <span class="icons">
          <svg width="17" height="12" viewBox="0 0 17 12"><rect x="0" y="8" width="3" height="4" rx="1"/><rect x="4.5" y="5" width="3" height="7" rx="1"/><rect x="9" y="2" width="3" height="10" rx="1"/><rect x="13.5" y="0" width="3" height="12" rx="1"/></svg>
          <svg width="16" height="12" viewBox="0 0 16 12"><path d="M8 11.2 1 4.4A10 10 0 0 1 15 4.4Z" fill="none" stroke="currentColor" stroke-width="1.6"/></svg>
          <svg width="24" height="12" viewBox="0 0 24 12"><rect x="0.5" y="0.5" width="20" height="11" rx="3" fill="none" stroke="currentColor"/><rect x="2.5" y="2.5" width="15" height="7" rx="1.5"/><rect x="22" y="4" width="1.5" height="4" rx="0.7"/></svg>
        </span>
      </div>
      <div class="navbar">网球数据板</div>
      <div class="segment">
        <div class="on">方格图</div><div>逐拍</div><div>发球</div>
      </div>
      <div class="court-wrap"><svg id="court" viewBox="0 0 366 466"></svg></div>
      <div class="controls">
        <label><input type="checkbox" id="trajToggle" checked> 轨迹</label>
        <label><input type="checkbox" id="heatToggle"> 热力图</label>
      </div>
      <div class="card">
        <div class="head"><b id="shotTitle">第 1 拍</b><span id="conf">置信度 54%</span></div>
        <div class="speeds">
          <div class="speed"><div class="k">出拍</div><div class="v" id="vHit">92</div><div class="u">km/h · 离拍</div></div>
          <div class="speed"><div class="k">落地前</div><div class="v" id="vPre">63</div><div class="u">km/h · 0.1s</div></div>
          <div class="speed"><div class="k">全程均值</div><div class="v" id="vAvg">72</div><div class="u">km/h · 弧长</div></div>
        </div>
        <div class="meta"><span id="landing">落点 X 6.07 / Y 0.45 m</span><span id="rmse">RMSE 1.87 px</span></div>
        <div class="disclaimer">参考值：单机位 + 人工标注。绝对球速与落点误差未经雷达枪 / 第二机位验证。</div>
      </div>
      <div class="tabbar">
        <div class="on"><span class="sym">◉</span>分析</div>
        <div><span class="sym">◎</span>机位</div>
      </div>
    </div>

    <div class="notes">
      <h2>设计要点</h2>
      <div class="note">
        <h3>1. 方格图是核心表达</h3>
        <p>平面球场按 1 米网格绘制，X 沿球场长度向上、Y 沿宽度向左，与世界坐标系一致。
           落点直接画在方格图上，不依赖视频背景；近端球员用蓝色、远端用青色。</p>
        <div class="legend">
          <span><i style="background:var(--near)"></i>近端击球</span>
          <span><i style="background:var(--far)"></i>远端击球</span>
          <span><i style="background:var(--accent)"></i>当前选中</span>
        </div>
      </div>
      <div class="note">
        <h3>2. 球速三口径并列</h3>
        <p>出拍、落地前、全程均值同时展示并各自标注口径，避免把单一数字误读为“真实球速”。
           列表页同样并列显示，不做裸数字。</p>
      </div>
      <div class="note">
        <h3>3. 真实数据回填</h3>
        <p>界面中的 9 个落点与轨迹全部由真实标注拟合生成，未使用演示数据。</p>
        <div class="stat">
          <span><b>9/9</b>落点界内</span>
          <span><b>9/9</b>物理方向正确</span>
          <span><b>1.75 px</b>平均 RMSE</span>
        </div>
      </div>
      <div class="note warn">
        <h3>4. 精度边界如实声明</h3>
        <p>缺少雷达枪与第二机位，绝对球速和落点精度未验证。焦距 f=1572px 由球网高度
           0.914m 投影约 74px 独立锚定，但焦距 ±20% 会让球速变化约 ±22%。</p>
      </div>
    </div>
  </div>
</div>

<script>
const DATA = __DATA__;
const svg = document.getElementById('court');
const L = 11.885, S = 4.115, D = 5.485, SL = 6.40;
const scale = Math.min(342 / (2 * D), 438 / (2 * L));
const cx = 183, cy = 233;
const P = (x, y) => [cx - y * scale, cy - x * scale];
const fmt = n => Number(n).toFixed(1);
let selected = DATA.shots[0].id;
let showTraj = true, showHeat = false;

function line(x1, y1, x2, y2, cls, width, dash) {
  const a = P(x1, y1), b = P(x2, y2);
  return `<line x1="${a[0]}" y1="${a[1]}" x2="${b[0]}" y2="${b[1]}" ` +
         `stroke="${cls}" stroke-width="${width}" ${dash ? `stroke-dasharray="${dash}"` : ''}/>`;
}
function draw() {
  let s = '';
  // 网格 1m
  for (let y = -D; y <= D + 0.01; y += 1)
    s += line(-L, y, L, y, '#dfe5ed', 0.7);
  for (let x = -L; x <= L + 0.01; x += 1)
    s += line(x, -D, x, D, '#dfe5ed', 0.7);
  // 双打外框、单打边线、发球线、中线
  s += line(-L, -D, L, -D, '#374151', 2) + line(-L, D, L, D, '#374151', 2);
  s += line(-L, -D, -L, D, '#374151', 2) + line(L, -D, L, D, '#374151', 2);
  s += line(-L, -S, L, -S, '#9ca3af', 1.2) + line(-L, S, L, S, '#9ca3af', 1.2);
  s += line(-SL, -D, -SL, D, '#9ca3af', 1.2) + line(SL, -D, SL, D, '#9ca3af', 1.2);
  s += line(-SL, 0, SL, 0, '#9ca3af', 1.2);
  // 球网
  s += line(0, -D - 0.3, 0, D + 0.3, '#111827', 3.2);

  // 热力图
  if (showHeat) {
    for (const shot of DATA.shots) {
      const p = P(shot.landing_x, shot.landing_y);
      s += `<circle cx="${p[0]}" cy="${p[1]}" r="20" fill="#f59e0b" opacity="0.12"/>`;
    }
  }
  // 轨迹
  if (showTraj) {
    for (const shot of DATA.shots) {
      const on = shot.id === selected;
      const color = shot.hitter === 'near' ? '#2f6fed' : '#0aa6a0';
      const pts = shot.traj.map(q => P(q[0], q[1]).map(v => v.toFixed(1)).join(',')).join(' ');
      s += `<polyline points="${pts}" fill="none" stroke="${color}" ` +
           `stroke-width="${on ? 3 : 1.4}" opacity="${on ? 0.9 : 0.42}" ` +
           `stroke-linejoin="round" ${on ? '' : 'data-dim="1"'} />`;
    }
  }
  // 落点
  for (const shot of DATA.shots) {
    const p = P(shot.landing_x, shot.landing_y);
    const on = shot.id === selected;
    const color = shot.hitter === 'near' ? '#2f6fed' : '#0aa6a0';
    if (on) s += `<circle cx="${p[0]}" cy="${p[1]}" r="11" fill="none" stroke="#f59e0b" stroke-width="2"/>`;
    s += `<circle class="landing" data-id="${shot.id}" cx="${p[0]}" cy="${p[1]}" ` +
         `r="${on ? 6.5 : 4.5}" fill="${color}" stroke="#fff" stroke-width="1.4" ` +
         `style="cursor:pointer"/>`;
  }
  // 标注
  s += `<text x="${cx + 8}" y="${P(0,0)[1] - 6}" font-size="10" fill="#6b7280">网</text>`;
  s += `<text x="${cx + 8}" y="${P(L,0)[1] + 4}" font-size="10" fill="#9ca3af">远端底线</text>`;
  s += `<text x="${cx + 8}" y="${P(-L,0)[1] + 4}" font-size="10" fill="#9ca3af">近端底线</text>`;
  svg.innerHTML = s;
  svg.querySelectorAll('.landing').forEach(el => {
    el.addEventListener('click', () => select(Number(el.dataset.id)));
  });
}

function select(id) {
  selected = id;
  const shot = DATA.shots.find(x => x.id === id);
  document.getElementById('shotTitle').textContent =
    `第 ${shot.id} 拍 · ${shot.hitter === 'near' ? '正手' : '反手'}`;
  document.getElementById('conf').textContent = `置信度 ${Math.round(shot.confidence * 100)}%`;
  document.getElementById('vHit').textContent = Math.round(shot.speed_hit_kmh);
  document.getElementById('vPre').textContent = Math.round(shot.speed_pre_land_kmh);
  document.getElementById('vAvg').textContent = Math.round(shot.speed_avg_kmh);
  document.getElementById('landing').textContent =
    `落点 X ${fmt(shot.landing_x)} / Y ${fmt(shot.landing_y)} m`;
  document.getElementById('rmse').textContent = `RMSE ${fmt(shot.rmse_px)} px`;
  draw();
}

document.getElementById('trajToggle').addEventListener('change', e => {
  showTraj = e.target.checked; draw();
});
document.getElementById('heatToggle').addEventListener('change', e => {
  showHeat = e.target.checked; draw();
});
draw();
select(DATA.shots[0].id);
</script>
</body>
</html>
"""


def main() -> None:
    with open(DATA, encoding="utf-8") as f:
        data = f.read()
    html = TEMPLATE.replace("__DATA__", data)
    with open(OUT, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"wrote {OUT} ({len(html)} chars)")


if __name__ == "__main__":
    main()
