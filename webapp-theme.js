(function () {
  "use strict";

  const STORAGE_KEY = "dleslie_theme";
  const MODES = ["auto", "light", "dark"];
  const scriptEl = document.currentScript;
  const siteRoot = (scriptEl && scriptEl.getAttribute("data-site-root")) || "../";
  const pageLabel = (scriptEl && scriptEl.getAttribute("data-page-label")) || "";
  const parentLabel = (scriptEl && scriptEl.getAttribute("data-parent-label")) || "";
  const parentHref = (scriptEl && scriptEl.getAttribute("data-parent-href")) || "";

  function readTheme() {
    try {
      const saved = localStorage.getItem(STORAGE_KEY);
      if (MODES.includes(saved)) {
        return saved;
      }
    } catch (_err) {
      // Ignore localStorage restrictions.
    }
    return "auto";
  }

  function applyTheme(mode) {
    if (mode === "auto") {
      document.documentElement.removeAttribute("data-theme");
    } else {
      document.documentElement.setAttribute("data-theme", mode);
    }
    const btn = document.getElementById("dleslie-theme-toggle");
    if (btn) {
      btn.textContent = "[theme: " + mode + "]";
    }
  }

  // Apply immediately in <head> to avoid a flash of the wrong color scheme.
  let currentMode = readTheme();
  applyTheme(currentMode);

  function mountBar() {
    if (!document.body || document.querySelector(".dleslie-top-bar")) {
      return;
    }
    const bar = document.createElement("nav");
    bar.className = "dleslie-top-bar";
    bar.setAttribute("aria-label", "Site navigation");

    const links = document.createElement("div");
    links.className = "dleslie-top-links";

    const home = document.createElement("a");
    home.href = siteRoot + "#webapps";
    home.textContent = "[← ~/]";
    links.appendChild(home);

    if (parentHref && parentLabel) {
      const parent = document.createElement("a");
      parent.href = parentHref;
      parent.textContent = "[← " + parentLabel + "]";
      links.appendChild(parent);
    }

    if (pageLabel) {
      const label = document.createElement("span");
      label.className = "dleslie-page-label";
      label.textContent = "dleslie // " + pageLabel;
      links.appendChild(label);
    }

    const toggle = document.createElement("button");
    toggle.id = "dleslie-theme-toggle";
    toggle.type = "button";
    toggle.className = "cmd-btn";
    toggle.setAttribute("aria-label", "Toggle color theme");
    toggle.textContent = "[theme: " + currentMode + "]";
    toggle.addEventListener("click", () => {
      currentMode = MODES[(MODES.indexOf(currentMode) + 1) % MODES.length];
      applyTheme(currentMode);
      try {
        localStorage.setItem(STORAGE_KEY, currentMode);
      } catch (_err) {
        // Ignore localStorage restrictions.
      }
    });

    bar.appendChild(links);
    bar.appendChild(toggle);
    document.body.insertBefore(bar, document.body.firstChild);
  }

  window.addEventListener("storage", (ev) => {
    if (ev.key === STORAGE_KEY) {
      currentMode = readTheme();
      applyTheme(currentMode);
    }
  });

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", mountBar);
  } else {
    mountBar();
  }
})();
