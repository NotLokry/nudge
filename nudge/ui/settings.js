'use strict';
// Settings view. Uses $, el, api, applyLook from main.js. Every change saves at once.

const ACCENTS = [['#F26B3A', 'Coral'], ['#0A84FF', 'Blue'], ['#30D158', 'Green'], ['#BF5AF2', 'Purple'], ['#FF375F', 'Pink']];

// [group, [[key, kind, label, options?, hint?]]]
const SCHEMA = [
  ['Banner', [
    ['over_fullscreen', 'toggle', 'Show over fullscreen apps', null, 'Off: reminders wait until you leave a game or video.'],
    ['screen', 'select', 'Screen'],
    ['position', 'segment', 'Position', [['top-center', 'Top'], ['top-right', 'Top right'], ['bottom-right', 'Bottom right']]],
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
    ['theme', 'segment', 'Theme', [['dark', 'Dark'], ['light', 'Light'], ['auto', 'Match Windows']]],
    ['accent', 'accent', 'Accent colour'],
  ]],
  ['General', [
    ['autostart', 'toggle', 'Start with Windows'],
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

function control(key, kind, options) {
  const v = opts.values;
  switch (kind) {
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
    case 'slider': {
      const box = el('div', 'pair');
      const r = el('input', 'slider');
      r.type = 'range';
      r.min = 0;
      r.max = 100;
      r.step = 5;
      r.value = v.volume;
      const out = el('span', 'unit', `${v.volume}%`);
      r.addEventListener('input', () => { out.textContent = `${r.value}%`; });
      r.addEventListener('change', async () => {
        await setSetting('volume', Number(r.value));
        api().preview_sound(opts.values.sound);
      });
      box.append(r, out);
      return box;
    }
    case 'accent': {
      const box = el('div', 'swatches');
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
      custom.classList.toggle('on', !ACCENTS.some(([h]) => h.toLowerCase() === v.accent.toLowerCase()));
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
      const stacked = kind === 'segment' || kind === 'accent';
      const row = el('li', 'set-row' + (stacked ? ' stack' : ''));
      const text = el('div', 'set-text');
      text.append(el('span', 'set-label', label));
      if (hint) text.append(el('span', 'set-hint', hint));
      row.append(text, control(key, kind, options));
      ul.append(row);
    }
    root.append(ul);
  }
  root.scrollTop = scroll;
}

async function openSettings() {
  try {
    opts = await api().get_settings();
  } catch (err) {
    showError(String((err && err.message) || err));
    return;
  }
  applyLook(opts.look);
  renderSettings();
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
