import argparse
from pathlib import Path
from urllib.parse import urlsplit

from festival import (
    CredentialSigner, JsonServer, Problem, Unavailable, connect, decode,
    identifier, initialize, invoke, post, same_request,
)
from issue.orders import issue_order
from issue.preview import preview_order
from issue.relocations import reconcile_relocation, relocation_status
from issue.transfers import load_transfer, request_transfer
from program.imports import save_draft, seed_demo_draft
from program.revisions import approve_cut, load_revision
from record.retrieval import read_archive
from rights.grants import register_grant
from shift.closing import close_shift, continue_handover
from shift.handover import list_pending_items
from shift.venues import list_shift_venues, register_demo_venues, set_shift_venues, validate_venues


DIRECTORY_TABLES = (
    'venues', 'shifts', 'shift_venues', 'shift_served_venues', 'drafts', 'revisions', 'grants',
    'commitments', 'allocation_history', 'orders', 'issue_receipts', 'transfer_requests',
    'transfer_receipts', 'archives', 'close_receipts', 'handovers', 'relocations',
)
DEFAULT_SAMPLE = Path(__file__).resolve().parents[1] / 'fixtures' / 'two_halls.json'


def open_shift(db, shift, venues):
    identifier(shift)
    venues = validate_venues(db, venues)
    previous = db.get('shifts', shift)
    if previous is not None:
        same_request(list_shift_venues(db, shift), venues)
        return load_shift(db, shift)
    db.add('shifts', shift, {'shift': shift, 'status': 'open'})
    return set_shift_venues(db, shift, venues)


def load_shift(db, shift):
    state = db.get('shifts', identifier(shift))
    if state is None:
        raise Problem('unknown_shift', 404)
    return dict(state, venues=list_shift_venues(db, shift))


def seed_demo(db, *, sample):
    register_demo_venues(db, sample['venues'])
    shift_id = sample['shift']['shift']
    if db.get('shifts', shift_id) is None:
        open_shift(db, **sample['shift'])
    draft = seed_demo_draft(db, **sample['draft'])
    version = sample['version']
    if db.get('revisions', version) is None:
        approve_cut(db, draft['draft'], version)
    grant = sample['grant']['grant']
    if db.get('grants', grant) is None:
        register_grant(db, **sample['grant'])
    return {'shift': load_shift(db, shift_id), 'version': version, 'grant': grant}


def _handover(db, shift):
    load_shift(db, shift)
    return {'shift': shift, 'items': list_pending_items(db, shift)}


def create_directory_server(path, peers, secret, sample, address):
    signer = CredentialSigner(secret)
    initialize(path, DIRECTORY_TABLES)
    with connect(path) as db, db.transaction():
        register_demo_venues(db, sample['venues'])

    def contact(hall, action, **payload):
        endpoint = peers.get(hall)
        if endpoint is None:
            raise Unavailable(hall)
        return post(endpoint, action, dict(payload, hall=hall))

    routes = {
        'open': (open_shift, True, {}),
        'shift': (load_shift, False, {}),
        'set-venues': (set_shift_venues, True, {}),
        'seed': (seed_demo, True, {'sample': sample}),
        'draft': (save_draft, True, {}),
        'approve': (approve_cut, True, {}),
        'revision': (load_revision, False, {}),
        'grant': (register_grant, True, {}),
        'preview': (preview_order, False, {}),
        'issue': (issue_order, True, {'signer': signer}),
        'transfer': (request_transfer, None, {'signer': signer, 'contact': contact}),
        'transfer-status': (load_transfer, False, {}),
        'close': (close_shift, True, {'contact': contact, 'signer': signer}),
        'archive': (read_archive, False, {}),
        'handover': (_handover, False, {}),
        'continue': (continue_handover, None, {'signer': signer, 'contact': contact}),
        'relocation-reconcile': (reconcile_relocation, True, {'signer': signer}),
        'relocation-status': (relocation_status, False, {}),
    }

    def dispatch(action, payload):
        route = routes.get(action)
        if route is None:
            raise Problem('unknown_action', 404)
        function, write, context = route
        with connect(path) as db:
            if write is None:
                return invoke(function, db, payload, **context)
            with db.transaction(write=write):
                return invoke(function, db, payload, **context)

    return JsonServer(address, dispatch)


def serve_directory(path, peers, secret, sample, address):
    with create_directory_server(path, peers, secret, sample, address) as server:
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description='影像节放映目录')
    parser.add_argument('--db', required=True)
    parser.add_argument('--key', required=True)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, required=True)
    parser.add_argument('--sample', type=Path, default=DEFAULT_SAMPLE)
    parser.add_argument('--peer', action='append', default=[])
    args = parser.parse_args()
    peers = {}
    for option in args.peer:
        hall, separator, address = option.partition('=')
        url = urlsplit(address)
        if not separator or not hall or url.scheme != 'http' or not url.hostname:
            parser.error('--peer expects HALL=http://HOST:PORT')
        if hall in peers:
            parser.error('duplicate --peer hall')
        peers[hall] = address
    sample = decode(args.sample.read_text(encoding='utf-8'))
    serve_directory(args.db, peers, args.key, sample, (args.host, args.port))


if __name__ == '__main__':
    main()
