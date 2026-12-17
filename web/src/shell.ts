import type { Text } from './results.js';
import type { mountCaretaker } from './caretaker.js';

const get = (id: string) => document.getElementById(id)!;
const query = <T extends HTMLElement = HTMLElement>(selector: string) => document.querySelector<T>(selector)!;
const chapter = () => location.hash.split('?')[0].slice(1);
const inApp = ['energy', 'report', 'around-me'];

export function mountShell(text: Text, area: boolean, caretaker: ReturnType<typeof mountCaretaker>) {
  const root = document.documentElement;
  const menu = get('menu');
  const trigger = query('.menu-trigger');
  const mast = query('.mast');
  const caption = get('scene-caption');
  const scene = query('.scene');
  const controls = document.querySelectorAll<HTMLButtonElement>('.scene-control button');
  const picture = query<HTMLImageElement>('.print img');
  const preview = ['localhost', '127.0.0.1', '[::1]'].includes(location.hostname);
  if (preview) {
    query('.local-mode').hidden = false;
    get('privacy-copy').dataset.text = 'report_local';
  }
  let previous = '#home';
  let evening = false;
  let started = false;
  let artReady = false;
  const art = scene.querySelector("img") ?? new Image();
  art.classList.add('hero-original');
  const motion = matchMedia('(prefers-reduced-motion: reduce)');
  const clean = new Image();
  clean.className = 'hero-clean';
  clean.alt = '';
  const flight = document.createElement('div');
  flight.className = 'hero-flight';
  flight.setAttribute('aria-hidden', 'true');
  const flock = new Image();
  flock.alt = '';
  flock.className = 'hero-flock';
  flight.append(flock);
  let flightStarted = false;
  function positionFlock() {
    if (!scene.classList.contains('flock-ready')) return;
    const w = scene.clientWidth, h = scene.clientHeight;
    if (!w || !h) return;
    // Map the original painting to the same object-fit:cover coordinates as the clean art.
    const scale = Math.max(w / 1672, h / 941);
    const iw = 1672 * scale, ih = 941 * scale;
    const [px, py] = getComputedStyle(clean).objectPosition.split(' ').map(parseFloat);
    const x = (w - iw) * (Number.isFinite(px) ? px / 100 : .5);
    const y = (h - ih) * (Number.isFinite(py) ? py / 100 : .5);
    flock.style.width = `${iw}px`;
    flock.style.height = `${ih}px`;
    flock.style.left = `${x}px`;
    flock.style.top = `${y}px`;
    const scrolled = motion.matches || evening ? 0 : Math.max(0, -get('home').getBoundingClientRect().top);
    // Complete most of the flight while the sky is still on screen. A small
    // vertical compensation keeps the flock visible against the moving landscape.
    const progress = Math.min(1, scrolled / Math.max(h * .52, 1));
    const travel = 1 - Math.pow(1 - progress, 1.4);
    flock.style.transform = `translate3d(${travel * Math.min(w * .48, iw * .32)}px, ${Math.min(scrolled * .35, h * .1)}px, 0)`;
  }
  async function prepareFlight() {
    if (flightStarted || motion.matches || !navigator.onLine) return;
    flightStarted = true;
    try {
      clean.sizes = '(max-width: 700px) 96vw, 100vw';
      clean.srcset = 'valley-flight.webp 1000w, river-flight.webp 1672w';
      clean.src = 'river-flight.webp';
      flock.src = 'river-flock.webp';
      await Promise.all([clean.decode(), flock.decode()]);
      scene.append(clean, flight);
      scene.classList.add('flock-ready');
      positionFlock();
    } catch {
      // Preserve the original painting if either optional motion asset fails.
      flightStarted = false;
    }
  }
  motion.addEventListener('change', () => { if (!motion.matches && artReady) void prepareFlight(); positionFlock(); });
  window.addEventListener('resize', positionFlock, { passive: true });
  art.fetchPriority = 'high';
  art.alt = '';
  art.addEventListener('error', () => { art.hidden = true; });
  const observer = 'IntersectionObserver' in window ? new IntersectionObserver(([entry]) => {
    if (entry.isIntersecting && navigator.onLine) {
      picture.src = picture.dataset.art!;
      observer?.disconnect();
    }
  }, { rootMargin: '450px' }) : undefined;
  const direction = 'IntersectionObserver' in window ? new IntersectionObserver(entries => {
    for (const entry of entries) {
      if (!entry.isIntersecting) continue;
      entry.target.classList.add('entered');
      direction?.unobserve(entry.target);
    }
  }) : undefined;
  direction?.observe(query('.tool-list'));
  direction?.observe(query('.print'));

  function setupArt() {
    if (artReady) return;
    artReady = true;
    if (navigator.onLine) {
      if (!art.src) {
        art.srcset = 'valley.webp 1000w, river.webp 1672w';
        art.sizes = '(max-width: 700px) 96vw, 100vw';
        art.src = 'river.webp';
        scene.append(art);
      }
      picture.addEventListener("error", () => { picture.src = "longhouse.webp"; picture.alt = text("cover_sketch"); }, { once: true });
      void prepareFlight();
      if (observer) observer.observe(picture);
      else picture.src = picture.dataset.art!;
    } else {
      picture.src = 'longhouse.webp';
      picture.dataset.alt = 'cover_sketch';
      picture.alt = text('cover_sketch');
    }
    controls.forEach(button => { button.disabled = !navigator.onLine; });
  }

  const dusk = new Image();
  dusk.alt = '';
  dusk.className = 'study';
  async function changeScene() {
    controls.forEach(button => { button.disabled = true; });
    try {
      if (!dusk.getAttribute('src')) {
        dusk.src = 'evening.webp';
        await dusk.decode();
        scene.append(dusk);
      }
      evening = !evening;
      scene.classList.toggle('evening', evening);
      positionFlock();
      scene.dataset.label = evening ? 'cover_study' : 'cover_sketch';
      scene.setAttribute('aria-label', text(scene.dataset.label));
      caption.dataset.text = evening ? 'cover_evening' : 'cover_morning';
      query('.scene-index').textContent = evening ? '02' : '01';
    } catch {
      dusk.removeAttribute('src');
      caption.dataset.text = 'scene_fail';
    } finally {
      caption.textContent = text(caption.dataset.text!);
      controls.forEach(button => { button.disabled = false; });
    }
  }
  controls.forEach(button => button.addEventListener('click', changeScene));
  window.addEventListener('online', () => {
    if (artReady && !art.src) {
      picture.dataset.alt = 'cover_study';
      picture.alt = text('cover_study');
      artReady = false;
      setupArt();
    }
  });

  function setMenu(open: boolean) {
    trigger.setAttribute('aria-expanded', String(open));
    menu.hidden = !open;
  }
  trigger.addEventListener('click', () => setMenu(menu.hidden));
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !menu.hidden) { setMenu(false); trigger.focus(); }
  });
  document.addEventListener('click', event => {
    if (!trigger.contains(event.target as Node)) setMenu(false);
  });
  mast.addEventListener('focusout', event => {
    if (event.relatedTarget && !mast.contains(event.relatedTarget as Node)) setMenu(false);
  });
  matchMedia('(max-width: 920px)').addEventListener('change', () => setMenu(false));
  // Keep the entry points aligned with the same flag that mounts the original feature.
  document.querySelectorAll<HTMLElement>('[data-area-entry]').forEach(link => { link.hidden = !area; });
  get('area-local-note').hidden = !area || !preview;
  get('plain-report').hidden = area;
  get('safety-settings').addEventListener('click', caretaker.open);
  function safeNumber() {
    const number = caretaker.getNumber();
    const call = get('safety-phone') as HTMLAnchorElement;
    call.hidden = !number;
    if (number) call.href = 'tel:' + number;
    else call.removeAttribute('href');
  }
  get('caretaker-dialog').addEventListener('close', safeNumber);
  const links = Array.from(document.querySelectorAll<HTMLAnchorElement>('.chapters a, .mast-open'));
  let scheduled = false;
  function onScroll() {
    scheduled = false;
    mast.classList.toggle('pinned', scrollY > 32);
    if (get('cover').hidden) return;
    positionFlock();
    for (let i = 0; i < links.length; i++) {
      const box = query(links[i].hash).getBoundingClientRect();
      if (box.top <= innerHeight * .4 && box.bottom > innerHeight * .4) links[i].setAttribute('aria-current', 'location');
      else links[i].removeAttribute('aria-current');
    }
  }
  addEventListener('scroll', () => {
    if (!scheduled) { scheduled = true; requestAnimationFrame(onScroll); }
  }, { passive: true });

  function title() {
    const key: Record<string, string> = { energy: 'plan_title', report: 'form_title', 'around-me': area ? 'area_tab' : 'form_title', safety: 'safe_title', legal: 'legal_title' };
    document.title = key[chapter()] ? text(key[chapter()]) + ' · SolarFix' : text('meta_title');
  }

  function route(focus: boolean, smooth = false) {
    // Preserve old bookmarks to the retired decorative solar exhibit.
    if (chapter() === 'system') history.replaceState(null, '', '#about');
    const page = chapter();
    delete root.dataset.entry;
    const app = inApp.includes(page);
    const safety = page === 'safety';
    const legal = page === 'legal';
    const cover = !app && !safety && !legal;
    get('cover').hidden = !cover;
    get('workspace').hidden = !app;
    get('safety').hidden = !safety;
    get('legal').hidden = !legal;
    get('planner-view').hidden = page !== 'energy';
    get('case-view').hidden = page === 'energy';
    root.dataset.view = cover ? 'cover' : safety ? 'safety' : legal ? 'legal' : page;
    for (const link of document.querySelectorAll<HTMLAnchorElement>('.workspace-nav a, .safety-link')) {
      if (link.hash === location.hash) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    }
    if (safety) {
      safeNumber();
      (get('back-safe') as HTMLAnchorElement).href = previous;
    } else if (legal) (get('back-legal') as HTMLAnchorElement).href = previous;
    else previous = location.hash || '#home';
    if (cover) setupArt();
    setMenu(false);
    title();
    const anchor = ['tools', 'about', 'tutorial', 'faq'].includes(page) ? get(page) : null;
    // #legal?privacy, #legal?disclaimer and #legal?licence open the page at that part.
    const part = legal ? document.getElementById(`legal-${location.hash.split('?')[1] ?? ''}`) : null;
    if (part) {
      if (focus) part.querySelector<HTMLElement>('h2')!.focus({ preventScroll: true });
      part.scrollIntoView({ block: 'start', behavior: 'instant' });
    } else if (anchor) {
      const heading = anchor.querySelector('h2')!;
      heading.tabIndex = -1;
      if (focus) heading.focus({ preventScroll: true });
      anchor.scrollIntoView({ block: 'start', behavior: smooth && !motion.matches ? 'smooth' : 'instant' });
    } else {
      const target = safety ? '#safe-heading' : legal ? '#legal-heading' : cover ? '#cover-title' : page === 'energy'
        ? '#plan-title' : page === 'around-me' && area ? '#around-panel h1' : '#report-panel h1';
      if (focus) query(target).focus({ preventScroll: true });
      if (focus || !cover) window.scrollTo({ top: 0, behavior: 'instant' });
    }
    onScroll();
  }

  query('.skip').addEventListener('click', event => { event.preventDefault(); get('main').focus(); });
  // The storage notice shows until it is closed once; nothing optional is stored, so there is no reject.
  const notice = get('storage-notice');
  try { notice.hidden = localStorage.getItem('solarfix.notice') === 'seen'; } catch { notice.hidden = false; }
  get('storage-ok').addEventListener('click', () => {
    notice.hidden = true;
    try { localStorage.setItem('solarfix.notice', 'seen'); } catch { /* It shows again next visit. */ }
  });
  // Intercept same-cover chapter links before the browser performs its native hash jump.
  // Preserve normal links, history, deep links, and instant transitions to functional app views.
  document.addEventListener('click', event => {
    if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = (event.target instanceof Element ? event.target.closest<HTMLAnchorElement>('a[href^="#"]') : null);
    if (!link || link.target || link.hasAttribute('download') || root.dataset.view !== 'cover') return;
    if (!['#about', '#tools', '#tutorial', '#faq'].includes(link.hash)) return;
    event.preventDefault();
    if (location.hash !== link.hash) history.pushState(null, '', link.hash);
    route(true, true);
  });
  window.addEventListener('hashchange', () => route(true));
  // Existing Around me tab buttons update history with pushState, without hashchange.
  const syncTabs = () => {
    if (root.dataset.view !== chapter()) {
      const fromPlanner = root.dataset.view === 'energy';
      route(false);
      if (fromPlanner) get(chapter() === 'around-me' ? 'around-tab' : 'report-tab').focus();
    }
  };
  get('app-tabs').addEventListener('click', syncTabs);
  get('app-tabs').addEventListener('keydown', syncTabs);
  return () => {
    const lang = root.lang;
    get('lang-short').textContent = lang === 'ms' ? 'BM' : lang.toUpperCase();
    if (!started) { started = true; route(false); }
    title();
  };
}
