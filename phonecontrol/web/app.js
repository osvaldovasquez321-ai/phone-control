'use strict';

const $ = (sel) => document.querySelector(sel);
const TOKEN_KEY = 'phonecontrol.token';

const params = new URLSearchParams(location.search);
let token = params.get('token') || localStorage.getItem(TOKEN_KEY) || '';
if (params.get('token')) {
  localStorage.setItem(TOKEN_KEY, params.get('token'));
  params.delete('token');
  const clean = location.pathname + (params.toString() ? '?' + params.toString() : '');
  history.replaceState(null, '', clean);
}

const state = {
  device: null,
  streaming: true,
  shotTimer: null,
  blobUrl: null,
};

/* --------------------------------------------------------------- utilidades */

async function api(path, options = {}) {
  const headers = Object.assign({}, options.headers || {});
  if (token) headers['X-Auth-Token'] = token;
  headers['ngrok-skip-browser-warning'] = 'true';
  if (options.body !== undefined) headers['Content-Type'] = 'application/json';
  const res = await fetch(path, { ...options, headers, cache: 'no-store' });
  if (res.status === 401) {
    openTokenDialog();
    throw new Error('token requerido');
  }
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || 'Error ' + res.status);
  return data;
}

let toastTimer = null;
function toast(message) {
  const el = $('#toast');
  el.textContent = message;
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 4000);
}

function setConn(kind) {
  const dot = $('#conn-dot');
  dot.className = 'dot' + (kind === 'ok' ? ' ok' : kind === 'busy' ? ' busy' : '');
}

function flashAt(clientX, clientY) {
  const flash = $('#flash');
  const rect = $('#screen-box').getBoundingClientRect();
  flash.style.left = (clientX - rect.left) + 'px';
  flash.style.top = (clientY - rect.top) + 'px';
  flash.classList.remove('on');
  void flash.offsetWidth;
  flash.classList.add('on');
}

function toDevice(clientX, clientY) {
  const rect = $('#screen').getBoundingClientRect();
  if (!state.device || !state.device.width || !state.device.height || !rect.width) return null;
  const w = state.device.width;
  const h = state.device.height;
  const scale = Math.min(rect.width / w, rect.height / h);
  const offX = rect.left + (rect.width - w * scale) / 2;
  const offY = rect.top + (rect.height - h * scale) / 2;
  const x = (clientX - offX) / scale;
  const y = (clientY - offY) / scale;
  if (x < 0 || y < 0 || x > w || y > h) return null;
  return { x: Math.round(x), y: Math.round(y) };
}

/* ------------------------------------------------------------------- estado */

async function refreshStatus() {
  try {
    const data = await api('/api/status');
    state.device = data.device;
    const d = state.device;
    $('#device-line').textContent =
      `${d.model || 'Android'} · ${d.width}×${d.height} · ${d.serial}`;
    if (d.width && d.height) {
      $('#screen-box').style.aspectRatio = `${d.width} / ${d.height}`;
    }
    renderBattery(d.battery);
    setConn('ok');
    $('#overlay').classList.add('hidden');
  } catch (err) {
    if (err.message === 'token requerido') return;
    setConn('bad');
    const overlay = $('#overlay');
    overlay.classList.remove('hidden');
    overlay.textContent = err.message;
  }
}

function renderBattery(battery) {
  if (!battery) return;
  const level = battery.level;
  const fill = $('#battery-fill');
  if (level === null || level === undefined) {
    $('#battery-text').textContent = 'sin datos';
    return;
  }
  fill.style.width = Math.max(0, Math.min(100, level)) + '%';
  fill.style.background = level < 20 ? '#f85149' : level < 50 ? '#d29922' : '#3fb950';
  $('#battery-text').textContent = `${level}%${battery.charging ? ' ⚡' : ''}`;
}

/* --------------------------------------------------------------- capturas */

async function frameLoop() {
  if (!state.streaming || document.hidden) {
    schedule(1400);
    return;
  }
  try {
    const headers = token ? { 'X-Auth-Token': token } : {};
    headers['ngrok-skip-browser-warning'] = 'true';
    const res = await fetch('/api/screenshot?t=' + Date.now(), {
      headers,
      cache: 'no-store',
    });
    if (res.status === 401) {
      openTokenDialog();
      setConn('busy');
    } else if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      throw new Error(data.error || 'Error ' + res.status);
    } else {
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const previous = state.blobUrl;
      state.blobUrl = url;
      $('#screen').src = url;
      if (previous) setTimeout(() => URL.revokeObjectURL(previous), 1500);
      setConn('ok');
      $('#overlay').classList.add('hidden');
    }
  } catch (err) {
    if (err.message !== 'token requerido') {
      setConn('bad');
      const overlay = $('#overlay');
      overlay.classList.remove('hidden');
      overlay.textContent = 'Sin conexión: ' + err.message;
    }
  }
  schedule(700);
}

function schedule(ms) {
  clearTimeout(state.shotTimer);
  state.shotTimer = setTimeout(frameLoop, ms);
}

/* --------------------------------------------------------------- gestos */

let gesture = null;
const box = $('#screen-box');

box.addEventListener('pointerdown', (event) => {
  if (event.button !== undefined && event.button !== 0) return;
  gesture = { x: event.clientX, y: event.clientY, t: performance.now() };
  box.setPointerCapture(event.pointerId);
});

box.addEventListener('pointerup', async (event) => {
  if (!gesture) return;
  const start = gesture;
  gesture = null;
  const from = toDevice(start.x, start.y);
  const to = toDevice(event.clientX, event.clientY);
  if (!from || !to) return;
  const distance = Math.hypot(event.clientX - start.x, event.clientY - start.y);
  const duration = Math.max(60, Math.min(Math.round(performance.now() - start.t), 1500));
  flashAt(event.clientX, event.clientY);
  try {
    if (distance < 14) {
      await api('/api/tap', {
        method: 'POST',
        body: JSON.stringify({ x: from.x, y: from.y }),
      });
    } else {
      await api('/api/swipe', {
        method: 'POST',
        body: JSON.stringify({
          x1: from.x, y1: from.y, x2: to.x, y2: to.y, duration,
        }),
      });
    }
  } catch (err) {
    if (err.message !== 'token requerido') toast(err.message);
  }
});

box.addEventListener('pointercancel', () => { gesture = null; });

/* --------------------------------------------------------------- controles */

async function pressKey(name) {
  try {
    await api('/api/key', { method: 'POST', body: JSON.stringify({ key: name }) });
    if (['power', 'sleep', 'wakeup'].includes(name)) {
      setTimeout(refreshStatus, 1500);
    }
  } catch (err) {
    if (err.message !== 'token requerido') toast(err.message);
  }
}

document.querySelectorAll('[data-key]').forEach((button) => {
  button.addEventListener('click', () => pressKey(button.dataset.key));
});

$('#text-form').addEventListener('submit', async (event) => {
  event.preventDefault();
  const input = $('#text-input');
  const value = input.value;
  if (!value.trim()) return;
  try {
    await api('/api/text', { method: 'POST', body: JSON.stringify({ text: value }) });
    input.value = '';
    input.focus();
  } catch (err) {
    if (err.message !== 'token requerido') toast(err.message);
  }
});

$('#btn-apps').addEventListener('click', loadApps);

async function loadApps() {
  const list = $('#apps-list');
  list.textContent = 'Cargando…';
  try {
    const data = await api('/api/apps');
    list.innerHTML = '';
    $('#apps-count').textContent = data.packages.length + ' apps';
    for (const pkg of data.packages) {
      const button = document.createElement('button');
      button.textContent = pkg;
      button.title = 'Abrir ' + pkg;
      button.addEventListener('click', () => launchApp(pkg));
      list.appendChild(button);
    }
    if (!data.packages.length) list.textContent = 'No hay apps de usuario.';
  } catch (err) {
    list.textContent = '';
    if (err.message !== 'token requerido') toast(err.message);
  }
}

async function launchApp(pkg) {
  try {
    await api('/api/launch', { method: 'POST', body: JSON.stringify({ package: pkg }) });
    toast('Abriendo ' + pkg);
    setTimeout(refreshStatus, 1200);
  } catch (err) {
    if (err.message !== 'token requerido') toast(err.message);
  }
}

/* ------------------------------------------------------------------ token */

function openTokenDialog() {
  const dialog = $('#token-dialog');
  if (dialog.hidden) {
    $('#token-input').value = token;
    dialog.hidden = false;
    $('#token-input').focus();
  }
}

function closeTokenDialog() {
  $('#token-dialog').hidden = true;
}

$('#btn-token').addEventListener('click', openTokenDialog);
$('#token-cancel').addEventListener('click', closeTokenDialog);
$('#token-form').addEventListener('submit', (event) => {
  event.preventDefault();
  token = $('#token-input').value.trim();
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
  closeTokenDialog();
  refreshStatus();
});

/* -------------------------------------------------------------- atajos */

document.addEventListener('keydown', (event) => {
  const target = event.target;
  if (target instanceof HTMLInputElement || target instanceof HTMLTextAreaElement) return;
  if (event.key === 'Escape') {
    event.preventDefault();
    pressKey('back');
  }
});

$('#stream-toggle').addEventListener('change', (event) => {
  state.streaming = event.target.checked;
});

document.addEventListener('visibilitychange', () => {
  if (!document.hidden) schedule(100);
});

/* -------------------------------------------------------------- terminal */

const termPane = $('#terminal-pane');
let term = null;
let fitAddon = null;
let termId = null;
let termCursor = 0;
let termTimer = null;
let termOpening = false;

function termStatus(text, kind) {
  const el = $('#term-status');
  el.textContent = text;
  el.style.color = kind === 'ok' ? 'var(--accent)' : kind === 'bad' ? 'var(--danger)' : '';
}

function ensureTerm() {
  if (term) return;
  if (typeof Terminal === 'undefined' || typeof FitAddon === 'undefined') {
    termStatus('no se pudo cargar xterm', 'bad');
    return;
  }
  term = new Terminal({
    cursorBlink: true,
    fontFamily: 'ui-monospace, "JetBrains Mono", "Fira Code", monospace',
    fontSize: 13,
    scrollback: 5000,
    theme: {
      background: '#000000',
      foreground: '#e6edf3',
      cursor: '#3fb950',
      selectionBackground: '#264f78',
    },
  });
  fitAddon = new FitAddon.FitAddon();
  term.loadAddon(fitAddon);
  term.open($('#terminal'));
  term.onData((data) => {
    if (!termId) return;
    api('/api/terminal/input', {
      method: 'POST',
      body: JSON.stringify({ id: termId, data }),
    }).catch((err) => {
      if (err.message !== 'token requerido') termStatus(err.message, 'bad');
    });
  });
  term.onResize(({ cols, rows }) => {
    if (!termId) return;
    api('/api/terminal/resize', {
      method: 'POST',
      body: JSON.stringify({ id: termId, cols, rows }),
    }).catch(() => {});
  });
  window.addEventListener('resize', () => {
    if (!termPane.hidden) fitNow();
  });
}

function fitNow() {
  if (!fitAddon || termPane.hidden) return;
  try {
    fitAddon.fit();
  } catch (err) {
    /* el panel todavía no tiene tamaño */
  }
}

function stopPolling() {
  clearTimeout(termTimer);
  termTimer = null;
}

async function openTermSession() {
  if (termOpening) return;
  ensureTerm();
  if (!term) return;
  if (termId) {
    termStatus('conectado', 'ok');
    term.focus();
    pollTerminal();
    return;
  }
  termOpening = true;
  termStatus('conectando…');
  try {
    const data = await api('/api/terminal/open', {
      method: 'POST',
      body: JSON.stringify({ cols: term.cols || 80, rows: term.rows || 24 }),
    });
    termId = data.id;
    termCursor = 0;
    term.reset();
    termStatus('conectado', 'ok');
    term.focus();
    pollTerminal();
  } catch (err) {
    termStatus(err.message, 'bad');
    if (err.message !== 'token requerido') toast(err.message);
  } finally {
    termOpening = false;
  }
}

async function pollTerminal() {
  stopPolling();
  if (!termId || termPane.hidden) return;
  try {
    const data = await api(
      `/api/terminal/read?id=${encodeURIComponent(termId)}&since=${termCursor}`
    );
    if (data.data) {
      const raw = atob(data.data);
      const bytes = new Uint8Array(raw.length);
      for (let i = 0; i < raw.length; i += 1) bytes[i] = raw.charCodeAt(i);
      term.write(bytes);
    }
    if (data.lost) term.write('\r\n[se perdió parte de la salida]\r\n');
    termCursor = data.cursor;
    if (!data.alive) {
      termStatus('sesión terminada');
      termId = null;
      return;
    }
  } catch (err) {
    if (err.message === 'token requerido') {
      termStatus('token requerido', 'bad');
      return;
    }
    termStatus(err.message, 'bad');
  }
  termTimer = setTimeout(pollTerminal, 120);
}

async function closeTermSession(silent) {
  stopPolling();
  const id = termId;
  termId = null;
  termCursor = 0;
  if (id) {
    try {
      await api('/api/terminal/close', {
        method: 'POST',
        body: JSON.stringify({ id }),
      });
    } catch (err) {
      if (!silent && err.message !== 'token requerido') toast(err.message);
    }
  }
  if (term) term.reset();
  termStatus('desconectado');
}

function showTerminal() {
  termPane.hidden = false;
  ensureTerm();
  requestAnimationFrame(() => {
    fitNow();
    if (term) term.focus();
  });
  if (termId) pollTerminal();
  else openTermSession();
}

function hideTerminal() {
  stopPolling();
  termPane.hidden = true;
}

$('#btn-terminal').addEventListener('click', showTerminal);
$('#btn-term-back').addEventListener('click', hideTerminal);
$('#btn-term-close').addEventListener('click', () => closeTermSession(false));
$('#btn-term-open').addEventListener('click', async () => {
  await closeTermSession(true);
  await openTermSession();
});

/* ------------------------------------------------------------------- init */

(async function init() {
  try {
    const health = await api('/api/health');
    if (health.auth && !token) openTokenDialog();
  } catch (err) {
    if (err.message === 'token requerido') openTokenDialog();
  }
  refreshStatus();
  setInterval(refreshStatus, 10000);
  frameLoop();
})();
