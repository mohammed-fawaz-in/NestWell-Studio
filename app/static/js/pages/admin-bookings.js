import { api, get, put } from '../api.js';
import { $, badge, debounce, emptyState, esc, fail, fmtDate, fmtDateTime, icons, modal, ok, pager, skeletonRows, statusLabel } from '../ui.js';

const rows = $('#rows');
const filters = { q: '', status: '', date_from: '', date_to: '', sort: 'created_desc', page: 1 };
const STATUSES = ['pending', 'confirmed', 'in_progress', 'completed', 'cancelled', 'rejected'];
// same map as the server, only used to decide which buttons to offer. the server still enforces it
const NEXT = {
  pending: ['confirmed', 'rejected', 'cancelled'], confirmed: ['in_progress', 'completed', 'cancelled', 'pending'],
  in_progress: ['completed', 'cancelled'], completed: [], cancelled: ['pending'], rejected: ['pending'],
};
const ACTION = { confirmed: 'Confirm', rejected: 'Reject', cancelled: 'Cancel booking', in_progress: 'Start work', completed: 'Mark completed', pending: 'Reopen as pending' };
let staff = [];

$('#status').insertAdjacentHTML('beforeend', STATUSES.map((s) => `<option value="${s}">${statusLabel(s)}</option>`).join(''));

async function load() {
  rows.innerHTML = `<tr><td colspan="6">${skeletonRows(5)}</td></tr>`;
  try {
    const { data } = await get('/api/admin/bookings', { ...filters, per_page: 15 });
    rows.innerHTML = data.items.length ? data.items.map((b) => `<tr>
      <td data-label="Reference"><strong>${esc(b.reference)}</strong>${b.is_guest ? ' <span class="badge badge--guest">Guest</span>' : ''}</td>
      <td data-label="Customer">${esc(b.contact_name)}<br><span class="small muted">${esc(b.contact_email)}</span></td>
      <td data-label="Service">${esc(b.service?.name)}</td>
      <td data-label="Appointment">${esc(fmtDate(b.appointment_date))}<br><span class="small muted">${esc(b.appointment_time)}</span></td>
      <td data-label="Status">${badge(b.status, b.status_label)}</td>
      <td class="actions"><button class="btn btn--ghost btn--sm" data-open="${b.id}">Manage</button></td></tr>`).join('')
      : `<tr><td colspan="6">${emptyState('No bookings match', 'Try clearing a filter.', 'calendar')}</td></tr>`;
    pager($('#pager'), data, (p) => { filters.page = p; load(); });
  } catch (err) { rows.innerHTML = ''; fail(err); }
}

async function openBooking(id) {
  let b;
  try { b = (await get(`/api/admin/bookings/${id}`)).data; } catch (err) { return fail(err); }
  if (!staff.length) { try { staff = (await get('/api/admin/staff-options')).data; } catch { /* assignment just won't be offered */ } }
  const openReqs = b.requests.filter((r) => r.status === 'open');

  const m = modal({
    title: `Booking ${b.reference}`, wide: true,
    body: `
      ${openReqs.map((r) => `<div class="notice"><span><strong>Customer ${r.kind === 'cancel' ? 'wants to cancel' : 'asked to reschedule'}</strong>
        ${r.preferred_date ? ' → ' + esc(fmtDate(r.preferred_date)) + ' ' + esc(r.preferred_time || '') : ''}${r.message ? '<br>' + esc(r.message) : ''}</span></div>`).join('')}
      <div class="detail-grid">
        <div>
          <h3>Customer</h3>
          <dl class="kv"><dt>Name</dt><dd>${esc(b.contact_name)} ${b.is_guest ? '<span class="badge badge--guest">Guest</span>' : ''}</dd>
            <dt>Email</dt><dd><a href="mailto:${esc(b.contact_email)}">${esc(b.contact_email)}</a></dd><dt>Phone</dt><dd>${esc(b.contact_phone)}</dd></dl>
          <h3>Property &amp; request</h3>
          <dl class="kv"><dt>Service</dt><dd>${esc(b.service?.name)}</dd><dt>Type</dt><dd>${esc(b.property_type_label)}</dd>
            <dt>Location</dt><dd>${esc(b.property_location)}</dd><dt>Size</dt><dd>${b.property_size_sqft ? esc(b.property_size_sqft) + ' sq ft' : '-'}</dd>
            <dt>Budget</dt><dd>${b.estimated_budget ? '₹' + Number(b.estimated_budget).toLocaleString('en-IN') : '-'}</dd><dt>Brief</dt><dd>${esc(b.description || '-')}</dd></dl>
          <h3>History</h3>
          <ul class="timeline">${b.history.map((h) => `<li><strong>${esc(h.to_label)}</strong>${h.note ? ' · ' + esc(h.note) : ''}<span class="when">${esc(fmtDateTime(h.created_at))}${h.changed_by ? ' · ' + esc(h.changed_by) : ''}</span></li>`).join('')}</ul>
        </div>
        <div>
          <h3>Status</h3>
          <p>${badge(b.status, b.status_label)}</p>
          <div class="row" id="status-btns">${NEXT[b.status].map((s) => `<button class="btn ${['rejected', 'cancelled'].includes(s) ? 'btn--ghost' : ''} btn--sm" data-status="${s}">${ACTION[s]}</button>`).join('') || '<span class="muted small">This booking is closed.</span>'}</div>
          <div class="field" style="margin-top:var(--sp-3)"><label for="status-note">Note for the history (optional)</label><input class="input" id="status-note" maxlength="500"></div>
          <h3>Appointment</h3>
          <div class="form-grid"><div class="field"><label for="re-date">Date</label><input class="input" id="re-date" type="date" value="${esc(b.appointment_date)}"></div>
            <div class="field"><label for="re-time">Time</label><input class="input" id="re-time" type="time" value="${esc(b.appointment_time)}"></div></div>
          <button class="btn btn--ghost btn--sm" id="reschedule" type="button" ${['pending', 'confirmed'].includes(b.status) ? '' : 'disabled'}>Reschedule</button>
          <h3 style="margin-top:var(--sp-5)">Assigned to</h3>
          <div class="field"><select class="select" id="assignee" aria-label="Assigned staff"><option value="">Unassigned</option>
            ${staff.map((s) => `<option value="${s.id}" ${b.assigned_staff_id === s.id ? 'selected' : ''}>${esc(s.full_name)}</option>`).join('')}</select></div>
          <h3>Internal notes</h3>
          <div class="field"><textarea class="textarea" id="notes" maxlength="5000" placeholder="Only staff can see this">${esc(b.internal_notes || '')}</textarea></div>
          <button class="btn btn--sm" id="save-notes" type="button">Save assignment &amp; notes</button>
        </div>
      </div>`,
  });

  const send = async (payload, success) => {
    try {
      const res = await put(`/api/admin/bookings/${b.id}`, payload);
      ok(success || res.message);
      m.close(); load(); openBooking(b.id);
    } catch (err) { fail(err); }
  };
  $('#status-btns', m.el).addEventListener('click', (e) => {
    const s = e.target.closest('[data-status]')?.dataset.status;
    if (s) send({ status: s, note: $('#status-note', m.el).value });
  });
  $('#reschedule', m.el).addEventListener('click', () => send({ appointment_date: $('#re-date', m.el).value, appointment_time: $('#re-time', m.el).value, note: $('#status-note', m.el).value }));
  $('#save-notes', m.el).addEventListener('click', () => send({ assigned_staff_id: $('#assignee', m.el).value, internal_notes: $('#notes', m.el).value }, 'Saved.'));
}

['q', 'status', 'date_from', 'date_to', 'sort'].forEach((id) => {
  const el = $('#' + id);
  const apply = () => { filters[id] = el.value.trim(); filters.page = 1; load(); };
  el.addEventListener(el.id === 'q' ? 'input' : 'change', el.id === 'q' ? debounce(apply, 300) : apply);
});
$('#export').addEventListener('click', () => {
  const { page, ...rest } = filters;
  const qs = new URLSearchParams(Object.entries(rest).filter(([, v]) => v));
  location.href = `/api/admin/bookings/export.csv?${qs}`;
});
rows.addEventListener('click', (e) => { const b = e.target.closest('[data-open]'); if (b) openBooking(b.dataset.open); });

load().then(() => { const id = new URLSearchParams(location.search).get('open'); if (id) openBooking(id); icons(); });
