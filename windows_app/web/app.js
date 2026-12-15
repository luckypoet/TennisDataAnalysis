(() => {
  const $ = (id) => document.getElementById(id);
  const video = $('video');
  const runBtn = $('runBtn');
  const progressPanel = $('progressPanel');
  const errorBox = $('errorBox');
  const emptyHint = $('emptyHint');
  const shotListMini = $('shotListMini');
  const summary = $('summary');

  let overlay = null;
  let polling = null;
  let fpsAnnotation = 30;
  let activeShotID = null;

  const boundsText = (v) => ({ in: '界内', out: '出界', uncertain: '不确定' }[v] || v);
  const boundsClass = (v) => `badge-${v === 'in' ? 'in' : v === 'out' ? 'out' : 'uncertain'}`;
  const confText = (v) => ({ high: '高', medium: '中', low: '低' }[v] || v);

  function fmtTime(sec) {
    if (!isFinite(sec)) sec = 0;
    const m = Math.floor(sec / 60).toString().padStart(2, '0');
    const s = Math.floor(sec % 60).toString().padStart(2, '0');
    return `${m}:${s}`;
  }

  async function getJSON(url) {
    const r = await fetch(url, { cache: 'no-store' });
    return r.json();
  }

  function setError(msg) {
    if (!msg) { errorBox.classList.add('hidden'); return; }
    errorBox.textContent = msg;
    errorBox.classList.remove('hidden');
  }

  function setActiveShot(shot, seek = true) {
    if (!shot) return;
    activeShotID = shot.id;
    document.querySelectorAll('.shot-card').forEach(c =>
      c.classList.toggle('active', Number(c.dataset.id) === shot.id));
    document.querySelectorAll('#shotTable tbody tr').forEach(tr =>
      tr.classList.toggle('active', Number(tr.dataset.id) === shot.id));

    const side = shot.hitter === 'near' ? '近端' : '远端';
    const stroke = shot.type === 'forehand' ? '正手' : '反手';
    $('liveCard').innerHTML = `
      <div class="lc-title">#${shot.id} ${side}${stroke} · ${boundsText(shot.in_bounds)} · ${shot.zone}</div>
      <div class="lc-speed num"><a href="#" id="speedLink">${shot.speed_out_kmh.toFixed(1)} km/h</a> <span style="font-size:11px;color:var(--muted)">出拍初速</span></div>
      <div style="margin-top:8px" class="num">
        落地前 ${shot.speed_pre_kmh.toFixed(1)} · 全程均值 ${shot.speed_avg_kmh.toFixed(1)} km/h<br>
        落点 (${shot.landing_xy[0].toFixed(2)}, ${shot.landing_xy[1].toFixed(2)}) m · 距线 ${shot.dist_to_line_m.toFixed(2)} m<br>
        置信度 ${confText(shot.confidence_level)} · RMSE ${shot.rmse_px.toFixed(2)} px
      </div>`;
    const link = $('speedLink');
    if (link) link.addEventListener('click', (e) => { e.preventDefault(); openSpeedModal(); });

    if (seek && isFinite(video.duration) && video.duration > 0) {
      video.currentTime = shot.hit_frame / fpsAnnotation;
      video.play().catch(() => {});
    }
  }

  function renderSummary(rep) {
    if (!rep || !rep.n_shots) { summary.classList.add('hidden'); return; }
    const cells = [
      ['纳入统计', `${rep.n_trusted}/${rep.n_shots} 拍`, false],
      ['出拍均速', `${rep.speed_out_mean} km/h`, true],
      ['落地前均速', `${rep.speed_pre_mean} km/h`, false],
      ['界内率', `${rep.in_rate}%`, false],
    ];
    summary.innerHTML = cells.map(([k, v, hl]) =>
      `<div class="cell"><div class="k">${k}</div><div class="v${hl ? ' hl' : ''}">${v}</div></div>`
    ).join('');
    summary.classList.remove('hidden');
  }

  function renderShotList(shots) {
    shotListMini.innerHTML = '';
    $('shotCount').textContent = `${shots.length} 拍`;
    if (!shots.length) {
      shotListMini.innerHTML = '<div style="padding:20px;color:var(--muted);font-size:13px">暂无逐拍数据</div>';
      return;
    }
    shots.forEach((shot) => {
      const card = document.createElement('div');
      card.className = 'shot-card';
      card.dataset.id = shot.id;
      const side = shot.hitter === 'near' ? '近端' : '远端';
      const stroke = shot.type === 'forehand' ? '正手' : '反手';
      card.innerHTML = `
        <div class="shot-title">
          <span class="name">#${shot.id} ${side}${stroke}</span>
          <span class="speed num">${shot.speed_out_kmh.toFixed(1)} km/h</span>
        </div>
        <div class="speeds3 num">
          <span>出拍<b>${shot.speed_out_kmh.toFixed(1)}</b></span>
          <span>落地前<b>${shot.speed_pre_kmh.toFixed(1)}</b></span>
          <span>全程均值<b>${shot.speed_avg_kmh.toFixed(1)}</b></span>
        </div>
        <div class="shot-meta">
          <span class="${boundsClass(shot.in_bounds)}">${boundsText(shot.in_bounds)}</span>
          <span>置信度 ${confText(shot.confidence_level)}</span>
          <span>RMSE ${shot.rmse_px.toFixed(2)} px</span>
        </div>`;
      card.addEventListener('click', () => setActiveShot(shot));
      shotListMini.appendChild(card);
    });
  }

  function renderTable(shots) {
    const tbody = document.querySelector('#shotTable tbody');
    tbody.innerHTML = '';
    shots.forEach((shot) => {
      const tr = document.createElement('tr');
      tr.dataset.id = shot.id;
      const side = shot.hitter === 'near' ? '近端' : '远端';
      const stroke = shot.type === 'forehand' ? '正手' : '反手';
      const mk = (s, cls = '') => `<td class="${cls}">${s}</td>`;
      tr.innerHTML =
        mk(shot.id) +
        mk(`${side}${stroke}`) +
        mk(shot.speed_out_kmh.toFixed(1), 'num') +
        mk(shot.speed_pre_kmh.toFixed(1), 'num') +
        mk(shot.speed_avg_kmh.toFixed(1), 'num') +
        mk(`(${shot.landing_xy[0].toFixed(2)}, ${shot.landing_xy[1].toFixed(2)})`, 'num') +
        mk(`<span class="${boundsClass(shot.in_bounds)}">${boundsText(shot.in_bounds)}</span>`) +
        mk(shot.zone) +
        mk(confText(shot.confidence_level)) +
        mk(shot.rmse_px.toFixed(2), 'num');
      tr.addEventListener('click', () => { setActiveShot(shot); switchTab('video'); });
      tbody.appendChild(tr);
    });
  }

  // 方格图：世界坐标 x∈[-11.885,11.885], y∈[-5.485,5.485]
  function drawCourt() {
    const c = $('courtCanvas');
    const ctx = c.getContext('2d');
    const W = c.width, H = c.height;
    const pad = 36;
    const xToPx = (x) => pad + (x + 11.885) / (2 * 11.885) * (W - 2 * pad);
    const yToPx = (y) => pad + (y + 5.485) / (2 * 5.485) * (H - 2 * pad);

    ctx.clearRect(0, 0, W, H);
    ctx.fillStyle = '#12251c'; ctx.fillRect(0, 0, W, H);
    ctx.strokeStyle = '#4a6b58'; ctx.lineWidth = 1;
    ctx.strokeRect(xToPx(-11.885), yToPx(-5.485),
                   xToPx(11.885) - xToPx(-11.885), yToPx(5.485) - yToPx(-5.485));
    ctx.strokeRect(xToPx(-11.885), yToPx(-4.115),
                   xToPx(11.885) - xToPx(-11.885), yToPx(4.115) - yToPx(-4.115));
    for (const sx of [-1, 1]) {
      ctx.beginPath();
      ctx.moveTo(xToPx(sx * 6.40), yToPx(-4.115));
      ctx.lineTo(xToPx(sx * 6.40), yToPx(4.115));
      ctx.stroke();
      ctx.beginPath();
      ctx.moveTo(xToPx(sx * 6.40), yToPx(-1.02875));
      ctx.lineTo(xToPx(sx * 6.40), yToPx(1.02875));
      ctx.stroke();
    }
    ctx.beginPath();
    ctx.moveTo(xToPx(0), yToPx(-4.115)); ctx.lineTo(xToPx(0), yToPx(4.115));
    ctx.stroke();
    ctx.strokeStyle = '#8fb3a0'; ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(xToPx(0), yToPx(-5.485)); ctx.lineTo(xToPx(0), yToPx(5.485));
    ctx.stroke();

    if (!overlay || !overlay.shots) return;
    const colorFor = (speed) => {
      if (!$('courtSpeed').checked) return '#58a6ff';
      const t = Math.max(0, Math.min(1, (speed - 55) / 45));
      return `rgb(${Math.round(59 + 196 * t)}, ${Math.round(130 - 49 * t)}, ${Math.round(246 - 191 * t)})`;
    };
    overlay.shots.forEach((shot) => {
      const [x, y] = shot.landing_xy;
      const px = xToPx(x), py = yToPx(y);
      if ($('courtTrail').checked && shot.points && shot.points.length) {
        const hx = xToPx(shot.points[0].x !== undefined ? shot.points[0].x : x);
        const hy = yToPx(shot.points[0].y !== undefined ? shot.points[0].y : y);
        ctx.strokeStyle = colorFor(shot.speed_out_kmh) + '88';
        ctx.lineWidth = 1;
        ctx.beginPath(); ctx.moveTo(hx, hy); ctx.lineTo(px, py); ctx.stroke();
      }
      ctx.beginPath();
      ctx.arc(px, py, shot.in_bounds === 'out' ? 8 : 6, 0, Math.PI * 2);
      if (shot.in_bounds === 'out') { ctx.strokeStyle = colorFor(shot.speed_out_kmh); ctx.lineWidth = 2; ctx.stroke(); }
      else { ctx.fillStyle = colorFor(shot.speed_out_kmh); ctx.fill(); }
      if (shot.id === activeShotID) {
        ctx.strokeStyle = '#fff'; ctx.lineWidth = 2;
        ctx.beginPath(); ctx.arc(px, py, 12, 0, Math.PI * 2); ctx.stroke();
      }
      ctx.fillStyle = '#cfd8e3'; ctx.font = '11px sans-serif';
      ctx.fillText(String(shot.id), px + 9, py - 8);
    });

    const zones = {};
    overlay.shots.forEach(s => { zones[s.zone] = (zones[s.zone] || 0) + 1; });
    $('zoneStats').innerHTML = Object.entries(zones)
      .sort((a, b) => b[1] - a[1])
      .map(([z, n]) => `<div class="zone-row"><span>${z}</span><span class="zbar">${n} 拍</span></div>`)
      .join('') || '<div style="padding:12px;color:var(--muted)">暂无数据</div>';
  }

  $('courtCanvas').addEventListener('click', (e) => {
    if (!overlay || !overlay.shots) return;
    const c = $('courtCanvas');
    const rect = c.getBoundingClientRect();
    const mx = (e.clientX - rect.left) / rect.width * c.width;
    const my = (e.clientY - rect.top) / rect.height * c.height;
    const pad = 36;
    const xToPx = (x) => pad + (x + 11.885) / (2 * 11.885) * (c.width - 2 * pad);
    const yToPx = (y) => pad + (y + 5.485) / (2 * 5.485) * (c.height - 2 * pad);
    let best = null, bestD = 1e9;
    overlay.shots.forEach(s => {
      const d = Math.hypot(mx - xToPx(s.landing_xy[0]), my - yToPx(s.landing_xy[1]));
      if (d < bestD) { bestD = d; best = s; }
    });
    if (best && bestD < 30) { setActiveShot(best); switchTab('video'); }
  });

  function renderServe(rep) {
    const s = rep.serve || {};
    const cards = [
      ['发球区落拍', `${s.n || 0} 拍`],
      ['出拍均速', s.mean_kmh !== null && s.mean_kmh !== undefined ? `${s.mean_kmh} km/h` : '—'],
      ['最快出拍', s.max_kmh !== null && s.max_kmh !== undefined ? `${s.max_kmh} km/h` : '—'],
    ];
    let html = '<div class="serve-cards">' + cards.map(([k, v]) =>
      `<div class="cell"><div class="k">${k}</div><div class="v hl">${v}</div></div>`).join('') + '</div>';
    html += '<div class="serve-zones">' + (s.zones && Object.keys(s.zones).length
      ? Object.entries(s.zones).map(([z, n]) => `<div class="serve-zone-chip">${z} <b>${n}</b></div>`).join('')
      : '<div style="color:var(--muted);font-size:13px">暂无发球区落点</div>') + '</div>';
    html += `<div class="serve-note">${s.note || '当前素材未标注发球事件'}<br>
      发球是球速最高、精度最难的场景：60fps 下误差大于底线对拉，建议 120fps 以上。<br>
      一发/二发识别、发球成功率需要标注发球事件后统计，本素材不含该标注，故不展示推测值。</div>`;
    $('servePanel').innerHTML = html;
  }

  function switchTab(name) {
    document.querySelectorAll('.tab').forEach(t => t.classList.toggle('active', t.dataset.panel === name));
    ['video', 'court', 'shots', 'serve'].forEach(p =>
      $('panel-' + p).classList.toggle('hidden', p !== name));
    if (name === 'court') drawCourt();
  }

  document.querySelectorAll('.tab').forEach(t =>
    t.addEventListener('click', () => switchTab(t.dataset.panel)));

  function openGuideModal() { $('guideModal').classList.remove('hidden'); }
  function openSpeedModal() { $('speedModal').classList.remove('hidden'); }
  $('guideBtn').addEventListener('click', openGuideModal);
  document.querySelectorAll('[data-close]').forEach(el => el.addEventListener('click', () => $('guideModal').classList.add('hidden')));
  document.querySelectorAll('[data-close-speed]').forEach(el => el.addEventListener('click', () => $('speedModal').classList.add('hidden')));

  async function loadOverlay() {
    const data = await getJSON('/api/overlay');
    const shots = data.shots || [];
    if (!shots.length) return false;
    overlay = data;
    fpsAnnotation = data.fps_annotation || 30;
    renderShotList(shots);
    renderTable(shots);
    const rep = data.summary || await getJSON('/api/report');
    renderSummary(rep);
    renderServe(rep);
    drawCourt();
    emptyHint.classList.add('hidden');
    return true;
  }

  function reloadVideo() {
    video.querySelector('source').src = '/api/video?t=' + Date.now();
    video.load();
  }

  function setProgress(pct, message) {
    $('progressMsg').textContent = message || '';
    $('progressPct').textContent = `${pct || 0}%`;
    $('progressBar').style.width = `${pct || 0}%`;
  }

  function poll() {
    if (polling) return;
    progressPanel.classList.remove('hidden');
    runBtn.disabled = true;
    polling = setInterval(async () => {
      try {
        const s = await getJSON('/api/status');
        setProgress(s.pct || 0, s.message || '');
        if (s.error) { setError(s.error); finishPoll(); return; }
        if (!s.running && s.pct === 100) {
          finishPoll(); setError(null);
          await loadOverlay(); reloadVideo();
          await refreshProject();
          $('wfRun').className = 'wf-step done';
        }
      } catch (e) {
        setError('状态查询失败: ' + e.message); finishPoll();
      }
    }, 700);
  }

  function finishPoll() {
    if (polling) { clearInterval(polling); polling = null; }
    runBtn.disabled = false;
    setTimeout(() => progressPanel.classList.add('hidden'), 600);
  }

  // ---- 选视频闭环 ----
  async function refreshProject() {
    try {
      const info = await getJSON('/api/project');
      $('wfVideo').className = 'wf-step' + (info.video ? ' done' : ' active');
      $('wfAnn').className = 'wf-step' + (info.annotation ? ' done' : (info.video ? ' active' : ''));
      $('wfRun').className = 'wf-step';
      if (!info.demo) {
        const m = info.video_meta;
        $('sourceLabel').textContent = m
          ? `当前：${m.width}×${m.height} @ ${m.fps}fps · ${m.frames}帧`
          : '当前：自建项目视频';
      } else {
        $('sourceLabel').textContent = '当前：内置示例视频';
      }
      return info;
    } catch (e) { return null; }
  }

  $('videoFile').addEventListener('change', async (e) => {
    const f = e.target.files && e.target.files[0];
    if (!f) return;
    setError(null);
    setProgress(0, '上传视频…');
    progressPanel.classList.remove('hidden');
    runBtn.disabled = true;
    try {
      const r = await fetch('/api/project/video', {
        method: 'POST', headers: {'Content-Type': 'application/octet-stream'}, body: f
      });
      const d = await r.json();
      if (!d.ok) { setError(d.error || '上传失败'); finishPoll(); return; }
      const m = d.video_meta;
      setProgress(100, `视频就绪 ${m.width}×${m.height} @ ${m.fps}fps`);
      await refreshProject();
      // 上传后清空旧叠加结果，避免显示示例视频的分析。
      $('emptyHint') && ($('emptyHint').style.display = '');
      reloadVideo();
      setTimeout(() => progressPanel.classList.add('hidden'), 800);
      runBtn.disabled = false;
      setError(null);
      $('annotateBtn').click();  // 自动进入标注
    } catch (err) {
      setError('上传失败: ' + err.message); finishPoll();
    }
  });

  $('annotateBtn').addEventListener('click', () => { window.open('/annotator?app=1', '_blank'); });
  $('resetBtn').addEventListener('click', async () => {
    try {
      await fetch('/api/project/reset', {method:'POST'});
      await refreshProject();
      reloadVideo();
      setError(null);
    } catch (e) { setError('恢复失败: ' + e.message); }
  });

  runBtn.addEventListener('click', async () => {
    setError(null);
    const info = await refreshProject();
    if (info && !info.demo && !info.homography) {
      setError('还未完成标注标定：请先点「去标注」标记球场角点和球，再保存。');
      return;
    }
    try {
      const r = await fetch('/api/analyze', {
        method: 'POST', headers: {'Content-Type': 'application/json'}, body: '{}'
      });
      const d = await r.json();
      if (!d.ok) { setError(d.error || '无法启动分析'); return; }
      $('wfRun').className = 'wf-step active';
      poll();
    } catch (e) { setError('请求失败: ' + e.message); }
  });

  $('playBtn').addEventListener('click', () => {
    if (video.paused) video.play().catch(() => {}); else video.pause();
  });
  const stepFrame = (dir) => {
    video.pause();
    if (isFinite(video.duration)) video.currentTime = Math.max(0, video.currentTime + dir / fpsAnnotation);
  };
  $('stepBackBtn').addEventListener('click', () => stepFrame(-1));
  $('stepFwdBtn').addEventListener('click', () => stepFrame(1));
  const rates = [0.25, 0.5, 1.0, 1.5];
  let rateIdx = 2;
  $('rateBtn').addEventListener('click', () => {
    rateIdx = (rateIdx + 1) % rates.length;
    video.playbackRate = rates[rateIdx];
    $('rateBtn').textContent = rates[rateIdx].toFixed(2).replace(/0$/, '') + '×';
  });
  video.addEventListener('play', () => { $('playBtn').textContent = '❚❚'; });
  video.addEventListener('pause', () => { $('playBtn').textContent = '▶'; });
  video.addEventListener('timeupdate', () => {
    $('timeLabel').textContent = `${fmtTime(video.currentTime)} / ${fmtTime(video.duration)}`;
    if (video.duration) $('seek').value = Math.round(video.currentTime / video.duration * 1000);
    if (overlay) {
      const f = Math.round(video.currentTime * fpsAnnotation);
      const shot = overlay.shots.find(s => f >= s.hit_frame && f <= s.bounce_frame);
      if (shot && shot.id !== activeShotID) setActiveShot(shot, false);
    }
  });
  $('seek').addEventListener('input', (e) => {
    if (video.duration) video.currentTime = e.target.value / 1000 * video.duration;
  });
  $('muteBtn').addEventListener('click', () => {
    video.muted = !video.muted;
    $('muteBtn').textContent = video.muted ? '🔇' : '🔊';
  });
  $('courtSpeed').addEventListener('change', drawCourt);
  $('courtTrail').addEventListener('change', drawCourt);

  (async () => {
    video.muted = true; $('muteBtn').textContent = '🔇';
    try {
      const cfg = await getJSON('/api/config');
      $('configLine').textContent = `视频: ${cfg.video.split('/').pop()} · 标注: ${cfg.annotation.split('/').pop()}`;
      await refreshProject();
      await getJSON('/api/health');
    } catch (e) { setError('本地服务异常: ' + e.message); }
    try {
      const ok = await loadOverlay();
      if (ok) reloadVideo();
    } catch (e) { /* 首次启动可能尚无结果 */ }
  })();
})();
