/**
 * Shared tab + pager behavior for SupplyChainIQ HTML reports.
 *
 * Markup:
 *  - Optional day tabs: .tabs-day .tab[data-day] + .day-panel#panel-{day}
 *  - Section tabs: .tabs-section .tab[data-section] inside each day panel (or root)
 *  - Panels: .section-panel#{sectionId}
 *  - Pagers: [data-nav="prev|next"] inside the active day/root scope
 */
(function () {
  function qs(root, sel) {
    return [...root.querySelectorAll(sel)];
  }

  function getDayButtons(root) {
    return qs(root, ".tabs-day .tab[data-day]");
  }

  function getDayPanel(root, day) {
    return root.querySelector("#panel-" + day) || root.querySelector('[data-day-panel="' + day + '"]');
  }

  function sectionTabs(scope) {
    return qs(scope, ":scope > .tabs-section .tab[data-section], :scope .tabs-section .tab[data-section]");
  }

  function sectionPanels(scope) {
    return qs(scope, ":scope > .card > .section-panel, :scope > .section-panel, :scope .card > .section-panel");
  }

  function showSection(scope, sectionId, updateHash) {
    const tabs = sectionTabs(scope);
    const panels = sectionPanels(scope);
    if (!panels.length) return;

    const target = panels.find((p) => p.id === sectionId) || panels[0];
    tabs.forEach((tab) => {
      tab.setAttribute("aria-selected", tab.dataset.section === target.id ? "true" : "false");
    });
    panels.forEach((panel) => {
      panel.hidden = panel.id !== target.id;
    });

    const idx = panels.indexOf(target);
    qs(scope, '[data-nav="prev"]').forEach((b) => {
      b.disabled = idx <= 0;
    });
    qs(scope, '[data-nav="next"]').forEach((b) => {
      b.disabled = idx >= panels.length - 1;
    });

    if (updateHash !== false) {
      history.replaceState(null, "", "#" + target.id);
    }
  }

  function showDay(root, day, sectionId) {
    const buttons = getDayButtons(root);
    if (!buttons.length) {
      showSection(root, sectionId || (sectionPanels(root)[0] || {}).id, true);
      return;
    }

    buttons.forEach((btn) => {
      btn.setAttribute("aria-selected", btn.dataset.day === day ? "true" : "false");
    });

    buttons.forEach((btn) => {
      const panel = getDayPanel(root, btn.dataset.day);
      if (panel) panel.hidden = btn.dataset.day !== day;
    });

    const panel = getDayPanel(root, day);
    if (!panel) return;
    const preferred =
      sectionId ||
      (sectionTabs(panel).find((t) => t.getAttribute("aria-selected") === "true") ||
        sectionTabs(panel)[0] ||
        {}).dataset?.section;
    showSection(panel, preferred, true);
  }

  function activeDay(root) {
    const selected = getDayButtons(root).find((b) => b.getAttribute("aria-selected") === "true");
    return selected ? selected.dataset.day : null;
  }

  function activeScope(root) {
    const day = activeDay(root);
    if (day) return getDayPanel(root, day) || root;
    return root;
  }

  function go(root, delta) {
    const scope = activeScope(root);
    const panels = sectionPanels(scope);
    const idx = panels.findIndex((p) => !p.hidden);
    const next = panels[idx + delta];
    if (next) showSection(scope, next.id, true);
  }

  function bind(root) {
    getDayButtons(root).forEach((btn) => {
      btn.addEventListener("click", () => showDay(root, btn.dataset.day));
    });

    const dayPanels = getDayButtons(root).map((b) => getDayPanel(root, b.dataset.day)).filter(Boolean);
    const scopes = dayPanels.length ? dayPanels : [root];

    scopes.forEach((scope) => {
      sectionTabs(scope).forEach((tab) => {
        tab.addEventListener("click", () => showSection(scope, tab.dataset.section, true));
      });
      qs(scope, '[data-nav="prev"]').forEach((b) => b.addEventListener("click", () => go(root, -1)));
      qs(scope, '[data-nav="next"]').forEach((b) => b.addEventListener("click", () => go(root, 1)));
    });

    const hash = (location.hash || "").replace(/^#/, "");
    if (hash) {
      // Prefer matching section inside the day that owns it.
      let matchedDay = null;
      for (const btn of getDayButtons(root)) {
        const panel = getDayPanel(root, btn.dataset.day);
        if (panel && panel.querySelector("#" + CSS.escape(hash))) {
          matchedDay = btn.dataset.day;
          break;
        }
      }
      if (matchedDay) {
        showDay(root, matchedDay, hash);
        return;
      }
      if (root.querySelector("#" + CSS.escape(hash) + ".section-panel, .section-panel#" + CSS.escape(hash))) {
        showSection(root, hash, false);
        return;
      }
    }

    if (getDayButtons(root).length) {
      const first = getDayButtons(root)[0].dataset.day;
      showDay(root, first);
    } else {
      const firstPanel = sectionPanels(root)[0];
      if (firstPanel) showSection(root, firstPanel.id, false);
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    document.querySelectorAll("[data-report-tabs]").forEach(bind);
  });
})();
