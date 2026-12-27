"""Check printed horizontal coverage against the actual circles in the two source sheets."""
from bisect import bisect_right
from datetime import date, timedelta
from hashlib import sha256
from itertools import accumulate
import json
from pathlib import Path

import pytest
from pypdf import PdfReader

from scripts.report_horizontal import draw_horizontal, horizontal_rows
from scripts.report_five_groups import DAILY539, LOTTO649, load_periods


ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / 'docs/reports'


def printed_totals(page):
    """Read the five zone totals, distinct hit sum and total circle count."""
    values = []
    for args, op in page.get_contents().operations:
        if op == b'Tm':
            x, y = float(args[4]), float(page.mediabox.height) - float(args[5])
        elif op == b'Tj' and x > 246 and 452 < y < 473:
            values.append(int(str(args[0])))
    return values


def check_ball_colors(page, kept, trend):
    """Each winner and its five zone copies use that draw's score or the miss gray."""
    expected = []
    for row in kept:
        scores = trend['scores_by_draw_date'][row['date'].isoformat()]
        for ball in row['numbers']:
            score = scores[ball - 1]
            ink = next(b['foreground'] for b in trend['score_colors'] if score >= b['minimum'])
            expected.append((ball, ink))
            expected.extend((ball, ink if ball in group else .79) for group in row['groups'])
    actual = []
    for args, op in page.get_contents().operations:
        if op == b'rg':
            color = '#' + ''.join(f'{round(float(v)*255):02x}' for v in args)
        elif op == b'g':
            color = float(args[0])
        elif op == b'Tm':
            x, y = float(args[4]), float(page.mediabox.height) - float(args[5])
        elif op == b'Tj' and 130 < x < 749 and 137 < y < 452 and str(args[0]).isdigit():
            actual.append((int(str(args[0])), color))
    assert actual == expected


def check_rate_highlights(page, ratios):
    """Match each light red percentage to its own thin red oval."""
    best = max((r for r in ratios if r is not None), default=None)
    expected = [r == best for r in ratios if r is not None]
    actual = []
    red_fill = red_stroke = False
    arcs = []
    for args, op in page.get_contents().operations:
        if op in (b'rg', b'RG'):
            color = ''.join(f'{round(float(v)*255):02x}' for v in args)
            if op == b'RG':
                assert color == 'd41420'
                red_stroke = True
            else:
                red_fill = color == 'd41420'
        elif op == b'G':
            red_stroke = False
        elif op == b'g':
            red_fill = False
        elif op == b'w':
            weight = float(args[0])
        elif op == b'c' and red_stroke:
            assert weight == .55
            arcs.append((float(args[4]), float(args[5])))
        elif op == b'Tf':
            font = str(page['/Resources']['/Font'][args[0]].get_object()['/BaseFont'])
        elif op == b'Tm':
            x, y = float(args[4]), float(args[5])
        elif op == b'Tj':
            percentage = str(args[0]).endswith('%') and y < 120
            if percentage:
                actual.append(red_fill)
                assert 'NotoSansTC-Light' in font
            if red_fill or arcs:
                assert red_fill and percentage and len(arcs) == 4
                assert min(a for a, _ in arcs) < x < max(a for a, _ in arcs)
                assert min(b for _, b in arcs) < y < max(b for _, b in arcs)
                arcs = []
    assert not arcs and actual == expected
    return sum(actual)


@pytest.mark.parametrize('page_index,folder,game', [(0, 'daily539', DAILY539), (1, 'lotto649', LOTTO649)])
def test_horizontal_bundle_matches_source_circles(page_index, folder, game):
    path = REPORTS / 'five-groups-horizontal.pdf'
    manifest = json.loads(path.with_suffix('.json').read_bytes())
    assert manifest['version'] == sha256(path.read_bytes()).hexdigest()[:16]
    bundle = PdfReader(path)
    assert len(bundle.pages) == 2
    page = bundle.pages[page_index]
    directory = REPORTS / folder / 'trends'
    trend = json.loads((directory / 'latest.json').read_bytes())
    single = PdfReader(directory / path.name)
    assert len(single.pages) == 1
    assert page.get_contents().get_data() == single.pages[0].get_contents().get_data()
    assert manifest['cutoffs'][folder] == trend['cutoff']
    assert trend['cutoff'] in bundle.outline[page_index].title
    periods, _ = load_periods(ROOT, trend, game=game)
    rows = horizontal_rows(periods, trend, game)

    source = PdfReader(directory / 'five-groups.pdf').pages[0]
    height = float(source.mediabox.height)
    row_height = (height - 117 - 91) / 21
    widths = trend['five_groups']['columns']
    cell = (float(source.mediabox.width) - 18 - 72) / sum(widths)
    boundaries = [72 + n * cell for n in accumulate(widths[:-1])]
    printed = [[set() for _ in widths] for _ in rows]
    # Count actual number cells. Ignore empty columns, guide digits, omission
    # subscripts and the three write-in rows, even when panel widths vary.
    listed = [[0] * len(widths) for _ in rows]
    curves = 0
    for args, op in source.get_contents().operations:
        if op == b'c':
            curves += 1
        if op == b'Tf':
            size = float(args[1])
        if op == b'Tm':
            x, y = float(args[4]), height - float(args[5])
        if op == b'Tj':
            if x >= 72 and 91 < y < 91 + 18 * row_height and size > 6:
                row, zone = int((y - 91) / row_height), bisect_right(boundaries, x)
                listed[row][zone] += 1
                if curves:
                    assert curves == 4
                    printed[row][zone].add(int(str(args[0])))
            curves = 0
    kept = []
    totals = [0] * 5
    distinct = 0
    for r, marked in zip(rows, printed, strict=True):
        count = len(set().union(*marked))
        assert r['groups'] == marked
        assert r['circles'] == sum(map(len, marked)) and r['count'] == count
        if count >= 4:
            kept.append(r)
            distinct += count
            for i, group in enumerate(marked):
                totals[i] += len(group)
    text = page.extract_text()
    assert f'{len(kept)/18:.1%}' in text
    assert '各區命中合計' in text and '4 個以上' in text
    assert printed_totals(page) == [*totals, distinct, sum(totals)]
    check_ball_colors(page, kept, trend)
    for sheet, subset in ((source, rows), (page, kept)):
        rates, ratios = [], []
        for j in range(5):
            hits = sum(len(printed[r['index']-1][j]) for r in subset)
            entries = sum(listed[r['index']-1][j] for r in subset)
            rates.append(f'{hits / entries:.1%}({hits}/{entries})' if entries else '—')
            ratios.append(hits / entries if entries else None)
        compact = ''.join(sheet.extract_text().split())
        assert '命中率' in compact and ''.join(rates) in compact
        highlights = check_rate_highlights(sheet, ratios)
    for r in rows:
        assert (str(r['issue']) in text) == (r in kept)
    # Each included draw gets one more ring on the date strip.
    curves = sum(op == b'c' for _, op in page.get_contents().operations)
    assert curves == 4 * (sum(totals) + len(kept) + highlights)


@pytest.mark.parametrize('game', [DAILY539, LOTTO649])
@pytest.mark.parametrize('matches', [0, 1, 2, 18])
def test_rolling_layout_and_excluded_bonus(tmp_path, game, matches):
    periods, draws = [], []
    main = list(range(1, game.picks + 1))
    for i in range(18):
        day = (date(2026, 12, 20) + timedelta(days=i)).isoformat()
        # Three distinct hits plus repeated 01 and a bonus must never qualify.
        group = main[:4] if i < matches else main[:3]
        periods.append(dict(day=day, actual=main, groups=[group, [1, 49], [1], [1], [1]]))
        draws.append(dict(date=day, draw_no=str(115000101 + i), actual_numbers=main,
                          special_numbers=[49]))
    bands = [dict(minimum=n, label=str(n), foreground=color) for n, color in enumerate(
        ['#000000', '#145ab4', '#a85a00', '#c42938', '#7c2bbd'])]
    scores = {draw['date']: [(n + i) % 5 for n in range(game.balls)]
              for i, draw in enumerate(draws)}
    trend = dict(cutoff=day, counts={'rows': draws},
                 score_colors=bands[::-1], scores_by_draw_date=scores)
    rows = horizontal_rows(periods, trend, game)
    assert sum(r['count'] >= 4 for r in rows) == matches
    assert all(49 not in set().union(*r['groups']) for r in rows)
    path = tmp_path / 'print.pdf'
    draw_horizontal(path, periods, trend, game)
    pdf = PdfReader(path)
    assert len(pdf.pages) == 1
    page = pdf.pages[0]
    assert (round(page.mediabox.width), round(page.mediabox.height)) == (842, 595)
    text = page.extract_text()
    assert f'{matches/18:.1%}' in text
    assert sum(r['draw_no'] in text for r in draws) == matches
    assert printed_totals(page) == [matches * n for n in (4, 1, 1, 1, 1, 4, 8)]
    if matches:
        assert f'50.0%({matches}/{2*matches})' in ''.join(text.split())
    else:
        assert text.count('—') == 5 and '(0/0)' not in text
    assert ('特別號不計' in text) == (game == LOTTO649)
    operations = page.get_contents().operations
    highlights = check_rate_highlights(page, [1, .5, 1, 1, 1] if matches else [None]*5)
    assert highlights == (4 if matches else 0)
    assert not any(op == b're' for _, op in operations)
    assert sum(op == b'RG' for _, op in operations) == highlights
    check_ball_colors(page, rows[:matches], trend)
    if matches:
        assert any(op == b'g' and .7 < float(args[0]) < .9 for args, op in operations)
        # Even a single qualifying draw has the date at far left and one row
        # of two-digit winners followed by the same winners in all five zones.
        dates, winners, zones = [], {}, []
        for args, op in operations:
            if op == b'Tf':
                font = page['/Resources']['/Font'][args[0]].get_object()['/BaseFont']
                size = float(args[1])
            elif op == b'Tm':
                x, y = float(args[4]), float(page.mediabox.height) - float(args[5])
            elif op == b'Tj' and 137 < y < 452:
                value = str(args[0])
                if x < 92 and '/' in value:
                    dates.append(value)
                elif 130 < x < 246:
                    assert 'NotoSansTC-Light' in font and size == 11
                    winners.setdefault(y, []).append((x, value))
                elif 246 < x < 749:
                    assert size == (9 if matches == 18 else 10.5)
                    zones.append(value)
        assert dates == [r['date'].strftime('%m/%d') for r in rows[:matches]]
        assert len(winners) == matches
        for row in winners.values():
            assert [v for _, v in sorted(row)] == [f'{n:02}' for n in main]
        assert len(zones) == matches * 5 * game.picks
