import { get, post } from '../api.js';
import { $, $$, badge, emptyState, esc, fail, fmtDateTime, icons, modal, ok, showErrors, timeAgo } from '../ui.js';

const list = $('#convo-list');
const thread = $('#thread');
const inbox = $('#inbox');
let activeId = null;
let lastCount = 0;

async function loadList(keepScroll = true) {
  try {
    const { data } = await get('/api/customer/messages');
    list.innerHTML = data.conversations.length ? data.conversations.map((c) => `
      <button class="convo-item ${c.unread ? 'is-unread' : ''} ${c.id === activeId ? 'is-active' : ''}" data-id="${c.id}">
        <div class="top"><span class="name">${esc(c.subject)}</span><span class="time">${esc(timeAgo(c.last_message_at))}</span></div>
        <div class="preview">${esc(c.last_from === 'staff' ? 'Studio: ' : 'You: ')}${esc(c.preview)}</div>
        <div class="meta">${badge(c.status)}${c.unread ? `<span class="dot-badge">${c.unread}</span>` : ''}</div></button>`).join('')
      : emptyState('No conversations', 'Start one with the button above.', 'message-square');
  } catch (err) { if (!keepScroll) fail(err); }
}

async function openConvo(id, quiet = false) {
  activeId = id;
  try {
    const { data: c } = await get(`/api/customer/messages/${id}`);
    const stick = !quiet || (thread.querySelector('.thread-body')?.scrollHeight - thread.querySelector('.thread-body')?.scrollTop - thread.querySelector('.thread-body')?.clientHeight) < 80;
    if (quiet && c.messages.length === lastCount) return;
    lastCount = c.messages.length;
    thread.innerHTML = `<div class="thread-head"><div class="row"><button class="icon-btn back-btn" id="back" aria-label="Back"><i data-lucide="arrow-left"></i></button>
        <div><h2>${esc(c.subject)}</h2><div class="sub">Ref ${esc(c.reference)}</div></div></div>${badge(c.status)}</div>
      <div class="thread-body">${c.messages.map((m) => `<div class="bubble ${m.sender_type !== 'staff' ? 'bubble--mine' : ''}">${esc(m.body)}
        <span class="meta">${m.sender_type === 'staff' ? 'Studio' : 'You'} · ${esc(fmtDateTime(m.created_at))}${m.sender_type !== 'staff' ? (m.read_at ? ' · Seen' : ' · Sent') : ''}</span></div>`).join('')}</div>
      <form class="reply-box" id="reply" novalidate><textarea class="textarea" name="body" maxlength="4000" placeholder="Write a reply…" aria-label="Reply"></textarea>
        <div class="row row--between"><span class="field-help">Replies reach the studio instantly.</span><button class="btn btn--sm" type="submit">Send</button></div></form>`;
    inbox.classList.add('show-thread');
    const bodyEl = $('.thread-body', thread);
    if (stick) bodyEl.scrollTop = bodyEl.scrollHeight;
    $('#back').addEventListener('click', () => { inbox.classList.remove('show-thread'); activeId = null; });
    $('#reply').addEventListener('submit', async (e) => {
      e.preventDefault();
      const f = e.target, btn = $('button', f);
      btn.classList.add('is-loading');
      try {
        await post('/api/customer/messages', { conversation_id: id, body: f.body.value });
        lastCount = 0; await openConvo(id); loadList();
      } catch (err) { fail(err); } finally { btn.classList.remove('is-loading'); }
    });
    icons();
    loadList();
  } catch (err) { if (!quiet) fail(err); }
}

list.addEventListener('click', (e) => { const b = e.target.closest('.convo-item'); if (b) { lastCount = 0; openConvo(Number(b.dataset.id)); $$('.convo-item').forEach((x) => x.classList.toggle('is-active', x === b)); } });

$('#new-convo').addEventListener('click', () => {
  const m = modal({
    title: 'New message',
    body: `<form id="nf" novalidate><div class="field"><label for="ns">Subject</label><input class="input" id="ns" name="subject" maxlength="200"></div>
      <div class="field"><label for="nb">Message</label><textarea class="textarea" id="nb" name="body" maxlength="4000"></textarea></div></form>`,
    footer: '<button class="btn" id="ns-send" type="button">Send</button>',
  });
  $('#ns-send', m.el).addEventListener('click', async () => {
    const f = $('#nf', m.el);
    try {
      const { data } = await post('/api/customer/messages', Object.fromEntries(new FormData(f)));
      m.close(); ok('Message sent.'); await loadList(); openConvo(data.conversation_id);
    } catch (err) { showErrors(f, err); }
  });
});

// no websockets, so check for new messages every 15s while the tab is visible
setInterval(() => { if (document.hidden) return; loadList(); if (activeId) openConvo(activeId, true); }, 15000);

(async () => {
  await loadList(false);
  const open = Number(new URLSearchParams(location.search).get('open'));
  if (open) openConvo(open);
  icons();
})();
