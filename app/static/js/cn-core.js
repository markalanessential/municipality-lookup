/* Contract Needs core: turns form state into handwritten blue-ink drawing ops (circles, slashes,
   handwritten blanks) over /static/contract-needs/form.pdf (pdf-lib) and live SVG preview. */
(function (g) {
  "use strict";
  const INK = "#1a2a6c";
  const CIRCLES = [
    "M 58 7 C 97 5, 114 23, 111 41 C 108 63, 80 74, 50 71 C 18 68, 6 51, 9 31 C 12 12, 30 8, 58 7",
    "M 61 8 C 99 9, 113 27, 109 44 C 105 65, 76 74, 46 70 C 16 66, 6 48, 11 28 C 16 11, 35 7, 61 8",
    "M 55 6 C 93 4, 115 21, 113 40 C 111 61, 84 75, 52 73 C 20 71, 5 53, 8 33 C 11 14, 28 8, 55 6",
    "M 63 9 C 95 6, 112 24, 110 42 C 107 64, 78 73, 48 70 C 17 67, 7 49, 12 29 C 17 12, 37 10, 63 9",
    "M 57 8 C 98 11, 113 28, 108 45 C 103 66, 74 73, 44 69 C 15 65, 7 46, 12 27 C 17 10, 33 6, 57 8",
  ];
  const CHECKS = [
    "M 3.2 14.2 C 5.2 16.4, 8.6 21.6, 11 24.2 C 13.2 14.5, 19.4 7.2, 27.2 2.4",
    "M 2.6 13.4 C 5.0 15.8, 9.0 22.4, 11.4 24.8 C 13.6 13.8, 20.2 6.6, 27.6 1.8",
    "M 3.6 13.8 C 6.0 16.8, 8.2 20.6, 10.6 23.6 C 13.0 14.8, 18.8 8.0, 26.4 3.0",
    "M 2.8 14.8 C 4.8 16.6, 8.8 22.2, 11.2 24.4 C 13.8 13.2, 20.8 6.0, 27.8 2.0",
  ];
  const SLASHES = [
    "M 2 14.5 C 34 11.8, 82 8.2, 118 5.8",
    "M 2 13.8 C 38 11.2, 79 9.0, 118 6.4",
    "M 3 15.0 C 32 12.2, 86 8.4, 117 5.5",
    "M 2 14.2 C 42 10.6, 80 8.8, 118 6.1",
    "M 3 13.6 C 36 11.5, 84 8.0, 117 6.2",
  ];

  function hash(s) {
    let a = 1, c = 0;
    for (let i = 0; i < s.length; i++) {
      a = (a + s.charCodeAt(i)) % 65521;
      c = (c + a) % 65521;
    }
    return ((c << 16) | a) >>> 0;
  }

  function fitPath(d, vw, vh, x0, y0, w, h) {
    let i = 0;
    return d.replace(/-?\d+(?:\.\d+)?/g, n => {
      const v = parseFloat(n);
      const out = (i++ % 2 === 0) ? x0 + (v / vw) * w : y0 + (v / vh) * h;
      return out.toFixed(2);
    });
  }

  const BASE = 12.2;
  const MIN = 7.4;

  function fit(measure, str, maxW, size) {
    let s = size || BASE;
    while (s > MIN && measure(str, s) > maxW) s -= 0.25;
    return s;
  }

  function surname(name) {
    const raw = String(name || "").trim();
    if (!raw) return "";
    if (/,/.test(raw)) return raw.split(",")[0].trim();
    const parts = raw.split(/\s+/).filter(p => !/^(jr|sr|ii|iii|iv|v)\.?$/i.test(p));
    return parts.length ? parts[parts.length - 1] : "";
  }

  function fileName(st) {
    const sn = surname(st && st.header && st.header.deceased).replace(/[\\/:*?"<>|]+/g, "").trim();
    return sn ? `Contract Needs - ${sn}.pdf` : "Contract Needs.pdf";
  }

  function wrapLines(text, lines, measure, size) {
    const out = [];
    const clean = String(text || "").replace(/\r\n?/g, "\n").trim();
    if (!clean || !lines || !lines.length) return out;
    const sz = size || BASE;
    const paragraphs = clean.split("\n").map(p => p.trim()).filter(Boolean);
    let li = 0;
    for (let pi = 0; pi < paragraphs.length && li < lines.length; pi++) {
      const words = paragraphs[pi].split(/\s+/);
      let wi = 0;
      while (wi < words.length && li < lines.length) {
        const ln = lines[li];
        const maxW = Math.max(20, ln.x1 - ln.x0 - 5);
        const isLast = li === lines.length - 1;
        if (isLast) {
          const rest = words.slice(wi).join(" ");
          const fs = fit(measure, rest, maxW, sz);
          out.push({ x: ln.x0, base: ln.base - 1.4, s: rest, size: fs });
          li++;
          break;
        }
        let cur = "";
        while (wi < words.length) {
          const cand = cur ? cur + " " + words[wi] : words[wi];
          if (measure(cand, sz) <= maxW) {
            cur = cand;
            wi++;
          } else {
            break;
          }
        }
        if (!cur) {
          // Word too wide for a short first line (e.g. drop-off line 0) -> try next line if wider
          if (li + 1 < lines.length && (lines[li + 1].x1 - lines[li + 1].x0) > maxW + 40) {
            li++;
            continue;
          }
          cur = words[wi++];
        }
        const fs = fit(measure, cur, maxW, sz);
        out.push({ x: ln.x0, base: ln.base - 1.4, s: cur, size: fs });
        li++;
      }
    }
    return out;
  }

  function buildOps(map, st, measure) {
    const ops = [];
    const hdr = (st && st.header) || {};
    const itemsState = (st && st.items) || {};

    // 1. Header / Service Plan blanks
    for (const [k, box] of Object.entries(map.blanks || {})) {
      const val = String(hdr[k] || "").trim();
      if (!val) continue;
      const maxW = Math.max(20, box.x1 - box.x0 - 4);
      const sz = fit(measure, val, maxW, k === "deceased" ? 13.0 : BASE);
      ops.push({ t: "text", x: box.x0 + 1, base: box.base - 1.4, s: val, size: sz });
    }

    // 2. Checklist items (circle for "need", slash for "na", plus any fill-in text)
    for (const item of (map.items || [])) {
      const is = itemsState[item.id] || {};
      const status = is.status || "none";
      const subs = Array.isArray(is.subs) ? is.subs : [];
      const h = hash(item.id + ":" + (hdr.deceased || ""));

      if (status === "need") {
        const pickedSubs = (item.subs || []).filter(sb => subs.includes(sb.id));
        if (pickedSubs.length > 0) {
          for (let j = 0; j < pickedSubs.length; j++) {
            const sb = pickedSubs[j];
            const padX = Math.max(6, (sb.x1 - sb.x0) * 0.14), padY = 3.0;
            const d = fitPath(
              CIRCLES[(h + j) % CIRCLES.length],
              120, 80,
              sb.x0 - padX, sb.y0 - padY,
              (sb.x1 - sb.x0) + padX * 2, (sb.y1 - sb.y0) + padY * 2
            );
            ops.push({ t: "path", d, w: 1.35 });
          }
        } else {
          const b = item.box;
          const padX = Math.max(9, (b.x1 - b.x0) * 0.085), padY = 3.2;
          const d = fitPath(
            CIRCLES[h % CIRCLES.length],
            120, 80,
            b.x0 - padX, b.y0 - padY,
            (b.x1 - b.x0) + padX * 2, (b.y1 - b.y0) + padY * 2
          );
          ops.push({ t: "path", d, w: 1.35 });
        }
      } else if (status === "done") {
        const b = item.box;
        const d = fitPath(
          CHECKS[h % CHECKS.length],
          30, 28,
          b.x0 - 13.0, b.y0 + 1.0,
          11.5, 10.5
        );
        ops.push({ t: "path", d, w: 1.55 });
      } else if (status === "na") {
        const b = item.box;
        const d = fitPath(
          SLASHES[h % SLASHES.length],
          120, 20,
          b.x0 - 2, b.y0,
          (b.x1 - b.x0) + 4, (b.y1 - b.y0)
        );
        ops.push({ t: "path", d, w: 1.55 });
      }

      if (item.lines && is.text && status !== "na") {
        for (const t of wrapLines(is.text, item.lines, measure, item.font_size || 11.8)) {
          ops.push({ t: "text", x: t.x, base: t.base, s: t.s, size: t.size });
        }
      }
    }

    // 3. Bottom family drop-off notes
    if (st && st.dropoff && map.dropoff_lines) {
      for (const t of wrapLines(st.dropoff, map.dropoff_lines, measure, 12.2)) {
        ops.push({ t: "text", x: t.x, base: t.base, s: t.s, size: t.size });
      }
    }

    return ops;
  }

  async function makePdf(map, st, pdfBytes, fontBytes) {
    const { PDFDocument, rgb } = g.PDFLib;
    const doc = await PDFDocument.load(pdfBytes);
    doc.registerFontkit(g.fontkit);
    const font = await doc.embedFont(fontBytes, { subset: false, features: { calt: false, liga: false, clig: false, dlig: false, salt: false, kern: false } });
    const measure = (s, sz) => font.widthOfTextAtSize(s, sz);
    const ink = rgb(26 / 255, 42 / 255, 108 / 255);
    const pg = doc.getPages()[0];
    const H = map.page.h;
    const ops = buildOps(map, st, measure);
    for (const o of ops) {
      if (o.t === "text") {
        pg.drawText(o.s, { x: o.x, y: H - o.base, size: o.size, font, color: ink });
      } else {
        pg.drawSvgPath(o.d, { x: 0, y: H, borderColor: ink, borderWidth: o.w, borderLineCap: 1 });
      }
    }
    const name = fileName(st);
    const sn = name.replace(/\.pdf$/, "");
    doc.setTitle(sn, { showInWindowTitleBar: true });
    doc.setSubject("Contract Needs");
    doc.setAuthor("Funeral Buddy");
    doc.setCreator("Funeral Buddy");
    doc.setProducer("Funeral Buddy");
    doc.setCreationDate(new Date());
    doc.setModificationDate(new Date());
    return { bytes: await doc.save(), name };
  }

  function overlaySvg(map, st, measure) {
    const esc = s => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;");
    const ops = buildOps(map, st, measure);
    return ops.map(o => o.t === "text"
      ? `<text x="${o.x.toFixed(2)}" y="${o.base.toFixed(2)}" font-size="${o.size}" fill="${INK}" font-family="CkCaveat">${esc(o.s)}</text>`
      : `<path d="${o.d}" fill="none" stroke="${INK}" stroke-width="${o.w}" stroke-linecap="round" stroke-linejoin="round"/>`
    ).join("");
  }

  g.CN = { buildOps, makePdf, overlaySvg, fileName, surname, wrapLines };
})(typeof window !== "undefined" ? window : globalThis);
