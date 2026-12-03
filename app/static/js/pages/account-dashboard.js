import { get } from '../api.js';
import { $, badge, emptyState, esc, fail, fmtDate, icons, timeAgo } from '../ui.js';
import { post } from '../api.js';
import { ok } from '../ui.js';

const root = $('#dash');

function card(label, value, hint = '') {
  return `<div class="stat-card"><div class="label">${label}</div><div class="value">${value}</div><div class="hint">${hint}</div></div>`;
}

async function load() {
  try {
    const { data: d } = await get('/api/customer/dashboard');
    root.innerHTML = `
      ${d.email_verified ? '' : `<div class="notice"><span>Please verify your email address so we can reach you reliably.</span>
        <button class="btn btn--sm" id="verify-btn" type="button">Send verification email</button></div>`}
      <h2 style="margin-bottom:var(--sp-5)">Welcome back, ${esc(d.name)}.</h2>
      <div class="stat-cards">
        ${card('Total bookings', d.total_bookings)}
        ${card('Upcoming', d.upcoming_count, 'appointments')}
        ${card('Pending enquiries', d.pending_enquiries)}
        ${card('Unread messages', d.unread_messages)}
      </div>
      <div class="panels">
        <div class="panel"><div class="panel-head"><h2>Upcoming appointments</h2><a class="link-arrow" href="/account/bookings">All</a></div>
          ${d.upcoming.length ? `<ul class="list">${d.upcoming.map((b) => `<li><div><span class="title">${esc(b.service?.name)}</span>
            <span class="sub">${esc(fmtDate(b.appointment_date))} at ${esc(b.appointment_time)} · ${esc(b.reference)}</span></div>${badge(b.status, b.status_label)}</li>`).join('')}</ul>`
            : `<div class="panel-body">${emptyState('Nothing booked', 'Book a consultation to get started.', 'calendar')}</div>`}
        </div>
        <div class="panel"><div class="panel-head"><h2>Recent conversations</h2><a class="link-arrow" href="/account/messages">Inbox</a></div>
          ${d.conversations.length ? `<ul class="list">${d.conversations.map((c) => `<li class="${c.unread ? 'is-unread' : ''}"><a href="/account/messages?open=${c.id}"><span class="title">${esc(c.subject)}</span>
            <span class="sub">${esc(c.preview)}</span></a><span class="sub">${esc(timeAgo(c.last_message_at))}</span></li>`).join('')}</ul>`
            : `<div class="panel-body">${emptyState('No messages yet', 'Message the studio any time.', 'message-square')}</div>`}
        </div>
      </div>
      <div class="panel"><div class="panel-head"><h2>Notifications</h2><a class="link-arrow" href="/account/notifications">All</a></div>
        ${d.notifications.length ? `<ul class="list">${d.notifications.map((n) => `<li class="${n.is_read ? '' : 'is-unread'}"><div><span class="title">${esc(n.title)}</span><span class="sub">${esc(n.body || '')}</span></div><span class="sub">${esc(timeAgo(n.created_at))}</span></li>`).join('')}</ul>`
          : `<div class="panel-body">${emptyState('All caught up', '')}</div>`}
      </div>`;
    $('#verify-btn')?.addEventListener('click', async () => {
      try { const r = await post('/api/auth/resend-verification'); ok(r.message); } catch (err) { fail(err); }
    });
    icons();
  } catch (err) { root.innerHTML = emptyState("Couldn't load your dashboard", 'Please refresh the page.'); fail(err); }
}
load();
