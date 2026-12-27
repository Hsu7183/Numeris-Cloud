"""Check the print outputs against the hit data, including the bundled copies."""
import json
from datetime import date
from pathlib import Path

import pytest
from pypdf import PdfReader

from scripts.report_trends import DAILY539, LOTTO649, original_rankings, trend_date_labels, write_in_dates


TRENDS = Path(__file__).resolve().parents[2] / "docs/reports/daily539/trends"


def check_table(page, rows, balls, picks):
    height = float(page.mediabox.height)
    width = (float(page.mediabox.width) - 108) / balls
    gray = 0
    guide = False
    marks, hits = {}, {}
    # The three handwriting rows follow the last draw, above the totals.
    last_draw_bottom = 83 + (30 + 1) * 13.5
    grid_bottom = last_draw_bottom + 3 * 13.5
    writing_lines, dividers, dated_rows = set(), set(), set()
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
            if last_draw_bottom < y < grid_bottom and not guide:
                assert 18 < x < 90  # Write-in cells never contain a printed hit.
                dated_rows.add(round(y - last_draw_bottom, 2))
            if guide:
                assert .65 <= gray <= .85
            else:
                assert gray == 0
            if x <= 90 or not 96.5 < y < grid_bottom:
                continue
            key = (int((y - 83) // 13.5), int((x - 90) // width) + 1)
            target = marks if guide else hits
            assert key not in target
            target[key] = str(args[0])
    assert writing_lines == {last_draw_bottom + i * 13.5 for i in range(4)}
    assert dated_rows == {9 + i * 13.5 for i in range(3)}
    assert len(dividers) == balls + 2  # Date column, ranked columns and outside edges.
    guides = (10, 15, 20, 33)
    assert marks == {(r, col): f"{col:02}" for r in guides for col in range(1, balls+1)}
    assert len(hits) == picks * 30
    assert hits == {(i, j): str(value) for i, row in enumerate(rows, 1)
                    for j, value in enumerate(row["cells"], 1) if value}


def test_three_write_in_dates_follow_the_game_across_weekends_and_new_year():
    assert write_in_dates('2026-12-24', DAILY539) == ['2026-12-25', '2026-12-26', '2026-12-28']
    assert write_in_dates('2026-12-22', LOTTO649) == ['2026-12-25', '2026-12-29', '2027-01-01']
    assert write_in_dates('2026-12-25', LOTTO649) == ['2026-12-29', '2027-01-01', '2027-01-05']
    # A later preview target must not skip the upcoming draw.
    assert write_in_dates('2026-12-26', DAILY539, '2026-12-30')[0] == '2026-12-28'
    assert write_in_dates('2026-12-25', LOTTO649, '2026-12-27') == [
        '2026-12-27', '2026-12-29', '2027-01-01']


def test_printed_dates_show_first_visible_draw_of_month_and_single_weekday():
    assert trend_date_labels(
        ['2026-11-27', '2026-12-01', '2026-12-25'],
        write_in_dates('2026-12-25', LOTTO649),
    ) == ['11/27', '12/01', '25', '29（二）', '01/01（五）', '05（二）']
    assert trend_date_labels(
        ['2026-12-25'], write_in_dates('2026-12-25', DAILY539)
    ) == ['12/25', '26（六）', '28（一）', '29（二）']
    assert trend_date_labels(
        ['2026-12-25'], write_in_dates('2026-12-25', LOTTO649, '2026-12-27')
    ) == ['12/25', '27（日）', '29（二）', '01/01（五）']


@pytest.mark.parametrize("game,folder", [(DAILY539, "daily539"), (LOTTO649, "lotto649")])
def test_ranking_strips_print_units_only_in_leftmost_cell(game, folder):
    report = TRENDS.parents[1] / folder
    data = json.loads((report / "latest.json").read_bytes())
    snapshot = data["lastWindowSnapshot"]
    assert len(snapshot) == game.balls
    frequency_labels = []
    for i, ball in enumerate(snapshot):
        frequency_labels.append(f"{ball['number']:02}")
        if i == 0:
            frequency_labels.append("頻")
        frequency_labels.append(str(ball["frequency"]))
        frequency_labels.append(("漏" if i == 0 else "") + str(ball["gap"]))
    counts = data["whole_report_number_counts"]
    assert len(counts) == game.balls
    labels = []
    for i, ball in enumerate(counts):
        labels.extend([f"{ball['number']:02}", str(ball["count"]) + ("次" if i == 0 else "")])
    for path in [report / "latest.pdf", report / "trends/latest-with-trends.pdf"]:
        text = PdfReader(path).pages[0].extract_text()
        top = text.split("最後一窗快照")[-1].split("全表球號出現次數")[0]
        assert [value.strip() for value in top.splitlines()[2:]] == frequency_labels
        printed = text.split("全表球號出現次數")[-1].splitlines()[2:]
        assert [value.strip() for value in printed] == labels
        ranking = original_rankings(path, game)
        assert ranking["frequency"] == [ball["number"] for ball in snapshot]
        assert ranking["counts"] == [ball["number"] for ball in counts]
        if game == LOTTO649:
            assert ranking["counts_by_ball"] == [
                ball["count"] for ball in sorted(counts, key=lambda ball: ball["number"])
            ]


def test_black_hits_and_watermarks_in_individual_and_combined_pdfs():
    check_prints(TRENDS, 39, 5)


def test_lotto_black_hits_and_watermarks_in_individual_and_combined_pdfs():
    check_prints(TRENDS.parents[1] / "lotto649/trends", 49, 6)


@pytest.mark.parametrize("folder,count", [("daily539", 11), ("lotto649", 14)])
def test_omission_watermarks_on_each_first_page(folder, count):
    directory = TRENDS.parents[1] / folder
    items = json.loads((directory / "latest.json").read_text(encoding="utf-8"))["longest_omission"]["items"]
    assert len(items) == count
    for path in (directory / "latest.pdf", directory / "trends/latest-with-trends.pdf"):
        page = PdfReader(path).pages[0]
        text = "".join(page.extract_text().split())
        assert "".join(f"{item['number']:02}漏{item['gap']}" for item in items) in text
        marked, markers = False, []
        for args, op in page.get_contents().operations:
            if op == b"BMC":
                marked = args[0] == "/Artifact"
            elif op == b"EMC":
                marked = False
            elif marked and op == b"g":
                assert .65 <= float(args[0]) <= .8
            elif marked and op == b"Tf":
                assert float(args[1]) == 5
            elif marked and op == b"Tm":
                markers.append((float(args[4]), float(args[5])))
        assert len(markers) == count
        assert len({y for x, y in markers}) == 2


def check_prints(directory, balls, picks):
    data = json.loads((directory / "latest.json").read_text(encoding="utf-8"))
    game = directory.parent.name
    raw = directory.parents[2] / "data" / (game + ".json")
    draws = json.loads(raw.read_text(encoding="utf-8"))["draws"][:30][::-1]
    assert data["cutoff"] == draws[-1]["draw_date"]
    scheduled = data["write_in_dates"]
    assert len(scheduled) == 3 and data["cutoff"] < scheduled[0] < scheduled[1] < scheduled[2]
    bundle = PdfReader(directory / "latest-with-trends.pdf")
    assert len(bundle.pages) == 4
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
        expected = []
        days = [row["date"] for row in rows] + scheduled
        for index, day in enumerate(days):
            label = day[-2:]
            if not index or day[:7] != days[index-1][:7]:
                label = day[5:7] + "/" + label
            if index >= 30:
                label += f"（{'一二三四五六日'[date.fromisoformat(day).weekday()]}）"
            elif day in data[name]["reconstructed_rows"]:
                label += "*"
            expected.append(label)
        for page in (single.pages[0], bundle.pages[i]):
            dates = []

            def collect_date(text, matrix, position, font, size):
                x, y = position[4], float(page.mediabox.height) - position[5]
                if text.strip() and 18 < x < 90 and 96.5 < y < 542:
                    dates.append(text.strip())

            page.extract_text(visitor_text=collect_date)
            assert dates == expected
            check_table(page, rows, balls, picks)


@pytest.mark.parametrize('game,folder', [(DAILY539, 'daily539'), (LOTTO649, 'lotto649')])
def test_fourth_page_matches_current_archive_and_18_draws(game, folder):
    from scripts.report_five_groups import load_periods, panel_widths

    root = TRENDS.parents[3]
    directory = TRENDS.parents[1] / folder / 'trends'
    periods, writing = load_periods(root, game=game)
    trend = json.loads((directory / 'latest.json').read_bytes())
    widths = panel_widths(periods, game)
    if game == LOTTO649:
        assert widths[0] >= 13 and widths[1] >= 14 and widths[2:] == (10, 14, 9)
        actual = json.loads((root / 'docs/data/649-history.json').read_bytes())['draws'][:18][::-1]
        for row, draw in zip(periods, actual):
            assert row['day'] == draw['draw_date']
            assert row['actual'] == draw['numbers']
            assert not set(row['actual']).intersection(draw['special_numbers'])
    else:
        assert widths == (11, 12, 10, 11, 9)
    assert len(periods) == 18 and writing == trend['write_in_dates']
    assert trend['five_groups']['start'] == periods[0]['day']
    assert trend['five_groups']['end'] == periods[-1]['day'] == trend['cutoff']
    latest = directory / 'latest-with-trends.pdf'
    archived = directory / 'archive' / (trend['report_date'] + '.pdf')
    assert archived.read_bytes() == latest.read_bytes()
    page = PdfReader(latest).pages[3]
    single = PdfReader(directory / 'five-groups.pdf')
    assert len(single.pages) == 1
    assert page.get_contents().get_data() == single.pages[0].get_contents().get_data()
    assert (directory / 'five-groups.png').is_file()
    values, by_column, totals, guides = [], [], [], []

    def visit(text, matrix, position, font, size):
        value = text.strip()
        if not value or position[4] < 72:
            return
        y = float(page.mediabox.height) - position[5]
        if 91 < y < float(page.mediabox.height) - 55 and size > 6:
            values.append((int(value), 'Bold' in str(font['/BaseFont'])))
        elif size == 9.5:
            by_column.append(int(value))
        elif size == 10.5 and value.endswith('次'):
            totals.append(int(value.split()[0]))
        elif size == 5:
            guides.append(int(value))

    text = page.extract_text(visitor_text=visit)
    assert '五區球號對照表' in text and trend['cutoff'].replace('-', '/') in text
    expected = []
    counts = [[0] * width for width in widths]
    for period in periods:
        for i, group in enumerate(period['groups']):
            for k, ball in enumerate(group[:widths[i]]):
                hit = ball in period['actual']
                expected.append((ball, hit))
                counts[i][k] += int(hit)
    assert values == expected
    assert by_column == [n for group in counts for n in group]
    assert totals == [sum(group) for group in counts]
    assert guides == [k + 1 for width in widths for k in range(width)] * 4
