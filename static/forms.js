// Sends a form without leaving the page and shows the result underneath. Every send carries where the visitor first came from.
(function () {
  var form = document.querySelector("form[data-endpoint]");
  if (!form) return;
  var msg = form.querySelector(".msg"), button = form.querySelector("button");
  function from() { try { return JSON.parse(sessionStorage.getItem("hs_from") || "{}"); } catch (e) { return {}; } }
  function say(text, ok) { msg.textContent = text; msg.className = "msg " + (ok ? "good" : "bad"); }
  // Carry the tool, place or company over from the page the visitor came from.
  try {
    var q = new URLSearchParams(location.search);
    ["tool", "company"].forEach(function (k) { if (q.get(k) && form.elements[k]) form.elements[k].value = q.get(k).slice(0, 120); });
    if (q.get("near") && form.elements.postcode) form.elements.postcode.value = q.get("near").slice(0, 12);
  } catch (e) {}
  form.addEventListener("submit", function (ev) {
    ev.preventDefault();
    var body = { page: location.pathname, referrer: from().ref || "", utm: from().utm || "", landing: from().landing || "" }, missing = null;
    Array.prototype.forEach.call(form.elements, function (el) {
      if (!el.name) return;
      body[el.name] = el.type === "checkbox" ? (el.checked ? "yes" : "") : el.value.trim();
      if (el.required && !body[el.name] && !missing) missing = el;
    });
    if (missing) {
      say("Please fill in: " + (form.querySelector('label[for="' + missing.id + '"]') || {}).textContent.replace(/\s*Optional\s*$/, "") + ".", false);
      missing.focus();
      return;
    }
    button.disabled = true;
    say("Sending…", true);
    fetch(form.dataset.endpoint, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) })
      .then(function (res) { return res.json().catch(function () { return {}; }).then(function (b) { return { status: res.status, body: b }; }); })
      .then(function (r) {
        if (r.status === 200) { form.reset(); say(form.dataset.done, true); }
        else if (r.status === 422) say("Please check " + (r.body.field || "the details") + " and try again.", false);
        else say("Sorry, that did not go through. Please try again in a few minutes.", false);
      })
      .catch(function () { say("Sorry, that did not go through. Check your connection and try again.", false); })
      .then(function () { button.disabled = false; });
  });
})();
