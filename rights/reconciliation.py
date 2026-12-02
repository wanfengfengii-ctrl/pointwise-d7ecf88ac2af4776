from festival import Problem
from rights.allocations import load_commitment, mark_consumed
from rights.eligibility import hall_accepts_grant


def verify_use_provenance(db, order, receipt):
    fields = ('order', 'hall', 'shift', 'version')
    if not isinstance(receipt, dict) or any(receipt.get(key) != order['params'][key] for key in fields):
        raise Problem('evidence_conflict')
    grant_id = receipt.get('grant')
    if not isinstance(grant_id, str):
        raise Problem('evidence_conflict')
    grant = db.get('grants', grant_id)
    current = load_commitment(db, grant_id)
    expected_origin = {key: receipt[key] for key in fields}
    expected_origin['grant'] = grant_id
    if (grant is None or current is None or current['order'] != receipt['order']
            or db.get('allocation_history', (grant_id, receipt['order'])) != expected_origin
            or not hall_accepts_grant(grant, receipt['version'], receipt['hall'])
            or grant['source'] != receipt.get('source')):
        raise Problem('evidence_conflict')
    duration = order['credential']['body']['manifest']['duration_ms']
    sequence = receipt.get('sequence')
    if (type(sequence) is not int or sequence <= 0
            or type(receipt.get('duration_ms')) is not int or receipt['duration_ms'] != duration):
        raise Problem('evidence_conflict')
    return {
        **expected_origin,
        'source': grant['source'],
        'sequence': sequence,
        'duration_ms': duration,
    }


def reconcile_grant_use(db, order, receipt):
    return mark_consumed(db, verify_use_provenance(db, order, receipt))
