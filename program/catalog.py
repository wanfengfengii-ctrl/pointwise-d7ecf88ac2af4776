from program.revisions import load_revision


def get_screening_cut(db, version):
    fixed = load_revision(db, version)
    return {field: fixed[field] for field in ('version', 'asset', 'duration_ms')}


def get_screening_manifest(db, version):
    fixed = load_revision(db, version)
    fields = ('version', 'asset', 'source_ms', 'timeline', 'duration_ms')
    return {field: fixed[field] for field in fields}
