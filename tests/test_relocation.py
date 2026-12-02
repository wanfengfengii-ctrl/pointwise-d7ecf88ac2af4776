import unittest

from festival import Unavailable
from tests.support import Festival, assert_problem


class RelocationTest(unittest.TestCase):
    def prepare(self, festival):
        festival.prepare()
        issued = festival.relocate_issue()
        self.assertEqual(issued['status'], 'issued')
        credential = issued['credential']
        self.assertEqual(credential['body']['relocate_to'], 'west')
        self.assertEqual(credential['body']['grant'], 'G')
        festival.receive(credential)
        return credential

    def test_issue_requirements(self):
        with Festival() as festival:
            festival.prepare()
            festival.small_cut('small-v1')
            assert_problem(self, 'no_grant', festival.relocate_issue, 'D', 'west', 'small-v1', 'east')
            festival.register('S', ['east', 'west'], 'small-v1')
            issued = festival.relocate_issue('D', 'east', 'small-v1')
            self.assertEqual(issued['credential']['body']['grant'], 'S')
            self.assertEqual(issued['credential']['body']['relocate_to'], 'west')
            assert_problem(self, 'unknown_hall', festival.relocate_issue, 'E', 'east', 'small-v1', 'north')
            assert_problem(self, 'same_hall', festival.relocate_issue, 'F', 'east', 'small-v1', 'east')
            # A grant that only covers one of the two halls cannot be used.
            festival.register('T', ['east'], 'small-v1')
            assert_problem(self, 'no_grant', festival.relocate_issue, 'H', 'east', 'small-v1')
            # Replaying the original parameters returns the original credential.
            self.assertEqual(festival.relocate_issue('D', 'east', 'small-v1'), issued)
            assert_problem(self, 'different_request', festival.relocate_issue, 'D', 'east', 'small-v1', 'east')
            # The relocatable grant cannot be reused by an ordinary issue.
            self.assertEqual(
                [grant['grant'] for grant in festival.call(
                    'preview', **festival.order_params('Z', 'east', 'small-v1'))['candidates']],
                ['T'],
            )

    def test_unplayed_handoff_and_play_at_other_hall(self):
        with Festival() as festival:
            credential = self.prepare(festival)
            out = festival.relocate_out('east', 'A', credential, 'west', 'outward')
            self.assertEqual(out['status'], 'released')
            self.assertEqual(out['request'], 'outward')
            self.assertEqual(festival.hall('east', 'lookup', order='A')['status'], 'released')
            assert_problem(self, 'stale_credential', festival.play, credential)
            incoming = festival.relocate_in('west', 'A', out['handoff'], 'take-west')
            west_credential = incoming['credential']
            self.assertEqual(incoming['status'], 'received')
            festival.stop_directory()
            played = festival.play(west_credential)
            self.assertEqual((played['hall'], played['order'], played['grant'], played['sequence']),
                             ('west', 'A', 'G', 1))
            self.assertEqual(played['duration_ms'], 1100)
            festival.start_directory()
            status = festival.call('relocation-status', order='A')
            self.assertEqual((status['hall'], status['relocate_to'], status['status']),
                             ('east', 'west', 'unverified'))
            direct = festival.hall('west', 'lookup', order='A')
            verified = festival.call('relocation-reconcile', order='A', evidence=direct['evidence'])
            self.assertEqual(verified['status'], 'verified')
            self.assertEqual(verified['receipt'], played)
            status = festival.call('relocation-status', order='A')
            self.assertEqual(status['status'], 'verified')
            self.assertEqual(status['receipt'], played)
            closure = festival.call('close', shift='matinee', request='folio')
            self.assertEqual(closure['handover'], [])
            archive = festival.call('archive', archive='folio')
            self.assertEqual([entry['hall'] for entry in archive['venues']], ['east', 'west'])
            self.assertEqual([entry['duration_ms'] for entry in archive['venues']], [0, 1100])
            self.assertEqual([entry['plays'] for entry in archive['venues']], [[], [played]])

    def test_reply_lost_outward_and_replay(self):
        with Festival() as festival:
            credential = self.prepare(festival)
            festival.links['east'].lose_reply('relocate-out')
            with self.assertRaises(Unavailable):
                festival.relocate_out('east', 'A', credential, 'west', 'outward')
            festival.reopen()
            replay = festival.relocate_out('east', 'A', credential, 'west', 'outward')
            self.assertEqual(replay['status'], 'released')
            handoff = replay['handoff']
            self.assertEqual(festival.hall('east', 'lookup', order='A')['handoffs'], [handoff])
            assert_problem(self, 'stale_credential', festival.relocate_out,
                           'east', 'A', credential, 'west', 'outward-2')
            assert_problem(self, 'stale_credential', festival.play, credential)
            festival.links['east'].disconnect()
            incoming = festival.relocate_in('west', 'A', handoff, 'take-west')
            played = festival.play(incoming['credential'])
            self.assertEqual(played['hall'], 'west')
            # Replaying the arrival by number and parameters returns the original answer.
            self.assertEqual(festival.relocate_in('west', 'A', handoff, 'take-west'), incoming)

    def test_return_trip_and_no_requalification(self):
        with Festival() as festival:
            credential = self.prepare(festival)
            outward = festival.relocate_out('east', 'A', credential, 'west', 'outward')
            west_in = festival.relocate_in('west', 'A', outward['handoff'], 'take-west')
            back = festival.relocate_out('west', 'A', west_in['credential'], 'east', 'return')
            self.assertEqual(back['status'], 'released')
            east_in = festival.relocate_in('east', 'A', back['handoff'], 'take-east')
            # Stale originals and re-submitted onward legs cannot restore the right to play.
            assert_problem(self, 'stale_credential', festival.play, credential)
            assert_problem(self, 'stale_credential', festival.play, west_in['credential'])
            assert_problem(self, 'stale_credential', festival.relocate_out,
                           'east', 'A', credential, 'west', 'again')
            assert_problem(self, 'leg_limit', festival.relocate_out,
                           'east', 'A', east_in['credential'], 'west', 'third')
            assert_problem(self, 'stale_credential', festival.relocate_in,
                           'west', 'A', outward['handoff'], 'take-west-2')
            played = festival.play(east_in['credential'])
            self.assertEqual((played['hall'], played['grant']), ('east', 'G'))
            festival.call('close', shift='matinee', request='folio')
            archive = festival.call('archive', archive='folio')
            self.assertEqual([entry['plays'] for entry in archive['venues']], [[played], []])

    def test_three_legs_rejected(self):
        with Festival() as festival:
            credential = self.prepare(festival)
            outward = festival.relocate_out('east', 'A', credential, 'west', 'outward')
            west_in = festival.relocate_in('west', 'A', outward['handoff'], 'take-west')
            back = festival.relocate_out('west', 'A', west_in['credential'], 'east', 'return')
            east_in = festival.relocate_in('east', 'A', back['handoff'], 'take-east')
            assert_problem(self, 'leg_limit', festival.relocate_out,
                           'east', 'A', east_in['credential'], 'west', 'third')

    def test_handoff_to_wrong_hall_rejected(self):
        with Festival() as festival:
            credential = self.prepare(festival)
            assert_problem(self, 'wrong_hall', festival.relocate_out,
                           'east', 'A', credential, 'east', 'bad')
            assert_problem(self, 'invalid_credential', festival.relocate_in,
                           'east', 'A', {'body': {}, 'signature': ''}, 'noop')

    def test_unverified_relocation_left_as_pending_then_reconciled(self):
        with Festival() as festival:
            credential = self.prepare(festival)
            outward = festival.relocate_out('east', 'A', credential, 'west', 'outward')
            west_in = festival.relocate_in('west', 'A', outward['handoff'], 'take-west')
            played = festival.play(west_in['credential'])
            festival.links['west'].disconnect()
            closed = festival.call('close', shift='matinee', request='folio')
            self.assertEqual([(item['kind'], item['item'], item['reason']) for item in closed['handover']],
                             [('order', 'A', 'evidence_unavailable')])
            archive = festival.call('archive', archive='folio')
            self.assertEqual([entry['plays'] for entry in archive['venues']], [[], []])
            pending = festival.call('continue', shift='matinee', kind='order', item='A')
            self.assertEqual(pending['status'], 'pending')
            festival.links['west'].disconnect(False)
            resolved = festival.call('continue', shift='matinee', kind='order', item='A')
            self.assertEqual(resolved['status'], 'resolved')
            self.assertEqual(resolved['result']['status'], 'verified')
            self.assertEqual(resolved['result']['receipt'], played)
            self.assertEqual(festival.call('archive', archive='folio'), archive)
            self.assertEqual(festival.call('close', shift='matinee', request='folio'), closed)

    def test_relocation_grant_is_not_reallocated(self):
        with Festival() as festival:
            credential = self.prepare(festival)
            assert_problem(self, 'no_grant', festival.issue, 'C', 'east')
            assert_problem(self, 'no_grant', festival.issue, 'C', 'west')
            assert_problem(self, 'relocation_order_taken', festival.call, 'transfer',
                           request='T9', from_order='A', shift='matinee',
                           version='river-v1', hall='west', order='B')

    def test_play_reply_lost_returns_same_receipt(self):
        with Festival() as festival:
            credential = self.prepare(festival)
            outward = festival.relocate_out('east', 'A', credential, 'west', 'outward')
            incoming = festival.relocate_in('west', 'A', outward['handoff'], 'take-west')
            festival.links['west'].lose_reply('play')
            with self.assertRaises(Unavailable):
                festival.play(incoming['credential'])
            festival.reopen()
            played = festival.play(incoming['credential'])
            self.assertEqual((played['hall'], played['sequence']), ('west', 1))
            self.assertEqual(festival.hall('west', 'lookup', order='A')['receipt'], played)

    def test_play_and_release_are_exclusive(self):
        with Festival() as festival:
            credential = self.prepare(festival)
            outward = festival.relocate_out('east', 'A', credential, 'west', 'outward')
            incoming = festival.relocate_in('west', 'A', outward['handoff'], 'take-west')
            festival.play(incoming['credential'])
            assert_problem(self, 'already_played', festival.relocate_out,
                           'west', 'A', incoming['credential'], 'east', 'return')
            assert_problem(self, 'stale_credential', festival.relocate_out,
                           'east', 'A', credential, 'west', 'retry')

    def test_every_leg_works_with_directory_and_peer_down(self):
        with Festival() as festival:
            credential = self.prepare(festival)
            outward = festival.relocate_out('east', 'A', credential, 'west', 'outward')
            festival.stop_directory()
            # Receiving hall accepts while the directory and releasing hall are down.
            festival.links['east'].disconnect()
            incoming = festival.relocate_in('west', 'A', outward['handoff'], 'take-west')
            self.assertEqual(incoming['status'], 'received')
            self.assertEqual(festival.hall('west', 'lookup', order='A')['status'], 'ready')
            festival.links['east'].disconnect(False)
            back = festival.relocate_out('west', 'A', incoming['credential'], 'east', 'return')
            festival.links['west'].disconnect()
            east_in = festival.relocate_in('east', 'A', back['handoff'], 'take-east')
            festival.start_directory()
            east_played = festival.play(east_in['credential'])
            festival.links['west'].disconnect(False)
            self.assertEqual(east_played['hall'], 'east')
            # Only the final holding hall actually played.
            self.assertEqual(festival.hall('west', 'lookup', order='A')['status'], 'released')
            status = festival.call('relocation-status', order='A')
            self.assertEqual(status['status'], 'unverified')
            verified = festival.call(
                'relocation-reconcile', order='A',
                evidence=festival.hall('east', 'lookup', order='A')['evidence'],
            )
            self.assertEqual(verified['receipt'], east_played)

    def test_reconcile_rejects_tampered_evidence(self):
        with Festival() as festival:
            credential = self.prepare(festival)
            outward = festival.relocate_out('east', 'A', credential, 'west', 'outward')
            incoming = festival.relocate_in('west', 'A', outward['handoff'], 'take-west')
            played = festival.play(incoming['credential'])
            evidence = festival.hall('west', 'lookup', order='A')['evidence']
            broken = dict(evidence, handoffs=[])
            assert_problem(self, 'evidence_conflict', festival.call,
                           'relocation-reconcile', order='A', evidence=broken)
            missing = dict(evidence)
            missing.pop('handoffs')
            assert_problem(self, 'evidence_conflict', festival.call,
                           'relocation-reconcile', order='A', evidence=missing)
            self.assertEqual(festival.call('relocation-status', order='A')['status'], 'unverified')
            verified = festival.call('relocation-reconcile', order='A', evidence=evidence)
            self.assertEqual(verified['receipt'], played)


if __name__ == '__main__':
    unittest.main()
