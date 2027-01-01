"""Check the print outputs against the hit data, including the bundled copies."""
import json
from datetime import date
from itertools import accumulate
from pathlib import Path

import pytest
from pypdf import PdfReader

from scripts.report_trends import DAILY539, LOTTO649, original_rankings, trend_date_labels, write_in_dates


TRENDS = Path(__file__).resolve().parents[2] / "docs/reports/daily539/trends"
PALETTE = ['000000', '145ab4', 'a85a00', 'c42938', '7c2bbd']
DATE_AND_COUNT_INK = '525252'


def check_table(page, rows, balls, picks, score_history):
    height, width = float(page.mediabox.height), float(page.mediabox.width)
    bottom = height - 36
    step = (width - 18 - 76) / balls
    row_height = (bottom - 71) / 33
    guide = False
    marks, values, totals = {}, {}, []
    date_ink, count_ink = [], []
    circles = set()
    fill = '000000'
    stroke, weight = 0, 1
    ops = page.get_contents().operations
    for i, (args, op) in enumerate(ops):
        if op == b'BMC':
            guide = args[0] == '/Artifact'
        elif op == b'EMC':
            guide = False
        elif op == b'G':
            stroke = float(args[0])
        elif op == b'RG':
            raise AssertionError('The outline must stay black')
        elif op == b'w':
            weight = float(args[0])
        elif op == b'rg':
            fill = ''.join(f'{round(float(v)*255):02x}' for v in args)
        elif op == b'g':
            fill = f'{round(float(args[0])*255):02x}' * 3
        elif op == b'm' and ops[i+1][1] == b'c':
            assert stroke == 0 and weight == .5
            x, y = float(ops[i+1][0][4]), height-float(args[1])
            if y > 71:
                key = int((y-71)/row_height), int((x-76)/step)
                assert key not in circles
                circles.add(key)
        elif op == b'Tf':
            size = float(args[1])
        elif op == b'Tm':
            x, y = float(args[4]), height-float(args[5])
        elif op == b'Tj' and abs(y-27) < .01 and size == 10.5:
            date_ink.append(fill)
        elif op == b'Tj' and 54 <= y < bottom and x < 76:
            date_ink.append(fill)
        elif op == b'Tj' and y >= bottom:
            count_ink.append(fill)
            if x >= 76:
                totals.append(int(args[0]))
        elif op == b'Tj' and x >= 76 and y >= 71:
            key = int((y-71)/row_height), int((x-76)/step)
            if guide:
                assert fill == 'bdbdbd'
                marks[key] = str(args[0])
            else:
                assert key not in values
                values[key] = (str(args[0]), fill)
    # Date range, two column headings, 30 draws and three write-in dates.
    assert date_ink == [DATE_AND_COUNT_INK] * (1 + 2 + 2 * 33)
    assert count_ink == [DATE_AND_COUNT_INK] * (1 + balls)
    assert marks == {(i-1, k): f'{k+1:02}' for i in (5, 10, 15, 20, 25, 30, 33) for k in range(balls)}
    expected, hits = {}, set()
    for i, row in enumerate(rows):
        ranking = row['ranked_numbers']
        assert sorted(ranking) == list(range(1, balls+1))
        scores = score_history[row['date']]
        for k, ball in enumerate(ranking):
            hit = ball in row['actual_numbers']
            if hit:
                hits.add((i, k))
            color = PALETTE[min(4, int(scores[ball-1]))] if hit else '000000'
            expected[i, k] = (f'{ball:02}', color)
        assert [ranking[pos-1] for pos in row['positions_by_ball']] == row['actual_numbers']
    assert values == expected
    assert circles == hits and len(hits) == 30 * picks
    assert totals == [sum((i, k) in hits for i in range(30)) for k in range(balls)]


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
        frequency_labels.append(str(i + 1))
        frequency_labels.append(f"{ball['number']:02}")
        if i == 0:
            frequency_labels.append("頻")
        frequency_labels.append(str(ball["frequency"]))
        frequency_labels.append(("漏" if i == 0 else "") + str(ball["gap"]))
        recent = data['first_panel_308']['items'][i]
        frequency_labels.append(str(recent['rank']))
        frequency_labels.append(str(recent['frequency']))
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


def test_scored_hits_and_watermarks_in_individual_and_combined_pdfs():
    check_prints(TRENDS, 39, 5)


def test_lotto_scored_hits_and_watermarks_in_individual_and_combined_pdfs():
    check_prints(TRENDS.parents[1] / "lotto649/trends", 49, 6)


@pytest.mark.parametrize('folder', ['daily539', 'lotto649'])
def test_all_report_text_uses_the_embedded_light_face(folder):
    directory = TRENDS.parents[1] / folder / 'trends'
    for name in ('latest-with-trends.pdf', 'five-groups-horizontal.pdf'):
        for page in PdfReader(directory / name).pages:
            faces = set()
            for args, op in page.get_contents().operations:
                if op == b'Tf':
                    font = page['/Resources']['/Font'][args[0]].get_object()
                elif op == b'Tj':
                    faces.add(str(font['/BaseFont']).split('+')[-1])
            assert faces == {'NotoSansTC-Light'}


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
                assert .75 <= float(args[0]) <= .8
            elif marked and op == b"Tf":
                assert float(args[1]) == 6.5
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
    snapshots = json.loads((directory / 'rank-snapshots.json').read_bytes())
    latest = json.loads((directory.parent / 'latest.json').read_bytes())
    scores = data['scores_by_draw_date']
    assert sorted(scores) == [r['draw_date'] for r in draws]
    assert scores[data['cutoff']] == [x['score'] for x in sorted(latest['ranking'], key=lambda v: v['number'])]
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
            if index < 30:
                row = rows[index]
                assert row['ranked_numbers'] == snapshots[row['source_cutoff']][name]
                if day in data[name]['reconstructed_rows']:
                    label += '*'
            expected.extend([label, '一二三四五六日'[date.fromisoformat(day).weekday()]])
        for page in (single.pages[0], bundle.pages[i]):
            dates = []

            def collect_date(text, matrix, position, font, size):
                x, y = position[4], float(page.mediabox.height) - position[5]
                if text.strip() and 18 < x < 76 and 71 < y < float(page.mediabox.height) - 36:
                    dates.append(text.strip())

            page.extract_text(visitor_text=collect_date)
            assert dates == expected
            check_table(page, rows, balls, picks, scores)


def check_panel_grid(page, widths):
    """Check the printed column lines and full-height group boundaries."""
    left, right = 72, float(page.mediabox.width) - 18
    boundaries, lines = [], []
    ops = page.get_contents().operations
    for i, (args, op) in enumerate(ops):
        if op != b'l' or ops[i-1][1] != b'm':
            continue
        x, y = map(float, args)
        start, top = map(float, ops[i-1][0])
        if x == start and x >= left and top - y > 400:
            lines.append(x)
            if y == 62:  # The selection strip sits below the five-zone grid.
                boundaries.append(x)
    step = (right - left) / sum(widths)
    assert sorted(lines) == pytest.approx(
        [left + i * step for i in range(sum(widths) + 1)], abs=.001)
    expected = [left + i * step for i in accumulate(widths, initial=0)]
    assert sorted(boundaries) == pytest.approx(expected, abs=.001)


@pytest.mark.parametrize('game,folder', [(DAILY539, 'daily539'), (LOTTO649, 'lotto649')])
def test_fourth_page_matches_current_archive_and_18_draws(game, folder):
    from scripts.report_five_groups import load_periods, panel_widths

    root = TRENDS.parents[3]
    directory = TRENDS.parents[1] / folder / 'trends'
    periods, writing = load_periods(root, game=game)
    trend = json.loads((directory / 'latest.json').read_bytes())
    widths = panel_widths(periods, game)
    if game == LOTTO649:
        from scripts.daily649_trends import simulate_by_cutoff

        assert widths[0] >= 13 and widths[1] >= 14 and widths[2:] == (10, 14, 9)
        history = json.loads((root / 'docs/data/649-history.json').read_bytes())['draws'][:19][::-1]
        simulated = simulate_by_cutoff(root, [d['draw_date'] for d in history[:-1]])
        assert len(simulated) == 18
        for row, prior, draw in zip(periods, history, history[1:]):
            assert row['day'] == draw['draw_date']
            assert row['groups'][0] == simulated[prior['draw_date']]
            assert row['groups'][0] == trend['five_groups']['simulation_by_date'][row['day']]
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
    check_panel_grid(page, widths)
    assert (directory / 'five-groups.png').is_file()
    values, by_column, totals, guides = [], [], [], []
    # Capture ink where the PDF paints each number, including black text
    # immediately after a colored hit. A circle consists of four arcs.
    printed = []
    date_ink, count_ink = [], []
    fill, stroke, weight = '000000', 0, 1
    arcs = 0
    height = float(page.mediabox.height)
    hits_y, totals_y = height - 117, height - 99
    printed_numbers, printed_scores, prior_numbers, prior_ink = [], [], [], []
    prior_left = float(page.mediabox.width) - 18 - 288
    for args, op in page.get_contents().operations:
        if op == b'G':
            stroke = float(args[0])
        elif op == b'RG':
            stroke = ''.join(f'{round(float(v)*255):02x}' for v in args)
            assert stroke == 'd41420'
        elif op == b'w':
            weight = float(args[0])
        elif op == b'c':
            if stroke == 'd41420':
                # Red ovals belong only to the rate row, never to any ball.
                assert weight == .55 and 62 < float(args[5]) < 80
                continue
            assert stroke == 0 and weight == .5
            arcs += 1
        elif op == b'rg':
            fill = ''.join(f'{round(float(v)*255):02x}' for v in args)
        elif op == b'g':
            fill = f'{round(float(args[0])*255):02x}' * 3
        elif op == b'Tf':
            size = float(args[1])
        elif op == b'Tm':
            x, y = float(args[4]), height - float(args[5])
            if y < 91:
                arcs = 0  # Ignore the example circle above the table.
        elif op == b'Tj':
            if 91 < y < hits_y:
                if x < 72:
                    date_ink.append(fill)
                elif size > 6:
                    printed.append((fill, arcs))
                    arcs = 0
            elif hits_y < y < totals_y:
                count_ink.append(fill)
            elif y > height - 57 and x > prior_left and size == 12:
                prior_ink.append((fill, arcs))
                arcs = 0

    def visit(text, matrix, position, font, size):
        value = text.strip()
        if not value or position[4] < 72:
            return
        y = float(page.mediabox.height) - position[5]
        if 91 < y < hits_y and size > 6:
            values.append(int(value))
        elif hits_y < y < totals_y and size == 9.5:
            by_column.append(int(value))
        elif y > height - 57 and position[4] > prior_left and size == 12:
            prior_numbers.append(value)
        elif y > height - 57 and value.isdigit():
            (printed_numbers if y < height - 36 else printed_scores).append(value)
        elif size == 10.5 and value.endswith('次'):
            totals.append(int(value.split()[0]))
        elif size == 5:
            guides.append(int(value))

    text = page.extract_text(visitor_text=visit)
    assert '五區球號對照表' in text and trend['cutoff'].replace('-', '/') in text
    expected, ink = [], []
    counts = [[0] * width for width in widths]
    for period in periods:
        scores = trend['scores_by_draw_date'][period['day']]
        for i, group in enumerate(period['groups']):
            for k, ball in enumerate(group[:widths[i]]):
                hit = ball in period['actual']
                expected.append(ball)
                ink.append((PALETTE[min(4, int(scores[ball-1]))], 4) if hit else ('000000', 0))
                counts[i][k] += int(hit)
    assert values == expected
    assert printed == ink
    assert date_ink == [DATE_AND_COUNT_INK] * (2 * (len(periods) + len(writing)))
    assert count_ink == [DATE_AND_COUNT_INK] * (1 + sum(widths))
    assert by_column == [n for group in counts for n in group]
    assert totals == [sum(group) for group in counts]
    assert guides == [k + 1 for width in widths for k in range(width)] * 4
    assert trend['five_groups']['column_hits'] == counts

    # Independently score the actual upcoming sheet against the printed column totals.
    from scripts.report_five_groups import original_groups
    meta = json.loads((directory.parent / 'latest.json').read_bytes())
    groups = original_groups(PdfReader(latest).pages[0].extract_text(), meta['cutoff'],
                             meta['longest_omission']['items'], game)
    candidates = []
    for ball in set().union(*groups):
        positions = [(j, group.index(ball)) for j, group in enumerate(groups) if ball in group]
        points = sum(counts[j][k] for j, k in positions if k < widths[j])
        drawn = sum(ball in period['actual'] for period in periods)
        candidates.append((-points, -len(positions), -drawn, ball))
    chosen = sorted(sorted(candidates)[:game.picks], key=lambda x: x[3])
    selection = trend['five_groups']['selection']
    assert selection['target_date'] == meta['target_date']
    assert selection['provisional'] == meta['provisional']
    assert selection['picks'] == [dict(number=n, score=-p, zones=-z, drawn=-d)
                                  for p, z, d, n in chosen]
    assert '下期選號' in text and '綜合分數' in text
    assert meta['target_date'].replace('-', '/') in text
    assert printed_numbers == [f'{n:02}' for _, _, _, n in chosen]
    assert printed_scores == [str(-p) for p, _, _, _ in chosen]
    history = json.loads((directory / 'selection-history.json').read_bytes())
    assert history['game_code'] == game.code
    pending = history['draws'][selection['target_date']]
    assert pending == dict(source_cutoff=trend['cutoff'], numbers=list(map(int, printed_numbers)))
    previous = trend['five_groups']['previous_selection']
    assert previous['date'] == periods[-1]['day'] == trend['cutoff']
    assert previous['source_cutoff'] < previous['date']
    if previous['origin'] == 'saved':
        assert '上期自動選號' in text
        assert history['draws'][trend['cutoff']]['numbers'] == previous['numbers']
    else:
        assert '上期回推試算' in text and previous['origin'] == 'replay'
        assert trend['cutoff'] not in history['draws']
    assert len(set(prior_numbers)) == len(prior_numbers) == len(previous['numbers'])
    assert len(prior_numbers) in (game.picks, game.picks + 1)
    assert prior_numbers == [f'{n:02}' for n in previous['numbers']]
    hits = [n for n in previous['numbers'] if n in periods[-1]['actual']]
    assert hits == previous['hits'] and len(hits) == previous['hit_count']
    assert f'命中 {len(hits)} 個' in text
    closing = trend['scores_by_draw_date'][trend['cutoff']]
    assert prior_ink == [(PALETTE[min(4, int(closing[n-1]))], 4) if n in hits else ('000000', 0)
                         for n in previous['numbers']]


@pytest.mark.parametrize('game', [DAILY539, LOTTO649])
@pytest.mark.parametrize('printed_date', ['2026-12-28', '2026-12-31'])
def test_five_group_original_must_belong_to_the_target_draw(game, printed_date):
    from scripts.report_five_groups import original_groups

    previous = {'draw_date': '2026-12-29', 'draw_no': '115000314'}
    text = f'製表日 {printed_date} 最新開獎日 2026-12-29'
    with pytest.raises(ValueError, match='原表製表日'):
        original_groups(text, previous, [], game, target_date='2026-12-30')


@pytest.mark.parametrize('game,hits', [(DAILY539, []), (LOTTO649, [1, 2])])
def test_pre_draw_selections_survive_new_results_and_reprints(tmp_path, game, hits):
    from scripts.report_five_groups import selection_history, previous_selection

    def pick(day, first, count=None):
        count = game.picks if count is None else count
        return dict(target_date=day, picks=[dict(number=n) for n in range(first, first + count)])

    target = '2026-12-29'
    upcoming = '2027-01-01'
    path = tmp_path / 'selection-history.json'
    prior = {'cutoff': '2026-12-25',
             'five_groups': {'selection': pick(target, 1, game.picks + 1)}}
    (tmp_path / 'latest.json').write_text(json.dumps(prior))
    draw = dict(draw_date=target, draw_no='115000118',
                numbers=hits + list(range(11, 11 + game.picks - len(hits))))
    if game == LOTTO649:
        draw['special_numbers'] = [3]
    history = selection_history(tmp_path, game, [draw], pick(upcoming, 11))
    path.write_text(json.dumps(history))
    # A reprint can change next week's picks, but must not rescore them against this draw.
    (tmp_path / 'latest.json').write_text(json.dumps({'cutoff': target,
                                                    'five_groups': {'selection': pick(upcoming, 11)}}))
    again = selection_history(tmp_path, game, [draw], pick(upcoming, 20))
    assert again['draws'][target] == history['draws'][target]
    assert again['draws'][upcoming]['numbers'][0] == 20
    assert len(again['draws'][upcoming]['numbers']) == game.picks
    assert 'hit_count' not in again['draws'][upcoming]
    checked = previous_selection(tmp_path, game, again, {'cutoff': target}, [draw], {}, [])
    assert checked['origin'] == 'saved'
    assert checked['numbers'] == list(range(1, game.picks + 2))
    assert checked['hits'] == hits and checked['hit_count'] == len(hits)
    assert checked['date'] == target


def test_five_group_ties_and_roll_forward():
    from scripts.report_five_groups import five_group_stats

    # No hits in the starting window. 09 occurs in four zones, 08 wins
    # the next tie on recent draws, and smaller numbers fill the remaining slots.
    groups = [[39], [37], list(range(20, 30)), list(range(19, 30)), list(range(21, 30))]
    periods = [dict(day=f'2026-12-{day:02}', actual=[8, 12, 13, 14, 15], groups=groups)
               for day in range(1, 19)]
    meta = {
        'cutoff': {'draw_date': '2026-12-18'}, 'target_date': '2026-12-19',
        'provisional': False, 'top_summary_numbers': {'sim': [9, 10], 'real': [11, 12]},
        'stars': [dict(number=n) for n in range(1, 11)],
        'longest_omission': {'items': [dict(number=n) for n in range(1, 12)]},
        'figure_nine': {'sorted_numbers': list(range(1, 10))},
    }
    before = five_group_stats(periods, meta)['selection']
    assert [p['number'] for p in before['picks']] == [1, 2, 3, 8, 9]

    # A hit on 37 in the first official column now scores 11 in the upcoming sheet.
    periods = periods[1:] + [dict(day='2026-12-19', actual=[8, 12, 13, 14, 37], groups=groups)]
    meta.update(cutoff={'draw_date': '2026-12-19'}, target_date='2026-12-21')
    after = five_group_stats(periods, meta)['selection']
    assert after['target_date'] == '2026-12-21'
    assert [p['number'] for p in after['picks']] == [1, 2, 8, 9, 11]
    assert after['picks'][-1]['score'] == 1
