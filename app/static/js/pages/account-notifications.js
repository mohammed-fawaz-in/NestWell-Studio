import { get, post } from '../api.js';
import { $, emptyState, esc, fail, timeAgo } from '../ui.js';

const ul = $('#notes');

async function load() {
  try {
    const { data } = await get('/api/customer/notifications');
    ul.innerHTML = data.items.length ? data.items.map((n) => `<li class="${n.is_read ? '' : 'is-unread'}">
      <div>${n.link ? `<a href="${esc(n.link)}"><span class="title">${esc(n.title)}</span></a>` : `<span class="title">${esc(n.title)}</span>`}<span class="sub">${esc(n.body || '')}</span></div>
      <span class="sub">${esc(timeAgo(n.created_at))}</span></li>`).join('')
      : `<li>${emptyState('No notifications', 'Booking updates and replies show up here.', 'bell')}</li>`;
  } catch (err) { fail(err); }
}
$('#mark-all').addEventListener('click', async () => { try { await post('/api/customer/notifications/read'); load(); } catch (err) { fail(err); } });
load();
