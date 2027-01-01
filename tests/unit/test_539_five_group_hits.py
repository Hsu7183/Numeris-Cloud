"""Verify 308-draw replay coverage, 3+ hits, numbered counts and no look-ahead."""
from collections import Counter
from datetime import date, timedelta
import csv
import io
import json
import subprocess
import unittest

from scripts.build_539_five_group_hits import (
    GAMES, hit_numbers, read_history, render, render_csv, score_selection, zone_statistics, ROOT,
)


class FiveGroupHitsTest(unittest.TestCase):
    game = '539'

    @classmethod
    def setUpClass(cls):
        cls.data = json.loads((ROOT / f'docs/data/{cls.game}-five-group-hits.json').read_bytes())

    def test_all_308_targets_and_all_qualifying_records(self):
        data = self.data
        expected = list(reversed(read_history(ROOT, self.game)[-308:]))
        self.assertEqual([p['draw_no'] for p in data['periods']], [p['draw_no'] for p in expected])
        self.assertEqual(data['summary']['replayed_zone_checks'], 1540)
        found = set()
        for p in data['periods']:
            self.assertLess(p['source_cutoff'], p['draw_date'])
            self.assertEqual(len(p['zones']), 5)
            for z in p['zones']:
                self.assertEqual(z['origin'], 'replay')
                self.assertEqual(z['source_cutoff'], p['source_cutoff'])
                self.assertEqual(z['hits'], sorted(set(z['numbers']) & set(p['numbers'])))
                self.assertEqual(z['hit_count'], len(z['hits']))
                self.assertEqual(z['numbered_selection'],
                    [{'id': i, 'number': n} for i, n in enumerate(z['numbers'], 1)])
                if len(z['hits']) >= 3:
                    found.add((p['draw_no'], z['zone']))
        self.assertEqual(found, {(r['draw_no'], r['zone']) for r in data['hits']})
        self.assertEqual(len(found), len(data['hits']))
        actual = {p['draw_no']: p['numbers'] for p in data['periods']}
        for r in data['hits']:
            self.assertEqual(r['actual_numbers'], actual[r['draw_no']])
            self.assertGreaterEqual(r['hit_count'], 3)
        keys = [(-date.fromisoformat(r['draw_date']).toordinal(), -r['hit_count'], r['zone'])
                for r in data['hits']]
        self.assertEqual(keys, sorted(keys))

    def test_exact_counts_and_numbered_totals(self):
        data = self.data
        for stats in data['zone_statistics']:
            zones = [p['zones'][stats['zone'] - 1] for p in data['periods']]
            counted = Counter(len(z['hits']) for z in zones)
            self.assertEqual(stats['counts'], {str(n): counted[n] for n in range(GAMES[self.game]['picks'] + 1)})
            self.assertEqual(sum(stats['counts'].values()), 308)
            self.assertEqual(sum(b['selected_draws'] for b in stats['balls']), sum(len(z['numbers']) for z in zones))
            eligible_hits = sum(len(z['hits']) for z in zones if z['hit_count'] >= 3)
            self.assertEqual(sum(b['hit_count'] for b in stats['balls']), eligible_hits)
            self.assertEqual(sum(b['hit_count'] for b in stats['positions']), eligible_hits)
            self.assertEqual(sum(b['all_hit_count'] for b in stats['positions']), sum(len(z['hits']) for z in zones))
            for b in stats['balls']:
                self.assertEqual(b['selected_draws'], sum(b['number'] in z['numbers'] for z in zones))
                self.assertEqual(b['hit_count'], sum(b['number'] in z['hits'] for z in zones if z['hit_count'] >= 3))
        counts = Counter(r['hit_count'] for r in data['hits'])
        self.assertEqual(data['summary']['counts'], {str(n): counts[n] for n in range(GAMES[self.game]['picks'], 2, -1)})
        self.assertEqual(data['summary']['hit_records'], sum(counts.values()))

    def test_current_replay_matches_existing_report_calculator(self):
        target = (date.fromisoformat(self.data['latest']['draw_date']) + timedelta(days=1)).isoformat()
        calc = subprocess.run(['node', f'scripts/calculate_{self.game}_daily_report.cjs', '--date=' + target],
                              cwd=ROOT, capture_output=True, text=True, check=True)
        expected = json.loads(calc.stdout)
        js = "const {replay}=require('./scripts/replay_539_five_groups.cjs');const fs=require('fs');const i=JSON.parse(fs.readFileSync(0,'utf8'));process.stdout.write(JSON.stringify(replay(i.history,i.target)));"
        run = subprocess.run(['node', '-e', js.replace('replay_539_', f'replay_{self.game}_')], cwd=ROOT, input=json.dumps(
            {'history': read_history(ROOT, self.game), 'target': target}), capture_output=True, text=True, check=True)
        got = json.loads(run.stdout)
        self.assertEqual(got['ranking'], expected['ranking'])
        self.assertEqual(got['seed'], expected['seed'])
        for key in ('sim', 'real'):
            self.assertEqual(got[key], sorted({n for g in expected[key] for n in g['numbers']}))

    def test_target_and_future_results_do_not_enter_selection(self):
        js = """
const {replay}=require('./scripts/replay_539_five_groups.cjs');
const fs=require('fs');const input=JSON.parse(fs.readFileSync(0,'utf8'));
const a=replay(input.history,'2026-11-05');
for(const row of input.history) if(row.draw_date>='2026-11-05') row.numbers=[1,2,3,4,5];
const b=replay(input.history,'2026-11-05');
if(JSON.stringify(a)!==JSON.stringify(b)) throw Error('Future result leakage');
"""
        subprocess.run(['node', '-e', js.replace('replay_539_', f'replay_{self.game}_')], cwd=ROOT,
            input=json.dumps({'history': read_history(ROOT, self.game)}), text=True, check=True)

    def test_selection_sums_only_qualified_numbered_position_scores(self):
        data, config = self.data, GAMES[self.game]
        selection = data['selection']
        self.assertEqual(selection['statistics_draws'], 308)
        self.assertEqual(selection['minimum_zone_hits'], 3)
        self.assertEqual(len(selection['picks']), config['picks'])
        self.assertEqual({r['number'] for r in selection['ranking']}, set(range(1, config['balls'] + 1)))
        # Independently count only the 3+ records at each numbered position.
        positions = Counter()
        for row in data['hits']:
            for i, number in enumerate(row['numbers'], 1):
                if number in row['hits']:
                    positions[(row['zone'], i)] += 1
        for row in selection['ranking']:
            contributions = []
            for j, group in enumerate(selection['groups'], 1):
                if row['number'] in group:
                    i = group.index(row['number']) + 1
                    contributions.append({'zone': j, 'id': i, 'points': positions[(j, i)]})
            self.assertEqual(row['contributions'], contributions)
            self.assertEqual(row['score'], sum(c['points'] for c in contributions))
        ordered = sorted(selection['ranking'], key=lambda r: (-r['score'], -r['zones'], -r['qualified_hits'], r['number']))
        self.assertEqual(selection['ranking'], ordered)
        self.assertEqual(selection['picks'], ordered[:config['picks']])
        self.assertLess(selection['source_cutoff'], selection['target_date'])

    def test_two_hit_period_adds_no_points(self):
        periods = []
        for actual, hits in (([1, 2, 10, 11, 12], [1, 2]), ([1, 2, 3, 13, 14], [1, 2, 3])):
            zones = [{'numbers': [1, 2, 3, 4], 'hits': hits, 'hit_count': len(hits)}]
            zones += [{'numbers': [20, 21, 22], 'hits': [], 'hit_count': 0} for _ in range(4)]
            periods.append({'numbers': actual, 'zones': zones})
        stats = [zone_statistics(periods, i, self.game) for i in range(5)]
        self.assertEqual(stats[0]['positions'][0]['all_hit_count'], 2)
        self.assertEqual(stats[0]['positions'][0]['hit_count'], 1)
        ranking = score_selection(periods, stats, [[1, 2, 3, 4]] + [[20, 21, 22]] * 4, 49)
        self.assertEqual(next(r['score'] for r in ranking if r['number'] == 1), 1)

    def test_threshold_boundaries_and_required_web_fields(self):
        self.assertEqual(hit_numbers([1, 2, 3, 10], [1, 2, 3, 4, 5]), [1, 2, 3])
        self.assertEqual(hit_numbers([1, 2, 3, 4, 10], [1, 2, 3, 4, 5]), [1, 2, 3, 4])
        self.assertEqual(hit_numbers([1, 2, 3, 4, 5, 10], [1, 2, 3, 4, 5]), [1, 2, 3, 4, 5])
        page = render(self.data)
        for value in ('期別', '日期（民國）', '區別', '回推選號及編號', '命中號碼', '中3碼以上', '欄位編號', '選入次數'):
            self.assertIn(value, page)
        self.assertEqual(page.count('<tr data-zone='), len(self.data['hits']))
        self.assertNotIn('原表資料涵蓋範圍', page)

    def test_csv_has_every_record_and_matches_winning_balls(self):
        csv_text = render_csv(self.data)
        self.assertNotIn('\r', csv_text)
        rows = list(csv.DictReader(io.StringIO(csv_text)))
        self.assertEqual(len(rows), len(self.data['hits']))
        for row, hit in zip(rows, self.data['hits'], strict=True):
            self.assertEqual(row['期別'], hit['draw_no'])
            self.assertEqual(int(row['命中碼數']), hit['hit_count'])
            self.assertEqual([int(n) for n in row['命中號碼'].split()], hit['hits'])


if __name__ == '__main__':
    unittest.main()
