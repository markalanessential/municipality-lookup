"""iOS hands some share targets (Gmail) the title/text instead of the file when they are sent together,
so both tools must call navigator.share with the PDF file only."""
import re
from pathlib import Path

JS = Path(__file__).resolve().parents[1] / "app/static/js"


def test_share_calls_send_files_only():
    for name in ("fcs-form.js", "ck-app.js", "cn-app.js"):
        src = (JS / name).read_text()
        calls = re.findall(r"navigator\.share\((\{.*?\})\)", src)
        assert calls, name
        for c in calls:
            assert "files" in c and "title" not in c and "text" not in c and "url" not in c, (name, c)
