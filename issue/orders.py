from festival import Problem, identifier
from issue.preview import preview_order, validate_issue_request
from issue.receipts import find_issue_receipt, save_issue_receipt, target_is_pending
from program.catalog import get_screening_manifest
from rights.allocations import commit_grant, list_available_grants_for_halls


def make_credential(db, signer, params, grant, *, transfer=None):
    body = {key: params[key] for key in ('shift', 'version', 'hall', 'order')}
    body.update({
        'grant': grant['grant'],
        'source': grant['source'],
        'manifest': get_screening_manifest(db, params['version']),
        'transfer': transfer,
    })
    return signer.issue(body)


def make_relocation_credential(db, signer, params, grant):
    body = {
        'shift': params['shift'],
        'version': params['version'],
        'hall': params['hall'],
        'order': params['order'],
        'relocate_to': params['relocate_to'],
        'grant': grant['grant'],
        'source': grant['source'],
        'manifest': get_screening_manifest(db, params['version']),
        'transfer': None,
    }
    return signer.issue(body)


def store_order(db, signer, params, grant):
    params = {key: params[key] for key in ('shift', 'version', 'hall', 'order')}
    credential = make_credential(db, signer, params, grant)
    order = params['order']
    commit_grant(db, grant['grant'], params)
    db.add('orders', order, {'params': params, 'credential': credential})
    result = {'status': 'issued', 'credential': credential}
    save_issue_receipt(db, order, params, result)
    return result


def store_relocation(db, signer, params, grant):
    credential = make_relocation_credential(db, signer, params, grant)
    order = params['order']
    commit_grant(db, grant['grant'], params)
    db.add('relocations', order, {
        'order': order,
        'params': params,
        'hall': params['hall'],
        'relocate_to': params['relocate_to'],
        'grant': grant['grant'],
        'source': grant['source'],
        'credential': credential,
        'status': 'unverified',
        'receipt': None,
        'evidence': None,
    })
    result = {'status': 'issued', 'credential': credential}
    save_issue_receipt(db, order, params, result)
    return result


def _issue_relocation(db, signer, shift, version, hall, order, relocate_to):
    params = {
        'shift': shift, 'version': version, 'hall': hall,
        'order': order, 'relocate_to': relocate_to,
    }
    original = find_issue_receipt(db, order, params)
    if original is not None:
        return original
    if target_is_pending(db, order):
        raise Problem('order_pending')
    if db.get('orders', order) is not None or db.get('relocations', order) is not None:
        raise Problem('order_taken')
    validate_issue_request(db, shift, version, hall, order)
    identifier(relocate_to)
    if relocate_to == hall:
        raise Problem('same_hall', 400)
    if db.get('venues', relocate_to) is None:
        raise Problem('unknown_hall', 404)
    candidates = list_available_grants_for_halls(db, version, [hall, relocate_to])
    if not candidates:
        raise Problem('no_grant')
    return store_relocation(db, signer, params, candidates[0])


def issue_order(db, shift, version, hall, order, *, signer, relocate_to=None):
    identifier(order)
    if relocate_to is not None:
        return _issue_relocation(db, signer, shift, version, hall, order, relocate_to)
    params = {'shift': shift, 'version': version, 'hall': hall, 'order': order}
    original = find_issue_receipt(db, order, params)
    if original is not None:
        return original
    if target_is_pending(db, order):
        raise Problem('order_pending')
    if db.get('relocations', order) is not None:
        raise Problem('relocation_order_taken')
    proposal = preview_order(db, **params)
    if not proposal['candidates']:
        raise Problem('no_grant')
    return store_order(db, signer, params, proposal['candidates'][0])


def load_order(db, order):
    result = db.get('orders', identifier(order))
    if result is None:
        raise Problem('unknown_order', 404)
    return result


def list_shift_orders(db, shift):
    return [order for order in db.all('orders') if order['params']['shift'] == shift]
