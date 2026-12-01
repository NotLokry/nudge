'use strict';

// Fake window.pywebview.api so the pages can be opened straight in a browser.
// Never installs inside the app: WebView2 exposes window.chrome.webview, and pywebview
// itself sets window.pywebview. Checked after load so a late real api still wins.
(function () {
  function install() {
    if (window.pywebview || (window.chrome && window.chrome.webview)) return;

    let next = 100;
    const state = {
      open: [
        { id: '1', text: 'Call the dentist', meta: 'overdue 2h', overdue: true, recurring: false },
        { id: '2', text: 'Send invoice to Marta', meta: '15:00', overdue: false, recurring: false },
        { id: '3', text: 'Drink water', meta: '↻ daily', overdue: false, recurring: true },
        { id: '4', text: 'Email Tom about rent', meta: '2d ago', overdue: false, recurring: false },
      ],
      later: [{ id: '5', text: 'Renew passport', meta: 'until Mon 08:00', overdue: false, recurring: false }],
      done: {
        today: [{ id: 'x1', text: 'Buy milk', when: '09:12' }],
        week: [{ id: 'x2', text: 'Book train tickets', when: 'Mon' }],
        earlier: [],
      },
      settings: { quiet_start: '23:00', quiet_end: '08:00' },
    };
    const ok = (extra) => Promise.resolve({ ok: true, ...extra });
    const find = (id) => state.open.find((i) => i.id === id) || state.later.find((i) => i.id === id);
    const drop = (id) => {
      state.open = state.open.filter((i) => i.id !== id);
      state.later = state.later.filter((i) => i.id !== id);
    };
    const add = (text) => {
      const id = String(next++);
      state.open.push({ id, text, meta: '', overdue: false, recurring: false });
      return id;
    };

    window.pywebview = {
      mock: true,
      api: {
        list: () => Promise.resolve(JSON.parse(JSON.stringify(state))),
        add_text(text) {
          if (!text.trim()) return Promise.resolve({ ok: false, error: 'Empty reminder' });
          add(text.trim());
          return ok();
        },
        start_recording: () => ok(),
        stop_recording: () => new Promise((res) => setTimeout(() => res({ ok: true, id: add('Water the plants') }), 1200)),
        complete(id) {
          const it = find(id);
          if (it) {
            drop(id);
            state.done.today.unshift({ id: 'd' + id, text: it.text, when: 'now' });
          }
          return ok();
        },
        uncomplete(id) {
          const d = state.done.today.concat(state.done.week, state.done.earlier).find((x) => x.id === id);
          for (const k of ['today', 'week', 'earlier']) state.done[k] = state.done[k].filter((x) => x.id !== id);
          if (d) add(d.text);
          return ok();
        },
        snooze(id, what) {
          const it = find(id);
          if (it) {
            drop(id);
            state.later.push({ ...it, meta: 'until +' + what, overdue: false });
          }
          return ok();
        },
        edit_text: (id) => Promise.resolve((find(id) || {}).text || ''),
        save_edit(id, text) {
          const it = find(id);
          if (it) it.text = text;
          return ok();
        },
        clear_time(id) {
          const it = find(id);
          if (it) Object.assign(it, { meta: '', overdue: false, recurring: false });
          return ok();
        },
        delete(id) { drop(id); return ok(); },
        set_quiet_hours(start, end) { Object.assign(state.settings, { quiet_start: start, quiet_end: end }); return ok(); },
        banner_action(action, id) { console.log('banner_action', action, id); return ok(); },
        banner_resize(h) { window.lastBannerHeight = h; console.log('banner_resize', h); return ok(); },
      },
    };
    window.dispatchEvent(new Event('pywebview.ready'));

    if (document.body.dataset.page === 'banner') {
      render({ kind: 'nag', title: '3 things still open', items: state.open.slice(0, 3), more: 0 });
    }
  }

  window.addEventListener('load', () => setTimeout(install, 300));
})();
