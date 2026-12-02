from festival import Problem, identifier, same_request


def load_play_receipt(db, hall, order, *, credential=None):
    entry = db.get('plays', (identifier(hall), identifier(order)))
    if entry is None:
        return None
    if credential is not None:
        same_request(entry['credential'], credential)
    return entry['receipt']


def save_play_receipt(db, hall, order, credential, receipt):
    db.add('plays', (hall, order), {'credential': credential, 'receipt': receipt})


def lookup_order(db, hall, order, *, state_reader):
    original = load_play_receipt(db, hall, order)
    if original is not None:
        return {'status': 'played', 'receipt': original}
    current = state_reader(db, hall, order)
    if current is None:
        raise Problem('unknown_order', 404)
    return {'status': 'ready', 'credential': current['credential']}
