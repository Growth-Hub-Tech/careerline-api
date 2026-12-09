// The saved theme, or the system's, before React starts (no light flash in dark mode)
(function () {
  var saved = null;
  try {
    saved = window.localStorage.getItem('careerline.admin.theme');
  } catch (error) {
    saved = null;
  }
  var dark = saved ? saved === 'dark' : window.matchMedia('(prefers-color-scheme: dark)').matches;
  document.documentElement.dataset.theme = dark ? 'dark' : 'light';
})();
