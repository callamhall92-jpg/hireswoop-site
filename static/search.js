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
    var want = norm(tool), scored = [];
    ix.tools.forEach(function (t) {
      var names = [t.n].concat(t.k).map(norm), best = 0;
      names.forEach(function (n, i) {
        if (!want || !n) return;
        if (n === want) best = Math.max(best, i ? 90 : 100);
        else if (n.indexOf(want) > -1 || want.indexOf(n) > -1) best = Math.max(best, i ? 60 : 70);
        else { var hit = want.split(" ").filter(function (w) { return w.length > 2 && n.indexOf(w) > -1; }).length; if (hit) best = Math.max(best, 20 + hit * 10); }
      });
      if (best) scored.push({ t: t, s: best });
    });
    scored.sort(function (a, b) { return b.s - a.s; });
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
    // Only an exact name, or the one tool a word fits, goes straight through.
    var fits = scored.filter(function (x) { return x.s >= 60; });
    var unsure = !!top && fits.length > 1 && (scored[0].s < 90 || fits[1].s === scored[0].s), found = !unsure && has(top);
    try {
      var hooks = window.HS || {}, team = localStorage.getItem("hs_team") === "1";
      if (hooks.search_log_url && !team && navigator.sendBeacon) {
        navigator.sendBeacon(hooks.search_log_url, JSON.stringify({ t: tool.toLowerCase(), a: d || (area ? area.s : place.replace(/\d/g, "")), m: top && !unsure ? top.s : "", f: found }));
      }
    } catch (e) {}
    if (found) { location.replace(top.u + area.s + "/"); return; }
    if (!tool && area) { location.replace("/tool-hire/" + area.s + "/"); return; }   // no tool given: every hire shop in or near that town
    if (unsure) {
      title.textContent = "Which did you mean?";
      box.appendChild(el("p", "“" + tool + "” fits more than one tool" + (area ? ". Pick one to compare prices in and around " + area.n + "." : ". Pick one."), "lede"));
      var picks = el("ul", null, "cats cats-wide");
      // Tools with prices near the visitor come first.
      fits.filter(function (x) { return has(x.t); }).concat(fits.filter(function (x) { return !has(x.t); })).slice(0, 12).forEach(function (x) {
        var there = has(x.t);
        picks.appendChild(tile(x.t.n + " hire", there ? "Compare prices in and around " + area.n : "What it is and what to check before you hire", there ? x.t.u + area.s + "/" : x.t.u));
      });
      box.appendChild(picks);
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
    if (!scored.length && tool) {
      box.appendChild(el("p", "We couldn't match “" + tool + "” to a tool. Try a different name or browse by category.", "lede"));
      ix.cats.forEach(function (c) { list.appendChild(tile(c.n, "", c.u)); });
    }
    box.appendChild(list);
  }).catch(function () { box.appendChild(el("p", "Search isn't available right now. Browse by category instead.", "lede")); });
})();
