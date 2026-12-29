// Suggests tools as the visitor types in the search box, from the names and other names in our catalogue.
(function () {
  var input = document.querySelector("form.search input[name=tool]");
  if (!input) return;
  var form = input.form, field = input.parentNode, tools = null, asked = false, list = null, shown = [], active = -1;
  function norm(s) { return s.toLowerCase().replace(/[^a-z0-9 ]/g, " ").replace(/\s+/g, " ").trim(); }
  function load() {
    if (asked) return;
    asked = true;
    fetch("/suggest.json").then(function (r) { return r.json(); }).then(function (rows) {
      tools = rows.map(function (r) { return { n: r[0], key: norm(r[0]), also: r[1] || [], keys: (r[1] || []).map(norm), cat: !!r[2] }; });
      if (document.activeElement === input) update();
    }).catch(function () {});
  }
  // How well a typed word fits a name: the start of one of its words, or anywhere in it.
  function fit(want, key) {
    if (!key) return 0;
    if ((" " + key).indexOf(" " + want) > -1) return 2;
    return key.indexOf(want) > -1 ? 1 : 0;
  }
  function close() {
    shown = []; active = -1;
    if (list) list.hidden = true;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
  }
  function pick(i) {
    input.value = shown[i].n;
    close();
    var where = form.elements.near;
    if (where && !where.value) where.focus(); else form.submit();
  }
  function mark(i) {
    active = i;
    Array.prototype.forEach.call(list.children, function (li, k) { li.setAttribute("aria-selected", k === i ? "true" : "false"); });
    if (i > -1) input.setAttribute("aria-activedescendant", list.children[i].id); else input.removeAttribute("aria-activedescendant");
  }
  function update() {
    var want = norm(input.value);
    if (!tools || want.length < 2) { close(); return; }
    var hits = [];
    tools.forEach(function (t) {
      // A fit in the tool's own name always comes before a fit in one of its other names.
      var own = fit(want, t.key), best = own ? own + 3 : 0, via = "";
      if (!own) t.keys.forEach(function (k, i) { var f = fit(want, k); if (f > best) { best = f; via = t.also[i]; } });
      if (best > 0) hits.push({ n: t.n, via: t.cat ? "" : via, cat: t.cat, s: best - (t.cat ? 0.5 : 0) });
    });
    hits.sort(function (a, b) { return b.s - a.s || a.n.length - b.n.length; });
    shown = hits.slice(0, 8);
    if (!shown.length) { close(); return; }
    if (!list) {
      list = document.createElement("ul");
      list.className = "suggest"; list.id = "tool-suggestions"; list.setAttribute("role", "listbox"); list.setAttribute("aria-label", "Suggested tools");
      field.appendChild(list);
      list.addEventListener("mousedown", function (ev) {       // before the box loses focus
        var li = ev.target.closest ? ev.target.closest("li") : null;
        if (li) { ev.preventDefault(); pick(+li.getAttribute("data-i")); }
      });
    }
    list.textContent = "";
    shown.forEach(function (h, i) {
      var li = document.createElement("li"), name = document.createElement("span");
      li.id = "tool-suggestion-" + i; li.setAttribute("role", "option"); li.setAttribute("data-i", i); li.setAttribute("aria-selected", "false");
      name.textContent = h.n; li.appendChild(name);
      if (h.via || h.cat) { var also = document.createElement("small"); also.textContent = h.cat ? "all tools in this category" : "also called " + h.via; li.appendChild(also); }
      list.appendChild(li);
    });
    list.hidden = false; active = -1;
    input.setAttribute("aria-expanded", "true");
  }
  input.setAttribute("role", "combobox"); input.setAttribute("aria-autocomplete", "list"); input.setAttribute("aria-expanded", "false"); input.setAttribute("aria-controls", "tool-suggestions");
  input.addEventListener("focus", load);
  input.addEventListener("input", function () { load(); update(); });
  input.addEventListener("blur", function () { setTimeout(close, 120); });
  input.addEventListener("keydown", function (ev) {
    if (!shown.length) { if (ev.key === "ArrowDown") update(); return; }
    if (ev.key === "ArrowDown") { ev.preventDefault(); mark((active + 1) % shown.length); }
    else if (ev.key === "ArrowUp") { ev.preventDefault(); mark(active <= 0 ? shown.length - 1 : active - 1); }
    else if (ev.key === "Enter" && active > -1) { ev.preventDefault(); pick(active); }
    else if (ev.key === "Escape") { close(); }
  });
})();
