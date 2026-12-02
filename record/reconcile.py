from festival import Problem, Unavailable
from issue.orders import list_shift_orders
from issue.transfers import list_pending_transfers
from rights.reconciliation import reconcile_grant_use


def inspect_order(db, order, contact):
    params = order['params']
    try:
        evidence = contact(params['hall'], 'lookup', order=params['order'])
    except Unavailable:
        return None, 'evidence_unavailable'
    except Problem as error:
        if error.status == 404:
            return None, 'unreceived'
        return None, 'evidence_unavailable'
    status = evidence.get('status')
    if status == 'ready':
        return None, 'unplayed'
    if status != 'played':
        return None, 'evidence_unavailable'
    try:
        return reconcile_grant_use(db, order, evidence.get('receipt')), None
    except Problem as error:
        if error.code != 'evidence_conflict':
            raise
        return None, 'evidence_conflict'


def reconcile_shift_plays(db, shift, contact):
    confirmed = []
    pending = []
    for order in list_shift_orders(db, shift):
        evidence, reason = inspect_order(db, order, contact)
        if evidence is not None:
            confirmed.append(evidence)
        else:
            params = order['params']
            pending.append({'kind': 'order', 'item': params['order'], 'hall': params['hall'], 'reason': reason})
    for plan in list_pending_transfers(db, shift):
        params = plan['params']
        pending.append({
            'kind': 'transfer', 'item': params['request'], 'hall': params['hall'],
            'reason': 'transfer_pending',
        })
    return confirmed, pending
