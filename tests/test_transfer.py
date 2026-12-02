import unittest

from festival import Unavailable
from tests.support import Festival, assert_problem


class TransferTest(unittest.TestCase):
    def assert_no_target(self, festival, pending):
        self.assertNotIn('target', pending)
        self.assertNotIn('replacement', pending)
        assert_problem(self, 'unknown_order', festival.hall, 'west', 'lookup', order='B')
        assert_problem(self, 'invalid_credential', festival.hall, 'west', 'receive', credential=pending)
        assert_problem(self, 'invalid_credential', festival.hall, 'west', 'play', order='B', credential=pending)

    def play_transferred_orders(self, festival, result):
        target = result['target']['credential']
        self.assertEqual(target['body']['order'], 'B')
        festival.receive(target)
        west = festival.play(target)
        self.assertEqual((west['grant'], west['sequence']), ('G', 1))
        east = festival.play(result['replacement'])
        self.assertEqual((east['order'], east['grant'], east['sequence']), ('A', 'H', 1))
        return east, west

    def test_unplayed_transfer(self):
        with Festival() as festival:
            original = festival.prepare_transfer()
            result = festival.transfer()
            self.assertEqual(result['status'], 'switched')
            self.assertEqual(festival.hall('east', 'lookup', order='A')['credential'], result['replacement'])
            assert_problem(self, 'stale_credential', festival.play, original)
            east, west = self.play_transferred_orders(festival, result)
            self.assertEqual(festival.transfer(), result)
            self.assertEqual(festival.issue(), original)
            festival.call('close', shift='matinee', request='folio')
            archive = festival.call('archive', archive='folio')
            self.assertEqual([entry['plays'] for entry in archive['venues']], [[east], [west]])

    def test_played_reply_lost(self):
        with Festival() as festival:
            original = festival.prepare_transfer()
            festival.links['east'].lose_reply('play')
            with self.assertRaises(Unavailable):
                festival.play(original)
            festival.reopen()
            result = festival.transfer()
            self.assertEqual(result['status'], 'played')
            self.assert_no_target(festival, result)
            assert_problem(self, 'no_grant', festival.issue, 'B', 'west')
            receipt = festival.play(original)
            self.assertEqual(receipt, {
                'hall': 'east', 'shift': 'matinee', 'order': 'A', 'version': 'river-v1',
                'grant': 'G', 'source': 'community-rights-01', 'duration_ms': 1100, 'sequence': 1,
            })
            self.assertEqual(result['receipt'], receipt)
            self.assertEqual(festival.hall('east', 'lookup', order='A')['receipt'], receipt)
            self.assertEqual(festival.transfer(), result)
            festival.call('close', shift='matinee', request='played-folio')
            archive = festival.call('archive', archive='played-folio')
            self.assertEqual([entry['plays'] for entry in archive['venues']], [[receipt], []])

    def test_delayed_old_grant(self):
        with Festival() as festival:
            original = festival.prepare_transfer()
            link = festival.links['east']
            link.hold('play')
            with self.assertRaises(Unavailable):
                festival.play(original)
            link.lose_reply('transfer')
            pending = festival.transfer()
            self.assertEqual(pending, {'status': 'pending', 'request': 'T1'})
            self.assert_no_target(festival, pending)
            self.assertEqual(festival.call('transfer-status', request='T1'), pending)
            festival.reopen()
            local = festival.hall('east', 'transfer-status', request='T1')
            self.assertEqual(local, {'status': 'switched', 'request': 'T1', 'order': 'A', 'old_grant': 'G', 'new_grant': 'H'})
            assert_problem(self, 'different_request', festival.transfer, order='B-other')
            result = festival.transfer()
            self.assertEqual(result['status'], 'switched')
            self.assertEqual(festival.transfer(), result)
            self.assertEqual(festival.issue('B', 'west'), result['target']['credential'])
            self.assertEqual(festival.call('transfer-status', request='T1'), result)
            assert_problem(self, 'no_grant', festival.issue, 'B-other', 'west')
            festival.stop_directory()
            assert_problem(self, 'stale_credential', link.deliver)
            assert_problem(self, 'stale_credential', festival.receive, original)
            self.assertEqual(festival.hall('east', 'lookup', order='A')['status'], 'ready')
            east, west = self.play_transferred_orders(festival, result)
            self.assertEqual(festival.hall('east', 'lookup', order='A')['receipt'], east)
            festival.start_directory()
            festival.call('close', shift='matinee', request='loss-folio')
            archive = festival.call('archive', archive='loss-folio')
            self.assertEqual([venue['plays'] for venue in archive['venues']], [[east], [west]])

    def test_before_commit_and_resume(self):
        with Festival() as festival:
            original = festival.prepare_transfer()
            festival.links['east'].hold('transfer')
            pending = festival.transfer()
            self.assertEqual(pending, {'status': 'pending', 'request': 'T1'})
            self.assert_no_target(festival, pending)
            self.assertEqual(festival.hall('east', 'lookup', order='A')['credential'], original)
            assert_problem(self, 'unknown_transfer', festival.hall, 'east', 'transfer-status', request='T1')
            assert_problem(self, 'order_pending', festival.issue, 'B', 'west')
            self.assertEqual(festival.call('preview', **festival.order_params('C'))['candidates'], [])
            festival.small_cut()
            festival.register('U', ['west'], 'small-v1')
            other = festival.issue('U1', 'west', 'small-v1')
            festival.receive(other)
            self.assertEqual(festival.play(other)['grant'], 'U')
            festival.reopen()
            self.assertEqual(festival.call('transfer-status', request='T1'), pending)
            assert_problem(self, 'different_request', festival.transfer, order='B-other')
            self.assertEqual(festival.links['east'].deliver()['status'], 'switched')
            result = festival.transfer()
            self.assertEqual(result['status'], 'switched')
            self.assertEqual(festival.transfer(), result)
            assert_problem(self, 'stale_credential', festival.play, original)

    def test_play_wins_while_transfer_is_held(self):
        with Festival() as festival:
            original = festival.prepare_transfer()
            link = festival.links['east']
            link.hold('transfer')
            self.assertEqual(festival.transfer()['status'], 'pending')
            played = festival.play(original)
            self.assertEqual(link.deliver()['receipt'], played)
            self.assertEqual(festival.transfer()['receipt'], played)
            self.assertEqual(festival.issue('C')['body']['grant'], 'H')
            assert_problem(self, 'no_grant', festival.issue, 'B', 'west')
