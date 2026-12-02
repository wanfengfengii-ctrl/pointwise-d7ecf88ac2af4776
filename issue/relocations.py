from festival import Problem, identifier
from program.catalog import get_screening_manifest
from rights.allocations import load_commitment, mark_consumed
from rights.eligibility import grant_accepts_halls


def load_relocation(db, order):
    record = db.get('relocations', identifier(order))
    if record is None:
        raise Problem('unknown_order', 404)
    return record


def find_relocation(db, order):
    return db.get('relocations', order)


def relocation_status(db, order):
    record = load_relocation(db, order)
    result = {
        'order': record['order'],
        'hall': record['hall'],
        'relocate_to': record['relocate_to'],
        'credential': record['credential'],
        'status': record['status'],
    }
    if record['status'] == 'verified':
        result['receipt'] = record['receipt']
        result['evidence'] = record['evidence']
    return result


def list_shift_relocations(db, shift):
    return [
        record for record in db.all('relocations')
        if record['params']['shift'] == shift
    ]


def _conflict():
    raise Problem('evidence_conflict')


def _read_credential(signer, value):
    try:
        return signer.read(value)
    except Problem:
        _conflict()


def _handoff_identity(body):
    return {
        key: body.get(key)
        for key in ('order', 'shift', 'version', 'grant', 'source', 'manifest', 'relocate_to')
    }


def verify_relocation_evidence(db, record, evidence, signer):
    if not isinstance(evidence, dict) or evidence.get('order') != record['order']:
        _conflict()
    params = record['params']
    manifest = get_screening_manifest(db, params['version'])
    base = {
        'order': params['order'], 'shift': params['shift'],
        'version': params['version'], 'grant': record['grant'],
        'source': record['source'], 'manifest': manifest,
        'relocate_to': record['relocate_to'],
    }
    initial = _read_credential(signer, evidence.get('initial'))
    expected_initial = dict(base, hall=record['hall'], transfer=None)
    if initial != expected_initial or evidence.get('initial') != record['credential']:
        _conflict()

    handoffs = evidence.get('handoffs')
    if not isinstance(handoffs, list) or len(handoffs) > 2:
        _conflict()
    verified = []
    requests = []
    terminal = record['hall']
    for index, value in enumerate(handoffs, 1):
        body = _read_credential(signer, value)
        if terminal == record['hall']:
            expected_to = record['relocate_to']
        elif terminal == record['relocate_to']:
            expected_to = record['hall']
        else:
            _conflict()
        if (body.get('leg') != index or body.get('from') != terminal
                or body.get('to') != expected_to
                or body.get('prior') != verified
                or body.get('initial') != evidence.get('initial')
                or _handoff_identity(body) != base):
            _conflict()
        request = body.get('request')
        if not isinstance(request, str) or not request or request in requests:
            _conflict()
        requests.append(request)
        verified.append(value)
        terminal = expected_to
    if evidence.get('hall') != terminal:
        _conflict()
    receipt = evidence.get('receipt')
    if not isinstance(receipt, dict):
        _conflict()
    expected_receipt = {
        'order': params['order'], 'shift': params['shift'],
        'version': params['version'], 'grant': record['grant'],
        'source': record['source'], 'hall': terminal,
    }
    if any(receipt.get(key) != value for key, value in expected_receipt.items()):
        _conflict()
    sequence = receipt.get('sequence')
    duration = receipt.get('duration_ms')
    if (type(sequence) is not int or sequence <= 0
            or type(duration) is not int or duration != manifest['duration_ms']):
        _conflict()

    grant = db.get('grants', record['grant'])
    commitment = load_commitment(db, record['grant'])
    expected_origin = {
        'order': params['order'], 'hall': record['hall'],
        'shift': params['shift'], 'version': params['version'],
        'grant': record['grant'],
    }
    if (grant is None or commitment is None or commitment['order'] != params['order']
            or not grant_accepts_halls(
                grant, params['version'], [record['hall'], record['relocate_to']])
            or grant['source'] != record['source']
            or db.get('allocation_history', (record['grant'], params['order'])) != expected_origin):
        _conflict()
    return {
        'order': params['order'], 'hall': terminal, 'shift': params['shift'],
        'version': params['version'], 'grant': record['grant'],
        'source': record['source'], 'sequence': sequence, 'duration_ms': duration,
    }


def reconcile_relocation(db, order, evidence, *, signer):
    record = load_relocation(db, order)
    if record['status'] == 'verified':
        if record['evidence'] != evidence:
            _conflict()
        return {'status': 'verified', 'order': record['order'], 'receipt': record['receipt']}
    receipt = verify_relocation_evidence(db, record, evidence, signer)
    try:
        mark_consumed(db, receipt)
    except Problem as error:
        raise Problem('evidence_conflict') from error
    updated = dict(record, status='verified', receipt=receipt, evidence=evidence)
    db.put('relocations', record['order'], updated)
    return {'status': 'verified', 'order': record['order'], 'receipt': receipt}
