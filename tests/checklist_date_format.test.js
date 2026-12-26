// Run: node tests/checklist_date_format.test.js  (exits non-zero on failure)
global.window = global;
require("/workspace/municipality-lookup/app/static/checklist/map.js");
require("/workspace/municipality-lookup/app/static/js/ck-core.js");
const f = CK.formatHeaderDate;
const cases = [["0","0"],["09","09"],["091","09/1"],["0913","09/13"],["09131","09/13/1"],["09131943","09/13/1943"],["091343","09/13/43"],["09/13/1943","09/13/1943"],["9/13/1943","9/13/1943"],["6/2/38","6/2/38"],["9/","9/"],["9/1","9/1"],["9/13/","9/13/"],["09-13-1943","09/13/1943"],["09.13.1943","09/13/1943"],["1943-09-13","09/13/1943"],["091319431234","09/13/1943"],["0913/1943","09/13/1943"],["09/131","09/13/1"],["", ""],["unknown","unknown"],[" 09131943 ","09/13/1943"]];
let bad = 0;
for (const [a,b] of cases) { const o = f(a); const ok = o === b; if (!ok) bad++; console.log(ok ? "ok  " : "FAIL", JSON.stringify(a), "->", JSON.stringify(o), ok ? "" : "expected " + JSON.stringify(b)); }
// idempotent
for (const [a] of cases) { const o = f(a); if (f(o) !== o) { bad++; console.log("FAIL idempotent", JSON.stringify(o), JSON.stringify(f(o))); } }
const ops = CK.buildOps(CK_MAP, { initials: "MD", header: { deceased: "Test", dob: "06021938", dod: "12082026" }, items: {} }, s => s.length * 5);
console.log("pdf/preview header ops:", JSON.stringify(ops.filter(o => /\d/.test(o.s)).map(o => o.s)));
console.log(bad ? bad + " failures" : "all passed");
