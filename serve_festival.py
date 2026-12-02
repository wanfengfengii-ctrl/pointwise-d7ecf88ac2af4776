import argparse
import secrets
import signal
from contextlib import ExitStack, contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread

from festival import JsonHandler, decode, encode
from screen.intake import create_hall_server
from shift.opening import DEFAULT_SAMPLE, create_directory_server


class DirectoryHandler(JsonHandler):
    def do_GET(self):
        self.close_connection = True
        if self.path == "/ready":
            self.respond(200, {"status": "ready"})
        else:
            self.respond(404, {"error": "unknown_action"})


@contextmanager
def open_festival(root, address):
    host, _ = address
    if host != "127.0.0.1":
        raise ValueError("Only the loopback address is supported")
    sample = decode(DEFAULT_SAMPLE.read_text(encoding="utf-8"))
    key = secrets.token_hex(32)
    with ExitStack() as resources:
        peers = {}
        for venue in sample["venues"]:
            hall = venue["hall"]
            server = resources.enter_context(create_hall_server(root / (hall + ".sqlite"), hall, key, (host, 0)))
            worker = Thread(target=server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
            worker.start()
            resources.callback(worker.join)
            resources.callback(server.shutdown)
            peers[hall] = f"http://{host}:{server.server_port}"
        directory = resources.enter_context(create_directory_server(root / "directory.sqlite", peers, key, sample, address))
        directory.RequestHandlerClass = DirectoryHandler
        yield directory, peers


def stop(_signum, _frame):
    raise SystemExit(0)


def main():
    parser = argparse.ArgumentParser(description="启动影像节的目录和两厅服务")
    parser.add_argument("--host", choices=["127.0.0.1"], default="127.0.0.1")
    parser.add_argument("--port", type=int, required=True)
    args = parser.parse_args()
    signal.signal(signal.SIGTERM, stop)
    with TemporaryDirectory(prefix="festival-api-") as root:
        with open_festival(Path(root), (args.host, args.port)) as (directory, peers):
            url = f"http://{args.host}:{directory.server_port}"
            print(encode({"directory": url, "halls": peers}), flush=True)
            directory.serve_forever(poll_interval=0.05)


if __name__ == "__main__":
    main()
