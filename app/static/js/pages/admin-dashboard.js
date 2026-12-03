import { get } from '../api.js';
import { $, badge, emptyState, esc, fail, fmtDate, icons, timeAgo } from '../ui.js';

const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();

const cards = [
  ['customers', 'Customers'], ['bookings', 'Total bookings'], ['pending_bookings', 'Pending bookings'],
  ['confirmed_bookings', 'Confirmed'], ['completed_projects', 'Completed projects'], ['enquiries', 'Enquiries'],
  ['unread_messages', 'Unread messages'], ['bookings_this_month', 'Bookings this month'],
];

const li = (title, sub, right = '', unread = false) =>
  `<li class="${unread ? 'is-unread' : ''}"><div><span class="title">${esc(title)}</span><span class="sub">${esc(sub)}</span></div>${right}</li>`;

function charts(c) {
  if (!window.Chart) return; // cdn blocked, the numbers are still there
  const ink = css('--ink'), line = css('--line'), accent = css('--accent-dark'), stone = css('--accent');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  new window.Chart($('#chart-trend'), {
    type: 'line',
    data: { labels: c.labels, datasets: [
      { label: 'Bookings', data: c.bookings, borderColor: ink, backgroundColor: ink, tension: 0.3 },
      { label: 'Enquiries', data: c.enquiries, borderColor: stone, backgroundColor: stone, borderDash: [5, 4], tension: 0.3 },
    ] },
    options: { maintainAspectRatio: false, animation: !reduce, scales: { y: { beginAtZero: true, ticks: { precision: 0 }, grid: { color: line } }, x: { grid: { display: false } } },
      plugins: { legend: { position: 'bottom' } } },
  });
  const statuses = Object.keys(c.status);
  const palette = ['#c9a24a', '#4d6b4f', '#4a6275', '#2f5446', '#9a3b34', '#b98a86'];
  new window.Chart($('#chart-status'), {
    type: 'doughnut',
    data: { labels: statuses.map((s) => s.replace('_', ' ')), datasets: [{ data: statuses.map((s) => c.status[s]), backgroundColor: palette, borderColor: css('--surface'), borderWidth: 2 }] },
    options: { maintainAspectRatio: false, animation: !reduce, cutout: '62%', plugins: { legend: { position: 'bottom' } } },
  });
}

async function load() {
  try {
    const { data: d } = await get('/api/admin/dashboard');
    $('#stats').innerHTML = cards.map(([k, label]) => `<div class="stat-card"><div class="label">${label}</div><div class="value">${d.stats[k]}</div></div>`).join('')
      + `<div class="stat-card"><div class="label">Enquiries this month</div><div class="value">${d.stats.enquiries_this_month}</div></div>`;
    $('#upcoming').innerHTML = d.upcoming.length ? d.upcoming.map((b) => li(`${b.contact_name} · ${b.service?.name}`, `${fmtDate(b.appointment_date)} ${b.appointment_time} · ${b.reference}`, badge(b.status, b.status_label))).join('')
      : `<li>${emptyState('No upcoming appointments', '', 'calendar')}</li>`;
    $('#recent').innerHTML = d.recent_bookings.length ? d.recent_bookings.map((b) => li(`${b.contact_name} · ${b.service?.name}`, `${b.reference} · ${timeAgo(b.created_at)}`, badge(b.status, b.status_label))).join('')
      : `<li>${emptyState('No bookings yet', '', 'calendar')}</li>`;
    $('#latest').innerHTML = d.latest_messages.length ? d.latest_messages.map((m) => `<li class="${m.unread ? 'is-unread' : ''}"><a href="/admin/messages?open=${m.id}"><span class="title">${esc(m.contact_name)} · ${esc(m.subject)}</span><span class="sub">${esc(m.preview)}</span></a><span class="sub">${esc(timeAgo(m.last_message_at))}</span></li>`).join('')
      : `<li>${emptyState('No messages yet', '', 'inbox')}</li>`;
    $('#activity').innerHTML = d.recent_activity.length ? d.recent_activity.map((a) => li(a.action.replace(/_/g, ' '), `${a.actor}${a.detail ? ' · ' + a.detail : ''}`, `<span class="sub">${esc(timeAgo(a.created_at))}</span>`)).join('')
      : '<li><span class="sub">Nothing to show (or your role can\'t view the log).</span></li>';
    charts(d.charts);
    icons();
  } catch (err) { fail(err); }
}
// chart.js loads with defer, wait for it
if (document.readyState === 'complete') load(); else window.addEventListener('load', load);
