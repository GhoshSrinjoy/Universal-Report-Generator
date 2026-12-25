/* Charts: the values under the pointer, zoom by dragging across, series on and off, and the numbers as a table.
   The charts are part of the page already. Without this script they are the same, but still.
   Positions run from 0 to 1000, from left to right and from bottom to top. */
(function () {
  "use strict";
  function make(tag, cls, parent, text) {
    var el = document.createElement(tag);
    if (cls) el.className = cls;
    if (text !== undefined) el.textContent = text;
    if (parent) parent.appendChild(el);
    return el;
  }
  function list(found) { return Array.prototype.slice.call(found); }
  function number(v) {
    return String(v % 1 === 0 ? v : Math.abs(v) >= 1e6 ? +v.toFixed(2) : +v.toPrecision(6)).replace(/-/g, "\u2212");
  }
  // A value for the reader. An axis has a kind (k: "num", "time" or "text"), a name (n), a unit (u) and maybe limits (d).
  function write(v, axis) {
    if (typeof v !== "number") return v === null || v === undefined ? "" : v;
    var date = axis.k === "time" && new Date(v * 1000);
    if (!date || isNaN(date)) return number(v) + axis.u;
    var text = date.toISOString().replace("T", " ");
    return text.slice(0, / 00:00:00\.000/.test(text) ? -14 : /:00\.000/.test(text) ? -8 : /\.000/.test(text) ? -5 : -1);
  }
  // Round values in a part of an axis
  function ticks(axis, range, wanted) {
    var scale = (axis.d[1] - axis.d[0]) / 1000, a = axis.d[0] + range[0] * scale, b = axis.d[0] + range[1] * scale;
    var low = Math.min(a, b), high = Math.max(a, b), step = Math.pow(10, Math.floor(Math.log10((high - low) / wanted)));
    [2, 2.5, 2].forEach(function (more) { if ((high - low) / step > wanted) step *= more; });
    var digits = Math.max(0, -Math.floor(Math.log10(step) + 1e-9)), out = [];
    for (var n = Math.ceil(low / step - 1e-9); n * step <= high + step * 1e-9; n++) {
      out.push({ at: (n * step - axis.d[0]) / scale,
                 text: (digits > 6 ? number(n * step) : (n * step).toFixed(digits).replace("-", "\u2212")) + axis.u });
    }
    return out;
  }
  function colours(el) { return ((el.getAttribute("style") || "").match(/--[ck]:[^;]+/g) || []).join(";"); }

  function chart(host) {
    var data = JSON.parse(host.getAttribute("data-chart")), series = data.s;
    var sideways = data.m === "y", scattered = data.m === "xy";
    var plot = host.querySelector(".pl"), layer = host.querySelector(".ly"), body = host.querySelector(".ch-b");
    var yTicks = host.querySelector(".yt"), xTicks = host.querySelector(".xt > div"), grid = host.querySelector(".gr");
    var before = [yTicks.innerHTML, xTicks.innerHTML, grid.innerHTML];
    var parts = series.map(function (s, n) { return list(host.querySelectorAll('.sr[data-s="' + n + '"]')); });
    var bars = parts.map(function (own) { return own.length ? list(own[0].querySelectorAll(".b")) : []; });
    var hasBars = bars.some(function (b) { return b.length; });
    var off = series.map(function () { return false; });
    var seen = { x: [0, 1000], y: [0, 1000] }, view = [], zoom = null, current = null, drag = null, asTable = null;

    series.forEach(function (s, n) {
      if (typeof s.x === "number") s.x = series[s.x].x;  // the same as in an earlier series
      if (s.p) return;
      s.p = (parts[n][0].querySelector(".pt").getAttribute("d").match(/-?[\d.]+/g) || []).map(Number);
      for (var i = 1; i < s.p.length; i += 2) s.p[i] = 1000 - s.p[i];
    });

    var cross = make("i", "cx", plot), dots = make("div", "dt", plot), tip = make("div", "ct", plot), band = make("i", "sel", plot);
    tip.setAttribute("aria-live", "polite");
    cross.hidden = tip.hidden = band.hidden = true;

    // -- what is under the pointer ----------------------------------------------------
    // Where a point is in reading direction: from left to right, or along the names of bars to the right
    function along(p) { return sideways ? p.y : p.x; }
    // Many points of a long line share a pixel: the height of the pointer then decides, so that peaks can be reached
    function nearest(points, x, y, ratio) {
      var best = null, least = Infinity;
      points.forEach(function (p) {
        var dx = Math.abs(p.x - x), dy = Math.abs(p.y - y) * ratio;
        var d = scattered ? dx * dx + dy * dy : sideways ? Math.max(1, dy) * 1e5 + dx : Math.max(1, dx) * 1e5 + dy;
        if (d < least) { least = d; best = p; }
      });
      return best;
    }
    function find(x, y, ratio) {
      var at = nearest([].concat.apply([], view), x, y, ratio);
      if (!at) return null;
      return { at: at, y: y, rows: scattered ? [at] : view.map(function (points) {
        points = points.filter(function (p) { return Math.abs(along(p) - along(at)) < 4; });
        return nearest(points, sideways ? x : at.x, sideways ? at.y : y, ratio);
      }).filter(Boolean) };
    }
    function show(found) {
      current = found;
      cross.hidden = tip.hidden = !found;
      dots.textContent = tip.textContent = "";
      list(host.querySelectorAll(".b.on")).forEach(function (b) { b.classList.remove("on"); });
      if (!found) return;
      var rows = found.rows, first = rows[0], key = series[first.n].x[first.i];
      var left = (first.x - seen.x[0]) / (seen.x[1] - seen.x[0]) * 100, top = -Infinity;
      cross.hidden = hasBars || data.m !== "x";
      cross.style.left = left + "%";
      make("div", "ct-x", tip, (typeof key === "number" && data.x.k === "num" && data.x.n ? data.x.n + " " : "") + write(key, data.x));
      if (rows.length > 12) {  // as many as one can read, those nearest to the pointer
        rows = rows.slice().sort(function (a, b) { return Math.abs(a.y - found.y) - Math.abs(b.y - found.y); }).slice(0, 12)
          .sort(function (a, b) { return a.n - b.n; });
      }
      rows.forEach(function (p) {
        var s = series[p.n], bar = bars[p.n][p.i], line = make("div", "", tip), up = (p.y - seen.y[0]) / (seen.y[1] - seen.y[0]) * 100;
        line.setAttribute("style", (bar && colours(bar)) || colours(parts[p.n][0]));
        make("i", bar ? "sq" : "", line);
        make("b", "", line, write(s.y[p.i], data.y));
        make("span", "", line, s.n || data.y.n);
        top = Math.max(top, up);
        if (bar) { bar.classList.add("on"); return; }
        if (up < -1 || up > 101) return;
        var dot = make("i", "", dots);
        dot.setAttribute("style", line.getAttribute("style") + ";left:" + left + "%;bottom:" + up + "%");
        dot.style.left = (p.x - seen.x[0]) / (seen.x[1] - seen.x[0]) * 100 + "%";
      });
      var room = plot.clientWidth, wide = tip.offsetWidth, x = left / 100 * room;
      tip.style.left = Math.max(-yTicks.offsetWidth, Math.min(room - wide, left > 55 ? x - wide - 14 : x + 14)) + "px";
      tip.style.bottom = Math.max(8, Math.min(62, top - 12)) + "%";
    }
    function position(e) {
      var box = plot.getBoundingClientRect(), wide = seen.x[1] - seen.x[0], tall = seen.y[1] - seen.y[0];
      var right = Math.max(0, Math.min(1, (e.clientX - box.left) / box.width)), up = Math.max(0, Math.min(1, (box.bottom - e.clientY) / box.height));
      return { px: right * box.width, x: seen.x[0] + right * wide, y: seen.y[0] + up * tall, ratio: box.height / box.width * wide / tall };
    }

    // -- which part is shown -------------------------------------------------------------
    function stretch(side, size, range) {
      var scale = 1000 / (range[1] - range[0]);
      layer.style[side] = -range[0] * scale / 10 + "%";
      layer.style[size] = scale * 100 + "%";
    }
    function redraw() {
      seen.x = zoom || [0, 1000];
      view = series.map(function (s, n) {
        var points = [];
        for (var i = 0; !off[n] && 2 * i < s.p.length; i++) {
          if (s.p[2 * i] >= seen.x[0] - 1 && s.p[2 * i] <= seen.x[1] + 1) points.push({ n: n, i: i, x: s.p[2 * i], y: s.p[2 * i + 1] });
        }
        return points;
      });
      seen.y = [0, 1000];
      if ((zoom || off.indexOf(true) >= 0) && !hasBars && data.y.d) {  // as high as what is in view
        var low = Infinity, high = -Infinity;
        view.forEach(function (points) { points.forEach(function (p) { low = Math.min(low, p.y); high = Math.max(high, p.y); }); });
        var air = Math.max((high - low) * 0.07, 2);
        if (low <= high) seen.y = [low - air, high + air];
      }
      show(null);
      reset.hidden = !zoom;
      stretch("left", "width", seen.x);
      stretch("bottom", "height", seen.y);
      yTicks.innerHTML = before[0]; xTicks.innerHTML = before[1]; grid.innerHTML = before[2];
      if (zoom) relabel(xTicks, "left", seen.x, data.x.d ? ticks(data.x, seen.x, 8) : data.x.k === "text" ? null : some());
      if (seen.y[0] || seen.y[1] !== 1000) {
        var fresh = ticks(data.y, seen.y, 6);
        relabel(yTicks, "bottom", seen.y, fresh);
        yTicks.querySelector("span").textContent = fresh.reduce(function (a, t) { return t.text.length > a.length ? t.text : a; }, "");
        grid.textContent = "";
        list(yTicks.querySelectorAll("b")).forEach(function (b) { make("i", "", grid).style.bottom = b.style.bottom; });
      }
    }
    // Put new labels on an axis, or without them, move the ones it has
    function relabel(axis, side, range, fresh) {
      list(axis.querySelectorAll("b")).forEach(function (b) {
        var at = (parseFloat(b.style[side]) * 10 - range[0]) / (range[1] - range[0]) * 100;
        if (fresh || at < -1 || at > 101) axis.removeChild(b); else b.style[side] = at + "%";
      });
      (fresh || []).forEach(function (t) { make("b", "", axis, t.text).style[side] = (t.at - range[0]) / (range[1] - range[0]) * 100 + "%"; });
    }
    // Labels for dates and logarithms: those of some points in view
    function some() {
      var points = view.reduce(function (a, b) { return b.length > a.length ? b : a; }, []), out = [];
      var edge = (seen.x[1] - seen.x[0]) * 0.07;  // long labels stay inside
      points = points.filter(function (p) { return p.x >= seen.x[0] + edge && p.x <= seen.x[1] - edge; });
      var few = Math.min(points.length, Math.max(2, Math.min(5, Math.floor(plot.clientWidth / 130))));
      for (var k = 0; k < few; k++) {
        var p = points[few > 1 ? Math.round(k * (points.length - 1) / (few - 1)) : 0];
        out.push({ at: p.x, text: write(series[p.n].x[p.i], data.x) });
      }
      return out;
    }

    // -- the numbers as a table ------------------------------------------------------------
    function table() {
      var rows = [], byPlace = {}, shown = series.filter(function (s, n) { return !off[n]; });
      shown.forEach(function (s, n) {
        s.y.forEach(function (y, i) {
          var at = s.p[2 * i + (sideways ? 1 : 0)], place = scattered ? rows.length : Math.round(at * 10), row = byPlace[place];
          if (!row) rows.push(row = byPlace[place] = { at: at, x: s.x[i], y: [] });
          row.y[n] = y;
        });
      });
      rows.sort(function (a, b) { return sideways ? b.at - a.at : a.at - b.at; });
      var out = make("div", "ch-data"), box = make("div", "tw", out), el = make("table", "data-table", box);
      var head = make("tr", "", make("thead", "", el)), rest = make("tbody", "", el);
      function cell(tag, row, value, axis) {
        make(tag, typeof value === "number" && axis.k !== "time" ? "num" : "", row, write(value, axis)).scope = tag === "th" ? "row" : "";
      }
      make("th", rows.length && typeof rows[0].x === "number" && data.x.k === "num" ? "num" : "", head,
           data.x.n || { num: "x", time: "Time", text: "Name" }[data.x.k]).scope = "col";
      shown.forEach(function (s) { make("th", "num", head, s.n || data.y.n || "y").scope = "col"; });
      rows.slice(0, 1000).forEach(function (row) {
        var tr = make("tr", "", rest);
        cell("th", tr, row.x, data.x);
        shown.forEach(function (s, n) { cell("td", tr, row.y[n], data.y); });
      });
      box.tabIndex = 0;
      if (rows.length > 1000) make("p", "note", out, "Showing the first 1000 of " + rows.length + " rows.");
      return out;
    }

    // -- controls ----------------------------------------------------------------------------
    var tools = make("span", "ch-tools", host.querySelector(".ch-h")), hint = make("span", "ch-hint", tools, sideways ? "" : "Drag to zoom");
    var reset = make("button", "btn", tools, "Reset zoom"), numbers = make("button", "btn", tools, "Table");
    reset.type = numbers.type = "button";
    function zoomTo(range) { zoom = range; hint.hidden = !!range; redraw(); }
    reset.addEventListener("click", function () { zoomTo(null); });
    function swap(shown) {
      if (asTable) host.removeChild(asTable);
      asTable = shown ? table() : null;
      if (asTable) host.insertBefore(asTable, body);
      body.hidden = shown;
      hint.hidden = shown || !!zoom;
      reset.hidden = shown || !zoom;
      numbers.textContent = shown ? "Chart" : "Table";
    }
    numbers.addEventListener("click", function () { swap(!asTable); });
    list(host.querySelectorAll("button.lg")).forEach(function (button) {
      var members = button.getAttribute("data-s").split(" ").map(Number);
      button.title = "Show or hide";
      button.addEventListener("click", function () {
        var hide = button.getAttribute("aria-pressed") === "true";
        button.setAttribute("aria-pressed", String(!hide));
        members.forEach(function (n) {
          off[n] = hide;
          parts[n].forEach(function (el) { if (hide) el.setAttribute("hidden", ""); else el.removeAttribute("hidden"); });
        });
        redraw();
        if (asTable) swap(true);
      });
    });

    plot.addEventListener("pointermove", function (e) {
      var at = position(e);
      if (drag && Math.abs(at.px - drag.px) > 5) {
        band.hidden = false;
        band.style.left = Math.min(at.px, drag.px) + "px";
        band.style.width = Math.abs(at.px - drag.px) + "px";
        show(null);
      } else show(find(at.x, at.y, at.ratio));
    });
    plot.addEventListener("pointerdown", function (e) {
      var at = position(e);
      show(find(at.x, at.y, at.ratio));
      if (e.button || sideways || e.pointerType === "touch") return;  // a finger moves along the values instead
      drag = at;
      try { plot.setPointerCapture(e.pointerId); } catch (err) { /* then the drag ends at the edge */ }
    });
    plot.addEventListener("pointerup", function (e) {
      var from = drag, to = position(e);
      drag = null;
      band.hidden = true;
      if (from && Math.abs(to.px - from.px) > 5 && Math.abs(to.x - from.x) > 2) zoomTo([Math.min(from.x, to.x), Math.max(from.x, to.x)]);
    });
    plot.addEventListener("pointercancel", function () { drag = null; band.hidden = true; });
    plot.addEventListener("pointerleave", function (e) { if (!drag && e.pointerType !== "touch") show(null); });
    plot.addEventListener("dblclick", function () { if (zoom) zoomTo(null); });
    plot.addEventListener("blur", function () { show(null); });
    plot.addEventListener("keydown", function (e) {
      var step = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1, Home: -Infinity, End: Infinity }[e.key];
      if (e.key === "Escape") { if (current) show(null); else if (zoom) zoomTo(null); }
      if (!step) return;
      e.preventDefault();
      var places = [].concat.apply([], view).sort(function (a, b) { return along(a) - along(b) || a.n - b.n; });
      if (!scattered) places = places.filter(function (p, k) { return !k || along(p) - along(places[k - 1]) > 0.05; });
      if (!places.length) return;
      var now = step > 0 ? -1 : places.length;
      if (current) places.some(function (p, k) { now = k; return scattered ? p === current.at : along(p) - along(current.at) > -0.05; });
      var next = places[Math.max(0, Math.min(places.length - 1, now + step))];
      show(scattered ? { at: next, y: next.y, rows: [next] } : find(next.x, next.y, 1));
    });
    redraw();
  }

  list(document.querySelectorAll("[data-chart]")).forEach(function (host) {
    try { chart(host); } catch (err) { if (window.console) console.error("html_report: this chart is not interactive:", err); }
  });
})();
