from record.seal import load_sealed_snapshot


def read_archive(db, archive):
    return load_sealed_snapshot(db, archive)
