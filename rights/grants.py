from festival import Problem, identifier, same_request
from program.catalog import get_screening_cut
from shift.venues import validate_venues


def register_grant(db, grant, version, halls, source):
    identifier(grant)
    identifier(source)
    cut = get_screening_cut(db, version)
    record = {
        'grant': grant,
        'version': cut['version'],
        'halls': validate_venues(db, halls),
        'source': source,
    }
    previous = db.get('grants', grant)
    if previous is not None:
        same_request(previous, record)
        return previous
    db.add('grants', grant, record)
    return record


def load_grant(db, grant):
    result = db.get('grants', identifier(grant))
    if result is None:
        raise Problem('unknown_grant', 404)
    return result


def list_version_grants(db, version):
    return [grant for grant in db.all('grants') if grant['version'] == version]
