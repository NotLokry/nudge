'use strict';
// Shared by the main window and the banner: reminder text with clickable web links.
// Built from text nodes and <a> elements only (never innerHTML), so reminder text can't inject markup.

const LINK = /\bhttps?:\/\/[^\s"'<>]+[^\s"'<>.,;:!?)\]]/gi;

function reminderText(text, important, cls = 'text') {
  const span = document.createElement('span');
  span.className = cls;
  if (important) {
    const star = document.createElement('span');
    star.className = 'star-mark';
    star.textContent = '★';
    star.setAttribute('aria-label', 'Important');
    span.append(star);
  }
  let last = 0;
  for (const m of text.matchAll(LINK)) {
    span.append(text.slice(last, m.index));
    const a = document.createElement('a');
    a.className = 'link';
    a.href = m[0];
    a.textContent = m[0].replace(/^https?:\/\/(www\.)?/i, '');
    a.title = m[0];
    a.addEventListener('click', (e) => {
      e.preventDefault();
      e.stopPropagation();   // in the main window a click on the text starts editing
      window.pywebview.api.open_link(m[0]);
    });
    span.append(a);
    last = m.index + m[0].length;
  }
  span.append(text.slice(last));
  return span;
}
