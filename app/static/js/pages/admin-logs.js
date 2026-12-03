import { get } from '../api.js';
import { $, debounce, emptyState, esc, fail, fmtDateTime, pager, skeletonRows } from '../ui.js';

const rows = $('#rows');
const f = { q: '', action: '', page: 1 };
let actionsFilled = false;

async function load() {
  rows.innerHTML = `<tr><td colspan="5">${skeletonRows(5)}</td></tr>`;
  try {
    const { data } = await get('/api/admin/activity-logs', { ...f, per_page: 30 });
    if (!actionsFilled) {
      $('#action').insertAdjacentHTML('beforeend', data.actions.map((a) => `<option value="${esc(a)}">${esc(a.replace(/_/g, ' '))}</option>`).join(''));
      actionsFilled = true;
    }
    rows.innerHTML = data.items.length ? data.items.map((l) => `<tr>
      <td data-label="When">${esc(fmtDateTime(l.created_at))}</td>
      <td data-label="Who">${esc(l.actor)}${l.actor_email ? `<br><span class="small muted">${esc(l.actor_email)}</span>` : ''}</td>
      <td data-label="Action"><span class="badge">${esc(l.action.replace(/_/g, ' '))}</span></td>
      <td data-label="Detail">${esc(l.detail || '')}</td><td data-label="IP" class="small muted">${esc(l.ip_address || '')}</td></tr>`).join('')
      : `<tr><td colspan="5">${emptyState('No activity', 'Nothing matches these filters.', 'scroll-text')}</td></tr>`;
    pager($('#pager'), data, (p) => { f.page = p; load(); });
  } catch (err) { rows.innerHTML = ''; fail(err); }
}

$('#q').addEventListener('input', debounce((e) => { f.q = e.target.value.trim(); f.page = 1; load(); }, 300));
$('#action').addEventListener('change', (e) => { f.action = e.target.value; f.page = 1; load(); });
load();
