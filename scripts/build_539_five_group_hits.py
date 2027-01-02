"""Replay all five zones for the latest 308 draws and list hits of 3, 4 or 5."""
from __future__ import annotations

from collections import Counter
import csv
from datetime import date, timedelta
from html import escape
import io
import json
from pathlib import Path
import subprocess

from scripts.daily539_report_data import choose_target_date, figure_nine, longest_omission, star_pairs

ROOT = Path(__file__).resolve().parents[1]
SIZE = 308
MIN_HITS = 3
NAMES = ('隨機模擬資料', '官網真實資料', '星號對應球號', '最後遺漏11名', '每日圖形9碼')
GAMES = {
    '539': {'name': '今彩539', 'balls': 39, 'picks': 5, 'omissions': 11, 'code': 'TW_DAILY539',
            'source': 'reports/539-adjacent-source.json', 'history': 'docs/data/539-workbench.json',
            'snapshot': 'docs/data/daily539.json', 'simN': 15},
    '649': {'name': '大樂透', 'balls': 49, 'picks': 6, 'omissions': 14, 'code': 'TW_LOTTO649',
            'source': 'reports/649-adjacent-source.json', 'history': 'docs/data/649-history.json',
            'snapshot': 'docs/data/lotto649.json', 'simN': 18},
}


def zone_names(game):
    return (*NAMES[:3], f'最後遺漏{GAMES[game]["omissions"]}名', NAMES[4])


def read_history(root, game='539'):
    config = GAMES[game]
    merged, by_day = {}, {}
    fields = ('draw_no', 'draw_date', 'numbers', 'special_numbers') if game == '649' else ('draw_no', 'draw_date', 'numbers')
    for file in (config['source'], config['history'], config['snapshot']):
        payload = json.loads((root / file).read_bytes())
        rows = payload['draws'] if isinstance(payload, dict) else payload
        for row in rows:
            if game == '649' and row.get('source_status') != 'official':
                raise ValueError(f'Unverified Lotto draw in {file}')
            row = {k: row[k] for k in fields}
            row['draw_no'] = str(row['draw_no'])
            row['numbers'] = sorted(row['numbers'])
            date.fromisoformat(row['draw_date'])
            if (not row['draw_no'].isdigit() or len(row['numbers']) != config['picks']
                    or len(set(row['numbers'])) != config['picks']
                    or any(type(n) is not int or not 1 <= n <= config['balls'] for n in row['numbers'])):
                raise ValueError(f'Invalid draw in {file}: {row}')
            if game == '649' and (len(row['special_numbers']) != 1
                    or len(set(row['numbers'] + row['special_numbers'])) != 7
                    or any(type(n) is not int or not 1 <= n <= 49 for n in row['special_numbers'])):
                raise ValueError('Invalid special number')
            previous = merged.get(row['draw_no'])
            if previous and previous != row:
                raise ValueError(f'Conflicting draw: {row["draw_no"]}')
            if row['draw_date'] in by_day and by_day[row['draw_date']] != row['draw_no']:
                raise ValueError('Two issues share one draw date')
            merged[row['draw_no']] = row
            by_day[row['draw_date']] = row['draw_no']
    rows = sorted(merged.values(), key=lambda r: r['draw_date'])
    work = json.loads((root / config['history']).read_bytes())['draws']
    if rows[-SIZE:] != sorted(
            ({k: r[k] for k in fields} for r in work[:SIZE]),
            key=lambda r: r['draw_date']):
        raise ValueError('Latest 308 draws disagree with the local workbench')
    if len(rows) < SIZE + 420:
        raise ValueError('Insufficient warm-up history')
    return rows


def hit_numbers(group, actual):
    return sorted(set(group) & set(actual))


def zone_statistics(periods, index, game='539'):
    config = GAMES[game]
    zones = [p['zones'][index] for p in periods]
    counts = Counter(z['hit_count'] for z in zones)
    widths = [len(z['numbers']) for z in zones]
    positions = []
    for slot in range(max(widths)):
        present = [z for z in zones if len(z['numbers']) > slot]
        eligible = [z for z in present if z['hit_count'] >= MIN_HITS]
        positions.append({'id': slot + 1, 'selected_draws': len(present),
                          'qualified_draws': len(eligible),
                          'hit_count': sum(z['numbers'][slot] in z['hits'] for z in eligible),
                          'all_hit_count': sum(z['numbers'][slot] in z['hits'] for z in present)})
    balls = [{'number': n, 'selected_draws': sum(n in z['numbers'] for z in zones),
              'hit_count': sum(n in z['hits'] for z in zones if z['hit_count'] >= MIN_HITS),
              'all_hit_count': sum(n in z['hits'] for z in zones)} for n in range(1, config['balls'] + 1)]
    return {'zone': index + 1, 'zone_name': zone_names(game)[index], 'draw_count': len(zones),
            'min_numbers': min(widths), 'max_numbers': max(widths),
            'counts': {str(n): counts[n] for n in range(config['picks'] + 1)},
            'qualified_records': sum(counts[n] for n in range(3, config['picks'] + 1)),
            'positions': positions, 'balls': balls}


def replay_groups(replay, prior, config):
    gaps = longest_omission(prior, prior[-1]['draw_date'], config['omissions'], config['balls'])
    return [replay['sim'], replay['real'], [n for n, _ in star_pairs(replay['ranking'])],
            [r['number'] for r in gaps], figure_nine(replay['ranking'])['sorted_numbers']]


def score_selection(periods, stats, groups, count):
    """Only zones with 3+ hits contribute one point per winning position."""
    qualified = Counter(n for p in periods for z in p['zones'] if z['hit_count'] >= MIN_HITS
                        for n in z['hits'])
    candidates = {n: {'number': n, 'score': 0, 'zones': 0, 'qualified_hits': qualified[n],
                      'contributions': []} for n in range(1, len(stats[0]['balls']) + 1)}
    for j, numbers in enumerate(groups):
        for k, number in enumerate(numbers):
            item = candidates[number]
            points = stats[j]['positions'][k]['hit_count'] if k < len(stats[j]['positions']) else 0
            item['score'] += points
            item['zones'] += 1
            item['contributions'].append({'zone': j + 1, 'id': k + 1, 'points': points})
    ranked = sorted(candidates.values(), key=lambda r: (-r['score'], -r['zones'], -r['qualified_hits'], r['number']))
    return ranked[:count]


def build_data(root=ROOT, game='539'):
    config = GAMES[game]
    names = zone_names(game)
    history = read_history(root, game)
    targets = history[-SIZE:]
    start = len(history) - SIZE
    indices = {r['draw_date']: start + i for i, r in enumerate(targets)}
    next_date = choose_target_date((date.fromisoformat(history[-1]['draw_date']) + timedelta(days=1)).isoformat(),
                                  history[-1]['draw_date'], game_code=config['code']).isoformat()
    batch = subprocess.run(['node', f'scripts/replay_{game}_five_groups.cjs'], cwd=root,
        input=json.dumps({'history': history, 'targets': [r['draw_date'] for r in targets] + [next_date]}),
        capture_output=True, text=True, encoding='utf-8', check=True, timeout=90)
    replay_rows = json.loads(batch.stdout)
    replays = {r['target']: r for r in replay_rows}
    if len(replay_rows) != SIZE + 1 or set(replays) != set(indices) | {next_date}:
        raise ValueError('Replay did not cover all 308 targets')
    periods, records = [], []
    for draw in reversed(targets):
        day = draw['draw_date']
        before = history[:indices[day]]
        prior = before[-1]
        replay = replays[day]
        if replay['cutoff'] != prior['draw_date'] or replay['cutoff'] >= day:
            raise ValueError('Replay used the wrong cutoff')
        groups = replay_groups(replay, before, config)
        zones = []
        for index, numbers in enumerate(groups):
            if (not numbers or len(numbers) != len(set(numbers))
                    or not set(numbers) <= set(range(1, config['balls'] + 1))):
                raise ValueError('Invalid zone numbers')
            winning = hit_numbers(numbers, draw['numbers'])
            zone = {'zone': index + 1, 'zone_name': names[index], 'numbers': numbers,
                    'numbered_selection': [{'id': i, 'number': n} for i, n in enumerate(numbers, 1)],
                    'hits': winning, 'hit_count': len(winning), 'origin': 'replay',
                    'source_cutoff': prior['draw_date']}
            zones.append(zone)
            if len(winning) >= MIN_HITS:
                records.append({**draw, **zone, 'actual_numbers': draw['numbers']})
        periods.append({**draw, 'source_cutoff': prior['draw_date'],
                        'sim_seed': replay['seed'], 'zones': zones})
    records.sort(key=lambda r: (-date.fromisoformat(r['draw_date']).toordinal(),
                               -r['hit_count'], r['zone']))
    counts = Counter(r['hit_count'] for r in records)
    stats = [zone_statistics(periods, i, game) for i in range(5)]
    current_groups = replay_groups(replays[next_date], history, config)
    ranking = score_selection(periods, stats, current_groups, config['balls'])
    selection = {'target_date': next_date, 'source_cutoff': history[-1]['draw_date'],
                 'statistics_draws': SIZE, 'method': 'sum_308_qualified_position_hits',
                 'minimum_zone_hits': MIN_HITS, 'points_per_winning_position': 1,
                 'groups': current_groups, 'picks': ranking[:config['picks']], 'ranking': ranking,
                 'tie_break': ['zones_desc', 'qualified_ball_hits_desc', 'number_asc']}
    return {'schema_version': 4, 'game': game, 'game_name': config['name'], 'ball_count': config['balls'],
            'main_number_count': config['picks'], 'special_number_included': False,
            'calculated_through': history[-1]['draw_date'],
            'mode': 'all_periods_replayed', 'minimum_hits': MIN_HITS, 'window': SIZE,
            'latest': targets[-1], 'oldest': targets[0],
            'scope': 'Each zone separately; exact hit counts of 3, 4 or 5; no combined zones.',
            'replay_method': {'description': '全部308期統一依現行規則逐期回推，先選號再核對當期獎號。',
                'real_window': 18, 'ranking_draws': 200, 'warmup_draws': 420,
                'simN': config['simN'], 'seed_base': 1120715, 'seed_epoch': '2026-12-12',
                'seed_formula': ('1120715 + max(0, days(target_date - 2026-12-12))' if game == '539'
                                 else '1120715 + days(previous_draw_date - 2026-12-12)')},
            'summary': {'draw_count': SIZE, 'zone_checks': SIZE * 5, 'replayed_zone_checks': SIZE * 5,
                        'hit_records': len(records), 'hit_draws': len({r['draw_no'] for r in records}),
                        'counts': {str(n): counts[n] for n in range(config['picks'], 2, -1)}},
            'zone_statistics': stats, 'selection': selection,
            'hits': records, 'periods': periods}


def roc(day):
    year, month, day = map(int, day.split('-'))
    return f'{year - 1911}/{month:02}/{day:02}'


def balls(numbers, hits=(), *, numbered=False):
    return ' '.join((f'<span class="slot"><sup>{i}</sup>' if numbered else '') +
                    f'<span class="ball{" hit" if n in hits else ""}">{n:02}</span>' +
                    ('</span>' if numbered else '') for i, n in enumerate(numbers, 1))


def render(data, panel_data=None):
    game = data['game']
    config = GAMES[game]
    names = zone_names(game)
    levels = list(range(config['picks'], 2, -1))
    hit_label = '、'.join(str(n) for n in reversed(levels))
    a4 = 'daily539-report.html' if game == '539' else 'daily649-report.html'
    trends = '539-trends.html' if game == '539' else '649-trends.html'
    other = '649' if game == '539' else '539'
    special_note = '只計6個主號，特別號另列且不計命中。' if game == '649' else ''
    selection = data['selection']
    summary = data['summary']
    rows = []
    for r in data['hits']:
        rows.append(f'''<tr data-zone="{r['zone']}" data-hits="{r['hit_count']}">
<td>{r['draw_no']}</td><td><time datetime="{r['draw_date']}">{roc(r['draw_date'])}</time></td>
<td>第{r['zone']}區<br>{escape(r['zone_name'])}</td><td><span class="badge">中{r['hit_count']}碼</span></td>
<td class="picks">{balls(r['numbers'], r['hits'], numbered=True)}<small>共 {len(r['numbers'])} 碼</small></td>
<td class="wins">{balls(r['hits'], r['hits'])}</td><td>{balls(r['actual_numbers'])}{('<small>特別號 ' + balls(r['special_numbers']) + '（不計）</small>') if game == '649' else ''}</td>
<td class="cutoff">{roc(r['source_cutoff'])}</td></tr>''')
    zones, numbered_stats = [], []
    for z in data['zone_statistics']:
        width = str(z['min_numbers']) if z['min_numbers'] == z['max_numbers'] else f"{z['min_numbers']}～{z['max_numbers']}"
        zones.append(f'''<tr><td>第{z['zone']}區｜{z['zone_name']}</td><td>{width}碼</td>
{''.join(f'<td>{z["counts"][str(n)]}</td>' for n in levels)}<td>{z['qualified_records']}</td></tr>''')
        headers = ''.join(f'<th>{p["id"]}</th>' for p in z['positions'])
        selected = ''.join(f'<td>{p["selected_draws"]}</td>' for p in z['positions'])
        hits = ''.join(f'<td>{p["hit_count"]}</td>' for p in z['positions'])
        ball_rows = ''.join(f'<tr><td>{b["number"]:02}</td><td>{b["selected_draws"]}</td><td>{b["hit_count"]}</td></tr>' for b in z['balls'])
        numbered_stats.append(f'''<details><summary>第{z['zone']}區｜{z['zone_name']}・編號及球號次數</summary>
<p class="muted">統計範圍為308期；只有該區中3碼以上，命中編號才各加1分，中0～2碼不計分。編號是當期選號的欄位順序，對應球號可逐期變動。</p>
<div class="scroll"><table class="position-stats"><thead><tr><th>欄位編號</th>{headers}</tr></thead><tbody>
<tr><th>命中分數（中3碼以上）</th>{hits}</tr><tr><th>選號出現期數（全308期）</th>{selected}</tr></tbody></table></div>
<details><summary>查看01～{config['balls']}球號的選入與命中次數</summary><div class="scroll ball-stats"><table><thead><tr><th>球號</th><th>選入次數（全308期）</th><th>命中次數（中3碼以上）</th></tr></thead><tbody>{ball_rows}</tbody></table></div></details></details>''')
    zones.append(f'''<tr class="total"><th>五區合計</th><td>1,540區次</td>
{''.join(f'<td>{summary["counts"][str(n)]}</td>' for n in levels)}<td>{summary['hit_records']}</td></tr>''')
    audit = []
    for p in data['periods']:
        cells = ''.join(f'<td>{len(z["hits"])}碼</td>' for z in p['zones'])
        special = '<small>特別號 ' + balls(p['special_numbers']) + '（不計）</small>' if game == '649' else ''
        audit.append(f'<tr><td>{p["draw_no"]}</td><td>{roc(p["draw_date"])}</td><td>{balls(p["numbers"])}{special}</td>{cells}</tr>')
    pick_cards = ''.join(f'<div class="pick"><span class="ball">{p["number"]:02}</span><small>第{i}名・{p["score"]}分</small></div>'
                         for i, p in enumerate(selection['picks'], 1))
    contribution_rows = ''.join(f'<tr><td>{i}</td><td>{p["number"]:02}</td><td>{p["score"]}</td><td>' +
        ('＋'.join(f'第{c["zone"]}區編號{c["id"]}：{c["points"]}' for c in p['contributions']) or '—') + '</td></tr>'
        for i, p in enumerate(selection['ranking'], 1))
    simulation_note = ('15期模擬，種子1120715，以115/12/12為基準日逐日增加，早於基準日固定1120715' if game == '539'
                       else '18期模擬，以前一期開獎日期為種子日期；種子為1120715加上該日期與115/12/12的日數差')
    panel_section = panel_link = ''
    if game == '539' and panel_data is not None:
        from scripts.build_539_panel_hits import render_fragment
        panel_section = render_fragment(panel_data)
        panel_link = '<a href="#panel-replay">6上／6下／7／8區統計 ↓</a>'
    return f'''<!doctype html>
<html lang="zh-Hant"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{config['name']}｜308期五區回推・中3碼以上</title><link rel="stylesheet" href="539-five-group-hits.css?v=3"></head><body><main>
<header><nav><a href="index.html">← 首頁</a><a href="{a4}">A4總表</a><a href="{trends}">五區對照表</a><a href="{other}-five-group-hits.html">{GAMES[other]['name']}回推統計</a><a href="data/{game}-five-group-hits.csv" download>下載命中CSV</a><a href="data/{game}-five-group-hits.json" download>完整308期資料</a></nav>
{panel_link}<p class="eyebrow">{'DAILY 539' if game == '539' else 'LOTTO 6/49'} · FIVE ZONES</p><h1>{config['name']}最新308期・五區逐期回推</h1><p class="subtitle">中{hit_label}碼紀錄與編號次數</p>
<p>{roc(data['oldest']['draw_date'])} — {roc(data['latest']['draw_date'])}　｜　最新 {data['latest']['draw_no']} 期</p>
<p class="muted">全部308期統一依現行五區規則回推。每期先用開獎前資料選號，再核對當期獎號；各區分開計算。{special_note}</p></header>
<div class="metrics"><div class="metric"><span>{summary['hit_records']}</span><label>中3碼以上紀錄・{summary['hit_draws']}個不同期別</label></div>
{''.join(f'<div class="metric"><span>{summary["counts"][str(n)]}</span><label>中{n}碼紀錄</label></div>' for n in levels)}</div>
<section class="selection" id="selection"><h2>五區綜合分數・選{config['picks']}碼</h2>
<p>下期日期：{roc(selection['target_date'])}　｜　依截至 {roc(selection['source_cutoff'])} 的最新308期統計</p>
<div class="pick-list">{pick_cards}</div><p class="muted">只有各區中3碼以上的紀錄，命中編號才各加1分。將目前球號所在的各區編號累計分數相加，依綜合分數由高到低排名；中0～2碼不計分。同分依涵蓋區數、達標紀錄中的球號命中次數、球號排序。這是統計選號，無法保證開獎結果。</p>
<details><summary>查看全部{config['balls']}碼排名、編號與加分來源</summary><div class="scroll"><table class="selection-ranking"><thead><tr><th>名次</th><th>球號</th><th>綜合分數</th><th>各區編號及命中分數</th></tr></thead><tbody>{contribution_rows}</tbody></table></div></details></section>
<section id="zone-summary"><h2>五區統計・各308期</h2><p class="muted">中{hit_label}碼分別為剛好命中該碼數，不重複累計。同一期若有多區達標，各區各列一筆。</p>
<div class="scroll zone-summary"><table><thead><tr><th>區別（編號）</th><th>選號數</th>{''.join(f'<th>中{n}碼</th>' for n in levels)}<th>中3碼以上</th></tr></thead><tbody>{''.join(zones)}</tbody></table></div></section>
<section id="records"><h2>中3碼以上明細・由近到遠</h2><p class="muted">選號左上灰字為該區當期欄位編號；細黑圈為命中號碼。每區保留完整選號，未依紙張欄寬截斷。</p>
<div class="controls"><label>區別<select id="zone" aria-label="區別"><option value="">全部五區</option>{''.join(f'<option value="{i}">第{i}區｜{name}</option>' for i, name in enumerate(names,1))}</select></label>
<label>命中碼數<select id="hit-count" aria-label="命中碼數"><option value="">中3碼以上</option>{''.join(f'<option value="{n}">只看中{n}碼</option>' for n in levels)}</select></label>
<label>期別、日期或選號<input id="search" type="search" placeholder="例如 115000268 或 115/11/05"></label><button id="reset" type="button">重設</button><p id="visible-count" aria-live="polite">共 {len(rows)} 筆</p></div>
<div class="scroll" tabindex="0" aria-label="中3碼以上明細，可左右捲動"><table class="records"><thead><tr><th>期別</th><th>日期（民國）</th><th>區別</th><th>命中數</th><th>回推選號及編號</th><th>命中號碼</th><th>當期開獎號碼</th><th>資料截止日</th></tr></thead><tbody id="hit-rows">{''.join(rows)}</tbody></table></div><p id="empty" hidden>此條件沒有命中紀錄。</p></section>
<section id="number-statistics"><h2>五區編號及統計次數</h2><p class="muted">各區分開列出欄位編號的命中次數，以及01～{config['balls']}球號的選入次數、命中次數。</p>{''.join(numbered_stats)}</section>
<details id="coverage"><summary>查看全部308期五區命中數</summary><div class="scroll"><table><thead><tr><th>期別</th><th>日期</th><th>開獎號碼</th>{''.join(f'<th>第{i}區</th>' for i in range(1,6))}</tr></thead><tbody>{''.join(audit)}</tbody></table></div></details>
<details><summary>回推規則</summary><p>第1、2區：分別以模擬資料、開獎前真實資料計算熱號、冷號、遺漏回補、混合四組，再合併去重。真實資料的滑動窗口為前18期。</p>
<p>第3區星號及第5區每日圖形：依前200期相鄰分數排名計算。第4區最後遺漏：以前一期截止的漏期排名取{config['omissions']}碼，依漏期多到少、同漏期按球號排列。</p>
<p>模擬區沿用目前規則：{simulation_note}；相同日期重算得到相同選號。前420期歷史資料供每期計算暖機，統計結果只計最新308期。{special_note}</p>
<p>下載的JSON保留308期各區完整選號、欄位編號、命中數、統計次數及資料截止日。這是依現行規則回推的歷史試算。</p></details>
{panel_section}<footer>本機資料截至 {roc(data['latest']['draw_date'])}・{data['latest']['draw_no']} 期。{'五區' if game == '539' else ''}共308期、1,540區次，依開獎前資料回推。</footer></main>
<script src="539-five-group-hits.js?v={4 if game == '539' else 3}"></script></body></html>'''


def render_csv(data):
    output = io.StringIO(newline='')
    writer = csv.writer(output, lineterminator='\n')
    writer.writerow(['期別', '日期', '區別編號', '區別', '命中碼數', '回推選號', '命中號碼', '資料截止日'])
    for r in data['hits']:
        writer.writerow([r['draw_no'], r['draw_date'], r['zone'], r['zone_name'], r['hit_count'],
                         ' '.join(f'{n:02}' for n in r['numbers']),
                         ' '.join(f'{n:02}' for n in r['hits']), r['source_cutoff']])
    return output.getvalue()


def main(game='539'):
    data = build_data(game=game)
    panel_data = None
    if game == '539':
        from scripts.build_539_panel_hits import build_data as build_panels
        panel_data = build_panels(ROOT)
    folder = ROOT / 'docs/data'
    folder.mkdir(parents=True, exist_ok=True)
    outputs = {
        folder / f'{game}-five-group-hits.json': json.dumps(data, ensure_ascii=False, separators=(',', ':')) + '\n',
        folder / f'{game}-five-group-hits.csv': '\ufeff' + render_csv(data),
        ROOT / f'docs/{game}-five-group-hits.html': render(data, panel_data),
    }
    if panel_data is not None:
        from scripts.build_539_panel_hits import render_csv as panel_csv
        outputs[folder / '539-panel-hits.json'] = json.dumps(panel_data, ensure_ascii=False, separators=(',', ':')) + '\n'
        outputs[folder / '539-panel-hits.csv'] = '\ufeff' + panel_csv(panel_data)
    for path, content in outputs.items():
        pending = path.with_suffix(path.suffix + '.tmp')
        pending.write_text(content, encoding='utf-8', newline='')
        pending.replace(path)
    print(json.dumps(data['summary'], ensure_ascii=False))


if __name__ == '__main__':
    main()
