// small UI helpers shared by every page

export const $ = (sel, root = document) => root.querySelector(sel);
export const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

// anything that came from the server or a user and goes into innerHTML must pass through this
export function esc(value) {
  return String(value ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}

export function icons() {
  if (window.lucide) window.lucide.createIcons();
}

export const icon = (name) => `<i data-lucide="${name}" aria-hidden="true"></i>`;

export function debounce(fn, ms = 300) {
  let t;
  return (...args) => {
    clearTimeout(t);
    t = setTimeout(() => fn(...args), ms);
  };
}

/* toasts */
function toastBox() {
  let box = $('.toasts');
  if (!box) {
    box = document.createElement('div');
    box.className = 'toasts';
    box.setAttribute('role', 'status');
    box.setAttribute('aria-live', 'polite');
    document.body.append(box);
  }
  return box;
}

export function toast(message, type = 'info', ms = 4500) {
  const el = document.createElement('div');
  el.className = `toast toast--${type}`;
  el.textContent = message;
  toastBox().append(el);
  const remove = () => {
    el.classList.add('is-leaving');
    setTimeout(() => el.remove(), 300);
  };
  setTimeout(remove, ms);
  el.addEventListener('click', remove);
}
export const ok = (m) => toast(m, 'success');
export const fail = (err) => toast(typeof err === 'string' ? err : err?.message || 'Something went wrong.', 'error', 6000);

/* modals are built on demand, so pages don't need hidden markup for them */
export function modal({ title, body = '', footer = '', wide = false, onClose } = {}) {
  const previous = document.activeElement;
  const back = document.createElement('div');
  back.className = 'modal-backdrop';
  back.innerHTML = `
    <div class="modal ${wide ? 'modal--wide' : ''}" role="dialog" aria-modal="true" aria-label="${esc(title)}">
      <div class="modal-head"><h3>${esc(title)}</h3>
        <button class="icon-btn" type="button" data-close aria-label="Close">${icon('x')}</button></div>
      <div class="modal-body">${body}</div>
      ${footer ? `<div class="modal-foot">${footer}</div>` : ''}
    </div>`;
  document.body.append(back);
  icons();
  requestAnimationFrame(() => back.classList.add('is-open'));

  const api = {
    el: back,
    body: $('.modal-body', back),
    foot: $('.modal-foot', back),
    close() {
      document.removeEventListener('keydown', onKey);
      back.classList.remove('is-open');
      setTimeout(() => back.remove(), 280);
      previous?.focus?.();
      onClose?.();
    },
  };
  function onKey(e) {
    if (e.key === 'Escape') api.close();
    if (e.key === 'Tab') {
      const f = $$('a[href], button:not([disabled]), input, select, textarea, [tabindex]:not([tabindex="-1"])', back).filter((n) => n.offsetParent);
      if (!f.length) return;
      const first = f[0], last = f[f.length - 1];
      if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
      else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    }
  }
  document.addEventListener('keydown', onKey);
  back.addEventListener('mousedown', (e) => { if (e.target === back) api.close(); });
  $$('[data-close]', back).forEach((b) => b.addEventListener('click', api.close));
  setTimeout(() => $('input, select, textarea, button:not([data-close])', $('.modal-body', back) || back)?.focus(), 50);
  return api;
}

export function confirmDialog({ title = 'Are you sure?', message = '', confirmText = 'Confirm', danger = false } = {}) {
  return new Promise((resolve) => {
    let answered = false;
    const m = modal({
      title,
      body: `<p>${esc(message)}</p>`,
      footer: `<button class="btn btn--ghost" data-no type="button">Cancel</button>
               <button class="btn ${danger ? 'btn--danger' : ''}" data-yes type="button">${esc(confirmText)}</button>`,
      onClose: () => { if (!answered) resolve(false); },
    });
    $('[data-no]', m.el).addEventListener('click', () => { answered = true; m.close(); resolve(false); });
    $('[data-yes]', m.el).addEventListener('click', () => { answered = true; m.close(); resolve(true); });
  });
}

/* forms */
export function clearErrors(form) {
  $$('.has-error', form).forEach((f) => f.classList.remove('has-error'));
  $$('.field-error', form).forEach((e) => e.remove());
  $('.form-alert', form)?.remove();
}

export function showErrors(form, err) {
  clearErrors(form);
  const errors = err?.errors || {};
  let shown = 0;
  Object.entries(errors).forEach(([name, msg]) => {
    const input = form.elements[name];
    const field = input?.closest?.('.field') || input?.[0]?.closest?.('.field');
    if (!field) return;
    field.classList.add('has-error');
    const p = document.createElement('div');
    p.className = 'field-error';
    p.textContent = msg;
    field.append(p);
    shown++;
  });
  const first = $('.has-error input, .has-error select, .has-error textarea', form);
  first?.focus();
  // top-level message for anything that isn't tied to a visible field
  if (!shown || !err.errors) {
    const box = document.createElement('div');
    box.className = 'form-alert';
    box.setAttribute('role', 'alert');
    box.textContent = err?.message || 'Something went wrong.';
    form.prepend(box);
  }
}

export function formValues(form) {
  const out = {};
  new FormData(form).forEach((v, k) => { if (!(v instanceof File)) out[k] = v; });
  $$('input[type="checkbox"]', form).forEach((c) => { if (c.name && !c.name.endsWith('[]')) out[c.name] = c.checked; });
  return out;
}

export async function withLoading(btn, fn) {
  if (btn) btn.classList.add('is-loading');
  try { return await fn(); } finally { if (btn) btn.classList.remove('is-loading'); }
}

// wires a form to an api call. handles loading, field errors and the success callback
export function bindForm(form, submit, { onSuccess, reset = false } = {}) {
  if (!form) return;
  form.setAttribute('novalidate', '');
  form.addEventListener('submit', async (e) => {
    e.preventDefault();
    clearErrors(form);
    const btn = $('button[type="submit"]', form);
    try {
      const res = await withLoading(btn, () => submit(formValues(form), form));
      if (reset) form.reset();
      onSuccess?.(res, form);
    } catch (err) {
      showErrors(form, err);
      if (err.status === 429 || err.status >= 500 || !err.status) fail(err);
    }
  });
}

/* formatting. datetimes arrive as UTC ISO strings, plain dates as YYYY-MM-DD */
const dateOnly = (s) => { const [y, m, d] = String(s).split('-').map(Number); return new Date(y, m - 1, d); };
export const fmtDate = (s) => (s ? dateOnly(s).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' }) : '');
export const fmtLongDate = (s) => (s ? dateOnly(s).toLocaleDateString(undefined, { weekday: 'long', day: 'numeric', month: 'long' }) : '');
export const fmtDateTime = (s) => (s ? new Date(s).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' }) : '');
export function timeAgo(s) {
  if (!s) return '';
  const secs = Math.round((Date.now() - new Date(s).getTime()) / 1000);
  if (secs < 60) return 'just now';
  if (secs < 3600) return `${Math.floor(secs / 60)}m ago`;
  if (secs < 86400) return `${Math.floor(secs / 3600)}h ago`;
  if (secs < 7 * 86400) return `${Math.floor(secs / 86400)}d ago`;
  return new Date(s).toLocaleDateString(undefined, { day: 'numeric', month: 'short' });
}
export const money = (n, sym = '₹') => `${sym}${Number(n).toLocaleString('en-IN')}`;
export const statusLabel = (s) => String(s || '').replace(/_/g, ' ').replace(/^\w/, (c) => c.toUpperCase());
export const badge = (status, label) => `<span class="badge badge--${esc(status)}">${esc(label || statusLabel(status))}</span>`;

export const emptyState = (title, text = '', iconName = 'inbox') =>
  `<div class="empty">${icon(iconName)}<h3>${esc(title)}</h3><p>${esc(text)}</p></div>`;

export const skeletonRows = (n = 4) =>
  Array.from({ length: n }, () => '<div class="skeleton skeleton--line" style="height:2.2rem;margin:.6rem 0"></div>').join('');

export function pager(el, { page, pages, total }, go) {
  if (!el) return;
  el.innerHTML = `<span>${total} result${total === 1 ? '' : 's'}</span>
    <span class="row"><button class="btn btn--ghost btn--sm" data-prev ${page <= 1 ? 'disabled' : ''}>Previous</button>
    <span>Page ${page} of ${pages}</span>
    <button class="btn btn--ghost btn--sm" data-next ${page >= pages ? 'disabled' : ''}>Next</button></span>`;
  $('[data-prev]', el).onclick = () => go(page - 1);
  $('[data-next]', el).onclick = () => go(page + 1);
}
