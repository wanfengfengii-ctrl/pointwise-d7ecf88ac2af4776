from festival import Problem, identifier, same_request
from program.imports import load_draft
from program.timing import build_timeline


def approve_cut(db, draft, version):
    identifier(version)
    work = load_draft(db, draft)
    fixed = {
        'version': version,
        'draft': draft,
        'asset': work['asset'],
        'source_ms': work['source_ms'],
        **build_timeline(work['source_ms'], work['segments']),
    }
    prior = db.get('revisions', version)
    if prior is not None:
        same_request(prior, fixed)
        return prior
    db.add('revisions', version, fixed)
    return fixed


def load_revision(db, version):
    fixed = db.get('revisions', identifier(version))
    if fixed is None:
        raise Problem('unknown_version', 404)
    return fixed
