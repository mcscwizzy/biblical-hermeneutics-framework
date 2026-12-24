(() => {
  "use strict";
  const node = document.getElementById("BHFRuntimeConfig");
  if (!node) {
    window.BHFRuntimeConfig = window.BHFRuntimeConfig || {};
    return;
  }
  try {
    const payload = JSON.parse(node.textContent || "{}");
    window.BHFRuntimeConfig = payload.config || {};
    window.BHFTestMode = Boolean(payload.testMode);
  } catch (_error) {
    window.BHFRuntimeConfig = {};
    window.BHFTestMode = false;
  }
})();
