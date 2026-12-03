import { api, get, put } from '../api.js';
import { $, bindForm, fail, ok } from '../ui.js';

const form = $('#settings-form');

function fill(s) {
  [...form.elements].forEach((el) => { if (el.name && s[el.name] !== undefined) el.value = s[el.name]; });
  const logo = $('#logo-preview');
  logo.hidden = !s.logo;
  if (s.logo) logo.src = `/static/uploads/${s.logo}`;
}

get('/api/admin/settings').then((r) => fill(r.data)).catch(fail);

bindForm(form, (v) => put('/api/admin/settings', v), { onSuccess: (r) => { fill(r.data); ok(r.message); } });

$('#logo-upload').addEventListener('click', async (e) => {
  const file = $('#logo-file').files[0];
  if (!file) return fail('Choose an image first.');
  const fd = new FormData();
  fd.set('logo', file);
  e.target.classList.add('is-loading');
  try { const r = await api('/api/admin/settings/logo', { method: 'POST', form: fd }); ok(r.message); fill({ logo: r.data.logo }); }
  catch (err) { fail(err); } finally { e.target.classList.remove('is-loading'); }
});
