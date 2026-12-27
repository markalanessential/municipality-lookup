"""Tests for Contract Needs map, upload decoding, multi-case postprocessing, and routes."""
import base64
import json
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient

from app import auth, contract_needs, main, uploads

ROOT = Path(__file__).resolve().parents[1]


def test_contract_needs_map_exact_wording():
    raw = (ROOT / "app/static/contract-needs/map.js").read_text(encoding="utf-8")
    obj = json.loads(raw.split("window.CONTRACT_NEEDS_MAP =", 1)[1].strip().rstrip(";"))
    assert obj["page"] == {"w": 612.0, "h": 792.0}
    assert len(obj["blanks"]) == 11
    assert len(obj["dropoff_lines"]) == 5
    items = {it["id"]: it for it in obj["items"]}
    assert len(items) == 26
    assert items["cemetery_equip"]["form_text"] == "Order Cemetery Equip. (Device/ Tent/ Chairs)"
    assert items["memorial_package"]["form_text"] == "Memorial Package: Basic or Personal series"
    assert items["prayer_cards_dvd"]["form_text"] == "Prayer Cards/Acknowledgement Cards/DVD"
    assert items["hairdresser"]["form_text"] == "Hairdresser - preferred by when?"
    assert items["gratuities"]["form_text"] == "Gratuities Needed (Who & Amount)"
    assert len(items["gratuities"]["lines"]) == 3


def test_decode_uploads_pdf_and_image():
    pdf_b64 = base64.b64encode(b"%PDF-1.4 sample").decode("ascii")
    img_b64 = base64.b64encode(b"\xff\xd8\xff\xe0jpg").decode("ascii")
    out = uploads.decode_uploads(
        [f"data:application/pdf;base64,{pdf_b64}", f"data:image/jpeg;base64,{img_b64}"],
        allow_pdf=True,
    )
    assert [m for m, _ in out] == ["application/pdf", "image/jpeg"]
    with pytest.raises(uploads.UploadError):
        uploads.decode_uploads([f"data:application/pdf;base64,{pdf_b64}"], allow_pdf=False)


def test_postprocess_multicase_and_strict_cleanup():
    raw = {
        "cases": [
            {
                "header": {
                    "deceased": "John A. Smith",
                    "case_number": "26-104",
                    "ch_day": "Tue 12/29",
                    "graveside": "Not listed",
                },
                "items": [
                    {"id": "assign_staff", "status": "none", "text": "Mark, Dave, Sarah", "reason": "Pink-highlighted staff on schedule"},
                    {"id": "order_urn", "status": "need", "text": "Mahogany Classic", "reason": "Ordered, not paid"},
                    {"id": "cemetery_equip", "status": "need", "subs": ["device", "chairs", "bogus"]},
                    {"id": "military_honors", "status": "na", "text": "should clear", "subs": ["x"], "reason": "Veteran = No"},
                    {"id": "verify_clergy", "status": "none", "text": ""},
                    {"id": "not_a_real_item", "status": "need"},
                ],
                "dropoff": "Clothing, pictures, payment",
                "summary_note": "Matched Smith from folder + Tuesday schedule.",
            },
            {
                "header": {
                    "deceased": "Mary Jones",
                    "fs_day": "Wed 12/30",
                    "fs_time": "11:00 AM",
                    "graveside": "White Chapel, Wed 12/30 11:30 AM",
                },
                "items": [{"id": "verify_clergy", "status": "need", "reason": "Clergy not verified"}],
                "dropoff": "None",
                "summary_note": "Matched Jones from weekly schedule.",
            },
        ]
    }
    cases = contract_needs.postprocess(raw)
    assert len(cases) == 2
    c0 = cases[0]
    assert c0["header"]["deceased"] == "John A. Smith"
    assert c0["header"]["graveside"] == ""
    assert c0["dropoff"] == ""
    assert c0["items"]["assign_staff"] == {
        "status": "none",
        "text": "Mark, Dave, Sarah",
        "subs": [],
        "reason": "Pink-highlighted staff on schedule",
    }
    assert c0["items"]["order_urn"]["status"] == "need"
    assert c0["items"]["order_urn"]["text"] == ""
    assert c0["items"]["cemetery_equip"]["subs"] == ["device", "chairs"]
    assert c0["items"]["military_honors"] == {"status": "na", "text": "", "subs": [], "reason": "Veteran = No"}
    assert "verify_clergy" not in c0["items"]
    assert "not_a_real_item" not in c0["items"]
    assert cases[1]["header"]["deceased"] == "Mary Jones"
    assert cases[1]["header"]["graveside"] == "White Chapel, Wed 12/30 11:30 AM"
    assert cases[1]["dropoff"] == ""


@pytest.mark.parametrize("bad", ["None", "N/A", "na", "No", "Not listed", "No graveside", "No graveside service", "TBD", "Unknown", "-", "—"])
def test_graveside_placeholder_stripped(bad):
    cases = contract_needs.postprocess({"cases": [{"header": {"deceased": "Test", "graveside": bad}, "items": []}]})
    assert cases[0]["header"]["graveside"] == ""


def test_contract_needs_routes(monkeypatch):
    monkeypatch.setenv("PASSCODE_HASH", auth.make_hash("1234"))
    client = TestClient(main.app)
    r_login = client.post("/login", content="passcode=1234", headers={"Content-Type": "application/x-www-form-urlencoded"})
    assert r_login.status_code in (200, 303)
    r = client.get("/contract-needs")
    assert r.status_code == 200
    assert "Contract Needs" in r.text
    assert r.headers.get("cache-control") == "no-store"

    r_empty = client.post("/api/contract-needs/autofill", json={"files": [], "text": ""})
    assert r_empty.status_code == 400

    fake_resp = {
        "cases": [
            {
                "header": {"deceased": "Robert Miller", "ch_day": "Mon 12/28", "ch_time": "4-7 PM"},
                "items": [{"id": "obit_online", "status": "need", "reason": "Obit not posted yet"}],
                "dropoff": "Suit and tie",
                "summary_note": "Autofilled from schedule.",
            }
        ]
    }
    with patch("app.gemini.generate_json", new=AsyncMock(return_value=fake_resp)):
        r_ok = client.post("/api/contract-needs/autofill", json={"files": [], "text": "Robert Miller Mon 4-7 PM"})
        assert r_ok.status_code == 200
        assert r_ok.headers.get("cache-control") == "no-store"
        data = r_ok.json()
        assert len(data["cases"]) == 1
        assert data["cases"][0]["header"]["deceased"] == "Robert Miller"


def test_gratuities_text_kept_only_when_need_and_rules_in_prompt():
    raw = {
        "cases": [
            {
                "header": {"deceased": "Alice Brown"},
                "items": [
                    {"id": "gratuities", "status": "need", "text": "Pastor Smith $200", "reason": "Ck. Req. blank"},
                    {"id": "order_casket", "status": "need", "text": "Should be blank"},
                ],
            }
        ]
    }
    cases = contract_needs.postprocess(raw)
    assert cases[0]["items"]["gratuities"]["text"] == "Pastor Smith $200"
    assert cases[0]["items"]["order_casket"]["text"] == ""
    assert "Brockton" in contract_needs.SYSTEM
    assert "Ck. Req." in contract_needs.SYSTEM
    assert "pink" in contract_needs.SYSTEM.lower()


def test_done_status_preserves_check_only_no_wording():
    raw = {
        "cases": [
            {
                "header": {"deceased": "Carl Evans"},
                "items": [
                    {"id": "obit_online", "status": "done", "text": "Posted 12/26 MD", "reason": "Initialed in right column"},
                    {"id": "notify_dr_dc", "status": "done"},
                ],
            }
        ]
    }
    cases = contract_needs.postprocess(raw)
    assert cases[0]["items"]["obit_online"] == {"status": "done", "text": "", "subs": [], "reason": ""}
    assert cases[0]["items"]["notify_dr_dc"] == {"status": "done", "text": "", "subs": [], "reason": ""}


def test_user_notes_and_prearrangement_dropoff_preserved():
    # Single case where Gemini omitted user_notes -> deterministically attached to dropoff
    raw_single = {
        "cases": [
            {
                "header": {"deceased": "Arthur Pendelton"},
                "items": [],
                "dropoff": "Arrangements: Mon 12/28 10:00 AM with daughter Susan Pendelton. First call note: family bringing DD-214.",
            }
        ]
    }
    cases = contract_needs.postprocess(raw_single, user_notes="Call cemetery Monday morning")
    assert len(cases) == 1
    assert "Arrangements: Mon 12/28 10:00 AM" in cases[0]["dropoff"]
    assert "Susan Pendelton" in cases[0]["dropoff"]
    assert "Call cemetery Monday morning" in cases[0]["dropoff"]

    # Generic boilerplate stripped
    for bad in ("None", "N/A", "Clothing, pictures, payment", "Clothing, pictures, payment, etc."):
        c = contract_needs.postprocess({"cases": [{"header": {"deceased": "Test"}, "items": [], "dropoff": bad}]})
        assert c[0]["dropoff"] == ""
