import argparse

from festival import CredentialSigner, JsonServer, Problem, connect, initialize, invoke
from screen.eligibility import (
    accept_initial_eligibility,
    handle_transfer,
    load_eligibility,
    read_transfer_outcome,
)
from screen.playback import play_order
from screen.receipts import lookup_order
from screen.relocation import (
    lookup_relocation,
    receive_initial,
    relocate_in,
    relocate_out,
)


HALL_TABLES = (
    'hall_identity', 'eligibilities', 'hall_transfers', 'consumptions', 'plays', 'counters',
    'relocations', 'relocation_requests',
)


def receive_order(db, hall, credential, *, signer):
    body = signer.read(credential)
    if body['hall'] != hall:
        raise Problem('wrong_hall')
    if body.get('relocate_to') is not None:
        return receive_initial(db, hall, credential)
    return accept_initial_eligibility(db, hall, credential)


def _lookup(db, hall, order):
    relocation = lookup_relocation(db, hall, order)
    if relocation is not None:
        return relocation
    return lookup_order(db, hall, order, state_reader=load_eligibility)


def create_hall_server(path, hall, secret, address):
    signer = CredentialSigner(secret)
    initialize(path, HALL_TABLES)
    with connect(path) as db, db.transaction():
        prior = db.get('hall_identity', 'identity')
        if prior is None:
            db.add('hall_identity', 'identity', {'hall': hall})
        elif prior['hall'] != hall:
            raise ValueError('This database belongs to a different hall')
    routes = {
        'receive': (receive_order, True, {'signer': signer}),
        'play': (play_order, True, {'signer': signer}),
        'lookup': (_lookup, False, {}),
        'transfer': (handle_transfer, True, {'signer': signer}),
        'transfer-status': (read_transfer_outcome, False, {}),
        'relocate-out': (relocate_out, True, {'signer': signer}),
        'relocate-in': (relocate_in, True, {'signer': signer}),
    }

    def dispatch(action, payload):
        route = routes.get(action)
        if route is None:
            raise Problem('unknown_action', 404)
        if payload.get('hall') != hall:
            raise Problem('wrong_hall')
        function, write, context = route
        with connect(path) as db, db.transaction(write=write):
            return invoke(function, db, payload, **context)

    return JsonServer(address, dispatch)


def serve_hall(path, hall, secret, address):
    with create_hall_server(path, hall, secret, address) as server:
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description='放映厅台服务')
    parser.add_argument('--db', required=True)
    parser.add_argument('--hall', required=True)
    parser.add_argument('--key', required=True)
    parser.add_argument('--host', default='127.0.0.1')
    parser.add_argument('--port', type=int, required=True)
    args = parser.parse_args()
    serve_hall(args.db, args.hall, args.key, (args.host, args.port))


if __name__ == '__main__':
    main()
