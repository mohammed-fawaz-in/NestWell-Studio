import { get } from '../api.js';
import { $, debounce, esc, fail } from '../ui.js';

const grid = $('#inspo-grid');
const ids = { q: 'f-q', room: 'f-room', style: 'f-style', color: 'f-color', category: 'f-category' };
let facetsReady = false;
let token = 0;

const params = () => Object.fromEntries(Object.entries(ids).map(([k, id]) => [k, $('#' + id).value.trim()]));

function fillFacets(f) {
  [['room', f.room], ['style', f.style], ['color', f.color]].forEach(([key, list]) => {
    $('#' + ids[key]).insertAdjacentHTML('beforeend', list.map((v) => `<option>${esc(v)}</option>`).join(''));
  });
  $('#f-category').insertAdjacentHTML('beforeend', f.category.map((c) => `<option value="${esc(c.slug)}">${esc(c.name)}</option>`).join(''));
  facetsReady = true;
}

async function load() {
  const mine = ++token;
  grid.innerHTML = Array.from({ length: 6 }, (_, i) => `<figure><div class="skeleton" style="aspect-ratio:${i % 2 ? '4/5' : '1/1'}"></div></figure>`).join('');
  try {
    const { data } = await get('/api/inspiration', params());
    if (mine !== token) return;
    if (!facetsReady) fillFacets(data.facets);
    grid.innerHTML = data.items.length
      ? data.items.map((i) => `<figure><img src="/static/uploads/${esc(i.image)}" alt="${esc(i.title)}" loading="lazy">
          <figcaption>${esc(i.title)}<br><small>${esc([i.room, i.style, i.color].filter(Boolean).join(' · '))}</small></figcaption></figure>`).join('')
      : '<div class="empty" style="column-span:all"><h3>Nothing matches those filters</h3><p>Try clearing a filter or two.</p></div>';
  } catch (err) { if (mine === token) { grid.innerHTML = ''; fail(err); } }
}

Object.values(ids).forEach((id) => {
  const el = $('#' + id);
  el.addEventListener(el.tagName === 'SELECT' ? 'change' : 'input', el.tagName === 'SELECT' ? load : debounce(load, 300));
});
load();
