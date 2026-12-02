from festival import Problem, identifier


def load_pending_item(db, shift, kind, item):
    key = (identifier(shift), identifier(kind), identifier(item))
    entry = db.get('handovers', key)
    if entry is None:
        raise Problem('unknown_handover_item', 404)
    return entry


def save_pending_items(db, shift, items):
    for item in items:
        key = (shift, item['kind'], item['item'])
        if db.get('handovers', key) is None:
            db.add('handovers', key, dict(item, shift=shift, status='pending'))


def list_pending_items(db, shift):
    return [entry for entry in db.all('handovers') if entry['shift'] == shift]


def resolve_pending_item(db, shift, kind, item, result):
    previous = load_pending_item(db, shift, kind, item)
    if previous['status'] == 'resolved':
        return previous
    done = dict(previous, status='resolved', result=result)
    db.put('handovers', (shift, kind, item), done)
    return done
