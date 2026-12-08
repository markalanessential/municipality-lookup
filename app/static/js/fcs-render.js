/* First Call Sheet renderer — runs entirely in the browser. Port of first-call-sheet/generate.py.
   Nothing here touches the network except loading the (case-free) template/CSS/font, and nothing is stored. */
(function (global) {
  "use strict";
  const CIRCLE_PATHS = [
    "M 58 7 C 97 5, 114 23, 111 41 C 108 63, 80 74, 50 71 C 18 68, 6 51, 9 31 C 12 12, 30 8, 58 7",
    "M 61 8 C 99 9, 113 27, 109 44 C 105 65, 76 74, 46 70 C 16 66, 6 48, 11 28 C 16 11, 35 7, 61 8",
    "M 55 6 C 93 4, 115 21, 113 40 C 111 61, 84 75, 52 73 C 20 71, 5 53, 8 33 C 11 14, 28 8, 55 6",
    "M 63 9 C 95 6, 112 24, 110 42 C 107 64, 78 73, 48 70 C 17 67, 7 49, 12 29 C 17 12, 37 10, 63 9",
    "M 57 8 C 98 11, 113 28, 108 45 C 103 66, 74 73, 44 69 C 15 65, 7 46, 12 27 C 17 10, 33 6, 57 8"];
  const CIRCLE_STROKE = [3.0, 3.25, 2.85, 3.15, 2.95];
  const CIRCLE_TILT = [-3.2, -1.4, 2.6, 1.8, -2.4];
  const CHECK_PATHS = [
    "M 3.2 14.2 C 5.2 16.4, 8.6 21.6, 11 24.2 C 13.2 14.5, 19.4 7.2, 27.2 2.4",
    "M 2.6 13.4 C 5.0 15.8, 9.0 22.4, 11.4 24.8 C 13.6 13.8, 20.2 6.6, 27.6 1.8",
    "M 3.6 13.8 C 6.0 16.8, 8.2 20.6, 10.6 23.6 C 13.0 14.8, 18.8 8.0, 26.4 3.0",
    "M 2.8 14.8 C 4.8 16.6, 8.8 22.2, 11.2 24.4 C 13.8 13.2, 20.8 6.0, 27.8 2.0"];
  const CHECK_STROKE = [2.35, 2.55, 2.25, 2.45];

  function adler32(str) {
    const b = new TextEncoder().encode(str); let a = 1, c = 0;
    for (let i = 0; i < b.length; i++) { a = (a + b[i]) % 65521; c = (c + a) % 65521; }
    return ((c << 16) | a) >>> 0;
  }
  const esc = v => String(v == null ? "" : v).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&#x27;");
  const pick = (key, seq) => seq[adler32(key) % seq.length];
  const sizeClass = w => (w.length <= 2 ? "short" : w.length <= 4 ? "mid" : "long");
  const circleSvg = key => { const i = adler32(key) % CIRCLE_PATHS.length;
    return `<svg class="circ" viewBox="0 0 120 80" preserveAspectRatio="none" aria-hidden="true"><path d="${CIRCLE_PATHS[i]}" fill="none" stroke="#1a2a6c" stroke-width="${CIRCLE_STROKE[i]}" stroke-linecap="round" stroke-linejoin="round"/></svg>`; };
  const checkSvg = key => { const i = adler32(key) % CHECK_PATHS.length;
    return `<svg class="ck" viewBox="0 0 28 28" aria-hidden="true"><path d="${CHECK_PATHS[i]}" fill="none" stroke="#1a2a6c" stroke-width="${CHECK_STROKE[i]}" stroke-linecap="round" stroke-linejoin="round"/></svg>`; };

  const FIT_JS = `<script>(function(){function fit(){document.querySelectorAll('.v').forEach(function(el){var parent=el.parentElement;if(!parent)return;if(el.closest('.dt'))return;var maxW=parent.clientWidth-2;if(maxW<=0)return;var size=parseFloat(getComputedStyle(el).fontSize);var min=8;el.style.whiteSpace='nowrap';while(el.scrollWidth>maxW&&size>min){size-=0.25;el.style.fontSize=size+'px';}});document.body.setAttribute('data-fitted','1');}if(document.fonts&&document.fonts.ready)document.fonts.ready.then(fit);else window.addEventListener('load',fit);})();<\/script>`;

  let assets = null;
  async function loadAssets() {
    if (assets) return assets;
    const [tpl, css, font] = await Promise.all([
      fetch("/static/fcs/template.html").then(r => r.text()),
      fetch("/static/fcs/style.css").then(r => r.text()),
      fetch("/static/fcs/Caveat-Medium.ttf").then(r => r.arrayBuffer())]);
    let bin = ""; const u8 = new Uint8Array(font);
    for (let i = 0; i < u8.length; i += 0x8000) bin += String.fromCharCode.apply(null, u8.subarray(i, i + 0x8000));
    const faceCss = "@font-face{font-family:'Caveat';font-style:normal;font-weight:400 700;font-display:block;src:url(data:font/ttf;base64," + btoa(bin) + ") format('truetype');}\n";
    assets = { tpl: tpl.replace(/<!--[\s\S]*?-->/g, ""), css, faceCss };
    return assets;
  }

  /* Fill the template tokens. Returns {css, body (page markup), title}. */
  function fill(tpl, data) {
    const checklist = data.checklist || {};
    let notes = data.notes || [];
    if (typeof notes === "string") notes = notes.split("\n");
    notes = Array.from(notes).concat(["", "", "", ""]);
    const text = (m, key, opts) => {
      const val = esc(data[key]); let style = "", cls = "b";
      (opts || "").split("|").filter(Boolean).forEach(o => {
        const i = o.indexOf("="), k = o.slice(0, i), v = o.slice(i + 1);
        if (k === "g") style = `flex:${v} 1 0`; else if (k === "w") { style = `width:${v}`; cls = "b fx"; } });
      return `<span class="${cls}" style="${style}">${val ? `<span class="v">${val}</span>` : ""}</span>`; };
    const date = (m, key) => {
      const raw = data[key] || "";
      let parts = raw ? String(raw).split(/[\/\-.]/).map(p => p.trim()) : [];
      parts = parts.concat(["", "", ""]).slice(0, 3);
      const segs = parts.map((p, i) => `<span class="b${i === 2 ? " y" : ""}">${p ? `<span class="v">${esc(p)}</span>` : ""}</span>`);
      return '<span class="dt">' + segs.join('<span class="sl">/</span>') + "</span>"; };
    const choice = (m, key, optstr) => {
      const sel = String(data[key] || "").trim().toLowerCase();
      const out = optstr.split("|").map(o => sel === o.toLowerCase()
        ? `<span class="o sel ${sizeClass(o)}" style="--tilt:${pick(key, CIRCLE_TILT)}deg">${esc(o)}${circleSvg(key)}</span>`
        : `<span class="o">${esc(o)}</span>`);
      return '<span class="ch">' + out.join('<span class="sep">/</span>') + "</span>"; };
    const box = (m, key) => checklist[key] ? `<span class="sq on">${checkSvg(key)}</span>` : '<span class="sq"></span>';
    const note = (m, i) => `<span class="b">${notes[+i] ? `<span class="v">${esc(notes[+i])}</span>` : ""}</span>`;
    const inline = (m, key) => { const v = esc(data[key]); return `<span class="inl">${v ? `<span class="v">${v}</span>` : ""}</span>`; };
    return tpl.replace(/\{\{t:(\w+)((?:\|[^}]*)?)\}\}/g, text).replace(/\{\{d:(\w+)\}\}/g, date)
      .replace(/\{\{c:(\w+)\|([^}]*)\}\}/g, choice).replace(/\{\{k:(\w+)\}\}/g, box)
      .replace(/\{\{n:(\d)\}\}/g, note).replace(/\{\{i:(\w+)\}\}/g, inline);
  }

  /* Full HTML document (same as generate.py output) — used for the hidden layout iframe. */
  async function buildDoc(data) {
    const a = await loadAssets();
    let html = fill(a.tpl, data);
    const nm = (data.deceased_name || "").trim();
    if (nm) html = html.replace("<title>First Call Sheet", "<title>First Call Sheet - " + esc(nm));
    return html.replace("/*CSS*/", () => a.faceCss + a.css).replace("/*BODYCLASS*/", "").replace("</body>", () => FIT_JS + "</body>");
  }

  function waitFrame(frame) {
    return new Promise((res, rej) => {
      const t0 = Date.now();
      (function poll() {
        const d = frame.contentDocument;
        if (d && d.body && d.body.getAttribute("data-fitted") === "1") return res(d);
        if (Date.now() - t0 > 8000) return rej(new Error("layout timed out"));
        setTimeout(poll, 40);
      })();
    });
  }

  function loadImg(url) {
    return new Promise((res, rej) => { const im = new Image(); im.onload = () => res(im); im.onerror = () => rej(new Error("image render failed")); im.src = url; });
  }

  const W = 816, H = 1056, SCALE = 2550 / 816; // 300 dpi letter

  /* Lay the sheet out in a hidden iframe (exact browser layout + shrink-to-fit), then rasterize at 300 dpi. */
  async function rasterize(data) {
    const html = await buildDoc(data);
    const frame = document.createElement("iframe");
    frame.setAttribute("aria-hidden", "true");
    frame.style.cssText = `position:fixed;left:-20000px;top:0;width:${W}px;height:${H}px;border:0;visibility:hidden`;
    frame.srcdoc = html;
    document.body.appendChild(frame);
    try {
      const doc = await waitFrame(frame);
      const a = await loadAssets();
      const ser = new XMLSerializer();
      let page = "";
      doc.querySelectorAll("body > .page").forEach(p => { page += ser.serializeToString(p); });
      // iframe doc used html/body selectors; inside the SVG image the wrapper div plays that role
      const css = (a.faceCss + a.css).replace(/:root/g, ".fcs").replace(/html,\s*body\s*\{/g, ".fcs{").replace(/(^|\})\s*body\s*\{/g, "$1.fcs{");
      const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"><foreignObject x="0" y="0" width="${W}" height="${H}"><div xmlns="http://www.w3.org/1999/xhtml" class="fcs" style="width:${W}px;height:${H}px"><style>${css}</style>${page}</div></foreignObject></svg>`;
      const url = "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(W * SCALE); canvas.height = Math.round(H * SCALE);
      const ctx = canvas.getContext("2d");
      // Two passes: the first lets the embedded font decode (Safari/Chrome can paint the first frame with a fallback font).
      for (let pass = 0; pass < 2; pass++) {
        const im = await loadImg(url);
        ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, canvas.width, canvas.height);
        ctx.drawImage(im, 0, 0, canvas.width, canvas.height);
        if (pass === 0) await new Promise(r => setTimeout(r, 120));
      }
      const jpeg = await new Promise(r => canvas.toBlob(r, "image/jpeg", 0.93));
      return { canvas, jpeg, width: canvas.width, height: canvas.height };
    } finally { frame.remove(); }
  }

  /* ---- minimal PDF writer: one US-Letter page with the JPEG full-bleed + document title ---- */
  function utf16hex(s) { let h = "FEFF"; for (let i = 0; i < s.length; i++) h += s.charCodeAt(i).toString(16).padStart(4, "0"); return "<" + h + ">"; }
  async function makePdf(jpegBlob, w, h, title) {
    const jpeg = new Uint8Array(await jpegBlob.arrayBuffer());
    const enc = new TextEncoder(); const parts = []; const offsets = []; let len = 0;
    const push = b => { const u = typeof b === "string" ? enc.encode(b) : b; parts.push(u); len += u.length; };
    const obj = (n, body) => { offsets[n] = len; push(`${n} 0 obj\n`); push(body); push("\nendobj\n"); };
    push("%PDF-1.4\n%\xE2\xE3\xCF\xD3\n");
    obj(1, "<< /Type /Catalog /Pages 2 0 R >>");
    obj(2, "<< /Type /Pages /Kids [3 0 R] /Count 1 >>");
    obj(3, "<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /XObject << /Im0 5 0 R >> >> /Contents 4 0 R >>");
    const content = "q 612 0 0 792 0 0 cm /Im0 Do Q";
    obj(4, `<< /Length ${content.length} >>\nstream\n${content}\nendstream`);
    offsets[5] = len; push(`5 0 obj\n<< /Type /XObject /Subtype /Image /Width ${w} /Height ${h} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.length} >>\nstream\n`);
    push(jpeg); push("\nendstream\nendobj\n");
    obj(6, `<< /Title ${utf16hex(title)} /Producer (Funeral Buddy) >>`);
    const xref = len;
    push("xref\n0 7\n0000000000 65535 f \n");
    for (let i = 1; i <= 6; i++) push(String(offsets[i]).padStart(10, "0") + " 00000 n \n");
    push(`trailer\n<< /Size 7 /Root 1 0 R /Info 6 0 R >>\nstartxref\n${xref}\n%%EOF\n`);
    return new Blob(parts, { type: "application/pdf" });
  }

  global.FCS = { rasterize, makePdf, buildDoc, fill, loadAssets };
})(window);
