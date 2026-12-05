'use strict';
// First-start guide: four short steps. Shown once (settings.welcome_done), again from Settings.
// Uses $, el, api from main.js.

const WELCOME = [
  {
    art: '<svg viewBox="0 0 24 24"><path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15zM10 20.5h4"/></svg>',
    title: 'Welcome to Nudge',
    body: [
      'Nudge keeps reminding you of things until they’re done — gently, but it won’t let you forget.',
      'It lives in the tray: the coloured dot by the clock (look under ^). Click it to open this window. Closing the window keeps Nudge running.',
    ],
  },
  {
    art: '<svg viewBox="0 0 24 24"><rect x="9" y="3" width="6" height="11" rx="3"/><path d="M5.5 11a6.5 6.5 0 0 0 13 0M12 17.5V21"/></svg>',
    title: 'Add a reminder',
    body: [
      'Click the microphone and just say it, or type it and press Enter. Say things the way you’d say them:',
    ],
    examples: ['call the dentist at 3', 'pay rent by Friday', 'drink water every day', 'in 30 minutes stretch'],
    after: 'Times are optional. Click a reminder’s text to fix it.',
  },
  {
    art: '<svg viewBox="0 0 24 24"><rect x="3" y="4" width="18" height="6" rx="2"/><path d="M7 7h6"/><rect x="3" y="14" width="18" height="6" rx="2" opacity=".35"/></svg>',
    title: 'It nudges you',
    body: [
      'Every so often a small banner lists what’s still open — tick things off right there, snooze them, or dismiss it.',
      'Reminders with a time get their own banner on time. Nothing pops up over full-screen games or videos, or during quiet hours (23:00–08:00).',
    ],
  },
  {
    art: '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9l2.1 2.1M17 17l2.1 2.1M4.9 19.1 7 17M17 7l2.1-2.1"/></svg>',
    title: 'Make it yours',
    body: [
      'The gear opens Settings: where banners appear, how often you’re nudged, sounds, theme, colours and see-through glass.',
      'Hover a reminder to star it (★ stays on top) or snooze it. Links in reminders are clickable, and repeating ones count your streak 🔥.',
    ],
  },
];

let welcomeStep = 0;

function showWelcome() {
  welcomeStep = 0;
  renderWelcome();
  $('#welcome').hidden = false;
  $('#welcome-next').focus();
}

function renderWelcome() {
  const s = WELCOME[welcomeStep];
  $('#welcome-art').innerHTML = s.art;  // constant SVG from this file, never user text
  $('#welcome-title').textContent = s.title;
  const body = $('#welcome-body');
  body.replaceChildren(...s.body.map((t) => el('p', null, t)));
  if (s.examples) {
    const list = el('div', 'welcome-examples');
    list.append(...s.examples.map((t) => el('span', 'chip', `“${t}”`)));
    body.append(list);
  }
  if (s.after) body.append(el('p', 'muted', s.after));
  $('#welcome-dots').replaceChildren(...WELCOME.map((_, i) => el('span', 'dot' + (i === welcomeStep ? ' on' : ''))));
  const last = welcomeStep === WELCOME.length - 1;
  $('#welcome-next').textContent = last ? 'Get started' : 'Next';
  $('#welcome-skip').textContent = welcomeStep ? 'Back' : 'Skip';
}

async function finishWelcome() {
  $('#welcome').hidden = true;
  try { await api().set_setting('welcome_done', true); } catch (_) { /* shown again next time */ }
}

$('#welcome-next').addEventListener('click', () => {
  if (welcomeStep < WELCOME.length - 1) { welcomeStep++; renderWelcome(); } else finishWelcome();
});
$('#welcome-skip').addEventListener('click', () => {
  if (welcomeStep) { welcomeStep--; renderWelcome(); } else finishWelcome();
});
document.addEventListener('keydown', (e) => {
  if ($('#welcome').hidden) return;
  if (e.key === 'Escape') finishWelcome();
  else if (e.key === 'ArrowRight') $('#welcome-next').click();
  else if (e.key === 'ArrowLeft' && welcomeStep) $('#welcome-skip').click();
});
