from festival import Problem, identifier
from issue.preview import preview_order
from issue.receipts import find_issue_receipt, save_issue_receipt, target_is_pending
from program.catalog import get_screening_manifest
from rights.allocations import commit_grant


def make_credential(db, signer, params, grant, *, transfer=None):
    body = {
        **params,
        'grant': grant['grant'],
        'source': grant['source'],
        'manifest': get_screening_manifest(db, params['version']),
        'transfer': transfer,
    }
    return signer.issue(body)


def store_order(db, signer, params, grant):
    credential = make_credential(db, signer, params, grant)
    order = params['order']
    commit_grant(db, grant['grant'], params)
    db.add('orders', order, {'params': params, 'credential': credential})
    result = {'status': 'issued', 'credential': credential}
    save_issue_receipt(db, order, params, result)
    return result


def issue_order(db, shift, version, hall, order, *, signer):
    identifier(order)
    params = {'shift': shift, 'version': version, 'hall': hall, 'order': order}
    original = find_issue_receipt(db, order, params)
    if original is not None:
        return original
    if target_is_pending(db, order):
        raise Problem('order_pending')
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
