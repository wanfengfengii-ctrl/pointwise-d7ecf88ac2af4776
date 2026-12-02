from festival import Problem, identifier, identifiers


def register_demo_venues(db, venues):
    registered = []
    for venue in venues:
        hall = identifier(venue['hall'])
        name = identifier(venue['name'])
        record = db.get('venues', hall)
        if record is None:
            record = {'hall': hall, 'name': name}
            db.add('venues', hall, record)
        registered.append(record)
    return registered


def validate_venues(db, halls):
    selected = identifiers(halls)
    if any(db.get('venues', hall) is None for hall in selected):
        raise Problem('unknown_hall', 404)
    return selected


def set_shift_venues(db, shift, venues):
    active = db.get('shifts', identifier(shift))
    if active is None:
        raise Problem('unknown_shift', 404)
    if active['status'] != 'open':
        raise Problem('shift_closed')
    selected = validate_venues(db, venues)
    db.put('shift_venues', shift, selected)
    served = db.get('shift_served_venues', shift) or []
    db.put('shift_served_venues', shift, sorted(set(served).union(selected)))
    return dict(active, venues=selected)


def list_shift_venues(db, shift):
    return db.get('shift_venues', shift) or []
