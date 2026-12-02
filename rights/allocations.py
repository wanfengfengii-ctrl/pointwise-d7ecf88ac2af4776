from festival import Problem
from rights.eligibility import (
    hall_accepts_grant,
    rank_eligible_grants,
    rank_eligible_grants_for_halls,
)
from rights.grants import list_version_grants, load_grant


def list_available_grants(db, version, hall):
    occupied = {record['grant'] for record in db.all('commitments')}
    return rank_eligible_grants(list_version_grants(db, version), version, hall, occupied)


def list_available_grants_for_halls(db, version, halls):
    occupied = {record['grant'] for record in db.all('commitments')}
    return rank_eligible_grants_for_halls(
        list_version_grants(db, version), version, halls, occupied
    )


def load_commitment(db, grant):
    return db.get('commitments', grant)


def commit_grant(db, grant, order, *, held_by=None):
    registered = load_grant(db, grant)
    if not hall_accepts_grant(registered, order['version'], order['hall']):
        raise Problem('ineligible_grant')
    if load_commitment(db, grant) is not None:
        raise Problem('grant_unavailable')
    origin = {field: order[field] for field in ('order', 'hall', 'shift', 'version')}
    origin['grant'] = grant
    db.put('allocation_history', (grant, order['order']), origin)
    commitment = dict(origin, state='held' if held_by else 'committed', held_by=held_by)
    db.add('commitments', grant, commitment)
    return commitment


def release_commitment(db, grant, order, *, held_by=None):
    current = load_commitment(db, grant)
    expected_state = 'held' if held_by is not None else 'committed'
    if (current is None or current['order'] != order
            or current['state'] != expected_state or current['held_by'] != held_by):
        raise Problem('commitment_changed')
    db.remove('commitments', grant)


def confirm_held_grant(db, grant, order, request):
    current = load_commitment(db, grant)
    if (current is None or current['order'] != order or current['held_by'] != request
            or current['state'] not in ('held', 'consumed')):
        raise Problem('commitment_changed')
    current['held_by'] = None
    if current['state'] == 'held':
        current['state'] = 'committed'
    db.put('commitments', grant, current)


def mark_consumed(db, receipt):
    grant = receipt['grant']
    current = load_commitment(db, grant)
    if current is None or current['order'] != receipt['order']:
        raise Problem('evidence_conflict')
    if current['state'] == 'consumed':
        if current['play'] != receipt:
            raise Problem('evidence_conflict')
        return current['play']
    db.put('commitments', grant, dict(current, state='consumed', play=receipt))
    return receipt
