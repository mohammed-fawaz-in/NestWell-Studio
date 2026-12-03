// booking wizard: service -> date/time -> property -> details
import { get, post } from '../api.js';
import { $, $$, bindForm, esc, fail, fmtLongDate, formValues, icons, showErrors, clearErrors } from '../ui.js';

const app = $('#book-app');
const first = app.dataset.first;
const last = app.dataset.last;
const state = { step: 1, serviceId: null, serviceName: '', date: null, time: null };
const steps = [1, 2, 3, 4];
const today = new Date();
let view = new Date(first + 'T00:00:00'); // month being shown
let availability = {};

/* ---- stepper ---- */
function show(step) {
  state.step = step;
  $$('.wizard-panel', app).forEach((p) => p.classList.toggle('is-active', p.dataset.step === String(step)));
  $$('[data-step-label]', app).forEach((li) => {
    const n = Number(li.dataset.stepLabel);
    li.classList.toggle('is-active', n === step);
    li.classList.toggle('is-done', typeof step === 'number' && n < step);
  });
  const done = step === 'done';
  $('#wizard-nav').hidden = done;
  $('.wizard-steps').hidden = done;
  if (!done) {
    $('#btn-back').style.visibility = step === 1 ? 'hidden' : 'visible';
    $('#btn-next').textContent = step === 4 ? 'Send booking request' : 'Continue';
  }
  if (step === 4) renderSummary();
  app.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

function setErr(id, msg) { const el = $(id); if (el) el.textContent = msg || ''; }

/* ---- step 1 ---- */
$('#service-picks').addEventListener('click', (e) => {
  const b = e.target.closest('.pick');
  if (!b) return;
  selectService(b);
});
function selectService(b) {
  $$('#service-picks .pick').forEach((p) => p.classList.toggle('is-selected', p === b));
  state.serviceId = Number(b.dataset.service);
  state.serviceName = b.dataset.name;
  setErr('#err-service_id');
}
const pre = $(`#service-picks [data-service="${app.dataset.preselect}"]`);
if (pre) selectService(pre);

/* ---- step 2: calendar ---- */
const monthKey = (d) => ({ year: d.getFullYear(), month: d.getMonth() + 1 });
const iso = (y, m, d) => `${y}-${String(m).padStart(2, '0')}-${String(d).padStart(2, '0')}`;

async function renderCalendar() {
  const { year, month } = monthKey(view);
  $('#cal-title').textContent = view.toLocaleDateString(undefined, { month: 'long', year: 'numeric' });
  $('#cal-prev').disabled = year === Number(first.slice(0, 4)) && month <= Number(first.slice(5, 7));
  $('#cal-next').disabled = year === Number(last.slice(0, 4)) && month >= Number(last.slice(5, 7));
  try {
    availability = (await get('/api/bookings/availability', { year, month })).data.days;
  } catch (err) { availability = {}; fail(err); }

  const lead = (new Date(year, month - 1, 1).getDay() + 6) % 7; // week starts Monday
  const days = new Date(year, month, 0).getDate();
  let html = ['Mo', 'Tu', 'We', 'Th', 'Fr', 'Sa', 'Su'].map((d) => `<div class="cal-dow">${d}</div>`).join('');
  html += '<div></div>'.repeat(lead);
  for (let d = 1; d <= days; d++) {
    const key = iso(year, month, d);
    const free = availability[key];
    const open = free !== undefined && free > 0 && key >= first && key <= last;
    html += `<button type="button" class="cal-day ${state.date === key ? 'is-selected' : ''}" data-date="${key}" ${open ? '' : 'disabled'}
      aria-label="${key}${open ? '' : ' unavailable'}">${d}</button>`;
  }
  $('#cal-grid').innerHTML = html;
}

$('#cal-prev').addEventListener('click', () => { view = new Date(view.getFullYear(), view.getMonth() - 1, 1); renderCalendar(); });
$('#cal-next').addEventListener('click', () => { view = new Date(view.getFullYear(), view.getMonth() + 1, 1); renderCalendar(); });
$('#cal-grid').addEventListener('click', async (e) => {
  const b = e.target.closest('.cal-day');
  if (!b || b.disabled) return;
  state.date = b.dataset.date;
  state.time = null;
  $$('.cal-day').forEach((x) => x.classList.toggle('is-selected', x === b));
  await loadSlots();
});

async function loadSlots() {
  const title = $('#slot-title');
  title.hidden = false;
  title.textContent = `Times on ${fmtLongDate(state.date)}`;
  $('#slots').innerHTML = '<div class="skeleton" style="height:2.6rem"></div>';
  setErr('#err-slot');
  try {
    const { slots } = (await get('/api/bookings/slots', { date: state.date })).data;
    $('#slots').innerHTML = slots.length
      ? slots.map((s) => `<button type="button" class="slot ${state.time === s.time ? 'is-selected' : ''}" data-time="${s.time}" ${s.available ? '' : 'disabled'}>${s.time}</button>`).join('')
      : '<p class="muted">No times available on this day.</p>';
  } catch (err) { $('#slots').innerHTML = ''; fail(err); }
}
$('#slots').addEventListener('click', (e) => {
  const b = e.target.closest('.slot');
  if (!b || b.disabled) return;
  state.time = b.dataset.time;
  $$('.slot').forEach((x) => x.classList.toggle('is-selected', x === b));
  setErr('#err-slot');
});

/* ---- step 3 / 4 ---- */
const propertyForm = $('#property-form');
const contactForm = $('#contact-form');

function validateProperty() {
  clearErrors(propertyForm);
  const v = formValues(propertyForm);
  const errors = {};
  if (!v.property_type) errors.property_type = 'Please choose a property type.';
  if (!v.property_location?.trim()) errors.property_location = 'Please tell us where the property is.';
  if (Object.keys(errors).length) { showErrors(propertyForm, { errors, message: 'Please complete the required fields.' }); return false; }
  return true;
}

function renderSummary() {
  const p = formValues(propertyForm);
  $('#summary').innerHTML = `<dl>
    <dt>Service</dt><dd>${esc(state.serviceName)}</dd>
    <dt>When</dt><dd>${esc(fmtLongDate(state.date))} at ${esc(state.time)}</dd>
    <dt>Property</dt><dd>${esc(p.property_type.replace(/_/g, ' '))}, ${esc(p.property_location)}</dd></dl>`;
}

async function submit() {
  clearErrors(contactForm);
  const body = {
    ...formValues(propertyForm), ...formValues(contactForm),
    service_id: state.serviceId, date: state.date, time: state.time,
  };
  const btn = $('#btn-next');
  btn.classList.add('is-loading');
  try {
    const { data } = await post('/api/bookings', body);
    $('#done-ref').textContent = data.reference;
    $('#done-text').textContent = data.is_guest
      ? 'Keep this reference. You can track the booking any time with it and your email address. We will email you once it is confirmed.'
      : 'You can follow this booking from your dashboard. We will email you once it is confirmed.';
    $('#done-track').href = `/track?ref=${encodeURIComponent(data.reference)}`;
    show('done');
    icons();
  } catch (err) {
    const e = err.errors || {};
    if (e.date || e.time) { show(2); setErr('#err-slot', e.time || e.date); await renderCalendar(); if (state.date) loadSlots(); fail(err); }
    else if (e.service_id) { show(1); setErr('#err-service_id', e.service_id); }
    else if (e.property_type || e.property_location || e.property_size_sqft || e.estimated_budget || e.description) { show(3); showErrors(propertyForm, err); }
    else { showErrors(contactForm, err); if (!err.errors || err.status >= 429) fail(err); }
  } finally { btn.classList.remove('is-loading'); }
}

/* ---- navigation ---- */
$('#btn-back').addEventListener('click', () => show(state.step - 1));
$('#btn-next').addEventListener('click', () => {
  if (state.step === 1) {
    if (!state.serviceId) return setErr('#err-service_id', 'Please choose a service to continue.');
    show(2); renderCalendar();
  } else if (state.step === 2) {
    if (!state.date) return setErr('#err-slot', 'Please choose a date.');
    if (!state.time) return setErr('#err-slot', 'Please choose a time.');
    show(3);
  } else if (state.step === 3) {
    if (validateProperty()) show(4);
  } else submit();
});
contactForm.addEventListener('submit', (e) => { e.preventDefault(); submit(); });

show(1);
