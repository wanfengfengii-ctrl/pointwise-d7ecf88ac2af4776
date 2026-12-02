from festival import Problem, identifier, same_request
from screen.receipts import load_play_receipt


def accept_initial_eligibility(db, hall, credential):
    body = credential['body']
    order = body['order']
    existing = load_eligibility(db, hall, order)
    if existing is not None:
        if existing['credential'] != credential:
            raise Problem('stale_credential')
    else:
        if body['transfer'] is not None:
            raise Problem('replacement_requires_transfer')
        db.add('eligibilities', (hall, order), {'credential': credential})
    return {'status': 'received', 'hall': hall, 'order': order}


def load_eligibility(db, hall, order):
    return db.get('eligibilities', (identifier(hall), identifier(order)))


def check_first_play(db, hall, order, credential):
    current = load_eligibility(db, hall, order)
    if current is None:
        raise Problem('order_not_received', 404)
    if current['credential'] != credential:
        raise Problem('stale_credential')
    body = credential['body']
    if db.get('consumptions', body['grant']) is not None:
        raise Problem('grant_already_used')
    return body


def consume_eligibility(db, body, sequence):
    db.add('consumptions', body['grant'], {'order': body['order'], 'sequence': sequence})


def read_transfer_outcome(db, hall, request):
    state = db.get('hall_transfers', (hall, identifier(request)))
    if state is None:
        raise Problem('unknown_transfer', 404)
    return state['outcome'] or {'status': 'pending', 'request': request}


def _transfer_identity(signer, hall, request, old, replacement):
    before = signer.read(old)
    after = signer.read(replacement)
    identity_fields = ('order', 'hall', 'shift', 'version', 'manifest')
    if (before['hall'] != hall or after['transfer'] != request or before['grant'] == after['grant']
            or any(before[field] != after[field] for field in identity_fields)):
        raise Problem('invalid_replacement')
    return {
        'request': request, 'order': before['order'],
        'old_grant': before['grant'], 'new_grant': after['grant'],
    }


def handle_transfer(db, hall, request, old, replacement, *, signer):
    identifier(request)
    identity = _transfer_identity(signer, hall, request, old, replacement)
    key = (hall, request)
    params = {'old': old, 'replacement': replacement}
    state = db.get('hall_transfers', key)
    if state is not None:
        same_request(state['params'], params)
        if state['outcome'] is not None:
            return read_transfer_outcome(db, hall, request)
    else:
        db.add('hall_transfers', key, {'params': params, 'outcome': None})

    order = identity['order']
    current = load_eligibility(db, hall, order)
    if current is None:
        return read_transfer_outcome(db, hall, request)
    if current['credential'] != old:
        raise Problem('stale_credential')

    played = load_play_receipt(db, hall, order)
    if played is not None:
        outcome = dict(identity, status='played', receipt=played)
    else:
        db.put('eligibilities', (hall, order), {'credential': replacement})
        outcome = dict(identity, status='switched')
    db.put('hall_transfers', key, {'params': params, 'outcome': outcome})
    return outcome
