// login / register / forgot / reset forms, picked by data-auth on the form
import { post } from '../api.js';
import { $, $$, bindForm, ok } from '../ui.js';

const go = (res) => { location.href = res.data?.redirect || '/'; };

const login = $('[data-auth="login"]');
bindForm(login, (v) => post(login.dataset.url, { ...v, next: login.dataset.next }), { onSuccess: go });

bindForm($('[data-auth="register"]'), (v) => post('/api/auth/register', v), { onSuccess: go });

bindForm($('[data-auth="forgot"]'), (v) => post('/api/auth/forgot-password', v), {
  reset: true,
  onSuccess: (res, form) => {
    form.insertAdjacentHTML('afterbegin', `<div class="form-alert form-alert--ok" role="status">${res.message}</div>`);
  },
});

const reset = $('[data-auth="reset"]');
bindForm(reset, (v) => post('/api/auth/reset-password', { ...v, token: reset.dataset.token }), {
  onSuccess: (res) => { ok(res.message); setTimeout(() => go(res), 900); },
});

// show/hide password
$$('[data-toggle-password]').forEach((btn) => btn.addEventListener('click', () => {
  const input = btn.closest('.field').querySelector('input');
  const show = input.type === 'password';
  input.type = show ? 'text' : 'password';
  btn.textContent = show ? 'Hide' : 'Show';
}));
