import { post, put } from '../api.js';
import { $, bindForm, fail, ok } from '../ui.js';

bindForm($('#profile-form'), (v) => put('/api/customer/profile', v), { onSuccess: (r) => ok(r.message) });
bindForm($('#password-form'), (v) => post('/api/customer/password', v), { reset: true, onSuccess: (r) => ok(r.message) });
bindForm($('#email-form'), (v) => post('/api/customer/email', v), { reset: true, onSuccess: (r) => ok(r.message) });
$('#resend')?.addEventListener('click', async () => {
  try { const r = await post('/api/auth/resend-verification'); ok(r.message); } catch (err) { fail(err); }
});
