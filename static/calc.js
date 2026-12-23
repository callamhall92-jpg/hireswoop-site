// Hire or buy: sets the typical hire price for a tool against what the visitor would pay to own it.
(function () {
  var form = document.getElementById("hb"), out = document.getElementById("hb-out"), src = document.getElementById("hb-data");
  if (!form || !out || !src) return;
  var data;
  try { data = JSON.parse(src.textContent); } catch (e) { return; }
  var tool = form.elements.tool, buy = form.elements.buy, days = form.elements.days, sell = form.elements.sell;
  function pounds(n) { return "£" + Math.round(n).toLocaleString("en-GB"); }
  function num(el) { var v = parseFloat(el.value); return isFinite(v) && v >= 0 ? v : null; }
  // Cheapest way to cover n days: day rates, or full weeks plus the odd days (never more than another week).
  function hire(t, n) {
    var byDay = n * t.d;
    if (!t.w) return byDay;
    var weeks = Math.floor(n / 7), rest = n % 7;
    return Math.min(byDay, weeks * t.w + Math.min(rest * t.d, t.w));
  }
  function say(lines) {
    out.textContent = "";
    lines.forEach(function (line, i) {
      var p = document.createElement("p");
      if (i === 0) { var s = document.createElement("strong"); s.textContent = line; p.appendChild(s); } else { p.textContent = line; }
      out.appendChild(p);
    });
  }
  function work() {
    var t = data[tool.value];
    if (!t) return;
    var rates = "Typical hire: " + pounds(t.d) + " a day" + (t.w ? ", " + pounds(t.w) + " a week" : "") + ", including VAT, from " + t.c + " hire companies.";
    var b = num(buy), n = num(days), s = num(sell) || 0;
    if (b === null || !n || n < 1) { say(["Enter a purchase price and the number of days to see the comparison.", rates]); return; }
    n = Math.min(Math.round(n), 3650);
    var own = Math.max(b - s, 0), h = hire(t, n), gap = Math.abs(h - own), even = 0;
    for (var i = 1; i <= 3650; i++) { if (hire(t, i) >= own) { even = i; break; } }
    var name = t.n.toLowerCase(), verdict;
    if (gap < Math.max(own, h) * 0.05) verdict = "Hiring and buying a " + name + " cost about the same for " + n + (n === 1 ? " day." : " days.");
    else if (h < own) verdict = "Hiring a " + name + " is cheaper by about " + pounds(gap) + ".";
    else verdict = "Buying a " + name + " is cheaper by about " + pounds(gap) + ".";
    say([verdict,
      "Hiring for " + n + (n === 1 ? " day" : " days") + " in one stretch: about " + pounds(h) + ". Owning it: " + pounds(own) + (s ? " after selling it on." : "."),
      even ? "Buying pays for itself after about " + even + (even === 1 ? " day" : " days") + " of hire." : "At these prices, hiring stays cheaper however long you use it.",
      rates]);
  }
  try {
    var q = new URLSearchParams(location.search).get("tool");
    if (q && data[q]) tool.value = q;
  } catch (e) {}
  form.addEventListener("input", work);
  form.addEventListener("change", work);
  form.addEventListener("submit", function (ev) { ev.preventDefault(); work(); });
  work();
})();
