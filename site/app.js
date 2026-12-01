// Week One: replays a saved run (data/run.json). Nothing here calls a model or any outside service.
(function () {
  "use strict";
  var D = null, dayIx = 2, stepN = null;
  var $ = function (id) { return document.getElementById(id); };
  var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); };
  var phone = function () { return window.matchMedia("(max-width: 760px)").matches; };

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

  function fromHash() {
    var m = /^#(mon|tue|wed|thu|fri)(?:-(0[1-7]))?$/.exec(location.hash);
    var labels = D.days.map(function (d) { return d.label.toLowerCase(); });
    if (m) {
      dayIx = labels.indexOf(m[1]);
      stepN = m[2] || day().attention || "07";
    } else {
      dayIx = D.open_day || 2;
      stepN = day().attention || "07";
    }
  }

  function toHash() {
    var h = "#" + day().label.toLowerCase() + "-" + stepN;
    if (location.hash !== h) history.replaceState(null, "", h);
  }

  function render() {
    $("customer").textContent = D.customer;
    $("standin").hidden = !D.standin;
    $("band-what").textContent = D.what || "";
    $("band-line").textContent = day().band;
    $("week-label").textContent = D.week_label;
    $("days").innerHTML = D.days.map(function (d, i) {
      return '<button class="day" role="tab" data-i="' + i + '" aria-selected="' + (i === dayIx) + '">' + esc(d.label) + "</button>";
    }).join("");
    var attn = day().attention;
    $("steps").innerHTML = D.steps.map(function (s) {
      var v = s.by_day[day().date];
      var cls = ["step", v.done ? "done" : "", s.n === attn ? "attn" : "", s.n === stepN && s.n !== attn ? "selected" : ""].join(" ");
      return '<li class="' + cls + '" data-n="' + s.n + '" tabindex="0"><span class="num">' + s.n + '</span><span class="name">' + esc(s.name) +
        '</span><span class="state">' + esc(s.n === attn ? "NEEDS ATTENTION" : v.status) + "</span></li>";
    }).join("");
    $("score").textContent = D.score.line;
    $("tested").href = D.score.link;
    $("call-head").textContent = D.call.head;
    renderCall();
    renderDetail();
    toHash();
    requestAnimationFrame(function () { scrollFirst(); drawWire(); });
  }

  function renderCall() {
    var sv = stepView(stepN), on = {}, maybe = {};
    (sv.v.lines || []).forEach(function (l) { on[l] = true; });
    (sv.v.maybe_lines || []).forEach(function (l) { maybe[l] = true; });
    var attn = stepN === day().attention;
    $("lines").innerHTML = D.call.lines.map(function (l) {
      var cls = "ln" + (on[l.id] ? " on" + (attn ? " attn" : "") : "") + (maybe[l.id] ? " maybe" : "");
      return '<li class="' + cls + '" id="' + l.id + '"><span class="id">' + l.id.slice(1) + '</span><span class="who">' + esc(l.speaker) +
        '</span><span class="words">' + esc(l.words) + "</span></li>";
    }).join("");
  }

  function scrollFirst() {
    var first = (stepView(stepN).v.lines || [])[0];
    if (first && !phone()) scrollToLine(first, false);
  }

  function scrollToLine(id, smooth) {
    var box = $("lines"), el = document.getElementById(id);
    if (!el) return;
    var want = el.offsetTop - box.offsetTop - box.clientHeight * 0.28, top = 0;   // the view starts at a row's top edge
    var rows = box.children;
    for (var i = 0; i < rows.length; i++) {            // start the view at a whole line, never half of one
      var t = rows[i].offsetTop - box.offsetTop;
      if (t > want) break;
      top = t;
    }
    box.scrollTo({ top: Math.max(0, top), behavior: smooth ? "smooth" : "auto" });
  }

  function renderDetail() {
    var sv = stepView(stepN), s = sv.step, v = sv.v, attn = stepN === day().attention;
    var h = '<div class="d-head' + (attn ? " attn" : "") + '"><span class="num">' + s.n + '</span><span class="name">' + esc(s.name) +
      '</span><span class="flag">' + esc(attn ? "NEEDS ATTENTION" : v.status) + "</span></div>";
    h += '<p class="problem">' + esc(v.problem) + "</p>";
    if (v.ref) h += '<button class="ref" data-line="' + esc(v.ref_line) + '"><span class="ref-k">Said on the call</span>' + esc(v.ref) + "</button>";
    if (v.read_state) h += '<p class="readstate">' + esc(v.read_state) + "</p>";
    if (v.day_line) h += '<p class="dayline">' + esc(v.day_line) + "</p>";
    if (phone() && v.lines && v.lines.length) {
      var byId = {};
      D.call.lines.forEach(function (l) { byId[l.id] = l; });
      h += '<ol class="lines inline">' + v.lines.map(function (id) {
        var l = byId[id];
        return '<li class="ln on' + (attn ? " attn" : "") + '"><span class="id">' + id.slice(1) + '</span><span class="who">' + esc(l.speaker) + '</span><span class="words">' + esc(l.words) + "</span></li>";
      }).join("") + "</ol>";
    }
    if (v.proof && v.proof.length) {
      h += '<div class="proof">' + v.proof.map(function (p) {
        if (p.payload) return '<details><summary>RAW DATA</summary><pre>' + esc(p.payload) + "</pre></details>";
        if (p.head) return '<div class="row head"><span class="label">' + esc(p.head) + "</span></div>";
        if (p.quote) return '<div class="row quote' + (p.miss ? " miss" : "") + '"><span class="tag">' + esc(p.n) + "</span><span>" + esc(p.quote) + (p.miss ? ' <em class="missed">Missed</em>' : "") + "</span></div>";
        return '<div class="row' + (p.miss ? " miss" : "") + '"><span' + (p.code ? ' class="code"' : "") + ">" + esc(p.text) + '</span><span class="tag">' + (p.tag || "").split(" · ").map(function (t) { return '<span class="nb">' + esc(t) + "</span>"; }).join(" · ") + "</span></div>";
      }).join("") + "</div>";
    }
    if (v.notes && v.notes.length) h += '<div class="notes"><span class="label">Playbook for the next customer</span><ol>' + v.notes.map(function (n) { return "<li>" + esc(n) + "</li>"; }).join("") + "</ol></div>";
    if (phone()) h += '<button class="show-inline label" id="show-inline">' + (document.querySelector(".call.open") ? "HIDE THE CALL" : "SHOW THE CALL") + "</button>";
    if (s.platform && s.platform.length) h += '<div class="platform"><span class="label">Uses</span><span class="names">' + esc(s.platform.join(" · ")) + "</span></div>";
    $("detail").innerHTML = h;
  }

  function openCall(lineId) {
    var c = document.querySelector(".call");
    c.classList.add("open");
    var el = lineId && document.getElementById(lineId);
    var box = $("lines");
    // open on a whole line: the line before the chosen one, never a cut one
    if (el) box.scrollTop = (el.previousElementSibling || el).offsetTop - box.offsetTop;
    c.scrollIntoView({ block: "start" });
  }

  function drawWire() {
    var svg = $("wire");
    svg.innerHTML = "";
    if (phone()) return;
    var row = document.querySelector('.step[data-n="' + stepN + '"]');
    var first = (stepView(stepN).v.lines || [])[0];
    var line = first && document.getElementById(first);
    if (!row || !line) return;
    var box = svg.getBoundingClientRect(), r = row.getBoundingClientRect(), l = line.getBoundingClientRect();
    var lb = $("lines").getBoundingClientRect();
    var y2 = Math.min(Math.max(l.top + 14, lb.top + 6), lb.bottom - 6) - box.top;
    var x1 = r.right - box.left, y1 = r.top + r.height / 2 - box.top, x2 = l.left - box.left + 2;
    var mid = (x1 + x2) / 2;
    var color = stepN === day().attention ? "#FF6600" : "rgba(10,10,10,0.4)";
    svg.innerHTML = '<path d="M' + x1 + " " + y1 + " C " + mid + " " + y1 + ", " + mid + " " + y2 + ", " + x2 + " " + y2 +
      '" fill="none" stroke="' + color + '" stroke-width="1.2" stroke-dasharray="4 4"/>' +
      '<circle cx="' + x2 + '" cy="' + y2 + '" r="3" fill="' + color + '"/>';
  }

  document.addEventListener("click", function (e) {
    var d = e.target.closest(".day");
    if (d) { dayIx = +d.dataset.i; stepN = day().attention || "07"; render(); return; }
    var s = e.target.closest(".step");
    if (s) { stepN = s.dataset.n; render(); if (phone()) $("detail").scrollIntoView({ behavior: "smooth" }); return; }
    var ref = e.target.closest(".ref");
    if (ref && ref.dataset.line) {
      if (phone()) { openCall(ref.dataset.line); } else { scrollToLine(ref.dataset.line, true); }
      return;
    }
    if (e.target.id === "show-inline") {
      var c = document.querySelector(".call");
      if (c.classList.contains("open")) { c.classList.remove("open"); e.target.textContent = "SHOW THE CALL"; }
      else { openCall((stepView(stepN).v.lines || [])[0]); e.target.textContent = "HIDE THE CALL"; }
    }
  });
  document.addEventListener("keydown", function (e) {
    var s = e.target.closest && e.target.closest(".step");
    if (s && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); s.click(); }
  });
  $("lines").addEventListener("scroll", function () { requestAnimationFrame(drawWire); });
  window.addEventListener("resize", function () { render(); });
  window.addEventListener("hashchange", function () { fromHash(); render(); });

  // Film hook and local refresh: only when served from this machine.
  var local = location.hostname === "127.0.0.1" || location.hostname === "localhost";
  if (local && /[?&]film=1/.test(location.search)) {
    document.documentElement.classList.add("film");
    window.weekone = { set: function (label, n) { dayIx = D.days.map(function (d) { return d.label; }).indexOf(label); stepN = n || day().attention || "07"; render(); } };
  }
  load(true).then(function () {
    if (document.fonts && document.fonts.ready) document.fonts.ready.then(function () { requestAnimationFrame(function () { scrollFirst(); drawWire(); }); });
    if (local) setInterval(function () { load(false); }, 2000);
  });
})();
