import json
from contextlib import ExitStack, contextmanager
from tempfile import TemporaryDirectory
from pathlib import Path
from threading import Lock, Thread

from festival import JsonServer, Unavailable, post
from screen.intake import create_hall_server
from shift.opening import DEFAULT_SAMPLE, create_directory_server


LOOPBACK = ('127.0.0.1', 0)
KEY = 'festival-local-regression'


@contextmanager
def running(server):
    thread = Thread(target=server.serve_forever, kwargs={'poll_interval': 0.02}, daemon=True)
    thread.start()
    try:
        yield f'http://127.0.0.1:{server.server_port}'
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


class Link:
    def __init__(self):
        self.lock = Lock()
        self.target = None
        self.down = False
        self.rules = {}
        self.queue = []

    def point_at(self, endpoint):
        with self.lock:
            self.target = endpoint

    def disconnect(self, down=True):
        with self.lock:
            self.down = down

    def hold(self, action):
        with self.lock:
            self.rules[action] = 'hold'

    def lose_reply(self, action):
        with self.lock:
            self.rules[action] = 'lose_reply'

    def dispatch(self, action, payload):
        with self.lock:
            if self.down or self.target is None:
                raise Unavailable(action)
            target = self.target
            mode = self.rules.pop(action, None)
            if mode == 'hold':
                self.queue.append((action, payload))
                raise Unavailable(action)
        result = post(target, action, payload)
        if mode == 'lose_reply':
            raise Unavailable(action)
        return result

    def deliver(self):
        with self.lock:
            action, payload = self.queue.pop(0)
            target = self.target
        return post(target, action, payload)


class Festival:
    def __init__(self):
        self.sample = json.loads(DEFAULT_SAMPLE.read_text(encoding='utf-8'))
        self.links = {venue['hall']: Link() for venue in self.sample['venues']}
        self.resources = ExitStack()
        self.nodes = ExitStack()
        self.catalog = ExitStack()

    def __enter__(self):
        try:
            self.root = Path(self.resources.enter_context(TemporaryDirectory(prefix='festival-')))
            self.peers = {
                hall: self.resources.enter_context(running(JsonServer(LOOPBACK, link.dispatch)))
                for hall, link in self.links.items()
            }
            self.reopen()
        except BaseException:
            self.__exit__(None, None, None)
            raise
        return self

    def __exit__(self, *_):
        try:
            self.stop_directory()
        finally:
            try:
                self.nodes.close()
            finally:
                self.resources.close()

    def stop_directory(self):
        self.catalog.close()
        self.endpoint = None

    def start_directory(self):
        self.endpoint = self.catalog.enter_context(running(create_directory_server(
            self.root / 'directory.sqlite', self.peers, KEY, self.sample, LOOPBACK,
        )))

    def reopen(self):
        self.stop_directory()
        self.nodes.close()
        for hall, link in self.links.items():
            endpoint = self.nodes.enter_context(running(create_hall_server(
                self.root / f'{hall}.sqlite', hall, KEY, LOOPBACK,
            )))
            link.point_at(endpoint)
        self.start_directory()

    def call(self, action, **payload):
        return post(self.endpoint, action, payload)

    def hall(self, hall, action, **payload):
        return post(self.peers[hall], action, dict(payload, hall=hall))

    def prepare(self):
        return self.call('seed')

    def order_params(self, order='A', hall='east', version='river-v1'):
        return {'shift': self.sample['shift']['shift'], 'order': order, 'hall': hall, 'version': version}

    def issue(self, order='A', hall='east', version='river-v1'):
        return self.call('issue', **self.order_params(order, hall, version))['credential']

    def receive(self, credential):
        return self.hall(credential['body']['hall'], 'receive', credential=credential)

    def play(self, credential):
        body = credential['body']
        return self.hall(body['hall'], 'play', order=body['order'], credential=credential)

    def register(self, grant, halls, version='river-v1', source=None):
        return self.call('grant', grant=grant, halls=halls, version=version, source=source or 'rights-' + grant)

    def small_cut(self, version='small-v1'):
        self.call('draft', draft='small', asset='small-reel', source_ms=400, segments=[[20, 320]])
        return self.call('approve', draft='small', version=version)

    def prepare_transfer(self):
        self.prepare()
        original = self.issue()
        self.receive(original)
        self.call('grant', **self.sample['replacement'])
        return original

    def transfer(self, **changes):
        return self.call('transfer', **dict(self.sample['transfer'], **changes))

    def relocate_issue(self, order='A', hall='east', version='river-v1', relocate_to='west'):
        return self.call('issue', shift=self.sample['shift']['shift'], version=version, hall=hall,
                         order=order, relocate_to=relocate_to)

    def relocate_out(self, hall, order, credential, to, request):
        return self.hall(hall, 'relocate-out', order=order, credential=credential, to=to,
                         request=request)

    def relocate_in(self, hall, order, handoff, request):
        return self.hall(hall, 'relocate-in', order=order, handoff=handoff, request=request)


def assert_problem(case, code, call, *args, **kwargs):
    from festival import Problem

    with case.assertRaises(Problem) as error:
        call(*args, **kwargs)
    case.assertEqual(error.exception.code, code)
    return error.exception.status


def scenario(case_id, inputs, expected, actual, downstream_expected, downstream_actual, paths, oracle):
    print('POINTWISE_SCENARIO ' + json.dumps({
        'case_id': case_id, 'input': inputs, 'expected': expected, 'actual': actual,
        'downstream_expected': downstream_expected, 'downstream_actual': downstream_actual,
        'code_paths': paths, 'oracle': oracle,
    }, ensure_ascii=False, sort_keys=True))
