/* html_report viewer: search, filters, sortable tables, folding, copy, theme. No dependencies. */
(function () {
  "use strict";
  var root = document.documentElement;
  root.classList.remove("no-js");
  root.classList.add("js");

  function $(sel, el) { return (el || document).querySelector(sel); }
  function $$(sel, el) { return Array.prototype.slice.call((el || document).querySelectorAll(sel)); }

  // Theme toggle
  var themeBtn = $("#theme-btn");
  function isDark() {
    var t = root.getAttribute("data-theme");
    return t === "dark" || (t === "auto" && window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches);
  }
  function syncThemeLabel() { if (themeBtn) themeBtn.textContent = isDark() ? "Light mode" : "Dark mode"; }
  if (themeBtn) {
    syncThemeLabel();
    themeBtn.addEventListener("click", function () {
      root.setAttribute("data-theme", isDark() ? "light" : "dark");
      syncThemeLabel();
    });
  }

  // Filter buttons, one per kind of entry present
  var LABELS = { console: "Console", debug: "Debug", info: "Info", success: "Success", warning: "Warnings", error: "Errors" };
  var counts = {};
  $$("[data-f]").forEach(function (el) {
    var k = el.getAttribute("data-f");
    counts[k] = (counts[k] || 0) + 1;
  });
  var filterBox = $("#filters");
  Object.keys(LABELS).forEach(function (kind) {
    if (!counts[kind] || !filterBox) return;
    var btn = document.createElement("button");
    btn.type = "button";
    btn.setAttribute("aria-pressed", "true");
    btn.title = "Show or hide " + LABELS[kind].toLowerCase();
    btn.className = "k-" + kind;
    btn.textContent = LABELS[kind];
    btn.appendChild(document.createElement("b")).textContent = counts[kind].toLocaleString("en-US");
    btn.addEventListener("click", function () {
      var shown = btn.getAttribute("aria-pressed") === "true";
      btn.setAttribute("aria-pressed", String(!shown));
      root.classList.toggle("hide-" + kind, shown);
    });
    filterBox.appendChild(btn);
  });

  // Search: hide entries (and console lines) that don't contain the text
  var input = $("#q"), hits = $("#hits"), timer = null;
  var entries = $$(".entry"), lines = $$(".ln"), sections = $$(".sec");
  function search() {
    var term = input.value.trim().toLowerCase();
    var found = 0;
    lines.forEach(function (ln) {
      ln.hidden = !!term && ln.textContent.toLowerCase().indexOf(term) === -1;
    });
    entries.forEach(function (el) {
      var match = !term ||
        (el.classList.contains("console") ? !!$(".ln:not([hidden])", el) : el.textContent.toLowerCase().indexOf(term) !== -1);
      el.hidden = !match;
      if (term && match) found++;
    });
    sections.forEach(function (sec) {
      if (!term) { sec.hidden = false; return; }
      var titleHit = $("summary", sec).textContent.toLowerCase().indexOf(term) !== -1;
      if (titleHit) $$(".entry, .ln", sec).forEach(function (el) { el.hidden = false; });
      var any = titleHit || !!$(".entry:not([hidden])", sec);
      sec.hidden = !any;
      if (any) sec.open = true;
    });
    if (hits) hits.textContent = term ? found + (found === 1 ? " match" : " matches") : "";
  }
  if (input) {
    input.addEventListener("input", function () { clearTimeout(timer); timer = setTimeout(search, 120); });
    input.addEventListener("keydown", function (e) { if (e.key === "Escape") { input.value = ""; search(); } });
  }
  document.addEventListener("keydown", function (e) {
    if (e.key === "/" && input && document.activeElement !== input && !/INPUT|TEXTAREA/.test(document.activeElement.tagName)) {
      e.preventDefault();
      input.focus();
    }
  });

  // Collapse / expand all sections
  var foldBtn = $("#fold-btn");
  if (foldBtn) {
    if (!sections.length) foldBtn.hidden = true;
    foldBtn.addEventListener("click", function () {
      var anyOpen = sections.some(function (s) { return s.open; });
      sections.forEach(function (s) { s.open = !anyOpen; });
      foldBtn.textContent = anyOpen ? "Expand all" : "Collapse all";
    });
  }

  // Sortable tables (numeric cells carry their value in data-v)
  function cellValue(cell) { return cell && cell.hasAttribute("data-v") ? parseFloat(cell.getAttribute("data-v")) : -Infinity; }
  function cellText(cell) { return cell ? cell.textContent : ""; }
  $$("table.data-table").forEach(function (table) {
    var tbody = table.tBodies[0];
    if (!tbody || tbody.rows.length < 2) return;
    var heads = $$("thead th", table);
    heads.forEach(function (th, col) {
      th.tabIndex = 0;
      th.title = "Sort by this column";
      function sort() {
        var asc = th.getAttribute("aria-sort") !== "ascending";
        heads.forEach(function (h) { h.removeAttribute("aria-sort"); });
        th.setAttribute("aria-sort", asc ? "ascending" : "descending");
        var rows = Array.prototype.slice.call(tbody.rows);
        var numeric = rows.every(function (r) {
          var c = r.cells[col];
          return !c || c.textContent === "" || c.hasAttribute("data-v");
        });
        rows.sort(function (a, b) {
          var d = numeric ? cellValue(a.cells[col]) - cellValue(b.cells[col])
                          : cellText(a.cells[col]).localeCompare(cellText(b.cells[col]), undefined, { numeric: true });
          return asc ? d : -d;
        });
        rows.forEach(function (r) { tbody.appendChild(r); });
      }
      th.addEventListener("click", sort);
      th.addEventListener("keydown", function (e) {
        if (e.key === "Enter" || e.key === " ") { e.preventDefault(); sort(); }
      });
    });
  });

  // Copy buttons on code and tracebacks
  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) return navigator.clipboard.writeText(text);
    return new Promise(function (resolve, reject) {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try { if (document.execCommand("copy")) resolve(); else reject(); } catch (err) { reject(err); }
      document.body.removeChild(ta);
    });
  }
  $$(".copy").forEach(function (btn) {
    btn.hidden = false;
    btn.addEventListener("click", function () {
      var code = $(".src-code code, pre.tb", btn.closest(".entry"));
      copyText(code ? code.textContent : "").then(
        function () { btn.textContent = "Copied"; },
        function () { btn.textContent = "Copy failed"; });
      setTimeout(function () { btn.textContent = "Copy"; }, 1500);
    });
  });

  // Jump links: open any folded section around the target and highlight it
  function reveal(hash) {
    var id;
    try { id = decodeURIComponent(hash); } catch (err) { return; }
    var el = id && document.getElementById(id);
    if (!el) return;
    for (var p = el; p; p = p.parentElement) {
      if (p.tagName === "DETAILS") p.open = true;
      if (p.hidden) p.hidden = false;
    }
    el.classList.remove("flash");
    void el.offsetWidth;
    el.classList.add("flash");
  }
  document.addEventListener("click", function (e) {
    var a = e.target.closest && e.target.closest('a[href^="#"]');
    if (a) reveal(a.getAttribute("href").slice(1));
  });
  if (location.hash) reveal(location.hash.slice(1));

  // Side panel: shown or hidden, as it was left in the last report. Some browsers refuse storage for local files.
  var toc = $(".toc");
  if (toc) {
    try { if (localStorage.getItem("html_report.sections") === "hidden") toc.open = false; } catch (err) { /* stays open */ }
    $("summary", toc).addEventListener("click", function () {
      try { localStorage.setItem("html_report.sections", toc.open ? "hidden" : "shown"); } catch (err) { /* not remembered */ }
    });
  }

  // ... and it highlights the section being read
  var tocLinks = $$(".toc a[href^='#s']");
  if (tocLinks.length && "IntersectionObserver" in window) {
    var byId = {};
    tocLinks.forEach(function (a) { byId[a.getAttribute("href").slice(1)] = a; });
    var observer = new IntersectionObserver(function (items) {
      items.forEach(function (item) {
        if (!item.isIntersecting) return;
        tocLinks.forEach(function (a) { a.classList.remove("on"); });
        if (byId[item.target.id]) byId[item.target.id].classList.add("on");
      });
    }, { rootMargin: "0px 0px -70% 0px" });
    sections.forEach(function (s) { observer.observe(s); });
  }

  // Printing shows everything
  var unfolded = [];  // for printing: the sections and tracebacks to fold again afterwards
  window.addEventListener("beforeprint", function () {
    $$(".sec:not([open]), .why:not([open])").forEach(function (d) { d.open = true; unfolded.push(d); });
  });
  window.addEventListener("afterprint", function () { unfolded.splice(0).forEach(function (d) { d.open = false; }); });

  root.setAttribute("data-ready", "1");
})();
