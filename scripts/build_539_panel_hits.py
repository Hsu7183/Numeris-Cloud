"""Replay A4 6-upper/6-lower/7/8 left-hand selections for the latest 308 draws."""
from collections import Counter
import csv
from datetime import date
from hashlib import sha256
import io
import json
from pathlib import Path

from scripts.a4_numbered_308 import calculate
from scripts.backtest_539_adjacent import rank
from scripts.first_panel_308 import calculate as watermark_statistics
from scripts.build_539_five_group_hits import GAMES, balls, read_history, roc

ROOT = Path(__file__).resolve().parents[1]
SIZE = 308
SPECS = (
    ('6-up', '6上', 'frequency', 11),
    ('6-down', '6下', 'statistics', 11),
    ('7', '第7區', 'counts', 12),
    ('8', '第8區', 'ranking', 13),
)


def game_specs(game='539'):
    extra = 3 if game == '649' else 0
    return tuple((key, label, field, width + extra) for key, label, field, width in SPECS)


def panel_orders(prior, game='539'):
    """Accept preceding draws only; use the same ordering as the printed A4."""
    if len(prior) < SIZE:
        raise ValueError('Each replay requires 308 preceding actual draws')
    config = GAMES[game]
    lower = watermark_statistics(prior, prior[-1], ball_count=39, main_count=5) if game == '539' else None
    data = calculate(prior, prior[-1], balls=config['balls'], picks=config['picks'],
                     adjacent_ranking=rank(prior[-200:], ball_count=config['balls']), lower_statistics=lower)
    orders = {key: (data['statistics']['items'] if field == 'statistics' else data[field])
              for key, _, field, _ in game_specs(game)}
    return data, orders


def statistics(periods, key, label, width, picks=5, original_indices=False):
    rows = [next(z for z in p['panels'] if z['zone'] == key) for p in periods]
    counts = Counter(r['hit_count'] for r in rows)
    positions = []
    for slot in range(1, (39 if original_indices else width) + 1):
        by_level = {str(n): sum(r['hit_count'] == n and slot in r['hit_ids'] for r in rows)
                    for n in range(picks, 2, -1)}
        selected_draws = sum(any(i['id'] == slot for i in r['numbered_selection']) for r in rows)
        positions.append({'id': slot, 'selected_draws': selected_draws, 'counts': by_level,
                          'hit_count': sum(by_level.values())})
    return {'zone': key, 'label': label, 'selected_numbers': width, 'draw_count': len(rows),
            'counts': {str(n): counts[n] for n in range(picks + 1)},
            'qualified_records': sum(counts[n] for n in range(3, picks + 1)), 'positions': positions}


def build_data(root=ROOT, history=None, game='539'):
    config, specs = GAMES[game], game_specs(game)
    levels = list(range(config['picks'], 2, -1))
    history = read_history(root, game) if history is None else history
    warmup = 18 if game == '539' else 0
    if len(history) < SIZE * 2 + warmup:
        raise ValueError('Insufficient historical draws for 308 fully warmed-up replays')
    if history != sorted(history, key=lambda r: (r['draw_date'], r['draw_no'])):
        raise ValueError('Replay history must be chronological')
    start = len(history) - SIZE
    periods, records = [], []
    for i in range(len(history) - 1, start - 1, -1):
        draw, prior = history[i], history[max(0, i - SIZE - warmup):i]
        data, orders = panel_orders(prior, game)
        if prior[-1]['draw_date'] >= draw['draw_date']:
            raise ValueError('Target draw entered the ranking source')
        panels = []
        for key, label, _, width in specs:
            selected = orders[key][:width]
            numbers = [r['number'] for r in selected]
            hits = sorted(set(numbers) & set(draw['numbers']))
            item = {'zone': key, 'label': label, 'numbers': numbers,
                    'numbered_selection': [dict(id=r['rank'], **{k: v for k, v in r.items() if k != 'rank'})
                                           for r in selected],
                    'hits': hits, 'hit_ids': [r['rank'] for r in selected if r['number'] in hits],
                    'hit_count': len(hits), 'source_cutoff': prior[-1]['draw_date']}
            panels.append(item)
            if len(hits) >= 3:
                records.append({**draw, **item, 'actual_numbers': draw['numbers']})
        periods.append({**draw, 'source_cutoff': prior[-1]['draw_date'],
                        'source_window': {'draw_count': SIZE, 'start_date': data['start_date'],
                                          'end_date': prior[-1]['draw_date'],
                                          'source_sha256': data['source_sha256']}, 'panels': panels})
    order = {key: i for i, (key, *_) in enumerate(specs)}
    records.sort(key=lambda r: (-date.fromisoformat(r['draw_date']).toordinal(),
                               -r['hit_count'], order[r['zone']]))
    counts = Counter(r['hit_count'] for r in records)
    _, current_orders = panel_orders(history[-SIZE - warmup:], game)
    current = [{'zone': key, 'label': label, 'numbers': [r['number'] for r in current_orders[key][:width]]}
               for key, label, _, width in specs]
    if game == '539':
        current[1]['original_ids'] = [r['rank'] for r in current_orders['6-down'][:specs[1][3]]]
        current[1]['frequencies'] = [r['frequency'] for r in current_orders['6-down'][:specs[1][3]]]
    source = history[-(SIZE * 2 + warmup):]
    result = {'schema_version': 1, 'game': game, 'window': SIZE, 'minimum_hits': 3,
              'latest': history[-1], 'oldest': history[start],
              'mode': 'pre_draw_308_replay', 'source_sha256': sha256(json.dumps(source, sort_keys=True).encode()).hexdigest(),
              'rules': {'6-up': f'308 draws: frequency desc, gap desc, ball asc; first {specs[0][3]}',
                        '6-down': (f'308 preceding draws of original pre-draw 18-window watermark hits; first {specs[1][3]} original IDs mapped to matching 6-upper positions'
                                   if game == '539' else f'6-lower original indices/underlying balls; first {specs[1][3]}'),
                        '7': f'308 draws: frequency desc, ball asc; first {specs[2][3]}',
                        '8': f'original adjacent scores over 20/50/100/200 preceding draws; first {specs[3][3]}',
                        'qualified_position_points': 'One per winning slot only in exact ' + '/'.join(str(n) for n in reversed(levels)) + '-hit records'},
              'summary': {'draw_count': SIZE, 'panel_checks': SIZE * len(specs),
                          'hit_records': len(records), 'hit_draws': len({r['draw_no'] for r in records}),
                          'counts': {str(n): counts[n] for n in levels}},
              'panel_statistics': [statistics(periods, key, label, width, config['picks'], game == '539' and key == '6-down') for key, label, _, width in specs],
              'current_panels': current, 'hits': records, 'periods': periods}
    validate(result)
    return result


def validate(data):
    specs = game_specs(data['game'])
    if len(data['periods']) != SIZE or len({p['draw_no'] for p in data['periods']}) != SIZE:
        raise ValueError('Expected 308 unique replay targets')
    expected = set()
    for p in data['periods']:
        if p['source_cutoff'] >= p['draw_date'] or p['source_window']['draw_count'] != SIZE:
            raise ValueError('Invalid replay source window')
        if [(z['zone'], len(z['numbers'])) for z in p['panels']] != [(s[0], s[3]) for s in specs]:
            raise ValueError('Wrong selected panel widths')
        for z in p['panels']:
            hits = sorted(set(z['numbers']) & set(p['numbers']))
            if (len(set(z['numbers'])) != len(z['numbers']) or z['hits'] != hits
                    or z['hit_count'] != len(hits)
                    or [r['number'] for r in z['numbered_selection']] != z['numbers']
                    or z['hit_ids'] != [r['id'] for r in z['numbered_selection'] if r['number'] in hits]):
                raise ValueError('Panel hits/indices disagree with draw')
            if len(hits) >= 3:
                expected.add((p['draw_no'], z['zone']))
    if expected != {(r['draw_no'], r['zone']) for r in data['hits']} or len(expected) != len(data['hits']):
        raise ValueError('Qualified records are incomplete or duplicated')
    for stats in data['panel_statistics']:
        eligible_hits = sum(r['hit_count'] for r in data['hits'] if r['zone'] == stats['zone'])
        if sum(stats['counts'].values()) != SIZE or sum(p['hit_count'] for p in stats['positions']) != eligible_hits:
            raise ValueError('Numbered position totals do not reconcile')


def numbered_balls(record):
    return ' '.join(f'<span class="slot"><sup>{item["id"]}</sup>' +
                    balls([item['number']], record['hits']) + '</span>'
                    for item in record['numbered_selection'])


def render_fragment(data):
    game = data['game']
    config, specs = GAMES[game], game_specs(game)
    levels = list(range(config['picks'], 2, -1))
    hit_label = '、'.join(str(n) for n in reversed(levels))
    special_note = '只計6個主號，特別號另列且不計命中。' if game == '649' else ''
    lower_note = ('6下先依308期原浮水印編號次數取左側編號，再到當期6上同編號的位置取對應球號；浮水印保留原編號。'
                  if game == '539' else '6上、6下沿用總表原編號對應的球號，依現行總表規則兩列排序相同，各自分列。')
    totals, positions = [], []
    for s in data['panel_statistics']:
        totals.append(f'<tr><th>{s["label"]}</th><td>左起{s["selected_numbers"]}碼</td>' +
                      ''.join(f'<td>{s["counts"][str(n)]}</td>' for n in levels) +
                      f'<td>{s["qualified_records"]}</td></tr>')
        numbered = sorted(s['positions'], key=lambda p: (-p['hit_count'], p['id']))
        rows = ''.join(f'<tr><td>{i}</td><td>{p["id"]}</td>' +
                       ''.join(f'<td>{p["counts"][str(n)]}</td>' for n in levels) +
                       f'<td>{p["hit_count"]}</td><td>{p["selected_draws"]}</td></tr>'
                       for i, p in enumerate(numbered, 1))
        positions.append(f'<details open id="panel-index-{s["zone"]}"><summary>{s["label"]}・左起{s["selected_numbers"]}碼・編號次數</summary>'
                         '<div class="scroll"><table><thead><tr><th>次數順位</th><th>原欄位編號</th>' +
                         ''.join(f'<th>中{n}碼紀錄內命中次數</th>' for n in levels) +
                         f'<th>編號命中合計</th><th>選入期數</th></tr></thead><tbody>{rows}</tbody></table></div></details>')
    record_rows = []
    for r in data['hits']:
        record_rows.append(f'<tr data-zone="{r["zone"]}" data-hits="{r["hit_count"]}">'
                           f'<td>{r["draw_no"]}</td><td>{roc(r["draw_date"])}</td><td>{r["label"]}</td>'
                           f'<td>中{r["hit_count"]}碼</td><td class="picks">{numbered_balls(r)}</td>'
                           f'<td class="wins">{balls(r["hits"],r["hits"])}<small>命中編號：' +
                           '、'.join(map(str,r['hit_ids'])) + '</small></td>'
                           f'<td>{balls(r["actual_numbers"])}' +
                           (f'<small>特別號 {balls(r["special_numbers"])}（不計）</small>' if game == '649' else '') +
                           f'</td><td class="cutoff">{roc(r["source_cutoff"])}</td></tr>')
    audit = ''.join(f'<tr><td>{p["draw_no"]}</td><td>{roc(p["draw_date"])}</td><td>{balls(p["numbers"])}' +
                    (f'<small>特別號 {balls(p["special_numbers"])}（不計）</small>' if game == '649' else '') + '</td>' +
                    ''.join(f'<td>{z["hit_count"]}碼</td>' for z in p['panels']) + '</tr>' for p in data['periods'])
    summary = data['summary']
    return f'''<!-- panel-replay-start -->
<section id="panel-replay" aria-labelledby="panel-replay-title">
<h2 id="panel-replay-title">{config['name']}最新308期・6上／6下／7／8區左側選號回推</h2>
<p class="subtitle">中{hit_label}碼紀錄與編號次數</p>
<p>{roc(data['oldest']['draw_date'])} — {roc(data['latest']['draw_date'])}｜最新 {data['latest']['draw_no']} 期</p>
<p>6上、6下各取左起{specs[0][3]}碼；第7區取左起{specs[2][3]}碼；第8區取左起{specs[3][3]}碼。每期先用開獎前資料排列，再核對當期{config['picks']}個獎號。{special_note}</p>
<p class="muted">{lower_note}6上／6下／7區使用開獎前308期；8區保留原20／50／100／200期相鄰排名。</p>
<nav aria-label="第6至8區資料"><a href="#panel-records">中3碼以上明細</a><a href="#panel-number-statistics">編號次數</a><a href="data/{game}-panel-hits.csv" download>下載6上／6下／7／8命中CSV</a><a href="data/{game}-panel-hits.json" download>完整308期資料</a></nav>
<div class="metrics"><div class="metric"><span>{summary['hit_records']}</span><label>中3碼以上紀錄・{summary['hit_draws']}個不同期別</label></div>
{''.join(f'<div class="metric"><span>{summary["counts"][str(n)]}</span><label>中{n}碼紀錄</label></div>' for n in levels)}</div>
<div class="scroll zone-summary"><table><thead><tr><th>區別</th><th>取號範圍</th>{''.join(f'<th>中{n}碼</th>' for n in levels)}<th>中3碼以上</th></tr></thead><tbody>{''.join(totals)}</tbody></table></div>
<p class="muted">每列各308期；{hit_label}碼分別為剛好命中該碼數。每個區列分開計算，同一期可列出多筆。</p>
<section id="panel-number-statistics"><h3>編號命中次數・由多到少</h3><p>只有該列中3碼以上，命中的原欄位編號才各計1次，中0～2碼不計。次數由多到少排列，原欄位編號保留；同次數按原編號排列。</p>{''.join(positions)}</section>
<section id="panel-records"><h3>中3碼以上明細・由近到遠</h3><p class="muted">選號左上灰字是當期原欄位編號，細黑圈為命中號碼。列出完整選號、命中編號與當期開獎號碼。</p>
<div class="controls"><label>區列<select id="panel-zone" aria-label="6至8區區列"><option value="">全部6上／6下／7／8</option>{''.join(f'<option value="{key}">{label}・左起{width}碼</option>' for key,label,_,width in specs)}</select></label>
<label>命中碼數<select id="panel-hit-count" aria-label="6至8區命中碼數"><option value="">中3碼以上</option>{''.join(f'<option value="{n}">只看中{n}碼</option>' for n in levels)}</select></label>
<label>期別、日期或號碼<input id="panel-search" type="search" placeholder="搜尋6至8區的期別或日期"></label><button id="panel-reset" type="button">重設6至8區</button><p id="panel-visible-count" aria-live="polite">共{len(record_rows)}筆</p></div>
<div class="scroll" tabindex="0" aria-label="6上6下7及8區中3碼以上明細，可左右捲動"><table class="records"><thead><tr><th>期別</th><th>日期（民國）</th><th>區列</th><th>命中數</th><th>回推選號及原編號</th><th>命中號碼與編號</th><th>當期開獎號碼</th><th>資料截止日</th></tr></thead><tbody id="panel-hit-rows">{''.join(record_rows)}</tbody></table></div><p id="panel-empty" hidden>此條件沒有命中紀錄。</p></section>
<details><summary>查看全部308期・6上／6下／7／8命中數</summary><div class="scroll"><table><thead><tr><th>期別</th><th>日期</th><th>開獎號碼</th><th>6上</th><th>6下</th><th>第7區</th><th>第8區</th></tr></thead><tbody>{audit}</tbody></table></div></details>
</section>
<!-- panel-replay-end -->'''


def render_csv(data):
    output = io.StringIO(newline='')
    writer = csv.writer(output, lineterminator='\n')
    writer.writerow(['期別','日期','區列','取號數','命中碼數','原編號及選號','命中號碼','命中原編號','當期開獎號碼','開獎前資料截止日'] +
                    (['特別號（不計）'] if data['game'] == '649' else []))
    for r in data['hits']:
        writer.writerow([r['draw_no'],r['draw_date'],r['label'],len(r['numbers']),r['hit_count'],
                         ' '.join(f'{i["id"]}:{i["number"]:02}' for i in r['numbered_selection']),
                         ' '.join(f'{n:02}' for n in r['hits']),' '.join(map(str,r['hit_ids'])),
                         ' '.join(f'{n:02}' for n in r['actual_numbers']),r['source_cutoff']] +
                        ([' '.join(f'{n:02}' for n in r['special_numbers'])] if data['game'] == '649' else []))
    return output.getvalue()
