(() => {
  "use strict";
  try {
    const saved = localStorage.getItem("bhf-theme");
    const preferred = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
    document.documentElement.dataset.theme = saved === "dark" || saved === "light" ? saved : preferred;
  } catch (_error) {
    document.documentElement.dataset.theme = "light";
  }
})();
