#!/usr/bin/env python3
"""Generate the exact Contract Needs base PDF (/static/contract-needs/form.pdf),
preview PNG (/static/contract-needs/page-1.png), and exact coordinate map
(/static/contract-needs/map.js) in top-left-origin PDF points (612 x 792)."""
import json
import subprocess
from pathlib import Path
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "app/static/contract-needs"
OUT.mkdir(parents=True, exist_ok=True)

W, H = 612.0, 792.0  # US Letter
FONT = "Times-Roman"
BOLD = "Times-Bold"
FS = 11.0  # body font size
TITLE_FS = 12.0
LINE_W = 0.65

LEFT = 72.0
RIGHT = 540.0
RCOL = 318.0
LCOL_END = 290.0


def sw(text: str, font: str = FONT, size: float = FS) -> float:
    return pdfmetrics.stringWidth(text, font, size)


def y_rl(top_y: float) -> float:
    """Convert top-left baseline y to ReportLab bottom-left y."""
    return H - top_y


def draw_underline(c, x0: float, x1: float, base_top: float):
    y = y_rl(base_top + 1.8)
    c.setLineWidth(LINE_W)
    c.line(x0, y, x1, y)


def sub_boxes(label: str, base_x: float, base_top: float, targets: list[tuple[str, str]]):
    out = []
    for sid, word in targets:
        idx = label.find(word)
        assert idx >= 0, f"{word!r} not in {label!r}"
        x0 = base_x + sw(label[:idx])
        x1 = x0 + sw(word)
        out.append({
            "id": sid,
            "label": word,
            "x0": round(x0 - 2.5, 2),
            "y0": round(base_top - 10.2, 2),
            "x1": round(x1 + 2.5, 2),
            "y1": round(base_top + 3.0, 2),
        })
    return out


def build():
    pdf_path = OUT / "form.pdf"
    c = canvas.Canvas(str(pdf_path), pagesize=(W, H))
    c.setTitle("Contract Needs")
    c.setAuthor("Funeral Buddy")
    c.setStrokeColorRGB(0, 0, 0)
    c.setFillColorRGB(0, 0, 0)

    # ---- Title: centered, bold, underlined ----
    title = "Contract Needs"
    tw = sw(title, BOLD, TITLE_FS)
    tx = (W - tw) / 2.0
    ty = 72.0
    c.setFont(BOLD, TITLE_FS)
    c.drawString(tx, y_rl(ty), title)
    c.setLineWidth(0.9)
    c.line(tx, y_rl(ty + 1.8), tx + tw, y_rl(ty + 1.8))

    c.setFont(FONT, FS)
    blanks = {}

    def put_text(x: float, top_y: float, txt: str, font: str = FONT, size: float = FS) -> float:
        c.setFont(font, size)
        c.drawString(x, y_rl(top_y), txt)
        return x + sw(txt, font, size)

    def put_blank(key: str, x0: float, x1: float, top_y: float):
        draw_underline(c, x0, x1, top_y)
        blanks[key] = {"x0": round(x0 + 2, 2), "x1": round(x1 - 2, 2), "base": round(top_y, 2)}

    # ---- Header / Service Plan ----
    y = 104.0
    x = put_text(LEFT, y, "Deceased Name ")
    put_blank("deceased", x, 294.0, y)
    x2 = put_text(318.0, y, "Case Number ")
    put_blank("case_number", x2, 468.0, y)

    # Service Plan block
    y = 122.0
    put_text(LEFT, y, "Service Plan:")
    sp_x = 144.0
    x = put_text(sp_x, y, "Calling Hours (Day) ")
    put_blank("ch_day", x, 290.0, y)
    x = put_text(293.0, y, "(Time) ")
    put_blank("ch_time", x, 378.0, y)
    x = put_text(381.0, y, "Family arrival (time) ")
    put_blank("ch_arrival", x, RIGHT, y)

    y = 138.0
    x = put_text(sp_x, y, "Location of Calling Hours ")
    put_blank("ch_location", x, RIGHT, y)

    y = 166.0
    x = put_text(sp_x, y, "Funeral Service (Day) ")
    put_blank("fs_day", x, 296.0, y)
    x = put_text(299.0, y, "(Time) ")
    put_blank("fs_time", x, 381.0, y)
    x = put_text(384.0, y, "Family arrival (time) ")
    put_blank("fs_arrival", x, RIGHT, y)

    y = 182.0
    x = put_text(sp_x, y, "Location of Funeral Service ")
    put_blank("fs_location", x, RIGHT, y)

    y = 198.0
    x = put_text(138.0, y, "Graveside Service ")
    put_blank("graveside", x, RIGHT, y)

    # ---- Instruction ----
    y = 236.0
    instr = "Circle the items that need to be done and fill in blanks."
    iw = sw(instr, BOLD, FS)
    put_text((W - iw) / 2.0, y, instr, BOLD, FS)

    # ---- Two-column items ----
    c.setFont(FONT, FS)
    items = []

    def add_item(
        item_id: str,
        col: str,
        x0: float,
        top_y: float,
        label: str,
        blank_end: float | None = None,
        extra_lines: list[tuple[float, float, float]] | None = None,
        subs: list[tuple[str, str]] | None = None,
        ui_label: str | None = None,
        placeholder: str | None = None,
        note_lines: list[tuple[float, float, float]] | None = None,
        font_size: float | None = None,
    ):
        end_x = put_text(x0, top_y, label)
        entry = {
            "id": item_id,
            "col": col,
            "label": ui_label or label.strip(),
            "form_text": label.strip(),
            "box": {
                "x0": round(x0 - 4.0, 2),
                "y0": round(top_y - 10.5, 2),
                "x1": round(end_x + 4.0, 2),
                "y1": round(top_y + 3.5, 2),
            },
        }
        if blank_end is not None:
            bx0 = end_x + (1.0 if not label.endswith(" ") else 0.0)
            draw_underline(c, bx0, blank_end, top_y)
            lines = [{"x0": round(bx0 + 2, 2), "x1": round(blank_end - 2, 2), "base": round(top_y, 2)}]
            if extra_lines:
                for lx0, lx1, ly in extra_lines:
                    draw_underline(c, lx0, lx1, ly)
                    lines.append({"x0": round(lx0 + 2, 2), "x1": round(lx1 - 2, 2), "base": round(ly, 2)})
            entry["lines"] = lines
            if placeholder:
                entry["placeholder"] = placeholder
        elif note_lines:
            entry["lines"] = [
                {"x0": round(lx0, 2), "x1": round(lx1, 2), "base": round(ly, 2)}
                for lx0, lx1, ly in note_lines
            ]
            if placeholder:
                entry["placeholder"] = placeholder
        if font_size is not None:
            entry["font_size"] = font_size
        if subs:
            entry["subs"] = sub_boxes(label, x0, top_y, subs)
        items.append(entry)

    # Left column (exact wording & spacing from photo)
    add_item("verify_clergy", "left", LEFT, 266.0, "Verify Clergy")
    add_item("contact_cemetery", "left", LEFT, 282.0, "Contact Cemetery")
    add_item(
        "assign_staff",
        "left",
        LEFT,
        312.0,
        "Assign support staff for work needed",
        note_lines=[(76.0, 304.0, 326.8)],
        placeholder="Staff working (from pink highlights)",
        font_size=10.6,
    )
    add_item("order_urn", "left", LEFT, 342.0, "Order Urn (model)", blank_end=LCOL_END, placeholder="Urn model")
    add_item("engraving", "left", LEFT, 358.0, "Engraving? (what)", blank_end=LCOL_END, placeholder="Engraving text / details")
    add_item("order_casket", "left", LEFT, 374.0, "Order Casket (model) ", blank_end=LCOL_END, placeholder="Casket model")
    add_item("order_vault", "left", LEFT, 412.0, "Order Vault (model) ", blank_end=LCOL_END, placeholder="Vault model")
    add_item("order_limo", "left", LEFT, 444.0, "Order Limo 10 Pass.")
    add_item("order_hearse", "left", LEFT, 460.0, "Order Hearse")
    add_item(
        "cemetery_equip",
        "left",
        LEFT,
        476.0,
        "Order Cemetery Equip. (Device/ Tent/ Chairs)",
        subs=[("device", "Device"), ("tent", "Tent"), ("chairs", "Chairs")],
    )
    add_item("military_honors", "left", LEFT, 492.0, "Military Honors (Branch) ", blank_end=LCOL_END, placeholder="Branch (e.g. Army, Navy)")
    add_item("flag_app", "left", LEFT, 508.0, "Flag Application")
    add_item("va_marker", "left", LEFT, 524.0, "VA Marker Application")
    add_item("ss_form", "left", LEFT, 554.0, "Social Security Form to be sent")

    # Right column (exact wording & spacing from photo)
    add_item("obit_paper", "right", RCOL, 266.0, "Obituary needs to be sent to paper")
    add_item("obit_online", "right", RCOL, 296.0, "Obituary needs to be posted online")
    add_item("clergy_record", "right", RCOL, 326.0, "Clergy Record")
    add_item("hairdresser", "right", RCOL, 342.0, "Hairdresser - preferred by when? ", blank_end=RIGHT, placeholder="Day / time")
    add_item(
        "memorial_package",
        "right",
        RCOL,
        374.0,
        "Memorial Package: Basic or Personal series",
        subs=[("basic", "Basic"), ("personal", "Personal")],
    )
    add_item(
        "prayer_cards_dvd",
        "right",
        RCOL,
        390.0,
        "Prayer Cards/Acknowledgement Cards/DVD",
        subs=[
            ("prayer_cards", "Prayer Cards"),
            ("ack_cards", "Acknowledgement Cards"),
            ("dvd", "DVD"),
        ],
    )
    add_item("tukios_link", "right", RCOL, 428.0, "Tukios link needs to be sent")
    add_item("order_flowers", "right", RCOL, 444.0, "Order Flowers")
    add_item("notify_dr_dc", "right", RCOL, 492.0, "Notify Dr. for Death Certificate")
    add_item("complete_dc", "right", RCOL, 508.0, "Complete Death Certificate")
    add_item("file_dc", "right", RCOL, 524.0, "File Death Certificate")
    add_item(
        "gratuities",
        "right",
        RCOL,
        554.0,
        "Gratuities Needed (Who & Amount)",
        blank_end=RIGHT,
        extra_lines=[
            (RCOL, RIGHT, 570.0),
            (RCOL, RIGHT, 586.0),
        ],
        placeholder="Who & amount (e.g. Pastor Smith $200)",
    )

    # ---- Bottom family drop-off notes ----
    y_drop = 626.0
    drop_label = "Please note what we should expect families to drop off (ie: Clothing, pictures, payment, etc...): "
    dx = put_text(LEFT, y_drop, drop_label)
    dropoff_lines = []
    # First short line on the label row + 4 lines below (last line ~78% width matching photo)
    draw_underline(c, dx, RIGHT, y_drop)
    dropoff_lines.append({"x0": round(dx + 2, 2), "x1": round(RIGHT - 2, 2), "base": round(y_drop, 2)})
    for idx, (ly, lx1) in enumerate([(644.0, RIGHT), (662.0, RIGHT), (680.0, RIGHT), (698.0, 446.0)]):
        draw_underline(c, LEFT, lx1, ly)
        dropoff_lines.append({"x0": round(LEFT + 2, 2), "x1": round(lx1 - 2, 2), "base": round(ly, 2)})

    c.showPage()
    c.save()

    # Render PNG preview at 200 DPI
    png_prefix = OUT / "page-1"
    subprocess.run(
        ["pdftoppm", "-png", "-r", "200", "-singlefile", str(pdf_path), str(png_prefix)],
        check=True,
    )

    # Write map.js
    map_data = {
        "page": {"w": W, "h": H},
        "blanks": blanks,
        "items": items,
        "dropoff_lines": dropoff_lines,
    }
    js = (
        "// Auto-generated by tools/build_contract_needs_form.py — do not edit by hand.\n"
        f"window.CONTRACT_NEEDS_MAP = {json.dumps(map_data, indent=2)};\n"
    )
    (OUT / "map.js").write_text(js, encoding="utf-8")
    print(f"Wrote {pdf_path} ({pdf_path.stat().st_size} bytes), {png_prefix}.png, and map.js ({len(items)} items)")


if __name__ == "__main__":
    build()
