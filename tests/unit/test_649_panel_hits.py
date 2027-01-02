"""Run the common replay checks for 6/49 and verify special-ball exclusion."""
from tests.unit import test_539_panel_hits as shared


class LottoPanelHitsTest(shared.PanelHitsTest):
    game = '649'

    def test_special_ball_is_displayed_and_never_counted(self):
        selected_special = 0
        for period in self.data['periods']:
            special = period['special_numbers'][0]
            self.assertNotIn(special, period['numbers'])
            for panel in period['panels']:
                self.assertNotIn(special, panel['hits'])
                if special in panel['numbers']:
                    selected_special += 1
                    original_id = next(r['id'] for r in panel['numbered_selection'] if r['number'] == special)
                    self.assertNotIn(original_id, panel['hit_ids'])
        self.assertGreater(selected_special, 0)
        fragment = shared.render_fragment(self.data)
        self.assertIn('只計6個主號，特別號另列且不計命中', fragment)
        self.assertIn('只看中6碼', fragment)
        self.assertIn('特別號', fragment)
        self.assertIn('特別號（不計）', shared.render_csv(self.data))

    def test_january_1_lower_preserves_top_14_original_watermarks(self):
        prior = [r for r in self.history if r['draw_date'] <= '2027-01-01'][-326:]
        _, orders = shared.panel_orders(prior, game='649')
        expected_ids = [29,45,20,32,41,49,33,36,38,46,9,31,1,6]
        expected_counts = [49,46,45,45,45,45,44,44,44,44,43,43,42,42]
        self.assertEqual([r['rank'] for r in orders['6-down'][:14]], expected_ids)
        self.assertEqual([r['frequency'] for r in orders['6-down'][:14]], expected_counts)
        self.assertEqual([r['number'] for r in orders['6-down'][:14]],
                         [orders['6-up'][i-1]['number'] for i in expected_ids])
