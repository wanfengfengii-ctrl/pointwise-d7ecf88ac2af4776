import unittest

from tests.support import Festival, assert_problem, scenario


class ProgramTest(unittest.TestCase):
    def test_freeze_runtime(self):
        with Festival() as festival:
            festival.prepare()
            revision = festival.call('revision', version='river-v1')
            expected = {
                'duration_ms': 1100,
                'timeline': [
                    {'source': [0, 800], 'program': [0, 800]},
                    {'source': [900, 1200], 'program': [800, 1100]},
                ],
            }
            actual = {key: revision[key] for key in expected}
            self.assertEqual(actual, expected)
            credential = festival.issue()
            self.assertEqual(credential['body']['manifest']['timeline'], expected['timeline'])
            festival.receive(credential)
            played = festival.play(credential)
            self.assertEqual(played['duration_ms'], 1100)
            scenario('t1', festival.sample['draft'], expected, actual, 1100, played['duration_ms'], [
                'program/timing.py', 'program/revisions.py', 'issue/orders.py', 'screen/playback.py',
            ], '800 - 0 + 1200 - 900，两个成片区间按送审顺序相接')

    def test_submission_order_and_touching_edges(self):
        with Festival() as festival:
            festival.call('draft', draft='reverse', asset='reel', source_ms=1400, segments=[[900, 1200], [0, 800]])
            fixed = festival.call('approve', draft='reverse', version='reverse-v1')
            self.assertEqual(fixed['timeline'], [
                {'source': [900, 1200], 'program': [0, 300]},
                {'source': [0, 800], 'program': [300, 1100]},
            ])
            self.assertEqual(fixed['duration_ms'], 1100)
            festival.call('draft', draft='touch', asset='reel', source_ms=900, segments=[[800, 900], [0, 800]])
            self.assertEqual(festival.call('approve', draft='touch', version='touch-v1')['duration_ms'], 900)

    def test_immutable_revision(self):
        with Festival() as festival:
            festival.prepare()
            old = festival.call('revision', version='river-v1')
            festival.call('draft', draft='river', asset='edited-reel', source_ms=500, segments=[[0, 300]])
            newer = festival.call('approve', draft='river', version='river-v2')
            self.assertEqual(newer['duration_ms'], 300)
            self.assertEqual(newer['asset'], 'edited-reel')
            self.assertEqual(festival.call('revision', version='river-v1'), old)
            self.assertEqual(festival.issue()['body']['manifest']['duration_ms'], 1100)

    def test_grant_reference(self):
        with Festival() as festival:
            festival.prepare()
            record = festival.register('P', ['east'], source='signed-letter')
            self.assertEqual(record, {'grant': 'P', 'version': 'river-v1', 'halls': ['east'], 'source': 'signed-letter'})
            self.assertEqual(assert_problem(self, 'unknown_version', festival.register, 'M', ['east'], 'missing'), 404)
            self.assertEqual(assert_problem(self, 'empty_or_invalid_list', festival.register, 'E', []), 400)
            self.assertEqual(festival.register('M', ['east'])['grant'], 'M')
            self.assertEqual(festival.register('E', ['east'])['grant'], 'E')

    def test_reject_overlap(self):
        with Festival() as festival:
            for index, segments in enumerate(([[0, 800], [700, 850]], [[0, 800], [900, 1000], [700, 850]])):
                with self.subTest(segments=segments):
                    version = f'overlap-{index}'
                    festival.call('draft', draft='bad', asset='reel', source_ms=1400, segments=segments)
                    assert_problem(self, 'overlapping_segments', festival.call, 'approve', draft='bad', version=version)
                    self.assertEqual(assert_problem(self, 'unknown_version', festival.call, 'revision', version=version), 404)

    def test_reject_invalid_segment_bounds(self):
        with Festival() as festival:
            cuts = [([], 'empty_or_invalid_cut'), ([[0]], 'invalid_segment'),
                    ([[0, 1.5]], 'invalid_segment_bounds'), ([[False, 1]], 'invalid_segment_bounds'),
                    ([[-1, 40]], 'invalid_segment_bounds'), ([[20, 20]], 'invalid_segment_bounds'),
                    ([[0, 1401]], 'invalid_segment_bounds')]
            for index, (segments, error) in enumerate(cuts):
                with self.subTest(segments=segments):
                    version = f'invalid-{index}'
                    festival.call('draft', draft='bad', asset='reel', source_ms=1400, segments=segments)
                    self.assertEqual(assert_problem(self, error, festival.call, 'approve', draft='bad', version=version), 400)
                    assert_problem(self, 'unknown_version', festival.call, 'revision', version=version)
