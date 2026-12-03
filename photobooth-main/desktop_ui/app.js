/* ==========================================================================
   FotoSkuy Desktop UI — Application Controller
   ========================================================================== */

(() => {
  'use strict';

  const state = {
    screen: 'home', // home | templates | preview-template | studio | result
    mode: 'solo', // solo | together
    templates: [],
    filteredTemplates: [],
    selectedCategory: 'Semua',
    searchQuery: '',
    selectedTemplate: null,
    cameras: [],
    selectedCamera: null,
    filterIdx: 0,
    timerSeconds: 6,
    sessionPhase: 'idle',
    lastState: null,
    pollTimer: null,
    streamActive: false,
    qrUrl: '',
    stickers: [],
  };

  // ── DOM Shortcuts ────────────────────────────────────────────────────
  const $ = (id) => document.getElementById(id);

  function showToast(message, type = 'info') {
    const stack = $('toast-stack');
    if (!stack) return;
    const item = document.createElement('div');
    item.className = `toast-item ${type}`;
    item.textContent = message;
    stack.appendChild(item);
    setTimeout(() => {
      item.style.opacity = '0';
      item.style.transition = 'opacity 200ms ease';
      setTimeout(() => item.remove(), 220);
    }, 2800);
  }

  async function apiGet(url) {
    const res = await fetch(url, { cache: 'no-store' });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  async function apiPost(url, payload = {}) {
    const res = await fetch(url, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  // ── Screen Navigation ────────────────────────────────────────────────
  function showScreen(name) {
    const prev = state.screen;
    state.screen = name;
    document.querySelectorAll('.screen').forEach((el) => {
      el.classList.toggle('active', el.id === `screen-${name}`);
    });

    if (prev === 'studio' && name !== 'studio') {
      detachCameraStream();
      if (state.sessionPhase === 'idle') {
        apiPost('/api/camera/stop').catch(() => {});
      }
    }

    if (name === 'studio') {
      attachCameraStream();
      const payload = state.selectedCamera !== null ? { camera_index: state.selectedCamera } : {};
      apiPost('/api/camera/start', payload)
        .then((s) => {
          if (typeof s.camera_index === 'number') state.selectedCamera = s.camera_index;
          applySessionState(s);
        })
        .catch(() => {});
    }
  }

  function attachCameraStream() {
    const img = $('studio-stream');
    if (!img) return;
    state.streamActive = true;
    img.onerror = () => {
      if (state.streamActive && state.screen === 'studio') {
        setTimeout(() => {
          if (state.streamActive && state.screen === 'studio') {
            img.src = `/stream/camera?t=${Date.now()}`;
          }
        }, 450);
      }
    };
    img.src = `/stream/camera?t=${Date.now()}`;
  }

  function detachCameraStream() {
    const img = $('studio-stream');
    if (!img) return;
    state.streamActive = false;
    img.onerror = null;
    img.removeAttribute('src');
  }

  function openModal(id) {
    const el = $(id);
    if (el) el.classList.add('open');
  }

  function closeModal(id) {
    const el = $(id);
    if (el) el.classList.remove('open');
  }

  function anyModalOpen() {
    return !!document.querySelector('.modal-backdrop.open');
  }

  // ── Mode & Template Grid ─────────────────────────────────────────────
  function updateModeBadges() {
    const isTogether = state.mode === 'together';
    for (const id of ['tpl-mode-badge', 'preview-mode-badge']) {
      const badge = $(id);
      if (!badge) continue;
      badge.className = `mode-badge ${isTogether ? 'together' : 'solo'}`;
      badge.textContent = isTogether ? 'Play Together' : 'Solo Studio';
    }
  }

  async function loadTemplates() {
    try {
      const data = await apiGet('/api/templates');
      state.templates = Array.isArray(data.templates) ? data.templates : [];
      renderTemplates();
    } catch (err) {
      showToast(`Gagal memuat template: ${err.message}`, 'error');
    }
  }

  function renderTemplates() {
    const q = state.searchQuery.trim().toLowerCase();
    const cat = state.selectedCategory;

    state.filteredTemplates = state.templates.filter((tpl) => {
      const matchCat = cat === 'Semua' || (tpl.categories || []).includes(cat);
      const matchText =
        !q ||
        tpl.name.toLowerCase().includes(q) ||
        tpl.id.toLowerCase().includes(q) ||
        (tpl.categories || []).some((c) => c.toLowerCase().includes(q));
      return matchCat && matchText;
    });

    const total = state.templates.length;
    const shown = state.filteredTemplates.length;
    $('tpl-count-label').textContent =
      shown === total
        ? `${total} template tersedia`
        : `${shown} dari ${total} template`;

    const grid = $('tpl-grid');
    grid.innerHTML = '';

    // First card: Buat Template Custom (Clean Midnight Studio)
    const createCard = document.createElement('button');
    createCard.type = 'button';
    createCard.className = 'tpl-card-create';
    createCard.id = 'btn-open-template-studio';
    createCard.innerHTML = `
      <div class="tpl-create-icon-circle" aria-hidden="true">
        <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
          <rect x="3" y="3" width="18" height="18" rx="3" />
          <line x1="12" y1="8" x2="12" y2="16" />
          <line x1="8" y1="12" x2="16" y2="12" />
        </svg>
      </div>
      <div class="tpl-create-title">Buat Template Custom</div>
      <div class="tpl-create-sub">Unggah latar sendiri dan atur posisi slot foto secara bebas</div>
    `;
    createCard.addEventListener('click', openTemplateStudio);
    grid.appendChild(createCard);

    if (!state.filteredTemplates.length) {
      const empty = document.createElement('div');
      empty.className = 'templates-empty';
      empty.textContent = 'Tidak ada template yang cocok dengan pencarian atau kategori tersebut.';
      grid.appendChild(empty);
      return;
    }

    for (const tpl of state.filteredTemplates) {
      const card = document.createElement('button');
      card.type = 'button';
      card.className = 'tpl-card';
      card.innerHTML = `
        <div class="tpl-card-stage">
          <span class="tpl-slot-badge"><span class="dot"></span>${tpl.photo_count} Foto</span>
          <img class="tpl-card-img" src="${tpl.thumbnail_url}" alt="${escapeHtml(tpl.name)}" loading="lazy" />
        </div>
        <div class="tpl-card-footer">
          <span class="tpl-card-name">${escapeHtml(tpl.name)}</span>
          <span class="tpl-card-arrow" aria-hidden="true">
            <svg class="forward-chevron-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
              <polyline points="9 6 15 12 9 18" />
            </svg>
          </span>
        </div>
      `;
      card.addEventListener('click', () => openTemplatePreview(tpl));
      grid.appendChild(card);
    }
  }

  function escapeHtml(str) {
    return String(str || '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  // ── Template Preview ─────────────────────────────────────────────────
  function openTemplatePreview(tpl) {
    state.selectedTemplate = tpl;
    updateModeBadges();
    $('preview-tpl-img').src = tpl.overlay_url;
    $('preview-tpl-name').textContent = tpl.name;
    $('preview-spec-slots').textContent = `${tpl.photo_count} Foto`;
    $('preview-spec-size').textContent = `${tpl.width} × ${tpl.height} px`;

    const tagsEl = $('preview-tpl-tags');
    tagsEl.innerHTML = '';
    for (const cat of tpl.categories || []) {
      const tag = document.createElement('span');
      tag.className = 'tpl-tag';
      tag.textContent = cat;
      tagsEl.appendChild(tag);
    }

    const useBtn = $('btn-use-template');
    const hostBox = $('preview-together-name-box');
    if (state.mode === 'together') {
      useBtn.className = 'btn-primary-blue';
      useBtn.innerHTML = `
        <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true">
          <circle cx="9" cy="8.5" r="3" />
          <path d="M3.5 19a5.5 5.5 0 0 1 11 0" />
          <circle cx="16.5" cy="9.5" r="2.5" />
          <path d="M15.5 14.5a4.5 4.5 0 0 1 5 4.5" />
        </svg>
        <span>Buka Room Play Together</span>
      `;
      hostBox.style.display = 'block';
    } else {
      useBtn.className = 'btn-primary-emerald';
      useBtn.innerHTML = `
        <svg class="ui-icon" viewBox="0 0 24 24" aria-hidden="true">
          <polygon points="6 4 20 12 6 20 6 4" fill="currentColor" stroke="none" />
        </svg>
        <span>Mulai di Studio</span>
      `;
      hostBox.style.display = 'none';
    }

    showScreen('preview-template');
  }

  function syncStudioTemplateCard(tpl) {
    if (!tpl) return;
    $('hud-tpl-label').textContent = `${tpl.name} · ${tpl.photo_count} Foto`;
    const thumb = $('studio-tpl-thumb');
    if (thumb) thumb.src = tpl.thumbnail_url || tpl.overlay_url || '';
    const nameEl = $('studio-tpl-name');
    if (nameEl) nameEl.textContent = tpl.name || 'Template';
    const metaEl = $('studio-tpl-shots-text');
    if (metaEl) metaEl.textContent = `Jumlah jepretan: ${tpl.photo_count} kali`;
    const pillsEl = $('studio-shot-pills');
    if (pillsEl) {
      pillsEl.innerHTML = '';
      const count = Math.max(1, Number(tpl.photo_count || 1));
      for (let i = 1; i <= count; i++) {
        const pill = document.createElement('span');
        pill.className = 'shot-pill';
        pill.textContent = String(i);
        pillsEl.appendChild(pill);
      }
    }
  }

  async function useSelectedTemplate() {
    const tpl = state.selectedTemplate;
    if (!tpl) return;

    if (state.mode === 'together') {
      const btn = $('btn-use-template');
      if (btn.disabled) return;
      btn.disabled = true;
      const ownerName = ($('preview-host-name')?.value || '').trim();
      try {
        const res = await apiPost('/api/together/launch', {
          template_id: tpl.id,
          owner_name: ownerName,
        });
        showToast(
          res.already_open
            ? 'Jendela Play Together sudah terbuka.'
            : `Membuka Room Play Together untuk "${tpl.name}"...`,
          'success'
        );
      } catch (err) {
        showToast(`Gagal membuka Play Together: ${err.message}`, 'error');
      } finally {
        setTimeout(() => { btn.disabled = false; }, 1200);
      }
      return;
    }

    syncStudioTemplateCard(tpl);
    showScreen('studio');
    loadCameras();
  }

  // ── Cameras, Timer & Quick Filters ───────────────────────────────────
  let _camProbeRetries = 0;
  async function loadCameras(refresh = false) {
    try {
      const data = await apiGet(`/api/cameras${refresh ? '?refresh=1' : ''}`);
      state.cameras = data.cameras || [{ index: 0, label: 'Camera 0' }];
      const prevCam = state.selectedCamera;
      state.selectedCamera = Number(data.selected ?? state.cameras[0].index ?? 0);
      const sel = $('studio-camera-select');
      sel.innerHTML = '';
      for (const cam of state.cameras) {
        const opt = document.createElement('option');
        opt.value = String(cam.index);
        opt.textContent = cam.label;
        if (cam.index === state.selectedCamera) opt.selected = true;
        sel.appendChild(opt);
      }
      if (data.probing && _camProbeRetries < 8) {
        _camProbeRetries += 1;
        setTimeout(() => loadCameras(false), 650);
      } else {
        _camProbeRetries = 0;
        if (
          state.screen === 'studio' &&
          state.sessionPhase === 'idle' &&
          prevCam !== null &&
          prevCam !== state.selectedCamera
        ) {
          apiPost('/api/camera/select', { camera_index: state.selectedCamera })
            .then((s) => applySessionState(s))
            .catch(() => {});
        }
      }
    } catch {
      // keep default Camera 0
    }
  }

  function setTimerSeconds(val) {
    const clamped = Math.max(2, Math.min(10, parseInt(val, 10) || 6));
    state.timerSeconds = clamped;
    $('studio-timer-input').value = String(clamped);
    document.querySelectorAll('.timer-pill').forEach((btn) => {
      btn.classList.toggle('active', Number(btn.dataset.timer) === clamped);
    });
  }

  async function selectFilter(idx) {
    try {
      const res = await apiPost('/api/camera/filter', { filter_idx: idx });
      updateFilterUI(res.filter_idx, res.filter_name);
    } catch {
      // ignore
    }
  }

  function updateFilterUI(idx, name) {
    state.filterIdx = Number(idx || 0);
    const display = (name || 'NORMAL').toUpperCase();
    $('studio-filter-name').textContent = display;
    document.querySelectorAll('.qfilter-pill').forEach((btn) => {
      btn.classList.toggle('active', Number(btn.dataset.filter) === state.filterIdx);
    });
  }

  // ── Session Polling & State Transitions ──────────────────────────────
  function ensurePolling() {
    if (state.pollTimer) return;
    state.pollTimer = setInterval(async () => {
      try {
        const s = await apiGet('/api/session/state');
        applySessionState(s);
      } catch {
        // transient network hiccup
      }
    }, 340);
  }

  function stopPolling() {
    if (state.pollTimer) {
      clearInterval(state.pollTimer);
      state.pollTimer = null;
    }
  }

  function applySessionState(s) {
    if (!s) return;
    const prevPhase = state.sessionPhase;
    state.lastState = s;
    state.sessionPhase = s.phase || 'idle';

    updateFilterUI(s.filter_idx, s.filter_name);

    // Status bar
    const dot = $('studio-status-dot');
    const txt = $('studio-status-text');
    txt.textContent = s.status_text || 'Siap';
    dot.className = 'status-dot';
    if (s.error_text) {
      dot.classList.add('error');
    } else if (state.sessionPhase !== 'idle') {
      dot.classList.add('busy');
    }

    // Studio HUD live dot
    const liveDot = $('hud-live-dot');
    const liveText = $('hud-live-text');
    if (state.sessionPhase === 'capturing' || state.sessionPhase === 'retaking') {
      liveDot.classList.add('recording');
      liveText.textContent = state.sessionPhase === 'retaking' ? 'RETAKE' : 'MEREKAM';
    } else {
      liveDot.classList.remove('recording');
      liveText.textContent = s.camera_status === 'unavailable' ? 'OFFLINE' : 'LIVE';
    }

    // Button hierarchy & disabled states
    const busy = ['capturing', 'processing', 'retaking'].includes(state.sessionPhase);
    $('btn-studio-start').disabled = busy;
    $('btn-studio-back').disabled = busy;
    $('studio-camera-select').disabled = busy;
    $('studio-timer-input').disabled = busy;
    $('btn-timer-minus').disabled = busy;
    $('btn-timer-plus').disabled = busy;
    $('studio-owner-input').disabled = busy;
    $('studio-challenge-check').disabled = busy;
    document.querySelectorAll('.timer-pill').forEach((b) => (b.disabled = busy));

    // Highlight circular shot pills based on captured progress
    const pills = $('studio-shot-pills')?.querySelectorAll('.shot-pill') || [];
    const doneCount = Number(s.captured_count || 0);
    pills.forEach((pill, i) => {
      pill.classList.toggle('active', busy && i < doneCount);
    });

    const cancelBtn = $('btn-studio-cancel');
    cancelBtn.disabled = !busy;
    cancelBtn.classList.toggle('active-danger', busy);

    $('btn-studio-edit').disabled = !s.has_composite || busy;

    if (s.error_text && prevPhase !== state.sessionPhase) {
      showToast(s.error_text, 'error');
    }

    // Phase transitions
    if (state.sessionPhase === 'upscale') {
      renderUpscaleModal(s);
      openModal('modal-upscale');
      $('upscale-picker-view').style.display = 'block';
      $('upscale-loading-view').style.display = 'none';
      stopPolling();
    } else if (state.sessionPhase === 'processing') {
      openModal('modal-upscale');
      $('upscale-picker-view').style.display = 'none';
      $('upscale-loading-view').style.display = 'flex';
      $('upscale-loading-text').textContent = s.status_text || 'Memproses foto...';
      ensurePolling();
    } else if (state.sessionPhase === 'preview') {
      closeModal('modal-upscale');
      stopPolling();
      renderResultScreen(s);
      if (state.screen !== 'result') {
        showScreen('result');
      }
    } else if (state.sessionPhase === 'retaking') {
      closeModal('modal-upscale');
      if (state.screen !== 'studio') {
        showScreen('studio');
      }
      ensurePolling();
    } else if (state.sessionPhase === 'capturing') {
      ensurePolling();
    } else {
      closeModal('modal-upscale');
      stopPolling();
    }
  }

  async function startCaptureSession() {
    if (!state.selectedTemplate) {
      showToast('Pilih template terlebih dahulu.', 'error');
      return;
    }
    try {
      const payload = {
        template_id: state.selectedTemplate.id,
        timer_seconds: state.timerSeconds,
        owner_name: ($('studio-owner-input').value || '').trim(),
        challenge_mode: $('studio-challenge-check').checked,
        ...(state.selectedCamera !== null ? { camera_index: state.selectedCamera } : {}),
      };
      const s = await apiPost('/api/session/start', payload);
      applySessionState(s);
      ensurePolling();
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  async function cancelCaptureSession() {
    try {
      const s = await apiPost('/api/session/cancel');
      applySessionState(s);
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  // ── Upscale Modal ────────────────────────────────────────────────────
  function renderUpscaleModal(s) {
    const strip = $('upscale-raw-strip');
    strip.innerHTML = '';
    for (const url of s.raw_photos || []) {
      const img = document.createElement('img');
      img.src = url;
      img.alt = 'Foto mentah';
      strip.appendChild(img);
    }
  }

  async function chooseUpscale(scale) {
    try {
      $('upscale-picker-view').style.display = 'none';
      $('upscale-loading-view').style.display = 'flex';
      $('upscale-loading-text').textContent =
        scale === 1 ? 'Menyusun template foto...' : `Menjalankan AI FSRCNN ${scale}x...`;
      const s = await apiPost('/api/upscale/confirm', { scale });
      applySessionState(s);
      ensurePolling();
    } catch (err) {
      showToast(err.message, 'error');
      $('upscale-picker-view').style.display = 'block';
      $('upscale-loading-view').style.display = 'none';
    }
  }

  // ── Result Preview Screen ────────────────────────────────────────────
  function renderResultScreen(s) {
    if (s.composite_url) {
      $('result-composite-img').src = s.composite_url;
    }
    const gifEl = $('result-gif-img');
    if (s.gif_url) {
      gifEl.src = s.gif_url;
      gifEl.style.display = 'block';
    } else {
      gifEl.style.display = 'none';
    }

    const tplName = s.template ? s.template.name : 'FotoSkuy';
    $('result-meta-badge').textContent = `${tplName} · ${s.selected_scale || 1}x`;

    const strip = $('result-retake-strip');
    strip.innerHTML = '';
    (s.raw_photos || []).forEach((url, idx) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'retake-thumb-btn';
      btn.innerHTML = `
        <img src="${url}" alt="Foto ${idx + 1}" />
        <span class="retake-thumb-label">Ulang Foto ${idx + 1}</span>
      `;
      btn.addEventListener('click', () => triggerRetakeOne(idx));
      strip.appendChild(btn);
    });
  }

  async function triggerRetakeOne(idx) {
    try {
      const s = await apiPost('/api/retake/one', { index: idx });
      applySessionState(s);
      ensurePolling();
    } catch (err) {
      showToast(err.message, 'error');
    }
  }

  // ── QR Download Modal ────────────────────────────────────────────────
  async function openQrModal(force = false) {
    openModal('modal-qr');
    $('qr-loading').style.display = 'flex';
    $('qr-content').style.display = 'none';
    $('qr-error').style.display = 'none';

    try {
      const data = await apiPost('/api/upload/qr', { force });
      state.qrUrl = data.landing_url || data.photo_url || '';
      $('qr-img').src = data.qr_data_url || data.qr_url || '';
      $('qr-owner-pill').textContent = `Sesi: ${data.owner_name || 'guest'}`;
      $('qr-url-box').textContent = state.qrUrl;
      const warn = $('qr-warning');
      if (data.warning) {
        warn.textContent = data.warning;
        warn.style.display = 'block';
      } else {
        warn.style.display = 'none';
      }
      $('qr-loading').style.display = 'none';
      $('qr-content').style.display = 'flex';
    } catch (err) {
      $('qr-loading').style.display = 'none';
      $('qr-error').style.display = 'flex';
      $('qr-error-text').textContent = err.message;
    }
  }

  // ── Print Modal ──────────────────────────────────────────────────────
  async function openPrintModal() {
    openModal('modal-print');
    $('print-feedback').textContent = '';
    await refreshPrinters();
  }

  async function refreshPrinters() {
    const sel = $('print-printer-select');
    sel.innerHTML = '<option value="">Memindai printer...</option>';
    try {
      const data = await apiGet('/api/printers');
      const list = data.printers || [];
      sel.innerHTML = '';
      if (!list.length) {
        sel.innerHTML = '<option value="">Tidak ada printer terdeteksi</option>';
        $('btn-print-submit').disabled = true;
        return;
      }
      for (const name of list) {
        const opt = document.createElement('option');
        opt.value = name;
        opt.textContent = name === data.default ? `${name} (Default)` : name;
        if (name === data.default) opt.selected = true;
        sel.appendChild(opt);
      }
      $('btn-print-submit').disabled = false;
    } catch (err) {
      sel.innerHTML = '<option value="">Gagal membaca printer</option>';
      $('print-feedback').textContent = err.message;
    }
  }

  async function submitPrint() {
    const printer = $('print-printer-select').value;
    const copies = Math.max(1, Math.min(10, parseInt($('print-copies-input').value, 10) || 1));
    const btn = $('btn-print-submit');
    btn.disabled = true;
    $('print-feedback').textContent = 'Mengirim antrean cetak ke printer Windows...';
    try {
      const res = await apiPost('/api/print', { printer_name: printer, copies });
      showToast(`Berhasil dicetak ke ${res.printer} (${res.copies} lembar)`, 'success');
      closeModal('modal-print');
    } catch (err) {
      $('print-feedback').textContent = err.message;
      showToast(err.message, 'error');
    } finally {
      btn.disabled = false;
    }
  }

  // ── Interactive HTML5 Canvas Sticker & Custom Image Editor ───────────
  const editor = {
    baseImg: null,
    items: [], // { img, x, y, baseSize, scale, rot } in image pixel coords
    selectedIdx: -1,
    dragging: false,
    dragOffsetX: 0,
    dragOffsetY: 0,
    canvas: null,
    ctx: null,
  };

  async function loadStickersOnce() {
    if (state.stickers.length) return;
    try {
      const data = await apiGet('/api/stickers');
      state.stickers = data.stickers || [];
      const grid = $('editor-sticker-grid');
      grid.innerHTML = '';
      for (const st of state.stickers) {
        const btn = document.createElement('button');
        btn.type = 'button';
        btn.className = 'sticker-item-btn';
        btn.title = st.label;
        btn.innerHTML = `<img src="${st.url}" alt="${escapeHtml(st.label)}" />`;
        btn.addEventListener('click', () => addEditorImage(st.url));
        grid.appendChild(btn);
      }
    } catch {
      // ignore
    }
  }

  async function openPhotoEditor() {
    const url = state.lastState?.composite_url;
    if (!url) {
      showToast('Belum ada hasil foto untuk diedit.', 'error');
      return;
    }
    await loadStickersOnce();
    openModal('modal-editor');

    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      editor.baseImg = img;
      editor.items = [];
      editor.selectedIdx = -1;
      editor.canvas = $('editor-canvas');
      editor.ctx = editor.canvas.getContext('2d');
      editor.canvas.width = img.naturalWidth;
      editor.canvas.height = img.naturalHeight;
      syncEditorSliders();
      drawEditorCanvas();
    };
    img.src = url;
  }

  function addEditorImage(src) {
    if (!editor.baseImg) return;
    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      const baseSize = Math.round(Math.min(editor.baseImg.naturalWidth, editor.baseImg.naturalHeight) * 0.24);
      editor.items.push({
        img,
        x: editor.baseImg.naturalWidth * 0.5,
        y: editor.baseImg.naturalHeight * 0.5,
        baseSize,
        scale: 1,
        rot: 0,
      });
      editor.selectedIdx = editor.items.length - 1;
      syncEditorSliders();
      drawEditorCanvas();
    };
    img.src = src;
  }

  function syncEditorSliders() {
    const it = editor.items[editor.selectedIdx];
    const scaleRange = $('editor-scale-range');
    const rotRange = $('editor-rot-range');
    if (!it) {
      scaleRange.value = '100';
      rotRange.value = '0';
      $('editor-scale-val').textContent = '100%';
      $('editor-rot-val').textContent = '0°';
      return;
    }
    const pct = Math.round(it.scale * 100);
    scaleRange.value = String(pct);
    rotRange.value = String(Math.round(it.rot));
    $('editor-scale-val').textContent = `${pct}%`;
    $('editor-rot-val').textContent = `${Math.round(it.rot)}°`;
  }

  function drawEditorCanvas(forExport = false) {
    if (!editor.ctx || !editor.baseImg) return;
    const ctx = editor.ctx;
    const c = editor.canvas;
    ctx.clearRect(0, 0, c.width, c.height);
    ctx.drawImage(editor.baseImg, 0, 0, c.width, c.height);

    editor.items.forEach((it, idx) => {
      const ratio = it.img.naturalWidth / Math.max(1, it.img.naturalHeight);
      const drawW = it.baseSize * it.scale * (ratio >= 1 ? 1 : ratio);
      const drawH = it.baseSize * it.scale * (ratio >= 1 ? 1 / ratio : 1);

      ctx.save();
      ctx.translate(it.x, it.y);
      ctx.rotate((it.rot * Math.PI) / 180);
      ctx.drawImage(it.img, -drawW / 2, -drawH / 2, drawW, drawH);

      if (!forExport && idx === editor.selectedIdx) {
        ctx.strokeStyle = '#38BDF8';
        ctx.lineWidth = Math.max(3, c.width * 0.004);
        ctx.setLineDash([10, 8]);
        ctx.strokeRect(-drawW / 2 - 6, -drawH / 2 - 6, drawW + 12, drawH + 12);
      }
      ctx.restore();
    });
  }

  function canvasPointerPos(canvas, evt) {
    const rect = canvas.getBoundingClientRect();
    const scaleX = canvas.width / Math.max(1, rect.width);
    const scaleY = canvas.height / Math.max(1, rect.height);
    return {
      x: (evt.clientX - rect.left) * scaleX,
      y: (evt.clientY - rect.top) * scaleY,
    };
  }

  function initEditorPointerEvents() {
    const canvas = $('editor-canvas');
    canvas.addEventListener('pointerdown', (e) => {
      if (!editor.baseImg) return;
      const p = canvasPointerPos(canvas, e);
      let hit = -1;
      for (let i = editor.items.length - 1; i >= 0; i--) {
        const it = editor.items[i];
        const half = (it.baseSize * it.scale) * 0.55;
        if (Math.abs(p.x - it.x) <= half && Math.abs(p.y - it.y) <= half) {
          hit = i;
          break;
        }
      }
      editor.selectedIdx = hit;
      syncEditorSliders();
      if (hit >= 0) {
        editor.dragging = true;
        editor.dragOffsetX = p.x - editor.items[hit].x;
        editor.dragOffsetY = p.y - editor.items[hit].y;
        canvas.setPointerCapture(e.pointerId);
      }
      drawEditorCanvas();
    });

    canvas.addEventListener('pointermove', (e) => {
      if (!editor.dragging || editor.selectedIdx < 0) return;
      const p = canvasPointerPos(canvas, e);
      const it = editor.items[editor.selectedIdx];
      it.x = p.x - editor.dragOffsetX;
      it.y = p.y - editor.dragOffsetY;
      drawEditorCanvas();
    });

    const stopDrag = () => {
      editor.dragging = false;
    };
    canvas.addEventListener('pointerup', stopDrag);
    canvas.addEventListener('pointercancel', stopDrag);
  }

  async function savePhotoEditor() {
    if (!editor.baseImg) return;
    drawEditorCanvas(true);
    const dataUrl = editor.canvas.toDataURL('image/jpeg', 0.95);
    drawEditorCanvas(false);
    const btn = $('btn-editor-save');
    btn.disabled = true;
    try {
      const s = await apiPost('/api/preview/save-edit', { image_data: dataUrl });
      applySessionState(s);
      if (s.composite_url) {
        $('result-composite-img').src = s.composite_url;
      }
      showToast('Edit stiker berhasil disimpan!', 'success');
      closeModal('modal-editor');
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      btn.disabled = false;
    }
  }

  // ── Template Studio (Custom Template Creator) ────────────────────────
  const ts = {
    width: 600,
    height: 1800,
    bgImg: null,
    slots: [], // { x, y, width, height }
    selectedIdx: -1,
    dragMode: null, // 'move' | 'resize'
    dragStart: null,
    origSlot: null,
    canvas: null,
    ctx: null,
  };

  function openTemplateStudio() {
    openModal('modal-template-studio');
    ts.canvas = $('ts-canvas');
    ts.ctx = ts.canvas.getContext('2d');
    ts.width = parseInt($('ts-width-input').value, 10) || 600;
    ts.height = parseInt($('ts-height-input').value, 10) || 1800;
    if (!ts.slots.length) {
      applyAutoSlots(4);
    } else {
      drawTsCanvas();
      renderTsSlotList();
    }
  }

  function applyAutoSlots(preset) {
    const w = ts.width;
    const h = ts.height;
    const padX = Math.round(w * 0.08);
    const padTop = Math.round(h * 0.06);
    const padBot = Math.round(h * 0.14);
    ts.slots = [];

    if (preset === '2x2') {
      const gap = Math.round(w * 0.05);
      const sw = Math.round((w - padX * 2 - gap) / 2);
      const sh = Math.round((h - padTop - padBot - gap) / 2);
      for (let r = 0; r < 2; r++) {
        for (let c = 0; c < 2; c++) {
          ts.slots.push({
            x: padX + c * (sw + gap),
            y: padTop + r * (sh + gap),
            width: sw,
            height: sh,
          });
        }
      }
    } else {
      const count = Number(preset) || 3;
      const gap = Math.round(h * 0.025);
      const sw = w - padX * 2;
      const sh = Math.round((h - padTop - padBot - gap * (count - 1)) / count);
      for (let i = 0; i < count; i++) {
        ts.slots.push({
          x: padX,
          y: padTop + i * (sh + gap),
          width: sw,
          height: sh,
        });
      }
    }
    ts.selectedIdx = 0;
    renderTsSlotList();
    drawTsCanvas();
  }

  function drawCoverImage(ctx, img, w, h) {
    const ir = img.naturalWidth / Math.max(1, img.naturalHeight);
    const cr = w / Math.max(1, h);
    let sx = 0, sy = 0, sw = img.naturalWidth, sh = img.naturalHeight;
    if (ir > cr) {
      sw = img.naturalHeight * cr;
      sx = (img.naturalWidth - sw) / 2;
    } else {
      sh = img.naturalWidth / cr;
      sy = (img.naturalHeight - sh) / 2;
    }
    ctx.drawImage(img, sx, sy, sw, sh, 0, 0, w, h);
  }

  function drawTsCanvas(exportBgOnly = false) {
    if (!ts.ctx || !ts.canvas) return;
    ts.canvas.width = ts.width;
    ts.canvas.height = ts.height;
    const ctx = ts.ctx;
    ctx.clearRect(0, 0, ts.width, ts.height);

    if (ts.bgImg) {
      drawCoverImage(ctx, ts.bgImg, ts.width, ts.height);
    } else {
      const g = ctx.createLinearGradient(0, 0, ts.width, ts.height);
      g.addColorStop(0, '#17346E');
      g.addColorStop(1, '#081226');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, ts.width, ts.height);
    }

    if (exportBgOnly) return;

    const handleSize = Math.max(22, Math.round(Math.min(ts.width, ts.height) * 0.04));
    ts.slots.forEach((s, idx) => {
      const selected = idx === ts.selectedIdx;
      ctx.fillStyle = 'rgba(7, 16, 34, 0.72)';
      ctx.fillRect(s.x, s.y, s.width, s.height);

      ctx.strokeStyle = selected ? '#38BDF8' : 'rgba(148, 184, 255, 0.55)';
      ctx.lineWidth = Math.max(4, Math.round(ts.width * 0.007));
      ctx.strokeRect(s.x, s.y, s.width, s.height);

      ctx.fillStyle = '#F8FAFC';
      ctx.font = `700 ${Math.max(24, Math.round(ts.width * 0.05))}px "Plus Jakarta Sans", sans-serif`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(`Slot ${idx + 1}`, s.x + s.width / 2, s.y + s.height / 2);

      // Resize handle bottom-right
      ctx.fillStyle = selected ? '#38BDF8' : 'rgba(148, 184, 255, 0.7)';
      ctx.fillRect(s.x + s.width - handleSize, s.y + s.height - handleSize, handleSize, handleSize);
    });
  }

  function renderTsSlotList() {
    const list = $('ts-slot-list');
    list.innerHTML = '';
    ts.slots.forEach((s, idx) => {
      const row = document.createElement('div');
      row.className = `slot-list-item ${idx === ts.selectedIdx ? 'selected' : ''}`;
      row.innerHTML = `
        <span><strong>Slot ${idx + 1}</strong> (${Math.round(s.width)}×${Math.round(s.height)})</span>
        <button type="button" class="btn-small-danger" data-del="${idx}">✕</button>
      `;
      row.addEventListener('click', (e) => {
        if (e.target.dataset.del !== undefined) {
          ts.slots.splice(Number(e.target.dataset.del), 1);
          ts.selectedIdx = Math.min(ts.selectedIdx, ts.slots.length - 1);
        } else {
          ts.selectedIdx = idx;
        }
        renderTsSlotList();
        drawTsCanvas();
      });
      list.appendChild(row);
    });
  }

  function initTsPointerEvents() {
    const canvas = $('ts-canvas');
    canvas.addEventListener('pointerdown', (e) => {
      const p = canvasPointerPos(canvas, e);
      const handleSize = Math.max(30, Math.round(Math.min(ts.width, ts.height) * 0.06));
      let hit = -1;
      let mode = null;
      for (let i = ts.slots.length - 1; i >= 0; i--) {
        const s = ts.slots[i];
        if (
          p.x >= s.x + s.width - handleSize &&
          p.x <= s.x + s.width + 12 &&
          p.y >= s.y + s.height - handleSize &&
          p.y <= s.y + s.height + 12
        ) {
          hit = i;
          mode = 'resize';
          break;
        }
        if (p.x >= s.x && p.x <= s.x + s.width && p.y >= s.y && p.y <= s.y + s.height) {
          hit = i;
          mode = 'move';
          break;
        }
      }
      ts.selectedIdx = hit;
      ts.dragMode = mode;
      if (hit >= 0) {
        ts.dragStart = p;
        ts.origSlot = { ...ts.slots[hit] };
        canvas.setPointerCapture(e.pointerId);
      }
      renderTsSlotList();
      drawTsCanvas();
    });

    canvas.addEventListener('pointermove', (e) => {
      if (!ts.dragMode || ts.selectedIdx < 0) return;
      const p = canvasPointerPos(canvas, e);
      const dx = p.x - ts.dragStart.x;
      const dy = p.y - ts.dragStart.y;
      const s = ts.slots[ts.selectedIdx];
      if (ts.dragMode === 'move') {
        s.x = Math.max(0, Math.min(ts.width - s.width, Math.round(ts.origSlot.x + dx)));
        s.y = Math.max(0, Math.min(ts.height - s.height, Math.round(ts.origSlot.y + dy)));
      } else if (ts.dragMode === 'resize') {
        s.width = Math.max(80, Math.min(ts.width - s.x, Math.round(ts.origSlot.width + dx)));
        s.height = Math.max(80, Math.min(ts.height - s.y, Math.round(ts.origSlot.height + dy)));
      }
      drawTsCanvas();
    });

    const endDrag = () => {
      if (ts.dragMode) {
        ts.dragMode = null;
        renderTsSlotList();
      }
    };
    canvas.addEventListener('pointerup', endDrag);
    canvas.addEventListener('pointercancel', endDrag);
  }

  async function saveCustomTemplate() {
    const name = ($('ts-name-input').value || '').trim();
    if (!name) {
      showToast('Isi nama template terlebih dahulu.', 'error');
      $('ts-name-input').focus();
      return;
    }
    if (!ts.slots.length) {
      showToast('Tambahkan minimal 1 slot foto.', 'error');
      return;
    }

    drawTsCanvas(true);
    const bgDataUrl = ts.canvas.toDataURL('image/png');
    drawTsCanvas(false);

    const btn = $('btn-ts-save');
    btn.disabled = true;
    try {
      await apiPost('/api/templates/create', {
        name,
        width: ts.width,
        height: ts.height,
        background_data: bgDataUrl,
        slots: ts.slots,
      });
      showToast(`Template "${name}" berhasil disimpan!`, 'success');
      closeModal('modal-template-studio');
      $('ts-name-input').value = '';
      await loadTemplates();
    } catch (err) {
      showToast(err.message, 'error');
    } finally {
      btn.disabled = false;
    }
  }

  // ── Keyboard Shortcuts ───────────────────────────────────────────────
  function isTypingInField(target) {
    if (!target) return false;
    const tag = (target.tagName || '').toUpperCase();
    return tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT';
  }

  function bindKeyboard() {
    window.addEventListener('keydown', (e) => {
      if (e.key === 'F11') {
        e.preventDefault();
        if (window.pywebview?.api?.toggle_fullscreen) {
          window.pywebview.api.toggle_fullscreen();
        } else if (!document.fullscreenElement) {
          document.documentElement.requestFullscreen?.().catch(() => {});
        } else {
          document.exitFullscreen?.().catch(() => {});
        }
        return;
      }

      if (e.key === 'Escape') {
        if (anyModalOpen()) {
          if ($('modal-upscale').classList.contains('open')) {
            if (state.sessionPhase === 'upscale') {
              cancelCaptureSession();
            }
            return;
          }
          document.querySelectorAll('.modal-backdrop.open').forEach((m) => m.classList.remove('open'));
          return;
        }
        if (state.screen === 'studio') {
          if (['capturing', 'retaking'].includes(state.sessionPhase)) {
            cancelCaptureSession();
          } else {
            showScreen('preview-template');
          }
        } else if (state.screen === 'preview-template') {
          showScreen('templates');
        } else if (state.screen === 'templates') {
          showScreen('home');
        }
        return;
      }

      if (anyModalOpen() || isTypingInField(e.target)) return;

      if (state.screen === 'preview-template' && e.key === 'Enter') {
        e.preventDefault();
        useSelectedTemplate();
        return;
      }

      if (state.screen === 'studio') {
        const lower = e.key.toLowerCase();
        if (e.code === 'Space') {
          e.preventDefault();
          if (state.sessionPhase === 'idle') startCaptureSession();
        } else if (lower === 'f' || lower === 'm' || lower === 's') {
          e.preventDefault();
          apiPost('/api/session/key', { key: lower })
            .then((res) => {
              if (res.action === 'filter') {
                updateFilterUI(res.filter_idx, res.filter_name);
                showToast(`Filter: ${res.filter_name}`);
              } else if (res.action === 'meme_toggle') {
                showToast(res.meme_mode ? 'Face Sticker: Aktif' : 'Face Sticker: Nonaktif');
              } else if (res.action === 'meme_cycle') {
                showToast('Face Sticker diganti');
              }
            })
            .catch(() => {});
        }
      }
    });
  }

  // ── Event Wiring ─────────────────────────────────────────────────────
  function bindEvents() {
    // Home CTA cards
    $('btn-home-solo').addEventListener('click', () => {
      state.mode = 'solo';
      updateModeBadges();
      showScreen('templates');
      loadTemplates();
    });
    $('btn-home-group').addEventListener('click', () => {
      state.mode = 'together';
      updateModeBadges();
      showScreen('templates');
      loadTemplates();
    });

    // Templates Screen
    $('btn-tpl-back').addEventListener('click', () => showScreen('home'));
    $('tpl-search-input').addEventListener('input', (e) => {
      state.searchQuery = e.target.value;
      $('tpl-search-clear').classList.toggle('visible', !!state.searchQuery);
      renderTemplates();
    });
    $('tpl-search-clear').addEventListener('click', () => {
      state.searchQuery = '';
      $('tpl-search-input').value = '';
      $('tpl-search-clear').classList.remove('visible');
      renderTemplates();
    });
    $('tpl-category-pills').addEventListener('click', (e) => {
      const btn = e.target.closest('.cat-pill');
      if (!btn) return;
      state.selectedCategory = btn.dataset.cat || 'Semua';
      document.querySelectorAll('.cat-pill').forEach((b) => b.classList.toggle('active', b === btn));
      renderTemplates();
    });

    // Template Preview Screen
    $('btn-preview-tpl-back').addEventListener('click', () => showScreen('templates'));
    $('btn-use-template').addEventListener('click', useSelectedTemplate);

    // Pro Studio Screen
    $('btn-studio-back').addEventListener('click', () => {
      if (['capturing', 'retaking'].includes(state.sessionPhase)) return;
      showScreen('preview-template');
    });
    $('studio-camera-select').addEventListener('change', (e) => {
      state.selectedCamera = parseInt(e.target.value, 10) || 0;
      apiPost('/api/camera/select', { camera_index: state.selectedCamera })
        .then((s) => applySessionState(s))
        .catch(() => {});
    });
    $('studio-quick-filters').addEventListener('click', (e) => {
      const btn = e.target.closest('.qfilter-pill');
      if (!btn) return;
      selectFilter(parseInt(btn.dataset.filter, 10) || 0);
    });
    document.querySelectorAll('.timer-pill').forEach((btn) => {
      btn.addEventListener('click', () => setTimerSeconds(btn.dataset.timer));
    });
    $('btn-timer-minus').addEventListener('click', () => setTimerSeconds(state.timerSeconds - 1));
    $('btn-timer-plus').addEventListener('click', () => setTimerSeconds(state.timerSeconds + 1));
    $('studio-timer-input').addEventListener('change', (e) => setTimerSeconds(e.target.value));
    $('btn-studio-start').addEventListener('click', startCaptureSession);
    $('btn-studio-cancel').addEventListener('click', cancelCaptureSession);
    $('btn-studio-edit').addEventListener('click', openPhotoEditor);
    $('btn-studio-shortcuts').addEventListener('click', () => openModal('modal-shortcuts'));
    $('btn-shortcuts-close').addEventListener('click', () => closeModal('modal-shortcuts'));

    // Upscale Modal
    document.querySelectorAll('.upscale-option').forEach((btn) => {
      btn.addEventListener('click', () => chooseUpscale(Number(btn.dataset.scale)));
    });
    $('btn-upscale-cancel').addEventListener('click', cancelCaptureSession);

    // Result Preview Screen (Exact 4 bottom buttons + Edit)
    $('btn-result-edit').addEventListener('click', openPhotoEditor);
    $('btn-result-download').addEventListener('click', () => openQrModal(false));
    $('btn-result-print').addEventListener('click', openPrintModal);
    $('btn-result-retake-all').addEventListener('click', async () => {
      document.querySelectorAll('.modal-backdrop.open').forEach((m) => m.classList.remove('open'));
      await apiPost('/api/session/finish', { clear_result: true }).catch(() => {});
      state.sessionPhase = 'idle';
      showScreen('studio');
    });
    $('btn-result-done').addEventListener('click', async () => {
      document.querySelectorAll('.modal-backdrop.open').forEach((m) => m.classList.remove('open'));
      await apiPost('/api/session/finish', { clear_result: true }).catch(() => {});
      state.sessionPhase = 'idle';
      showScreen('home');
    });

    // QR Modal
    $('btn-qr-close').addEventListener('click', () => closeModal('modal-qr'));
    $('btn-qr-back').addEventListener('click', () => closeModal('modal-qr'));
    $('btn-qr-done').addEventListener('click', async () => {
      closeModal('modal-qr');
      await apiPost('/api/session/finish', { clear_result: true }).catch(() => {});
      state.sessionPhase = 'idle';
      showScreen('home');
    });
    $('btn-qr-retry').addEventListener('click', () => openQrModal(true));
    $('btn-qr-reupload').addEventListener('click', () => openQrModal(true));
    $('btn-qr-copy').addEventListener('click', async () => {
      if (!state.qrUrl) return;
      try {
        await navigator.clipboard.writeText(state.qrUrl);
        showToast('Link berhasil disalin!', 'success');
      } catch {
        showToast('Gagal menyalin link.', 'error');
      }
    });
    $('btn-qr-open').addEventListener('click', () => {
      if (!state.qrUrl) return;
      if (window.pywebview?.api?.open_external_url) {
        window.pywebview.api.open_external_url(state.qrUrl);
      } else {
        apiPost('/api/open-url', { url: state.qrUrl }).catch(() => {});
      }
    });

    // Print Modal
    $('btn-print-close').addEventListener('click', () => closeModal('modal-print'));
    $('btn-print-cancel').addEventListener('click', () => closeModal('modal-print'));
    $('btn-print-refresh').addEventListener('click', refreshPrinters);
    $('btn-copies-minus').addEventListener('click', () => {
      const inp = $('print-copies-input');
      inp.value = String(Math.max(1, (parseInt(inp.value, 10) || 1) - 1));
    });
    $('btn-copies-plus').addEventListener('click', () => {
      const inp = $('print-copies-input');
      inp.value = String(Math.min(10, (parseInt(inp.value, 10) || 1) + 1));
    });
    $('btn-print-submit').addEventListener('click', submitPrint);

    // Sticker Editor Modal
    $('btn-editor-close').addEventListener('click', () => closeModal('modal-editor'));
    $('btn-editor-cancel').addEventListener('click', () => closeModal('modal-editor'));
    $('btn-editor-save').addEventListener('click', savePhotoEditor);
    $('editor-custom-file').addEventListener('change', (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => addEditorImage(String(reader.result || ''));
      reader.readAsDataURL(file);
      e.target.value = '';
    });
    $('editor-scale-range').addEventListener('input', (e) => {
      const pct = Number(e.target.value);
      $('editor-scale-val').textContent = `${pct}%`;
      const it = editor.items[editor.selectedIdx];
      if (it) {
        it.scale = pct / 100;
        drawEditorCanvas();
      }
    });
    $('editor-rot-range').addEventListener('input', (e) => {
      const deg = Number(e.target.value);
      $('editor-rot-val').textContent = `${deg}°`;
      const it = editor.items[editor.selectedIdx];
      if (it) {
        it.rot = deg;
        drawEditorCanvas();
      }
    });
    $('btn-editor-del-item').addEventListener('click', () => {
      if (editor.selectedIdx < 0) return;
      editor.items.splice(editor.selectedIdx, 1);
      editor.selectedIdx = Math.min(editor.selectedIdx, editor.items.length - 1);
      syncEditorSliders();
      drawEditorCanvas();
    });
    $('btn-editor-clear').addEventListener('click', () => {
      editor.items = [];
      editor.selectedIdx = -1;
      syncEditorSliders();
      drawEditorCanvas();
    });

    // Template Studio Modal
    $('btn-ts-close').addEventListener('click', () => closeModal('modal-template-studio'));
    $('btn-ts-cancel').addEventListener('click', () => closeModal('modal-template-studio'));
    $('btn-ts-save').addEventListener('click', saveCustomTemplate);
    document.querySelectorAll('.preset-btn').forEach((btn) => {
      btn.addEventListener('click', () => {
        document.querySelectorAll('.preset-btn').forEach((b) => b.classList.toggle('active', b === btn));
        ts.width = Number(btn.dataset.w);
        ts.height = Number(btn.dataset.h);
        $('ts-width-input').value = String(ts.width);
        $('ts-height-input').value = String(ts.height);
        applyAutoSlots(ts.width >= 1100 ? '2x2' : ts.height >= 1700 ? 4 : 3);
      });
    });
    for (const inpId of ['ts-width-input', 'ts-height-input']) {
      $(inpId).addEventListener('change', () => {
        ts.width = Math.max(300, Math.min(3600, parseInt($('ts-width-input').value, 10) || 600));
        ts.height = Math.max(300, Math.min(4800, parseInt($('ts-height-input').value, 10) || 1800));
        drawTsCanvas();
      });
    }
    $('ts-bg-file').addEventListener('change', (e) => {
      const file = e.target.files?.[0];
      if (!file) return;
      const reader = new FileReader();
      reader.onload = () => {
        const img = new Image();
        img.onload = () => {
          ts.bgImg = img;
          $('ts-bg-status').textContent = `Gambar aktif: ${file.name} (${img.naturalWidth}×${img.naturalHeight})`;
          drawTsCanvas();
        };
        img.src = String(reader.result || '');
      };
      reader.readAsDataURL(file);
    });
    $('btn-ts-add-slot').addEventListener('click', () => {
      const sw = Math.round(ts.width * 0.72);
      const sh = Math.round(ts.height * 0.22);
      ts.slots.push({
        x: Math.round((ts.width - sw) / 2),
        y: Math.round((ts.height - sh) / 2),
        width: sw,
        height: sh,
      });
      ts.selectedIdx = ts.slots.length - 1;
      renderTsSlotList();
      drawTsCanvas();
    });
    $('btn-ts-auto3').addEventListener('click', () => applyAutoSlots(3));
    $('btn-ts-auto4').addEventListener('click', () => applyAutoSlots(4));
    $('btn-ts-auto2x2').addEventListener('click', () => applyAutoSlots('2x2'));

    initEditorPointerEvents();
    initTsPointerEvents();
    bindKeyboard();
  }

  // ── Bootstrap ────────────────────────────────────────────────────────
  async function boot() {
    bindEvents();
    setTimerSeconds(6);
    await loadTemplates();
    loadCameras();

    const hash = (window.location.hash || '').replace(/^#/, '').toLowerCase();
    if (hash === 'templates') {
      updateModeBadges();
      showScreen('templates');
    } else if (hash === 'preview' && state.templates.length) {
      openTemplatePreview(state.templates[0]);
    } else if (hash === 'studio' && state.templates.length) {
      const tpl = state.templates.find((t) => t.id === 'air') || state.templates[0];
      state.selectedTemplate = tpl;
      syncStudioTemplateCard(tpl);
      showScreen('studio');
    } else if (hash === 'template-studio') {
      updateModeBadges();
      showScreen('templates');
      openTemplateStudio();
    } else if (hash === 'qr-preview') {
      openModal('modal-qr');
      $('qr-loading').style.display = 'none';
      $('qr-content').style.display = 'flex';
      $('qr-owner-pill').textContent = 'Sesi: guest';
      $('qr-url-box').textContent = 'https://fotoskuy.vercel.app/?s=demo12345';
      $('qr-img').src = '/assets/fotoskuy_icon.png';
    }
  }

  document.addEventListener('DOMContentLoaded', boot);
})();
