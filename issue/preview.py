from festival import Problem, identifier
from program.catalog import get_screening_cut
from rights.allocations import list_available_grants
from shift.venues import list_shift_venues


def validate_issue_request(db, shift, version, hall, order):
    params = {
        'shift': identifier(shift),
        'version': identifier(version),
        'hall': identifier(hall),
        'order': identifier(order),
    }
    active = db.get('shifts', shift)
    if active is None:
        raise Problem('unknown_shift', 404)
    if active['status'] != 'open':
        raise Problem('shift_closed')
    if hall not in list_shift_venues(db, shift):
        raise Problem('hall_not_enabled')
    get_screening_cut(db, version)
    return params


def preview_order(db, shift, version, hall, order):
    params = validate_issue_request(db, shift, version, hall, order)
    return dict(params, candidates=list_available_grants(db, version, hall))
