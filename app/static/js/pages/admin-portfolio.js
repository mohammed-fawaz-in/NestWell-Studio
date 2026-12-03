import { api, get } from '../api.js';
import { $, $$, badge, clearErrors, confirmDialog, debounce, emptyState, esc, fail, icons, modal, ok, pager, showErrors, skeletonRows } from '../ui.js';

const rows = $('#rows');
const f = { q: '', state: '', page: 1 };
let categories = [];

const thumb = (name) => (name ? `/static/uploads/${esc(name)}` : '/static/images/placeholder.svg');

async function load() {
  rows.innerHTML = `<tr><td colspan="5">${skeletonRows(4)}</td></tr>`;
  try {
    const { data } = await get('/api/admin/projects', { ...f, per_page: 12 });
    rows.innerHTML = data.items.length ? data.items.map((p) => `<tr>
      <td data-label=""><img class="thumb" src="${thumb(p.cover)}" alt=""></td>
      <td data-label="Project"><strong>${esc(p.title)}</strong>${p.is_featured ? ' <span class="badge">Featured</span>' : ''}<br><span class="small muted">${esc(p.location || '')}</span></td>
      <td data-label="Categories">${esc(p.categories.map((c) => c.name).join(', ') || '-')}</td>
      <td data-label="Status">${badge(p.is_published ? 'active' : 'pending', p.is_published ? 'Published' : 'Draft')}</td>
      <td class="actions"><button class="btn btn--ghost btn--sm" data-edit="${p.id}">Edit</button> <button class="btn btn--ghost btn--sm" data-del="${p.id}">Delete</button></td></tr>`).join('')
      : `<tr><td colspan="5">${emptyState('No projects yet', 'Create the first project with the button above.', 'images')}</td></tr>`;
    pager($('#pager'), data, (p) => { f.page = p; load(); });
  } catch (err) { rows.innerHTML = ''; fail(err); }
}

async function openForm(id) {
  let p = null;
  if (id) { try { p = (await get(`/api/admin/projects/${id}`)).data; } catch (err) { return fail(err); } }
  const chosen = new Set((p?.categories || []).map((c) => c.id));
  const removed = new Set();
  const existing = (p?.images || []);

  const m = modal({
    title: p ? `Edit ${p.title}` : 'New project', wide: true,
    body: `<form id="pf" novalidate>
      <div class="form-grid">
        <div class="field full"><label for="title">Title <span class="req">*</span></label><input class="input" id="title" name="title" maxlength="160" value="${esc(p?.title || '')}"></div>
        <div class="field full"><label for="summary">Short summary</label><input class="input" id="summary" name="summary" maxlength="300" value="${esc(p?.summary || '')}"></div>
        <div class="field full"><label for="description">Description</label><textarea class="textarea" id="description" name="description" maxlength="8000">${esc(p?.description || '')}</textarea></div>
        <div class="field"><label for="location">Location</label><input class="input" id="location" name="location" maxlength="160" value="${esc(p?.location || '')}"></div>
        <div class="field"><label for="property_size_sqft">Property size (sq ft)</label><input class="input" id="property_size_sqft" name="property_size_sqft" type="number" min="1" value="${esc(p?.property_size_sqft ?? '')}"></div>
        <div class="field"><label for="completed_on">Completion date</label><input class="input" id="completed_on" name="completed_on" type="date" value="${esc(p?.completed_on || '')}"></div>
        <div class="field"><label for="materials">Materials used</label><textarea class="textarea" id="materials" name="materials" style="min-height:3.5rem" placeholder="One per line">${esc((p?.materials || []).join('\n'))}</textarea></div>
        <div class="field full"><span class="label">Categories</span><div class="cat-picks">${categories.map((c) => `<label><input type="checkbox" name="category_ids" value="${c.id}" ${chosen.has(c.id) ? 'checked' : ''}> ${esc(c.name)}</label>`).join('') || '<span class="muted small">Add categories first (Categories page).</span>'}</div></div>
        <div class="field full"><label for="gallery">Add gallery images</label><input type="file" id="gallery" name="gallery" accept="image/png,image/jpeg,image/webp" multiple>
          <div class="field-help">JPG, PNG or WebP up to 6 MB each. The first image becomes the cover.</div>
          <div class="thumb-grid" id="existing">${existing.filter((i) => i.kind === 'gallery').map((i) => `<figure data-img="${i.id}"><img src="${thumb(i.filename)}" alt=""><button type="button" aria-label="Remove image">×</button></figure>`).join('')}</div></div>
        <div class="field"><label for="before">Before photo</label><input type="file" id="before" name="before" accept="image/png,image/jpeg,image/webp">${p?.before ? `<img class="thumb" style="width:6rem;margin-top:.4rem" src="${thumb(p.before)}" alt="Current before image">` : ''}</div>
        <div class="field"><label for="after">After photo</label><input type="file" id="after" name="after" accept="image/png,image/jpeg,image/webp">${p?.after ? `<img class="thumb" style="width:6rem;margin-top:.4rem" src="${thumb(p.after)}" alt="Current after image">` : ''}</div>
        <div class="field"><label class="check"><input type="checkbox" name="is_featured" ${p?.is_featured ? 'checked' : ''}> Featured on home page</label></div>
        <div class="field"><label class="check"><input type="checkbox" name="is_published" ${p ? (p.is_published ? 'checked' : '') : 'checked'}> Published</label></div>
      </div></form>`,
    footer: '<button class="btn btn--ghost" data-close type="button">Cancel</button><button class="btn" id="save" type="button">Save project</button>',
  });

  $('#existing', m.el).addEventListener('click', (e) => {
    const fig = e.target.closest('figure');
    if (!fig || !e.target.closest('button')) return;
    const imgId = Number(fig.dataset.img);
    removed.has(imgId) ? removed.delete(imgId) : removed.add(imgId);
    fig.classList.toggle('is-removed', removed.has(imgId));
  });

  $('#save', m.el).addEventListener('click', async (e) => {
    const form = $('#pf', m.el);
    clearErrors(form);
    const fd = new FormData();
    ['title', 'summary', 'description', 'location', 'property_size_sqft', 'completed_on', 'materials'].forEach((n) => fd.set(n, form.elements[n].value));
    $$('input[name="category_ids"]', form).filter((c) => c.checked).forEach((c) => fd.append('category_ids', c.value));
    if (!$$('input[name="category_ids"]', form).length) fd.set('category_ids', '');
    fd.set('is_featured', form.elements.is_featured.checked ? 'true' : 'false');
    fd.set('is_published', form.elements.is_published.checked ? 'true' : 'false');
    [...form.elements.gallery.files].forEach((file) => fd.append('gallery', file));
    ['before', 'after'].forEach((k) => { const file = form.elements[k].files[0]; if (file) fd.set(k, file); });
    removed.forEach((rid) => fd.append('remove_image_ids', rid));
    e.target.classList.add('is-loading');
    try {
      const r = await api(p ? `/api/admin/projects/${p.id}` : '/api/admin/projects', { method: p ? 'PUT' : 'POST', form: fd });
      m.close(); ok(r.message); load();
    } catch (err) {
      showErrors(form, err);
      if (err.errors?.images) fail(err.errors.images);
    } finally { e.target.classList.remove('is-loading'); }
  });
}

$('#add-btn').addEventListener('click', () => openForm(null));
$('#q').addEventListener('input', debounce((e) => { f.q = e.target.value.trim(); f.page = 1; load(); }, 300));
$('#state').addEventListener('change', (e) => { f.state = e.target.value; f.page = 1; load(); });
rows.addEventListener('click', async (e) => {
  const edit = e.target.closest('[data-edit]'), del = e.target.closest('[data-del]');
  if (edit) openForm(edit.dataset.edit);
  if (del) {
    if (!await confirmDialog({ title: 'Delete this project?', message: 'It will disappear from the website straight away.', confirmText: 'Delete', danger: true })) return;
    try { const r = await api(`/api/admin/projects/${del.dataset.del}`, { method: 'DELETE' }); ok(r.message); load(); } catch (err) { fail(err); }
  }
});

get('/api/categories').then((r) => { categories = r.data; }).catch(() => {}).finally(() => load().then(icons));
