/* Digital Checklist page. State lives only in memory; initials are the one thing kept (localStorage). */
(function () {
  "use strict";
  const $ = id => document.getElementById(id);
  const MAP = window.CK_MAP, CK = window.CK;
  const esc = v => String(v == null ? "" : v).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  const TICK = '<svg width="18" height="18" viewBox="0 0 24 24" fill="none"><path d="M5 12.5l4.2 4.2L19 7" stroke="#fff" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  const INI_KEY = "fb_ck_initials";
  let st = fresh(), mode = "a", pvPageNo = 1, dirty = false;
  function fresh() { return { initials: "", header: {}, items: {} }; }
  const ITEMS = {}; for (const s of MAP.sections) for (const it of s.items) ITEMS[it.id] = it;
  const val = id => (st.items[id] = st.items[id] || {});

  // ---------- dates ----------
  const iso = d => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const isoToShort = s => { const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(s || ""); return m ? `${+m[2]}/${+m[3]}/${m[1].slice(-2)}` : ""; };
  const shortToIso = s => { const m = /^(\d{1,2})\/(\d{1,2})\/(\d{2})$/.exec(s || ""); return m ? `20${m[3]}-${m[1].padStart(2, "0")}-${m[2].padStart(2, "0")}` : ""; };
  $("day").value = iso(new Date());
  const today = () => isoToShort($("day").value) || CK.todayStr();
  const stampTxt = d => `${(st.initials || "").trim() || "—"} ${d}`;

  // ---------- initials (the only thing stored) ----------
  try { st.initials = localStorage.getItem(INI_KEY) || ""; } catch (e) {}
  $("ini").value = st.initials;
  $("ini").addEventListener("input", () => {
    st.initials = $("ini").value.toUpperCase().replace(/[^A-Z.\- ]/g, "").slice(0, 4);
    if ($("ini").value !== st.initials) $("ini").value = st.initials;
    try { localStorage.setItem(INI_KEY, st.initials); } catch (e) {}
    document.querySelectorAll(".stampchip,.colbtn .d").forEach(refreshChipText);
    changed(null);
  });
  function refreshChipText(el) { const d = el.dataset.date; if (d) el.firstChild.nodeValue = stampTxt(d); }

  // ---------- header ----------
  // DOB / DOD: add the "/" slashes as digits are typed (09131943 -> 09/13/1943), keeping the caret in place.
  const digitsBefore = (str, pos) => (String(str).slice(0, pos).match(/\d/g) || []).length;
  function caretAfterDigits(str, n) {
    if (n <= 0) return 0;
    let seen = 0;
    for (let i = 0; i < str.length; i++) if (/\d/.test(str[i])) { if (++seen === n) return i + 1; }
    return str.length;
  }
  function formatDateInput(inp, e) {
    const before = inp.value;
    const prev = inp.dataset.datePrev == null ? "" : inp.dataset.datePrev; // value before this edit
    const after = CK.formatHeaderDate(before);
    inp.dataset.datePrev = after;
    // (even when the text didn't change, e.g. retyping a month digit in "0/13/1943" -> "08/13/1943",
    // the caret may need to hop over the slash)
    const pos = inp.selectionStart == null ? before.length : inp.selectionStart;
    const atEnd = pos >= before.length;
    const n = digitsBefore(before, pos);
    const deleting = !!(e && /^delete/.test(e.inputType || ""));
    if (after !== before) inp.value = after;
    let caret;
    if (atEnd) caret = after.length;
    else {
      caret = caretAfterDigits(after, n);
      // caret sat right after a separator the user typed/kept: stay after it
      if (n > 0 && /[\/.\-]/.test(before[pos - 1] || "") && after[caret] === "/") caret++;
      // just typed the 2nd month or day digit: hop over the slash that was added after it
      else if (!deleting && after[caret] === "/" && digitsBefore(after, after.length) > digitsBefore(prev, prev.length)
      && /^\d\d$/.test(after.slice(Math.max(0, caret - 2), caret))) caret++;
    }
    try { inp.setSelectionRange(caret, caret); } catch (err) {}
  }
  document.querySelectorAll("[data-h]").forEach(inp => inp.addEventListener("input", e => {
    const k = inp.dataset.h;
    if (k === "dob" || k === "dod") formatDateInput(inp, e);
    st.header[k] = inp.value; changed(k === "crem_id" ? "crem_id_row" : { header: k });
  }));

  // ---------- build list ----------
  function fieldsHtml(it) {
    if (!it.fields) return "";
    return it.fields.map(f => {
      const im = /#|qty|copies|total/i.test(f.label) && f.label.length < 12 ? ' inputmode="numeric"' : "";
      const ph = it.headerKey ? "Uses Cremation ID above" : f.ph;
      return `<input type="text" data-f="${f.k}" placeholder="${esc(ph)}" aria-label="${esc(f.label)}"${im} autocomplete="off">`;
    }).join("");
  }
  const ynHtml = it => it.yn ? `<div class="seg yn" data-yn><button type="button" data-v="Y">Y</button><button type="button" data-v="N">N</button></div>` : "";
  const choiceHtml = it => it.choice ? `<div class="seg" data-choice>${it.choice.opts.map(o => `<button type="button" data-v="${esc(o.v)}">${esc(o.label)}</button>`).join("")}</div>` : "";
  const chip = () => `<span class="stampchip off" data-date="">x<input type="date" class="chipdate" aria-label="Change date"></span>`;

  function itemHtml(it) {
    const k = it.kind;
    if (k === "stamp" || k === "box") {
      const sub = (it.choice || it.fields) ? `<div class="it-sub">${choiceHtml(it)}${fieldsHtml(it)}</div>` : "";
      return `<div class="it" data-id="${it.id}"><div class="it-main" data-toggle><span class="tick">${TICK}</span><span class="lbl">${esc(it.label)}</span>${k === "stamp" ? chip() : ""}${ynHtml(it)}</div>${sub}</div>`;
    }
    if (k === "yn") return `<div class="it" data-id="${it.id}"><div class="it-main"><span class="lbl">${esc(it.label)}</span>${ynHtml(it)}</div>${it.fields ? `<div class="it-sub">${fieldsHtml(it)}</div>` : ""}</div>`;
    if (k === "choice") return `<div class="it" data-id="${it.id}"><div class="it-main"><span class="lbl">${esc(it.label)}</span></div><div class="it-sub">${choiceHtml(it)}</div></div>`;
    if (k === "info") return `<div class="it" data-id="${it.id}"><div class="it-main"><span class="lbl">${esc(it.label)}</span></div><div class="it-sub">${fieldsHtml(it)}</div></div>`;
    if (k === "notes") return `<div class="it" data-id="${it.id}"><div class="it-sub" style="padding-top:12px;padding-left:16px"><textarea data-notes placeholder="Anything else for the file…"></textarea></div></div>`;
    if (k === "merch") {
      const cols = [["ord", "Ordered"], ["paid", "Paid"]].map(([c, l]) => `<button type="button" class="colbtn" data-col="${c}">${l}<span class="d" data-date="">&nbsp;</span></button>`).join("");
      return `<div class="it" data-id="${it.id}"><div class="it-main"><span class="lbl">${esc(it.label)}</span>${choiceHtml(it)}</div><div class="it-sub"><div class="money-wrap"><span>$</span><input type="text" class="money" data-charge inputmode="decimal" placeholder="Charge" aria-label="Charge" autocomplete="off"></div>${fieldsHtml(it)}<div class="cols">${cols}</div></div></div>`;
    }
    return "";
  }
  $("sections").innerHTML = MAP.sections.map((s, i) => {
    let lastGrp = null, body = "";
    for (const it of s.items) { if (it.group && it.group !== lastGrp) { body += `<div class="grp">${esc(it.group)}</div>`; lastGrp = it.group; } body += itemHtml(it); }
    return `<section class="card ck-sec" data-sec="${i}"><h3><span>${esc(s.title)}</span><span class="cnt" data-cnt></span></h3>${body}</section>`;
  }).join("");

  // ---------- interactions ----------
  const itemEl = id => document.querySelector(`.it[data-id="${id}"]`);
  $("sections").addEventListener("click", e => {
    const el = e.target.closest(".it"); if (!el) return;
    const id = el.dataset.id, it = ITEMS[id], v = val(id);
    if (e.target.closest(".stampchip")) { if (!e.target.classList.contains("chipdate")) openDate(e.target.closest(".stampchip")); return; }
    const yn = e.target.closest("[data-yn] button");
    if (yn) { v.yn = v.yn === yn.dataset.v ? "" : yn.dataset.v; if (v.yn && it.stamp && !v.on) { v.on = true; v.date = today(); } return changed(id); }
    const ch = e.target.closest("[data-choice] button");
    if (ch) {
      const c = new Set(v.choice || []);
      if (c.has(ch.dataset.v)) c.delete(ch.dataset.v); else { if (!it.choice.multi) c.clear(); c.add(ch.dataset.v); }
      v.choice = [...c]; if (v.choice.length && it.stamp && !v.on) { v.on = true; v.date = today(); }
      return changed(id);
    }
    const col = e.target.closest(".colbtn");
    if (col) {
      v.cols = v.cols || {}; const c = v.cols[col.dataset.col] || {};
      if (c.on) c.on = false; else { c.on = true; c.date = today(); }
      v.cols[col.dataset.col] = c; return changed(id);
    }
    if (e.target.closest("input,textarea")) return;
    if (e.target.closest("[data-toggle]")) {
      v.on = !v.on; if (v.on) v.date = v.date && v.keepDate ? v.date : today();
      return changed(id);
    }
  });
  $("sections").addEventListener("input", e => {
    const el = e.target.closest(".it"); if (!el) return;
    const id = el.dataset.id, v = val(id), t = e.target;
    if (t.dataset.f) { v.f = v.f || {}; v.f[t.dataset.f] = t.value; }
    else if (t.hasAttribute("data-charge")) v.charge = t.value;
    else if (t.hasAttribute("data-notes")) v.text = t.value;
    else if (t.classList.contains("chipdate")) return;
    changed(id, true);
  });
  // date editing: a real (invisible) <input type=date> covers each stamp chip, so a tap opens the phone's date picker
  function openDate(chipEl) {
    const pick = chipEl.querySelector("input.chipdate");
    try { pick.showPicker(); } catch (err) { pick.focus(); }
  }
  $("sections").addEventListener("change", e => {
    const t = e.target; if (!t.classList.contains("chipdate")) return;
    const d = isoToShort(t.value), id = t.closest(".it").dataset.id, v = val(id);
    if (!d || !v.on) return;
    v.date = d; v.keepDate = true; changed(id);
  });

  // ---------- refresh visuals ----------
  function paintItem(id) {
    const el = itemEl(id); if (!el) return;
    const it = ITEMS[id], v = st.items[id] || {};
    el.classList.toggle("on", !!v.on);
    const c = el.querySelector(".stampchip");
    if (c) { c.classList.toggle("off", !v.on); c.dataset.date = v.on ? v.date : ""; c.firstChild.nodeValue = v.on ? stampTxt(v.date) : ""; c.querySelector("input").value = v.on ? shortToIso(v.date) : ""; }
    el.querySelectorAll("[data-yn] button").forEach(b => b.classList.toggle("on", b.dataset.v === v.yn));
    el.querySelectorAll("[data-choice] button").forEach(b => b.classList.toggle("on", (v.choice || []).includes(b.dataset.v)));
    el.querySelectorAll(".colbtn").forEach(b => {
      const cv = (v.cols || {})[b.dataset.col] || {}; b.classList.toggle("on", !!cv.on);
      const d = b.querySelector(".d"); d.dataset.date = cv.on ? cv.date : ""; d.firstChild.nodeValue = cv.on ? stampTxt(cv.date) : "\u00a0";
    });
  }
  const isDone = (it, v) => !!(v && (v.on || v.yn || (v.choice && v.choice.length) || (v.charge || "").trim() || (v.text || "").trim() ||
    Object.values(v.cols || {}).some(c => c.on) || Object.values(v.f || {}).some(x => String(x).trim())));
  function paintCounts() {
    MAP.sections.forEach((s, i) => {
      const n = s.items.filter(it => isDone(it, st.items[it.id])).length;
      document.querySelector(`[data-sec="${i}"] [data-cnt]`).textContent = `${n} / ${s.items.length}`;
    });
  }
  function changed(id, typing) {
    dirty = true;
    if (typeof id === "string") paintItem(id);
    paintCounts();
    if (!$("result").classList.contains("hide")) { $("result").classList.add("hide"); $("result").innerHTML = ""; }
    if (mode === "b") schedulePreview(typeof id === "string" ? id : null, typing, id && id.header);
  }

  // ---------- preview ----------
  const canvas = document.createElement("canvas").getContext("2d");
  try { canvas.fontKerning = "none"; } catch (e) {}
  const measure = (s, size) => { canvas.font = `${size}px CkCaveat`; return canvas.measureText(s).width; };
  const fontReady = (document.fonts && document.fonts.load) ? document.fonts.load("12px CkCaveat").catch(() => {}) : Promise.resolve();
  function where(id, hdr) {
    if (hdr) { const b = MAP.header[hdr]; return b && b[0] ? { p: b[0].p, x: (b[0].x0 + b[0].x1) / 2, y: b[0].base } : null; }
    const it = ITEMS[id]; if (!it) return null;
    const r = it.stamp || (it.cols && it.cols.ord) || it.box || it.area || (it.fields && it.fields[0]) || (it.yn && it.yn.Y) || (it.choice && it.choice.opts[0]) || it.charge;
    if (!r) return null;
    return { p: r.p, x: r.cx != null ? r.cx : r.x0 != null ? (it.cols ? 430 : (r.x0 + r.x1) / 2) : 300, y: r.cy != null ? r.cy : r.y0 != null ? (r.y0 + r.y1) / 2 : r.base };
  }
  let raf = 0, pending = null;
  function schedulePreview(id, typing, hdr) {
    pending = { id, typing, hdr }; if (raf) return;
    raf = requestAnimationFrame(async () => { raf = 0; const p = pending; pending = null; await fontReady; drawPreview(p); });
  }
  function setPvPage(n) {
    pvPageNo = n; $("pvImg").src = `/static/checklist/page-${n}.png`;
    $("pvPage").querySelectorAll("button").forEach(b => b.classList.toggle("on", +b.dataset.p === n));
  }
  function drawPreview(p) {
    const loc = p && (p.id || p.hdr) ? where(p.id, p.hdr) : null;
    if (loc && loc.p !== pvPageNo) setPvPage(loc.p);
    $("pvSvg").innerHTML = CK.overlaySvg(MAP, st, pvPageNo, measure);
    if (loc && !$("pv").classList.contains("whole")) {
      loc.x = loc.x < 300 ? 152 : 440;  // centre the whole table column so the printed label and the mark are both in view
      const pv = $("pv"), inner = $("pvInner"), W = inner.clientWidth, H = W * 792 / 612;
      pv.scrollTo({ left: Math.max(0, loc.x / 612 * W - pv.clientWidth / 2), top: Math.max(0, loc.y / 792 * H - pv.clientHeight / 2), behavior: p.typing ? "auto" : "smooth" });
    }
  }
  $("pvPage").addEventListener("click", e => { const b = e.target.closest("button"); if (!b) return; setPvPage(+b.dataset.p); drawPreview(null); });
  $("pvZoom").addEventListener("click", () => { const w = $("pv").classList.toggle("whole"); $("pvZoom").textContent = w ? "Zoom in" : "Whole page"; drawPreview(null); });

  // ---------- mode toggle ----------
  const NOTES = { a: "Tap list: just the checklist. The filled form appears when you tap “Make PDF”.", b: "Live preview: the form updates as you tap and jumps to the spot you just marked." };
  $("mode").addEventListener("click", e => {
    const b = e.target.closest("button"); if (!b) return; mode = b.dataset.v;
    $("mode").querySelectorAll("button").forEach(x => x.classList.toggle("on", x === b));
    document.body.classList.toggle("mode-a", mode === "a"); document.body.classList.toggle("mode-b", mode === "b");
    $("modeNote").textContent = NOTES[mode];
    if (mode === "b") schedulePreview(null);
  });
  if (/[?&]view=b\b/.test(location.search)) $("mode").querySelector('[data-v="b"]').click();

  // ---------- PDF ----------
  let libs = null;
  const loadScript = src => new Promise((res, rej) => { const s = document.createElement("script"); s.src = src; s.onload = res; s.onerror = () => rej(new Error("load")); document.head.appendChild(s); });
  function loadLibs() {
    if (!libs) libs = Promise.all([
      window.PDFLib ? 0 : loadScript("/static/js/pdf-lib.min.js"),
      window.fontkit ? 0 : loadScript("/static/js/fontkit.umd.min.js"),
      fetch("/static/checklist/form.pdf", { cache: "no-store" }).then(r => { if (!r.ok) throw new Error(r.status === 401 ? "auth" : "form"); return r.arrayBuffer(); }),
      fetch("/static/fcs/Caveat-Medium.ttf").then(r => { if (!r.ok) throw new Error("font"); return r.arrayBuffer(); }),
    ]).then(([, , form, font]) => ({ form, font })).catch(e => { libs = null; throw e; });
    return libs;
  }
  setTimeout(() => loadLibs().catch(() => {}), 1500); // warm up quietly
  function msg(t) { const m = $("msg"); if (!t) { m.classList.add("hide"); return; } m.textContent = t; m.classList.remove("hide"); m.scrollIntoView({ behavior: "smooth", block: "center" }); }
  let lastPdf = null;
  $("gen").addEventListener("click", async () => {
    msg("");
    if (!(st.header.deceased || "").trim()) { msg("Enter the deceased’s name first — it goes in the file name."); $("h_deceased").focus(); return; }
    if (!(st.initials || "").trim()) { msg("Enter your initials first — they go next to every date."); $("ini").focus(); return; }
    const btn = $("gen"); btn.disabled = true; const old = btn.innerHTML; btn.innerHTML = '<span class="spin"></span> Making PDF…';
    try {
      const { form, font } = await loadLibs();
      const out = await CK.makePdf(MAP, st, form.slice(0), font.slice(0));
      lastPdf = out; await fontReady; showResult(out);
    } catch (e) {
      msg(e && e.message === "auth" ? "You’re logged out. Reload the page and enter the password." : "Couldn’t make the PDF. Check your connection and try again.");
    } finally { btn.disabled = false; btn.innerHTML = old; }
  });
  function showResult(out) {
    const r = $("result");
    const pages = mode === "a" ? `<div class="res-pages">${[1, 2].map(n => `<div class="pagebox"><img src="/static/checklist/page-${n}.png" alt="Filled page ${n}"><svg viewBox="0 0 612 792" preserveAspectRatio="none">${CK.overlaySvg(MAP, st, n, measure)}</svg></div>`).join("")}</div>` : "";
    r.innerHTML = `<div class="card sec-card res-card"><h3>Your PDF</h3><p class="fname">${esc(out.name)}</p>
      <div class="bigbtns"><button type="button" id="share">Share / Print</button><button type="button" class="sec" id="dl">Download</button></div>${pages}</div>`;
    r.classList.remove("hide");
    $("dl").onclick = () => download(out);
    $("share").onclick = () => share(out);
    r.scrollIntoView({ behavior: "smooth", block: "start" });
  }
  function download(out) {
    const url = URL.createObjectURL(new Blob([out.bytes], { type: "application/pdf" }));
    const a = document.createElement("a"); a.href = url; a.download = out.name; document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }
  async function share(out) {
    const file = new File([out.bytes], out.name, { type: "application/pdf" });
    if (navigator.canShare && navigator.canShare({ files: [file] })) {
      // Files only: with a title/text/url alongside, iOS hands some apps (Gmail) the text instead of the PDF.
      try { await navigator.share({ files: [file] }); } catch (e) { if (e.name !== "AbortError") download(out); }
    } else download(out);
  }

  // ---------- new case ----------
  $("reset").addEventListener("click", () => {
    if (dirty && !confirm("Clear this checklist and start a new case? (Your initials stay.)")) return;
    const ini = st.initials; st = fresh(); st.initials = ini; dirty = false;
    document.querySelectorAll("[data-h]").forEach(i => { i.value = ""; delete i.dataset.datePrev; });
    document.querySelectorAll("#sections input, #sections textarea").forEach(i => i.value = "");
    Object.keys(ITEMS).forEach(paintItem); paintCounts();
    $("result").classList.add("hide"); $("result").innerHTML = ""; msg("");
    if (mode === "b") schedulePreview(null);
    window.scrollTo({ top: 0, behavior: "smooth" });
  });
  window.addEventListener("beforeunload", e => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });
  paintCounts();
  window.__ck = { get state() { return st; }, MAP };
})();
