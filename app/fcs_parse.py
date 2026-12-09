"""Turn pasted first-call text into First Call Sheet fields with Gemini. Nothing is stored or logged."""
import re
from datetime import datetime
from zoneinfo import ZoneInfo

from . import gemini

KEYS = [
    "call_received_by", "caller_name", "caller_relationship", "caller_phone",
    "deceased_name", "dod", "dod_time", "dod_ampm", "age", "height", "weight", "dob", "ssn", "sex",
    "home_address", "home_city", "home_state", "home_zip", "place_of_death",
    "removal_facility", "family_present", "removal_address", "removal_city", "removal_state", "removal_zip",
    "removal_phone", "morgue_room", "removal_permission", "removal_provided_by", "removal_relation", "removal_datetime",
    "me_notified", "me_released", "me_autopsy", "county_investigator", "me_phone", "me_fax",
    "nok_name", "nok_relationship", "nok_address", "nok_city", "nok_state", "nok_zip", "nok_phone", "nok_alt_phone",
    "nok_email", "nok_notified",
    "physician", "physician_address", "physician_office_phone", "physician_cell",
    "removal_team", "dispatch_date", "dispatch_time", "dispatch_ampm",
    "service_type", "viewing", "embalm_permission", "embalm_provided_by", "embalm_relation", "embalm_datetime",
    "prearranged", "away_from_home", "arr_date", "arr_time", "arr_ampm", "arr_funeral_home",
    "heard_about_text", "referred_by", "previously_served",
]
YN = {"family_present", "removal_permission", "me_notified", "me_released", "me_autopsy", "nok_notified", "viewing",
      "embalm_permission", "prearranged", "away_from_home", "previously_served"}
AMPM = {"dod_ampm", "dispatch_ampm", "arr_ampm"}
DATES = {"dod", "dob", "dispatch_date", "arr_date"}

SCHEMA = {
    "type": "object",
    "properties": {k: {"type": "string"} for k in KEYS} | {
        "notes": {"type": "array", "items": {"type": "string"}},
        "veteran": {"type": "boolean"},
    },
}

SYSTEM = """You extract information from a funeral home "first call" message (often terse, all caps, misspelled, dictated by police or hospice) into the fields of the NFSGI First Call Sheet. Return ONLY JSON.

ABSOLUTE RULE: never invent facts. If something isn't in the text, return "" for it (false for veteran). Only fix obvious spelling typos in names (e.g. "Patrica" -> "Patricia", "Barba" -> "Barbara") when the intended spelling is clear.

Field guide:
- caller_name: who called (person and title, e.g. "Trooper Gulini"). caller_relationship: for police, hospice, nursing home or hospital callers use their AGENCY/organization (e.g. "NYS Police", "Essentia Hospice"); for family use the relationship (e.g. "Son"). caller_phone: caller's phone, format 315-555-0100.
- deceased_name: full name of the deceased, with middle initials followed by a period ("Rebecca A. Pritchard-Kultz").
- dod: date of death MM/DD/YYYY ONLY if the text gives one; otherwise "". dob: MM/DD/YYYY (expand 2-digit years: 00-26 -> 20xx, else 19xx).
- dod_time: time of death as written on the sheet, without AM/PM. A range "0200-0400" -> "2-4:00"; "503" -> "5:03"; "8:10" -> "8:10". dod_ampm: "AM" or "PM" if stated; otherwise infer from context (overnight/early-morning windows like 0200-0400 -> AM; a time like 5:03 with no hint -> "").
- age: leave "" (the server computes it). height, weight: weight like "150 LBS" -> "150 lbs".
- ssn: format "123/45/6789". sex: "Male"/"Female" only if stated or clearly implied by pronouns in the text.
- home_address/home_city/home_state/home_zip: the deceased's home. Street with a period after abbreviations ("7984 Spruce Hill Dr."). State like "NY".
- place_of_death: where they died. If they died at home: "Home - <street>, <city>, <state> <zip>" with periods after abbreviations ("Home - 7984 Spruce Hill Dr., Clay, NY 13041"). If at a hospital/facility, name it.
- removal_facility: location for removal; "Residence" when the deceased is at home. removal_address/...: same as home for home deaths unless the text says otherwise.
- family_present: "Y"/"N" from "family present yes/no". me_released: "Y"/"N" from "released yes/no". prearranged: "Y"/"N" from "prearranged yes/no"; if it says unknown, leave "".
- nok_name: next of kin. Two people are joined with " & " ("Patricia Keefe & Barbara Bull"). nok_relationship capitalized, keeping the plural exactly as in the text (text says "daughters" -> "Daughters"). nok_phone and nok_alt_phone: NOK phones.
- physician: the physician, prefixed "Dr. " ("Dr. Ronald Heberger"); physician_office_phone: their phone.
- service_type: "Cremation" or "Burial" only if mentioned.
- veteran: true only if the text says veteran.
- notes: up to 4 short lines for the removal team/notes section: logistics and instructions from the text (e.g. location in the house, steps, pets, entrance, "please call with ETA") plus a first line "Call from <agency>." when the caller is an agency, and the weight. Rewrite terse caps into clean sentence case, keep the meaning, don't add facts. Example for "150 LBS. IN BASEMENT. HAS 3 CATS. BACK ENTRANCE EASIER. PLEASE CALL WITH ETA." from NYS Police: ["Call from NYS Police. 150 lbs. In basement. Has 3 cats.", "Back entrance is easier to enter the house through.", "Please call with ETA."].
All other keys: fill only if clearly stated."""


def _norm_phone(s):
    d = re.sub(r"\D", "", s)
    if len(d) == 11 and d[0] == "1":
        d = d[1:]
    return f"{d[:3]}-{d[3:6]}-{d[6:]}" if len(d) == 10 else s.strip()


def _date(s):
    m = re.match(r"^\s*(\d{1,2})[/\-. ](\d{1,2})[/\-. ](\d{2,4})\s*$", s)
    if not m:
        return s.strip()
    y = m[3]
    if len(y) == 2:
        y = ("20" if int(y) <= 26 else "19") + y
    return f"{int(m[1]):02d}/{int(m[2]):02d}/{y}"


def _age(dob, dod):
    try:
        b = datetime.strptime(dob, "%m/%d/%Y"); d = datetime.strptime(dod, "%m/%d/%Y")
    except ValueError:
        return ""
    a = d.year - b.year - ((d.month, d.day) < (b.month, b.day))
    return str(a) if 0 <= a < 125 else ""


def postprocess(raw: dict) -> dict:
    out = {}
    for k in KEYS:
        v = raw.get(k, "")
        v = v.strip() if isinstance(v, str) else ""
        out[k] = v
    for k in list(out):
        if k.endswith("phone") or k.endswith("fax") or k == "physician_cell":
            out[k] = _norm_phone(out[k]) if out[k] else ""
    for k in YN:
        v = out[k].strip().lower()
        out[k] = "Y" if v in ("y", "yes", "true") else "N" if v in ("n", "no", "false") else ""
    for k in AMPM:
        v = out[k].strip().upper().replace(".", "")
        out[k] = v if v in ("AM", "PM") else ""
    if out["sex"].lower() in ("male", "m"):
        out["sex"] = "Male"
    elif out["sex"].lower() in ("female", "f"):
        out["sex"] = "Female"
    else:
        out["sex"] = ""
    if out["service_type"].lower().startswith("crem"):
        out["service_type"] = "Cremation"
    elif out["service_type"].lower().startswith("bur"):
        out["service_type"] = "Burial"
    else:
        out["service_type"] = ""
    for k in DATES:
        if out[k]:
            out[k] = _date(out[k])
    now = datetime.now(ZoneInfo("America/New_York"))
    out["call_date"] = now.strftime("%m/%d/%Y")
    h = now.hour
    out["call_time"] = f"{h % 12 or 12}:{now.minute:02d}"
    out["call_ampm"] = "AM" if h < 12 else "PM"
    if not out["dod"]:
        out["dod"] = out["call_date"]
    out["age"] = _age(out["dob"], out["dod"]) or out["age"]
    for p in ("home", "removal", "nok"):
        if not out[p + "_state"] and out[p + "_city"]:
            out[p + "_state"] = "NY"
    notes = raw.get("notes") or []
    if isinstance(notes, str):
        notes = notes.split("\n")
    out["notes"] = [str(n).strip() for n in notes if str(n).strip()][:4]
    out["checklist"] = {"veteran": True} if raw.get("veteran") is True else {}
    return {k: v for k, v in out.items() if v not in ("", {}, [])}


async def parse_call(text: str, images=None) -> dict:
    now = datetime.now(ZoneInfo("America/New_York"))
    user = f"Today is {now.strftime('%A %m/%d/%Y')}, local time {now.strftime('%-I:%M %p')} (Eastern).\n\nFirst call text:\n\"\"\"\n{text}\n\"\"\""
    if images:
        user += f"\n\nThe {len(images)} attached photo(s) show the first call (handwritten or printed notes, a text message screenshot, etc.). Read them carefully and combine with any text above."
    raw = await gemini.generate_json(SYSTEM, user, SCHEMA, images=images)
    return postprocess(raw if isinstance(raw, dict) else {})
