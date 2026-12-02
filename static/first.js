// Remembers, for this visit only, where the visitor first arrived from, so a quote request or claim can say which channel brought it.
(function () {
  try {
    var q = new URLSearchParams(location.search), ref = "", team = false, hooks = window.HS || {};
    // Our own devices: ?team=on stops this device being counted in visits, clicks and searches; ?team=off counts it again.
    try {
      if (q.get("team") === "on") localStorage.setItem("hs_team", "1");
      if (q.get("team") === "off") localStorage.removeItem("hs_team");
      team = localStorage.getItem("hs_team") === "1";
      if (q.get("team") === "on" || q.get("team") === "off") {
        var n = document.createElement("div");
        n.textContent = team ? "This device is no longer counted in visits or clicks." : "This device is counted again.";
        n.setAttribute("role", "status");
        n.style.cssText = "position:fixed;left:12px;right:12px;bottom:12px;z-index:99;padding:12px 16px;background:#0E1420;color:#fff;border-radius:10px;text-align:center";
        document.body.appendChild(n);
      }
    } catch (e) {}
    // Count clicks through to a hire company: which company, and whether it was their site, a product page or their phone number.
    if (hooks.out_url && !team && navigator.sendBeacon) {
      document.addEventListener("click", function (ev) {
        var a = ev.target.closest && ev.target.closest("a[data-out]");
        if (a) navigator.sendBeacon(hooks.out_url, JSON.stringify({ s: a.getAttribute("data-out"), k: a.getAttribute("data-kind") || "site" }));
      });
    }
    if (sessionStorage.getItem("hs_from")) return;
    try { var h = new URL(document.referrer).hostname; if (h && h.replace(/^www\./, "") !== location.hostname.replace(/^www\./, "")) ref = h; } catch (e) {}
    var utm = [q.get("utm_source"), q.get("utm_medium"), q.get("utm_campaign")].filter(Boolean).join(" / ");
    sessionStorage.setItem("hs_from", JSON.stringify({ ref: ref, utm: utm, landing: location.pathname }));
    // Count the arrival against the post or email that brought it: the tag, this page and the day, nothing about the visitor.
    if (hooks.hit_url && q.get("utm_source") && !team && navigator.sendBeacon) {
      navigator.sendBeacon(hooks.hit_url, JSON.stringify({ s: q.get("utm_source"), m: q.get("utm_medium") || "", c: q.get("utm_campaign") || "", p: location.pathname }));
    }
  } catch (e) {}
})();
