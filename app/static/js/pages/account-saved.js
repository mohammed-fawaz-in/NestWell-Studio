import { del, get } from '../api.js';
import { $, emptyState, esc, fail, icons, ok } from '../ui.js';

const grid = $('#saved-grid');

async function load() {
  try {
    const { data } = await get('/api/customer/saved-projects');
    grid.innerHTML = data.length ? data.map((p) => `
      <article class="project-card-wrap" data-card="${p.id}">
        <button class="save-btn is-saved" type="button" data-unsave="${p.id}" aria-label="Remove ${esc(p.title)}"><i data-lucide="heart"></i></button>
        <a class="project-card" href="/portfolio/${esc(p.slug)}"><div class="project-card__media"><img src="${p.cover ? '/static/uploads/' + esc(p.cover) : '/static/images/placeholder.svg'}" alt="${esc(p.title)}" loading="lazy"></div>
        <div class="project-card__body"><h3>${esc(p.title)}</h3><div class="project-card__meta">${esc(p.location || '')}</div></div></a></article>`).join('')
      : `<div style="grid-column:1/-1">${emptyState('Nothing saved yet', 'Tap the heart on any portfolio project to keep it here.', 'heart')}<p style="text-align:center;margin-top:1rem"><a class="btn" href="/portfolio">Browse portfolio</a></p></div>`;
    icons();
  } catch (err) { fail(err); }
}

grid.addEventListener('click', async (e) => {
  const b = e.target.closest('[data-unsave]');
  if (!b) return;
  try {
    await del(`/api/customer/saved-projects/${b.dataset.unsave}`);
    ok('Removed from your collection.');
    load();
  } catch (err) { fail(err); }
});
load();
