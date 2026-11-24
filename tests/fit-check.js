// Paste into the page's console when served locally with ?film=1. Lists any day and step whose panel would clip.
(() => { const out = []; for (const d of ["MON","TUE","WED","THU","FRI"]) for (const n of ["01","02","03","04","05","06","07"]) {
  window.weekone.set(d, n); const e = document.getElementById("detail"), p = document.documentElement;
  if (e.scrollHeight > e.clientHeight + 1 || p.scrollHeight > p.clientHeight + 1) out.push(d + n); }
  return out.length ? "clips: " + out.join(" ") : "every panel fits"; })()
