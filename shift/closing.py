from festival import Problem, identifier
from issue.orders import load_order
from issue.relocations import find_relocation
from issue.transfers import request_transfer
from record.reconcile import inspect_order, reconcile_shift_plays, resolve_relocation_order
from record.seal import find_close_receipt, seal_archive
from shift.handover import load_pending_item, resolve_pending_item, save_pending_items
from shift.venues import list_shift_venues


def close_shift(db, shift, request, *, contact, signer):
    identifier(shift)
    original = find_close_receipt(db, shift, request)
    if original is not None:
        return original
    state = db.get('shifts', shift)
    if state is None:
        raise Problem('unknown_shift', 404)
    if state['status'] != 'open':
        raise Problem('shift_closed')
    venues = db.get('shift_served_venues', shift) or list_shift_venues(db, shift)
    plays, pending = reconcile_shift_plays(db, shift, contact, signer)
    result = seal_archive(db, shift, request, venues, plays, pending)
    save_pending_items(db, shift, pending)
    db.put('shifts', shift, dict(state, status='closed'))
    return result


def _continue_order(db, shift, item, contact, signer):
    with db.transaction():
        entry = load_pending_item(db, shift, 'order', item)
        if entry['status'] == 'resolved':
            return entry
        if find_relocation(db, item) is not None:
            if db.get('relocations', item)['params']['shift'] != shift:
                raise Problem('evidence_conflict')
            evidence, reason = resolve_relocation_order(db, item, contact, signer)
            if evidence is None:
                return dict(entry, reason=reason)
            return resolve_pending_item(db, shift, 'order', item, evidence)
        order = load_order(db, item)
        if order['params']['shift'] != shift:
            raise Problem('evidence_conflict')
        evidence, reason = inspect_order(db, order, contact)
        if evidence is None:
            return dict(entry, reason=reason)
        return resolve_pending_item(db, shift, 'order', item, evidence)


def continue_handover(db, shift, kind, item, *, signer, contact):
    if kind == 'order':
        return _continue_order(db, shift, item, contact, signer)
    if kind != 'transfer':
        raise Problem('invalid_handover_kind', 400)
    with db.transaction(write=False):
        entry = load_pending_item(db, shift, 'transfer', item)
        if entry['status'] == 'resolved':
            return entry
        plan = db.get('transfer_requests', item)
        if plan is None or plan['params']['shift'] != shift:
            raise Problem('evidence_conflict')
    outcome = request_transfer(db, **plan['params'], signer=signer, contact=contact)
    with db.transaction():
        latest = load_pending_item(db, shift, 'transfer', item)
        if outcome['status'] == 'pending':
            return latest
        if outcome['status'] == 'switched':
            target = plan['target']
            save_pending_items(db, shift, [{
                'kind': 'order', 'item': target['order'], 'hall': target['hall'],
                'reason': 'awaiting_play_evidence',
            }])
        return resolve_pending_item(db, shift, 'transfer', item, outcome)
