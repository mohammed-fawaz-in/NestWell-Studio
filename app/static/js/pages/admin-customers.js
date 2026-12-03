import { get, put } from '../api.js';
import { $, badge, confirmDialog, debounce, emptyState, esc, fail, fmtDate, icons, modal, ok, pager, skeletonRows } from '../ui.js';

const rows = $('#rows');
const f = { q: '', state: '', page: 1 };

async function load() {
  rows.innerHTML = `<tr><td colspan="6">${skeletonRows(4)}</td></tr>`;
  try {
    const { data } = await get('/api/admin/customers', { ...f, per_page: 15 });
    rows.innerHTML = data.items.length ? data.items.map((u) => `<tr>
      <td data-label="Name"><strong>${esc(u.full_name)}</strong></td><td data-label="Email">${esc(u.email)}${u.email_verified ? '' : ' <span class="badge">unverified</span>'}</td>
      <td data-label="Registered">${esc(fmtDate(u.created_at?.slice(0, 10)))}</td><td data-label="Bookings">${u.bookings}</td>
      <td data-label="Status">${badge(u.is_active ? 'active' : 'suspended', u.is_active ? 'Active' : 'Suspended')}</td>
      <td class="actions"><button class="btn btn--ghost btn--sm" data-open="${u.id}">View</button></td></tr>`).join('')
      : `<tr><td colspan="6">${emptyState('No customers found', 'Registered customers appear here.', 'users')}</td></tr>`;
    pager($('#pager'), data, (p) => { f.page = p; load(); });
  } catch (err) { rows.innerHTML = ''; fail(err); }
}

async function openCustomer(id) {
  let u;
  try { u = (await get(`/api/admin/customers/${id}`)).data; } catch (err) { return fail(err); }
  const m = modal({
    title: u.full_name, wide: true,
    body: `<div class="detail-grid"><div>
      <dl class="kv"><dt>Email</dt><dd>${esc(u.email)}</dd><dt>Phone</dt><dd>${esc(u.phone || '-')}</dd>
        <dt>Registered</dt><dd>${esc(fmtDate(u.created_at?.slice(0, 10)))}</dd><dt>Last login</dt><dd>${u.last_login_at ? esc(new Date(u.last_login_at).toLocaleString()) : 'Never'}</dd>
        <dt>Email verified</dt><dd>${u.email_verified ? 'Yes' : 'No'}</dd><dt>Status</dt><dd>${badge(u.is_active ? 'active' : 'suspended', u.is_active ? 'Active' : 'Suspended')}</dd></dl>
      <button class="btn ${u.is_active ? 'btn--danger' : ''} btn--sm" id="toggle" type="button">${u.is_active ? 'Suspend account' : 'Reactivate account'}</button>
      </div><div>
      <h3>Booking history</h3>${u.bookings.length ? `<ul class="list" style="margin:0 calc(var(--sp-5) * -1)">${u.bookings.map((b) => `<li><div><span class="title">${esc(b.reference)} · ${esc(b.service?.name)}</span><span class="sub">${esc(fmtDate(b.appointment_date))}</span></div>${badge(b.status, b.status_label)}</li>`).join('')}</ul>` : '<p class="muted small">No bookings.</p>'}
      <h3 style="margin-top:var(--sp-4)">Enquiries</h3>${u.enquiries.length ? `<ul class="list" style="margin:0 calc(var(--sp-5) * -1)">${u.enquiries.map((c) => `<li><a href="/admin/messages?open=${c.id}"><span class="title">${esc(c.subject)}</span><span class="sub">${esc(c.reference)}</span></a>${badge(c.status)}</li>`).join('')}</ul>` : '<p class="muted small">No enquiries.</p>'}
      </div></div>`,
  });
  $('#toggle', m.el).addEventListener('click', async () => {
    const next = !u.is_active;
    if (!await confirmDialog({ title: next ? 'Reactivate account?' : 'Suspend account?', message: next ? 'They will be able to sign in again.' : 'They will be signed out and unable to log in until you reactivate them.', confirmText: next ? 'Reactivate' : 'Suspend', danger: !next })) return;
    try { const r = await put(`/api/admin/customers/${id}`, { is_active: next }); ok(r.message); m.close(); load(); } catch (err) { fail(err); }
  });
}

$('#q').addEventListener('input', debounce((e) => { f.q = e.target.value.trim(); f.page = 1; load(); }, 300));
$('#state').addEventListener('change', (e) => { f.state = e.target.value; f.page = 1; load(); });
rows.addEventListener('click', (e) => { const b = e.target.closest('[data-open]'); if (b) openCustomer(b.dataset.open); });
load().then(icons);
