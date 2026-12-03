// one page script for services / testimonials / faqs / team / categories / inspiration / pricing
import { api, get } from '../api.js';
import { $, badge, bindForm, clearErrors, confirmDialog, emptyState, esc, fail, icons, modal, ok, showErrors, skeletonRows } from '../ui.js';

const cfg = JSON.parse($('#resource-config').textContent);
const rows = $('#rows');
let items = [];
let selectOptions = {};

$('#head').innerHTML = cfg.columns.map((c) => `<th>${esc(c.label)}</th>`).join('') + '<th></th>';

function cell(col, item) {
  const v = item[col.key];
  switch (col.type) {
    case 'image': return `<img class="thumb" src="${v ? '/static/uploads/' + esc(v) : '/static/images/placeholder.svg'}" alt="">`;
    case 'active': return badge(v ? 'active' : 'suspended', v ? 'Active' : 'Inactive');
    case 'published': return badge(v ? 'active' : 'pending', v ? 'Published' : 'Hidden');
    case 'stars': return '★'.repeat(v || 0);
    default: { const s = String(v ?? ''); return esc(s.length > 70 ? s.slice(0, 70) + '…' : s); }
  }
}

async function load() {
  rows.innerHTML = `<tr><td colspan="${cfg.columns.length + 1}">${skeletonRows(3)}</td></tr>`;
  try {
    items = (await get(cfg.api)).data;
    rows.innerHTML = items.length ? items.map((it) => `<tr>${cfg.columns.map((c) => `<td data-label="${esc(c.label)}">${cell(c, it)}</td>`).join('')}
      <td class="actions"><button class="btn btn--ghost btn--sm" data-edit="${it.id}">Edit</button>
      <button class="btn btn--ghost btn--sm" data-del="${it.id}">Delete</button></td></tr>`).join('')
      : `<tr><td colspan="${cfg.columns.length + 1}">${emptyState(`No ${cfg.singular}s yet`, 'Use the add button to create the first one.')}</td></tr>`;
  } catch (err) { rows.innerHTML = ''; fail(err); }
}

async function loadSelects() {
  for (const f of cfg.fields) {
    if (f.optionsUrl) {
      try {
        const list = (await get(f.optionsUrl)).data;
        selectOptions[f.name] = [{ value: '', label: f.blank || 'Select…' }, ...list.map((o) => ({ value: o.id, label: o.name }))];
      } catch { selectOptions[f.name] = [{ value: '', label: f.blank || 'None' }]; }
    }
  }
}

function fieldHtml(f, item) {
  const v = item ? item[f.name] : f.default;
  const id = `f-${f.name}`;
  const req = f.required ? ' <span class="req">*</span>' : '';
  if (f.type === 'checkbox') return `<div class="field"><label class="check"><input type="checkbox" id="${id}" name="${f.name}" ${v ? 'checked' : ''}> ${esc(f.label)}</label></div>`;
  let control;
  if (f.type === 'textarea') control = `<textarea class="textarea" id="${id}" name="${f.name}">${esc(v ?? '')}</textarea>`;
  else if (f.type === 'select') {
    const opts = f.options || selectOptions[f.name] || [];
    control = `<select class="select" id="${id}" name="${f.name}">${opts.map((o) => `<option value="${esc(o.value)}" ${String(o.value) === String(v ?? '') ? 'selected' : ''}>${esc(o.label)}</option>`).join('')}</select>`;
  } else control = `<input class="input" id="${id}" name="${f.name}" type="${f.type === 'number' ? 'number' : 'text'}" ${f.min != null ? `min="${f.min}"` : ''} ${f.max != null ? `max="${f.max}"` : ''} ${f.step ? `step="${f.step}"` : ''} value="${esc(v ?? '')}">`;
  return `<div class="field"><label for="${id}">${esc(f.label)}${req}</label>${control}</div>`;
}

function openForm(item) {
  const img = cfg.image;
  const m = modal({
    title: `${item ? 'Edit' : 'Add'} ${cfg.singular}`,
    body: `<form id="res-form" novalidate>${cfg.fields.map((f) => fieldHtml(f, item)).join('')}
      ${img ? `<div class="field"><label for="f-img">${esc(img.label)}</label>${item?.[img.field] ? `<img class="thumb" style="width:7rem;height:5rem;margin-bottom:.5rem" src="/static/uploads/${esc(item[img.field])}" alt="">` : ''}
        <input type="file" id="f-img" name="${img.field}" accept="image/png,image/jpeg,image/webp"><div class="field-help">JPG, PNG or WebP, up to 6 MB.</div></div>` : ''}</form>`,
    footer: '<button class="btn btn--ghost" data-close type="button">Cancel</button><button class="btn" id="res-save" type="button">Save</button>',
  });
  $('#res-save', m.el).addEventListener('click', async (e) => {
    const form = $('#res-form', m.el);
    clearErrors(form);
    const fd = new FormData();
    cfg.fields.forEach((f) => {
      const el = form.elements[f.name];
      fd.set(f.name, f.type === 'checkbox' ? (el.checked ? 'true' : 'false') : el.value);
    });
    if (img) { const file = form.elements[img.field].files[0]; if (file) fd.set(img.field, file); }
    e.target.classList.add('is-loading');
    try {
      const res = await api(item ? `${cfg.api}/${item.id}` : cfg.api, { method: item ? 'PUT' : 'POST', form: fd });
      m.close(); ok(res.message); load();
    } catch (err) { showErrors(form, err); } finally { e.target.classList.remove('is-loading'); }
  });
}

$('#add-btn').addEventListener('click', () => openForm(null));
rows.addEventListener('click', async (e) => {
  const edit = e.target.closest('[data-edit]');
  const del = e.target.closest('[data-del]');
  if (edit) openForm(items.find((i) => i.id === Number(edit.dataset.edit)));
  if (del) {
    const item = items.find((i) => i.id === Number(del.dataset.del));
    if (!await confirmDialog({ title: `Delete this ${cfg.singular}?`, message: 'This can\'t be undone.', confirmText: 'Delete', danger: true })) return;
    try { const r = await api(`${cfg.api}/${item.id}`, { method: 'DELETE' }); ok(r.message); load(); } catch (err) { fail(err); }
  }
});

loadSelects().then(load).then(icons);
