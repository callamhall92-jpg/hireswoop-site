// Project costs: change how many days each tool is needed and the costs and total follow.
(function () {
  var src = document.getElementById("pc-data"), total = document.getElementById("pc-total");
  if (!src || !total) return;
  var data;
  try { data = JSON.parse(src.textContent); } catch (e) { return; }
  function pounds(n) { return "£" + Math.round(n).toLocaleString("en-GB"); }
  // The cheapest way to cover the days: day rates, a weekend rate for two days, or whole weeks plus odd days.
  function cost(r, days) {
    var best = days * r.day, how = days + (days === 1 ? " day" : " days") + " at the day rate";
    if (days === 2 && r.weekend && r.weekend < best) { best = r.weekend; how = "the weekend rate"; }
    if (r.week) {
      var weeks = Math.floor(days / 7), rest = days % 7, byWeek = weeks * r.week + Math.min(rest * r.day, r.week);
      if (byWeek < best) {
        var used = weeks + (rest * r.day >= r.week ? 1 : 0);
        best = byWeek;
        how = used * r.week === byWeek ? used + (used === 1 ? " week" : " weeks") + " at the week rate" : "the week rate plus extra days";
      }
    }
    return [best, how];
  }
  var inputs = [].slice.call(document.querySelectorAll("input.days"));
  function work() {
    var sum = 0;
    inputs.forEach(function (input) {
      var r = data[input.getAttribute("data-tool")], cell = document.querySelector('[data-cost="' + input.getAttribute("data-tool") + '"]');
      if (!r || !cell) return;
      var days = Math.min(60, Math.max(1, Math.round(parseFloat(input.value) || 1))), c = cost(r, days);
      sum += c[0];
      cell.textContent = "";
      cell.appendChild(document.createTextNode(pounds(c[0])));
      cell.appendChild(document.createElement("br"));
      var sub = document.createElement("span"); sub.className = "sub"; sub.textContent = c[1]; cell.appendChild(sub);
    });
    total.textContent = pounds(sum);
  }
  inputs.forEach(function (input) { input.addEventListener("input", work); input.addEventListener("change", work); });
})();
