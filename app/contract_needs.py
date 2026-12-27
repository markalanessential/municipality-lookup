"""Autofill Contract Needs form(s) from uploaded checklists, schedule book photos, screenshots, or file-folder photos.
Nothing is stored or logged; all files stay in memory for the single request."""
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from . import gemini

# Stronger vision models first so handwritten schedule books & Case Record Checklists are read accurately.
VISION_MODELS = [
    "gemini-3.6-flash",
    "gemini-2.5-flash",
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
]

HEADER_KEYS = (
    "deceased",
    "case_number",
    "ch_day",
    "ch_time",
    "ch_arrival",
    "ch_location",
    "fs_day",
    "fs_time",
    "fs_arrival",
    "fs_location",
    "graveside",
)

ITEM_IDS = (
    "verify_clergy",
    "contact_cemetery",
    "assign_staff",
    "order_urn",
    "engraving",
    "order_casket",
    "order_vault",
    "order_limo",
    "order_hearse",
    "cemetery_equip",
    "military_honors",
    "flag_app",
    "va_marker",
    "ss_form",
    "obit_paper",
    "obit_online",
    "clergy_record",
    "hairdresser",
    "memorial_package",
    "prayer_cards_dvd",
    "tukios_link",
    "order_flowers",
    "notify_dr_dc",
    "complete_dc",
    "file_dc",
    "gratuities",
)

SUB_OPTIONS = {
    "cemetery_equip": ("device", "tent", "chairs"),
    "memorial_package": ("basic", "personal"),
    "prayer_cards_dvd": ("prayer_cards", "ack_cards", "dvd"),
}

# Only these items may retain autofilled text (all other item text boxes & dropoff stay blank on autofill)
AUTOFILL_TEXT_ITEMS = {"assign_staff", "gratuities"}

_GRAVESIDE_EMPTY_RE = re.compile(
    r"^(?:"
    r"none|n/?a|no|nil|null|tbd|unknown|not\s+listed|none\s+listed|"
    r"no\s+graveside(?:\s+service)?|not\s+applicable|not\s+specified|"
    r"[-–—./\s]+"
    r")$",
    re.IGNORECASE,
)

SYSTEM = """You are assisting a New York funeral director (New Comer Cremations & Funerals) filling out "Contract Needs" forms on Sunday for the Monday morning staff meeting.

You will receive one or more uploaded photos, screenshots, and/or PDFs (plus optional typed notes). Read EVERY handwritten and printed entry carefully. These typically include:
1. A photo of physical case file folders with deceased names written at the top — these identify which cases need Contract Needs forms this week.
2. A photo of the **weekly schedule book** (columns/rows by day and date) containing the exact service details and pink-highlighted staff for each case.
3. Filled or partially filled **Case Record Checklists** (PDF or photo/screenshot), **First Call Sheets**, or contract screenshots.

SCHEDULE BOOK EXTRACTION (CRITICAL — READ CAREFULLY):
- Carefully read the day-of-week and date headers in the weekly schedule book and match EACH deceased person's name to their exact entry (or entries across multiple days, e.g., Calling Hours on Tuesday and Funeral Service on Wednesday).
- Copy the **exact** service details written in the schedule book for that person:
  - ch_day, ch_time, ch_arrival, ch_location: Calling Hours / Visitation / Wake day & date, time, family arrival time, and location.
  - fs_day, fs_time, fs_arrival, fs_location: Funeral Service / Mass / Service day & date, time, family arrival time, and location.
  - graveside: ONLY fill this if a Graveside Service is EXPLICITLY written for that person in the schedule book or documents. If no graveside service is explicitly listed, return "" (EMPTY STRING — never write "None", "N/A", "Not listed", or guess a cemetery).
- NEVER mix up details across different people or different days in the schedule book. If a field is not shown for that person, leave it "".

PINK-HIGHLIGHTED STAFF WORKING (CRITICAL):
- In the schedule book, names or initials highlighted in **pink** directly above a person's service details are the **staff working** that service.
- Extract those exact pink-highlighted staff names/initials into the "assign_staff" item's "text" field (e.g., "Mark, Dave, Sarah").
- If staff are already listed/highlighted in pink for the service, set assign_staff status to "none" (do NOT circle it, just populate its "text") with reason "Pink-highlighted staff on schedule". Only set assign_staff status to "need" if support staff clearly still needs to be assigned.

CASE RECORD CHECKLIST DOMAIN RULES (CRITICAL — FOLLOW EXACTLY):
1. **Ck. Req. column = Check Requested / Check Written:**
   - Look closely at the "Ck. Req." column on cash-advance / gratuity / merchandise rows (Clergy honorarium, Organist, Cemetery, etc.).
   - If a row has **initials or a date under "Ck. Req."**, that means **the check has ALREADY been written** — do NOT mark "gratuities" for that row!
2. **Clergy & Honorarium / Gratuities:**
   - Read the Clergy row and any Honorarium / Gratuity / Organist / Soloist / Cemetery fee rows carefully.
   - If Clergy is listed on the checklist or schedule: check whether Verify Clergy / Clergy Record rows are initialed/done. If NOT initialed, mark "verify_clergy" and/or "clergy_record" as "need".
   - If Clergy (or Organist, etc.) has an honorarium/gratuity amount listed AND "Ck. Req." is **BLANK** (not initialed), mark "gratuities" as "need" and put the exact "<Who> <Amount>" written on the checklist into gratuities "text" (e.g. "Pastor Smith $200").
   - If "Ck. Req." IS initialed for that honorarium/gratuity, the check is already written — do NOT include it in "gratuities"!
3. **Brockton Rental Casket:**
   - New Comer already has the **Brockton** rental casket in-house and NEVER orders it.
   - If the checklist or contract lists "Brockton" or a rental casket, do NOT mark "order_casket" as "need" (omit it completely).

PRE-ARRANGEMENT CALLS & BOTTOM NOTES ("dropoff") (CRITICAL):
- **Pre-arrangement calls (not met with yet):** Some cases in the file folders, schedule book, or First Call Sheets are calls the funeral home has NOT met with yet, with arrangements scheduled. Still create a Contract Needs entry for each such call with their Deceased Name (and Case Number if shown), and put into "dropoff" (the bottom notes section):
  1. Scheduled **arrangement day & time** (e.g., "Arrangements: Mon 12/28 at 10:00 AM"),
  2. **Who is coming in** to make arrangements (name and relationship from the First Call Sheet or schedule),
  3. **Any actual notes written on the First Call Sheet** (concise/verbatim, never invented).
  Do NOT invent Calling Hours / Funeral / Graveside times or guess circles/slashes for a call whose arrangements haven't happened yet.
- **Funeral director's typed notes:** Whenever the funeral director provides typed notes, ALWAYS include those notes in "dropoff" for the matching case (or for the single case if only one case is returned).
- **Anti-hallucination rule for "dropoff":** NEVER invent generic family drop-off items (like "Clothing, pictures, payment") if they were NOT explicitly written on the uploaded documents or typed by the user! If neither the user typed notes nor the documents explicitly contain arrangement details / First Call Sheet notes / specific drop-off items, return dropoff = "".

ITEM TEXT BOXES ON AUTOFILL (CRITICAL):
- Do NOT put text into ANY other item's "text" field (leave text = "" for order_urn, engraving, order_casket, order_vault, military_honors, hairdresser). The funeral director fills those in himself and does not want to erase prefilled text.
- ONLY "assign_staff" (pink-highlighted staff from schedule book) and "gratuities" (unwritten honorarium/gratuity where Ck. Req. is blank) may have "text".

MULTI-CASE RULES:
- If a file-folder photo shows multiple deceased names, create one entry in "cases" for EACH visible deceased name, and cross-reference each person against the weekly schedule book and any uploaded checklists.
- If a weekly schedule book shows multiple cases (and no file-folder photo narrows them down), create one entry in "cases" for each distinct case on the schedule.
- If the uploads are for a single case, return a 1-element "cases" array.

STRICT ITEM MARKING RULES:
Each Contract Needs item has status:
- "need" (CIRCLED on the form): ONLY for items that are (a) partially filled / started on a checklist (e.g., an urn/casket/vault row has a charge or "Ordered" without final completion — EXCEPT Brockton rental casket), OR (b) clearly apply to THIS specific service and are NOT yet initialed/completed (e.g., scheduled calling hours/funeral/clergy/cemetery/obit/DC/Tukios/memorial package not yet initialed; or Veteran = Yes with Military Honors/Flag/VA Marker not yet completed).
- "done" (CHECKMARK ✓ on the form — NO wording): On the Case Record Checklist, **initials and/or a date in the column to the right of a task** (or under Ordered/Paid/Ck. Req. as applicable) means that task is **already completed**. Mark those completed tasks as status = "done" (with text = "" and reason = "") so a simple blue checkmark ✓ is drawn beside the item on Contract Needs — do NOT include extra wording!
- "na" (SLASH / through the item): ONLY when the documents clearly show that item does NOT apply to this case:
  - Veteran = No -> military_honors, flag_app, va_marker = "na".
  - Direct cremation / no visitation or services -> order_casket, order_vault, order_limo, order_hearse, cemetery_equip, hairdresser, verify_clergy, contact_cemetery = "na" (unless cemetery/clergy is explicitly used).
  - Burial with no cremation -> order_urn = "na" (and engraving = "na" if no urn/engraving applies).
  - No graveside / no cemetery burial -> order_vault, cemetery_equip = "na".
- OMIT (leave "none"): NEVER generically mark "need" for items that may or may not apply depending on the service! When uncertain or not indicated either way, OMIT the item.

EXACT ITEM IDS:
- verify_clergy: Verify Clergy
- contact_cemetery: Contact Cemetery
- assign_staff: Assign support staff for work needed [may have "text": pink-highlighted staff from schedule book]
- order_urn: Order Urn (model)
- engraving: Engraving? (what)
- order_casket: Order Casket (model) [NEVER mark for Brockton rental casket]
- order_vault: Order Vault (model)
- order_limo: Order Limo 10 Pass.
- order_hearse: Order Hearse
- cemetery_equip: Order Cemetery Equip. (Device/ Tent/ Chairs) [subs: "device", "tent", "chairs"]
- military_honors: Military Honors (Branch)
- flag_app: Flag Application
- va_marker: VA Marker Application
- ss_form: Social Security Form to be sent
- obit_paper: Obituary needs to be sent to paper
- obit_online: Obituary needs to be posted online
- clergy_record: Clergy Record
- hairdresser: Hairdresser - preferred by when?
- memorial_package: Memorial Package: Basic or Personal series [subs: "basic", "personal"]
- prayer_cards_dvd: Prayer Cards/Acknowledgement Cards/DVD [subs: "prayer_cards", "ack_cards", "dvd"]
- tukios_link: Tukios link needs to be sent
- order_flowers: Order Flowers
- notify_dr_dc: Notify Dr. for Death Certificate
- complete_dc: Complete Death Certificate
- file_dc: File Death Certificate
- gratuities: Gratuities Needed (Who & Amount) [may have "text": "<Who> <Amount>" ONLY when Ck. Req. is NOT initialed]

FORMATTING:
- Never invent names, dates, times, or locations not present in the uploads or notes.
- Keep Day concise (e.g. "Mon 12/28" or "Tue 12/29"), Time concise (e.g. "4-7 PM" or "10:00 AM").
- Give each marked item a short 3-8 word reason.
- Give each case a concise 1-sentence summary_note."""

_HEADER_SCHEMA = {
    "type": "OBJECT",
    "properties": {k: {"type": "STRING"} for k in HEADER_KEYS},
}

_ITEM_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "id": {"type": "STRING", "enum": list(ITEM_IDS)},
        "status": {"type": "STRING", "enum": ["need", "done", "na", "none"]},
        "text": {"type": "STRING"},
        "subs": {"type": "ARRAY", "items": {"type": "STRING"}},
        "reason": {"type": "STRING"},
    },
    "required": ["id", "status"],
}

SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "cases": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "header": _HEADER_SCHEMA,
                    "items": {"type": "ARRAY", "items": _ITEM_SCHEMA},
                    "dropoff": {"type": "STRING"},
                    "summary_note": {"type": "STRING"},
                },
                "required": ["header", "items"],
            },
        }
    },
    "required": ["cases"],
}


def _clean_str(val, limit: int = 200) -> str:
    return " ".join(str(val or "").split())[:limit]


_DROPOFF_GENERIC_RE = re.compile(
    r"^(?:"
    r"none|n/?a|no|nil|null|tbd|unknown|not\s+listed|none\s+listed|"
    r"clothing,?\s*pictures,?\s*payment(?:,?\s*etc\.?)?|"
    r"[-–—./\s]+"
    r")$",
    re.IGNORECASE,
)


def _clean_graveside(val) -> str:
    s = _clean_str(val, 120)
    if not s or _GRAVESIDE_EMPTY_RE.match(s):
        return ""
    return s


def _clean_dropoff(val) -> str:
    s = _clean_str(val, 500)
    if not s or _DROPOFF_GENERIC_RE.match(s):
        return ""
    return s


def postprocess(raw: dict, user_notes: str = "") -> list[dict]:
    cases_in = raw.get("cases") if isinstance(raw, dict) else None
    if not isinstance(cases_in, list):
        cases_in = []
    valid_ids = set(ITEM_IDS)
    out = []
    for c in cases_in[:15]:
        if not isinstance(c, dict):
            continue
        hdr_raw = c.get("header") if isinstance(c.get("header"), dict) else {}
        header = {k: _clean_str(hdr_raw.get(k), 120) for k in HEADER_KEYS}
        header["graveside"] = _clean_graveside(header.get("graveside"))
        items = {}
        for it in (c.get("items") or []):
            if not isinstance(it, dict):
                continue
            iid = str(it.get("id") or "").strip()
            if iid not in valid_ids:
                continue
            status = str(it.get("status") or "").strip().lower()
            if status not in ("need", "done", "na", "none"):
                continue
            # Only assign_staff (pink-highlighted staff) and gratuities (unwritten honorarium when status == "need")
            # retain autofilled text; all other item text boxes stay completely blank.
            if iid == "assign_staff":
                text = _clean_str(it.get("text"), 180)
            elif iid == "gratuities" and status == "need":
                text = _clean_str(it.get("text"), 240)
            else:
                text = ""
            reason = _clean_str(it.get("reason"), 100)
            allowed_subs = SUB_OPTIONS.get(iid, ())
            subs_raw = it.get("subs") if isinstance(it.get("subs"), list) else []
            subs = [s for s in (str(x).strip().lower() for x in subs_raw) if s in allowed_subs]
            subs = list(dict.fromkeys(subs))
            if status == "na":
                text = ""
                subs = []
            elif status == "done":
                if iid != "assign_staff":
                    text = ""
                subs = []
                reason = ""
            if status == "none" and not text:
                continue
            items[iid] = {"status": status, "text": text, "subs": subs, "reason": reason}
        dropoff = _clean_dropoff(c.get("dropoff"))
        summary_note = _clean_str(c.get("summary_note"), 220)
        if any(header.values()) or items or dropoff:
            out.append({
                "header": header,
                "items": items,
                "dropoff": dropoff,
                "summary_note": summary_note,
            })

    # Deterministic guarantee: never lose notes the funeral director typed into the notes box
    un = _clean_str(user_notes, 500)
    if un and out:
        if len(out) == 1:
            cur_d = out[0]["dropoff"]
            if not cur_d:
                out[0]["dropoff"] = un
            elif un.lower() not in cur_d.lower():
                out[0]["dropoff"] = (cur_d + " | " + un)[:500]
        elif not any(c["dropoff"] for c in out):
            # Attach to any case whose surname appears in user_notes, else first case
            matched = False
            un_low = un.lower()
            for c in out:
                nm = c["header"].get("deceased", "").strip()
                parts = [p.strip(",.") for p in nm.split() if len(p.strip(",.")) >= 3]
                if parts and parts[-1].lower() in un_low:
                    c["dropoff"] = un
                    matched = True
            if not matched:
                out[0]["dropoff"] = un
    return out


async def autofill(text: str, files: list | None = None) -> list[dict]:
    now = datetime.now(ZoneInfo("America/New_York"))
    parts = [f"Today is {now.strftime('%A %m/%d/%Y')}, local time {now.strftime('%-I:%M %p')} (Eastern)."]
    if files:
        parts.append(
            f"Analyze the {len(files)} attached file(s) (photos of case file folders, weekly schedule book, "
            "screenshots, and/or Case Record Checklist PDFs) and populate the Contract Needs form(s). "
            "Read EVERY handwritten entry carefully: exact service details and pink-highlighted staff from the schedule book, "
            "Clergy & honorarium amounts, and whether Ck. Req. is initialed (meaning the check is already written). "
            "Never mark order_casket for a Brockton rental casket."
        )
    if text:
        parts.append(f'Additional notes from the funeral director:\n"""\n{text}\n"""')
    user = "\n\n".join(parts)
    raw = await gemini.generate_json(
        SYSTEM,
        user,
        SCHEMA,
        images=files,
        timeout=65.0,
        models=VISION_MODELS,
        attempt_timeout=35.0,
    )
    return postprocess(raw if isinstance(raw, dict) else {}, user_notes=text)
