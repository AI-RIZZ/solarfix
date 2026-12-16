/** The exhibit changes the illustration and caption only. It never reads system data. */
export function mountSystem(text: (key: string) => string): () => void {
  const section = document.querySelector<HTMLElement>('#system');
  // The original exhibit is retained in source, but no longer occupies the homepage.
  if (!section) return () => {};
  const exhibit = section;
  const caption = exhibit.querySelector<HTMLElement>('.flow-explanation')!;
  const times = exhibit.querySelectorAll<HTMLButtonElement>('[data-flow-time]');
  const parts = exhibit.querySelectorAll<HTMLButtonElement>('[data-flow-part]');

  function render() {
    const { part, time } = exhibit.dataset;
    times.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.flowTime === time)));
    parts.forEach(button => button.setAttribute('aria-pressed', String(button.dataset.flowPart === part)));
    caption.textContent = text(`flow_${part}_${time}`);
  }

  for (const button of times) {
    button.disabled = false;
    button.addEventListener('click', () => {
      exhibit.dataset.time = button.dataset.flowTime;
      render();
    });
  }
  for (const button of parts) {
    button.disabled = false;
    button.addEventListener('click', () => {
      exhibit.dataset.part = button.dataset.flowPart;
      render();
    });
  }

  // Paths retain static direction markers. Animate only a short pulse on arrival or a time change.
  if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver(([entry]) => {
      exhibit.classList.toggle('flow-visible', entry.isIntersecting);
    });
    observer.observe(exhibit);
  }
  render();
  return render;
}
