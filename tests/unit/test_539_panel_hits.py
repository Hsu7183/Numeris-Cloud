"""Check A4 replay ordering, exclusion of target draws, and qualified slot totals."""
from collections import Counter
import copy
import csv
import io
import json
import subprocess
import unittest

from scripts.build_539_panel_hits import ROOT, game_specs, build_data, render_fragment, render_csv
from scripts.build_539_five_group_hits import GAMES, read_history


class PanelHitsTest(unittest.TestCase):
    game = '539'

    @classmethod
    def setUpClass(cls):
        cls.config, cls.specs = GAMES[cls.game], game_specs(cls.game)
        cls.levels = list(range(cls.config['picks'], 2, -1))
        cls.history = read_history(ROOT, cls.game)
        cls.data = json.loads((ROOT / f'docs/data/{cls.game}-panel-hits.json').read_bytes())

    def test_308_periods_widths_and_frequency_order_from_preceding_draws(self):
        data = self.data
        self.assertEqual([p['draw_no'] for p in data['periods']],
                         [p['draw_no'] for p in reversed(self.history[-308:])])
        self.assertEqual(data['summary']['panel_checks'], 1232)
        for offset, period in enumerate(data['periods']):
            index = len(self.history) - 1 - offset
            prior = list(reversed(self.history[index - 308:index]))
            counts = Counter(n for p in prior for n in p['numbers'])
            gaps = {n: next((i for i, p in enumerate(prior) if n in p['numbers']), 308)
                    for n in range(1, self.config['balls'] + 1)}
            expected_6 = sorted(gaps, key=lambda n: (-counts[n], -gaps[n], n))[:self.specs[0][3]]
            expected_7 = sorted(gaps, key=lambda n: (-counts[n], n))[:self.specs[2][3]]
            self.assertEqual([z['numbers'] for z in period['panels'][:3]],
                             [expected_6, expected_6, expected_7])
            self.assertLess(period['source_cutoff'], period['draw_date'])
            self.assertEqual(period['source_window']['start_date'], prior[-1]['draw_date'])
            for z, spec in zip(period['panels'], self.specs, strict=True):
                self.assertEqual((z['zone'], len(z['numbers'])), (spec[0], spec[3]))
                self.assertEqual([r['id'] for r in z['numbered_selection']], list(range(1, spec[3] + 1)))

    def test_panel_8_matches_original_javascript_ranking_at_multiple_dates(self):
        targets = [self.data['periods'][i] for i in (0, 153, 307)]
        js = """
const fs=require('fs');const {replay}=require('./scripts/replay_539_five_groups.cjs');
const i=JSON.parse(fs.readFileSync(0,'utf8'));
process.stdout.write(JSON.stringify(i.targets.map(t=>replay(i.history,t).ranking.slice(0,13).map(r=>r.number))));
"""
        js = js.replace('replay_539_', f'replay_{self.game}_').replace('.slice(0,13)', f'.slice(0,{self.specs[3][3]})')
        run = subprocess.run(['node', '-e', js], cwd=ROOT,
                             input=json.dumps({'history': self.history, 'targets': [p['draw_date'] for p in targets]}),
                             text=True, capture_output=True, check=True)
        self.assertEqual(json.loads(run.stdout), [p['panels'][3]['numbers'] for p in targets])

    def test_target_and_future_numbers_do_not_change_selection(self):
        target = self.data['periods'][40]
        changed = copy.deepcopy(self.history)
        for row in changed:
            if row['draw_date'] >= target['draw_date']:
                row['numbers'] = list(range(1, self.config['picks'] + 1))
                if self.game == '649':
                    row['special_numbers'] = [49]
        replay = next(p for p in build_data(history=changed, game=self.game)['periods'] if p['draw_no'] == target['draw_no'])
        self.assertEqual([z['numbered_selection'] for z in replay['panels']],
                         [z['numbered_selection'] for z in target['panels']])
        self.assertEqual(replay['source_window'], target['source_window'])

    def test_exact_hit_records_indices_and_position_totals(self):
        records = []
        points = Counter()
        by_level = Counter()
        for period in self.data['periods']:
            for z in period['panels']:
                winning_ids = [i for i, n in enumerate(z['numbers'], 1) if n in period['numbers']]
                self.assertEqual(z['hit_ids'], winning_ids)
                self.assertEqual(z['hit_count'], len(winning_ids))
                if len(winning_ids) >= 3:
                    records.append((period['draw_no'], z['zone']))
                    for slot in winning_ids:
                        points[z['zone'], slot] += 1
                        by_level[z['zone'], slot, len(winning_ids)] += 1
        self.assertEqual(set(records), {(r['draw_no'], r['zone']) for r in self.data['hits']})
        self.assertEqual(len(records), len(self.data['hits']))
        for stats in self.data['panel_statistics']:
            self.assertEqual(sum(stats['counts'].values()), 308)
            for p in stats['positions']:
                self.assertEqual(p['hit_count'], points[stats['zone'], p['id']])
                self.assertEqual(p['counts'], {str(n): by_level[stats['zone'], p['id'], n] for n in self.levels})
        days = [r['draw_date'] for r in self.data['hits']]
        self.assertEqual(days, sorted(days, reverse=True))

    def test_current_four_orders_match_published_a4_and_web_exports(self):
        folder = 'lotto649' if self.game == '649' else 'daily539'
        meta = json.loads((ROOT / 'docs/reports' / folder / 'latest.json').read_bytes())
        if meta['cutoff']['draw_date'] == self.data['latest']['draw_date']:
            a4 = meta['a4_308']
            for got, (_, _, field, width) in zip(self.data['current_panels'], self.specs, strict=True):
                rows = a4['statistics']['items'] if field == 'statistics' else a4[field]
                self.assertEqual(got['numbers'], [r['number'] for r in rows[:width]])
        page = (ROOT / f'docs/{self.game}-five-group-hits.html').read_text(encoding='utf-8')
        self.assertEqual(page.count('id="panel-replay"'), 1)
        self.assertLess(page.index('id="number-statistics"'), page.index('id="panel-replay"'))
        fragment = render_fragment(self.data)
        self.assertEqual(fragment.count('<tr data-zone='), len(self.data['hits']))
        for value in ('6上', '6下', *(f'左起{width}碼' for _,_,_,width in self.specs), '中3碼以上明細・由近到遠', '命中編號'):
            self.assertIn(value, fragment)
        for key,_,_,_ in self.specs:
            self.assertEqual(fragment.count(f'id="panel-index-{key}"'), 1)
        for level in self.levels:
            self.assertIn(f'<th>中{level}碼紀錄內命中次數</th>', fragment)
        csv_rows = list(csv.DictReader(io.StringIO(render_csv(self.data))))
        self.assertEqual(len(csv_rows), len(self.data['hits']))
        for row, record in zip(csv_rows, self.data['hits'], strict=True):
            self.assertEqual(row['命中原編號'], ' '.join(map(str, record['hit_ids'])))


if __name__ == '__main__':
    unittest.main()
