from festival import Problem, Unavailable
from issue.orders import list_shift_orders
from issue.relocations import (
    list_shift_relocations,
    load_relocation,
    reconcile_relocation,
)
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


def _gather_relocation(record, contact):
    """Ask both halls of a relocatable order for their known state.

    The order may sit with the first hall or the designated other hall, so the
    directory checks both. A played answer wins; otherwise a ready answer means
    the order is still unplayed; only in-transit states remain unverified.
    """
    order = record['order']
    answers = {}
    for hall in (record['hall'], record['relocate_to']):
        try:
            answer = contact(hall, 'lookup', order=order)
        except Unavailable:
            continue
        except Problem:
            continue
        status = answer.get('status') if isinstance(answer, dict) else None
        answers[hall] = answer
        if status == 'played' and isinstance(answer.get('evidence'), dict):
            return answer['evidence'], None
    if any(answer.get('status') == 'ready' for answer in answers.values()):
        return None, 'unplayed'
    return None, 'evidence_unavailable'


def inspect_relocation(db, record, contact, signer):
    evidence, reason = _gather_relocation(record, contact)
    if evidence is None:
        return None, reason
    try:
        result = reconcile_relocation(db, record['order'], evidence, signer=signer)
    except Problem as error:
        if error.code != 'evidence_conflict':
            raise
        return None, 'evidence_conflict'
    return result['receipt'], None


def reconcile_shift_plays(db, shift, contact, signer=None):
    confirmed = []
    pending = []
    for order in list_shift_orders(db, shift):
        evidence, reason = inspect_order(db, order, contact)
        if evidence is not None:
            confirmed.append(evidence)
        else:
            params = order['params']
            pending.append({'kind': 'order', 'item': params['order'], 'hall': params['hall'], 'reason': reason})
    for record in list_shift_relocations(db, shift):
        if record['status'] == 'verified':
            confirmed.append(record['receipt'])
            continue
        receipt, reason = inspect_relocation(db, record, contact, signer)
        if receipt is not None:
            confirmed.append(receipt)
        else:
            pending.append({
                'kind': 'order', 'item': record['order'],
                'hall': record['hall'], 'reason': reason,
            })
    for plan in list_pending_transfers(db, shift):
        params = plan['params']
        pending.append({
            'kind': 'transfer', 'item': params['request'], 'hall': params['hall'],
            'reason': 'transfer_pending',
        })
    return confirmed, pending


def resolve_relocation_order(db, order, contact, signer):
    record = load_relocation(db, order)
    if record['status'] == 'verified':
        return {'status': 'verified', 'order': record['order'], 'receipt': record['receipt']}, None
    evidence, reason = _gather_relocation(record, contact)
    if evidence is None:
        return None, reason
    try:
        result = reconcile_relocation(db, order, evidence, signer=signer)
    except Problem as error:
        if error.code != 'evidence_conflict':
            raise
        return None, 'evidence_conflict'
    return result, None
