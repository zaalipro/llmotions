document.documentElement.classList.add('has-js');

(() => {
  const status = document.getElementById('copy-status');
  const timers = new WeakMap();

  document.querySelectorAll('[data-copy]').forEach((btn) => {
    btn.dataset.label = btn.textContent;

    btn.addEventListener('click', async () => {
      const target = document.getElementById(btn.getAttribute('data-copy'));
      if (!target) return;

      const text = target.textContent.trim();
      const pending = timers.get(btn);
      if (pending) {
        window.clearTimeout(pending);
      }

      try {
        await navigator.clipboard.writeText(text);
        btn.textContent = 'Copied';
        if (status) status.textContent = 'Install command copied to clipboard.';
      } catch {
        const range = document.createRange();
        range.selectNodeContents(target);
        const sel = window.getSelection();
        if (sel) {
          sel.removeAllRanges();
          sel.addRange(range);
        }
        btn.textContent = 'Selected';
        if (status) status.textContent = 'Install command selected.';
      }

      timers.set(
        btn,
        window.setTimeout(() => {
          btn.textContent = btn.dataset.label;
          timers.delete(btn);
        }, 1800)
      );
    });
  });

  const strip = document.getElementById('filmstrip');
  if (!strip) return;

  const cards = Array.from(strip.querySelectorAll('.film-card'));
  const counter = document.querySelector('.filmstrip-counter');
  const prevBtn = document.querySelector('[data-step="-1"]');
  const nextBtn = document.querySelector('[data-step="1"]');
  const indexLinks = Array.from(document.querySelectorAll('.strip-index a'));
  const trackFill = document.querySelector('.filmstrip-track-fill');

  function prefersReducedMotion() {
    return window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  }

  function cardScrollLeft(card) {
    const padding = parseFloat(getComputedStyle(strip).paddingLeft) || 0;
    return Math.max(0, card.offsetLeft - strip.offsetLeft - padding);
  }

  function currentCardIndex() {
    if (!cards.length) return 0;
    if (strip.scrollWidth > strip.clientWidth && strip.scrollLeft + strip.clientWidth >= strip.scrollWidth - 2) {
      return cards.length - 1;
    }
    const threshold = strip.scrollLeft - 40;
    const idx = cards.findIndex((card) => cardScrollLeft(card) >= threshold);
    return idx === -1 ? cards.length - 1 : idx;
  }

  function scrollToCard(index) {
    if (!cards.length) return;
    const clamped = Math.max(0, Math.min(cards.length - 1, index));
    const left = cardScrollLeft(cards[clamped]);
    const behavior = prefersReducedMotion() ? 'auto' : 'smooth';
    strip.scrollTo({ left, behavior });
  }

  function stepStrip(dir) {
    if (!cards.length) return;
    let target = currentCardIndex() + dir;
    if (dir < 0) {
      while (target > 0 && cardScrollLeft(cards[target]) >= strip.scrollLeft - 2) {
        target -= 1;
      }
    }
    scrollToCard(target);
  }

  function updateStripState() {
    if (!cards.length) return;
    const idx = currentCardIndex();
    const total = cards.length;
    if (counter) {
      counter.textContent = `${idx + 1} / ${total}`;
    }
    if (prevBtn) {
      prevBtn.disabled = idx <= 0;
    }
    if (nextBtn) {
      nextBtn.disabled = idx >= total - 1;
    }
    const activeId = cards[idx].id;
    indexLinks.forEach((link) => {
      if (link.getAttribute('href') === `#${activeId}`) {
        link.setAttribute('aria-current', 'true');
      } else {
        link.removeAttribute('aria-current');
      }
    });
    if (trackFill) {
      trackFill.style.width = `${((idx + 1) / total) * 100}%`;
    }
  }

  document.querySelectorAll('[data-step]').forEach((btn) => {
    btn.addEventListener('click', () => {
      stepStrip(Number(btn.getAttribute('data-step')));
    });
  });

  strip.addEventListener('keydown', (e) => {
    if (e.key === 'ArrowRight') {
      e.preventDefault();
      stepStrip(1);
    } else if (e.key === 'ArrowLeft') {
      e.preventDefault();
      stepStrip(-1);
    }
  });

  indexLinks.forEach((link) => {
    link.addEventListener('click', (e) => {
      const href = link.getAttribute('href') || '';
      if (!href.startsWith('#')) return;
      const targetIndex = cards.findIndex((card) => `#${card.id}` === href);
      if (targetIndex === -1) return;
      e.preventDefault();
      scrollToCard(targetIndex);
      strip.focus({ preventScroll: true });
    });
  });

  let rafPending = false;
  strip.addEventListener('scroll', () => {
    if (rafPending) return;
    rafPending = true;
    window.requestAnimationFrame(() => {
      rafPending = false;
      updateStripState();
    });
  });

  updateStripState();
})();
