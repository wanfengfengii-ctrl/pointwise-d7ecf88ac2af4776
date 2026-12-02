import unittest

from tests.support import Festival, assert_problem, scenario


class ShiftTest(unittest.TestCase):
    def test_open_venues(self):
        with Festival() as festival:
            self.assertEqual(assert_problem(
                self, 'unknown_hall', festival.call, 'open', shift='late', venues=['east', 'unknown'],
            ), 404)
            assert_problem(self, 'unknown_shift', festival.call, 'shift', shift='late')
            active = festival.call('open', shift='late', venues=['east'])
            self.assertEqual(active, {'shift': 'late', 'status': 'open', 'venues': ['east']})
            self.assertEqual(festival.call('open', shift='late', venues=['east']), active)
            festival.prepare()
            params = dict(festival.order_params('W', 'west'), shift='late')
            assert_problem(self, 'hall_not_enabled', festival.call, 'preview', **params)
            assert_problem(self, 'hall_not_enabled', festival.call, 'issue', **params)

    def test_reseed_preserves_edits(self):
        with Festival() as festival:
            festival.call('open', shift='matinee', venues=['east', 'west'])
            updated = festival.call('set-venues', shift='matinee', venues=['east'])
            festival.call('draft', draft='river', asset='local-edit', source_ms=500, segments=[[0, 300]])
            fixed = festival.call('approve', draft='river', version='river-v1')
            before = festival.call('preview', **festival.order_params())
            self.assertEqual(before['candidates'], [])
            first = festival.prepare()
            self.assertEqual(first['shift'], updated)
            self.assertEqual(festival.call('revision', version='river-v1'), fixed)
            festival.reopen()
            self.assertEqual(festival.prepare(), first)
            available = festival.call('preview', **festival.order_params())['candidates']
            self.assertEqual([grant['grant'] for grant in available], ['G'])
            next_fixed = festival.call('approve', draft='river', version='river-v2')
            self.assertEqual((next_fixed['asset'], next_fixed['duration_ms']), ('local-edit', 300))
            order = festival.issue()
            self.assertEqual(order['body']['manifest']['asset'], 'local-edit')

    def test_close_and_read_back(self):
        with Festival() as festival:
            festival.prepare_transfer()
            festival.register('W', ['west'])
            one = festival.issue('W1', 'west')
            festival.receive(one)
            played = festival.play(one)
            festival.links['east'].hold('transfer')
            self.assertEqual(festival.transfer()['status'], 'pending')
            closed = festival.call('close', shift='matinee', request='night')
            self.assertEqual([(item['item'], item['reason']) for item in closed['handover']], [
                ('A', 'unplayed'), ('T1', 'transfer_pending'),
            ])
            archive = festival.call('archive', archive='night')
            self.assertEqual(archive['venues'], [
                {'hall': 'east', 'plays': [], 'duration_ms': 0},
                {'hall': 'west', 'plays': [played], 'duration_ms': 1100},
            ])
            festival.reopen()
            self.assertEqual(festival.call('close', shift='matinee', request='night'), closed)
            self.assertEqual(festival.call('archive', archive='night'), archive)
            self.assertEqual(assert_problem(self, 'unknown_archive', festival.call, 'archive', archive='missing'), 404)
            assert_problem(self, 'shift_closed', festival.issue, 'NEW')
            festival.links['east'].deliver()
            result = festival.call('continue', shift='matinee', kind='transfer', item='T1')
            self.assertEqual((result['status'], result['result']['status']), ('resolved', 'switched'))
            handover = festival.call('handover', shift='matinee')['items']
            self.assertEqual({item['item']: item['status'] for item in handover}, {'A': 'pending', 'B': 'pending', 'T1': 'resolved'})
            self.assertEqual(festival.call('archive', archive='night'), archive)

    def test_venue_totals_from_actual_plays(self):
        with Festival() as festival:
            festival.prepare()
            festival.small_cut()
            festival.register('P', ['east'], 'small-v1', 'permission-P')
            festival.register('Q', ['west'], 'small-v1', 'permission-Q')
            for order, hall, version in [('Z1', 'east', 'river-v1'), ('A2', 'east', 'small-v1'), ('B1', 'west', 'small-v1')]:
                credential = festival.issue(order, hall, version)
                festival.receive(credential)
                festival.play(credential)
            closure = festival.call('close', shift='matinee', request='totals')
            self.assertEqual(closure['handover'], [])
            archive = festival.call('archive', archive='totals')
            expected = [
                {'hall': 'east', 'duration_ms': 1400, 'plays': [
                    ['Z1', 'river-v1', 'G', 'community-rights-01', 1, 1100],
                    ['A2', 'small-v1', 'P', 'permission-P', 2, 300],
                ]},
                {'hall': 'west', 'duration_ms': 300, 'plays': [
                    ['B1', 'small-v1', 'Q', 'permission-Q', 1, 300],
                ]},
            ]
            fields = ('order', 'version', 'grant', 'source', 'sequence', 'duration_ms')
            actual = [
                {'hall': group['hall'], 'duration_ms': group['duration_ms'],
                 'plays': [[play[key] for key in fields] for play in group['plays']]}
                for group in archive['venues']
            ]
            self.assertEqual(actual, expected)
            festival.reopen()
            persisted = festival.call('archive', archive='totals')
            self.assertEqual(persisted, archive)
            scenario('t8.venue_totals', {'east': [1100, 300], 'west': [300]}, expected, actual,
                     [1400, 300], [group['duration_ms'] for group in persisted['venues']], [
                         'record/reconcile.py', 'record/chronology.py', 'record/seal.py', 'record/retrieval.py',
                     ], '按独立的首播顺序列项，甲 1100 + 300，乙 300')

    def test_late_fact_leaves_sealed_archive_unchanged(self):
        with Festival() as festival:
            festival.prepare()
            a = festival.issue()
            festival.receive(a)
            east = festival.play(a)
            festival.register('W', ['west'])
            b = festival.issue('B', 'west')
            festival.receive(b)
            west = festival.play(b)
            festival.links['west'].disconnect()
            closed = festival.call('close', shift='matinee', request='night')
            self.assertEqual(closed['handover'], [
                {'kind': 'order', 'item': 'B', 'hall': 'west', 'reason': 'evidence_unavailable'},
            ])
            old = festival.call('archive', archive='night')
            self.assertEqual([entry['plays'] for entry in old['venues']], [[east], []])
            pending = festival.call('continue', shift='matinee', kind='order', item='B')
            self.assertEqual(pending['status'], 'pending')
            festival.links['west'].disconnect(False)
            resolved = festival.call('continue', shift='matinee', kind='order', item='B')
            self.assertEqual((resolved['status'], resolved['result']), ('resolved', west))
            festival.reopen()
            self.assertEqual(festival.call('continue', shift='matinee', kind='order', item='B'), resolved)
            self.assertEqual(festival.call('archive', archive='night'), old)
            self.assertEqual(festival.call('close', shift='matinee', request='night'), closed)
