// Week One: replays a saved run (data/run.json). Nothing here calls a model or any outside service.
// Less crowded (2026-12-02): one headline, one sentence, and one main view (the seven setup steps). A step opens in
// place to show what was said on the call; the whole call is one click away below.
(function () {
  "use strict";
  var D = null, dayIx = 4, stepN = null, callOpen = false;
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); };

  var lastText = "";
  function load(first) {
    return fetch("data/run.json", { cache: "no-store" }).then(function (r) { return r.text(); }).then(function (txt) {
      if (txt === lastText) return;
      lastText = txt;
      D = JSON.parse(txt);
      if (first) fromHash();
      render();
    });
  }

  function day() { return D.days[dayIx]; }
  function stepView(n) {
    var s = D.steps.filter(function (x) { return x.n === n; })[0];
    return { step: s, v: s.by_day[day().date] };
  }

  // #fri opens Friday with no step open; #wed-03 opens Wednesday with step 03 open. A day with a step that needs
  // attention opens that step.
  function fromHash() {
    var m = /^#(mon|tue|wed|thu|fri)(?:-(0[1-7]))?$/.exec(location.hash);
    var labels = D.days.map(function (d) { return d.label.toLowerCase(); });
    if (m) { dayIx = labels.indexOf(m[1]); stepN = m[2] || day().attention || null; }
    else { dayIx = D.open_day != null ? D.open_day : 4; stepN = day().attention || null; }
  }
  function toHash() {
    var h = "#" + day().label.toLowerCase() + (stepN ? "-" + stepN : "");
    if (location.hash !== h) history.replaceState(null, "", h);
  }

  function render() {
    $("customer").textContent = D.customer;
    $("standin").hidden = !D.standin;
    $("band-what").textContent = D.what || "";
    $("band-line").textContent = day().band;
    $("band-sub").textContent = D.score.line;
    $("week-label").textContent = D.week_label;
    $("tested").href = D.score.link;
    $("days").innerHTML = D.days.map(function (d, i) {
      return '<button class="day" role="tab" data-i="' + i + '" aria-selected="' + (i === dayIx) + '">' + esc(d.label) + "</button>";
    }).join("");
    var attn = day().attention;
    $("steps").innerHTML = D.steps.map(function (s) {
      var v = s.by_day[day().date], open = s.n === stepN;
      var cls = ["step", v.done ? "done" : "", s.n === attn ? "attn" : "", open ? "open" : ""].join(" ");
      return '<li class="' + cls + '"><button class="row" data-n="' + s.n + '" aria-expanded="' + open + '"><span class="num">' + s.n + '</span><span class="name">' + esc(s.name) +
        '</span><span class="state">' + esc(s.n === attn ? "NEEDS ATTENTION" : v.status) + '</span><span class="chev" aria-hidden="true">' + (open ? "−" : "+") + "</span></button>" +
        (open ? '<div class="detail">' + detail(s, v, s.n === attn) + "</div>" : "") + "</li>";
    }).join("");
    $("call-head").textContent = D.call.head;
    $("call").hidden = !callOpen;
    $("show-call").textContent = callOpen ? "HIDE THE WHOLE CALL" : "READ THE WHOLE KICKOFF CALL";
    $("show-call").setAttribute("aria-expanded", callOpen);
    if (callOpen) renderCall();
    toHash();
  }

  function callLines(ids, attn) {
    var byId = {};
    D.call.lines.forEach(function (l) { byId[l.id] = l; });
    return '<ol class="lines quote">' + ids.map(function (id) {
      var l = byId[id];
      return '<li class="ln on' + (attn ? " attn" : "") + '"><span class="id">' + id.slice(1) + '</span><span class="who">' + esc(l.speaker) + '</span><span class="words">' + esc(l.words) + "</span></li>";
    }).join("") + "</ol>";
  }

  function detail(s, v, attn) {
    var h = '<p class="problem">' + esc(v.problem) + "</p>";
    if (v.ref && v.lines && v.lines.length) h += '<div class="said"><span class="label">Said on the call · ' + esc(v.ref) + "</span>" + callLines(v.lines.slice(0, 2), attn) + "</div>";
    if (v.read_state) h += '<p class="readstate' + (v.done ? " past" : "") + '">' + esc(v.read_state) + "</p>";
    if (v.day_line) h += '<p class="dayline">' + esc(v.day_line) + "</p>";
    if (v.proof && v.proof.length) {
      h += '<div class="proof">' + v.proof.map(function (p) {
        if (p.payload) return '<details><summary>RAW DATA</summary><pre>' + esc(p.payload) + "</pre></details>";
        if (p.head) return '<div class="row head"><span class="label">' + esc(p.head) + "</span></div>";
        if (p.quote) return '<div class="row quote' + (p.miss ? " miss" : "") + '"><span class="tag">' + esc(p.n) + "</span><span>" + esc(p.quote) + (p.miss ? ' <em class="missed">Missed</em>' : "") + "</span></div>";
        if (p.goto) return '<button class="row go' + (p.miss ? " miss" : "") + '" data-goto="' + esc(p.goto) + '"><span>' + esc(p.text) + '</span><span class="tag">' + esc(p.tag) + "</span></button>";
        return '<div class="row' + (p.miss ? " miss" : "") + '"><span' + (p.code ? ' class="code"' : "") + ">" + esc(p.text) + '</span><span class="tag">' +
          (p.tag || "").split(" · ").map(function (t) { return '<span class="nb">' + esc(t) + "</span>"; }).join(" · ") + "</span></div>";
      }).join("") + "</div>";
    }
    if (v.notes && v.notes.length) h += '<div class="notes"><span class="label">Playbook for the next customer</span><ol>' + v.notes.map(function (n) { return "<li>" + esc(n) + "</li>"; }).join("") + "</ol></div>";
    if (s.platform && s.platform.length) h += '<div class="platform"><span class="label">Uses</span><span class="names">' + esc(s.platform.join(" · ")) + "</span></div>";
    return h;
  }

  function renderCall() {
    var on = {};
    if (stepN) (stepView(stepN).v.lines || []).forEach(function (l) { on[l] = true; });
    $("lines").innerHTML = D.call.lines.map(function (l) {
      return '<li class="ln' + (on[l.id] ? " on" : "") + '" id="' + l.id + '"><span class="id">' + l.id.slice(1) + '</span><span class="who">' + esc(l.speaker) +
        '</span><span class="words">' + esc(l.words) + "</span></li>";
    }).join("");
  }

  document.addEventListener("click", function (e) {
    var d = e.target.closest(".day");
    if (d) { dayIx = +d.dataset.i; stepN = day().attention || null; render(); return; }
    var g = e.target.closest(".row.go");
    if (g) { stepN = g.dataset.goto; render(); var li = document.querySelector('.step.open'); if (li) li.scrollIntoView({ block: "start", behavior: "smooth" }); return; }
    var r = e.target.closest(".step .row");
    if (r) { stepN = stepN === r.dataset.n ? null : r.dataset.n; render(); return; }
    if (e.target.id === "show-call") {
      callOpen = !callOpen; render();
      if (callOpen) {
        var first = stepN && (stepView(stepN).v.lines || [])[0], el = first && document.getElementById(first), box = $("lines");
        if (el) box.scrollTop = (el.previousElementSibling || el).offsetTop - box.offsetTop;
      }
    }
  });
  window.addEventListener("hashchange", function () { fromHash(); render(); });

  // Film hook and local refresh: only when served from this machine.
  var local = location.hostname === "127.0.0.1" || location.hostname === "localhost";
  if (local && /[?&]film=1/.test(location.search)) {
    document.documentElement.classList.add("film");
    window.weekone = { set: function (label, n) { dayIx = D.days.map(function (d) { return d.label; }).indexOf(label); stepN = n || day().attention || null; render(); } };
  }
  load(true).then(function () { if (local) setInterval(function () { load(false); }, 2000); });
})();
