/* Shared UI helpers: photo picker (client-side downscale) and a progress bar. Nothing is stored anywhere. */
(function (global) {
  "use strict";

  /* ---------- progress ---------- */
  // Climbs smoothly toward ~93% over `typical` seconds, holds there until done() -> 100%.
  function Progress(el) {
    this.el = el;
    this.bar = el.querySelector(".pg-fill");
    this.pct = el.querySelector(".pg-pct");
    this.txt = el.querySelector(".pg-txt");
    this.raf = null;
  }
  Progress.prototype._set = function (p) {
    this.p = p;
    this.bar.style.width = p.toFixed(1) + "%";
    this.pct.textContent = Math.round(p) + "%";
    this.el.setAttribute("aria-valuenow", String(Math.round(p)));
  };
  Progress.prototype.start = function (typical, stages) {
    this.stop();
    this.el.classList.remove("hide");
    this.el.classList.remove("done");
    this.stages = stages || [];
    this.typical = typical || 8;
    this.t0 = performance.now();
    this._set(2);
    const tick = () => {
      const t = (performance.now() - this.t0) / 1000;
      // fast at first, easing toward 93; keeps creeping slowly past the typical time
      let p = 93 * (1 - Math.exp(-t / (this.typical * 0.55)));
      if (p > 93) p = 93;
      this._set(p);
      if (this.stages.length && this.txt) {
        let s = this.stages[0];
        for (const st of this.stages) if (t >= st.at) s = st;
        this.txt.textContent = s.text;
      }
      this.raf = requestAnimationFrame(tick);
    };
    this.raf = requestAnimationFrame(tick);
  };
  Progress.prototype.stop = function () { if (this.raf) cancelAnimationFrame(this.raf); this.raf = null; };
  Progress.prototype.done = function () {
    this.stop();
    this._set(100);
    this.el.classList.add("done");
    if (this.txt) this.txt.textContent = "Done";
    return new Promise(r => setTimeout(() => { this.el.classList.add("hide"); r(); }, 450));
  };
  Progress.prototype.fail = function () { this.stop(); this.el.classList.add("hide"); };

  /* ---------- photos ---------- */
  function loadImage(file) {
    return new Promise((res, rej) => {
      const url = URL.createObjectURL(file);
      const im = new Image();
      im.onload = () => { res({ im, url }); };
      im.onerror = () => { URL.revokeObjectURL(url); rej(new Error("decode")); };
      im.src = url;
    });
  }
  async function compress(file, maxSide, quality) {
    maxSide = maxSide || 1600;
    let src, cleanup = () => {};
    try {
      const r = await loadImage(file); src = r.im; cleanup = () => URL.revokeObjectURL(r.url);
    } catch (e) {
      if (global.createImageBitmap) {
        try { src = await createImageBitmap(file); } catch (e2) { throw new Error("Couldn’t read that photo. Try a JPEG or PNG."); }
      } else throw new Error("Couldn’t read that photo. Try a JPEG or PNG.");
    }
    const w = src.naturalWidth || src.width, h = src.naturalHeight || src.height;
    const k = Math.min(1, maxSide / Math.max(w, h));
    const c = document.createElement("canvas");
    c.width = Math.max(1, Math.round(w * k)); c.height = Math.max(1, Math.round(h * k));
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#fff"; ctx.fillRect(0, 0, c.width, c.height);
    ctx.drawImage(src, 0, 0, c.width, c.height);
    cleanup();
    return c.toDataURL("image/jpeg", quality || 0.82);
  }

  // container: element for thumbnails. input: <input type=file>. onError(msg)
  function PhotoPicker(container, input, onError, max) {
    this.items = []; this.container = container; this.max = max || 6;
    input.addEventListener("change", async () => {
      const files = Array.from(input.files || []);
      input.value = "";
      for (const f of files) {
        if (this.items.length >= this.max) { onError && onError(`Up to ${this.max} photos.`); break; }
        try { this.items.push(await compress(f)); this.render(); }
        catch (e) { onError && onError(e.message); }
      }
    });
    container.addEventListener("click", e => {
      const b = e.target.closest("[data-rm]"); if (!b) return;
      this.items.splice(+b.dataset.rm, 1); this.render();
    });
  }
  PhotoPicker.prototype.render = function () {
    this.container.innerHTML = this.items.map((d, i) =>
      `<div class="thumb"><img src="${d}" alt="Photo ${i + 1}"><button type="button" data-rm="${i}" aria-label="Remove photo ${i + 1}">×</button></div>`).join("");
    this.container.classList.toggle("hide", !this.items.length);
  };
  PhotoPicker.prototype.data = function () { return this.items.slice(); };
  PhotoPicker.prototype.count = function () { return this.items.length; };

  global.FBUI = { Progress, PhotoPicker, compress };
})(window);
