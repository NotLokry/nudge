'use strict';

const api = () => window.pywebview.api;

const FOOTER = {
  nag: [['snooze_all_1h', 'Snooze all 1h'], ['dismiss', 'Dismiss'], ['open', 'Open']],
  summary: [['snooze_all_1h', 'Snooze all 1h'], ['dismiss', 'Dismiss'], ['open', 'Open']],
  timed: [['snooze_10m', 'Snooze 10m'], ['snooze_1h', 'Snooze 1h'], ['open', 'Open']],
};

let ready = false;
let current = null;        // banner on screen; null after a closing action, so the next render animates in
let resizePending = false;

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
}

const BELL = '<svg viewBox="0 0 24 24"><path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 20.5h4"/></svg>';
const CHECK = '<svg viewBox="0 0 24 24"><path d="M5 12.5l4.5 4.5L19 7.5"/></svg>';

function button(label, onClick, cls = 'btn') {
  const b = el('button', cls, label);
  b.type = 'button';
  b.addEventListener('click', () => { b.disabled = true; onClick(); });  // no double Done
  return b;
}

// Called by Python via evaluate_js. b = {kind, title, items: Item[], more}
function render(b) {
  const root = document.getElementById('banner');
  const animate = !current;
  current = b;

  const icon = el('div', 'app-icon');
  icon.innerHTML = BELL;
  const titles = el('div', 'b-titles');
  titles.append(el('div', 'b-app', 'Nudge'), el('div', 'b-sub', b.title));
  const head = el('div', 'b-head');
  head.append(icon, titles);

  const rows = el('ul', 'items group');
  for (const it of b.items.slice(0, 5)) {
    const row = el('li', 'item');
    const tick = button('', () => action('done', it.id), 'tick' + (it.overdue ? ' due' : ''));
    tick.innerHTML = CHECK;
    tick.title = 'Mark done';
    tick.setAttribute('aria-label', 'Mark done');
    row.append(tick, reminderText(it.text, it.important),
      el('span', 'meta' + (it.overdue ? ' overdue' : ''), it.meta));
    rows.append(row);
  }

  const footer = el('div', 'banner-footer');
  const acts = FOOTER[b.kind] || FOOTER.nag;
  acts.forEach(([a, label], i) => footer.append(
    button(label, () => action(a), i === acts.length - 1 ? 'btn primary' : 'btn')));

  root.replaceChildren(head, rows);
  if (b.more > 0) root.append(el('p', 'more', `and ${b.more} more`));
  root.append(footer);

  const look = b.look || {};
  const html = document.documentElement;
  if (look.theme) html.dataset.theme = look.theme;
  if (look.accent) html.style.setProperty('--accent', look.accent);
  html.dataset.glass = look.glass || 'solid';
  html.style.setProperty('--glass', String((look.opacity || 100) / 100));
  root.className = 'banner ' + b.kind + (look.size === 'compact' ? ' compact' : '');
  root.hidden = false;
  motion = look.animation || 'slide';
  setMotion(look.position || 'top-center');
  if (animate) enter();
  resize();
}

// (Re)plays the enter animation; Python also calls it when the banner moves to the mouse's screen.
function enter() {
  if (motion === 'none') return;
  const root = document.getElementById('banner');
  root.classList.remove('enter', 'leave');
  void root.offsetWidth;   // restart the animation
  root.classList.add('enter');
}

// Where the banner comes from: the screen edge it sits on (top/bottom first, then left/right);
// dead centre and "fade" zoom in gently instead.
let motion = 'slide';
function setMotion(position) {
  const [v, h] = position.split('-');
  let fx = '0px', fy = '0px', fs = '1';
  if (motion === 'fade') fs = '0.97';
  else if (v === 'top') fy = '-22px';
  else if (v === 'bottom') fy = '22px';
  else if (h === 'left') fx = '-26px';
  else if (h === 'right') fx = '26px';
  else fs = '0.9';
  const s = document.documentElement.style;
  s.setProperty('--fx', fx);
  s.setProperty('--fy', fy);
  s.setProperty('--fs', fs);
}

// Called by Python right before it hides the window.
function leave() {
  const root = document.getElementById('banner');
  root.classList.remove('enter');
  void root.offsetWidth;
  root.classList.add('leave');
}

function resize() {
  if (!ready) { resizePending = true; return; }
  // Synchronous on purpose: reading scrollHeight forces layout, and rAF is throttled while the
  // window is still hidden (Python renders first, then shows).
  // The banner itself, with its min-height: 100vh lifted: body.scrollHeight (and the min-height)
  // never report less than the window, so a window that starts tall (Linux) or a banner that
  // loses rows would never get shorter.
  const root = document.getElementById('banner');
  root.style.minHeight = '0';
  const h = root.offsetHeight;  // layout height: ignores the enter animation's scale
  root.style.minHeight = '';
  api().banner_resize(h);
}

function action(a, id = null) {
  if (!current) return;
  const lastItem = a === 'done' && current.items.length <= 1 && !current.more;
  if (a !== 'done' || lastItem) current = null;
  api().banner_action(a, id);
}

// pywebview injects the api after this script runs and then fires 'pywebviewready'.
function onReady() {
  ready = true;
  if (resizePending) resize();
}
window.addEventListener('pywebviewready', onReady);
// Linux: a hidden Qt window gets its real width only once shown, after the first render measured
// a narrow, wrapped banner. Measure again when the width changes (not the height: we set that).
let lastWidth = innerWidth;
window.addEventListener('resize', () => {
  if (innerWidth !== lastWidth && current) { lastWidth = innerWidth; resize(); }
});
document.addEventListener('DOMContentLoaded', () => { if (window.pywebview && window.pywebview.api && Object.keys(window.pywebview.api).length) onReady(); });
