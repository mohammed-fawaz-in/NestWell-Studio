// sidebar + topbar behaviour for the customer area and admin panel
import { get, post } from './api.js';
import { $, $$, esc, fail, icons, timeAgo } from './ui.js';

const body = document.body;

const store = {
  get: (k) => { try { return localStorage.getItem(k); } catch { return null; } },
  set: (k, v) => { try { localStorage.setItem(k, v); } catch { /* private mode, no big deal */ } },
};

if (store.get('sidebar-collapsed') === '1') body.classList.add('sidebar-collapsed');

$('.collapse-btn')?.addEventListener('click', () => {
  const on = body.classList.toggle('sidebar-collapsed');
  store.set('sidebar-collapsed', on ? '1' : '0');
});
$('.menu-btn-mobile')?.addEventListener('click', () => body.classList.toggle('sidebar-open'));
$('.sidebar-scrim')?.addEventListener('click', () => body.classList.remove('sidebar-open'));
document.addEventListener('keydown', (e) => { if (e.key === 'Escape') body.classList.remove('sidebar-open'); });

$$('[data-logout]').forEach((btn) => btn.addEventListener('click', async () => {
  try {
    const res = await post(btn.dataset.logout);
    location.href = res.data?.redirect || '/';
  } catch (err) { fail(err); }
}));

/* unread message badge in the sidebar (customer side) */
const unread = $('#nav-unread');
if (unread && body.dataset.role === 'customer') {
  const refresh = async () => {
    try {
      const { data } = await get('/api/customer/messages');
      unread.textContent = data.unread_total;
      unread.hidden = !data.unread_total;
    } catch { /* ignore, it's just a badge */ }
  };
  refresh();
  setInterval(() => { if (!document.hidden) refresh(); }, 30000);
}

/* admin notification bell */
const bell = $('.bell');
if (bell) {
  const list = $('.bell-panel .list', bell);
  const count = $('.dot-badge', bell);
  const load = async () => {
    try {
      const { data } = await get('/api/admin/notifications');
      count.textContent = data.unread;
      count.hidden = !data.unread;
      list.innerHTML = data.items.length
        ? data.items.map((n) => `<li class="${n.is_read ? '' : 'is-unread'}"><a href="${esc(n.link || '#')}"><span class="title">${esc(n.title)}</span>
            <span class="sub">${esc(n.body || '')}</span></a><span class="sub">${esc(timeAgo(n.created_at))}</span></li>`).join('')
        : '<li><span class="sub">Nothing yet.</span></li>';
    } catch { /* quiet */ }
  };
  $('button', bell).addEventListener('click', async (e) => {
    e.stopPropagation();
    const open = bell.classList.toggle('is-open');
    if (open) {
      await load();
      try { await post('/api/admin/notifications/read'); count.hidden = true; } catch { /* fine */ }
    }
  });
  document.addEventListener('click', (e) => { if (!bell.contains(e.target)) bell.classList.remove('is-open'); });
  load();
  setInterval(() => { if (!document.hidden && !bell.classList.contains('is-open')) load(); }, 45000);
}

icons();
