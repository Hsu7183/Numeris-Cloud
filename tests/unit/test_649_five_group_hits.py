"""Run the shared replay checks for 6/49, including exclusion of special balls."""
from tests.unit import test_539_five_group_hits as shared


class LottoFiveGroupHitsTest(shared.FiveGroupHitsTest):
    game = '649'

    def test_special_ball_is_never_counted_as_a_main_hit(self):
        for period in self.data['periods']:
            special = period['special_numbers'][0]
            self.assertNotIn(special, period['numbers'])
            for zone in period['zones']:
                self.assertNotIn(special, zone['hits'])
        page = shared.render(self.data)
        self.assertIn('特別號另列且不計命中', page)
        self.assertIn('只看中6碼', page)
