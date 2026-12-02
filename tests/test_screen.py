import unittest

from tests.support import Festival, assert_problem


class ScreenTest(unittest.TestCase):
    def test_offline_play_reopen(self):
        with Festival() as festival:
            festival.prepare()
            a = festival.issue()
            self.assertEqual(festival.receive(a), {'status': 'received', 'hall': 'east', 'order': 'A'})
            self.assertEqual(festival.hall('east', 'lookup', order='A')['status'], 'ready')
            festival.stop_directory()
            played = festival.play(a)
            self.assertEqual((played['order'], played['grant'], played['sequence']), ('A', 'G', 1))
            self.assertEqual(played['duration_ms'], 1100)
            festival.reopen()
            self.assertEqual(festival.hall('east', 'lookup', order='A'), {'status': 'played', 'receipt': played})
            self.assertEqual(festival.play(a), played)

    def test_receive_wrong_venue(self):
        with Festival() as festival:
            festival.prepare()
            a = festival.issue()
            assert_problem(self, 'wrong_hall', festival.hall, 'west', 'receive', credential=a)
            self.assertEqual(assert_problem(self, 'unknown_order', festival.hall, 'west', 'lookup', order='A'), 404)
            assert_problem(self, 'wrong_order_credential', festival.hall, 'west', 'play', order='A', credential=a)
            changed = dict(a, body=dict(a['body'], grant='X'))
            assert_problem(self, 'invalid_credential', festival.receive, changed)
            self.assertEqual(festival.receive(a)['order'], 'A')

    def test_receipt_after_later_play(self):
        with Festival() as festival:
            festival.prepare()
            originals = []
            for order in ('A', 'C'):
                if order == 'C':
                    festival.register('J', ['east'])
                issued = festival.issue(order)
                festival.receive(issued)
                originals.append((issued, festival.play(issued)))
            self.assertEqual([(item['grant'], item['sequence']) for _, item in originals], [('G', 1), ('J', 2)])
            festival.reopen()
            for credential, item in originals:
                self.assertEqual(festival.hall('east', 'lookup', order=item['order'])['receipt'], item)
                self.assertEqual(festival.play(credential), item)
            self.assertEqual(assert_problem(self, 'unknown_order', festival.hall, 'east', 'lookup', order='missing'), 404)
