from festival import Problem, identifier
from screen.eligibility import check_first_play, consume_eligibility
from screen.receipts import load_play_receipt, save_play_receipt


def play_order(db, hall, order, credential, *, signer):
    identifier(order)
    offered = signer.read(credential)
    if offered['hall'] != hall or offered['order'] != order:
        raise Problem('wrong_order_credential')
    original = load_play_receipt(db, hall, order, credential=credential)
    if original is not None:
        return original

    body = check_first_play(db, hall, order, credential)
    counter = db.get('counters', hall)
    sequence = 1 if counter is None else counter['last'] + 1
    receipt = {key: body[key] for key in ('hall', 'order', 'shift', 'version', 'grant', 'source')}
    receipt['duration_ms'] = body['manifest']['duration_ms']
    receipt['sequence'] = sequence
    consume_eligibility(db, body, sequence)
    save_play_receipt(db, hall, order, credential, receipt)
    db.put('counters', hall, {'last': sequence})
    return receipt
