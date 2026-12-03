import { get, post, put } from '../api.js';
import { $, badge, clearErrors, emptyState, esc, fail, fmtDateTime, icons, modal, ok, showErrors } from '../ui.js';

const rows = $('#rows');
let people = [];
const ROLES = [['staff', 'Staff'], ['admin', 'Admin'], ['super_admin', 'Super Admin']];

async function load() {
  try {
    people = (await get('/api/admin/staff')).data;
    rows.innerHTML = people.length ? people.map((u) => `<tr>
      <td data-label="Name"><strong>${esc(u.full_name)}</strong></td><td data-label="Email">${esc(u.email)}</td>
      <td data-label="Role">${esc(u.role.replace('_', ' '))}</td><td data-label="Last login">${u.last_login_at ? esc(fmtDateTime(u.last_login_at)) : 'Never'}</td>
      <td data-label="Status">${badge(u.is_active ? 'active' : 'suspended', u.is_active ? 'Active' : 'Deactivated')}</td>
      <td class="actions"><button class="btn btn--ghost btn--sm" data-edit="${u.id}">Edit</button></td></tr>`).join('')
      : `<tr><td colspan="6">${emptyState('No staff', '')}</td></tr>`;
  } catch (err) { fail(err); }
}

function form(u) {
  const m = modal({
    title: u ? `Edit ${u.full_name}` : 'Add staff member',
    body: `<form id="sf" novalidate>
      ${u ? '' : `<div class="field"><label for="full_name">Full name</label><input class="input" id="full_name" name="full_name" maxlength="120"></div>
        <div class="field"><label for="email">Email</label><input class="input" id="email" name="email" type="email"></div>`}
      <div class="field"><label for="role">Role</label><select class="select" id="role" name="role">${ROLES.map(([v, l]) => `<option value="${v}" ${u?.role === v ? 'selected' : ''}>${l}</option>`).join('')}</select></div>
      <div class="field"><label for="password">${u ? 'Reset password (leave blank to keep)' : 'Temporary password'}</label><input class="input" id="password" name="password" type="password" autocomplete="new-password"></div>
      ${u ? `<div class="field"><label class="check"><input type="checkbox" name="is_active" ${u.is_active ? 'checked' : ''}> Account active</label></div>` : ''}
    </form>`,
    footer: '<button class="btn btn--ghost" data-close type="button">Cancel</button><button class="btn" id="sf-save" type="button">Save</button>',
  });
  $('#sf-save', m.el).addEventListener('click', async () => {
    const f = $('#sf', m.el);
    clearErrors(f);
    const body = { role: f.role.value };
    if (f.password.value) body.password = f.password.value;
    if (u) body.is_active = f.is_active.checked; else { body.full_name = f.full_name.value; body.email = f.email.value; body.password = f.password.value; }
    try {
      const r = u ? await put(`/api/admin/staff/${u.id}`, body) : await post('/api/admin/staff', body);
      m.close(); ok(r.message); load();
    } catch (err) { showErrors(f, err); }
  });
}

$('#add-btn').addEventListener('click', () => form(null));
rows.addEventListener('click', (e) => { const b = e.target.closest('[data-edit]'); if (b) form(people.find((p) => p.id === Number(b.dataset.edit))); });
load().then(icons);
