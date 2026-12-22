"""Loopback-only bridge for published paper readers (Windows CurrentUser DPAPI)."""

import argparse
import ctypes
import getpass
import http.client
import json
import os
from pathlib import Path
import secrets
import select
import socket
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from ctypes import wintypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


UPSTREAM = "api.openai.com"
PATHS = {"/v1/models": "GET", "/v1/responses": "POST"}
BODY_LIMIT = 4 * 1024 * 1024
TEXT_LIMIT = 512 * 1024
OUTPUT_LIMIT = 12 * 1024 * 1024
IDLE_SECONDS = 2 * 3600
SESSION_SECONDS = 8 * 3600
REQUEST_SECONDS = 300
PAPER_FUNCTIONS = {"read_paper", "find_paper"}
INCLUDE_FIELDS = {"web_search_call.action.sources", "reasoning.encrypted_content"}


class Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.c_void_p)]


def dpapi(value, *, protect):
    if os.name != "nt":
        raise OSError("密钥存储需要 Windows。")
    crypt = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    fn = crypt.CryptProtectData if protect else crypt.CryptUnprotectData
    ptr = ctypes.POINTER(Blob)
    fn.argtypes = [ptr, wintypes.LPCWSTR if protect else ctypes.c_void_p, ptr,
                   ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, ptr]
    fn.restype = wintypes.BOOL
    kernel.LocalFree.argtypes = [ctypes.c_void_p]
    kernel.LocalFree.restype = ctypes.c_void_p
    raw = ctypes.create_string_buffer(value, len(value))
    src, dst = Blob(len(value), ctypes.addressof(raw)), Blob()
    try:
        if not fn(ctypes.byref(src), None, None, None, None, 1, ctypes.byref(dst)):
            raise OSError("Windows 无法处理当前账户的加密密钥。")
        return ctypes.string_at(dst.data, dst.size)
    finally:
        ctypes.memset(raw, 0, len(value))
        if dst.data:
            ctypes.memset(dst.data, 0, dst.size)
            kernel.LocalFree(dst.data)


def key_path():
    base = os.environ.get("LOCALAPPDATA")
    if not base:
        raise OSError("找不到当前 Windows 用户的本地应用数据目录。")
    return Path(base) / "PaperStudio" / "direct-openai-v1.dpapi"


def checked_key(value):
    if not (1 <= len(value) <= 4096) or not all(33 <= ord(c) <= 126 for c in value):
        raise ValueError("请输入有效的 API 密钥（不能含空格或控制字符）。")
    return value


def set_key(path):
    if sys.stdin.isatty():
        value = getpass.getpass("请输入 api.openai.com 的 API 密钥（输入不回显）：")
    else:
        value = sys.stdin.buffer.read(4099).rstrip(b"\r\n").decode("utf-8")
    encrypted = dpapi(checked_key(value).encode("ascii"), protect=True)
    del value
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = tmp.name
        try:
            tmp.write(encrypted)
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            tmp.close()
            os.unlink(name)
            raise
    try:
        os.replace(name, path)
    finally:
        Path(name).unlink(missing_ok=True)
    print("密钥已由 Windows 为当前用户加密保存。")


def load_key(path):
    with path.open("rb") as handle:
        blob = handle.read(32769)
    if not (0 < len(blob) <= 32768):
        raise ValueError("密钥文件无效，请重新设置。")
    return checked_key(dpapi(blob, protect=False).decode("utf-8"))


def valid_tool(defn, *, declaration):
    if not isinstance(defn, dict):
        return False
    if defn.get("type") == "web_search":
        return defn.keys() <= ({"type", "search_context_size", "filters", "user_location",
                                "external_web_access"} if declaration else {"type"})
    allowed = {"type", "name", "parameters", "description", "strict"} if declaration else {"type", "name"}
    return (defn.get("type") == "function" and isinstance(defn.get("name"), str)
            and defn["name"] in PAPER_FUNCTIONS and defn.keys() <= allowed)


def ask_content(prompt, images):
    """Only locally re-encoded in-memory images; never fetch URLs from a prompt."""
    if not isinstance(images,list) or len(images)>3:
        raise ValueError('每次最多添加3张图片。')
    if not images:return prompt
    import base64, io
    from PIL import Image
    parts=[{'type':'input_text','text':prompt}]
    prefix='data:image/jpeg;base64,'
    for data in images:
        if not isinstance(data,str) or len(data)>1000000 or not data.startswith(prefix):
            raise ValueError('请重新选择本地图片。')
        try:
            buf=base64.b64decode(data[len(prefix):],validate=True)
            with Image.open(io.BytesIO(buf),formats=('JPEG',)) as image:
                if max(image.size)>1800 or not buf.endswith(b'\xff\xd9'):raise ValueError
                image.verify()
        except (ValueError,OSError,Image.DecompressionBombError):
            raise ValueError('图片无效或尺寸过大。') from None
        parts.append({'type':'input_image','image_url':data})
    return parts


def valid_payload(payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("model"), str):
        return False
    if not isinstance(payload.get("input"), (str, list)) or not payload.keys() <= {
        "model", "input", "instructions", "max_output_tokens", "stream", "store", "reasoning",
        "text", "temperature", "top_p", "tools", "tool_choice", "include", "parallel_tool_calls",
    }:
        return False
    images=[]
    if isinstance(payload['input'],list):
        for item in payload['input']:
            if not isinstance(item,dict) or item.get('type')=='input_image':return False
            content=item.get('content')
            if not isinstance(content,list):continue
            for part in content:
                if not isinstance(part,dict):return False
                if part.get('type')=='input_image':
                    if item.get('role')!='user' or set(part)!={'type','image_url'}:return False
                    images.append(part['image_url'])
    if images:
        try:ask_content('',images)
        except ValueError:return False
    if len(json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode('utf8'))-sum(map(len,images))>TEXT_LIMIT:
        return False
    tools = payload.get("tools", [])
    include = payload.get("include", [])
    if (not isinstance(tools, list) or len(tools) > 3 or
            not all(valid_tool(item, declaration=True) for item in tools) or
            not isinstance(include, list) or
            not all(isinstance(item, str) and item in INCLUDE_FIELDS for item in include)):
        return False
    choice = payload.get("tool_choice", "auto")
    if isinstance(choice, str):
        return choice in {"none", "auto", "required"}
    if valid_tool(choice, declaration=False):
        return True
    if isinstance(choice, dict) and choice.get("type") == "allowed_tools":
        selected = choice.get("tools")
        return (choice.keys() <= {"type", "mode", "tools"} and choice.get("mode") in ("required", "auto")
                and isinstance(selected, list) and 0 < len(selected) <= 3
                and all(valid_tool(item, declaration=False) for item in selected))
    return False


class Bridge(ThreadingHTTPServer):
    allow_reuse_address = False
    daemon_threads = True

    def __init__(self, key):
        self.token = secrets.token_urlsafe(32)
        self.key = key
        self.started = self.active = time.monotonic()
        self.workers = threading.BoundedSemaphore(16)
        self.outbound = threading.BoundedSemaphore(4)
        super().__init__(("127.0.0.1", 0), Handler)
        self.authority = f"127.0.0.1:{self.server_port}"

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def process_request(self, request, address):
        if not self.workers.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.workers.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.workers.release()

    def handle_error(self, request, client_address):
        # Do not write tracebacks, headers, prompts, or upstream error details.
        pass


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "ForTy"
    sys_version = ""
    timeout = 10

    def log_message(self, *_args):
        pass

    def one(self, name):
        vals = self.headers.get_all(name, [])
        return vals[0] if len(vals) == 1 else ""

    def headers_for(self, code, kind, *, length=None, chunked=False):
        self.send_response(code)
        if kind:
            self.send_header("Content-Type", kind)
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Connection", "close")
        if length is not None:
            self.send_header("Content-Length", str(length))
        if chunked:
            self.send_header("Transfer-Encoding", "chunked")
        if self.one("Origin") == "null" and self.one("Host") == self.server.authority:
            self.send_header("Access-Control-Allow-Origin", "null")
            self.send_header("Vary", "Origin")
        self.close_connection = True

    def problem(self, code, message):
        data = json.dumps({"error": {"message": message}}, ensure_ascii=False).encode()
        self.headers_for(code, "application/json; charset=utf-8", length=len(data))
        self.end_headers()
        self.wfile.write(data)

    def allowed_origin(self):
        if self.one("Host") != self.server.authority or self.one("Origin") != "null":
            self.problem(403, "仅允许由本机启动的阅读器访问。")
            return False
        if self.path not in PATHS:
            self.problem(404, "未知接口。")
            return False
        return True

    def do_OPTIONS(self):
        if not self.allowed_origin():
            return
        requested = {h.strip().lower() for h in self.one("Access-Control-Request-Headers").split(",")}
        if (self.one("Access-Control-Request-Method") != PATHS[self.path] or
                "x-forty-token" not in requested or
                not requested <= {"x-forty-token", "content-type"}):
            self.problem(403, "不支持的预检请求。")
            return
        self.headers_for(204, None)
        self.send_header("Access-Control-Allow-Methods", PATHS[self.path])
        self.send_header("Access-Control-Allow-Headers", "X-ForTy-Token, Content-Type")
        if self.one("Access-Control-Request-Private-Network") == "true":
            self.send_header("Access-Control-Allow-Private-Network", "true")
        self.end_headers()

    def do_GET(self):
        self.serve_api()

    def do_POST(self):
        self.serve_api()

    def serve_api(self):
        if not self.allowed_origin():
            return
        token = self.one("X-ForTy-Token")
        if not token.isascii() or not secrets.compare_digest(token, self.server.token):
            self.problem(403, "阅读器会话已失效，请重新双击启动问读。")
            return
        if self.command != PATHS[self.path]:
            self.problem(405, "不支持的请求方法。")
            return
        if self.headers.get_all("Transfer-Encoding"):
            self.problem(400, "不支持分块上传。")
            return
        body = None
        if self.command == "POST":
            if self.one("Content-Type").partition(";")[0].strip().lower() != "application/json":
                self.problem(415, "请求必须是 JSON。")
                return
            raw_len = self.one("Content-Length")
            if not raw_len.isascii() or not raw_len.isdecimal() or len(raw_len) > 12:
                self.problem(400, "请求长度无效。")
                return
            length = int(raw_len)
            if not 0 < length <= BODY_LIMIT:
                self.problem(413, "问题或上下文过长，请缩短后重试。")
                return
            try:
                body = self.rfile.read(length)
                if len(body) != length:
                    return
                payload = json.loads(body.decode("utf-8"))
                if not valid_payload(payload):
                    raise ValueError
                body = json.dumps(payload, ensure_ascii=True, allow_nan=False,
                                  separators=(",", ":")).encode("ascii")
            except (ValueError, RecursionError):
                self.problem(400, "问读请求格式无效。")
                return
        elif self.one("Content-Length") not in ("", "0"):
            self.problem(400, "此操作不接受请求正文。")
            return
        if not self.server.outbound.acquire(blocking=False):
            self.problem(429, "本机正在处理其他问读请求，请稍后重试。")
            return
        self.server.active = time.monotonic()
        try:
            self.forward(body)
        finally:
            self.server.active = time.monotonic()
            self.server.outbound.release()

    def forward(self, body):
        # HTTPConnection does not follow redirects or use environment proxy settings.
        conn = http.client.HTTPSConnection(UPSTREAM, 443, timeout=15)
        upstream = None
        stop = threading.Event()
        sent = False
        try:
            conn.connect()
            wire = conn.sock
            wire.settimeout(90)
            deadline = time.monotonic() + REQUEST_SECONDS

            def cancel_on_disconnect():
                while not stop.is_set():
                    try:
                        ready, _, _ = select.select([self.connection], [], [], 0.25)
                        if not ready and time.monotonic() < deadline:
                            continue
                    except (OSError, ValueError):
                        pass
                    if not stop.is_set():
                        try:
                            wire.shutdown(socket.SHUT_RDWR)
                        except OSError:
                            pass
                    break

            threading.Thread(target=cancel_on_disconnect, daemon=True).start()
            headers = {"Authorization": "Bearer " + self.server.key, "Accept-Encoding": "identity",
                       "Accept": "application/json" if body is None else "text/event-stream, application/json"}
            if body is not None:
                headers["Content-Type"] = "application/json"
            conn.request(self.command, self.path, body, headers)
            upstream = conn.getresponse()
            status = upstream.status
            if not 200 <= status < 300:
                if not 400 <= status <= 599:
                    self.problem(502, "上游返回了未允许的响应或重定向。")
                    return
                explain = {401: "上游拒绝了密钥。请用「更换密钥」更新后重新启动问读。",
                           403: "密钥没有当前操作的权限。",
                           404: "上游未找到接口或模型，请检查当前模型是否可用。",
                           429: "上游配额或请求频率受限，请稍后重试。"}
                self.problem(status, explain.get(status, f"上游请求失败（HTTP {status}）。"))
                return
            mime = upstream.headers.get_content_type()
            if (mime not in {"text/event-stream", "application/json"} or
                    upstream.getheader("Content-Encoding", "identity").lower() != "identity"):
                self.problem(502, "上游返回了不支持的数据格式。")
                return
            self.headers_for(status, mime + "; charset=utf-8", chunked=True)
            self.end_headers()
            sent = True
            size = 0
            while True:
                # One underlying read only: never wait for an entire buffer of SSE deltas.
                piece = upstream.read1(16384)
                if not piece:
                    if upstream.length not in (None, 0):
                        return
                    break
                size += len(piece)
                if size > OUTPUT_LIMIT:
                    return
                self.wfile.write(f"{len(piece):x}\r\n".encode() + piece + b"\r\n")
                self.wfile.flush()
            self.wfile.write(b"0\r\n\r\n")
        except (OSError, http.client.HTTPException):
            if not sent:
                self.problem(502, "无法连接问读上游，或请求已中断。")
        finally:
            stop.set()
            if upstream is not None:
                upstream.close()
            conn.close()


def open_reader(uri):
    # A file association may resolve a fragmented file:/// URI as a filename.
    # Send the intact URI to the user's registered HTTPS browser instead.
    shell = ctypes.WinDLL("shlwapi")
    query = shell.AssocQueryStringW
    query.argtypes = [wintypes.DWORD, wintypes.DWORD, wintypes.LPCWSTR,
                      wintypes.LPCWSTR, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    query.restype = ctypes.c_long
    n = wintypes.DWORD(32768)
    buf = ctypes.create_unicode_buffer(n.value)
    if query(0x1000, 2, "https", "open", buf, ctypes.byref(n)) == 0 and Path(buf.value).is_file():
        try:
            subprocess.Popen([buf.value, uri], stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return True
        except OSError:
            pass
    return webbrowser.open_new_tab(uri)


def launch(path, page):
    if page.parent.name=="published":
        from .workspace import permitted
        permitted(page.parent.parent.name)
    if not page.is_file():
        raise FileNotFoundError()
    if not path.is_file():
        if not sys.stdin.isatty():
            raise ValueError("密钥尚未设置。请运行更换密钥入口。")
        set_key(path)
    with Bridge(load_key(path)) as server:
        server.timeout = 0.5
        uri = f"{page.as_uri()}#forty-ai={server.server_port}.{server.token}"
        if not open_reader(uri):
            print("未能打开浏览器，请检查 Windows 默认浏览器。", file=sys.stderr)
            return 1
        print("问读已启动。请在浏览器中阅读，并保持本窗口开启；按 Ctrl+C 可结束。")
        while time.monotonic() - server.active < IDLE_SECONDS and time.monotonic() - server.started < SESSION_SECONDS:
            if page.parent.name=="published":
                from .workspace import private
                if private(page.parent.parent.name):break
            server.handle_request()
        print("本次问读会话已到期；重新双击即可继续。")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--set-key", action="store_true", help="安全设置或替换 API 密钥")
    parser.add_argument("paper", nargs="?")
    args = parser.parse_args()
    path = key_path()
    if args.set_key:
        set_key(path)
        return 0
    if not path.is_file():
        print("首次使用问读，需要设置 API 密钥。密钥仅以 Windows 当前用户加密形式保存。")
        if not sys.stdin.isatty():
            print("请双击「更换密钥.cmd」或在终端使用 --set-key。", file=sys.stderr)
            return 1
        set_key(path)
    if not args.paper:parser.error("请输入论文ID")
    from .core import archive
    return launch(path,archive(args.paper)/"published/reader.html")


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n已关闭。")
    except (OSError, ValueError, EOFError):
        print("操作失败。请确认 HTML、密钥与 Windows 用户目录可用，必要时重新设置密钥。", file=sys.stderr)
        sys.exit(1)
