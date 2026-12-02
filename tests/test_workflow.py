import json
import unittest

from tests.support import Festival, scenario


def run_day():
    with Festival() as festival:
        opening = festival.prepare()
        revision = festival.call('revision', version=opening['version'])
        preview = festival.call('preview', **festival.order_params())
        first = festival.issue()
        festival.receive(first)
        festival.call('grant', **festival.sample['replacement'])
        transfer = festival.transfer()
        replacement = festival.hall('east', 'lookup', order='A')['credential']
        target = transfer['target']['credential']
        festival.receive(target)
        festival.stop_directory()
        east = festival.play(replacement)
        west = festival.play(target)
        festival.start_directory()
        closure = festival.call('close', shift='matinee', request='matinee-folio')
        festival.reopen()
        archive = festival.call('archive', archive=closure['archive'])
        return {
            'opening': opening, 'revision': revision, 'preview': preview,
            'transfer_status': transfer['status'], 'played': [east, west],
            'closure': closure, 'archive': archive,
        }


def check_day(case):
    day = run_day()
    case.assertEqual(day['opening']['shift']['venues'], ['east', 'west'])
    case.assertEqual(day['revision']['duration_ms'], 1100)
    case.assertEqual([grant['grant'] for grant in day['preview']['candidates']], ['G'])
    case.assertEqual(day['transfer_status'], 'switched')
    expected = [['A', 'H', 1], ['B', 'G', 1]]
    actual = [[receipt['order'], receipt['grant'], receipt['sequence']] for receipt in day['played']]
    case.assertEqual(actual, expected)
    case.assertEqual(day['closure']['handover'], [])
    case.assertEqual(day['archive']['archive'], 'matinee-folio')
    case.assertEqual([group['plays'] for group in day['archive']['venues']], [[day['played'][0]], [day['played'][1]]])
    totals = [group['duration_ms'] for group in day['archive']['venues']]
    case.assertEqual(totals, [1100, 1100])
    scenario('t5', {'issued': 'A/G', 'incoming': 'H/east', 'target': 'B/west'}, expected, actual,
             [1100, 1100], totals, [
                 'issue/transfers.py', 'screen/eligibility.py', 'screen/playback.py',
                 'record/reconcile.py', 'record/chronology.py',
             ], 'H 仅适用于甲厅。两厅分别用 H 和 G，且各放映 800 + 300 毫秒')
    return day


class WorkflowTest(unittest.TestCase):
    def test_day_from_draft_through_offline_play_to_archive(self):
        check_day(self)


if __name__ == '__main__':
    result = check_day(unittest.TestCase())
    print(json.dumps(result['archive'], indent=2, ensure_ascii=False, sort_keys=True))
