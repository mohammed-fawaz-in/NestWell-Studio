// guest enquiry form (home + contact). no account needed
import { post } from '../api.js';
import { $, bindForm, esc, icon, icons } from '../ui.js';

document.querySelectorAll('[data-enquiry-form]').forEach((form) => {
  bindForm(form, (values) => post('/api/enquiries', values), {
    onSuccess: (res) => {
      const d = res.data;
      const mailNote = d.acknowledgement_email === 'sent'
        ? 'We have also emailed you a confirmation.'
        : 'We will reply to the email address you gave us.';
      const wrap = form.closest('#enquiry-wrap') || form.parentElement;
      wrap.innerHTML = `<div class="success-panel" role="status">${icon('check-circle-2')}
        <h2>Message received</h2><p>Your reference is</p><div class="ref">${esc(d.reference)}</div>
        <p class="muted">${esc(mailNote)} Keep the reference in case you write to us again.</p></div>`;
      icons();
      wrap.scrollIntoView({ behavior: 'smooth', block: 'center' });
    },
  });
});
