import { useLayoutEffect, useState } from 'react';

/**
 * The width of the element given the returned ref, measured before the first paint and following
 * resizes. A callback ref, so it re-measures when that element changes (an empty state becomes a
 * chart). Falls back where layout is missing, as in tests.
 */
export const useWidth = (fallback = 640) => {
  const [node, setNode] = useState<HTMLElement | null>(null);
  const [width, setWidth] = useState(fallback);

  useLayoutEffect(() => {
    if (!node) return;
    const now = Math.round(node.getBoundingClientRect().width);
    if (now > 0) setWidth(now);
    if (typeof ResizeObserver === 'undefined') return;
    const observer = new ResizeObserver(([entry]) => {
      if (entry && entry.contentRect.width > 0) setWidth(Math.round(entry.contentRect.width));
    });
    observer.observe(node);
    return () => observer.disconnect();
  }, [node]);

  return [width, setNode] as const;
};
