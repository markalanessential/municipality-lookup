"""Sanity checks on the Digital Checklist coordinate map (app/static/checklist/map.js)."""
import json
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "app/static/checklist/map.js"
MAP = json.loads(SRC.read_text().split("window.CK_MAP=", 1)[1].rstrip().rstrip(";"))


def _items():
    for s in MAP["sections"]:
        yield from s["items"]


def test_ids_unique_and_sections():
    ids = [it["id"] for it in _items()]
    assert len(ids) == len(set(ids))
    assert len(MAP["sections"]) >= 13


def test_marks_on_page_and_cells_dont_overlap():
    cells = []
    for it in _items():
        for c in [it.get("stamp"), it.get("box"), *(it.get("cols") or {}).values()]:
            if not c:
                continue
            assert 0 < c["x0"] < c["x1"] < 612 and 0 < c["y0"] < c["y1"] < 792
            assert c["y1"] - c["y0"] >= 5
            cells.append(c)
        for f in it.get("fields") or []:
            assert 0 < f["x0"] < f["x1"] < 612 and 0 < f["base"] < 792, it["id"]
    for i, a in enumerate(cells):
        for b in cells[i + 1:]:
            if a["p"] != b["p"]:
                continue
            ox = min(a["x1"], b["x1"]) - max(a["x0"], b["x0"])
            oy = min(a["y1"], b["y1"]) - max(a["y0"], b["y0"])
            assert ox <= 0.5 or oy <= 0.5, (a, b)


def test_header_blanks():
    for k in ("deceased", "dod", "fd", "contract", "dob", "chapel"):
        assert MAP["header"][k]
    assert {b["p"] for b in MAP["header"]["deceased"]} == {1, 2}
