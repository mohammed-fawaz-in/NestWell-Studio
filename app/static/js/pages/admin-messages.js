import { get, post, put, del } from '../api.js';
import { $, badge, confirmDialog, debounce, emptyState, esc, fail, fmtDateTime, icons, ok, timeAgo, toast } from '../ui.js';

const list = $('#convo-list');
const thread = $('#thread');
const inbox = $('#inbox');
const canDelete = inbox.dataset.canDelete === 'yes';
let activeId = null;
let lastCount = 0;
const f = { q: '', status: '', source: '', date_from: '', date_to: '', unread: '', archived: '' };

async function loadList() {
  try {
    const { data } = await get('/api/admin/enquiries', { ...f, per_page: 50 });
    list.innerHTML = data.items.length ? data.items.map((c) => `
      <button class="convo-item ${c.unread ? 'is-unread' : ''} ${c.id === activeId ? 'is-active' : ''}" data-id="${c.id}">
        <div class="top"><span class="name">${esc(c.contact_name)}</span><span class="time">${esc(timeAgo(c.last_message_at))}</span></div>
        <div class="subject">${esc(c.subject)}</div><div class="preview">${esc(c.contact_email)} · ${esc(c.preview)}</div>
        <div class="meta">${badge(c.status)}${c.source === 'guest' ? '<span class="badge badge--guest">Guest</span>' : ''}${c.unread ? `<span class="dot-badge">${c.unread}</span>` : ''}</div></button>`).join('')
      : emptyState('No enquiries', 'Nothing matches these filters.', 'inbox');
  } catch (err) { fail(err); }
}

async function open(id, quiet = false) {
  activeId = id;
  try {
    const { data: c } = await get(`/api/admin/conversations/${id}`);
    if (quiet && c.messages.length === lastCount) return;
    lastCount = c.messages.length;
    thread.innerHTML = `
      <div class="thread-head">
        <div class="row"><button class="icon-btn back-btn" id="back" aria-label="Back"><i data-lucide="arrow-left"></i></button>
          <div><h2>${esc(c.subject)}</h2><div class="sub"><a href="mailto:${esc(c.contact_email)}">${esc(c.contact_email)}</a> · ${esc(c.contact_name)}${c.contact_phone ? ' · ' + esc(c.contact_phone) : ''} · ${esc(c.reference)}</div></div></div>
        <div class="thread-actions">
          <select class="select" id="set-status" aria-label="Status">${['pending', 'in_progress', 'resolved'].map((s) => `<option value="${s}" ${c.status === s ? 'selected' : ''}>${s.replace('_', ' ')}</option>`).join('')}</select>
          <button class="btn btn--ghost btn--sm" id="mark-unread" type="button">Mark unread</button>
          <button class="btn btn--ghost btn--sm" id="archive" type="button">${c.is_archived ? 'Unarchive' : 'Archive'}</button>
          ${canDelete ? '<button class="btn btn--ghost btn--sm" id="delete" type="button">Delete</button>' : ''}
        </div></div>
      <div class="thread-body">${c.messages.map((m) => `<div class="bubble ${m.sender_type === 'staff' ? 'bubble--mine' : ''}">${esc(m.body)}
        <span class="meta">${esc(m.sender_name)} · ${esc(fmtDateTime(m.created_at))}${m.email_delivery ? ' · email ' + esc(m.email_delivery.replace('_', ' ')) : ''}</span></div>`).join('')}</div>
      <form class="reply-box" id="reply" novalidate>
        <textarea class="textarea" name="body" maxlength="4000" placeholder="Write a reply…" aria-label="Reply"></textarea>
        <div class="row row--between"><span class="field-help">${c.source === 'guest' ? (c.email_configured ? 'Sent to the visitor by email.' : 'Email isn\'t configured, so the reply will be saved but not emailed.') : 'Delivered to the customer\'s inbox.'}</span>
          <button class="btn btn--sm" type="submit">Send reply</button></div></form>`;
    inbox.classList.add('show-thread');
    const body = $('.thread-body', thread);
    body.scrollTop = body.scrollHeight;

    $('#back').onclick = () => { inbox.classList.remove('show-thread'); activeId = null; };
    $('#set-status').onchange = (e) => update({ status: e.target.value }, 'Status updated.');
    $('#mark-unread').onclick = () => update({ is_read: false }, 'Marked as unread.', true);
    $('#archive').onclick = () => update({ is_archived: !c.is_archived }, c.is_archived ? 'Restored.' : 'Archived.', true);
    $('#delete')?.addEventListener('click', async () => {
      if (!await confirmDialog({ title: 'Delete this enquiry?', message: 'Only resolved or archived enquiries can be deleted. It is kept for the retention period and then purged.', confirmText: 'Delete', danger: true })) return;
      try { const r = await del(`/api/admin/conversations/${id}`); ok(r.message); activeId = null; thread.innerHTML = '<div class="thread-empty">Select an enquiry to read it.</div>'; inbox.classList.remove('show-thread'); loadList(); } catch (err) { fail(err); }
    });
    $('#reply').onsubmit = async (e) => {
      e.preventDefault();
      const form = e.target, btn = $('button', form);
      btn.classList.add('is-loading');
      try {
        const r = await post(`/api/admin/conversations/${id}/reply`, { body: form.body.value });
        toast(r.message, r.data.email_delivery === 'sent' || r.data.email_delivery == null ? 'success' : 'info', 7000);
        lastCount = 0; await open(id); loadList();
      } catch (err) { fail(err); } finally { btn.classList.remove('is-loading'); }
    };
    icons();
    loadList();
  } catch (err) { if (!quiet) fail(err); }
}

async function update(body, msg, leave = false) {
  try {
    await put(`/api/admin/conversations/${activeId}`, body);
    ok(msg); lastCount = 0;
    if (leave && (body.is_archived !== undefined)) { thread.innerHTML = '<div class="thread-empty">Select an enquiry to read it.</div>'; inbox.classList.remove('show-thread'); activeId = null; }
    else if (activeId) await open(activeId);
    loadList();
  } catch (err) { fail(err); }
}

list.addEventListener('click', (e) => { const b = e.target.closest('.convo-item'); if (b) { lastCount = 0; open(Number(b.dataset.id)); } });

Object.keys(f).forEach((k) => {
  const el = $('#' + k);
  const read = () => (el.type === 'checkbox' ? (el.checked ? '1' : '') : el.value.trim());
  const apply = () => { f[k] = read(); loadList(); };
  el.addEventListener(el.type === 'search' ? 'input' : 'change', el.type === 'search' ? debounce(apply, 300) : apply);
});

setInterval(() => { if (document.hidden) return; loadList(); if (activeId) open(activeId, true); }, 20000);

(async () => {
  await loadList();
  const id = Number(new URLSearchParams(location.search).get('open'));
  if (id) open(id);
  icons();
})();
