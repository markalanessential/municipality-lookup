"""Autofill Contract Needs form(s) from uploaded checklists, schedules, screenshots, or file-folder photos.
Nothing is stored or logged; all files stay in memory for the single request."""
from datetime import datetime
from zoneinfo import ZoneInfo

from . import gemini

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

SYSTEM = """You are assisting a New York funeral director (New Comer Cremations & Funerals) filling out "Contract Needs" forms on Sunday for the Monday morning staff meeting.

You will receive one or more uploaded photos, screenshots, and/or PDFs (plus optional typed notes). These may include:
1. A photo of physical case file folders with deceased names written at the top — these identify which cases need Contract Needs forms this week.
2. A photo or screenshot of the weekly service schedule showing calling hours, funeral services, graveside services, dates/days, times, family arrival times, locations, clergy, cemeteries, etc.
3. Filled or partially filled Case Record Checklists (PDF or photo/screenshot), contracts, or service notes.

MULTI-CASE RULES:
- If a file-folder photo shows multiple deceased names, create one entry in "cases" for EACH visible deceased name, and cross-reference each person against the weekly schedule and any uploaded checklists to populate their details.
- If a weekly schedule shows multiple cases (and no file-folder photo narrows them down), create one entry in "cases" for each distinct case on the schedule.
- If the uploads are for a single case (e.g., one checklist PDF or one case's screenshots), return a 1-element "cases" array.

STRICT ITEM MARKING RULES (CRITICAL — FOLLOW EXACTLY):
Each Contract Needs item has status "need" (will be CIRCLED on the form) or "na" (will have a SLASH drawn through it). Omit items that are already completed or where there is no clear evidence either way.
- Mark status = "need" ONLY for items that are:
  (a) partially filled / started on a checklist (e.g., an urn/casket/vault model or price is listed, or "Ordered" is stamped, without final completion), OR
  (b) clearly apply to THIS specific service and are still incomplete (e.g., calling hours or funeral service is scheduled and clergy/cemetery/staff/hearse/limo/obit/DC/Tukios/memorial package clearly applies to this case and is not yet initialed/stamped done; or Veteran = Yes with Military Honors/Flag/VA Marker not yet completed).
- NEVER generically mark "need" for items that may or may not apply depending on the service! When uncertain or not mentioned, OMIT the item (do not guess "need").
- Mark status = "na" (slash through) ONLY when the documents clearly show that item does NOT apply to this case:
  - Veteran = No -> military_honors, flag_app, va_marker = "na".
  - Direct cremation / no visitation or services -> order_casket, order_vault, order_limo, order_hearse, cemetery_equip, hairdresser, verify_clergy, contact_cemetery = "na" (unless cemetery/clergy is explicitly used).
  - Burial with no cremation -> order_urn = "na" (and engraving = "na" if no urn/engraving applies).
  - No graveside / no cemetery burial -> order_vault, cemetery_equip = "na".
  - If an item is already clearly completed/initialed/stamped done on the checklist, OMIT it (neither "need" nor "na").

EXACT ITEM IDS:
- verify_clergy: Verify Clergy
- contact_cemetery: Contact Cemetery
- assign_staff: Assign support staff for work needed
- order_urn: Order Urn (model) [put model in text]
- engraving: Engraving? (what) [put engraving details in text]
- order_casket: Order Casket (model) [put model in text]
- order_vault: Order Vault (model) [put model in text]
- order_limo: Order Limo 10 Pass.
- order_hearse: Order Hearse
- cemetery_equip: Order Cemetery Equip. (Device/ Tent/ Chairs) [subs: "device", "tent", "chairs"]
- military_honors: Military Honors (Branch) [put branch in text]
- flag_app: Flag Application
- va_marker: VA Marker Application
- ss_form: Social Security Form to be sent
- obit_paper: Obituary needs to be sent to paper
- obit_online: Obituary needs to be posted online
- clergy_record: Clergy Record
- hairdresser: Hairdresser - preferred by when? [put day/time in text]
- memorial_package: Memorial Package: Basic or Personal series [subs: "basic", "personal"]
- prayer_cards_dvd: Prayer Cards/Acknowledgement Cards/DVD [subs: "prayer_cards", "ack_cards", "dvd"]
- tukios_link: Tukios link needs to be sent
- order_flowers: Order Flowers
- notify_dr_dc: Notify Dr. for Death Certificate
- complete_dc: Complete Death Certificate
- file_dc: File Death Certificate
- gratuities: Gratuities Needed (Who & Amount) [put who & amount in text]

FORMATTING:
- Never invent names, dates, times, locations, or models not present in the uploads or notes.
- Keep Day concise (e.g. "Mon 12/28" or "Tuesday 12/29"), Time concise (e.g. "4-7 PM" or "10:00 AM").
- Put anything the family is expected to drop off (clothing, pictures, payment, DD-214, jewelry, etc.) in dropoff.
- Give each marked item a short 3-8 word reason (e.g. "Urn listed, not yet completed" or "Veteran = No on checklist").
- Give each case a concise 1-sentence summary_note."""

_HEADER_SCHEMA = {
    "type": "OBJECT",
    "properties": {k: {"type": "STRING"} for k in HEADER_KEYS},
}

_ITEM_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "id": {"type": "STRING", "enum": list(ITEM_IDS)},
        "status": {"type": "STRING", "enum": ["need", "na"]},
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


def postprocess(raw: dict) -> list[dict]:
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
        items = {}
        for it in (c.get("items") or []):
            if not isinstance(it, dict):
                continue
            iid = str(it.get("id") or "").strip()
            if iid not in valid_ids:
                continue
            status = str(it.get("status") or "").strip().lower()
            if status not in ("need", "na"):
                continue
            text = _clean_str(it.get("text"), 240)
            reason = _clean_str(it.get("reason"), 100)
            allowed_subs = SUB_OPTIONS.get(iid, ())
            subs_raw = it.get("subs") if isinstance(it.get("subs"), list) else []
            subs = [s for s in (str(x).strip().lower() for x in subs_raw) if s in allowed_subs]
            subs = list(dict.fromkeys(subs))
            if status == "na":
                text = ""
                subs = []
            items[iid] = {"status": status, "text": text, "subs": subs, "reason": reason}
        dropoff = " ".join(str(c.get("dropoff") or "").split())[:500]
        summary_note = _clean_str(c.get("summary_note"), 220)
        if any(header.values()) or items or dropoff:
            out.append({
                "header": header,
                "items": items,
                "dropoff": dropoff,
                "summary_note": summary_note,
            })
    return out


async def autofill(text: str, files: list | None = None) -> list[dict]:
    now = datetime.now(ZoneInfo("America/New_York"))
    parts = [f"Today is {now.strftime('%A %m/%d/%Y')}, local time {now.strftime('%-I:%M %p')} (Eastern)."]
    if files:
        parts.append(
            f"Analyze the {len(files)} attached file(s) (photos of case file folders, weekly service schedule, "
            "screenshots, and/or Case Record Checklist PDFs) and populate the Contract Needs form(s)."
        )
    if text:
        parts.append(f'Additional notes from the funeral director:\n"""\n{text}\n"""')
    user = "\n\n".join(parts)
    raw = await gemini.generate_json(SYSTEM, user, SCHEMA, images=files, timeout=65.0)
    return postprocess(raw if isinstance(raw, dict) else {})
