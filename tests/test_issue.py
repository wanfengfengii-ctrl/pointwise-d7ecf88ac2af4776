import unittest

from tests.support import Festival, assert_problem


class IssueTest(unittest.TestCase):
    def test_hall_eligibility(self):
        with Festival() as festival:
            festival.prepare()
            cut = festival.small_cut()
            festival.register('P', ['east'], cut['version'])
            west = festival.order_params('W', 'west', cut['version'])
            self.assertEqual(festival.call('preview', **west)['candidates'], [])
            assert_problem(self, 'no_grant', festival.call, 'issue', **west)
            east = festival.order_params('E', 'east', cut['version'])
            self.assertEqual([item['grant'] for item in festival.call('preview', **east)['candidates']], ['P'])
            self.assertEqual(festival.call('issue', **east)['credential']['body']['grant'], 'P')

    def test_preview_purity(self):
        with Festival() as festival:
            festival.prepare()
            festival.register('Z', ['west'])
            festival.register('B0', ['west'])
            festival.register('A0', ['east'])
            east = festival.issue()
            self.assertEqual(east['body']['grant'], 'A0')
            west = festival.order_params('W', 'west')
            first = festival.call('preview', **west)
            self.assertEqual([item['grant'] for item in first['candidates']], ['B0', 'G', 'Z'])
            self.assertEqual(festival.call('preview', **west), first)
            self.assertEqual(festival.call('issue', **west)['credential']['body']['grant'], 'B0')
            alternative = festival.order_params('W2', 'west')
            self.assertEqual([item['grant'] for item in festival.call('preview', **alternative)['candidates']], ['G', 'Z'])
            festival.register('E0', ['east'])
            east_candidates = festival.call('preview', **festival.order_params('E2'))['candidates']
            self.assertEqual([item['grant'] for item in east_candidates], ['E0', 'G'])

    def test_issue_replay(self):
        with Festival() as festival:
            festival.prepare()
            params = festival.order_params()
            original = festival.call('issue', **params)
            festival.register('W', ['west'])
            festival.reopen()
            self.assertEqual(festival.call('issue', **params), original)
            assert_problem(self, 'different_request', festival.call, 'issue', **dict(params, hall='west'))
            self.assertEqual(festival.issue('W1', 'west')['body']['grant'], 'W')
