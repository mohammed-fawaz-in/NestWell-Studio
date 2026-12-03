import { get } from '../api.js';
import { $, $$, debounce, esc, fail, icons } from '../ui.js';

const grid = $('#project-grid');
const more = $('#load-more');
const state = { category: 'all', q: '', page: 1, pages: 1 };
let token = 0; // so a slow old response can't overwrite a newer one

const card = (p) => `
  <article class="project-card-wrap is-visible reveal">
    <button class="save-btn ${p.is_saved ? 'is-saved' : ''}" type="button" data-save="${p.id}" aria-pressed="${!!p.is_saved}" aria-label="Save ${esc(p.title)}"><i data-lucide="heart"></i></button>
    <a class="project-card" href="/portfolio/${esc(p.slug)}">
      <div class="project-card__media"><img src="${p.cover ? '/static/uploads/' + esc(p.cover) : '/static/images/placeholder.svg'}" alt="${esc(p.title)}" loading="lazy" width="800" height="1000"></div>
      <div class="project-card__body"><h3>${esc(p.title)}</h3>
        <div class="project-card__meta">${esc(p.location || '')}${p.categories.length ? ' · ' + esc(p.categories.map((c) => c.name).join(', ')) : ''}</div></div>
    </a>
  </article>`;

async function load(append = false) {
  const mine = ++token;
  if (!append) {
    grid.innerHTML = Array.from({ length: 6 }, () => '<div><div class="skeleton skeleton--card" style="aspect-ratio:4/5"></div><div class="skeleton skeleton--line" style="margin-top:.75rem;width:60%"></div></div>').join('');
    more.hidden = true;
  }
  try {
    const res = await get('/api/projects', { category: state.category, q: state.q, page: state.page, per_page: 9 });
    if (mine !== token) return;
    const { items, pages, total } = res.data;
    state.pages = pages;
    if (!append) grid.innerHTML = '';
    if (!items.length && !append) {
      grid.innerHTML = `<div class="empty" style="grid-column:1/-1"><i data-lucide="search-x"></i><h3>No projects found</h3>
        <p>${total === 0 && (state.q || state.category !== 'all') ? 'Try a different category or search term.' : 'Projects will appear here once they are published.'}</p></div>`;
    } else {
      grid.insertAdjacentHTML('beforeend', items.map(card).join(''));
    }
    more.hidden = state.page >= pages;
    icons();
  } catch (err) {
    if (mine !== token) return;
    grid.innerHTML = '<div class="empty" style="grid-column:1/-1"><h3>Couldn\'t load projects</h3><p>Please refresh the page and try again.</p></div>';
    fail(err);
  }
}

const reload = () => { state.page = 1; load(); };

$('#category-chips').addEventListener('click', (e) => {
  const chip = e.target.closest('.chip');
  if (!chip) return;
  $$('#category-chips .chip').forEach((c) => c.classList.toggle('is-active', c === chip));
  state.category = chip.dataset.category;
  reload();
});
$('#project-search').addEventListener('input', debounce((e) => { state.q = e.target.value.trim(); reload(); }, 300));
more.addEventListener('click', () => { state.page += 1; load(true); });

load();
