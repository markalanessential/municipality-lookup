const assert = require("assert");
const fs = require("fs");
const path = require("path");
const vm = require("vm");

const ROOT = path.resolve(__dirname, "..");

function loadSandbox() {
  const ctx = {
    console,
    Date,
    Math,
    Uint8Array,
    ArrayBuffer,
    TextEncoder,
    TextDecoder,
    PDFLib: require(path.join(ROOT, "app/static/js/pdf-lib.min.js")),
    fontkit: require(path.join(ROOT, "app/static/js/fontkit.umd.min.js")),
  };
  ctx.window = ctx;
  ctx.globalThis = ctx;
  vm.createContext(ctx);
  vm.runInContext(fs.readFileSync(path.join(ROOT, "app/static/contract-needs/map.js"), "utf8"), ctx);
  vm.runInContext(fs.readFileSync(path.join(ROOT, "app/static/js/cn-core.js"), "utf8"), ctx);
  return ctx;
}

(async () => {
  const ctx = loadSandbox();
  const { CONTRACT_NEEDS_MAP: MAP, CN } = ctx;

  // Test fileName / surname
  assert.strictEqual(CN.fileName({ header: { deceased: "Merle Edward Dingman Jr." } }), "Contract Needs - Dingman.pdf");
  assert.strictEqual(CN.fileName({ header: { deceased: "Smith, Margaret" } }), "Contract Needs - Smith.pdf");
  assert.strictEqual(CN.fileName({ header: {} }), "Contract Needs.pdf");

  const sampleState = {
    header: {
      deceased: "Merle Edward Dingman",
      case_number: "26-1042",
      ch_day: "Tue 12/29",
      ch_time: "4-7 PM",
      ch_arrival: "3:30 PM",
      ch_location: "New Comer Syracuse - North Syracuse Chapel",
      fs_day: "Wed 12/30",
      fs_time: "10:00 AM",
      fs_arrival: "9:30 AM",
      fs_location: "New Comer Syracuse - North Syracuse Chapel",
      graveside: "White Chapel Memory Gardens, Wed 12/30 at 11:30 AM",
    },
    items: {
      verify_clergy: { status: "done" },
      contact_cemetery: { status: "need" },
      assign_staff: { status: "none", text: "Mark, Dave, Sarah, Tom" },
      order_urn: { status: "need", text: "Meadow Brass Chestnut" },
      engraving: { status: "need", text: "Merle E. Dingman 1943-2026" },
      order_casket: { status: "na" },
      order_vault: { status: "na" },
      order_limo: { status: "na" },
      order_hearse: { status: "na" },
      cemetery_equip: { status: "need", subs: ["device", "chairs"] },
      military_honors: { status: "need", text: "US Army" },
      flag_app: { status: "need" },
      va_marker: { status: "need" },
      obit_paper: { status: "need" },
      obit_online: { status: "done" },
      hairdresser: { status: "na" },
      memorial_package: { status: "need", subs: ["personal"] },
      prayer_cards_dvd: { status: "need", subs: ["prayer_cards", "dvd"] },
      tukios_link: { status: "need" },
      notify_dr_dc: { status: "done" },
      complete_dc: { status: "need" },
      file_dc: { status: "need" },
      gratuities: { status: "need", text: "Pastor James Miller $200; Organist Sarah Lee $100; Bugler $75" },
    },
    dropoff: "Navy suit & tie, 25 family photos for DVD tribute, DD-214 discharge papers, and remaining balance check on Tuesday morning.",
  };

  const fakeMeasure = (s, sz) => s.length * sz * 0.45;
  const ops = CN.buildOps(MAP, sampleState, fakeMeasure);
  const paths = ops.filter(o => o.t === "path");
  const texts = ops.filter(o => o.t === "text");
  assert(paths.length >= 20, "Expected circle + slash paths");
  assert(texts.length >= 17, "Expected header + item + dropoff + assign_staff texts");
  assert(texts.some(t => t.s.includes("Mark, Dave, Sarah, Tom")), "assign_staff text must render even when status is none");

  // Generate actual PDF with pdf-lib + Caveat font
  const pdfBytes = fs.readFileSync(path.join(ROOT, "app/static/contract-needs/form.pdf"));
  const fontBytes = fs.readFileSync(path.join(ROOT, "app/static/fcs/Caveat-Medium.ttf"));
  const out = await CN.makePdf(MAP, sampleState, pdfBytes, fontBytes);
  assert.strictEqual(out.name, "Contract Needs - Dingman.pdf");
  assert(out.bytes.length > 5000, "Generated PDF should embed Caveat font and drawings");
  if (process.env.SAMPLE_PDF_OUT) {
    fs.writeFileSync(process.env.SAMPLE_PDF_OUT, Buffer.from(out.bytes));
  }
  console.log("contract_needs_core.test.js PASSED (" + out.bytes.length + " bytes PDF)");
})();
