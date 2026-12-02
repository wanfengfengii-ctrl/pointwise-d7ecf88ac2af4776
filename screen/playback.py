from festival import Problem, identifier
from screen.eligibility import check_first_play, consume_eligibility
from screen.receipts import load_play_receipt, save_play_receipt
from screen.relocation import check_relocation_play, finish_relocation_play


def _receipt(body, sequence):
    try:
        receipt = {key: body[key] for key in ('hall', 'order', 'shift', 'version', 'grant', 'source')}
        receipt['duration_ms'] = body['manifest']['duration_ms']
    except (KeyError, TypeError):
        raise Problem('invalid_credential', 400)
    receipt['sequence'] = sequence
    return receipt


def _play_relocation(db, hall, order, credential):
    record, original = check_relocation_play(db, hall, order, credential)
    if original is not None:
        return original
    body = credential['body']
    if db.get('consumptions', body['grant']) is not None:
        raise Problem('grant_already_used')
    counter = db.get('counters', hall)
    sequence = 1 if counter is None else counter['last'] + 1
    receipt = _receipt(body, sequence)
    consume_eligibility(db, body, sequence)
    save_play_receipt(db, hall, order, credential, receipt)
    db.put('counters', hall, {'last': sequence})
    return finish_relocation_play(db, record, credential, receipt)


def play_order(db, hall, order, credential, *, signer):
    identifier(order)
    offered = signer.read(credential)
    if offered['hall'] != hall or offered['order'] != order:
        raise Problem('wrong_order_credential')
    if offered.get('relocate_to') is not None:
        return _play_relocation(db, hall, order, credential)
    original = load_play_receipt(db, hall, order, credential=credential)
    if original is not None:
        return original

    body = check_first_play(db, hall, order, credential)
    counter = db.get('counters', hall)
    sequence = 1 if counter is None else counter['last'] + 1
    receipt = _receipt(body, sequence)
    consume_eligibility(db, body, sequence)
    save_play_receipt(db, hall, order, credential, receipt)
    db.put('counters', hall, {'last': sequence})
    return receipt
