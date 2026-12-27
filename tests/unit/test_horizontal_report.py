"""Check printed horizontal coverage against the actual circles in the two source sheets."""
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path

import pytest
from pypdf import PdfReader

from scripts.report_horizontal import draw_horizontal, horizontal_rows
from scripts.report_five_groups import DAILY539, LOTTO649, load_periods


ROOT = Path(__file__).resolve().parents[2]
REPORTS = ROOT / 'docs/reports'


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
    row_height = (height - 99 - 91) / 21
    printed = [[] for _ in rows]
    curves = 0
    for args, op in source.get_contents().operations:
        if op == b'c':
            curves += 1
        if op == b'Tm':
            x, y = float(args[4]), height - float(args[5])
        if op == b'Tj' and curves:
            if x >= 72 and 91 < y < 91 + 18 * row_height:
                assert curves == 4
                printed[int((y - 91) / row_height)].append(int(str(args[0])))
            curves = 0
    for r, marked in zip(rows, printed):
        assert r['circles'] == len(marked) and r['count'] == len(set(marked))
        assert set(marked) == set().union(*r['groups'])
    text = page.extract_text()
    full = [r for r in rows if r['count'] == game.picks]
    assert f'{len(full)/18:.1%}' in text
    for r in rows:
        assert (str(r['issue']) in text) == (r in full)
    # A thin ring for every marked occurrence plus one for each full draw on the date strip.
    curves = sum(op == b'c' for _, op in page.get_contents().operations)
    assert curves == 4 * (sum(r['circles'] for r in full) + len(full))


@pytest.mark.parametrize('game', [DAILY539, LOTTO649])
@pytest.mark.parametrize('matches', [0, 1, 2, 18])
def test_rolling_layout_and_excluded_bonus(tmp_path, game, matches):
    periods, draws = [], []
    main = list(range(1, game.picks + 1))
    for i in range(18):
        day = (date(2026, 12, 20) + timedelta(days=i)).isoformat()
        # Repeated hits on 01 and a bonus number must not fill a missing main number.
        group = main if i < matches else main[:-1]
        periods.append(dict(day=day, actual=main, groups=[group, [1, 49], [1], [1], [1]]))
        draws.append(dict(date=day, draw_no=str(115000101 + i), actual_numbers=main,
                          special_numbers=[49]))
    trend = dict(cutoff=day, counts={'rows': draws})
    rows = horizontal_rows(periods, trend, game)
    assert sum(r['count'] == game.picks for r in rows) == matches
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
    assert ('特別號不計' in text) == (game == LOTTO649)
    operations = page.get_contents().operations
    assert not any(op in (b'rg', b'RG', b're') for _, op in operations)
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
                if x < 106 and '/' in value:
                    dates.append(value)
                elif 144 < x < 273:
                    assert font == '/Helvetica-Bold' and size == 11
                    winners.setdefault(y, []).append((x, value))
                elif 273 < x < 781:
                    assert size == (9 if matches == 18 else 10.5)
                    zones.append(value)
        assert dates == [r['date'].strftime('%m/%d') for r in rows[:matches]]
        assert len(winners) == matches
        for row in winners.values():
            assert [v for _, v in sorted(row)] == [f'{n:02}' for n in main]
        assert len(zones) == matches * 5 * game.picks
