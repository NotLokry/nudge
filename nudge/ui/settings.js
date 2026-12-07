'use strict';
// Settings view. Uses $, el, api, applyLook from main.js. Every change saves at once.

// Wording: Windows, or a Linux desktop (pywebview's Qt WebEngine says "X11; Linux")
const LINUX = !navigator.userAgent.includes('Windows');
const SYS = LINUX ? 'system' : 'Windows';
const SYS_NAME = LINUX ? 'Your desktop' : 'Windows';
const ACCENTS = [['#F26B3A', 'Coral'], ['#0A84FF', 'Blue'], ['#30D158', 'Green'], ['#BF5AF2', 'Purple'], ['#FF375F', 'Pink']];

// [group, [[key, kind, label, options?, hint?]]]
const SCHEMA = [
  ['Banner', [
    ['test', 'test', 'Test banner', null, 'Shows a sample now. Leave it open and change the settings below to see them live.'],
    ['over_fullscreen', 'toggle', 'Show over fullscreen apps', null, 'Off: reminders wait until you leave a game or video.'],
    ['screen', 'select', 'Screen'],
    ['position', 'position', 'Position'],
    ['animation', 'segment', 'Animation', [['slide', 'Slide'], ['fade', 'Fade'], ['none', 'None']],
      'Slide comes in from the edge the banner sits on.'],
    ['auto_hide', 'segment', 'Hide automatically', [[0, 'Never'], [10, '10 s'], [30, '30 s'], [60, '60 s']]],
    ['banner_size', 'segment', 'Size', [['regular', 'Regular'], ['compact', 'Compact']]],
    ['banner_items', 'segment', 'Reminders shown', [[3, '3'], [5, '5'], [8, '8']]],
  ]],
  ['Nagging', [
    ['nag', 'nag', 'Remind me every', null, 'A random moment in this range. Never sooner than 10 min.'],
    ['escalation', 'toggle', 'Nag more when ignored', null, 'Old reminders shrink the gap toward the shortest time.'],
    ['quiet', 'quiet', 'Quiet hours'],
    ['quiet_weekends', 'toggle', 'Quiet on weekends', null, 'No banners on Saturday and Sunday.'],
    ['summary', 'toggle', 'Morning summary'],
  ]],
  ['Sound', [
    ['sound_when', 'segment', 'Play a sound', [['off', 'Off'], ['timed', 'Timed only'], ['all', 'Every banner']]],
    ['sound', 'sound', 'Sound'],
    ['volume', 'slider', 'Volume'],
  ]],
  ['Look', [
    ['theme', 'segment', 'Theme', [['dark', 'Dark'], ['light', 'Light'], ['auto', `Match ${SYS}`]],
      () => `${SYS_NAME} is in ${opts.windows_theme} mode right now${opts.values.theme === 'auto' ? ', so Nudge is too' : ''}. Match ${SYS} switches by itself when ${LINUX ? 'your desktop' : 'Windows'} does.`],
    ['accent', 'accent', 'Accent colour'],
    ['window_style', 'segment', 'Transparency', [['solid', 'Off'], ['clear', 'See-through'], ['frosted', 'Frosted glass']],
      'Applies to this window and the banner. Text always stays solid.'],
    ['opacity', 'opacity', 'Background tint', null, 'Lower = more of the desktop shows through.'],
  ]],
  ['General', [
    ['autostart', 'toggle', LINUX ? 'Start when you log in' : 'Start with Windows'],
    ['check_updates', 'toggle', 'Check for updates automatically', null,
      'Once a day Nudge asks GitHub whether a newer version exists. Nothing about you or your reminders is sent.'],
    ['update', 'update', 'Updates'],
    ['intro', 'button', 'Intro guide', ['Show', () => showWelcome()]],
    ['report', 'button', 'Report a problem', ['Report', () => api().report_problem()],
      'Opens a ready-filled GitHub issue (version, system version, recent log). You can read and edit it before sending.'],
  ]],
];

let opts = null;   // {values, screens, sounds}

async function setSetting(key, value) {
  try {
    const r = await api().set_setting(key, value);
    if (r && r.ok) opts.values = r.values;
    else showSettingsError((r && r.error) || 'Couldn’t save that');
  } catch (err) {
    showSettingsError(String((err && err.message) || err));
  }
  renderSettings();
}

let setErrTimer = 0;
function showSettingsError(msg) {
  const e = $('#settings-error');
  e.textContent = msg;
  clearTimeout(setErrTimer);
  setErrTimer = setTimeout(() => { e.textContent = ''; }, 4000);
}

function toggle(key) {
  const label = el('label', 'switch');
  const input = el('input');
  input.type = 'checkbox';
  input.checked = opts.values[key];
  input.addEventListener('change', () => setSetting(key, input.checked));
  label.append(input, el('span', 'knob'));
  return label;
}

function segment(key, choices) {
  const box = el('div', 'segment');
  box.setAttribute('role', 'group');
  for (const [v, text] of choices) {
    const b = el('button', null, text);
    b.type = 'button';
    b.setAttribute('aria-pressed', String(opts.values[key] === v));
    b.addEventListener('click', () => setSetting(key, v));
    box.append(b);
  }
  return box;
}

function select(key, choices) {
  const s = el('select');
  for (const { value, label } of choices) {
    const o = el('option', null, label);
    o.value = value;
    s.append(o);
  }
  s.value = opts.values[key];
  s.addEventListener('change', () => setSetting(key, s.value));
  return s;
}

function number(key, min, max) {
  const n = el('input', 'num');
  n.type = 'number';
  n.min = min;
  n.max = max;
  n.value = opts.values[key];
  n.addEventListener('change', () => setSetting(key, Math.round(Number(n.value))));
  return n;
}

function timeInput(key) {
  const t = el('input', 'time');
  t.type = 'time';
  t.value = opts.values[key];
  t.addEventListener('change', () => { if (t.value) setSetting(key, t.value); });
  return t;
}

function pair(a, b, suffix) {
  const box = el('div', 'pair');
  box.append(a, el('span', 'dash', '–'), b);
  if (suffix) box.append(el('span', 'unit', suffix));
  return box;
}

// 3×3 picker: each button is a little screen with the banner drawn where it would appear
function positionPicker() {
  const box = el('div', 'posgrid');
  box.setAttribute('role', 'group');
  for (const vert of ['top', 'middle', 'bottom']) {
    for (const horiz of ['left', 'center', 'right']) {
      const v = `${vert}-${horiz}`;
      const b = el('button', 'pos');   // data-* not classes: ".top" is the page header's class
      b.type = 'button';
      b.dataset.v = vert;
      b.dataset.h = horiz;
      const name = `${vert[0].toUpperCase()}${vert.slice(1)} ${horiz}`;
      b.title = name;
      b.setAttribute('aria-label', name);
      b.setAttribute('aria-pressed', String(opts.values.position === v));
      b.append(el('span', 'mini'));
      b.addEventListener('click', () => setSetting('position', v));
      box.append(b);
    }
  }
  return box;
}

function slider(key, min, max, step, onDone) {
  const box = el('div', 'pair');
  const r = el('input', 'slider');
  Object.assign(r, { type: 'range', min, max, step, value: opts.values[key] });
  const out = el('span', 'unit', `${opts.values[key]}%`);
  r.addEventListener('input', () => { out.textContent = `${r.value}%`; });
  r.addEventListener('change', async () => {
    await setSetting(key, Number(r.value));
    if (onDone) onDone();
  });
  box.append(r, out);
  return box;
}

function control(key, kind, options) {
  const v = opts.values;
  switch (kind) {
    case 'test': {
      const b = el('button', 'btn primary', 'Show');
      b.type = 'button';
      b.addEventListener('click', () => api().test_banner());
      return b;
    }
    case 'position': return positionPicker();
    case 'button': {
      const b = el('button', 'btn', options[0]);
      b.type = 'button';
      b.addEventListener('click', options[1]);
      return b;
    }
    case 'update': {
      const box = el('div', 'pair');
      const u = opts.update || {};
      const label = { available: `Version ${u.version} is available`, none: 'You’re up to date',
        error: u.error, downloading: `Downloading… ${u.progress}%` }[u.status] || `Version ${u.current || ''}`;
      const state = el('span', 'unit', label);
      const b = el('button', u.status === 'available' ? 'btn primary' : 'btn',
        u.status === 'available' ? (u.can_install ? 'Update' : 'Download') : 'Check now');
      b.type = 'button';
      b.addEventListener('click', async () => {
        b.disabled = true;
        state.textContent = 'Checking…';
        if (u.status === 'available') {
          await api().install_update();
          pollUpdate();
        }
        opts.update = await api().check_update();
        renderSettings();
      });
      box.append(state, b);
      return box;
    }
    case 'opacity': return slider('opacity', 20, 100, 5);
    case 'toggle': return toggle(key);
    case 'segment': return segment(key, options);
    case 'select': return select(key, opts.screens);
    case 'nag': return pair(number('nag_min', 10, 240), number('nag_max', 15, 480), 'min');
    case 'quiet': return pair(timeInput('quiet_start'), timeInput('quiet_end'));
    case 'sound': {
      const box = el('div', 'pair');
      const s = select('sound', opts.sounds.map((f) => ({ value: f, label: f.replace(/\.wav$/i, '') })));
      const play = el('button', 'icon-btn play');
      play.type = 'button';
      play.title = 'Play';
      play.setAttribute('aria-label', 'Play sound');
      play.innerHTML = '<svg viewBox="0 0 24 24"><path d="M8 5.5v13l10-6.5z" class="solid"/></svg>';
      play.addEventListener('click', () => api().preview_sound(s.value));
      box.append(s, play);
      return box;
    }
    case 'slider': return slider('volume', 0, 100, 5, () => api().preview_sound(opts.values.sound));
    case 'accent': {
      const box = el('div', 'swatches');
      const sys = el('button', 'swatch system');
      sys.type = 'button';
      sys.title = `${LINUX ? 'Desktop' : 'Windows'} accent colour`;
      sys.setAttribute('aria-label', sys.title);
      sys.style.background = opts.windows_accent;
      sys.setAttribute('aria-pressed', String(v.accent === 'system'));
      sys.addEventListener('click', () => setSetting('accent', 'system'));
      box.append(sys, el('span', 'swatch-sep'));
      for (const [hex, name] of ACCENTS) {
        const b = el('button', 'swatch');
        b.type = 'button';
        b.title = name;
        b.setAttribute('aria-label', name);
        b.style.background = hex;
        b.setAttribute('aria-pressed', String(v.accent.toLowerCase() === hex.toLowerCase()));
        b.addEventListener('click', () => setSetting('accent', hex));
        box.append(b);
      }
      const custom = el('input', 'custom-color');
      custom.type = 'color';
      custom.value = v.accent;
      custom.title = 'Custom colour';
      custom.setAttribute('aria-label', 'Custom colour');
      custom.classList.toggle('on', v.accent !== 'system' && !ACCENTS.some(([h]) => h.toLowerCase() === v.accent.toLowerCase()));
      if (v.accent === 'system') custom.value = opts.windows_accent;
      custom.addEventListener('change', () => setSetting('accent', custom.value));
      box.append(custom);
      return box;
    }
  }
  return el('span');
}

function renderSettings() {
  const root = $('#settings');
  const scroll = root.scrollTop;
  root.replaceChildren();
  for (const [group, rows] of SCHEMA) {
    root.append(el('h2', 'section-label', group));
    const ul = el('ul', 'items group settings-group');
    for (const [key, kind, label, options, hint] of rows) {
      const stacked = kind === 'segment' || kind === 'accent' || kind === 'position';
      const row = el('li', 'set-row' + (stacked ? ' stack' : ''));
      const text = el('div', 'set-text');
      text.append(el('span', 'set-label', label));
      const h = typeof hint === 'function' ? hint() : hint;
      if (h) text.append(el('span', 'set-hint', h));
      if (key === 'opacity') row.classList.toggle('off', opts.values.window_style === 'solid');      row.append(text, control(key, kind, options));
      ul.append(row);
    }
    root.append(ul);
  }
  if (opts.about) {  // version + where everything is saved (the portable app keeps it next to the exe)
    const about = el('div', 'about');
    const open = el('button', 'inline-btn', 'Open');
    open.type = 'button';
    open.addEventListener('click', () => api().open_data_folder());
    const path = el('span', 'path', opts.about.data_dir);
    path.title = opts.about.data_dir;
    about.append(el('span', null, `Nudge ${opts.about.version} · Data:`), path, open);
    const legal = el('div', 'about legal');
    for (const [label, doc] of [['Terms of Use', 'terms'], ['Privacy Policy', 'privacy'], ['User guide', 'guide']]) {
      const a = el('button', 'textlink', label);
      a.type = 'button';
      a.addEventListener('click', () => api().open_doc(doc));
      legal.append(a);
    }
    root.append(about, legal);
  }
  root.scrollTop = scroll;
}

async function openSettings() {
  try {
    opts = await api().get_settings();
    opts.about = await api().about();
    opts.update = await api().update_status();
  } catch (err) {
    showError(String((err && err.message) || err));
    return;
  }
  applyLook(opts.look);
  renderSettings();
  $('#settings').scrollTop = 0;
  $('#list-view').hidden = true;
  $('#settings-view').hidden = false;
}

function closeSettings() {
  $('#settings-view').hidden = true;
  $('#list-view').hidden = false;
  lastKey = '';
  refresh();
}

$('#open-settings').addEventListener('click', () => { if (ready) openSettings(); });
$('#close-settings').addEventListener('click', closeSettings);
