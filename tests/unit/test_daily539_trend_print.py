"""Check the print outputs against the hit data, including the bundled copies."""
import json
import re
from pathlib import Path

from pypdf import PdfReader


TRENDS = Path(__file__).resolve().parents[2] / "docs/reports/daily539/trends"


def check_table(page, rows, balls=39, picks=5):
    height = float(page.mediabox.height)
    width = (float(page.mediabox.width) - 108) / balls
    gray = 0
    guide = False
    marks, hits = {}, {}
    # The three handwriting rows follow the last draw, above the totals.
    last_draw_bottom = 83 + (30 + 1) * 13.5
    grid_bottom = last_draw_bottom + 3 * 13.5
    writing_lines, dividers = set(), set()
    for args, op in page.get_contents().operations:
        if op == b"BMC":
            guide = args[0] == "/Artifact"
        elif op == b"EMC":
            guide = False
        elif op == b"g":
            gray = float(args[0])
        elif op in (b"rg", b"k"):
            raise AssertionError("Trend text must use grayscale")
        elif op == b"m":
            x1, y1 = float(args[0]), round(height - float(args[1]), 2)
        elif op == b"l":
            x2, y2 = float(args[0]), round(height - float(args[1]), 2)
            if x1 == x2 and y1 <= last_draw_bottom and y2 == grid_bottom:
                dividers.add(x1)
            if y1 == y2 and y1 >= last_draw_bottom and x2 - x1 > 800:
                writing_lines.add(y1)
        elif op == b"re":
            assert round(height - float(args[1]), 2) == last_draw_bottom
        elif op == b"Tm":
            x, y = float(args[4]), height - float(args[5])
        elif op == b"Tj":
            assert not last_draw_bottom < y < grid_bottom
            if guide:
                assert .65 <= gray <= .85
            else:
                assert gray == 0
            if x <= 90 or not 96.5 < y < 501.5:
                continue
            key = (int((y - 83) // 13.5), int((x - 90) // width) + 1)
            target = marks if guide else hits
            assert key not in target
            target[key] = str(args[0])
    assert writing_lines == {last_draw_bottom + i * 13.5 for i in range(4)}
    assert len(dividers) == balls + 2  # Date column, ranked columns and outside edges.
    assert marks == {(r, col): f"{col:02}" for r in (10, 15, 20) for col in range(1, balls+1)}
    assert len(hits) == picks * 30
    assert hits == {(i, j): str(value) for i, row in enumerate(rows, 1)
                    for j, value in enumerate(row["cells"], 1) if value}


def test_black_hits_and_watermarks_in_individual_and_combined_pdfs():
    check_prints(TRENDS, 39, 5)


def test_lotto_black_hits_and_watermarks_in_individual_and_combined_pdfs():
    check_prints(TRENDS.parents[1] / "lotto649/trends", 49, 6)


def check_prints(directory, balls, picks):
    data = json.loads((directory / "latest.json").read_text(encoding="utf-8"))
    game = directory.parent.name
    raw = directory.parents[2] / "data" / (game + ".json")
    draws = json.loads(raw.read_text(encoding="utf-8"))["draws"][:30][::-1]
    assert data["cutoff"] == draws[-1]["draw_date"]
    bundle = PdfReader(directory / "latest-with-trends.pdf")
    assert len(bundle.pages) == 3
    header = bundle.pages[0].extract_text()
    assert "最新開獎日 " + data["cutoff"] in header
    assert "製表日 " + data["report_date"] in header
    for i, name in enumerate(("frequency", "counts"), 1):
        rows = data[name]["rows"]
        assert [(row["date"], row["draw_no"]) for row in rows] == [
            (draw["draw_date"], draw["draw_no"]) for draw in draws
        ]
        single = PdfReader(directory / (name + ".pdf"))
        assert len(single.pages) == 1
        for page in (single.pages[0], bundle.pages[i]):
            dates = re.findall(r"(?m)^ *(\d{2}/\d{2})\*? *$", page.extract_text())
            assert dates == [draw["draw_date"][5:].replace("-", "/") for draw in draws]
            check_table(page, rows, balls, picks)
