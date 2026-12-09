"""Builds app/static/checklist/map.js from the blank form (app/static/checklist/form.pdf).

Every coordinate is in PDF points with a TOP-LEFT origin (y grows downward), page 612x792.
Row/column boundaries come from the ruled lines detected in a 288 dpi render; label
positions come from pdftotext -bbox-layout. Re-run after replacing the form:
    python tools/build_checklist_map.py
Needs poppler-utils (pdftoppm, pdftotext), numpy and Pillow.
"""
import json, os, re, subprocess, tempfile
import numpy as np
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PDF = os.path.join(ROOT, "app/static/checklist/form.pdf")
OUT = os.path.join(ROOT, "app/static/checklist/map.js")
S = 4  # 288 dpi

tmp = tempfile.mkdtemp()
subprocess.run(["pdftoppm", "-r", "288", "-gray", "-png", PDF, f"{tmp}/p"], check=True)
subprocess.run(["pdftotext", "-bbox-layout", PDF, f"{tmp}/b.html"], check=True)
IMG = {n: np.array(Image.open(f"{tmp}/p-{n}.png").convert("L")) < 128 for n in (1, 2)}

LINES = []
for pi, pg in enumerate(open(f"{tmp}/b.html").read().split("<page ")[1:]):
    for m in re.finditer(r'<line xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">(.*?)</line>', pg, re.S):
        ws = [(float(a), float(b), float(c), float(d), t) for a, b, c, d, t in
              re.findall(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)" yMax="([\d.]+)">([^<]*)</word>', m.group(5))]
        LINES.append(dict(p=pi + 1, x0=float(m.group(1)), y0=float(m.group(2)), x1=float(m.group(3)), y1=float(m.group(4)),
                          t=" ".join(w[4] for w in ws).replace("&amp;", "&").replace("&apos;", "'"), w=ws))

def hlines(p, x0, x1):
    a = IMG[p][:, int(x0 * S):int(x1 * S)]
    rows = a.sum(axis=1); out = []; grp = []
    def flush(g):  # thin rule -> its centre; solid black bar -> both edges
        if g[-1] - g[0] > 3 * S: out.extend([g[0] / S, g[-1] / S])
        else: out.append(sum(g) / len(g) / S)
    for y in np.nonzero(rows > (x1 - x0) * S * 0.6)[0]:
        if grp and y - grp[-1] > 2: flush(grp); grp = []
        grp.append(y)
    if grp: flush(grp)
    return out

# Column boundaries (pt), measured from the vertical rules.
P1L = dict(l=21.4, init=(213.9, 280.1))
P1R = dict(l=286.6, lab=405.9, charge=(405.9, 451.9), ord=(451.9, 497.8), ck=(497.8, 543.6), paid=(543.6, 589.6), r=589.6)
P2L = dict(l=18.4, init=(244.9, 302.9))
P2R = dict(l=310.1, init=(534.1, 592.1), r=592.1)
H = {(1, "L"): hlines(1, 30, 210), (1, "R"): hlines(1, 300, 400), (2, "L"): hlines(2, 30, 240), (2, "R"): hlines(2, 320, 530)}

def find(p, prefix, near=None, xmax=None):
    c = [l for l in LINES if l["p"] == p and l["t"].startswith(prefix) and (xmax is None or l["x0"] < xmax)]
    if near is not None: c = [l for l in c if abs(l["y0"] - near) < 4]
    assert c, (p, prefix, near)
    assert len(c) == 1, (p, prefix, [x["y0"] for x in c])
    return c[0]

def row(l, side):
    hs = H[(l["p"], side)]; cy = (l["y0"] + l["y1"]) / 2
    return max(h for h in hs if h < cy), min(h for h in hs if h > cy)

def word(l, text, after=0):
    for w in l["w"]:
        if w[4] == text and w[0] >= after: return w
    raise KeyError((l["t"], text))

r1 = lambda v: round(v, 1)
def cell(p, x, y): return dict(p=p, x0=r1(x[0]), x1=r1(x[1]), y0=r1(y[0]), y1=r1(y[1]))
def blank(p, x0, x1, y, ref=None):  # a write-in area on one row; base = baseline
    # sit on the printed label's baseline (pdftotext yMax is ~0.9pt below it); fall back to the row bottom
    return dict(p=p, x0=r1(x0), x1=r1(x1), base=r1(ref["y1"] - 0.9 if ref else y[1] - 3.0))
def circ(p, w):
    return dict(p=p, cx=r1((w[0] + w[2]) / 2), cy=r1((w[1] + w[3]) / 2 + 0.3), rx=r1((w[2] - w[0]) / 2 + 3.2), ry=5.4)

SECTIONS = []
def sec(title, short): SECTIONS.append(dict(title=title, short=short, items=[])); return SECTIONS[-1]["items"]
ids = set()
def add(items, it):
    assert it["id"] not in ids, it["id"]; ids.add(it["id"]); items.append(it); return it

def stamp_item(items, id, p, prefix, side, label=None, near=None, yn=False, text=None, choice=None, stamp=True, ui=None):
    cols = {(1, "L"): P1L, (2, "L"): P2L, (2, "R"): P2R}[(p, side)]
    xmax = 280 if side == "L" else None
    l = find(p, prefix, near, xmax=xmax if p == 1 else (305 if side == "L" else None))
    y = row(l, side)
    it = dict(id=id, label=label or l["t"].replace(" Y / N", "").strip(), kind="stamp")
    if stamp: it["stamp"] = cell(p, cols["init"], y)
    if yn:
        it["yn"] = {"Y": circ(p, word(l, "Y")), "N": circ(p, word(l, "N", word(l, "Y")[2]))}
    if text:  # (key, label, placeholder, x0 override or None, x1 override or None)
        it["fields"] = []
        for k, lab, ph, xa, xb in text:
            it["fields"].append(dict(k=k, label=lab, ph=ph, **blank(p, xa if xa else l["x1"] + 3, xb if xb else cols["init"][0] - 2, y, l)))
    if choice:
        src = choice.get("line", l)
        it["choice"] = dict(label=choice["label"], multi=choice.get("multi", False),
                            opts=[dict(v=o, label=lab, **circ(p, word(src, o))) for o, lab in choice["opts"]])
    if ui: it.update(ui)
    return add(items, it)

def merch_item(items, id, p, prefix, near=None, label=None, detail=None, choice=None):
    l = find(p, prefix, near, xmax=400)
    y = row(l, "R")
    it = dict(id=id, label=label or l["t"].rstrip(":"), kind="merch",
              charge=blank(p, P1R["charge"][0] + 8.5, P1R["charge"][1] - 1.5, y, l),
              cols={k: cell(p, P1R[k], y) for k in ("ord", "ck", "paid")})
    if detail:
        it["fields"] = [dict(k="detail", label=detail, ph=detail, **blank(p, l["x1"] + 3, P1R["lab"] - 3, y, l))]
    if choice:
        it["choice"] = dict(label=choice["label"], multi=False, opts=[dict(v=o, label=lab, **circ(p, word(l, o))) for o, lab in choice["opts"]])
    return add(items, it)

def info_item(items, id, p, prefix, side, fields, label=None, near=None, xmax=None, yn=False, ylines=None):
    l = find(p, prefix, near, xmax=xmax)
    y = row(l, side)
    it = dict(id=id, label=label or l["t"].rstrip(":"), kind="info", fields=[])
    for k, lab, ph, xa, xb in fields:
        it["fields"].append(dict(k=k, label=lab, ph=ph, **blank(p, xa, xb, y, l)))
    if yn:
        it["kind"] = "yn"
        it["yn"] = {"Y": circ(p, word(l, "Y")), "N": circ(p, word(l, "N", word(l, "Y")[2]))}
    return add(items, it)

# ---------------- PAGE 1 ----------------
s = sec("Identification, Chain of Custody & Personal Effects", "Identification")
stamp_item(s, "id_tag", 1, "ID Tag Complete", "L")
stamp_item(s, "custody", 1, "Chain of Custody Documentation", "L")
stamp_item(s, "effects", 1, "Personal Effects Documentation", "L")
stamp_item(s, "prints", 1, "Fingerprints taken", "L")
stamp_item(s, "print_broch", 1, "Fingerprint brochure", "L", text=[("pin", "Pin #", "Pin #", None, None)])
stamp_item(s, "srs_email", 1, "Verify family/contact email", "L")

s = sec("Death Certificates, Permits & Social Security", "Death Certificates")
for id, pre in [("dc_state", "DC entered into State"), ("dc_cert", "DC to Certifier"), ("dc_recv", "DC Received from"), ("dc_filed", "DC filed with State")]:
    stamp_item(s, id, 1, pre, "L")
stamp_item(s, "dc_ordered", 1, "DCs Ordered", "L", label="DCs Ordered", text=[("copies", "# Copies", "# copies", None, None)])
for id, pre in [("dc_ins", "DCs for insurance"), ("dc_pending", "Pending DC to Family"), ("dc_release", "Release DC with cause"),
                ("dc_final", "Final Death Certificates"), ("dc_scan", "*Scan Death Certificate"), ("ss", "Social Security notification"),
                ("burial_permit", "Burial Permit"), ("crem_permit", "Cremation Permit")]:
    stamp_item(s, id, 1, pre, "L")

s = sec("Veteran Items", "Veteran")
stamp_item(s, "dd214", 1, "VA (DD214)", "L")
fl = find(1, "Folded")
stamp_item(s, "flag_app", 1, "Flag App", "L", label="Flag App",
           choice=dict(label="Flag", line=fl, opts=[("Folded", "Folded"), ("Draped", "Draped")]))
for id, pre in [("mil_honors", "Military Honors"), ("vfw", "VFW Honors"), ("fed_claim", "Federal Claim")]:
    stamp_item(s, id, 1, pre, "L")
stamp_item(s, "pmc", 1, "Pres. Memorial", "L", label="Pres. Memorial Certificates", text=[("num", "#", "#", None, None)])
stamp_item(s, "gov_marker", 1, "Government Marker", "L")
stamp_item(s, "va_cem", 1, "Veteran’s Cemetery", "L", label="Veteran’s Cemetery Application")

s = sec("Observations / Prep Instructions", "Observations / Prep")
for id, pre in [("obs", "Observations Noted"), ("prep", "Preparation Instructions"), ("auth_emb", "Auth. for Removal"), ("prep_team", "Communicated to preparation")]:
    stamp_item(s, id, 1, pre, "L")

s = sec("Service Information", "Service Info")
L1R = 278.0
info_item(s, "fam_view", 1, "Family View Date", "L", [("v", "Date / time", "e.g. 12/12 10:00 am", find(1, "Family View Date")["x1"] + 3, L1R)])
vl = find(1, "Viewing/Visitation Date")
to1 = find(1, "to", near=681.5, xmax=210)
info_item(s, "viewing", 1, "Viewing/Visitation Date", "L", [("from", "From", "e.g. 12/12 4:00 pm", vl["x1"] + 3, to1["x0"] - 2), ("to", "To", "e.g. 7:00 pm", to1["x1"] + 3, L1R)], label="Viewing / Visitation")
info_item(s, "viewing_loc", 1, "Viewing/Visitation Location", "L", [("v", "Location", "Location", find(1, "Viewing/Visitation Location")["x1"] + 3, L1R)])
sl = find(1, "Service Date/Time")
to2 = find(1, "to", near=708.9, xmax=210)
info_item(s, "service", 1, "Service Date/Time", "L", [("from", "From", "e.g. 12/13 11:00 am", sl["x1"] + 3, to2["x0"] - 2), ("to", "To", "e.g. 12:00 pm", to2["x1"] + 3, L1R)], label="Service")
info_item(s, "service_loc", 1, "Service Location", "L", [("v", "Location", "Location", find(1, "Service Location")["x1"] + 3, L1R)])
info_item(s, "cemetery_txt", 1, "Cemetery:", "L", [("v", "Cemetery", "Cemetery", find(1, "Cemetery:")["x1"] + 3, L1R)], label="Cemetery")
info_item(s, "reception", 1, "Reception / Luncheon", "L", [("v", "Where / when", "Where / when", find(1, "Reception / Luncheon")["x1"] + 3, L1R)], label="Reception / Luncheon")

s = sec("Casket / Urn / Vault", "Casket / Urn / Vault")
merch_item(s, "casket", 1, "Casket")
merch_item(s, "urn", 1, "Urn")
merch_item(s, "crem_cont", 1, "Cremation Container")
merch_item(s, "obc", 1, "Outer Burial Container")
merch_item(s, "nameplate", 1, "Nameplate", label="Nameplate (NY only)", choice=dict(label="S / G", opts=[("S", "S"), ("G", "G")]))
merch_item(s, "cuv_other", 1, "Other", near=189.0, label="Other", detail="What")

s = sec("Cemetery Information", "Cemetery")
cn = find(1, "Cemetery Name")
info_item(s, "cem_name", 1, "Cemetery Name", "R", [("v", "Cemetery name", "Cemetery name", cn["x1"] + 3, P1R["lab"] - 2)], label="Cemetery Name")
merch_item(s, "space", 1, "Space/Location", label="Space / Location", detail="Space / location")
for id, pre, lab in [("open_close", "Open/Close", "Open / Close"), ("tent", "Tent &", "Tent & Equipment"), ("sat_ot", "Saturday/Overtime", "Saturday / Overtime Fees"),
                     ("temp_marker", "Temporary Marker", None), ("stone", "Stone or Marker", None), ("final_date", "Final Date Cut", None), ("staking", "Staking Fee", None)]:
    merch_item(s, id, 1, pre, label=lab)

s = sec("Obituary Placement", "Obituary")
merch_item(s, "pub1", 1, "Pub. #1", label="Pub. #1", detail="Publication")
merch_item(s, "pub2", 1, "Pub. #2", label="Pub. #2", detail="Publication")
wl = find(1, "NFSGI Website")
bl = find(1, "Banner")
yw = row(wl, "R")
add(s, dict(id="website", label="NFSGI Website", kind="yn", yn={"Y": circ(1, word(wl, "Y")), "N": circ(1, word(wl, "N"))},
            fields=[dict(k="banner", label="Banner", ph="Banner", **blank(1, bl["x1"] + 3, P1R["r"] - 2, yw, wl))]))

s = sec("Other Merchandise & Cash Advance Items", "Other Merchandise")
for id, pre, lab in [("flowers", "Flowers", None), ("clergy", "Clergy", None), ("church", "Church Fees", None), ("organist", "Organist", "Organist / Musician"),
                     ("vocalist", "Vocalist", None), ("hair", "Hair Stylist", None), ("escort", "Escort", None), ("limo", "Transport/Limo", "Transport / Limo"),
                     ("recep_fee", "Reception:", "Reception"), ("weekend", "Weekend Fees", None), ("keepsakes", "Keepsakes", "Keepsakes / Jewelry"),
                     ("marker", "Marker:", "Marker"), ("dc_fee", "Death Certificate(s)", "Death Certificate(s)"), ("crem_fee", "Cremation Permit Fee", None)]:
    merch_item(s, id, 1, pre, label=lab, detail="Name / detail")
for i, ny in enumerate((708.9, 722.6, 736.2, 751.5)):
    merch_item(s, f"om_other{i+1}", 1, "Other:", near=ny, label=f"Other {i+1}", detail="What")

# ---------------- PAGE 2 ----------------
s = sec("Cremation Arrangements & Preparation", "Cremation")
ml = find(2, "Method of Identification")
stamp_item(s, "method_id", 2, "Method of Identification", "L", label="Method of Identification",
           choice=dict(label="Method", line=dict(w=[find(2, "Visual")["w"][0], find(2, "Other", near=78.6, xmax=200)["w"][0]]),
                       opts=[("Visual", "Visual"), ("Other", "Other")]),
           text=[("other", "Other method", "Other method", find(2, "Other", near=78.6, xmax=200)["x1"] + 3, None)])
stamp_item(s, "id_view", 2, "ID Viewing Scheduled", "L", yn=True)
stamp_item(s, "id_sig", 2, "ID documented w/", "L")
stamp_item(s, "id_form", 2, "Identification of Decedent form", "L")
stamp_item(s, "witnessed", 2, "Cremation witnessed", "L", yn=True)
stamp_item(s, "auth_file", 2, "Authorization for Cremation on File", "L", yn=True)
stamp_item(s, "auth_signed", 2, "Signed by authorizing", "L", yn=True)
stamp_item(s, "auth_names", 2, "With Names/Contact", "L", yn=True)
stamp_item(s, "permit", 2, "Permit Obtained", "L", label="Permit Obtained", text=[("v", "# / Date", "# / date", None, None)])
stamp_item(s, "effects_instr", 2, "Personal Effects instruction", "L", yn=True)
stamp_item(s, "cont_label", 2, "Cremation Container Labeled", "L")
stamp_item(s, "to_crem", 2, "Paperwork to Crematory", "L", label="Paperwork to Crematory with Cover Sheet")
for id, pre, lab in [("tc_auth", "Authorization for Cremation (orig", "↳ Authorization for Cremation"), ("tc_idd", "Identification of Decedent, if", "↳ Identification of Decedent"),
                     ("tc_dev", "Disposition of Implanted", "↳ Implanted Medical Devices"), ("tc_wit", "Authorization for Witnessed", "↳ Auth. for Witnessed Cremation"),
                     ("tc_permit", "Cremation Permit (orig", "↳ Cremation Permit"), ("tc_label", "Cremation Container Label (orig", "↳ Cremation Container Label"),
                     ("tc_inv", "Personal Effects Inventory (copy", "↳ Personal Effects Inventory")]:
    stamp_item(s, id, 2, pre, "L", label=lab)

s = sec("Post-Cremation Information", "Post-Cremation")
stamp_item(s, "urn_sel", 2, "Urn(s) Selected", "L")
stamp_item(s, "rcr_doc", 2, "Receipt of Cremated Remains document", "L", label="Receipt of Cremated Remains document (date + disc #)")
cid = find(2, "Cremation ID")
stamp_item(s, "crem_id_row", 2, "Cremation ID", "L", label="Cremation ID recorded",
           text=[("v", "Cremation ID", "Cremation ID", None, None)], ui=dict(headerKey="crem_id"))
stamp_item(s, "crem_labels", 2, "Cremated Remains Labels", "L", label="Cremated Remains Labels Prepared (3rd party)")
stamp_item(s, "crem_docs", 2, "Cremation Docs Received", "L")
for id, pre, lab in [("cd_rd", "Crematory Receipt-Receipt", "↳ Receipt of Deceased for Cremation"), ("cd_rel", "Crematory Receipt- Release", "↳ Release of Cremated Remains"),
                     ("cd_cert", "Cremation Certificate", "↳ Cremation Certificate")]:
    stamp_item(s, id, 2, pre, "L", label=lab)

s = sec("Contracts, Insurance & Billing", "Contracts / Billing")
for id, pre in [("weekend_fee", "Verify Weekend Fee"), ("scan_contract", "*Scan Contract"), ("lock_inv", "Lock Invoice"), ("photo_id", "Copy of Purchaser")]:
    stamp_item(s, id, 2, pre, "L")
pl = find(2, "Insurance / PrePlan")
add(s, dict(id="pay_type", label="Payment Type", kind="choice",
            choice=dict(label="Payment type", multi=True, opts=[dict(v=o, label=o, **circ(2, word(pl, o))) for o in ("Insurance", "PrePlan", "EFF", "KPERS", "Cash", "CC", "Check")])))
stamp_item(s, "ins_assign", 2, "Insurance Assignment (EFF)", "L", yn=True, label="Insurance Assignment (EFF) filed – Save DC?")
stamp_item(s, "preneed_forms", 2, "Preneed Forms filed", "L", yn=True, label="Preneed Forms filed – Save DC?")
stamp_item(s, "addtl_ins", 2, "Addtl. Insurance", "L", yn=True, label="Addtl. Insurance Assignment filed – Save DC?")
for id, pre in [("estate", "Estate Recovery"), ("preneed_adj", "Preneed Adjustment"), ("statement", "Statement"), ("thanks", "Payment Thank You")]:
    stamp_item(s, id, 2, pre, "L")

s = sec("Service Items", "Service Items")
stamp_item(s, "svc_check", 2, "Service Checklist Generated", "R")
stamp_item(s, "reg_sign", 2, "Register Name Sign", "R")
stamp_item(s, "clergy_rec", 2, "Clergy Record", "R")
stamp_item(s, "reg_book", 2, "Register Book", "R", label="Register Book", text=[("v", "Register book", "Style / #", None, None)])
stamp_item(s, "theme", 2, "Theme", "R", label="Theme", text=[("v", "Theme", "Theme", None, None)])
fo = find(2, "Folders"); q = find(2, "Qty"); v1 = find(2, "Verse", near=147.0)
stamp_item(s, "folders", 2, "Folders", "R", text=[("qty", "Qty", "Qty", q["x1"] + 3, v1["x0"] - 2), ("verse", "Verse #", "Verse #", v1["x1"] + 3, None)])
stamp_item(s, "flag_sign", 2, "Veteran's Flag Sign", "R", label="Veteran’s Flag Sign")
stamp_item(s, "bookmarks", 2, "Bookmarks", "R", label="Bookmarks", text=[("v", "# Total", "# total", None, None)])
v2 = find(2, "Verse", near=188.1)
stamp_item(s, "prayer", 2, "Prayer Cards", "R", text=[("verse", "Verse #", "Verse #", v2["x1"] + 3, None)])
stamp_item(s, "candles", 2, "Candles", "R", label="Candles", text=[("v", "# Total", "# total", None, None)])
for id, pre in [("ack", "Acknowledgement Cards"), ("memtube", "Memory Tube Sheet"), ("checks", "Checks Written"), ("music", "Music Downloaded"),
                ("tukios", "Life Stories"), ("oneroom", "Schedule Service in OneRoom")]:
    stamp_item(s, id, 2, pre, "R")
nk = find(2, "NOK added"); ol = find(2, "OneRoom Link Sent")
add(s, dict(id="nok_oneroom", label="NOK added to OneRoom", kind="yn", yn={"Y": circ(2, word(nk, "Y")), "N": circ(2, word(nk, "N"))}))
add(s, dict(id="oneroom_link", label="OneRoom Link Sent", kind="yn", yn={"Y": circ(2, word(ol, "Y")), "N": circ(2, word(ol, "N"))}))
stamp_item(s, "batesville", 2, "Batesville Living", "R")
stamp_item(s, "pallbearers", 2, "Pallbearers", "R", yn=True, label="Pallbearers?")
stamp_item(s, "staff", 2, "Support Staff", "R")
stamp_item(s, "scan_signed", 2, "Signed contract w/ invoice", "R", label="Signed contract w/ invoice (original) – Scanned")
stamp_item(s, "scan_dc", 2, "Certified Copy of DC", "R", label="Certified Copy of DC (copy) – Scanned")

s = sec("File Paperwork Checklist", "File Paperwork")
groups = {"Initial Info/Custody/Personal Effects": [], "Authorizations & Permits": [], "Cremation Documents, if applicable": [], "Contracts, Insurance, Billing and Payment": []}
for l in LINES:
    if l["p"] == 2 and l["t"].startswith("¨"):
        name = l["t"][1:].replace(" Required", "").strip()
        bx = l["w"][0]
        it = dict(id="fp_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:28], label=name, kind="box",
                  box=dict(p=2, x0=r1(bx[0] + 0.6), x1=r1(bx[0] + 6.1), y0=r1(bx[1] + 0.1), y1=r1(bx[1] + 5.6)), y=l["y0"])
        add(s, it)
for l in LINES:
    if l["p"] == 2 and l["t"] in groups: groups[l["t"]] = l["y0"]
order = sorted(groups.items(), key=lambda kv: kv[1])
for it in s:
    it["group"] = [g for g, y in order if y < it["y"]][-1]; del it["y"]

s = sec("Additional Notes", "Notes")
hn = hlines(2, 30, 580); NOTES_TOP = [h for h in hn if 700 < h < 730][-1] + 1.0; NOTES_BOT = max(hn)
add(s, dict(id="notes", label="Additional notes", kind="notes", area=dict(p=2, x0=24.0, x1=586.0, y0=r1(NOTES_TOP), y1=r1(NOTES_BOT - 1.5), lh=11.4)))

# header blanks
def under(p, prefix, idx=1, xmax=None):
    l = find(p, prefix, xmax=xmax); w = [w for w in l["w"] if w[4].startswith("___")][0]
    return dict(p=p, x0=r1(w[0] + 2), x1=r1(w[2] - 1), base=r1(w[3] - 2.0))
d1 = find(1, "Deceased"); dw = [w for w in d1["w"] if w[4].startswith("___")]
HEADER = {
    "deceased": [dict(p=1, x0=r1(dw[0][0] + 2), x1=r1(dw[0][2] - 1), base=r1(dw[0][3] - 2)), under(2, "Deceased")],
    "dod": [dict(p=1, x0=r1(dw[1][0] + 2), x1=r1(dw[1][2] - 1), base=r1(dw[1][3] - 2))],
    "fd": [under(1, "FD:")],
    "contract": [under(1, "Contract #"), under(2, "Contract #")],
    "dob": [under(1, "DOB")],
    "chapel": [under(1, "Chapel")],
}
js = "/* Generated by tools/build_checklist_map.py — do not edit by hand. Points, top-left origin, 612x792. */\nwindow.CK_MAP=" + json.dumps(dict(sections=SECTIONS, header=HEADER), ensure_ascii=False, separators=(",", ":")) + ";\n"
open(OUT, "w").write(js)
n = sum(len(x["items"]) for x in SECTIONS)
print("sections", len(SECTIONS), "items", n, "bytes", len(js))
