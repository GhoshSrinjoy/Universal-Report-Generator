/* An unfinished copy is written entry by entry, so its sidebar and counts are made here, when it is opened. */
(function () {
  "use strict";
  function all(sel, el) { return Array.prototype.slice.call((el || document).querySelectorAll(sel)); }
  function add(parent, tag, cls, text) {
    var el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text) el.textContent = text;
    return parent.appendChild(el);
  }

  var KINDS = [["err", "error"], ["warn", "warning"]];
  var chips = document.createElement("div");
  chips.className = "chips";
  KINDS.forEach(function (kind) {
    var found = all('[data-f="' + kind[1] + '"]');
    if (!found.length) return;
    add(chips, "a", "chip " + kind[0], found.length + " " + kind[1] + (found.length === 1 ? "" : "s")).href = "#" + found[0].id;
  });
  if (chips.firstChild) document.querySelector(".hdr").insertBefore(chips, document.querySelector(".facts"));

  var sections = all(".sec"), layout = document.querySelector(".layout");
  if (!sections.length) return;
  var toc = document.createElement("details");
  toc.className = "toc";
  toc.open = true;
  var head = add(toc, "summary");
  head.title = "Show or hide the sections";
  add(head, "span", "", "Sections");
  var nav = add(toc, "nav");
  nav.setAttribute("aria-label", "Sections");
  var list = add(nav, "ol");
  function item(id, title) {
    var link = add(add(list, "li"), "a");
    link.href = "#" + id;
    add(link, "span", "nm", title);
    return link;
  }
  item("top", "Overview");
  sections.forEach(function (sec) {
    var link = item(sec.id, sec.querySelector("h2").textContent);
    KINDS.forEach(function (kind) {
      var n = all('[data-f="' + kind[1] + '"]', sec).length;
      if (n) add(link, "span", "badge " + kind[0], String(n)).title = n + " " + kind[1] + (n === 1 ? "" : "s");
    });
  });
  layout.insertBefore(toc, layout.firstChild);
  layout.classList.add("has-toc");
})();
