/* Contract Needs interactive page: multi-file autofill (photos, schedules, file folders, checklist PDFs),
   multi-case switcher, manual tap-and-fill (Circle = Needs Done, Slash = N/A), live preview, and PDF export. */
(function () {
  "use strict";
  const MAP = window.CONTRACT_NEEDS_MAP;
  const CN = window.CN;
  const $ = id => document.getElementById(id);

  const SECTIONS = [
    {
      title: "Services & Clergy",
      ids: ["verify_clergy", "contact_cemetery", "assign_staff", "clergy_record", "hairdresser"],
    },
    {
      title: "Merchandise & Equipment",
      ids: ["order_urn", "engraving", "order_casket", "order_vault", "order_limo", "order_hearse", "cemetery_equip", "order_flowers"],
    },
    {
      title: "Military & Benefits",
      ids: ["military_honors", "flag_app", "va_marker", "ss_form"],
    },
    {
      title: "Obituary, Memorial & Paperwork",
      ids: ["obit_paper", "obit_online", "memorial_package", "prayer_cards_dvd", "tukios_link", "notify_dr_dc", "complete_dc", "file_dc"],
    },
    {
      title: "Gratuities",
      ids: ["gratuities"],
    },
  ];

  const ITEM_BY_ID = {};
  for (const it of MAP.items) ITEM_BY_ID[it.id] = it;

  function freshCase() {
    return {
      header: {
        deceased: "", case_number: "",
        ch_day: "", ch_time: "", ch_arrival: "", ch_location: "",
        fs_day: "", fs_time: "", fs_arrival: "", fs_location: "",
        graveside: "",
      },
      items: {},
      dropoff: "",
      summary_note: "",
      done: false,
    };
  }

  let batch = [freshCase()];
  let activeIdx = 0;
  let dirty = false;
  let mode = "a";
  let stagedFiles = []; // { name, isPdf, dataUrl }
  let pdfBytesP = null, fontBytesP = null;

  function cur() { return batch[activeIdx]; }
  function itemState(id) {
    const c = cur();
    if (!c.items[id]) c.items[id] = { status: "none", text: "", subs: [], reason: "" };
    return c.items[id];
  }

  function msg(text, bad) {
    const el = $("msg");
    if (!text) { el.className = "msg hide"; el.textContent = ""; return; }
    el.className = "msg" + (bad ? " bad" : "");
    el.textContent = text;
  }

  // ---------- Measure helper for SVG live preview ----------
  let measureCtx = null;
  function measure(str, size) {
    if (!measureCtx) {
      const c = document.createElement("canvas");
      measureCtx = c.getContext("2d");
    }
    measureCtx.font = `${size}px CkCaveat, cursive`;
    return measureCtx.measureText(str).width;
  }

  let pvTimer = null;
  function schedulePreview() {
    if (pvTimer) cancelAnimationFrame(pvTimer);
    pvTimer = requestAnimationFrame(() => {
      pvTimer = null;
      const svg = $("pvSvg");
      if (svg) svg.innerHTML = CN.overlaySvg(MAP, cur(), measure);
    });
  }

  // ---------- Build checklist sections DOM ----------
  function buildSections() {
    const host = $("sections");
    host.innerHTML = SECTIONS.map((sec, si) => {
      const rows = sec.ids.map(id => {
        const it = ITEM_BY_ID[id];
        const hasSub = (it.subs && it.subs.length) || (it.lines && it.lines.length);
        let subHtml = "";
        if (hasSub) {
          const chips = (it.subs || []).map(sb =>
            `<button type="button" class="sub-chip" data-sub-item="${id}" data-sub="${sb.id}">${sb.label}</button>`
          ).join("");
          let inp = "";
          if (it.lines && it.lines.length > 1) {
            inp = `<textarea data-it-text="${id}" placeholder="${it.placeholder || ""}" rows="2"></textarea>`;
          } else if (it.lines && it.lines.length === 1) {
            inp = `<input type="text" data-it-text="${id}" placeholder="${it.placeholder || ""}" autocomplete="off">`;
          }
          subHtml = `<div class="cn-sub">${chips}${inp}</div>`;
        }
        return `<div class="cn-it" id="row_${id}" data-id="${id}">
          <div class="cn-row">
            <div class="cn-tap" data-toggle-need="${id}" role="button" tabindex="0" aria-label="Circle ${it.label}">
              <span class="cn-dot" aria-hidden="true">○</span>
              <div class="cn-txt">
                <div class="cn-lbl">${it.label}</div>
                <div class="cn-reason hide" id="rsn_${id}"></div>
              </div>
            </div>
            <div class="cn-btns"><button type="button" class="done-btn" data-toggle-done="${id}" aria-label="Check completed for ${it.label}" title="Completed (checkmark)">✓</button><button type="button" class="na-btn" data-toggle-na="${id}" aria-label="Slash N/A for ${it.label}">/ N/A</button></div>
          </div>
          ${subHtml}
        </div>`;
      }).join("");
      return `<div class="card ck-sec" data-sec="${si}"><h3>${sec.title} <span class="cnt" id="cnt_${si}">0</span></h3>${rows}</div>`;
    }).join("");
  }

  function paintItem(id) {
    const row = $("row_" + id);
    if (!row) return;
    const is = itemState(id);
    row.classList.toggle("need", is.status === "need");
    row.classList.toggle("done", is.status === "done");
    row.classList.toggle("na", is.status === "na");
    const dot = row.querySelector(".cn-dot");
    if (dot) dot.textContent = is.status === "done" ? "✓" : "○";
    const rsn = $("rsn_" + id);
    if (rsn) {
      if (is.reason && (is.status !== "none" || is.text)) {
        rsn.textContent = is.reason;
        rsn.classList.remove("hide");
      } else {
        rsn.textContent = "";
        rsn.classList.add("hide");
      }
    }
    const inp = row.querySelector(`[data-it-text="${id}"]`);
    if (inp && inp.value !== (is.text || "")) inp.value = is.text || "";
    row.querySelectorAll(`[data-sub-item="${id}"]`).forEach(btn => {
      btn.classList.toggle("on", (is.subs || []).includes(btn.dataset.sub));
    });
  }

  function paintCounts() {
    SECTIONS.forEach((sec, si) => {
      let needCnt = 0, doneCnt = 0, naCnt = 0;
      for (const id of sec.ids) {
        const st = (cur().items[id] && cur().items[id].status) || "none";
        if (st === "need") needCnt++;
        else if (st === "done") doneCnt++;
        else if (st === "na") naCnt++;
      }
      const el = $("cnt_" + si);
      if (el) {
        const parts = [];
        if (needCnt) parts.push(`${needCnt} circled`);
        if (doneCnt) parts.push(`${doneCnt} ✓`);
        if (naCnt) parts.push(`${naCnt} N/A`);
        el.textContent = parts.length ? parts.join(" · ") : "0";
      }
    });
  }

  function paintCaseBar() {
    const bar = $("caseBar");
    const c = cur();
    const sumEl = $("caseSummary");
    if (batch.length <= 1) {
      if (c.summary_note) {
        bar.classList.remove("hide");
        $("caseBarHd").textContent = "Autofill summary";
        $("casePills").innerHTML = "";
        sumEl.textContent = c.summary_note;
        sumEl.classList.remove("hide");
      } else {
        bar.classList.add("hide");
      }
      return;
    }
    bar.classList.remove("hide");
    $("caseBarHd").textContent = `${batch.length} cases from upload — tap a name to switch`;
    $("casePills").innerHTML = batch.map((cs, i) => {
      const nm = (cs.header.deceased || `Case ${i + 1}`).trim();
      const ck = cs.done ? '<span class="ck" title="PDF generated">✓</span>' : "";
      return `<button type="button" class="case-pill${i === activeIdx ? " on" : ""}" data-case-idx="${i}">${i + 1}. ${nm.replace(/</g, "&lt;")} ${ck}</button>`;
    }).join("");
    if (c.summary_note) {
      sumEl.textContent = c.summary_note;
      sumEl.classList.remove("hide");
    } else {
      sumEl.classList.add("hide");
    }
  }

  function loadActiveCase() {
    const c = cur();
    document.querySelectorAll("[data-h]").forEach(inp => {
      inp.value = c.header[inp.dataset.h] || "";
    });
    $("dropoff").value = c.dropoff || "";
    for (const it of MAP.items) paintItem(it.id);
    paintCounts();
    paintCaseBar();
    $("result").classList.add("hide");
    $("result").innerHTML = "";
    schedulePreview();
  }

  // ---------- Event wiring: Header, Dropoff, Items ----------
  document.querySelectorAll("[data-h]").forEach(inp => {
    inp.addEventListener("input", () => {
      cur().header[inp.dataset.h] = inp.value;
      dirty = true;
      if (inp.dataset.h === "deceased" && batch.length > 1) paintCaseBar();
      schedulePreview();
    });
  });

  $("dropoff").addEventListener("input", () => {
    cur().dropoff = $("dropoff").value;
    dirty = true;
    schedulePreview();
  });

  $("sections").addEventListener("click", e => {
    const doneBtn = e.target.closest("[data-toggle-done]");
    if (doneBtn) {
      const id = doneBtn.dataset.toggleDone;
      const is = itemState(id);
      is.status = is.status === "done" ? "none" : "done";
      is.reason = "";
      dirty = true;
      paintItem(id); paintCounts(); schedulePreview();
      return;
    }
    const naBtn = e.target.closest("[data-toggle-na]");
    if (naBtn) {
      const id = naBtn.dataset.toggleNa;
      const is = itemState(id);
      is.status = is.status === "na" ? "none" : "na";
      if (is.status === "none") is.reason = "";
      dirty = true;
      paintItem(id); paintCounts(); schedulePreview();
      return;
    }
    const subBtn = e.target.closest("[data-sub-item]");
    if (subBtn) {
      const id = subBtn.dataset.subItem;
      const sub = subBtn.dataset.sub;
      const is = itemState(id);
      const idx = is.subs.indexOf(sub);
      if (idx >= 0) is.subs.splice(idx, 1);
      else is.subs.push(sub);
      if (is.subs.length > 0) is.status = "need";
      dirty = true;
      paintItem(id); paintCounts(); schedulePreview();
      return;
    }
    const tap = e.target.closest("[data-toggle-need]");
    if (tap) {
      const id = tap.dataset.toggleNeed;
      const is = itemState(id);
      is.status = is.status === "need" ? "none" : "need";
      if (is.status === "none") is.reason = "";
      dirty = true;
      paintItem(id); paintCounts(); schedulePreview();
    }
  });

  $("sections").addEventListener("input", e => {
    const inp = e.target.closest("[data-it-text]");
    if (!inp) return;
    const id = inp.dataset.itText;
    const is = itemState(id);
    is.text = inp.value;
    if (inp.value.trim() && is.status === "none" && id !== "assign_staff") is.status = "need";
    dirty = true;
    paintItem(id); paintCounts(); schedulePreview();
  });

  $("casePills").addEventListener("click", e => {
    const btn = e.target.closest("[data-case-idx]");
    if (!btn) return;
    const idx = parseInt(btn.dataset.caseIdx, 10);
    if (idx >= 0 && idx < batch.length && idx !== activeIdx) {
      activeIdx = idx;
      loadActiveCase();
      msg("");
    }
  });

  // ---------- View mode (Tap list / Live preview) ----------
  function setMode(m) {
    mode = m;
    document.body.className = "mode-" + m;
    $("mode").querySelectorAll("button").forEach(b => b.classList.toggle("on", b.dataset.v === m));
    $("modeNote").textContent = m === "a"
      ? "Tap list: quick phone entry. The filled form appears when you tap “Make PDF”."
      : "Live preview: see your blue-ink circles, slashes, and notes on the exact form as you tap.";
    if (m === "b") schedulePreview();
  }
  $("mode").addEventListener("click", e => {
    const b = e.target.closest("button[data-v]");
    if (b) setMode(b.dataset.v);
  });

  // ---------- Multi-file picker (photos + PDFs) & Autofill ----------
  function readAsDataUrl(file) {
    return new Promise((res, rej) => {
      const fr = new FileReader();
      fr.onload = () => res(fr.result);
      fr.onerror = () => rej(new Error("Couldn’t read " + file.name));
      fr.readAsDataURL(file);
    });
  }

  function renderChips() {
    const box = $("upChips");
    if (!stagedFiles.length) {
      box.innerHTML = "";
      box.classList.add("hide");
      return;
    }
    box.classList.remove("hide");
    box.innerHTML = stagedFiles.map((f, i) => {
      const thumb = f.isPdf
        ? '<span class="pdf-ic">PDF</span>'
        : `<img src="${f.dataUrl}" alt="${f.name.replace(/"/g, "&quot;")}">`;
      return `<div class="up-chip">${thumb}<span class="nm">${f.name.replace(/</g, "&lt;")}</span><button type="button" data-rm-file="${i}" aria-label="Remove ${f.name.replace(/"/g, "&quot;")}">×</button></div>`;
    }).join("");
  }

  $("pickBtn").addEventListener("click", () => $("cnFiles").click());
  $("cnFiles").addEventListener("change", async () => {
    const files = Array.from($("cnFiles").files || []);
    $("cnFiles").value = "";
    msg("");
    for (const f of files) {
      if (stagedFiles.length >= 8) { msg("Up to 8 files at a time.", true); break; }
      const isPdf = f.type === "application/pdf" || /\.pdf$/i.test(f.name);
      try {
        if (isPdf) {
          if (f.size > 10 * 1024 * 1024) { msg("That PDF is over 10 MB. Please use a smaller file.", true); continue; }
          const dataUrl = await readAsDataUrl(f);
          stagedFiles.push({ name: f.name || "Checklist.pdf", isPdf: true, dataUrl });
        } else {
          const dataUrl = await window.FBUI.compress(f, 2400, 0.88);
          stagedFiles.push({ name: f.name || "Photo.jpg", isPdf: false, dataUrl });
        }
        renderChips();
      } catch (err) {
        msg(err.message || "Couldn’t read that file.", true);
      }
    }
  });

  $("upChips").addEventListener("click", e => {
    const b = e.target.closest("[data-rm-file]");
    if (!b) return;
    stagedFiles.splice(parseInt(b.dataset.rmFile, 10), 1);
    renderChips();
  });

  const pg = new window.FBUI.Progress($("upPg"));

  $("autofillBtn").addEventListener("click", async () => {
    const note = $("upNote").value.trim();
    if (!stagedFiles.length && note.length < 5) {
      msg("Add at least one photo or checklist PDF (or type a quick note) first.", true);
      return;
    }
    msg("");
    const btn = $("autofillBtn");
    btn.disabled = true;
    pg.start(10, [
      { at: 0, text: "Reading uploaded photos & PDFs…" },
      { at: 3, text: "Matching names, schedule, and checklist items…" },
      { at: 7, text: "Marking items that apply…" },
    ]);
    try {
      const resp = await fetch("/api/contract-needs/autofill", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          files: stagedFiles.map(f => f.dataUrl),
          text: note,
        }),
      });
      const data = await resp.json().catch(() => ({}));
      if (!resp.ok) throw new Error(data.detail || "Autofill failed. Please try again.");
      const cases = Array.isArray(data.cases) ? data.cases : [];
      if (!cases.length) {
        pg.fail();
        msg("Couldn’t find any case details in those files. Try a clearer photo or fill in below.", true);
        return;
      }
      await pg.done();
      batch = cases.map(c => {
        const fc = freshCase();
        Object.assign(fc.header, c.header || {});
        for (const [iid, iv] of Object.entries(c.items || {})) {
          fc.items[iid] = {
            status: (iv.status === "need" || iv.status === "done" || iv.status === "na") ? iv.status : "none",
            text: iv.text || "",
            subs: Array.isArray(iv.subs) ? iv.subs.slice() : [],
            reason: iv.reason || "",
          };
        }
        fc.dropoff = c.dropoff || "";
        fc.summary_note = c.summary_note || "";
        return fc;
      });
      activeIdx = 0;
      dirty = true;
      loadActiveCase();
      msg(
        batch.length > 1
          ? `Autofilled ${batch.length} cases. Tap each name above to review and generate their PDF.`
          : "Autofilled! Review the circles, slashes, and blanks below, then tap Make PDF."
      );
    } catch (err) {
      pg.fail();
      msg(err.message || "Autofill failed.", true);
    } finally {
      btn.disabled = false;
    }
  });

  // ---------- PDF generation & sharing (file-only for iOS!) ----------
  function loadAssets() {
    if (!pdfBytesP) pdfBytesP = fetch("/static/contract-needs/form.pdf?v=4").then(r => r.arrayBuffer());
    if (!fontBytesP) fontBytesP = fetch("/static/fcs/Caveat-Medium.ttf").then(r => r.arrayBuffer());
    return Promise.all([pdfBytesP, fontBytesP]);
  }

  function download(out) {
    const url = URL.createObjectURL(new Blob([out.bytes], { type: "application/pdf" }));
    const a = document.createElement("a");
    a.href = url; a.download = out.name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 60000);
  }

  async function share(out) {
    const file = new File([out.bytes], out.name, { type: "application/pdf" });
    if (navigator.canShare && navigator.canShare({ files: [file] })) {
      // Files only: with a title/text/url alongside, iOS hands some apps (Gmail) the text instead of the PDF.
      try { await navigator.share({ files: [file] }); } catch (e) { if (e.name !== "AbortError") download(out); }
    } else {
      download(out);
    }
  }

  $("gen").addEventListener("click", async () => {
    const btn = $("gen");
    btn.disabled = true;
    msg("");
    try {
      const [pdfB, fontB] = await loadAssets();
      const out = await CN.makePdf(MAP, cur(), pdfB, fontB);
      cur().done = true;
      paintCaseBar();
      const svgInner = CN.overlaySvg(MAP, cur(), measure);
      const r = $("result");
      r.innerHTML = `<div class="card res-card">
        <h3>Ready: ${out.name.replace(/</g, "&lt;")}</h3>
        <div class="bigbtns">
          <button type="button" id="share">Share / Print</button>
          <button type="button" class="sec" id="dl">Download</button>
        </div>
        <div class="pv-frame-1" style="margin-top:14px">
          <img src="/static/contract-needs/page-1.png?v=4" alt="Contract Needs preview">
          <svg viewBox="0 0 ${MAP.page.w} ${MAP.page.h}" preserveAspectRatio="xMidYMid meet">${svgInner}</svg>
        </div>
      </div>`;
      r.classList.remove("hide");
      $("dl").onclick = () => download(out);
      $("share").onclick = () => share(out);
      r.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (err) {
      msg("Couldn’t build the PDF: " + (err.message || err), true);
    } finally {
      btn.disabled = false;
    }
  });

  $("reset").addEventListener("click", () => {
    if (dirty && !confirm("Clear this Contract Needs form and start fresh?")) return;
    batch = [freshCase()];
    activeIdx = 0;
    dirty = false;
    stagedFiles = [];
    renderChips();
    $("upNote").value = "";
    loadActiveCase();
    msg("");
    window.scrollTo({ top: 0, behavior: "smooth" });
  });

  window.addEventListener("beforeunload", e => {
    if (dirty) { e.preventDefault(); e.returnValue = ""; }
  });

  buildSections();
  loadActiveCase();
  if (document.fonts && document.fonts.ready) {
    document.fonts.ready.then(() => schedulePreview());
  }
  window.__cn = { get state() { return cur(); }, get batch() { return batch; }, MAP };
})();
