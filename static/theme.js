(() => {
  const storageKey = 'buy-before-theme';
  const root = document.documentElement;
  const themeColor = document.querySelector('meta[name="theme-color"]');

  function applyTheme(theme) {
    root.dataset.theme = theme;
    themeColor.content = theme === 'dark' ? '#27211e' : '#f3e8da';
  }

  try {
    if (localStorage.getItem(storageKey) === 'dark') applyTheme('dark');
  } catch {
    // Theme switching still works when the browser blocks local storage.
  }

  document.addEventListener('DOMContentLoaded', () => {
    const toggle = document.getElementById('theme-toggle');
    toggle.setAttribute('aria-pressed', String(root.dataset.theme === 'dark'));
    toggle.addEventListener('click', () => {
      const theme = root.dataset.theme === 'dark' ? 'light' : 'dark';
      applyTheme(theme);
      toggle.setAttribute('aria-pressed', String(theme === 'dark'));
      try {
        localStorage.setItem(storageKey, theme);
      } catch {
        // Keep the theme applied for the current page.
      }
    });
  });
})();
