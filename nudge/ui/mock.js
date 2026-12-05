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
        { id: '1', text: 'Call the dentist', meta: 'overdue 2h', overdue: true, recurring: false, important: true },
        { id: '2', text: '3d print stuff', meta: 'due Fri', overdue: false, recurring: false },
        { id: '6', text: 'Watch the show https://www.facebook.com/groups/example', meta: '', overdue: false, recurring: false },
        { id: '3', text: 'Drink water', meta: '↻ daily · 🔥 6 days', overdue: false, recurring: true },
        { id: '4', text: 'Email Tom about rent', meta: '2d ago', overdue: false, recurring: false },
      ],
      later: [{ id: '5', text: 'Renew passport', meta: 'until Mon 08:00', overdue: false, recurring: false }],
      done: {
        today: [{ id: 'x1', text: 'Buy milk', when: '09:12' }],
        week: [{ id: 'x2', text: 'Book train tickets', when: 'Mon' }],
        earlier: [],
      },
      look: { theme: 'dark', accent: '#F26B3A', size: 'regular' },
      update: { status: 'available', version: '1.1.0', current: '1.0.0', can_install: true },
      welcome: true,
    };
    const values = {
      quiet_start: '23:00', quiet_end: '08:00', quiet_weekends: false, over_fullscreen: false,
      screen: 'primary', position: 'top-center', auto_hide: 0, banner_size: 'regular', banner_items: 5,
      nag_min: 20, nag_max: 60, escalation: true, summary: true, sound_when: 'timed',
      sound: 'Windows Notify System Generic.wav', volume: 80, theme: 'dark', accent: '#F26B3A', autostart: true,
      window_style: 'solid', opacity: 85, animation: 'slide',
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
        set_important(id, on) { const it = find(id); if (it) it.important = on; return ok(); },
        open_link(url) { console.log('open', url); return ok(); },
        speech_status: () => Promise.resolve(window.mockSpeech || { status: 'ready', progress: 0, error: '' }),
        retry_speech: () => ok(),
        open_mic_settings: () => ok(),
        about: () => Promise.resolve({ version: '1.0.0', data_dir: 'C:\\Users\\you\\Downloads\\Nudge\\data' }),
        update_status: () => Promise.resolve(window.mockUpdate || { status: 'none', version: '1.0.0', current: '1.0.0', can_install: true }),
        check_update: () => Promise.resolve({ status: 'none', version: '1.0.0', current: '1.0.0', can_install: true }),
        install_update: () => ok(),
        skip_update: () => { window.mockUpdate = null; state.update = null; return ok(); },
        report_problem: () => { console.log('report'); return ok(); },
        open_doc: (d) => { console.log('doc', d); return ok(); },
        open_data_folder: () => ok(),
        get_settings: () => Promise.resolve({
          values: { ...values },
          screens: [{ value: 'primary', label: 'Main screen' }, { value: 'mouse', label: 'Screen with the mouse' },
                    { value: '\\\\.\\DISPLAY2', label: 'Screen 2 · 1920×1080 · main' }],
          sounds: ['Alarm01.wav', 'chimes.wav', 'Windows Notify System Generic.wav'],
          look: { ...state.look }, windows_theme: 'dark', windows_accent: '#0078D4',
        }),
        test_banner: () => { console.log('test banner'); return ok(); },
        minimize: () => { console.log('minimize'); return ok(); },
        hide_main: () => { console.log('hide'); return ok(); },
        set_setting(key, value) {
          values[key] = value;
          if (values.nag_max < values.nag_min + 5) values.nag_max = values.nag_min + 5;
          state.look = { theme: values.theme === 'auto' ? 'dark' : values.theme,
            accent: values.accent === 'system' ? '#0078D4' : values.accent, size: values.banner_size,
            glass: values.window_style, opacity: values.opacity };
          setTimeout(() => window.refresh && refresh(), 0);
          return ok({ values: { ...values } });
        },
        preview_sound: (name) => { console.log('preview', name); return ok(); },
        banner_action(action, id) { console.log('banner_action', action, id); return ok(); },
        banner_resize(h) { window.lastBannerHeight = h; console.log('banner_resize', h); return ok(); },
      },
    };
    window.dispatchEvent(new Event('pywebviewready'));

    if (document.body.dataset.page === 'banner') {
      render({ kind: 'nag', title: '3 things still open', items: state.open.slice(0, 3), more: 0 });
    }
  }

  window.addEventListener('load', () => setTimeout(install, 300));
})();
