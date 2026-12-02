from festival import same_request


def _find_receipt(db, table, key, params):
    original = db.get(table, key)
    if original is None:
        return None
    same_request(original['params'], params)
    return original['result']


def find_issue_receipt(db, order, params):
    return _find_receipt(db, 'issue_receipts', order, params)


def save_issue_receipt(db, order, params, result):
    db.add('issue_receipts', order, {'params': params, 'result': result})


def find_transfer_receipt(db, request, params):
    return _find_receipt(db, 'transfer_receipts', request, params)


def save_transfer_receipt(db, request, params, result):
    db.add('transfer_receipts', request, {'params': params, 'result': result})


def target_is_pending(db, order):
    for plan in db.all('transfer_requests'):
        if plan['params']['order'] == order and db.get('transfer_receipts', plan['params']['request']) is None:
            return True
    return False
