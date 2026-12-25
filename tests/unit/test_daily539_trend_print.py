"""Check the print outputs against the hit data, including the bundled copies."""
import json
from pathlib import Path

from pypdf import PdfReader


TRENDS = Path(__file__).resolve().parents[2] / "docs/reports/daily539/trends"


def check_table(page, rows, balls=39, picks=5):
    height = float(page.mediabox.height)
    width = (float(page.mediabox.width) - 108) / balls
    gray = 0
    guide = False
    marks, hits = {}, {}
    for args, op in page.get_contents().operations:
        if op == b"BMC":
            guide = args[0] == "/Artifact"
        elif op == b"EMC":
            guide = False
        elif op == b"g":
            gray = float(args[0])
        elif op in (b"rg", b"k"):
            raise AssertionError("Trend text must use grayscale")
        elif op == b"Tm":
            x, y = float(args[4]), height - float(args[5])
        elif op == b"Tj":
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
    bundle = PdfReader(directory / "latest-with-trends.pdf")
    assert len(bundle.pages) == 3
    for i, name in enumerate(("frequency", "counts"), 1):
        single = PdfReader(directory / (name + ".pdf"))
        assert len(single.pages) == 1
        for page in (single.pages[0], bundle.pages[i]):
            check_table(page, data[name]["rows"], balls, picks)
