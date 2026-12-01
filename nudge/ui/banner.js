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

function button(label, onClick) {
  const b = el('button', 'btn', label);
  b.type = 'button';
  b.addEventListener('click', () => { b.disabled = true; onClick(); });  // no double Done
  return b;
}

// Called by Python via evaluate_js. b = {kind, title, items: Item[], more}
function render(b) {
  const root = document.getElementById('banner');
  const animate = !current;
  current = b;

  const rows = el('ul', 'items');
  for (const it of b.items.slice(0, 5)) {
    const row = el('li', 'item');
    row.append(
      el('span', 'text', it.text),
      el('span', 'meta' + (it.overdue ? ' overdue' : ''), it.meta),
      button('Done', () => action('done', it.id)),
    );
    rows.append(row);
  }

  const footer = el('div', 'banner-footer');
  for (const [a, label] of FOOTER[b.kind] || FOOTER.nag) footer.append(button(label, () => action(a)));

  root.replaceChildren(el('div', 'banner-title', b.title), rows);
  if (b.more > 0) root.append(el('p', 'more', `and ${b.more} more`));
  root.append(footer);

  root.className = 'banner ' + b.kind;
  root.hidden = false;
  if (animate) {
    void root.offsetWidth;   // restart the enter animation
    root.classList.add('enter');
  }
  resize();
}

function resize() {
  if (!ready) { resizePending = true; return; }
  // Synchronous on purpose: reading scrollHeight forces layout, and rAF is throttled while the
  // window is still hidden (Python renders first, then shows).
  api().banner_resize(document.body.scrollHeight);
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
document.addEventListener('DOMContentLoaded', () => { if (window.pywebview && window.pywebview.api && Object.keys(window.pywebview.api).length) onReady(); });
