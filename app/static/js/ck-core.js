/* Digital Checklist core: turns the tap-list state into drawing ops on the original form, then draws
   them either into the PDF (pdf-lib) or into an SVG overlay for the on-screen preview. Both use the
   same coordinates (points, top-left origin) from map.js, so the preview matches the PDF. Nothing is
   sent anywhere or stored. */
(function (g) {
  "use strict";
  const INK = "#1a2a6c";
  const CIRCLES = [
    "M 58 7 C 97 5, 114 23, 111 41 C 108 63, 80 74, 50 71 C 18 68, 6 51, 9 31 C 12 12, 30 8, 58 7",
    "M 61 8 C 99 9, 113 27, 109 44 C 105 65, 76 74, 46 70 C 16 66, 6 48, 11 28 C 16 11, 35 7, 61 8",
    "M 55 6 C 93 4, 115 21, 113 40 C 111 61, 84 75, 52 73 C 20 71, 5 53, 8 33 C 11 14, 28 8, 55 6",
    "M 63 9 C 95 6, 112 24, 110 42 C 107 64, 78 73, 48 70 C 17 67, 7 49, 12 29 C 17 12, 37 10, 63 9",
    "M 57 8 C 98 11, 113 28, 108 45 C 103 66, 74 73, 44 69 C 15 65, 7 46, 12 27 C 17 10, 33 6, 57 8"];
  const CHECKS = [
    "M 3.2 14.2 C 5.2 16.4, 8.6 21.6, 11 24.2 C 13.2 14.5, 19.4 7.2, 27.2 2.4",
    "M 2.6 13.4 C 5.0 15.8, 9.0 22.4, 11.4 24.8 C 13.6 13.8, 20.2 6.6, 27.6 1.8",
    "M 3.6 13.8 C 6.0 16.8, 8.2 20.6, 10.6 23.6 C 13.0 14.8, 18.8 8.0, 26.4 3.0",
    "M 2.8 14.8 C 4.8 16.6, 8.8 22.2, 11.2 24.4 C 13.8 13.2, 20.8 6.0, 27.8 2.0"];
  function hash(s) { let a = 1, c = 0; for (let i = 0; i < s.length; i++) { a = (a + s.charCodeAt(i)) % 65521; c = (c + a) % 65521; } return ((c << 16) | a) >>> 0; }
  // Map an SVG path drawn in a vw x vh box onto a box in page points (absolute coordinates).
  function fitPath(d, vw, vh, x0, y0, w, h) {
    let i = 0;
    return d.replace(/-?\d+(?:\.\d+)?/g, n => { const v = parseFloat(n); const out = (i++ % 2 === 0) ? x0 + v / vw * w : y0 + v / vh * h; return out.toFixed(2); });
  }
  const BASE = 10.5, MIN = 6.2;
  function fit(measure, str, maxW, size) { let s = size || BASE; while (s > MIN && measure(str, s) > maxW) s -= 0.25; return s; }

  /* DOB / DOD: typed digits get "/" slashes, e.g. 09131943 -> 09/13/1943. A 2-digit year
     (091343 -> 09/13/43) is kept as typed. Dates already written with "/" (9/13/1943, 6/2/38)
     keep their parts; "-" or "." separators become "/"; an ISO 1943-09-13 becomes 09/13/1943.
     Anything that isn't a date (letters, etc.) is left alone. */
  function formatHeaderDate(raw) {
    const s = String(raw == null ? "" : raw).trim();
    if (!s || /[^\d\s\/.\-]/.test(s)) return String(raw == null ? "" : raw);
    const iso = /^(\d{4})[-\/.](\d{1,2})[-\/.](\d{1,2})$/.exec(s);
    if (iso) return `${iso[2].padStart(2, "0")}/${iso[3].padStart(2, "0")}/${iso[1]}`;
    const parts = ["", "", ""], widths = [2, 2, 4];
    let i = 0, ended = false; // ended: the current part was closed by a separator the user typed
    for (const ch of s) {
      if (/\d/.test(ch)) {
        if (ended) { i++; ended = false; }
        while (i < 3 && parts[i].length >= widths[i]) i++;
        if (i > 2) break;
        parts[i] += ch;
      } else if (ch === "/" || ch === "-" || ch === ".") {
        if (i < 2 && (parts[i] || ended)) { if (ended) i++; ended = true; }
      }
    }
    let out = parts[0];
    if (parts[1] || parts[2] || (ended && i === 0)) out += "/" + parts[1];   // keep a "/" the user just typed
    if (parts[2] || (ended && i === 1)) out += "/" + parts[2];
    return out;
  }

  function todayStr(d) { d = d || new Date(); return `${d.getMonth() + 1}/${d.getDate()}/${String(d.getFullYear()).slice(-2)}`; }
  function surname(name) {
    const parts = String(name || "").replace(/[,]/g, " ").trim().split(/\s+/).filter(p => !/^(jr|sr|ii|iii|iv|v)\.?$/i.test(p));
    if (!parts.length) return "";
    if (/,/.test(name)) return String(name).split(",")[0].trim();
    return parts[parts.length - 1];
  }
  function fileName(st) {
    const sn = surname(st.header && st.header.deceased).replace(/[\\/:*?"<>|]+/g, "").trim();
    return sn ? `Checklist - ${sn}.pdf` : "Checklist.pdf";
  }

  /* ops: {t:'text',p,x,base,size,s} | {t:'path',p,d,w} ; anchor via x alignment already resolved */
  function buildOps(map, st, measure) {
    const ops = [], ini = (st.initials || "").trim();
    const stampStr = d => (ini ? ini + " " : "") + (d || "");
    const text = (p, x0, x1, base, s, align) => {
      s = String(s || "").trim(); if (!s) return;
      const size = fit(measure, s, x1 - x0);
      const w = measure(s, size);
      const x = align === "c" ? x0 + (x1 - x0 - w) / 2 : x0;
      ops.push({ t: "text", p, x, base, size, s });
    };
    const stampIn = (c, date, key) => {
      const s = stampStr(date); if (!s.trim()) return;
      const pad = 3.0; const size = fit(measure, s, c.x1 - c.x0 - pad * 2, 10);
      const w = measure(s, size), h = hash(key);
      const jitter = ((h % 5) - 2) * 0.2;
      ops.push({ t: "text", p: c.p, x: c.x0 + (c.x1 - c.x0 - w) / 2 + jitter, base: c.y1 - (c.y1 - c.y0 - size * 0.62) / 2 - 0.4, size, s });
    };
    const circle = (o, key) => {
      const i = hash(key) % CIRCLES.length, rx = o.rx, ry = o.ry;
      ops.push({ t: "path", p: o.p, d: fitPath(CIRCLES[i], 120, 80, o.cx - rx, o.cy - ry, rx * 2, ry * 2), w: 0.85 });
    };
    const check = (b, key) => {
      const i = hash(key) % CHECKS.length, s = (b.x1 - b.x0) * 1.45;
      ops.push({ t: "path", p: b.p, d: fitPath(CHECKS[i], 28, 28, b.x0 - 0.2, b.y1 - s + 0.4, s, s), w: 1.0 });
    };
    // header
    const H = st.header || {};
    for (const [k, slots] of Object.entries(map.header)) for (const b of slots) text(b.p, b.x0, b.x1, b.base, k === "dob" || k === "dod" ? formatHeaderDate(H[k]) : H[k]);
    for (const sec of map.sections) for (const it of sec.items) {
      const v = (st.items || {})[it.id] || {};
      if (it.fields) for (const f of it.fields) {
        const val = it.headerKey && f.k === "v" && !(v.f && v.f.v) ? H[it.headerKey] : (v.f || {})[f.k];
        text(f.p, f.x0, f.x1, f.base, val);
      }
      if (it.stamp && v.on) stampIn(it.stamp, v.date, it.id);
      if (it.yn && v.yn && it.yn[v.yn]) circle(it.yn[v.yn], it.id + v.yn);
      if (it.choice && v.choice) for (const o of it.choice.opts) if (v.choice.includes(o.v)) circle(o, it.id + o.v);
      if (it.kind === "merch") {
        const ch = String(v.charge || "").trim();
        if (ch) text(it.charge.p, it.charge.x0, it.charge.x1, it.charge.base, ch);
        // Ck. Req. is never filled in by this tool (someone else's job)
        for (const k of ["ord", "paid"]) { const c = (v.cols || {})[k]; if (c && c.on) stampIn(it.cols[k], c.date, it.id + k); }
      }
      if (it.kind === "box" && v.on) check(it.box, it.id);
      if (it.kind === "notes" && v.text) {
        const a = it.area, size = 10.5, maxW = a.x1 - a.x0; let y = a.y0 + 9.2;
        const lines = [];
        for (const para of String(v.text).split(/\n/)) {
          let cur = "";
          for (const w of para.split(/\s+/)) { const t = cur ? cur + " " + w : w; if (measure(t, size) > maxW && cur) { lines.push(cur); cur = w; } else cur = t; }
          lines.push(cur);
        }
        for (const ln of lines) { if (y > a.y1 - 1) break; if (ln.trim()) ops.push({ t: "text", p: a.p, x: a.x0, base: y, size, s: ln }); y += a.lh; }
      }
    }
    return ops;
  }

  async function makePdf(map, st, formBytes, fontBytes) {
    const { PDFDocument, rgb } = g.PDFLib;
    const doc = await PDFDocument.load(formBytes);
    doc.registerFontkit(g.fontkit);
    const font = await doc.embedFont(fontBytes, { subset: false, features: { calt: false, liga: false, clig: false, dlig: false, salt: false, kern: false } });
    const ink = rgb(0x1a / 255, 0x2a / 255, 0x6c / 255);
    const pages = doc.getPages();
    const ops = buildOps(map, st, (s, z) => font.widthOfTextAtSize(s, z));
    for (const o of ops) {
      const pg = pages[o.p - 1], H = pg.getHeight();
      if (o.t === "text") pg.drawText(o.s, { x: o.x, y: H - o.base, size: o.size, font, color: ink });
      else pg.drawSvgPath(o.d, { x: 0, y: H, borderColor: ink, borderWidth: o.w, borderLineCap: 1 });
    }
    const name = fileName(st);
    const sn = name.replace(/\.pdf$/, "");
    doc.setTitle(sn, { showInWindowTitleBar: true });
    doc.setSubject("NFSGI Case Record Checklist");
    doc.setAuthor("Funeral Buddy"); doc.setCreator("Funeral Buddy"); doc.setProducer("Funeral Buddy");
    doc.setCreationDate(new Date()); doc.setModificationDate(new Date());
    return { bytes: await doc.save(), name };
  }

  // On-screen: one SVG per page, viewBox in points, sitting over the page image.
  function overlaySvg(map, st, page, measure) {
    const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
    const ops = buildOps(map, st, measure).filter(o => o.p === page);
    return ops.map(o => o.t === "text"
      ? `<text x="${o.x.toFixed(2)}" y="${o.base.toFixed(2)}" font-size="${o.size}" fill="${INK}" font-family="CkCaveat">${esc(o.s)}</text>`
      : `<path d="${o.d}" fill="none" stroke="${INK}" stroke-width="${o.w}" stroke-linecap="round" stroke-linejoin="round"/>`).join("");
  }
  g.CK = { buildOps, makePdf, overlaySvg, fileName, surname, todayStr, formatHeaderDate };
})(typeof window !== "undefined" ? window : globalThis);
