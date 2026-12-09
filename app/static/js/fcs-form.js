/* First Call Sheet form. Holds everything in memory only — no localStorage/cookies/network for case data. */
(function () {
  "use strict";
  const $ = id => document.getElementById(id);
  const S = {}; // all field values live here (memory only)
  const CL = {}; // checklist booleans

  // ---- schema: sections follow the printed sheet ----
  // type: text | tel | date | time (key + keyAmPm) | yn | pick (opts) | ssn | state
  const T = (k, l, w, o) => Object.assign({ k, l, w: w || "f", t: "text" }, o);
  const sections = [
    { h: "Call info", f: [
      T("funeral_home", "Funeral home"),
      { k: "call_date", l: "Call date", t: "date", w: "f" },
      { k: "call_time", ap: "call_ampm", l: "Time", t: "time", w: "f" },
      T("call_received_by", "Call received by"),
      T("caller_name", "Caller’s name", "h"), T("caller_relationship", "Relationship", "h"),
      T("caller_phone", "Phone number", "f", { t: "tel" })] },
    { h: "Deceased", f: [
      T("deceased_name", "Name of deceased"),
      { k: "dod", l: "Date of death", t: "date", w: "f" },
      { k: "dod_time", ap: "dod_ampm", l: "Time of death", t: "time", w: "f" },
      T("age", "Age", "t"), T("height", "Height", "t"), T("weight", "Weight", "t"),
      { k: "dob", l: "Date of birth", t: "date", w: "h" },
      { k: "ssn", l: "SS# (if known)", t: "ssn", w: "h" },
      { k: "sex", l: "Sex", t: "pick", o: ["Male", "Female"] },
      T("home_address", "Home address"),
      T("home_city", "City", "h"), T("home_state", "State", "t", { d: "NY" }), T("home_zip", "Zip", "t", { t: "tel" }),
      T("place_of_death", "Place of death")] },
    { h: "Removal", btn: ["Same as home", "removal"], f: [
      T("removal_facility", "Facility / location for removal"),
      { k: "family_present", l: "Is family present?", t: "yn" },
      T("removal_address", "Address"),
      T("removal_city", "City", "h"), T("removal_state", "State", "t", { d: "NY" }), T("removal_zip", "Zip", "t", { t: "tel" }),
      T("removal_phone", "Phone", "h", { t: "tel" }), T("morgue_room", "Hospital morgue / room #", "h"),
      { k: "removal_permission", l: "Permission for removal", t: "yn" },
      T("removal_provided_by", "Provided by", "h"), T("removal_relation", "Relation", "h"),
      T("removal_datetime", "Date / time")] },
    { h: "M.E. / Coroner", f: [
      { k: "me_notified", l: "M.E. / Coroner notified?", t: "yn", w: "h" },
      { k: "me_released", l: "Released", t: "yn", w: "t" },
      { k: "me_autopsy", l: "Autopsy", t: "yn", w: "t" },
      T("county_investigator", "County & investigator"),
      T("me_phone", "Phone", "h", { t: "tel" }), T("me_fax", "Fax", "h", { t: "tel" })] },
    { h: "Next of kin / authorized individual", btn: ["Same as home", "nok"], f: [
      T("nok_name", "NOK / auth. individual", "h"), T("nok_relationship", "Relationship", "h"),
      T("nok_address", "Address"),
      T("nok_city", "City", "h"), T("nok_state", "State", "t", { d: "NY" }), T("nok_zip", "Zip", "t", { t: "tel" }),
      T("nok_phone", "Phone #", "h", { t: "tel" }), T("nok_alt_phone", "Alt. phone #", "h", { t: "tel" }),
      T("nok_email", "Email", "f", { t: "email" }),
      { k: "nok_notified", l: "Family / NOK notified of death?", t: "yn" }] },
    { h: "Physician signing", f: [
      T("physician", "Physician", "h"), T("physician_address", "Address", "h"),
      T("physician_office_phone", "Office phone", "h", { t: "tel" }), T("physician_cell", "Cell", "h", { t: "tel" })] },
    { h: "Dispatch", f: [
      T("removal_team", "Removal team name(s)"),
      { k: "dispatch_date", l: "Dispatch date", t: "date", w: "f" },
      { k: "dispatch_time", ap: "dispatch_ampm", l: "Time", t: "time", w: "f" }] },
    { h: "Service & embalming", f: [
      { k: "service_type", l: "Type of service", t: "pick", o: ["Burial", "Cremation"], w: "h" },
      { k: "viewing", l: "Viewing / calling hours?", t: "yn", w: "h" },
      { k: "embalm_permission", l: "Permission to embalm", t: "yn" },
      T("embalm_provided_by", "Provided by", "h"), T("embalm_relation", "Relation", "h"),
      T("embalm_datetime", "Date / time")] },
    { h: "Pre-arranged", f: [
      { k: "prearranged", l: "Services pre-arranged?", t: "yn", w: "h" },
      { k: "away_from_home", l: "Away from Home Protection?", t: "yn", w: "h" }] },
    { h: "Arrangements scheduled", f: [
      { k: "arr_date", l: "Date", t: "date", w: "f" },
      { k: "arr_time", ap: "arr_ampm", l: "Time", t: "time", w: "f" },
      T("arr_funeral_home", "Funeral home")] },
    { h: "Notes", f: [0, 1, 2, 3].map(i => T("note" + i, "Line " + (i + 1))) },
  ];
  const checklist = [
    ["photo", "Photo for hair, cosmetics, & obituary"], ["clothing", "Clothing (glasses/jewelry OK, undergarments, shoes optional…)"],
    ["funeral_notice", "Funeral notice information for obituary"], ["ssn_needed", "Social Security # (if not already provided)"],
    ["parents_names", "Parents’ names, incl. mother’s maiden name"], ["birthplace", "Birthplace (city and state)"], ["race", "Race"],
    ["marital_status", "Marital status / spouse (maiden name of wife)"], ["grade", "Highest grade in school"],
    ["occupation", "Usual occupation / type of business"], ["veteran", "Veteran — bring discharge paper (DD214)"],
    ["insurance", "Proof of insurance or financial responsibility"], ["photographs", "40 photographs for LifeStories DVD / memory drive"],
    ["heard_about", "How did you hear about us?"], ["referred", "If referred, by whom?"], ["previously_served_box", "Have we previously served your family?"]];

  const pad = n => String(n).padStart(2, "0");
  function nowDefaults() {
    const d = new Date(), h = d.getHours();
    S.call_date = S.dod = `${pad(d.getMonth() + 1)}/${pad(d.getDate())}/${d.getFullYear()}`;
    S.call_time = `${h % 12 || 12}:${pad(d.getMinutes())}`; S.call_ampm = h < 12 ? "AM" : "PM";
  }
  const toIso = s => { const m = /^(\d\d)\/(\d\d)\/(\d{4})$/.exec(s || ""); return m ? `${m[3]}-${m[1]}-${m[2]}` : ""; };
  const fromIso = s => { const m = /^(\d{4})-(\d\d)-(\d\d)$/.exec(s || ""); return m ? `${m[2]}/${m[3]}/${m[1]}` : ""; };
  const eh = s => String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

  function seg(key, opts) {
    return `<div class="seg" data-seg="${key}">` + opts.map(o => `<button type="button" data-v="${o}">${o}</button>`).join("") + "</div>";
  }
  function fieldHtml(f) {
    const w = f.w || "f";
    let inner;
    if (f.t === "yn") inner = `<span class="lab">${f.l}</span>` + seg(f.k, ["Y", "N"]);
    else if (f.t === "pick") inner = `<span class="lab">${f.l}</span>` + seg(f.k, f.o);
    else if (f.t === "date") inner = `<label for="i_${f.k}">${f.l}</label><input type="date" id="i_${f.k}" data-date="${f.k}">`;
    else if (f.t === "time") inner = `<label for="i_${f.k}">${f.l}</label><div class="tm"><input type="text" id="i_${f.k}" data-k="${f.k}" placeholder="2:15" inputmode="text"><div class="seg" data-seg="${f.ap}"><button type="button" data-v="AM">AM</button><button type="button" data-v="PM">PM</button></div></div>`;
    else if (f.t === "ssn") inner = `<label for="i_ssn">${f.l}</label><input type="tel" id="i_ssn" data-ssn="1" placeholder="123-45-6789" inputmode="numeric" maxlength="11">`;
    else inner = `<label for="i_${f.k}">${f.l}</label><input type="${f.t === "email" ? "email" : f.t === "tel" ? "tel" : "text"}" id="i_${f.k}" data-k="${f.k}" autocomplete="off" autocapitalize="${f.t === "email" ? "none" : "words"}" autocorrect="off" spellcheck="false">`;
    return `<div class="f ${w}">${inner}</div>`;
  }
  function build() {
    const form = $("form");
    let h = "";
    sections.forEach(s => {
      h += `<section class="card sec-card"><h3><span>${s.h}</span>${s.btn ? `<button type="button" class="sec" data-copy="${s.btn[1]}">${s.btn[0]}</button>` : ""}</h3><div class="fg">${s.f.map(fieldHtml).join("")}</div></section>`;
    });
    h += `<section class="card sec-card"><h3>Items needed for arrangement conference</h3>` +
      checklist.map(([k, l]) => `<label class="chk"><input type="checkbox" data-ck="${k}"><span>${l}</span></label>`).join("") +
      `<div class="fg" style="margin-top:12px"><div class="f h"><label for="i_heard_about_text">Heard about us (text)</label><input type="text" id="i_heard_about_text" data-k="heard_about_text"></div>` +
      `<div class="f h"><label for="i_referred_by">Referred by</label><input type="text" id="i_referred_by" data-k="referred_by"></div>` +
      `<div class="f"><span class="lab">Previously served family?</span>${seg("previously_served", ["Y", "N"])}</div></div></section>`;
    form.innerHTML = h;
    sync();
  }
  // push state -> inputs
  function sync() {
    document.querySelectorAll("[data-k]").forEach(i => { i.value = S[i.dataset.k] || ""; });
    document.querySelectorAll("[data-date]").forEach(i => { i.value = toIso(S[i.dataset.date]); });
    document.querySelectorAll("[data-seg]").forEach(sg => sg.querySelectorAll("button").forEach(b => b.classList.toggle("on", (S[sg.dataset.seg] || "").toLowerCase() === b.dataset.v.toLowerCase())));
    document.querySelectorAll("[data-ck]").forEach(i => { i.checked = !!CL[i.dataset.ck]; });
    const ssn = $("i_ssn"); if (ssn) ssn.value = (S.ssn || "").replace(/\//g, "-");
  }
  document.addEventListener("input", e => {
    const t = e.target;
    if (t.dataset.k) S[t.dataset.k] = t.value;
    else if (t.dataset.date) S[t.dataset.date] = fromIso(t.value);
    else if (t.dataset.ssn) {
      const d = t.value.replace(/\D/g, "").slice(0, 9);
      const p = [d.slice(0, 3), d.slice(3, 5), d.slice(5)].filter(Boolean);
      t.value = p.join("-"); S.ssn = p.join("/");
    } else if (t.dataset.ck) CL[t.dataset.ck] = t.checked;
  });
  document.addEventListener("click", e => {
    const b = e.target.closest(".seg button");
    if (b) { const k = b.parentElement.dataset.seg; S[k] = (S[k] || "").toLowerCase() === b.dataset.v.toLowerCase() ? "" : b.dataset.v; sync(); return; }
    const c = e.target.closest("[data-copy]");
    if (c) {
      const p = c.dataset.copy;
      ["address", "city", "state", "zip"].forEach(x => { S[p + "_" + x] = S["home_" + x] || ""; });
      sync();
    }
  });

  // ---- paste call text -> AI parse (server) -> fill form -> preview ----
  function showMsg(text, ok) {
    const m = $("msg"); m.classList.remove("hide");
    m.style.background = ok ? "#ecfdf3" : ""; m.style.color = ok ? "#067647" : "";
    m.textContent = text;
  }
  function applyParsed(f) {
    // start fresh from defaults so an earlier call never bleeds into this one
    Object.keys(S).forEach(k => delete S[k]); Object.keys(CL).forEach(k => delete CL[k]);
    nowDefaults();
    ["home", "removal", "nok"].forEach(p => { S[p + "_state"] = "NY"; });
    Object.keys(f || {}).forEach(k => {
      if (k === "notes") { (f.notes || []).slice(0, 4).forEach((n, i) => { S["note" + i] = n; }); }
      else if (k === "checklist") { Object.assign(CL, f.checklist || {}); }
      else S[k] = f[k];
    });
    sync();
  }
  const photos = new FBUI.PhotoPicker($("thumbs"), $("photoInput"), t => showMsg(t));
  $("addPhoto").addEventListener("click", () => $("photoInput").click());
  const prog = new FBUI.Progress($("prog"));

  $("pasteGo").addEventListener("click", async () => {
    const text = $("pasteBox").value.trim();
    if (text.length < 5 && !photos.count()) { showMsg("Paste the call text, or tap “Add photo” to add a photo of the call note."); $("pasteBox").focus(); return; }
    const btn = $("pasteGo"); btn.disabled = true;
    $("msg").classList.add("hide");
    prog.start(photos.count() ? 14 : 8, photos.count()
      ? [{ at: 0, text: "Reading photo…" }, { at: 5, text: "Filling the sheet…" }, { at: 10, text: "Making the preview…" }]
      : [{ at: 0, text: "Reading the call…" }, { at: 3, text: "Filling the sheet…" }, { at: 8, text: "Making the preview…" }]);
    const ctrl = new AbortController(); const timer = setTimeout(() => ctrl.abort(), 100000);
    let ok = false;
    try {
      const r = await fetch("/api/first-call/parse", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ text, images: photos.data() }), cache: "no-store", signal: ctrl.signal });
      if (r.status === 401) { showMsg("You’re logged out. Reload the page and enter the password."); return; }
      const j = await r.json().catch(() => ({}));
      if (!r.ok) { showMsg(typeof j.detail === "string" ? j.detail : "Couldn’t read the call. Please try again."); return; }
      applyParsed(j.fields || {});
      if (!(S.deceased_name || "").trim()) {
        showMsg("I couldn’t find the deceased’s name. Add it under “Edit fields”, then tap Update preview.");
        $("editDetails").open = true; return;
      }
      ok = await makeSheet(btn);
    } catch (e) {
      showMsg(e.name === "AbortError" ? "This is taking longer than usual. Please try again." : "Couldn’t reach the server. Check your connection and try again.");
    } finally {
      clearTimeout(timer); btn.disabled = false; btn.textContent = "Make sheet";
      if (ok) await prog.done(); else prog.fail();
    }
  });

  // ---- sheet data / file names ----
  function sheetData() {
    const d = {};
    Object.keys(S).forEach(k => { if (!/^note\d$/.test(k) && S[k]) d[k] = S[k]; });
    d.notes = [0, 1, 2, 3].map(i => S["note" + i] || "");
    d.checklist = Object.assign({}, CL);
    return d;
  }
  function surname(full) {
    let n = full.trim().replace(/\s+/g, " ");
    if (n.includes(",")) n = n.split(",")[0].trim().split(" ").pop();
    else { const toks = n.split(" ").filter(t => !/^(jr|sr|ii|iii|iv|v|md|esq)\.?$/i.test(t)); n = toks[toks.length - 1] || n; }
    return n.replace(/[\\\/:*?"<>|]+/g, "").replace(/\.+$/, "") || "Unnamed";
  }
  let seq = {}; // per-page-session counter so re-generating the same person never reuses a file name
  let cur = null; // {blob,file,url,imgUrl}

  async function makeSheet(fromBtn) {
    const name = (S.deceased_name || "").trim();
    const m = $("msg"); m.style.background = ""; m.style.color = "";
    if (!name) { m.classList.remove("hide"); m.textContent = "Enter the deceased’s name first — it’s used in the PDF name so sheets never get mixed up."; $("editDetails").open = true; $("i_deceased_name").focus(); return false; }
    m.classList.add("hide");
    const btn = fromBtn instanceof HTMLElement ? fromBtn : $("make"); const label = btn.textContent; btn.disabled = true; btn.textContent = "Making sheet…";
    try {
      const data = sheetData();
      const r = await FCS.rasterize(data);
      const base = "First Call - " + surname(name);
      const n = (seq[base] = (seq[base] || 0) + 1);
      const fname = (n > 1 ? `${base} (${n})` : base) + ".pdf";
      const pdf = await FCS.makePdf(r.canvas, r.width, r.height, "First Call Sheet - " + name);
      const file = new File([pdf], fname, { type: "application/pdf" });
      if (cur) { URL.revokeObjectURL(cur.url); URL.revokeObjectURL(cur.imgUrl); }
      cur = { file, url: URL.createObjectURL(file), imgUrl: URL.createObjectURL(r.jpeg) };
      $("fname").textContent = fname; $("fsize").textContent = Math.round(file.size / 1024) + " KB · letter size, 1 page";
      $("pimg").src = cur.imgUrl;
      $("previewView").classList.remove("hide");
      $("previewView").scrollIntoView({ behavior: "smooth", block: "start" });
      return true;
    } catch (err) {
      m.classList.remove("hide"); m.textContent = "Couldn’t make the sheet: " + err.message;
    } finally { btn.disabled = false; btn.textContent = label; }
  }
  $("make").addEventListener("click", makeSheet);
  $("dl").addEventListener("click", () => {
    const a = document.createElement("a"); a.href = cur.url; a.download = cur.file.name; document.body.appendChild(a); a.click(); a.remove();
  });
  $("share").addEventListener("click", async () => {
    if (!cur) return;
    try {
      // Files only: with a title/text/url alongside, iOS hands some apps (Gmail) the text instead of the PDF.
      if (navigator.canShare && navigator.canShare({ files: [cur.file] })) await navigator.share({ files: [cur.file] });
      else $("dl").click();
    } catch (e) { if (e.name !== "AbortError") $("dl").click(); }
  });

  nowDefaults();
  ["home", "removal", "nok"].forEach(p => { S[p + "_state"] = "NY"; });
  build();
  // test hook (no persistence): lets automated checks fill the form
  window.__fcsSet = (obj, ck) => { Object.assign(S, obj); Object.assign(CL, ck || {}); sync(); };
  window.__fcsMake = makeSheet;
})();
