import { useState } from 'react';

export type Theme = 'light' | 'dark';

const KEY = 'careerline.admin.theme';

const current = (): Theme => (document.documentElement.dataset.theme === 'dark' ? 'dark' : 'light');

// public/theme.js sets the first theme before the page paints; this switches it and remembers
export const useTheme = () => {
  const [theme, setTheme] = useState<Theme>(current);

  const toggle = () => {
    const next: Theme = theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    try {
      window.localStorage.setItem(KEY, next);
    } catch {
      // Private browsing may refuse storage; the theme still changes for this visit
    }
    setTheme(next);
  };

  return { theme, toggle };
};
