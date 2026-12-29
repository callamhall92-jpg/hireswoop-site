// Matches the search to a tool and an area, sends the visitor to the comparison if there is one, and otherwise shows the nearest things we have.
(function () {
  var q = new URLSearchParams(location.search), tool = (q.get("tool") || "").trim().slice(0, 80), near = (q.get("near") || "").trim().slice(0, 40);
  var box = document.getElementById("s-results"), title = document.getElementById("s-title");
  var f = document.querySelector("form.search");
  if (f) { f.elements.tool.value = tool; f.elements.near.value = near; }
  if (!tool && !near) return;
  function norm(s) { return s.toLowerCase().replace(/[^a-z0-9 ]/g, " ").replace(/\b(hire|rental|rent|a|an|the|for|to)\b/g, " ").replace(/s\b/g, "").replace(/\s+/g, " ").trim(); }
  function el(tag, text, cls) { var n = document.createElement(tag); if (text) n.textContent = text; if (cls) n.className = cls; return n; }
  function tile(name, sub, url) {
    var li = el("li"), a = el("a"); a.href = url; a.appendChild(el("strong", name)); if (sub) a.appendChild(el("span", sub)); li.appendChild(a); return li;
  }
  // The first half of a postcode is enough to find the area and is all we ever keep.
  function district(s) { var m = s.toUpperCase().replace(/\s+/g, "").match(/^([A-Z]{1,2}\d[A-Z\d]?)(\d[A-Z]{2})?$/); return m ? m[1] : ""; }
  fetch("/search.json").then(function (r) { return r.json(); }).then(function (ix) {
    // Everyday words are turned into the ones the catalogue uses ("tiling" to "tile", "karcher" to "pressure washer").
    var qw = [];
    norm(tool).split(" ").forEach(function (w) { if (w) qw = qw.concat(((ix.words || {})[w] || w).split(" ")); });
    var want = qw.join(" "), scored = [];
    // A typed word fits a word in a name when it starts it ("lift", "lifter"), is started by it ("scaffolding", "scaffold"),
    // or ends a joined-up word ("hammer", "sledgehammer"). Short endings are left out: "roof" is not in "damp proof", nor "tractor" in "extractor".
    function wordFit(q, w) {
      return q === w || (q.length >= 3 && w.indexOf(q) === 0) || (w.length >= 5 && q.indexOf(w) === 0 && /^(ing|er|ed|e)$/.test(q.slice(w.length)))
        || (q.length >= 6 && w.length >= q.length + 3 && w.slice(-q.length) === q);
    }
    function allIn(a, b) { return a.length > 0 && a.every(function (x) { return b.some(function (y) { return wordFit(x, y); }); }); }
    ix.tools.forEach(function (t) {
      var names = [t.n].concat(t.k).map(norm), best = 0;
      names.forEach(function (n, i) {
        if (!want || !n) return;
        var nw = n.split(" ");
        if (n === want) best = Math.max(best, i ? 90 : 100);
        else if (allIn(qw, nw) || (nw.length > 1 && allIn(nw, qw))) best = Math.max(best, i ? 60 : 70);
        else { var hit = qw.filter(function (w) { return w.length > 2 && nw.some(function (y) { return wordFit(w, y); }); }).length; if (hit) best = Math.max(best, 20 + hit * 10); }
      });
      if (best) scored.push({ t: t, s: best });
    });
    scored.sort(function (a, b) { return b.s - a.s; });
    // A whole trade or kind of work ("plumbing", "garden", "lifting") points at a category; a word that names nothing ("tools", "electric") at all of them.
    var cat = null, browse = qw.length > 0 && qw.every(function (w) { return (ix.generic || []).indexOf(w) > -1; });
    ix.cats.forEach(function (c) { if (want && (norm(c.n) === want || (c.k || []).map(norm).indexOf(want) > -1)) cat = c; });
    if (browse) scored = [];
    var top = scored.length && scored[0].s >= 60 ? scored[0].t : null, d = district(near), place = near.toLowerCase(), area = null;
    ix.areas.forEach(function (a) { if (a.n.toLowerCase() === place || (d && a.d.indexOf(d) > -1)) area = a; });
    // No depot in that exact place: use the nearest town we do cover.
    if (!area) {
      var slug = (d && ix.near && ix.near[d]) || (ix.places && ix.places[place]);
      if (slug) ix.areas.forEach(function (a) { if (a.s === slug) area = a; });
    }
    // ix.has holds, for each town, one bit per tool (in the order of ix.tools, four to a hex digit): set when that town has a comparison for it.
    function has(t) {
      var bits = t && area && ix.has ? ix.has[area.s] : "", at = t ? ix.tools.indexOf(t) : -1;
      return !!(bits && at > -1 && (parseInt(bits.charAt(at >> 2) || "0", 16) >> (at & 3)) & 1);
    }
    // A word that fits several tools ("hammer": a sledgehammer, a breaker, a hammer drill) is not ours to guess: the visitor picks.
    // Only a tool's exact name, or the one tool a word fits, goes straight through.
    var fits = scored.filter(function (x) { return x.s >= 60; });
    var unsure = (fits.length > 1 && scored[0].s < 100) || !!cat || (!fits.length && scored.length > 0);
    if (unsure) top = null;
    var found = has(top);
    try {
      var hooks = window.HS || {}, team = localStorage.getItem("hs_team") === "1";
      if (hooks.search_log_url && !team && navigator.sendBeacon) {
        navigator.sendBeacon(hooks.search_log_url, JSON.stringify({ t: tool.toLowerCase(), a: d || (area ? area.s : place.replace(/\d/g, "")), m: top ? top.s : cat ? "category" : "", f: found }));
      }
    } catch (e) {}
    if (found) { location.replace(top.u + area.s + "/"); return; }
    if (!tool && area) { location.replace("/tool-hire/" + area.s + "/"); return; }   // no tool given: every hire shop in or near that town
    if (unsure) {
      var options = fits.map(function (x) { return x.t; }), close = !fits.length && !cat;
      if (cat) cat.t.forEach(function (i) { if (options.indexOf(ix.tools[i]) < 0) options.push(ix.tools[i]); });
      if (close) options = scored.slice(0, 6).map(function (x) { return x.t; });
      title.textContent = cat && !fits.length ? cat.n + " hire" + (area ? " near " + area.n : "") : close ? "Closest matches for " + tool : "Which did you mean?";
      box.appendChild(el("p", (cat && !fits.length ? "Pick a tool" : close ? "Nothing is called exactly that. Pick the nearest tool" : "“" + tool + "” fits more than one tool. Pick one")
                              + (area ? " to compare prices in and around " + area.n + "." : "."), "lede"));
      var picks = el("ul", null, "cats cats-wide");
      // Tools with prices near the visitor come first.
      options.filter(has).concat(options.filter(function (t) { return !has(t); })).slice(0, 12).forEach(function (t) {
        var there = has(t);
        picks.appendChild(tile(t.n + " hire", there ? "Compare prices in and around " + area.n : "What it is and what to check before you hire", there ? t.u + area.s + "/" : t.u));
      });
      if (cat) picks.appendChild(tile("All " + cat.n.toLowerCase(), "Every tool in this category", cat.u));
      if (area) picks.appendChild(tile("All tool hire in " + area.n, "Every hire company we list there", "/tool-hire/" + area.s + "/"));
      box.appendChild(picks);
      return;
    }
    if (browse || (!scored.length && tool)) {
      title.textContent = browse ? "Browse tool hire by category" : "Results for " + tool + (near ? " near " + near : "");
      box.appendChild(el("p", browse ? "Pick a category, or search for a tool by name: mini digger, floor sander, cement mixer."
                                     : "We couldn't match “" + tool + "” to a tool we list. Try a different name or browse by category.", "lede"));
      var all = el("ul", null, "cats cats-wide");
      if (area) all.appendChild(tile("All tool hire in " + area.n, "Every hire company we list there", "/tool-hire/" + area.s + "/"));
      ix.cats.forEach(function (c) { all.appendChild(tile(c.n, "", c.u)); });
      box.appendChild(all);
      if (!browse) {
        var ask = el("p", "Can't see it? ", "fine"), link = el("a", "Request a quote");
        link.href = "/request-a-quote/?tool=" + encodeURIComponent(tool) + "&near=" + encodeURIComponent(near);
        ask.appendChild(link); ask.appendChild(document.createTextNode(" and we'll pass it to hire companies that cover you."));
        box.appendChild(ask);
      }
      return;
    }
    title.textContent = "Results for " + (tool || "tool hire") + (near ? " near " + near : "");
    var quote = "/request-a-quote/?tool=" + encodeURIComponent(top ? top.n : tool) + "&near=" + encodeURIComponent(near);
    if (near) {
      var note = el("div", null, "note"), p = el("p");
      p.textContent = area ? "No hire company in or near " + area.n + " has published a price for this yet. "
                           : "We haven't listed hire companies near " + near + " yet. ";
      var a = el("a", "Request a quote"); a.href = quote; p.appendChild(a);
      p.appendChild(document.createTextNode(" and we'll pass it to hire companies that cover you."));
      note.appendChild(p); box.appendChild(note);
    }
    var list = el("ul", null, "cats cats-wide");
    if (area) list.appendChild(tile("All tool hire in " + area.n, "Every hire company we list there", "/tool-hire/" + area.s + "/"));
    scored.slice(0, 6).forEach(function (x) { list.appendChild(tile(x.t.n + " hire", "What it is and what to check before you hire", x.t.u)); });
    box.appendChild(list);
  }).catch(function () { box.appendChild(el("p", "Search isn't available right now. Browse by category instead.", "lede")); });
})();
