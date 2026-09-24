(function () {
  var theme = null;
  try { theme = localStorage.getItem("vbf-theme"); } catch (e) { /* private window */ }
  if (theme !== "night" && theme !== "light") {
    theme = window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches ? "night" : "light";
  }
  document.documentElement.dataset.theme = theme;
})();
