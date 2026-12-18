"""Serve only the published Paper Studio shelf, on one stable loopback origin."""
from __future__ import annotations

import argparse
import hashlib
import http.client
import os
import re
import shutil
import socket
import stat
import subprocess
import sys
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent
HOST, PORT = "127.0.0.1", 8765
URL = f"http://{HOST}:{PORT}/"
SHELF = "论文书架.html"
INSTANCE_HEADER = "X-PaperStudio-Shelf-Instance"
ROUTE = re.compile(r"/library/([a-z0-9][a-z0-9_-]{0,79})/published/(reader\.html|course\.pptx|analysis\.json)")
RESERVED = {"con", "aux", "prn", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
TYPES = {".html": "text/html; charset=utf-8", ".json": "application/json; charset=utf-8",
         ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}


def published_file(root: Path, target: str) -> Path | None:
    if target == "/":
        path = root / SHELF
    elif (match := ROUTE.fullmatch(target)) and match[1] not in RESERVED:
        path = root / "library" / match[1] / "published" / match[2]
    else:
        return None
    try:
        # Reject redirection even to a different file *inside* the project. It may be private.
        if path.resolve(strict=True) != path:
            return None
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            return None
        if target != "/" and not all((path.parent / name).is_file()
                                    for name in ("reader.html", "analysis.json", "course.pptx")):
            return None
        return path
    except (OSError, RuntimeError):
        return None


class ShelfHandler(BaseHTTPRequestHandler):
    server_version = "PaperStudioShelf/1"
    sys_version = ""

    def log_message(self, fmt, *args):
        pass  # Do not log request targets, headers, or reader activity.

    def send_error(self, code, message=None, explain=None):
        self.send_response(code)
        self.send_header("Content-Length", "0")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True

    def parse_request(self):
        if not super().parse_request():
            return False
        if self.request_version not in {"HTTP/1.0", "HTTP/1.1"}:
            self.send_error(400)
            return False
        if self.headers.get_all("Host") != [self.server.expected_host]:
            self.send_error(403)
            return False
        if self.command not in {"GET", "HEAD"}:
            self.send_error(405)
            return False
        return True

    def do_GET(self):
        self._file(True)

    def do_HEAD(self):
        self._file(False)

    def _file(self, body):
        # BaseHTTPRequestHandler normalizes //; match the original target instead.
        target = self.requestline.split()[1]
        path = published_file(self.server.root, target)
        if path is None:
            self.send_error(404)
            return
        try:
            handle = path.open("rb")
        except OSError:
            self.send_error(404)
            return
        with handle:
            size = os.fstat(handle.fileno()).st_size
            self.send_response(200)
            if target == "/":
                self.send_header(INSTANCE_HEADER, self.server.instance)
            self.send_header("Content-Type", TYPES[path.suffix])
            self.send_header("Content-Length", str(size))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("Content-Security-Policy", "frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'none'")
            self.end_headers()
            if body:
                try:
                    shutil.copyfileobj(handle, self.wfile, length=128 * 1024)
                except (ConnectionError, TimeoutError):
                    pass


class ShelfServer(ThreadingHTTPServer):
    allow_reuse_address = False

    def __init__(self, root: Path, port: int, instance: str):
        self.root, self.instance = root.resolve(), instance
        super().__init__((HOST, port), ShelfHandler)
        self.expected_host = f"{HOST}:{self.server_port}"

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(8)
        return sock, address


def runtime_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / ".local" / "state")
    key = hashlib.sha256(os.path.normcase(str(ROOT)).encode("utf-8")).hexdigest()[:16]
    return base / "PaperStudio" / "Shelf" / key


def read_instance(state: Path) -> str | None:
    try:
        value = (state / "instance").read_text(encoding="ascii")
        return value if re.fullmatch(r"[a-f0-9]{32}", value) else None
    except (OSError, UnicodeError):
        return None


def probe(state: Path, port: int = PORT):
    """Distinguish our live shelf from another listener without contacting any proxy."""
    # Windows may spend multiple seconds retrying a refused loopback connection.
    # Attempt an exclusive bind first; success also proves the fixed address is available.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as check:
        if os.name == "nt":
            check.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            check.bind((HOST, port))
        except OSError:
            pass
        else:
            return "free", None
    instance = read_instance(state)
    conn = http.client.HTTPConnection(HOST, port, timeout=1)
    try:
        conn.connect()
    except OSError:
        return "other", None
    try:
        conn.request("HEAD", "/")
        resp = conn.getresponse()
        if instance and resp.status == 200 and resp.getheader(INSTANCE_HEADER) == instance:
            return "ours", instance
        return "other", None
    except (OSError, http.client.HTTPException):
        return "other", None
    finally:
        conn.close()


def serve(root: Path, state: Path, port: int = PORT):
    instance = uuid.uuid4().hex
    if published_file(root, "/") is None:
        raise RuntimeError("未找到可用的论文书架首页，请先发布论文并重建书架。")
    with ShelfServer(root, port, instance) as server:
        state.mkdir(mode=0o700, parents=True, exist_ok=True)
        record = state / "instance"
        request = state / f"stop-{instance}"
        temp = state / f"instance-{instance}.tmp"
        try:
            temp.write_text(instance, encoding="ascii")
            os.replace(temp, record)
            server.timeout = 0.25
            while not request.is_file():
                server.handle_request()
        finally:
            if read_instance(state) == instance:
                record.unlink(missing_ok=True)
            temp.unlink(missing_ok=True)
            request.unlink(missing_ok=True)


def launch(open_browser: bool):
    state = runtime_dir()
    current, _ = probe(state)
    if current == "other":
        raise RuntimeError(f"端口{PORT}被其他程序占用。未打开网页、未终止该程序，也不会更换端口。")
    if current == "free":
        if not (ROOT/"templates/desk.html").is_file():
            raise RuntimeError("工作台模板不完整，请修复安装。")
        options = ({"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True})
        child = subprocess.Popen([sys.executable, "-X", "utf8", str(Path(__file__).resolve()), "_serve"],
                                 cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, **options)
        for _ in range(140):
            current, _ = probe(state)
            if current == "ours":
                break
            if child.poll() is not None:
                raise RuntimeError(f"书架未能启动，请检查端口{PORT}与当前用户的本地状态目录。")
            time.sleep(0.1)
        else:
            raise RuntimeError("未能确认固定端口上运行的是本书架，未打开网页。")
    print(f"论文书架：{URL}")
    if open_browser and not webbrowser.open(URL):
        print("浏览器未自动打开，请在浏览器中打开以上地址。")


def stop(state: Path, port: int = PORT):
    current, instance = probe(state, port)
    if current == "other":
        raise RuntimeError(f"端口{port}不属于本书架，不会终止任何程序。")
    if current == "free":
        print("论文书架未运行。")
        return
    # Local-only stop signal, scoped to this launch. Never kill a process using a stored PID.
    (state / f"stop-{instance}").touch()
    for _ in range(40):
        time.sleep(0.1)
        if probe(state, port) != ("ours", instance):
            print("论文书架已停止。")
            return
    raise RuntimeError("书架尚未确认停止。")


def main(argv=None):
    parser = argparse.ArgumentParser(description="固定地址的Paper Studio本机服务")
    sub = parser.add_subparsers(dest="action", required=True)
    sub.add_parser("start", help="启动或复用固定端口").add_argument("--no-browser", action="store_true")
    sub.add_parser("stop", help="仅停止本书架")
    sub.add_parser("status", help="检查端口是否属于本书架")
    sub.add_parser("_serve", help=argparse.SUPPRESS)
    args = parser.parse_args(argv)
    try:
        if args.action == "_serve":
            from paperstudio.webapp import serve as serve_app
            serve_app(ROOT, runtime_dir(),PORT)
        elif args.action == "start":
            launch(not args.no_browser)
        elif args.action == "stop":
            stop(runtime_dir())
        else:
            current, _ = probe(runtime_dir())
            print({"ours": f"论文书架正在运行：{URL}", "free": "论文书架未运行。",
                   "other": f"端口{PORT}由其他程序占用。"}[current])
            return {"ours": 0, "free": 1, "other": 2}[current]
    except (OSError, RuntimeError) as err:
        print(err, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
