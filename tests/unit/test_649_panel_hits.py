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
                    slot = panel['numbers'].index(special) + 1
                    self.assertNotIn(slot, panel['hit_ids'])
        self.assertGreater(selected_special, 0)
        fragment = shared.render_fragment(self.data)
        self.assertIn('只計6個主號，特別號另列且不計命中', fragment)
        self.assertIn('只看中6碼', fragment)
        self.assertIn('特別號', fragment)
        self.assertIn('特別號（不計）', shared.render_csv(self.data))
