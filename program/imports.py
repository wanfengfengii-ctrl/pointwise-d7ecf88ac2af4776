from festival import Problem, identifier


def save_draft(db, draft, asset, source_ms, segments):
    identifier(draft)
    identifier(asset)
    if segments is None or source_ms is None:
        raise Problem('missing_draft_input', 400)
    work = {'draft': draft, 'asset': asset, 'source_ms': source_ms, 'segments': segments}
    db.put('drafts', draft, work)
    return work


def load_draft(db, draft):
    work = db.get('drafts', identifier(draft))
    if work is None:
        raise Problem('unknown_draft', 404)
    return work


def seed_demo_draft(db, draft, asset, source_ms, segments):
    existing = db.get('drafts', identifier(draft))
    if existing is not None:
        return existing
    return save_draft(db, draft, asset, source_ms, segments)
