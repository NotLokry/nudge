'use strict';

const $ = (sel) => document.querySelector(sel);
const api = () => window.pywebview.api;

const ICONS = {
  mic: '<svg viewBox="0 0 24 24"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21"/></svg>',
  clock: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12l3 2"/></svg>',
  pencil: '<svg viewBox="0 0 24 24"><path d="M4 20h4L19 9l-4-4L4 16v4zM13.5 6.5l4 4"/></svg>',
  clear: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5V12M6 6l12 12"/></svg>',
  x: '<svg viewBox="0 0 24 24"><path d="M6.5 6.5l11 11M17.5 6.5l-11 11"/></svg>',
  check: '<svg viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>',
  stop: '<svg viewBox="0 0 24 24"><rect x="7" y="7" width="10" height="10" rx="2.5" class="solid"/></svg>',
  star: '<svg viewBox="0 0 24 24"><path d="M12 3.8l2.5 5.2 5.7.8-4.1 4 1 5.6L12 16.7l-5.1 2.7 1-5.6-4.1-4 5.7-.8z"/></svg>',
  starOn: '<svg viewBox="0 0 24 24"><path class="solid" d="M12 3.8l2.5 5.2 5.7.8-4.1 4 1 5.6L12 16.7l-5.1 2.7 1-5.6-4.1-4 5.7-.8z"/></svg>',
};
const SNOOZE = [['30m', '30 min'], ['1h', '1 hour'], ['3h', '3 hours'], ['tomorrow', 'Tomorrow']];

let ready = false;
let editing = false;
let lastKey = '';
let known = null;          // ids seen on the last render; null until first render (no flash on load)
let recState = 'idle';     // idle | recording | transcribing
let errTimer = 0;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

function iconBtn(icon, title, onClick, cls = '') {
  const b = el('button', 'icon-btn ' + cls);
  b.type = 'button';
  b.title = title;
  b.setAttribute('aria-label', title);
  b.innerHTML = ICONS[icon];
  b.addEventListener('click', (e) => { e.stopPropagation(); onClick(); });
  return b;
}

// msg, plus an optional [label, onClick] button (stays up longer so it can be clicked)
function showError(msg, action) {
  const e = $('#error');
  e.replaceChildren(msg);
  if (action) {
    const b = el('button', 'inline-btn', action[0]);
    b.type = 'button';
    b.addEventListener('click', action[1]);
    e.append(' ', b);
  }
  clearTimeout(errTimer);
  errTimer = setTimeout(() => { e.textContent = ''; }, action ? 12000 : 4000);
}

// First run downloads the speech model: show progress and keep Record off until it's ready.
let speechReady = false;
async function watchSpeech() {
  let s;
  try { s = await api().speech_status(); } catch (_) { return setTimeout(watchSpeech, 2000); }
  const box = $('#speech');
  speechReady = s.status === 'ready';
  $('#record').classList.toggle('waiting', !speechReady && recState === 'idle');
  if (s.status === 'downloading') {
    box.replaceChildren(el('span', 'spinner'), ` Downloading the speech model… ${s.progress}% (one time, ~480 MB). Typing works meanwhile.`);
  } else if (s.status === 'error') {
    const retry = el('button', 'inline-btn', 'Retry');
    retry.type = 'button';
    retry.addEventListener('click', () => { api().retry_speech(); box.textContent = 'Retrying…'; setTimeout(watchSpeech, 800); });
    box.replaceChildren(`${s.error} Typing still works.`, ' ', retry);
    return;  // wait for Retry
  } else if (s.status === 'loading' || s.status === 'idle') {
    box.replaceChildren(el('span', 'spinner'), ' Getting voice input ready…');
  }
  box.hidden = speechReady;
  if (!speechReady) setTimeout(watchSpeech, 1000);
}

// Runs an api call; shows {ok: false, error} or exceptions as the error line.
async function call(fn) {
  try {
    const r = await fn();
    if (r && r.ok === false) showError(r.error || 'Something went wrong');
    return r;
  } catch (err) {
    showError(String((err && err.message) || err));
    return null;
  }
}

async function act(fn) {
  await call(fn);
  await refresh();
}

// ---------- rendering ----------

async function refresh() {
  if (!ready || editing) return;
  try {
    const data = await api().list();
    const key = JSON.stringify(data);
    if (editing || key === lastKey) return;
    lastKey = key;
    render(data);
  } catch (err) {
    console.error('refresh failed', err);
  }
}

function render(d) {
  const ids = new Set([...d.open, ...d.later].map((i) => i.id));
  const fresh = known ? new Set([...ids].filter((id) => !known.has(id))) : new Set();
  known = ids;

  $('#open').replaceChildren(...d.open.map((it) => itemRow(it, fresh.has(it.id))));
  $('#open-empty').hidden = d.open.length > 0;
  $('#open-count').textContent = d.open.length || '';

  $('#later-list').replaceChildren(...d.later.map((it) => itemRow(it, fresh.has(it.id))));
  $('#later-count').textContent = d.later.length;
  $('#later').hidden = !d.later.length;

  const groups = [['Today', d.done.today], ['This week', d.done.week], ['Earlier', d.done.earlier]];
  const doneList = $('#done-list');
  doneList.replaceChildren();
  let n = 0;
  for (const [label, items] of groups) {
    if (!items.length) continue;
    n += items.length;
    const ul = el('ul', 'items group');
    ul.append(...items.map(doneRow));
    doneList.append(el('div', 'group-label', label), ul);
  }
  $('#done-count').textContent = n;
  $('#done').hidden = !n;

  applyLook(d.look);
  renderUpdate(d.update);
  if (d.welcome && !welcomeOffered) {
    welcomeOffered = true;
    showWelcome();
  }
}

let welcomeOffered = false;

// "Nudge X is available" bar; while downloading it polls for progress.
function renderUpdate(u) {
  const box = $('#update');
  box.hidden = !u;
  if (!u) return;
  if (u.status === 'available') {
    const go = el('button', 'inline-btn', u.can_install ? 'Update' : 'Download');
    go.type = 'button';
    go.addEventListener('click', async () => {
      go.disabled = true;
      await call(() => api().install_update());
      pollUpdate();
    });
    const later = el('button', 'inline-btn quiet', 'Later');
    later.type = 'button';
    later.addEventListener('click', () => act(() => api().skip_update()));
    box.replaceChildren(`Nudge ${u.version} is available.`, ' ', go, ' ', later);
  } else if (u.status === 'downloading') {
    box.replaceChildren(el('span', 'spinner'), ` Downloading Nudge ${u.version}… ${u.progress}%`);
  } else if (u.status === 'ready') {
    box.replaceChildren(el('span', 'spinner'), ' Installing — Nudge will restart in a moment.');
  }
}

async function pollUpdate() {
  let u;
  try { u = await api().update_status(); } catch (_) { return; }
  if (u.status === 'error') return showError(u.error);
  renderUpdate(u);
  if (u.status === 'downloading' || u.status === 'ready') setTimeout(pollUpdate, 1000);
}

// Theme and accent come from Settings; shared with settings.js.
function applyLook(look) {
  if (!look) return;
  const root = document.documentElement;
  root.dataset.theme = look.theme;
  root.dataset.glass = look.glass || 'solid';
  root.style.setProperty('--accent', look.accent);
  root.style.setProperty('--glass', String((look.opacity || 100) / 100));
}

function itemRow(it, flash) {
  const row = el('li', 'item' + (flash ? ' flash' : ''));

  const tick = el('button', 'tick' + (it.overdue ? ' due' : ''));
  tick.type = 'button';
  tick.title = 'Mark done';
  tick.innerHTML = ICONS.check;
  tick.addEventListener('click', () => {   // disabled while in flight: a double-click logs one Done
    tick.disabled = true;
    act(() => api().complete(it.id)).finally(() => { tick.disabled = false; });
  });

  const text = reminderText(it.text, it.important);
  text.addEventListener('click', () => startEdit(row, it));

  const meta = el('span', 'meta' + (it.overdue ? ' overdue' : ''), it.meta);

  const menu = el('div', 'menu');
  for (const [what, label] of SNOOZE) {
    const b = el('button', null, label);
    b.type = 'button';
    b.addEventListener('click', (e) => {
      e.stopPropagation();
      closeMenus();
      act(() => api().snooze(it.id, what));
    });
    menu.append(b);
  }

  const actions = el('div', 'actions');
  actions.append(iconBtn(it.important ? 'starOn' : 'star', it.important ? 'Unstar' : 'Mark important',
    () => act(() => api().set_important(it.id, !it.important)), it.important ? 'starred' : ''));
  actions.append(iconBtn('clock', 'Snooze', () => {
    const wasOpen = row.classList.contains('menu-open');
    closeMenus();
    row.classList.toggle('menu-open', !wasOpen);
  }), menu, iconBtn('pencil', 'Edit', () => startEdit(row, it)));
  if (it.meta && !it.meta.endsWith('ago')) {
    actions.append(iconBtn('clear', 'Clear time', () => act(() => api().clear_time(it.id))));
  }
  actions.append(iconBtn('x', 'Delete', () => act(() => api().delete(it.id)), 'danger'));

  row.append(tick, body(text, meta), actions);
  return row;
}

// Apple-style row body: title with the time/repeat as a smaller line underneath.
function body(text, meta) {
  const b = el('div', 'body');
  b.append(text);
  if (meta.textContent) b.append(meta);
  return b;
}

function doneRow(d) {
  const row = el('li', 'item done-item');
  const tick = el('button', 'tick checked');
  tick.type = 'button';
  tick.title = 'Mark not done';
  tick.innerHTML = ICONS.check;
  tick.addEventListener('click', () => {
    tick.disabled = true;
    act(() => api().uncomplete(d.id)).finally(() => { tick.disabled = false; });
  });
  row.append(tick, body(reminderText(d.text, false), el('span', 'meta', d.when)));
  return row;
}

function closeMenus() {
  document.querySelectorAll('.item.menu-open').forEach((r) => r.classList.remove('menu-open'));
}

// ---------- inline edit ----------

async function startEdit(row, it) {
  if (editing) return;
  editing = true;            // also holds off refresh() while the input is open
  closeMenus();
  let value = it.text;
  try { value = await api().edit_text(it.id); } catch (_) { /* fall back to display text */ }

  const input = el('input', 'edit');
  input.value = value;
  input.setAttribute('aria-label', 'Edit reminder');
  row.querySelector('.text').replaceWith(input);
  row.classList.add('editing');
  input.focus();
  input.setSelectionRange(value.length, value.length);

  let finished = false;
  const finish = async (save) => {
    if (finished) return;
    finished = true;
    const text = input.value.trim();
    if (save && text) await call(() => api().save_edit(it.id, text));
    editing = false;
    lastKey = '';            // force a re-render so the row drops the input
    refresh();
  };
  input.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.isComposing) finish(true);
    else if (e.key === 'Escape') finish(false);
  });
  input.addEventListener('blur', () => finish(true));   // Alt-Tab keeps the edit; Escape cancels
}

// ---------- add: typing and recording ----------

function setRec(state) {
  recState = state;
  const b = $('#record');
  b.className = 'record ' + state;
  b.disabled = state === 'transcribing';
  b.innerHTML = state === 'transcribing' ? '<span class="spinner"></span>'
    : state === 'recording' ? ICONS.stop : ICONS.mic;
  b.title = { idle: 'Record a reminder', recording: 'Stop and save', transcribing: 'Transcribing…' }[state];
  b.setAttribute('aria-label', b.title);
}

async function toggleRecord() {
  if (!ready || recState === 'transcribing') return;
  if (recState === 'idle') {
    if (!speechReady) {
      showError('Voice input is still getting ready — type the reminder for now.');
      return;
    }
    let r;
    try { r = await api().start_recording(); } catch (err) { return showError(String(err)); }
    if (r && r.fix === 'mic') {
      showError(r.error, ['Open settings', () => api().open_mic_settings()]);
    } else if (r && !r.ok) {
      showError(r.error || 'Something went wrong');
    }
    if (r && r.ok) setRec('recording');
  } else {
    setRec('transcribing');
    await call(() => api().stop_recording());
    setRec('idle');
    refresh();
  }
}

function startRecording() {
  if (recState === 'idle') toggleRecord();
}

$('#record').addEventListener('click', toggleRecord);
$('#win-close').addEventListener('click', () => { if (ready) api().hide_main(); });
$('#win-min').addEventListener('click', () => { if (ready) api().minimize(); });

$('#new').addEventListener('keydown', async (e) => {
  if (e.key !== 'Enter' || e.isComposing || !ready) return;
  const input = e.target;
  const v = input.value;
  input.value = '';          // cleared first: a second Enter can't add it again
  const r = await call(() => api().add_text(v));
  if (!(r && r.ok)) input.value = v;
  refresh();
});

document.addEventListener('click', closeMenus);

setRec('idle');

// pywebview injects window.pywebview asynchronously and fires this once the api is usable.
function onReady() {
  if (ready) return;
  ready = true;
  refresh();
  watchSpeech();
  // snoozes end and labels age without any user action; skip while a snooze menu is open
  setInterval(() => { if (!document.querySelector('.item.menu-open')) refresh(); }, 30000);
}
window.addEventListener('pywebviewready', onReady);
document.addEventListener('DOMContentLoaded', () => { if (window.pywebview && window.pywebview.api && Object.keys(window.pywebview.api).length) onReady(); });
