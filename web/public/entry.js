// Paint the landscape before dictionaries and API clients initialise.
// Direct app links never need the high-resolution prints.
(() => {
  const root = document.documentElement;
  if (root.dataset.view) return;
  const route = location.hash.split('?')[0];
  if (['#report', '#around-me', '#energy', '#safety'].includes(route)) {
    root.dataset.entry = 'app';
    if (route === '#energy') root.dataset.plannerEntry = '';
    return;
  }
  if (!navigator.onLine) return;
  const art = new Image();
  art.alt = '';
  art.fetchPriority = 'high';
  art.sizes = '(max-width: 700px) 96vw, 100vw';
  art.srcset = 'valley.webp 1000w, river.webp 1672w';
  art.src = 'river.webp';
  art.onerror = () => { art.hidden = true; };
  function paint() {
    const scene = document.querySelector('.scene');
    if (!scene) return false;
    if (!scene.firstChild) scene.append(art);
    return true;
  }
  if (!paint()) {
    const observer = new MutationObserver(() => { if (paint()) observer.disconnect(); });
    observer.observe(root, { childList: true, subtree: true });
  }
})();
