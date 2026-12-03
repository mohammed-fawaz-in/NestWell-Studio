import { get, post } from '../api.js';
import { $, badge, emptyState, esc, fail, fmtDate, fmtDateTime, icons, modal, ok, showErrors, skeletonRows } from '../ui.js';

const rows = $('#rows');

async function load() {
  rows.innerHTML = `<tr><td colspan="5">${skeletonRows(3)}</td></tr>`;
  try {
    const { data } = await get('/api/customer/bookings');
    rows.innerHTML = data.length ? data.map((b) => `<tr>
      <td data-label="Reference"><strong>${esc(b.reference)}</strong></td>
      <td data-label="Service">${esc(b.service?.name)}</td>
      <td data-label="Appointment">${esc(fmtDate(b.appointment_date))} · ${esc(b.appointment_time)}</td>
      <td data-label="Status">${badge(b.status, b.status_label)}</td>
      <td class="actions"><button class="btn btn--ghost btn--sm" data-open="${b.id}">Details</button></td></tr>`).join('')
      : `<tr><td colspan="5">${emptyState('No bookings yet', 'Your consultations will be listed here.', 'calendar')}</td></tr>`;
  } catch (err) { rows.innerHTML = ''; fail(err); }
}

async function openDetail(id) {
  let b;
  try { b = (await get(`/api/customer/bookings/${id}`)).data; } catch (err) { return fail(err); }
  const closed = ['cancelled', 'rejected', 'completed'].includes(b.status);
  const open = b.requests.filter((r) => r.status === 'open');
  const m = modal({
    title: `Booking ${b.reference}`, wide: true,
    body: `<div class="detail-grid"><div>
        <dl class="kv"><dt>Status</dt><dd>${badge(b.status, b.status_label)}</dd>
        <dt>Service</dt><dd>${esc(b.service?.name)}</dd>
        <dt>Appointment</dt><dd>${esc(fmtDate(b.appointment_date))} at ${esc(b.appointment_time)}</dd>
        <dt>Property</dt><dd>${esc(b.property_type_label)}, ${esc(b.property_location)}</dd>
        <dt>Size</dt><dd>${b.property_size_sqft ? esc(b.property_size_sqft) + ' sq ft' : '-'}</dd>
        <dt>Budget</dt><dd>${b.estimated_budget ? '₹' + Number(b.estimated_budget).toLocaleString('en-IN') : '-'}</dd>
        <dt>Notes</dt><dd>${esc(b.description || '-')}</dd></dl>
        ${open.map((r) => `<p class="form-alert form-alert--info">Your ${esc(r.kind)} request is awaiting the studio.</p>`).join('')}
      </div><div><h3>History</h3><ul class="timeline">${b.history.map((h) => `<li><strong>${esc(h.to_label)}</strong>${h.note ? ' · ' + esc(h.note) : ''}<span class="when">${esc(fmtDateTime(h.created_at))}${h.changed_by ? ' · ' + esc(h.changed_by) : ''}</span></li>`).join('')}</ul></div></div>`,
    footer: closed ? '' : `<button class="btn btn--ghost" data-kind="reschedule">Request reschedule</button><button class="btn btn--ghost" data-kind="cancel">Request cancellation</button>`,
  });
  m.el.addEventListener('click', (e) => {
    const k = e.target.closest('[data-kind]');
    if (k) { m.close(); changeDialog(b, k.dataset.kind); }
  });
}

function changeDialog(b, kind) {
  const m = modal({
    title: kind === 'cancel' ? 'Request cancellation' : 'Request a new time',
    body: `<form id="cf" novalidate>${kind === 'reschedule' ? `<div class="form-grid">
      <div class="field"><label for="pd">Preferred date</label><input class="input" id="pd" name="preferred_date" type="date"></div>
      <div class="field"><label for="pt">Preferred time</label><input class="input" id="pt" name="preferred_time" type="time"></div></div>` : ''}
      <div class="field"><label for="pm">Message (optional)</label><textarea class="textarea" id="pm" name="message" maxlength="1000"></textarea></div></form>`,
    footer: '<button class="btn" id="send" type="button">Send request</button>',
  });
  $('#send', m.el).addEventListener('click', async () => {
    const form = $('#cf', m.el);
    try {
      await post(`/api/customer/bookings/${b.id}/request-change`, { kind, ...Object.fromEntries(new FormData(form)) });
      m.close(); ok('Request sent.'); load();
    } catch (err) { showErrors(form, err); }
  });
}

rows.addEventListener('click', (e) => { const b = e.target.closest('[data-open]'); if (b) openDetail(b.dataset.open); });
load();
icons();
