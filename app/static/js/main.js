// runs on every public + customer page
import { post, del, get } from './api.js';
import { $, $$, fail, icons, ok } from './ui.js';

const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
document.documentElement.classList.remove('no-js');

/* mobile menu + sticky header */
const header = $('.site-header');
const toggle = $('.nav-toggle');
const links = $('.nav-links');
if (toggle && links) {
  toggle.addEventListener('click', () => {
    const open = links.classList.toggle('is-open');
    toggle.setAttribute('aria-expanded', open);
    toggle.innerHTML = `<i data-lucide="${open ? 'x' : 'menu'}"></i>`;
    icons();
  });
  document.addEventListener('keydown', (e) => { if (e.key === 'Escape') links.classList.remove('is-open'); });
}
const onScroll = () => header?.classList.toggle('is-solid', window.scrollY > 40 || links?.classList.contains('is-open'));
onScroll();
window.addEventListener('scroll', onScroll, { passive: true });

/* account dropdown */
const menu = $('.user-menu');
if (menu) {
  $('.user-menu__btn', menu).addEventListener('click', (e) => { e.stopPropagation(); menu.classList.toggle('is-open'); });
  document.addEventListener('click', () => menu.classList.remove('is-open'));
}

/* logout buttons (customer and admin both use data-logout="<api url>") */
$$('[data-logout]').forEach((btn) => btn.addEventListener('click', async () => {
  try {
    const res = await post(btn.dataset.logout);
    location.href = res.data?.redirect || '/';
  } catch (err) { fail(err); }
}));

/* reveal on scroll */
const reveals = $$('.reveal');
if (reveals.length) {
  if (reduceMotion || !('IntersectionObserver' in window)) {
    reveals.forEach((el) => el.classList.add('is-visible'));
  } else {
    const io = new IntersectionObserver((entries) => entries.forEach((en) => {
      if (en.isIntersecting) { en.target.classList.add('is-visible'); io.unobserve(en.target); }
    }), { threshold: 0.12, rootMargin: '0px 0px -40px 0px' });
    reveals.forEach((el, i) => { el.style.setProperty('--d', `${(i % 3) * 90}ms`); io.observe(el); });
  }
}

/* hero intro + stat count-up. gsap is optional, the page works fine without it */
if (!reduceMotion && window.gsap) {
  const hero = $('.hero__content');
  if (hero) {
    window.gsap.from(hero.children, { y: 36, opacity: 0, duration: 1, stagger: 0.12, ease: 'power3.out', delay: 0.15 });
    const img = $('.hero__img');
    if (img) window.gsap.from(img, { scale: 1.08, duration: 2.2, ease: 'power2.out' });
  }
}
$$('[data-count]').forEach((el) => {
  const target = Number(el.dataset.count) || 0;
  if (reduceMotion || !window.gsap) { el.textContent = target; return; }
  const state = { v: 0 };
  const io = new IntersectionObserver(([en]) => {
    if (!en.isIntersecting) return;
    io.disconnect();
    window.gsap.to(state, { v: target, duration: 1.6, ease: 'power2.out', onUpdate: () => { el.textContent = Math.round(state.v); } });
  });
  io.observe(el);
});

/* before / after slider */
$$('[data-compare]').forEach((box) => {
  const range = $('input[type="range"]', box);
  if (!range) return;
  const set = () => box.style.setProperty('--pos', `${range.value}%`);
  range.addEventListener('input', set);
  set();
});

/* soft fade between pages (internal links only) */
if (!reduceMotion) {
  document.addEventListener('click', (e) => {
    const a = e.target.closest('a[href]');
    if (!a || a.target || e.metaKey || e.ctrlKey || e.shiftKey || a.hasAttribute('download')) return;
    const url = new URL(a.href, location.href);
    if (url.origin !== location.origin || url.pathname === location.pathname && url.hash) return;
    e.preventDefault();
    document.body.classList.add('is-leaving');
    setTimeout(() => { location.href = a.href; }, 180);
  });
  window.addEventListener('pageshow', (e) => { if (e.persisted) document.body.classList.remove('is-leaving'); });
}

/* save / unsave project hearts. works on any element with data-save="<project id>" */
document.addEventListener('click', async (e) => {
  const btn = e.target.closest('[data-save]');
  if (!btn) return;
  e.preventDefault();
  e.stopPropagation();
  if (document.body.dataset.role !== 'customer') {
    location.href = `/login?next=${encodeURIComponent(location.pathname)}`;
    return;
  }
  const id = btn.dataset.save;
  const saved = btn.classList.contains('is-saved');
  try {
    if (saved) await del(`/api/customer/saved-projects/${id}`);
    else await post('/api/customer/saved-projects', { project_id: Number(id) });
    btn.classList.toggle('is-saved', !saved);
    btn.setAttribute('aria-pressed', !saved);
    ok(saved ? 'Removed from saved projects.' : 'Saved to your collection.');
  } catch (err) { fail(err); }
});

/* poll the unread notification count for the nav bell, every minute */
const bell = $('[data-bell-count]');
if (bell) {
  const refresh = async () => {
    try {
      const res = await get('/api/customer/notifications');
      bell.textContent = res.data.unread;
      bell.hidden = !res.data.unread;
    } catch { /* quiet, it's only a badge */ }
  };
  setInterval(() => { if (!document.hidden) refresh(); }, 60000);
}

icons();

/* theme toggle, remembers the choice (theme.js sets the first value) */
const themeBtn = $('[data-theme-toggle]');
const paintThemeIcon = () => {
  if (!themeBtn) return;
  const dark = document.documentElement.getAttribute('data-theme') === 'dark';
  themeBtn.innerHTML = `<i data-lucide="${dark ? 'sun' : 'moon'}"></i>`;
  icons();
};
if (themeBtn) {
  paintThemeIcon();
  themeBtn.addEventListener('click', () => {
    const next = document.documentElement.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    document.documentElement.setAttribute('data-theme', next);
    try { localStorage.setItem('theme', next); } catch (e) { /* private mode, fine */ }
    paintThemeIcon();
  });
}

/* scroll progress bar + back to top */
const bar = $('.scroll-progress');
const topBtn = $('[data-to-top]');
const onScrollExtras = () => {
  const max = document.documentElement.scrollHeight - window.innerHeight;
  if (bar) bar.style.transform = `scaleX(${max > 0 ? Math.min(window.scrollY / max, 1) : 0})`;
  if (topBtn) topBtn.classList.toggle('is-shown', window.scrollY > 600);
};
onScrollExtras();
window.addEventListener('scroll', onScrollExtras, { passive: true });
topBtn?.addEventListener('click', () => window.scrollTo({ top: 0, behavior: reduceMotion ? 'auto' : 'smooth' }));
