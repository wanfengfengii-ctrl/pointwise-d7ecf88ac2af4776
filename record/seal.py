from festival import Problem, identifier, same_request
from record.chronology import build_venue_chronology


def find_close_receipt(db, shift, request):
    entry = db.get('close_receipts', identifier(request))
    if entry is None:
        return None
    same_request(entry['shift'], shift)
    return entry


def seal_archive(db, shift, request, venues, plays, pending):
    archive = {
        'archive': request, 'shift': shift,
        'venues': build_venue_chronology(venues, plays),
    }
    closure = {'status': 'closed', 'shift': shift, 'archive': request, 'handover': pending}
    db.add('archives', request, archive)
    db.add('close_receipts', request, closure)
    return closure


def load_sealed_snapshot(db, archive):
    snapshot = db.get('archives', identifier(archive))
    if snapshot is None:
        raise Problem('unknown_archive', 404)
    return snapshot
