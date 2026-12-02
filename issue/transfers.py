from festival import Problem, Unavailable, identifier, same_request
from issue.orders import load_order, make_credential, store_order
from issue.preview import validate_issue_request
from issue.receipts import find_transfer_receipt, save_transfer_receipt, target_is_pending
from rights.allocations import (
    commit_grant,
    confirm_held_grant,
    list_available_grants,
    load_commitment,
    release_commitment,
)
from rights.eligibility import hall_accepts_grant
from rights.grants import load_grant
from rights.reconciliation import reconcile_grant_use


def _pending(request):
    return {'status': 'pending', 'request': request}


def load_transfer(db, request):
    plan = db.get('transfer_requests', identifier(request))
    if plan is None:
        raise Problem('unknown_transfer', 404)
    return find_transfer_receipt(db, request, plan['params']) or _pending(request)


def list_pending_transfers(db, shift):
    return [
        plan for plan in db.all('transfer_requests')
        if plan['params']['shift'] == shift
        and db.get('transfer_receipts', plan['params']['request']) is None
    ]


def _played_result(request, receipt):
    return {'status': 'played', 'request': request, 'receipt': receipt}


def _reserve(db, signer, params):
    request = params['request']
    previous = db.get('transfer_requests', request)
    if previous is not None:
        same_request(previous['params'], params)
        return previous

    target = {key: params[key] for key in ('shift', 'version', 'hall', 'order')}
    validate_issue_request(db, **target)
    if (db.get('orders', target['order']) is not None
            or db.get('relocations', target['order']) is not None
            or target_is_pending(db, target['order'])):
        raise Problem('target_order_taken')
    if db.get('relocations', params['from_order']) is not None:
        raise Problem('relocation_order_taken')
    source = load_order(db, params['from_order'])
    old = source['credential']
    old_body = old['body']
    if (old_body['shift'] != target['shift'] or old_body['version'] != target['version']
            or old_body['hall'] == target['hall']):
        raise Problem('incompatible_transfer')
    if any(plan['params']['from_order'] == params['from_order']
           for plan in list_pending_transfers(db, target['shift'])):
        raise Problem('source_order_pending')

    grant = load_grant(db, old_body['grant'])
    current = load_commitment(db, grant['grant'])
    if current is None or current['order'] != params['from_order']:
        raise Problem('commitment_changed')
    if not hall_accepts_grant(grant, target['version'], target['hall']):
        raise Problem('ineligible_grant')

    plan = {'params': params, 'target': target, 'old': old, 'replacement': None}
    if current['state'] == 'consumed':
        db.add('transfer_requests', request, plan)
        save_transfer_receipt(db, request, params, _played_result(request, current['play']))
        return plan
    if current['state'] != 'committed':
        raise Problem('commitment_changed')

    candidates = list_available_grants(db, old_body['version'], old_body['hall'])
    if not candidates:
        raise Problem('no_replacement')
    replacement = candidates[0]
    plan['replacement'] = make_credential(db, signer, source['params'], replacement, transfer=request)
    commit_grant(db, replacement['grant'], source['params'], held_by=request)
    db.add('transfer_requests', request, plan)
    return plan


def _matches_outcome(plan, outcome):
    old = plan['old']['body']
    new = plan['replacement']['body']
    identity = {
        'request': plan['params']['request'],
        'order': old['order'],
        'old_grant': old['grant'],
        'new_grant': new['grant'],
    }
    return all(outcome.get(key) == value for key, value in identity.items())


def _finish(db, signer, plan, outcome):
    params = plan['params']
    request = params['request']
    existing = find_transfer_receipt(db, request, params)
    if existing is not None:
        return existing
    if not _matches_outcome(plan, outcome):
        return _pending(request)

    old_grant = plan['old']['body']['grant']
    new_grant = plan['replacement']['body']['grant']
    order = params['from_order']
    source = load_order(db, order)
    if outcome.get('status') == 'played':
        receipt = outcome.get('receipt')
        if not isinstance(receipt, dict) or receipt.get('grant') != old_grant:
            return _pending(request)
        try:
            played = reconcile_grant_use(db, source, receipt)
        except Problem as error:
            if error.code != 'evidence_conflict':
                raise
            return _pending(request)
        release_commitment(db, new_grant, order, held_by=request)
        result = _played_result(request, played)
    elif outcome.get('status') == 'switched':
        confirm_held_grant(db, new_grant, order, request)
        release_commitment(db, old_grant, order)
        grant = load_grant(db, old_grant)
        target = store_order(db, signer, plan['target'], grant)
        db.put('orders', order, dict(source, credential=plan['replacement']))
        result = {
            'status': 'switched', 'request': request,
            'replacement': plan['replacement'], 'target': target,
        }
    else:
        return _pending(request)
    save_transfer_receipt(db, request, params, result)
    return result


def request_transfer(db, request, from_order, shift, version, hall, order, *, signer, contact):
    params = {
        'request': identifier(request), 'from_order': identifier(from_order),
        'shift': identifier(shift), 'version': identifier(version),
        'hall': identifier(hall), 'order': identifier(order),
    }
    with db.transaction():
        plan = _reserve(db, signer, params)
        existing = find_transfer_receipt(db, request, params)
        if existing is not None:
            return existing
    try:
        outcome = contact(
            plan['old']['body']['hall'], 'transfer', request=request,
            old=plan['old'], replacement=plan['replacement'],
        )
    except (Unavailable, Problem):
        with db.transaction(write=False):
            return load_transfer(db, request)
    with db.transaction():
        return _finish(db, signer, plan, outcome)
