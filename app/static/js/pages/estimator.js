import { get, post } from '../api.js';
import { $, bindForm, esc, fail, money } from '../ui.js';

const form = $('#estimate-form');
const out = $('#estimate-out');

async function init() {
  try {
    const { data } = await get('/api/estimator/options');
    const fill = (id, list) => {
      $(`#${id}`).innerHTML = (list || []).map((o) => `<option value="${esc(o.key)}">${esc(o.label)}</option>`).join('');
    };
    fill('property_type', data.rate);
    fill('kitchen', data.kitchen);
    fill('quality', data.quality);
    fill('design', data.design);
    if (!data.rate?.length) out.innerHTML = '<div class="empty"><h3>Estimator not set up</h3><p>Pricing hasn\'t been configured yet. Please contact the studio.</p></div>';
  } catch (err) { fail(err); }
}

bindForm(form, (v) => post('/api/estimate', {
  property_type: v.property_type, size_sqft: v.size_sqft, bedrooms: v.bedrooms,
  kitchen: v.kitchen, quality: v.quality, design: v.design,
}), {
  onSuccess: ({ data: d }) => {
    const row = (label, n) => (n ? `<dt>${label}</dt><dd>${money(n, d.currency)}</dd>` : '');
    out.innerHTML = `<div class="estimate-result">
      <span class="eyebrow">Indicative range</span>
      <div class="range">${money(d.low, d.currency)} – ${money(d.high, d.currency)}</div>
      <dl>${row('Interiors', d.breakdown.base_interiors)}${row('Bedrooms', d.breakdown.bedrooms)}${row('Kitchen', d.breakdown.kitchen)}</dl>
      <p class="disclaimer">${esc(d.disclaimer)}</p>
      <a class="btn" href="/book">Book a consultation</a></div>`;
  },
});

init();
