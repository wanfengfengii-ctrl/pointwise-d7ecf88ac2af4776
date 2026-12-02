import hashlib
import hmac
import inspect
import json
import sqlite3
from contextlib import closing, contextmanager
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError
from urllib.request import ProxyHandler, Request, build_opener


class Problem(Exception):
    def __init__(self, code, status=409):
        super().__init__(code)
        self.code = code
        self.status = status


class Unavailable(ConnectionError):
    pass


def identifier(value):
    if not isinstance(value, str) or not value.strip():
        raise Problem('invalid_identifier', 400)
    return value


def identifiers(values):
    if not isinstance(values, list) or not values:
        raise Problem('empty_or_invalid_list', 400)
    values = [identifier(value) for value in values]
    if len(values) != len(set(values)):
        raise Problem('duplicate_identifier', 400)
    return sorted(values)


def same_request(stored, supplied):
    if stored != supplied:
        raise Problem('different_request')


def encode(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False)


def _reject_constant(value):
    raise ValueError(value)


def decode(value):
    return json.loads(value, parse_constant=_reject_constant)


class Database:
    def __init__(self, connection):
        self.connection = connection

    def get(self, table, key):
        row = self.connection.execute(
            f'SELECT body FROM {table} WHERE id = ?', (encode(key),)
        ).fetchone()
        return decode(row[0]) if row else None

    def all(self, table):
        rows = self.connection.execute(f'SELECT body FROM {table} ORDER BY id')
        return [decode(row[0]) for row in rows]

    def add(self, table, key, body):
        self.connection.execute(
            f'INSERT INTO {table} (id, body) VALUES (?, ?)', (encode(key), encode(body))
        )

    def put(self, table, key, body):
        self.connection.execute(
            f'INSERT INTO {table} (id, body) VALUES (?, ?) '
            'ON CONFLICT(id) DO UPDATE SET body = excluded.body', (encode(key), encode(body))
        )

    def remove(self, table, key):
        self.connection.execute(f'DELETE FROM {table} WHERE id = ?', (encode(key),))

    @contextmanager
    def transaction(self, *, write=True):
        self.connection.execute('BEGIN IMMEDIATE' if write else 'BEGIN')
        try:
            yield
            self.connection.commit()
        except BaseException:
            self.connection.rollback()
            raise


@contextmanager
def connect(path):
    with closing(sqlite3.connect(path, timeout=5, isolation_level=None)) as connection:
        yield Database(connection)


def initialize(path, tables):
    with connect(path) as db, db.transaction():
        for table in tables:
            db.connection.execute(
                f'CREATE TABLE IF NOT EXISTS {table} (id TEXT PRIMARY KEY, body TEXT NOT NULL)'
            )


class CredentialSigner:
    def __init__(self, secret):
        if not isinstance(secret, str) or not secret:
            raise ValueError('A credential key is required')
        self.key = secret.encode('utf-8')

    def issue(self, body):
        signature = hmac.new(self.key, encode(body).encode('ascii'), hashlib.sha256).hexdigest()
        return {'body': body, 'signature': signature}

    def read(self, credential):
        if not isinstance(credential, dict) or set(credential) != {'body', 'signature'}:
            raise Problem('invalid_credential', 400)
        body = credential['body']
        signature = credential['signature']
        if not isinstance(body, dict) or not isinstance(signature, str) or not signature.isascii():
            raise Problem('invalid_credential', 400)
        if not hmac.compare_digest(signature, self.issue(body)['signature']):
            raise Problem('invalid_credential', 400)
        return body


def invoke(function, db, payload, **context):
    try:
        bound = inspect.signature(function).bind(db, **payload, **context)
    except TypeError as error:
        raise Problem('invalid_fields', 400) from error
    return function(*bound.args, **bound.kwargs)


class JsonHandler(BaseHTTPRequestHandler):
    def log_message(self, _format, *args):
        pass

    def do_POST(self):
        self.close_connection = True
        try:
            length = int(self.headers.get('Content-Length', '0'))
            if not 0 < length <= 1_048_576:
                raise ValueError('invalid length')
            payload = decode(self.rfile.read(length).decode('utf-8'))
            if not isinstance(payload, dict):
                raise ValueError('JSON object required')
        except (ValueError, UnicodeError):
            self.respond(400, {'error': 'invalid_json'})
            return
        try:
            result = self.server.dispatch(self.path.removeprefix('/'), payload)
        except Problem as error:
            self.respond(error.status, {'error': error.code})
        except ConnectionError:
            return
        except (KeyError, TypeError, ValueError):
            self.respond(400, {'error': 'invalid_request'})
        else:
            self.respond(200, result)

    def respond(self, status, result):
        raw = encode(result).encode('utf-8')
        try:
            self.send_response(status)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(raw)))
            self.send_header('Connection', 'close')
            self.end_headers()
            self.wfile.write(raw)
        except ConnectionError:
            pass


class JsonServer(ThreadingHTTPServer):
    def __init__(self, address, dispatch):
        self.dispatch = dispatch
        super().__init__(address, JsonHandler)


def post(endpoint, action, payload, *, timeout=3):
    request = Request(
        endpoint.rstrip('/') + '/' + action,
        data=encode(payload).encode('utf-8'),
        headers={'Content-Type': 'application/json'},
        method='POST',
    )
    opener = build_opener(ProxyHandler({}))
    try:
        try:
            response = opener.open(request, timeout=timeout)
        except HTTPError as error:
            response = error
        with response:
            status = response.code
            result = decode(response.read().decode('utf-8'))
    except (OSError, HTTPException, ValueError) as error:
        raise Unavailable(action) from error
    if status >= 500 or not isinstance(result, dict):
        raise Unavailable(action)
    if status >= 400:
        raise Problem(result.get('error', 'remote_rejection'), status)
    return result
