from festival import Problem, identifier, same_request

LEG_LIMIT = 2


def load_relocation(db, hall, order):
    return db.get('relocations', (identifier(hall), identifier(order)))


def receive_initial(db, hall, credential):
    body = credential['body']
    order = identifier(body['order'])
    if body.get('transfer') is not None:
        raise Problem('replacement_requires_transfer')
    relocate_to = identifier(body.get('relocate_to'))
    if relocate_to == hall:
        raise Problem('same_hall', 400)
    existing = load_relocation(db, hall, order)
    if existing is not None:
        if existing['credential'] != credential or existing['status'] != 'ready':
            raise Problem('stale_credential')
        return {'status': 'received', 'hall': hall, 'order': order}
    db.add('relocations', (hall, order), {
        'hall': hall, 'order': order, 'initial': credential,
        'credential': credential, 'relocate_to': relocate_to,
        'status': 'ready', 'handoffs': [], 'chain': [], 'receipt': None,
    })
    return {'status': 'received', 'hall': hall, 'order': order}


def _first_hall(record):
    return record['initial']['body']['hall']


def _next_hall(record):
    first = _first_hall(record)
    return record['relocate_to'] if record['hall'] == first else first


def _request_receipt(db, hall, request, kind, params):
    key = (hall, request)
    entry = db.get('relocation_requests', key)
    if entry is None:
        return None
    if entry['kind'] != kind:
        raise Problem('different_request')
    same_request(entry['params'], params)
    return entry['result']


def _save_request_receipt(db, hall, request, kind, params, result):
    db.add('relocation_requests', (hall, request), {
        'kind': kind, 'params': params, 'result': result,
    })


def relocate_out(db, hall, order, credential, to, request, *, signer):
    identifier(request)
    identifier(order)
    identifier(to)
    params = {'order': order, 'credential': credential, 'to': to}
    replay = _request_receipt(db, hall, request, 'out', params)
    if replay is not None:
        return replay
    record = load_relocation(db, hall, order)
    if record is None:
        raise Problem('unknown_order', 404)
    if record['status'] == 'played':
        raise Problem('already_played')
    if record['status'] != 'ready' or record['credential'] != credential:
        raise Problem('stale_credential')
    if to == hall:
        raise Problem('wrong_hall')
    if to != _next_hall(record):
        raise Problem('wrong_hall')
    leg = len(record['chain']) + 1
    if leg > LEG_LIMIT:
        raise Problem('leg_limit')
    body = {
        'request': request, 'order': order,
        'shift': record['initial']['body']['shift'],
        'version': record['initial']['body']['version'],
        'grant': record['initial']['body']['grant'],
        'source': record['initial']['body']['source'],
        'manifest': record['initial']['body']['manifest'],
        'relocate_to': record['relocate_to'],
        'from': hall, 'to': to, 'leg': leg,
        'initial': record['initial'], 'prior': list(record['chain']),
    }
    handoff = signer.issue(body)
    result = {'status': 'released', 'request': request, 'handoff': handoff}
    db.put('relocations', (hall, order), dict(
        record, status='released',
        handoffs=record['handoffs'] + [{'request': request, 'to': to, 'handoff': handoff}],
    ))
    _save_request_receipt(db, hall, request, 'out', params, result)
    return result


def _validate_chain(body):
    initial = body['initial']
    start = initial['body']['hall']
    relocate_to = body['relocate_to']
    prior = body['prior']
    terminal = start
    for index, item in enumerate(prior, 1):
        item_body = item.get('body') if isinstance(item, dict) else None
        if (not isinstance(item_body, dict)
                or item_body.get('initial') != initial
                or item_body.get('relocate_to') != relocate_to
                or item_body.get('order') != body['order']
                or item_body.get('leg') != index
                or item_body.get('prior') != prior[:index - 1]):
            raise Problem('stale_credential')
        expected_to = relocate_to if terminal == start else start
        if item_body.get('from') != terminal or item_body.get('to') != expected_to:
            raise Problem('stale_credential')
        terminal = expected_to
    return terminal


def _check_incoming(record, hall, handoff_body):
    terminal = _validate_chain(handoff_body)
    if terminal != handoff_body.get('from'):
        raise Problem('stale_credential')
    if handoff_body['to'] != hall or handoff_body['from'] == hall:
        raise Problem('wrong_hall')
    leg = handoff_body['leg']
    if type(leg) is not int or not 1 <= leg <= LEG_LIMIT:
        raise Problem('wrong_hall')
    if leg != len(handoff_body['prior']) + 1:
        raise Problem('stale_credential')
    initial_body = handoff_body['initial']['body']
    first = initial_body['hall']
    if handoff_body['relocate_to'] != initial_body['relocate_to']:
        raise Problem('stale_credential')
    if record is None:
        if leg != 1:
            raise Problem('stale_credential')
        if handoff_body['from'] != first or initial_body['relocate_to'] != hall:
            raise Problem('wrong_hall')
    else:
        if record['status'] != 'released':
            raise Problem('stale_credential')
        if handoff_body['prior'] != [entry['handoff'] for entry in record['handoffs']]:
            raise Problem('stale_credential')


def relocate_in(db, hall, order, handoff, request, *, signer):
    identifier(request)
    identifier(order)
    params = {'order': order, 'handoff': handoff}
    replay = _request_receipt(db, hall, request, 'in', params)
    if replay is not None:
        return replay
    body = signer.read(handoff)
    if body.get('order') != order:
        raise Problem('wrong_order_credential')
    record = load_relocation(db, hall, order)
    _check_incoming(record, hall, body)
    chain = list(body['prior']) + [handoff]
    credential = signer.issue({
        'shift': body['shift'], 'version': body['version'], 'hall': hall,
        'order': order, 'relocate_to': body['relocate_to'],
        'grant': body['grant'], 'source': body['source'],
        'manifest': body['manifest'], 'transfer': None,
        'relocation': {'initial': body['initial'], 'leg': body['leg'], 'chain': chain},
    })
    result = {'status': 'received', 'request': request, 'credential': credential}
    db.put('relocations', (hall, order), {
        'hall': hall, 'order': order, 'initial': body['initial'],
        'credential': credential, 'relocate_to': body['relocate_to'],
        'status': 'ready', 'handoffs': record['handoffs'] if record else [],
        'chain': chain, 'receipt': None,
    })
    _save_request_receipt(db, hall, request, 'in', params, result)
    return result


def evidence_for(record):
    return {
        'order': record['order'], 'hall': record['hall'],
        'initial': record['initial'], 'handoffs': list(record['chain']),
        'receipt': record['receipt'],
    }


def lookup_relocation(db, hall, order):
    record = load_relocation(db, hall, order)
    if record is None:
        return None
    handoffs = [entry['handoff'] for entry in record['handoffs']]
    if record['status'] == 'played':
        return {'status': 'played', 'receipt': record['receipt'],
                'evidence': evidence_for(record), 'handoffs': handoffs}
    if record['status'] == 'released':
        return {'status': 'released', 'handoffs': handoffs}
    return {'status': 'ready', 'credential': record['credential'], 'handoffs': handoffs}


def check_relocation_play(db, hall, order, credential):
    record = load_relocation(db, hall, order)
    if record is None:
        raise Problem('order_not_received', 404)
    if record['status'] == 'played':
        if record.get('play_credential') == credential:
            return record, record['receipt']
        raise Problem('stale_credential')
    if record['status'] != 'ready' or record['credential'] != credential:
        raise Problem('stale_credential')
    return record, None


def finish_relocation_play(db, record, credential, receipt):
    db.put('relocations', (record['hall'], record['order']), dict(
        record, status='played', receipt=receipt, play_credential=credential,
    ))
    return receipt
