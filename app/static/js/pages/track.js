import { post } from '../api.js';
import { $, badge, bindForm, esc, fail, fmtDateTime, fmtLongDate, modal, ok, showErrors } from '../ui.js';

const out = $('#track-out');
let current = null;
let creds = null;

function render(b) {
  current = b;
  const closed = ['cancelled', 'rejected', 'completed'].includes(b.status);
  const pending = (b.open_requests || []).map((r) => `<p class="form-alert form-alert--info">Your ${r.kind} request is waiting for the studio.</p>`).join('');
  out.innerHTML = `<div class="panel"><div class="panel-head"><h2>${esc(b.reference)}</h2>${badge(b.status, b.status_label)}</div>
    <div class="panel-body">
      ${pending}
      <dl class="kv">
        <dt>Service</dt><dd>${esc(b.service?.name)}</dd>
        <dt>Appointment</dt><dd>${esc(fmtLongDate(b.appointment_date))} at ${esc(b.appointment_time)}</dd>
        <dt>Property</dt><dd>${esc(b.property_type_label)}, ${esc(b.property_location)}</dd>
      </dl>
      <h3>History</h3>
      <ul class="timeline">${b.history.map((h) => `<li><strong>${esc(h.to_label)}</strong>${h.note ? ' · ' + esc(h.note) : ''}<span class="when">${esc(fmtDateTime(h.created_at))}</span></li>`).join('')}</ul>
      ${closed ? '' : `<div class="row"><button class="btn btn--ghost" data-change="reschedule">Request new time</button>
        <button class="btn btn--ghost" data-change="cancel">Request cancellation</button></div>`}
    </div></div>`;
}

bindForm($('#track-form'), (v) => { creds = { reference: v.reference, email: v.email }; return post('/api/bookings/lookup', creds); }, {
  onSuccess: (res) => render(res.data),
});

out.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-change]');
  if (!btn) return;
  const kind = btn.dataset.change;
  const m = modal({
    title: kind === 'cancel' ? 'Request cancellation' : 'Request a new time',
    body: `<form id="change-form" novalidate>
      ${kind === 'reschedule' ? `<div class="form-grid"><div class="field"><label for="cd">Preferred date</label><input class="input" id="cd" name="preferred_date" type="date"></div>
        <div class="field"><label for="ct">Preferred time</label><input class="input" id="ct" name="preferred_time" type="time"></div></div>` : ''}
      <div class="field"><label for="cm">Message (optional)</label><textarea class="textarea" id="cm" name="message" maxlength="1000"></textarea></div></form>`,
    footer: '<button class="btn" id="change-send" type="button">Send request</button>',
  });
  $('#change-send', m.el).addEventListener('click', async () => {
    const form = $('#change-form', m.el);
    const body = { ...creds, kind, ...Object.fromEntries(new FormData(form)) };
    try {
      await post('/api/bookings/request-change', body);
      m.close(); ok('Request sent. The studio will confirm by email.');
      render((await post('/api/bookings/lookup', creds)).data);
    } catch (err) { showErrors(form, err); if (!err.errors) fail(err); }
  });
});

// arriving from the confirmation page with ?ref= filled in, only the email is missing
$('#email').focus?.();
