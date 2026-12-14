(() => {
  const $ = (id) => document.getElementById(id);
  const video = $('video');
  const runBtn = $('runBtn');
  const progressPanel = $('progressPanel');
  const errorBox = $('errorBox');
  const emptyHint = $('emptyHint');
  const shotList = $('shotList');
  const summary = $('summary');

  let overlay = null;
  let polling = null;
  let fpsAnnotation = 30;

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

  function renderSummary(rep) {
    if (!rep || !rep.n_shots) { summary.classList.add('hidden'); return; }
    const cells = [
      ['收敛拍数', `${rep.n_converged}`, false],
      ['出拍均速', `${rep.speed_out_mean} km/h`, true],
      ['拟合 RMSE', `${rep.rmse_mean} px`, false],
      ['焦距锚点', `${rep.focal_px} px`, false],
    ];
    summary.innerHTML = cells.map(([k, v, hl]) =>
      `<div class="cell"><div class="k">${k}</div><div class="v${hl ? ' hl' : ''}">${v}</div></div>`
    ).join('');
    summary.classList.remove('hidden');
  }

  function renderShots(shots) {
    shotList.innerHTML = '';
    $('shotCount').textContent = `${shots.length} 拍`;
    if (!shots.length) {
      shotList.innerHTML = '<div style="padding:20px;color:var(--muted);font-size:13px">暂无逐拍数据</div>';
      return;
    }
    shots.forEach((shot, idx) => {
      const card = document.createElement('div');
      card.className = 'shot-card';
      card.dataset.idx = idx;
      const side = shot.hitter === 'near' ? '近端' : '远端';
      const stroke = shot.type === 'forehand' ? '正手' : '反手';
      card.innerHTML = `
        <div class="shot-title">
          <span class="name">#${shot.id} ${side}${stroke}</span>
          <span class="speed">${shot.speed_out_kmh.toFixed(1)} km/h</span>
        </div>
        <div class="speeds3">
          <span>出拍<b>${shot.speed_out_kmh.toFixed(1)}</b></span>
          <span>落地前<b>${shot.speed_pre_kmh.toFixed(1)}</b></span>
          <span>全程均值<b>${shot.speed_avg_kmh.toFixed(1)}</b></span>
        </div>
        <div class="shot-meta">
          <span>帧 ${shot.hit_frame}–${shot.bounce_frame}</span>
          <span>RMSE ${shot.rmse_px.toFixed(2)} px</span>
          <span>置信度 ${(shot.confidence * 100).toFixed(0)}%</span>
        </div>`;
      card.addEventListener('click', () => {
        document.querySelectorAll('.shot-card').forEach(c => c.classList.remove('active'));
        card.classList.add('active');
        if (isFinite(video.duration) && video.duration > 0) {
          video.currentTime = shot.hit_frame / fpsAnnotation;
          video.play().catch(() => {});
        }
      });
      shotList.appendChild(card);
    });
  }

  async function loadOverlay() {
    const data = await getJSON('/api/overlay');
    const shots = data.shots || [];
    if (!shots.length) return false;
    overlay = data;
    fpsAnnotation = data.fps_annotation || 30;
    renderShots(shots);
    const rep = await getJSON('/api/report');
    renderSummary(rep);
    emptyHint.classList.add('hidden');
    return true;
  }

  function reloadVideo() {
    const src = '/api/video?t=' + Date.now();
    video.querySelector('source').src = src;
    video.load();
  }

  function poll() {
    if (polling) return;
    progressPanel.classList.remove('hidden');
    runBtn.disabled = true;
    polling = setInterval(async () => {
      try {
        const s = await getJSON('/api/status');
        $('progressMsg').textContent = s.message || '';
        $('progressPct').textContent = `${s.pct || 0}%`;
        $('progressBar').style.width = `${s.pct || 0}%`;
        if (s.error) { setError(s.error); finishPoll(); return; }
        if (!s.running && s.pct === 100) {
          finishPoll();
          setError(null);
          await loadOverlay();
          reloadVideo();
        }
      } catch (e) {
        setError('状态查询失败: ' + e.message);
        finishPoll();
      }
    }, 700);
  }

  function finishPoll() {
    if (polling) { clearInterval(polling); polling = null; }
    runBtn.disabled = false;
    setTimeout(() => progressPanel.classList.add('hidden'), 600);
  }

  runBtn.addEventListener('click', async () => {
    setError(null);
    try {
      const r = await fetch('/api/analyze', {
        method: 'POST', headers: {'Content-Type': 'application/json'},
        body: '{}'
      });
      const d = await r.json();
      if (!d.ok) { setError(d.error || '无法启动分析'); return; }
      poll();
    } catch (e) {
      setError('请求失败: ' + e.message);
    }
  });

  $('playBtn').addEventListener('click', () => {
    if (video.paused) video.play().catch(() => {}); else video.pause();
  });
  video.addEventListener('play', () => { $('playBtn').textContent = '❚❚'; });
  video.addEventListener('pause', () => { $('playBtn').textContent = '▶'; });
  video.addEventListener('timeupdate', () => {
    $('timeLabel').textContent = `${fmtTime(video.currentTime)} / ${fmtTime(video.duration)}`;
    if (video.duration) $('seek').value = Math.round(video.currentTime / video.duration * 1000);
    if (overlay) {
      const f = Math.round(video.currentTime * fpsAnnotation);
      const shot = overlay.shots.find(s => f >= s.hit_frame && f <= s.bounce_frame);
      document.querySelectorAll('.shot-card').forEach((c, i) => {
        c.classList.toggle('active', !!shot && overlay.shots[i].id === shot.id);
      });
    }
  });
  $('seek').addEventListener('input', (e) => {
    if (video.duration) video.currentTime = e.target.value / 1000 * video.duration;
  });
  $('muteBtn').addEventListener('click', () => {
    video.muted = !video.muted;
    $('muteBtn').textContent = video.muted ? '🔇' : '🔊';
  });

  (async () => {
    video.muted = true;
    $('muteBtn').textContent = '🔇';
    try {
      const cfg = await getJSON('/api/config');
      $('configLine').textContent =
        `视频: ${cfg.video} · 标注: ${cfg.annotation.split('/').pop()}`;
      await getJSON('/api/health');
    } catch (e) {
      setError('本地服务异常: ' + e.message);
    }
    try {
      const ok = await loadOverlay();
      if (ok) reloadVideo();
    } catch (e) {
      /* 首次启动可能尚无结果，忽略 */
    }
  })();
})();
