/* SiteGuard Operations Console */
'use strict';

const API = '/api/v1';
let selectedCameraId = null;
let ws = null;
let alarmEnabled = false;
let lastAlarmAt = 0;
let currentUser = null;
let drawingZone = false;
let zonePoints = [];
let pendingDeleteCamId = null;
let timeseriesChart = null;
let typesChart = null;

let camerasCache = [];
let cameraFleetTimer = null;

const TAB_TITLES = {
  live: 'Live Monitor',
  lab: 'Upload Inspector',
  analytics: 'Analytics & Reports',
  violations: 'Incident Log',
  system: 'Engine & Telemetry',
};

// ── Helpers ──────────────────────────────────────────────────────────────────
function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;');
}
function getCookie(name) {
  const prefix = `${name}=`;
  const parts = document.cookie.split(';');
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(prefix)) {
      return decodeURIComponent(trimmed.slice(prefix.length));
    }
  }
  return '';
}

function csrfHeaders(extra = {}, method = 'GET') {
  const h = { ...extra };
  if (!['GET', 'HEAD', 'OPTIONS'].includes(method.toUpperCase())) {
    const csrf = getCookie('siteguard_csrf');
    if (csrf) h['X-CSRF-Token'] = csrf;
  }
  return h;
}

async function apiFetch(path, opts = {}) {
  const method = (opts.method || 'GET').toUpperCase();
  const res = await fetch(`${API}${path}`, {
    ...opts,
    credentials: 'same-origin',
    cache: 'no-store',
    headers: csrfHeaders(opts.headers || {}, method),
  });
  if (res.status === 401 && !location.pathname.startsWith('/login')) {
    clearSensitiveUI();
    location.replace(`/login?next=${encodeURIComponent(location.pathname)}`);
  }
  return res;
}

function clearSensitiveUI() {
  if (ws) { ws.close(); ws = null; }
  const img = document.getElementById('stream-img');
  if (img) {
    img.src = '';
    img.classList.add('hidden');
  }
  const placeholder = document.getElementById('stream-placeholder');
  if (placeholder) placeholder.classList.remove('hidden');
  const workers = document.getElementById('workers-tbody');
  if (workers) workers.innerHTML = '';
  const violations = document.getElementById('violations-tbody');
  if (violations) violations.innerHTML = '';
  const telemetry = document.getElementById('telemetry-tbody');
  if (telemetry) telemetry.innerHTML = '';
}

function toast(msg, kind = 'info') {
  const box = document.getElementById('toast-box');
  const el = document.createElement('div');
  const styles = {
    info: 'bg-gray-900 text-white border-gray-800',
    success: 'bg-emerald-900 text-white border-emerald-700',
    error: 'bg-red-900 text-white border-red-700',
  };
  el.className = `rounded-md border px-3.5 py-2 text-xs font-medium shadow-md ${styles[kind] || styles.info}`;
  el.textContent = msg;
  box.appendChild(el);
  setTimeout(() => el.remove(), 3500);
}

function boolIcon(ok, warnOnly = false) {
  if (ok) {
    return '<span class="inline-flex items-center gap-1 text-emerald-700 font-medium"><svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><polyline points="20 6 9 17 4 12"/></svg>Yes</span>';
  }
  const color = warnOnly ? 'text-amber-700' : 'text-red-700';
  return `<span class="inline-flex items-center gap-1 ${color} font-medium"><svg class="w-3.5 h-3.5" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><line x1="18" y1="6" x2="6" y2="18"/><line x1="6" y1="6" x2="18" y2="18"/></svg>No</span>`;
}

function playBeep() {
  if (!alarmEnabled || Date.now() - lastAlarmAt < 4000) return;
  lastAlarmAt = Date.now();
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = 'triangle';
    osc.frequency.value = 880;
    gain.gain.value = 0.08;
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.18);
  } catch {}
}

// ── Navigation & Responsive Drawer ───────────────────────────────────────────
const sideRail = document.getElementById('side-rail');
document.getElementById('btn-open-rail').addEventListener('click', () => sideRail.classList.add('mobile-open'));
document.getElementById('btn-close-rail').addEventListener('click', () => sideRail.classList.remove('mobile-open'));

document.querySelectorAll('.nav-item[data-tab]').forEach(btn => {
  btn.addEventListener('click', () => {
    document.querySelectorAll('.nav-item[data-tab]').forEach(b => b.classList.remove('active'));
    document.querySelectorAll('.tab-panel').forEach(p => p.classList.add('hidden'));
    btn.classList.add('active');
    const tab = btn.dataset.tab;
    document.getElementById(`tab-${tab}`).classList.remove('hidden');
    document.getElementById('page-title').textContent = TAB_TITLES[tab] || 'SiteGuard';
    sideRail.classList.remove('mobile-open');
    if (tab === 'analytics') loadAnalytics();
    if (tab === 'violations') loadViolations();
    if (tab === 'system') loadTelemetry();
  });
});

// ── Health & Open Incident Count ─────────────────────────────────────────────
async function pollHealth() {
  const dot = document.getElementById('health-dot');
  const txt = document.getElementById('health-text');
  try {
    const [hRes, sumRes] = await Promise.all([
      apiFetch('/health'),
      apiFetch('/analytics/summary'),
    ]);
    const d = await hRes.json();
    const fpsStr = d.estimated_fps ? ` · ${d.estimated_fps} FPS` : '';
    dot.className = 'w-2 h-2 rounded-full bg-emerald-400 shrink-0';
    txt.textContent = `${d.cameras_active} active · ${d.backend}${fpsStr}`;
    if (d.auth_enabled && (!currentUser || !currentUser.authenticated)) {
      clearSensitiveUI();
      location.replace(`/login?next=${encodeURIComponent(location.pathname)}`);
      return;
    }
    if (sumRes.ok) {
      const s = await sumRes.json();
      const openBadge = document.getElementById('nav-open-badge');
      if (s.open_violations > 0) {
        openBadge.textContent = String(s.open_violations);
        openBadge.classList.remove('hidden');
      } else {
        openBadge.classList.add('hidden');
      }
    }
  } catch {
    dot.className = 'w-2 h-2 rounded-full bg-red-500 shrink-0';
    txt.textContent = 'API Offline';
  }
}
setInterval(pollHealth, 5000);
pollHealth();

// ── Audio & Supervisor Session ───────────────────────────────────────────────
document.getElementById('btn-alarm-toggle').addEventListener('click', () => {
  alarmEnabled = !alarmEnabled;
  const label = document.getElementById('alarm-label');
  const icon = document.querySelector('#btn-alarm-toggle i');
  label.textContent = alarmEnabled ? 'Audio Alert: On' : 'Audio Alert: Off';
  icon.setAttribute('data-lucide', alarmEnabled ? 'volume-2' : 'volume-x');
  lucide.createIcons();
});

async function syncSupervisorSession() {
  const loginLink = document.getElementById('link-supervisor-login');
  const signedInBox = document.getElementById('signed-in-box');
  try {
    const res = await fetch(`${API}/auth/me`, {
      credentials: 'same-origin',
      cache: 'no-store',
    });
    if (res.status === 401) {
      currentUser = null;
      clearSensitiveUI();
      location.replace(`/login?next=${encodeURIComponent(location.pathname)}`);
      return false;
    }
    if (!res.ok) throw new Error('Invalid session');
    const me = await res.json();
    currentUser = me;
    if (me.auth_enabled && !me.authenticated) {
      clearSensitiveUI();
      location.replace(`/login?next=${encodeURIComponent(location.pathname)}`);
      return false;
    }
    if (me.authenticated) {
      document.getElementById('signed-in-user').textContent = me.sub;
      document.getElementById('signed-in-role').textContent = me.role || 'viewer';
      document.getElementById('resolve-by').value = me.sub;
      loginLink.classList.add('hidden');
      signedInBox.classList.remove('hidden');
    } else {
      loginLink.classList.remove('hidden');
      signedInBox.classList.add('hidden');
    }
    applyRoleVisibility(me);
    return true;
  } catch {
    currentUser = null;
    loginLink.classList.remove('hidden');
    signedInBox.classList.add('hidden');
    return false;
  }
}

function applyRoleVisibility(user) {
  if (!user || !user.auth_enabled) {
    renderFleetGrid(camerasCache);
    return;
  }
  const role = user.role || 'viewer';
  const canOperate = role === 'admin' || role === 'supervisor';
  const isAdmin = role === 'admin';
  const addToggle = document.getElementById('btn-toggle-add-cam');
  const fleetAddBtn = document.getElementById('btn-fleet-add-cam');
  const editBtn = document.getElementById('btn-edit-cam');
  const delBtn = document.getElementById('btn-delete-cam');
  const startBtn = document.getElementById('btn-start');
  const stopBtn = document.getElementById('btn-stop');
  const testBtn = document.getElementById('btn-test-cam');
  const demoBtn = document.getElementById('btn-demo-start');
  [addToggle, fleetAddBtn].forEach((btn) => {
    if (!btn) return;
    btn.classList.remove('hidden');
    btn.title = isAdmin ? 'Add a new camera source' : 'Admin role required to save new camera sources';
    btn.innerHTML = isAdmin
      ? '<i data-lucide="plus" class="w-3.5 h-3.5"></i> Add Camera'
      : '<i data-lucide="lock" class="w-3.5 h-3.5"></i> Add Camera (Admin)';
  });
  if (editBtn) editBtn.classList.toggle('hidden', !isAdmin);
  if (delBtn) delBtn.classList.toggle('hidden', !isAdmin);
  if (startBtn) startBtn.classList.toggle('hidden', !canOperate);
  if (stopBtn) stopBtn.classList.toggle('hidden', !canOperate);
  if (testBtn) testBtn.classList.toggle('hidden', !canOperate);
  if (demoBtn) demoBtn.classList.toggle('hidden', !canOperate);
  if (window.lucide) lucide.createIcons();
  renderFleetGrid(camerasCache);
}

document.getElementById('btn-sign-out').addEventListener('click', async () => {
  try {
    await apiFetch('/auth/logout', { method: 'POST' });
  } catch {}
  currentUser = null;
  clearSensitiveUI();
  const statusRes = await fetch(`${API}/auth/status`, { cache: 'no-store' });
  if (statusRes.ok && (await statusRes.json()).auth_enabled) {
    location.replace('/login');
  } else {
    await syncSupervisorSession();
    toast('Signed out of session', 'info');
  }
});

// Revalidate auth state when restored via browser Back/Forward cache (BFCache)
window.addEventListener('pageshow', async (event) => {
  if (event.persisted) {
    const ok = await syncSupervisorSession();
    if (ok) {
      await loadCameras();
    }
  }
});

// ── Camera Management & Unified Selector ─────────────────────────────────────
function userCanManageCameras() {
  return !currentUser || !currentUser.auth_enabled || currentUser.role === 'admin';
}

function userCanOperateCameras() {
  return (
    !currentUser ||
    !currentUser.auth_enabled ||
    currentUser.role === 'admin' ||
    currentUser.role === 'supervisor'
  );
}

function statusBadgeHtml(cam) {
  const s = cam.operational_status || (cam.is_running ? 'online' : 'configured');
  const labels = {
    online: ['Online', 'badge-safe'],
    connecting: ['Connecting', 'badge-info'],
    reconnecting: ['Reconnecting', 'badge-warn'],
    offline: ['Offline', 'badge-critical'],
    error: ['Error', 'badge-critical'],
    stopped: ['Stopped', 'badge-neutral'],
    configured: ['Configured', 'badge-neutral'],
  };
  const [label, cls] = labels[s] || [s, 'badge-neutral'];
  return `<span class="badge ${cls}">${escapeHtml(label)}</span>`;
}

function sourceTypeLabel(cam) {
  if (cam.is_demo) return 'Demo Feed';
  if (cam.source_type === 'rtsp') return 'RTSP IP';
  if (cam.source_type === 'webcam') return 'Host Webcam';
  return 'Prerecorded';
}

function populateCameraFilterSelects(cameras) {
  ['analytics-camera-filter', 'filter-camera'].forEach((id) => {
    const el = document.getElementById(id);
    if (!el) return;
    const prev = el.value;
    el.innerHTML = '<option value="">All Cameras</option>';
    cameras.forEach((c) => {
      const opt = document.createElement('option');
      opt.value = String(c.id);
      opt.textContent = c.location ? `${c.name} (${c.location})` : c.name;
      el.appendChild(opt);
    });
    if (prev && cameras.some((c) => String(c.id) === prev)) {
      el.value = prev;
    }
  });
}

function populatePrimaryCameraSelector(cameras) {
  const sel = document.getElementById('camera-select');
  const current = sel.value || (selectedCameraId ? String(selectedCameraId) : '');
  sel.innerHTML = '<option value="">Select camera feed…</option>';

  const groups = [
    { label: 'Demo Feed', items: cameras.filter((c) => c.is_demo) },
    { label: 'RTSP / IP Network Cameras', items: cameras.filter((c) => !c.is_demo && c.source_type === 'rtsp') },
    { label: 'Server Local Webcams', items: cameras.filter((c) => !c.is_demo && c.source_type === 'webcam') },
    { label: 'Prerecorded Video Sources', items: cameras.filter((c) => !c.is_demo && c.source_type === 'file') },
  ];

  groups.forEach((grp) => {
    if (!grp.items.length) return;
    const og = document.createElement('optgroup');
    og.label = grp.label;
    grp.items.forEach((c) => {
      const opt = document.createElement('option');
      opt.value = String(c.id);
      const st = c.operational_status || (c.is_running ? 'online' : 'configured');
      const tag = c.is_demo ? 'Demo' : sourceTypeLabel(c);
      opt.textContent = `${c.name} [${tag} · ${st}]`;
      og.appendChild(opt);
    });
    sel.appendChild(og);
  });

  if (current && cameras.some((c) => String(c.id) === current)) {
    sel.value = current;
  }
}

function renderFleetGrid(cameras) {
  const grid = document.getElementById('fleet-grid');
  const summaryEl = document.getElementById('fleet-summary-text');
  if (!grid) return;

  const total = cameras.length;
  const running = cameras.filter((c) => c.is_running).length;
  const offline = cameras.filter((c) => ['offline', 'error'].includes(c.operational_status)).length;
  if (summaryEl) {
    summaryEl.textContent = `${total} registered · ${running} active · ${offline} offline/error`;
  }

  if (!cameras.length) {
    grid.innerHTML = `
      <div class="col-span-full py-10 px-4 text-center border border-dashed border-[#cbd2de] rounded-lg bg-[#f9fafb]">
        <p class="text-sm font-medium text-gray-800">No camera sources registered yet</p>
        <p class="text-xs text-gray-500 mt-1">Click <strong>Add Camera</strong> above to onboard an RTSP camera, host webcam, or prerecorded video — or use <strong>Run Demo Video</strong>.</p>
      </div>`;
    return;
  }

  const isAdmin = userCanManageCameras();
  const canOp = userCanOperateCameras();
  const selId = parseInt(document.getElementById('camera-select').value, 10) || selectedCameraId;
  const ts = Date.now();

  grid.innerHTML = cameras.map((c) => {
    const selectedCls = c.id === selId ? 'is-selected' : '';
    const typeTag = sourceTypeLabel(c);
    const thumbHtml = c.is_running
      ? `<img src="${API}/cameras/${c.id}/snapshot?t=${ts}" data-snapshot-cam="${c.id}" alt="${escapeHtml(c.name)} preview" class="w-full h-full object-cover" />`
      : `<div class="text-center px-4">
           <div class="text-xs font-medium text-slate-300">${c.operational_status === 'offline' || c.operational_status === 'error' ? 'Source Offline' : 'Stream Stopped'}</div>
           <div class="text-[11px] text-slate-500 mt-0.5">${escapeHtml(typeTag)}</div>
         </div>`;

    const modeBadge = !c.is_live
      ? `<span class="badge ${c.is_demo ? 'badge-warn' : 'badge-info'}">${c.is_demo ? 'Demo' : 'Prerecorded'}</span>`
      : '<span class="badge badge-neutral">Live</span>';

    const locText = c.location ? escapeHtml(c.location) : 'Unassigned zone';
    const errHtml = c.last_error
      ? `<div class="rounded bg-red-50 border border-red-200 px-2 py-1 text-[11px] text-red-700 truncate" title="${escapeHtml(c.last_error)}">${escapeHtml(c.last_error)}</div>`
      : '';
    const lastConn = c.last_connected_at
      ? `Last seen: ${new Date(c.last_connected_at).toLocaleString()}`
      : 'Not connected yet';

    const toggleActionBtn = canOp
      ? (c.is_running
          ? `<button type="button" data-cam-action="stop" data-cam-id="${c.id}" class="btn btn-sm">Stop</button>`
          : `<button type="button" data-cam-action="start" data-cam-id="${c.id}" class="btn btn-primary btn-sm" ${!c.enabled ? 'disabled' : ''}>Start</button>`)
      : '';
    const testBtn = canOp
      ? `<button type="button" data-cam-action="test" data-cam-id="${c.id}" class="btn btn-sm">Test</button>`
      : '';
    const editBtn = isAdmin
      ? `<button type="button" data-cam-action="edit" data-cam-id="${c.id}" class="btn btn-sm">Edit</button>`
      : '';
    const delBtn = isAdmin
      ? `<button type="button" data-cam-action="delete" data-cam-id="${c.id}" class="btn btn-sm btn-ghost-danger">Delete</button>`
      : '';

    return `
      <article class="fleet-card ${selectedCls}" data-card-cam="${c.id}">
        <div class="fleet-thumb">
          ${thumbHtml}
          <div class="absolute top-2 left-2 flex items-center gap-1.5">${statusBadgeHtml(c)}${modeBadge}</div>
        </div>
        <div class="p-3 space-y-2 flex-1 flex flex-col justify-between">
          <div class="space-y-1">
            <div class="flex items-start justify-between gap-2">
              <div class="min-w-0">
                <h3 class="text-xs font-semibold text-gray-900 truncate">${escapeHtml(c.name)}</h3>
                <p class="text-[11px] text-gray-500 truncate">${locText} · ${escapeHtml(typeTag)}</p>
              </div>
              ${c.enabled ? '' : '<span class="badge badge-neutral">Disabled</span>'}
            </div>
            <p class="text-[11px] mono text-gray-500 truncate" title="${escapeHtml(c.source_uri)}">${escapeHtml(c.source_uri)}</p>
            <p class="text-[10.5px] text-gray-400">${escapeHtml(lastConn)}</p>
            ${errHtml}
          </div>
          <div class="flex flex-wrap items-center gap-1.5 pt-2 border-t border-[#e2e5eb]">
            <button type="button" data-cam-action="select" data-cam-id="${c.id}" class="btn btn-sm">View Feed</button>
            ${toggleActionBtn}
            ${testBtn}
            ${editBtn}
            ${delBtn}
          </div>
        </div>
      </article>`;
  }).join('');
}

async function loadCameras() {
  const errBanner = document.getElementById('fleet-error-banner');
  try {
    const r = await apiFetch('/cameras');
    if (!r.ok) {
      throw new Error(`HTTP ${r.status}`);
    }
    const cameras = await r.json();
    camerasCache = cameras;
    if (errBanner) errBanner.classList.add('hidden');
    populatePrimaryCameraSelector(cameras);
    populateCameraFilterSelects(cameras);
    updateCameraButtons(cameras);
    renderFleetGrid(cameras);
    return cameras;
  } catch {
    if (errBanner) {
      errBanner.textContent = 'Could not load camera registry. Check API connection and try refreshing.';
      errBanner.classList.remove('hidden');
    }
    return camerasCache;
  }
}

function updateSelectedStreamBadges(cam) {
  const badge = document.getElementById('selected-source-badge');
  const pill = document.getElementById('stream-mode-pill');
  if (!cam) {
    if (badge) badge.classList.add('hidden');
    if (pill) pill.classList.add('hidden');
    return;
  }
  if (badge) {
    badge.textContent = `${sourceTypeLabel(cam)} · ${cam.operational_status || 'configured'}`;
    badge.className = `badge ${cam.is_running ? 'badge-safe' : (cam.operational_status === 'offline' || cam.operational_status === 'error' ? 'badge-critical' : 'badge-neutral')}`;
  }
  if (pill) {
    if (!cam.is_live) {
      pill.textContent = cam.is_demo ? 'Demo Feed (Prerecorded)' : 'Prerecorded Video';
      pill.classList.remove('hidden');
    } else {
      pill.classList.add('hidden');
    }
  }
}

function updateCameraButtons(cameras) {
  const id = parseInt(document.getElementById('camera-select').value, 10);
  const cam = cameras.find((c) => c.id === id);
  const isAdmin = userCanManageCameras();
  const canOp = userCanOperateCameras();

  document.getElementById('btn-start').disabled = !cam || cam.is_running || !cam.enabled || !canOp;
  document.getElementById('btn-stop').disabled = !cam || !cam.is_running || !canOp;
  const testBtn = document.getElementById('btn-test-cam');
  if (testBtn) testBtn.disabled = !cam || !canOp;
  const editBtn = document.getElementById('btn-edit-cam');
  if (editBtn) editBtn.disabled = !cam || !isAdmin;
  document.getElementById('btn-delete-cam').disabled = !cam || !isAdmin;
  document.getElementById('btn-draw-zone').disabled = !cam || !canOp;
  updateSelectedStreamBadges(cam);
}

async function handleSelectAndViewCamera(id) {
  const sel = document.getElementById('camera-select');
  sel.value = String(id);
  const cameras = await loadCameras();
  updateCameraButtons(cameras);
  loadZones(id);
  const cam = cameras.find((c) => c.id === id);
  if (cam && cam.is_running) {
    selectCamera(id);
  } else {
    stopStream();
    const title = document.getElementById('placeholder-title');
    const sub = document.getElementById('placeholder-subtitle');
    if (cam && title && sub) {
      title.textContent = `${cam.name} — ${cam.operational_status === 'offline' || cam.operational_status === 'error' ? 'Offline' : 'Stopped'}`;
      sub.textContent = cam.last_error || 'Press Start to activate processing and live MJPEG viewing for this source.';
    }
  }
}

document.getElementById('camera-select').addEventListener('change', async () => {
  const id = parseInt(document.getElementById('camera-select').value, 10);
  if (id) {
    await handleSelectAndViewCamera(id);
  } else {
    selectedCameraId = null;
    stopStream();
    updateCameraButtons(camerasCache);
    renderFleetGrid(camerasCache);
  }
});

async function startCameraAction(id, triggerBtn) {
  if (!id) return;
  if (triggerBtn) triggerBtn.disabled = true;
  try {
    const r = await apiFetch(`/cameras/${id}/start`, { method: 'POST' });
    if (!r.ok) {
      const err = await r.json().catch(() => ({}));
      await loadCameras();
      toast(err.detail || 'Failed to connect camera source', 'error');
      return;
    }
    document.getElementById('camera-select').value = String(id);
    await loadCameras();
    await loadZones(id);
    selectCamera(id);
    toast('Camera feed started', 'success');
  } finally {
    if (triggerBtn) triggerBtn.disabled = false;
  }
}

async function stopCameraAction(id, triggerBtn) {
  if (!id) return;
  if (triggerBtn) triggerBtn.disabled = true;
  try {
    const r = await apiFetch(`/cameras/${id}/stop`, { method: 'POST' });
    if (!r.ok) {
      toast('Failed to stop camera source', 'error');
      return;
    }
    if (selectedCameraId === id) stopStream();
    await loadCameras();
    toast('Camera feed stopped', 'info');
  } finally {
    if (triggerBtn) triggerBtn.disabled = false;
  }
}

async function testCameraAction(id, triggerBtn) {
  if (!id) return;
  const orig = triggerBtn ? triggerBtn.textContent : '';
  if (triggerBtn) {
    triggerBtn.disabled = true;
    triggerBtn.textContent = 'Testing…';
  }
  try {
    const r = await apiFetch(`/cameras/${id}/test`, { method: 'POST' });
    const d = await r.json().catch(() => ({}));
    await loadCameras();
    if (r.ok && d.reachable) {
      const resText = d.width && d.height ? ` (${d.width}×${d.height})` : '';
      toast(`Connection verified in ${d.latency_ms ?? '—'} ms${resText}`, 'success');
    } else {
      toast(d.message || d.detail || 'Camera connection failed', 'error');
    }
  } finally {
    if (triggerBtn) {
      triggerBtn.disabled = false;
      triggerBtn.textContent = orig;
    }
  }
}

document.getElementById('btn-start').addEventListener('click', (e) => {
  const id = parseInt(document.getElementById('camera-select').value, 10);
  startCameraAction(id, e.currentTarget);
});

document.getElementById('btn-stop').addEventListener('click', (e) => {
  const id = parseInt(document.getElementById('camera-select').value, 10);
  stopCameraAction(id, e.currentTarget);
});

document.getElementById('btn-test-cam').addEventListener('click', (e) => {
  const id = parseInt(document.getElementById('camera-select').value, 10);
  testCameraAction(id, e.currentTarget);
});

// Delete Confirmation Modal
const deleteCamDialog = document.getElementById('delete-cam-dialog');
function openDeleteConfirm(id) {
  const cam = camerasCache.find((c) => c.id === id);
  if (!cam) return;
  pendingDeleteCamId = id;
  document.getElementById('delete-cam-message').textContent =
    `Remove "${cam.name}" from SiteGuard? Active processing will stop cleanly. Historical violation records will remain accessible.`;
  deleteCamDialog.showModal();
}

document.getElementById('btn-delete-cam').addEventListener('click', () => {
  const id = parseInt(document.getElementById('camera-select').value, 10);
  if (id) openDeleteConfirm(id);
});
document.getElementById('cancel-delete-cam').addEventListener('click', () => {
  pendingDeleteCamId = null;
  deleteCamDialog.close();
});
document.getElementById('confirm-delete-cam').addEventListener('click', async () => {
  const id = pendingDeleteCamId;
  if (!id) return;
  const r = await apiFetch(`/cameras/${id}`, { method: 'DELETE' });
  pendingDeleteCamId = null;
  deleteCamDialog.close();
  if (!r.ok) {
    const err = await r.json().catch(() => ({}));
    toast(err.detail || 'Could not remove camera', 'error');
    return;
  }
  if (selectedCameraId === id) {
    selectedCameraId = null;
    stopStream();
  }
  document.getElementById('camera-select').value = '';
  document.getElementById('zones-list').innerHTML = '';
  await loadCameras();
  toast('Camera source removed', 'info');
});

document.getElementById('btn-demo-start').addEventListener('click', async () => {
  const r = await apiFetch('/demo/start', { method: 'POST' });
  if (!r.ok) {
    toast('No bundled demo video available', 'error');
    return;
  }
  const d = await r.json();
  document.querySelector('.nav-item[data-tab="live"]').click();
  document.getElementById('camera-select').value = String(d.camera_id);
  await loadCameras();
  await loadZones(d.camera_id);
  selectCamera(d.camera_id);
  toast(`Running demo feed: ${d.name}`, 'success');
});

// Fleet Grid Event Delegation & Refresh
document.getElementById('btn-refresh-fleet').addEventListener('click', async () => {
  await loadCameras();
  toast('Camera statuses refreshed', 'info');
});

document.getElementById('fleet-grid').addEventListener('click', async (e) => {
  const btn = e.target.closest('button[data-cam-action]');
  if (!btn) return;
  const id = parseInt(btn.dataset.camId, 10);
  const action = btn.dataset.camAction;
  if (action === 'select') {
    await handleSelectAndViewCamera(id);
    window.scrollTo({ top: 0, behavior: 'smooth' });
  } else if (action === 'start') {
    await startCameraAction(id, btn);
  } else if (action === 'stop') {
    await stopCameraAction(id, btn);
  } else if (action === 'test') {
    await testCameraAction(id, btn);
  } else if (action === 'edit') {
    openCameraModal(id);
  } else if (action === 'delete') {
    openDeleteConfirm(id);
  }
});

// Periodically refresh fleet operational status & running thumbnails cleanly
function refreshFleetThumbnails() {
  const liveTab = document.getElementById('tab-live');
  if (document.hidden || !liveTab || liveTab.classList.contains('hidden')) return;
  loadCameras();
}
cameraFleetTimer = setInterval(refreshFleetThumbnails, 4000);

// ── Unified Camera Onboarding & Edit Modal ───────────────────────────────────
const cameraModal = document.getElementById('camera-modal');
const modalTypeSel = document.getElementById('modal-cam-type');

function syncModalTypeGroups() {
  const type = modalTypeSel.value;
  const isEdit = Boolean(document.getElementById('modal-cam-id').value);
  document.getElementById('group-rtsp').classList.toggle('hidden', type !== 'rtsp');
  document.getElementById('group-webcam').classList.toggle('hidden', type !== 'webcam');
  document.getElementById('group-file').classList.toggle('hidden', type !== 'file');
  document.getElementById('file-mode-row').classList.toggle('hidden', isEdit);
  if (isEdit && type === 'file') {
    document.getElementById('file-upload-box').classList.add('hidden');
    document.getElementById('file-path-box').classList.remove('hidden');
  } else if (type === 'file') {
    const mode = document.querySelector('input[name="file-source-mode"]:checked')?.value || 'upload';
    document.getElementById('file-upload-box').classList.toggle('hidden', mode !== 'upload');
    document.getElementById('file-path-box').classList.toggle('hidden', mode !== 'path');
  }
}

modalTypeSel.addEventListener('change', syncModalTypeGroups);
document.querySelectorAll('input[name="file-source-mode"]').forEach((r) => {
  r.addEventListener('change', syncModalTypeGroups);
});

document.getElementById('btn-toggle-rtsp-pass').addEventListener('click', (e) => {
  const input = document.getElementById('modal-rtsp-pass');
  const show = input.type === 'password';
  input.type = show ? 'text' : 'password';
  e.currentTarget.textContent = show ? 'Hide' : 'Show';
  e.currentTarget.setAttribute('aria-label', show ? 'Hide camera password' : 'Show camera password');
});

function showModalTestResult(ok, text) {
  const box = document.getElementById('modal-test-result');
  box.className = `rounded-md border px-3 py-2 text-xs ${ok ? 'bg-emerald-50 border-emerald-200 text-emerald-800' : 'bg-red-50 border-red-200 text-red-700'}`;
  box.textContent = text;
  box.classList.remove('hidden');
}

function openCameraModal(editCamId = null) {
  const form = document.getElementById('camera-modal-form');
  form.reset();
  document.getElementById('modal-rtsp-pass').type = 'password';
  document.getElementById('btn-toggle-rtsp-pass').textContent = 'Show';
  document.getElementById('modal-test-result').classList.add('hidden');
  document.getElementById('webcam-scan-results').innerHTML = '';
  document.getElementById('modal-clear-creds').checked = false;

  if (editCamId) {
    const cam = camerasCache.find((c) => c.id === editCamId);
    if (!cam) return;
    document.getElementById('camera-modal-title').textContent = `Edit Camera — ${cam.name}`;
    document.getElementById('modal-cam-id').value = String(cam.id);
    document.getElementById('modal-cam-name').value = cam.name;
    document.getElementById('modal-cam-location').value = cam.location || '';
    modalTypeSel.value = cam.source_type;
    modalTypeSel.disabled = true;
    document.getElementById('modal-cam-visibility').value = cam.visibility || 'site';
    document.getElementById('modal-cam-timeout').value = String(cam.timeout_seconds || 8);
    document.getElementById('modal-cam-enabled').checked = cam.enabled !== false;
    document.getElementById('modal-enabled-row').classList.remove('hidden');
    document.getElementById('rtsp-clear-creds-row').classList.toggle('hidden', !(cam.source_type === 'rtsp' && cam.has_credentials));

    if (cam.source_type === 'rtsp') {
      document.getElementById('modal-rtsp-url').value = cam.source_uri;
      document.getElementById('modal-rtsp-pass').placeholder = cam.has_credentials
        ? 'Leave blank to keep stored credentials'
        : 'Optional camera password';
    } else if (cam.source_type === 'webcam') {
      document.getElementById('modal-webcam-index').value = cam.source_uri;
    } else {
      document.getElementById('modal-file-path').value = cam.source_uri;
    }
  } else {
    document.getElementById('camera-modal-title').textContent = 'Add Camera Source';
    document.getElementById('modal-cam-id').value = '';
    modalTypeSel.value = 'rtsp';
    modalTypeSel.disabled = false;
    document.getElementById('modal-cam-enabled').checked = true;
    document.getElementById('modal-enabled-row').classList.add('hidden');
    document.getElementById('rtsp-clear-creds-row').classList.add('hidden');
    document.getElementById('modal-rtsp-pass').placeholder = 'Encrypted at rest';
  }

  syncModalTypeGroups();
  const isAdmin = userCanManageCameras();
  const saveBtn = document.getElementById('btn-modal-save-cam');
  const testConnBtn = document.getElementById('btn-modal-test-conn');
  if (!isAdmin) {
    saveBtn.disabled = true;
    testConnBtn.disabled = true;
    showModalTestResult(
      false,
      `Signed in as "${currentUser?.role || 'user'}". Registering or modifying camera sources requires an Admin account. Sign out and sign in with Admin credentials to save new cameras.`
    );
  } else {
    saveBtn.disabled = false;
    testConnBtn.disabled = false;
  }
  cameraModal.showModal();
}

function closeCameraModal() {
  document.getElementById('modal-rtsp-pass').value = '';
  cameraModal.close();
}

document.getElementById('btn-toggle-add-cam').addEventListener('click', () => openCameraModal(null));
document.getElementById('btn-fleet-add-cam')?.addEventListener('click', () => openCameraModal(null));
document.getElementById('btn-edit-cam').addEventListener('click', () => {
  const id = parseInt(document.getElementById('camera-select').value, 10);
  if (id) openCameraModal(id);
});
document.getElementById('close-camera-modal').addEventListener('click', closeCameraModal);
document.getElementById('cancel-camera-modal').addEventListener('click', closeCameraModal);

document.getElementById('btn-scan-webcams').addEventListener('click', async (e) => {
  const btn = e.currentTarget;
  const out = document.getElementById('webcam-scan-results');
  btn.disabled = true;
  out.textContent = 'Scanning host video devices…';
  try {
    const r = await apiFetch('/cameras/discover/webcams');
    if (!r.ok) throw new Error('Scan failed');
    const devices = await r.json();
    if (!devices.length) {
      out.textContent = 'No accessible OpenCV webcam devices detected on the server host.';
      return;
    }
    out.innerHTML = devices.map((d) => {
      const dims = d.width && d.height ? ` · ${d.width}×${d.height}` : '';
      const busyTag = d.in_use ? ' (in use)' : '';
      return `<button type="button" data-pick-webcam="${d.index}" class="btn btn-sm mr-1.5 mt-1">Device #${d.index}${dims}${busyTag}</button>`;
    }).join('');
  } catch {
    out.textContent = 'Could not enumerate server webcam devices.';
  } finally {
    btn.disabled = false;
  }
});

document.getElementById('webcam-scan-results').addEventListener('click', (e) => {
  const btn = e.target.closest('button[data-pick-webcam]');
  if (!btn) return;
  document.getElementById('modal-webcam-index').value = btn.dataset.pickWebcam;
  toast(`Selected host webcam index ${btn.dataset.pickWebcam}`, 'info');
});

function buildModalPayload() {
  const type = modalTypeSel.value;
  const name = document.getElementById('modal-cam-name').value.trim();
  const location = document.getElementById('modal-cam-location').value.trim() || null;
  const visibility = document.getElementById('modal-cam-visibility').value;
  const timeoutSeconds = parseFloat(document.getElementById('modal-cam-timeout').value) || 8.0;

  let sourceUri = '';
  let username = null;
  let password = null;

  if (type === 'rtsp') {
    sourceUri = document.getElementById('modal-rtsp-url').value.trim();
    username = document.getElementById('modal-rtsp-user').value.trim() || null;
    password = document.getElementById('modal-rtsp-pass').value || null;
  } else if (type === 'webcam') {
    sourceUri = document.getElementById('modal-webcam-index').value.trim();
  } else {
    sourceUri = document.getElementById('modal-file-path').value.trim();
  }

  return { name, location, source_type: type, source_uri: sourceUri, username, password, timeout_seconds: timeoutSeconds, visibility };
}

document.getElementById('btn-modal-test-conn').addEventListener('click', async (e) => {
  const btn = e.currentTarget;
  const editId = document.getElementById('modal-cam-id').value;
  const payload = buildModalPayload();
  if (payload.source_type === 'file' && !editId) {
    const mode = document.querySelector('input[name="file-source-mode"]:checked')?.value;
    if (mode === 'upload') {
      showModalTestResult(true, 'Uploaded video files are verified automatically for magic bytes, readability, and duration when saved.');
      return;
    }
  }
  if (!payload.source_uri) {
    showModalTestResult(false, 'Enter a stream URL, webcam index, or server media path before testing.');
    return;
  }
  btn.disabled = true;
  btn.textContent = 'Testing…';
  try {
    let r;
    if (editId && !payload.password && !payload.username && payload.source_uri.includes('***:***')) {
      r = await apiFetch(`/cameras/${editId}/test`, { method: 'POST' });
    } else {
      r = await apiFetch('/cameras/test-connection', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          source_type: payload.source_type,
          source_uri: payload.source_uri,
          username: payload.username,
          password: payload.password,
          timeout_seconds: payload.timeout_seconds,
        }),
      });
    }
    const d = await r.json().catch(() => ({}));
    if (r.ok && d.reachable) {
      const dims = d.width && d.height ? ` · ${d.width}×${d.height}` : '';
      showModalTestResult(true, `${d.message} (${d.latency_ms ?? '—'} ms${dims})`);
    } else {
      showModalTestResult(false, d.message || d.detail || 'Connection test failed.');
    }
  } finally {
    btn.disabled = false;
    btn.textContent = 'Test Connection';
  }
});

document.getElementById('camera-modal-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const saveBtn = document.getElementById('btn-modal-save-cam');
  const editId = document.getElementById('modal-cam-id').value;
  const type = modalTypeSel.value;
  const fileMode = document.querySelector('input[name="file-source-mode"]:checked')?.value || 'upload';

  saveBtn.disabled = true;
  saveBtn.textContent = 'Saving…';

  try {
    let r;
    if (!editId && type === 'file' && fileMode === 'upload') {
      const file = document.getElementById('modal-video-file').files[0];
      if (!file) {
        showModalTestResult(false, 'Please select a video file to upload.');
        return;
      }
      const fd = new FormData();
      fd.append('file', file);
      fd.append('name', document.getElementById('modal-cam-name').value.trim());
      const loc = document.getElementById('modal-cam-location').value.trim();
      if (loc) fd.append('location', loc);
      fd.append('visibility', document.getElementById('modal-cam-visibility').value);
      r = await apiFetch('/cameras/upload-video', { method: 'POST', body: fd });
    } else {
      const payload = buildModalPayload();
      if (editId) {
        const patchBody = {
          name: payload.name,
          location: payload.location,
          timeout_seconds: payload.timeout_seconds,
          visibility: payload.visibility,
          enabled: document.getElementById('modal-cam-enabled').checked,
          clear_credentials: document.getElementById('modal-clear-creds').checked,
        };
        if (payload.source_uri && !payload.source_uri.includes('***:***@')) {
          patchBody.source_uri = payload.source_uri;
        }
        if (payload.username !== null) patchBody.username = payload.username;
        if (payload.password !== null) patchBody.password = payload.password;
        r = await apiFetch(`/cameras/${editId}`, {
          method: 'PATCH',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(patchBody),
        });
      } else {
        if (!payload.source_uri) {
          showModalTestResult(false, 'Please enter a valid stream URL, device index, or path.');
          return;
        }
        r = await apiFetch('/cameras', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(payload),
        });
      }
    }

    if (!r.ok) {
      const err = await r.json().catch(() => ({}));
      showModalTestResult(false, err.detail || 'Could not save camera configuration.');
      return;
    }

    const cam = await r.json();
    closeCameraModal();
    document.getElementById('camera-select').value = String(cam.id);
    await loadCameras();
    await loadZones(cam.id);
    toast(editId ? 'Camera configuration updated' : 'Camera registered', 'success');
  } finally {
    document.getElementById('modal-rtsp-pass').value = '';
    saveBtn.disabled = false;
    saveBtn.textContent = 'Save Camera';
  }
});

// ── Live Stream & WebSocket ──────────────────────────────────────────────────
function selectCamera(id) {
  if (ws) { ws.close(); ws = null; }
  selectedCameraId = id;
  const img = document.getElementById('stream-img');
  img.src = `${API}/stream/${id}?t=${Date.now()}`;
  img.classList.remove('hidden');
  document.getElementById('stream-placeholder').classList.add('hidden');
  openWebSocket(id);
}

function stopStream() {
  if (ws) { ws.close(); ws = null; }
  const img = document.getElementById('stream-img');
  img.src = '';
  img.classList.add('hidden');
  document.getElementById('stream-placeholder').classList.remove('hidden');
  ['cnt-compliance', 'cnt-person', 'cnt-hardhat', 'cnt-vest', 'cnt-machinery', 'cnt-fps'].forEach(id => {
    document.getElementById(id).textContent = '—';
  });
  document.getElementById('cnt-tracked').textContent = '0';
}

function openWebSocket(cameraId) {
  const proto = location.protocol === 'https:' ? 'wss' : 'ws';
  ws = new WebSocket(`${proto}://${location.host}/api/v1/ws/${cameraId}`);
  ws.onmessage = (event) => {
    try {
      const d = JSON.parse(event.data);
      if (d.ping) return;
      document.getElementById('cnt-compliance').textContent = d.compliance_rate != null ? `${d.compliance_rate}%` : '—';
      document.getElementById('cnt-person').textContent = d.person_count ?? '—';
      document.getElementById('cnt-hardhat').textContent = d.hardhat_count ?? '—';
      document.getElementById('cnt-vest').textContent = d.vest_count ?? '—';
      document.getElementById('cnt-machinery').textContent = d.machinery_count ?? '0';
      document.getElementById('cnt-fps').textContent = d.fps ? `${d.fps} FPS` : '—';
      document.getElementById('cnt-tracked').textContent = d.unique_person_count ?? '0';

      if ((d.non_compliant_count || 0) > 0 || (d.zone_intrusions_count || 0) > 0 || (d.proximity_alerts_count || 0) > 0) {
        playBeep();
      }
      renderWorkerMatrix(d.persons || []);
    } catch {}
  };
}

function renderWorkerMatrix(persons) {
  const tbody = document.getElementById('workers-tbody');
  if (!persons.length) {
    tbody.innerHTML = '<tr><td colspan="5" class="py-10 text-center text-gray-500">No tracked workers currently in frame.</td></tr>';
    return;
  }
  tbody.innerHTML = persons.map(p => {
    const badge = p.risk_level === 'CRITICAL'
      ? '<span class="badge badge-critical">Critical</span>'
      : p.risk_level === 'WARNING'
        ? '<span class="badge badge-warn">Warning</span>'
        : '<span class="badge badge-safe">Compliant</span>';
    const hazards = [];
    if (p.in_danger_zone) hazards.push('Zone');
    if (p.near_machinery) hazards.push('Machinery');
    return `<tr>
      <td class="mono font-medium">#${p.track_id}</td>
      <td>${boolIcon(p.has_hardhat)}</td>
      <td>${boolIcon(p.has_vest, true)}</td>
      <td class="text-xs ${hazards.length ? 'text-red-700 font-medium' : 'text-gray-500'}">${hazards.length ? hazards.join(', ') : 'Clear'}</td>
      <td class="text-right">${badge}</td>
    </tr>`;
  }).join('');
}

// ── Inline Polygon Danger Zone Drawer ────────────────────────────────────────
const zoneCanvas = document.getElementById('zone-canvas');
const zoneCtx = zoneCanvas.getContext('2d');

function redrawZoneCanvas() {
  const img = document.getElementById('stream-img');
  zoneCanvas.width = img.clientWidth || 640;
  zoneCanvas.height = img.clientHeight || 360;
  zoneCtx.clearRect(0, 0, zoneCanvas.width, zoneCanvas.height);
  document.getElementById('zone-points-count').textContent =
    zonePoints.length < 3 ? `Click ${3 - zonePoints.length} more point(s) on video` : `${zonePoints.length} vertices ready`;

  if (!zonePoints.length) return;
  zoneCtx.strokeStyle = '#d97706';
  zoneCtx.fillStyle = 'rgba(185, 28, 28, 0.25)';
  zoneCtx.lineWidth = 2;
  zoneCtx.beginPath();
  zonePoints.forEach(([nx, ny], i) => {
    const px = nx * zoneCanvas.width;
    const py = ny * zoneCanvas.height;
    if (i === 0) zoneCtx.moveTo(px, py);
    else zoneCtx.lineTo(px, py);
  });
  if (zonePoints.length >= 3) {
    zoneCtx.closePath();
    zoneCtx.fill();
  }
  zoneCtx.stroke();
  zonePoints.forEach(([nx, ny]) => {
    zoneCtx.fillStyle = '#d97706';
    zoneCtx.beginPath();
    zoneCtx.arc(nx * zoneCanvas.width, ny * zoneCanvas.height, 4, 0, Math.PI * 2);
    zoneCtx.fill();
  });
}

document.getElementById('btn-draw-zone').addEventListener('click', () => {
  drawingZone = true;
  zonePoints = [];
  zoneCanvas.classList.remove('hidden');
  document.getElementById('zone-editor-controls').classList.remove('hidden');
  redrawZoneCanvas();
});

document.getElementById('btn-cancel-zone').addEventListener('click', () => {
  drawingZone = false;
  zonePoints = [];
  zoneCanvas.classList.add('hidden');
  document.getElementById('zone-editor-controls').classList.add('hidden');
});

zoneCanvas.addEventListener('click', (e) => {
  if (!drawingZone) return;
  const rect = zoneCanvas.getBoundingClientRect();
  const nx = Math.min(1, Math.max(0, (e.clientX - rect.left) / rect.width));
  const ny = Math.min(1, Math.max(0, (e.clientY - rect.top) / rect.height));
  zonePoints.push([nx, ny]);
  redrawZoneCanvas();
});

document.getElementById('btn-save-zone').addEventListener('click', async () => {
  const camId = parseInt(document.getElementById('camera-select').value);
  if (!camId || zonePoints.length < 3) {
    toast('Click at least 3 points on the video to define a zone', 'error');
    return;
  }
  const name = document.getElementById('zone-name-input').value.trim() || 'Danger Zone';
  const zoneType = document.getElementById('zone-type-select').value;
  const r = await apiFetch(`/cameras/${camId}/zones`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ name, zone_type: zoneType, points: zonePoints }),
  });
  if (r.ok) {
    document.getElementById('btn-cancel-zone').click();
    await loadZones(camId);
    toast(`Danger zone "${name}" saved`, 'success');
  } else {
    toast('Failed to save danger zone', 'error');
  }
});

async function loadZones(cameraId) {
  const r = await apiFetch(`/cameras/${cameraId}/zones`);
  if (!r.ok) return;
  const zones = await r.json();
  document.getElementById('zones-list').innerHTML = zones.map(z =>
    `<span class="badge badge-critical">
      ${z.name}
      <button onclick="deleteZone(${cameraId}, ${z.id})" class="ml-1 text-red-700 hover:text-red-950 font-bold" aria-label="Remove zone">×</button>
    </span>`
  ).join('');
}

window.deleteZone = async function (cameraId, zoneId) {
  await apiFetch(`/cameras/${cameraId}/zones/${zoneId}`, { method: 'DELETE' });
  await loadZones(cameraId);
  toast('Danger zone removed', 'info');
};

// ── Image & Video Upload Inspector ───────────────────────────────────────────
document.getElementById('image-upload-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const file = document.getElementById('image-file-input').files[0];
  if (!file) return;
  const form = new FormData();
  form.append('file', file);
  const btn = document.getElementById('btn-analyze-image');
  btn.disabled = true;
  btn.textContent = 'Analyzing…';
  try {
    const r = await apiFetch('/inference/image', { method: 'POST', body: form });
    if (!r.ok) throw new Error('Analysis failed');
    const d = await r.json();
    document.getElementById('image-result-box').classList.remove('hidden');
    document.getElementById('image-annotated-preview').src = `${d.annotated_image_url}?t=${Date.now()}`;
    document.getElementById('image-metrics-bar').innerHTML = `
      <div class="p-2.5"><div class="text-[11px] text-gray-500">Compliance</div><div class="font-semibold text-gray-900 tabular">${d.compliance_rate}%</div></div>
      <div class="p-2.5"><div class="text-[11px] text-gray-500">Workers</div><div class="font-semibold text-gray-900 tabular">${d.counts.persons}</div></div>
      <div class="p-2.5"><div class="text-[11px] text-gray-500">Hardhats</div><div class="font-semibold text-gray-900 tabular">${d.counts.hardhats}</div></div>
      <div class="p-2.5"><div class="text-[11px] text-gray-500">Latency</div><div class="font-semibold text-gray-900 mono">${d.inference_ms} ms</div></div>
    `;
    document.getElementById('image-workers-list').innerHTML = d.workers.map(w => `
      <tr>
        <td class="mono font-medium">#${w.worker_id}</td>
        <td>${boolIcon(w.has_hardhat)}</td>
        <td>${boolIcon(w.has_vest, true)}</td>
        <td>${w.near_machinery ? '<span class="badge badge-critical">Near Machinery</span>' : '<span class="text-gray-500">Clear</span>'}</td>
        <td class="text-right tabular font-semibold">${w.compliance_score}%</td>
      </tr>
    `).join('') || '<tr><td colspan="5" class="py-6 text-center text-gray-500">No people detected in image.</td></tr>';
    toast('Image analysis complete', 'success');
  } catch {
    toast('Could not analyze image', 'error');
  } finally {
    btn.disabled = false;
    btn.textContent = 'Analyze Image';
  }
});

document.getElementById('video-upload-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const file = document.getElementById('video-file-input').files[0];
  if (!file) return;
  const form = new FormData();
  form.append('file', file);
  const btn = document.getElementById('btn-analyze-video');
  const statusEl = document.getElementById('video-status');
  btn.disabled = true;
  statusEl.classList.remove('hidden');
  document.getElementById('video-result-box').classList.add('hidden');
  try {
    const r = await apiFetch('/inference/video', { method: 'POST', body: form });
    if (!r.ok) throw new Error('Video processing failed');
    const d = await r.json();
    document.getElementById('video-result-box').classList.remove('hidden');
    document.getElementById('video-metrics-bar').innerHTML = `
      <div class="p-2.5"><div class="text-[11px] text-gray-500">Frames</div><div class="font-semibold text-gray-900 tabular">${d.frames_processed}</div></div>
      <div class="p-2.5"><div class="text-[11px] text-gray-500">Tracked IDs</div><div class="font-semibold text-gray-900 tabular">${d.unique_workers_tracked}</div></div>
      <div class="p-2.5"><div class="text-[11px] text-gray-500">Compliance</div><div class="font-semibold text-gray-900 tabular">${d.avg_compliance_rate}%</div></div>
      <div class="p-2.5"><div class="text-[11px] text-gray-500">Avg Latency</div><div class="font-semibold text-gray-900 mono">${d.avg_inference_ms} ms</div></div>
    `;
    document.getElementById('video-download-link').href = d.annotated_video_url;
    toast('Video processing complete', 'success');
  } catch {
    toast('Could not process video', 'error');
  } finally {
    btn.disabled = false;
    statusEl.classList.add('hidden');
  }
});

// ── Analytics & Charts ───────────────────────────────────────────────────────
async function loadAnalytics() {
  const camId = document.getElementById('analytics-camera-filter')?.value || '';
  const suffix = camId ? `?camera_id=${encodeURIComponent(camId)}` : '';
  const csvLink = document.getElementById('analytics-export-csv');
  const pdfLink = document.getElementById('analytics-export-pdf');
  if (csvLink) csvLink.href = `/api/v1/violations/export${suffix}`;
  if (pdfLink) pdfLink.href = `/api/v1/violations/report/pdf${suffix}`;

  const [sumRes, tsRes] = await Promise.all([
    apiFetch(`/analytics/summary${suffix}`),
    apiFetch(`/analytics/timeseries?bucket=hour${camId ? `&camera_id=${encodeURIComponent(camId)}` : ''}`),
  ]);
  const s = await sumRes.json();
  const ts = await tsRes.json();

  document.getElementById('kpi-total').textContent = s.total_violations;
  document.getElementById('kpi-open').textContent = s.open_violations;
  document.getElementById('kpi-res-rate').textContent = `${s.resolution_rate}%`;
  document.getElementById('kpi-compliance').textContent = `${s.live_compliance_rate}%`;
  document.getElementById('kpi-latency').textContent = `${s.telemetry.avg_inference_ms} ms`;

  const tsCtx = document.getElementById('chart-timeseries').getContext('2d');
  if (timeseriesChart) timeseriesChart.destroy();
  timeseriesChart = new Chart(tsCtx, {
    type: 'line',
    data: {
      labels: ts.series.map(p => p.bucket),
      datasets: [{
        label: 'Violations / Hour',
        data: ts.series.map(p => p.total),
        borderColor: '#d97706',
        backgroundColor: 'rgba(217, 119, 6, 0.1)',
        borderWidth: 2,
        fill: true,
        tension: 0.25,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { labels: { color: '#374151', font: { size: 12 } } } },
      scales: {
        x: { ticks: { color: '#6b7280', font: { size: 11 } }, grid: { color: '#f0f2f5' } },
        y: { beginAtZero: true, ticks: { color: '#6b7280', font: { size: 11 } }, grid: { color: '#e2e5eb' } },
      },
    },
  });

  const typeLabels = Object.keys(s.by_type);
  const typeValues = Object.values(s.by_type);
  const typesCtx = document.getElementById('chart-types').getContext('2d');
  if (typesChart) typesChart.destroy();
  typesChart = new Chart(typesCtx, {
    type: 'doughnut',
    data: {
      labels: typeLabels.length ? typeLabels : ['No Incidents'],
      datasets: [{
        data: typeValues.length ? typeValues : [1],
        backgroundColor: typeLabels.length
          ? ['#b91c1c', '#d97706', '#2563eb', '#7c3aed', '#15803d']
          : ['#e5e7eb'],
        borderColor: '#ffffff',
        borderWidth: 2,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { position: 'bottom', labels: { color: '#374151', font: { size: 11 } } } },
    },
  });
}

// ── Incident Log & Resolution ────────────────────────────────────────────────
async function loadViolations() {
  const camVal = document.getElementById('filter-camera')?.value || '';
  const statusVal = document.getElementById('filter-status').value;
  const typeVal = document.getElementById('filter-type').value;
  const params = new URLSearchParams({ page_size: '50' });
  if (camVal) params.set('camera_id', camVal);
  if (statusVal) params.set('resolved', statusVal);
  if (typeVal) params.set('violation_type', typeVal);

  const r = await apiFetch(`/violations?${params.toString()}`);
  const data = await r.json();
  const tbody = document.getElementById('violations-tbody');

  if (!data.items.length) {
    tbody.innerHTML = '<tr><td colspan="8" class="py-10 text-center text-gray-500">No incidents match the current filters.</td></tr>';
    return;
  }

  tbody.innerHTML = data.items.map(v => {
    const ts = new Date(v.timestamp).toLocaleString();
    const worker = v.track_id != null ? `#${v.track_id}` : '—';
    const sevClass = v.severity === 'CRITICAL' ? 'badge-critical' : v.severity === 'HIGH' ? 'badge-warn' : 'badge-neutral';
    const statusBadge = v.resolved_at
      ? '<span class="badge badge-safe">Resolved</span>'
      : '<span class="badge badge-critical">Open</span>';
    const frameBtn = v.frame_url
      ? `<button onclick="showFrame('${v.frame_url}')" class="btn btn-sm">Frame</button>`
      : '';
    const resolveBtn = !v.resolved_at
      ? `<button onclick="openResolve(${v.id})" class="btn btn-primary btn-sm">Resolve</button>`
      : '';

    return `<tr>
      <td class="mono text-xs text-gray-600 whitespace-nowrap">${escapeHtml(ts)}</td>
      <td class="tabular">${v.camera_id != null ? `Cam ${v.camera_id}` : 'Unattributed'}</td>
      <td class="mono">${escapeHtml(worker)}</td>
      <td class="font-medium text-gray-900">${escapeHtml(v.violation_type)}</td>
      <td><span class="badge ${sevClass}">${escapeHtml(v.severity)}</span></td>
      <td class="tabular">${(v.confidence * 100).toFixed(0)}%</td>
      <td>${statusBadge}</td>
      <td class="text-right space-x-1 whitespace-nowrap">${frameBtn}${resolveBtn}</td>
    </tr>`;
  }).join('');
}

document.getElementById('analytics-camera-filter')?.addEventListener('change', loadAnalytics);
document.getElementById('filter-camera')?.addEventListener('change', loadViolations);
document.getElementById('filter-status').addEventListener('change', loadViolations);
document.getElementById('filter-type').addEventListener('change', loadViolations);

const frameDialog = document.getElementById('frame-dialog');
window.showFrame = function (url) {
  document.getElementById('modal-frame-img').src = url;
  frameDialog.showModal();
};
document.getElementById('close-frame-modal').addEventListener('click', () => frameDialog.close());

const resolveDialog = document.getElementById('resolve-dialog');
window.openResolve = function (id) {
  document.getElementById('resolve-violation-id').value = String(id);
  resolveDialog.showModal();
};
document.getElementById('close-resolve-modal').addEventListener('click', () => resolveDialog.close());
document.getElementById('cancel-resolve-btn').addEventListener('click', () => resolveDialog.close());

document.getElementById('resolve-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const id = document.getElementById('resolve-violation-id').value;
  const r = await apiFetch(`/violations/${id}/resolve`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      resolved_by: document.getElementById('resolve-by').value.trim(),
      resolution_note: document.getElementById('resolve-note').value.trim() || null,
    }),
  });
  if (r.ok) {
    resolveDialog.close();
    loadViolations();
    pollHealth();
    toast('Incident resolved', 'success');
  } else {
    toast('Failed to resolve incident', 'error');
  }
});

// ── Engine & Telemetry ───────────────────────────────────────────────────────
async function loadTelemetry() {
  const r = await apiFetch('/system/telemetry');
  const t = await r.json();
  const rows = [
    ['Platform Version', t.version],
    ['Inference Backend', t.inference_backend],
    ['PyTorch Weights', t.model_path],
    ['ONNX Model Path', t.onnx_model_path],
    ['Detection Confidence', t.detection_confidence],
    ['Pose Estimation', t.pose_enabled ? `Enabled (${t.pose_model})` : 'Disabled'],
    ['Required PPE Rules', t.required_ppe.join(', ')],
    ['Spatial Safety', `Zones: ${t.danger_zones_enabled ? 'On' : 'Off'} · Proximity: ${t.proximity_alerts_enabled ? 'On' : 'Off'}`],
    ['Avg Latency / Throughput', `${t.avg_inference_ms} ms (${t.estimated_fps} FPS)`],
    ['Frames Processed', t.total_inferences],
  ];
  document.getElementById('telemetry-tbody').innerHTML = rows.map(([k, v]) => `
    <tr>
      <td class="font-medium text-gray-700">${k}</td>
      <td class="mono text-gray-900">${v}</td>
    </tr>
  `).join('');
}

// ── Init ─────────────────────────────────────────────────────────────────────
(async () => {
  lucide.createIcons();
  const ok = await syncSupervisorSession();
  if (!ok) return;
  const cameras = await loadCameras();
  const running = cameras.find(c => c.is_running);
  if (running) {
    document.getElementById('camera-select').value = String(running.id);
    updateCameraButtons(cameras);
    renderFleetGrid(cameras);
    await loadZones(running.id);
    selectCamera(running.id);
  }
})();
