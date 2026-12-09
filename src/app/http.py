# Minimal asyncio HTTP/1.1 server: routing with <params>, JSON helpers and
# chunked static file serving. Small enough for MicroPython.
import json

from .compat import asyncio

MAX_BODY = 8192
MAX_HEADERS = 40  # header lines per request; more is refused (memory)
MAX_LINE = 2048  # bytes per request/header line
REASONS = {
    200: "OK",
    204: "No Content",
    302: "Found",
    400: "Bad Request",
    401: "Unauthorized",
    403: "Forbidden",
    404: "Not Found",
    405: "Method Not Allowed",
    413: "Payload Too Large",
    500: "Internal Server Error",
}
MIME = {
    "html": "text/html; charset=utf-8",
    "css": "text/css",
    "js": "application/javascript",
    "json": "application/json",
    "svg": "image/svg+xml",
    "ico": "image/x-icon",
    "png": "image/png",
    "txt": "text/plain",
}


class HTTPError(Exception):
    def __init__(self, status, message=""):
        super().__init__(message)
        self.status = status
        self.message = message or REASONS.get(status, "")


class Request:
    def __init__(self, method, path, query, headers, body, peer):
        self.method = method
        self.path = path
        self.query = query
        self.headers = headers
        self.body = body
        self.peer = peer
        self.params = {}

    def json(self):
        if not self.body:
            return {}
        try:
            return json.loads(self.body)
        except Exception:
            raise HTTPError(400, "invalid JSON body")

    @property
    def host(self):
        return self.headers.get("host", "").split(":")[0]


class Response:
    def __init__(self, body=b"", status=200, ctype="text/plain", headers=None):
        if isinstance(body, str):
            body = body.encode()
        self.body = body
        self.status = status
        self.ctype = ctype
        self.headers = headers or {}


class File:
    def __init__(self, path, ctype=None, cache=True):
        self.path = path
        self.ctype = ctype or MIME.get(path.rsplit(".", 1)[-1], "application/octet-stream")
        self.cache = cache


def redirect(location):
    return Response(b"", 302, headers={"Location": location, "Cache-Control": "no-store"})


def _unquote(s):
    s = s.replace("+", " ")
    if "%" not in s:
        return s
    parts = s.split("%")
    out = bytearray(parts[0].encode())
    for p in parts[1:]:
        try:
            out.append(int(p[:2], 16))
            out += p[2:].encode()
        except ValueError:
            out += ("%" + p).encode()
    return out.decode("utf-8", "ignore")


def _parse_query(qs):
    q = {}
    for kv in qs.split("&"):
        if not kv:
            continue
        k, _, v = kv.partition("=")
        q[_unquote(k)] = _unquote(v)
    return q


class Server:
    def __init__(self):
        self.routes = []  # (method, [segments], handler)
        self.before = None  # optional hook(req) -> Response|None
        self.default_headers = {}
        self.extra_headers = None  # optional hook(req) -> dict of headers for that response

    def route(self, method, path):
        segs = [s for s in path.split("/") if s]

        def deco(fn):
            self.routes.append((method, segs, fn))
            return fn

        return deco

    def _match(self, method, path):
        segs = [s for s in path.split("/") if s]
        allowed = False
        for m, pattern, fn in self.routes:
            if len(pattern) != len(segs):
                continue
            params = {}
            ok = True
            for p, s in zip(pattern, segs):
                if p.startswith("<"):
                    params[p[1:-1]] = s
                elif p != s:
                    ok = False
                    break
            if not ok:
                continue
            if m == method or m == "*":
                return fn, params
            allowed = True
        return (None, 405) if allowed else (None, 404)

    async def _write(self, w, data):
        w.write(data)
        await w.drain()

    async def _send(self, w, res, head_only=False, extra=None):
        if isinstance(res, File):
            await self._send_file(w, res, head_only)
            return
        if isinstance(res, (dict, list)):
            res = Response(json.dumps(res), ctype="application/json")
        elif isinstance(res, tuple):  # (status, payload)
            status, payload = res
            res = Response(
                json.dumps(payload) if isinstance(payload, (dict, list)) else payload,
                status,
                "application/json" if isinstance(payload, (dict, list)) else "text/plain",
            )
        elif res is None:
            res = Response(b"", 204)
        hdr = "HTTP/1.1 %d %s\r\nContent-Type: %s\r\nContent-Length: %d\r\nConnection: close\r\n" % (
            res.status,
            REASONS.get(res.status, "OK"),
            res.ctype,
            len(res.body),
        )
        for k, v in self.default_headers.items():
            hdr += "%s: %s\r\n" % (k, v)
        if extra:
            for k, v in extra.items():
                hdr += "%s: %s\r\n" % (k, v)
        for k, v in res.headers.items():
            hdr += "%s: %s\r\n" % (k, v)
        await self._write(w, (hdr + "\r\n").encode())
        if res.body and not head_only:
            # Chunked so large (frozen, in-flash) bodies aren't copied into RAM at once.
            mv = memoryview(res.body)
            for i in range(0, len(mv), 2048):
                await self._write(w, mv[i : i + 2048])

    async def _send_file(self, w, f, head_only):
        import os

        try:
            size = os.stat(f.path)[6]
        except OSError:
            await self._send(w, Response("not found", 404))
            return
        hdr = "HTTP/1.1 200 OK\r\nContent-Type: %s\r\nContent-Length: %d\r\nConnection: close\r\nCache-Control: %s\r\n\r\n" % (
            f.ctype,
            size,
            "max-age=300" if f.cache else "no-store",
        )
        await self._write(w, hdr.encode())
        if head_only:
            return
        buf = bytearray(1024)
        with open(f.path, "rb") as fh:
            while True:
                n = fh.readinto(buf)
                if not n:
                    break
                await self._write(w, buf[:n] if n < len(buf) else buf)

    async def handle(self, r, w):
        try:
            try:
                peer = w.get_extra_info("peername")
            except Exception:
                peer = None
            try:
                line = await asyncio.wait_for(r.readline(), 10)
            except Exception:
                return
            if not line:
                return
            try:
                method, target, _ = line.decode().split(" ", 2)
            except ValueError:
                await self._send(w, Response("bad request", 400))
                return
            if len(line) > MAX_LINE:
                await self._send(w, Response("request line too long", 400))
                return
            headers = {}
            while True:
                h = await asyncio.wait_for(r.readline(), 10)
                if not h or h == b"\r\n":
                    break
                if len(headers) >= MAX_HEADERS or len(h) > MAX_LINE:
                    await self._send(w, Response("headers too large", 400))
                    return
                k, _, v = h.decode().partition(":")
                headers[k.strip().lower()] = v.strip()
            try:
                n = int(headers.get("content-length", 0) or 0)
            except ValueError:
                n = -1
            if n < 0:
                await self._send(w, Response("bad content-length", 400))
                return
            if n > MAX_BODY:
                await self._send(w, Response("too large", 413))
                return
            body = await r.readexactly(n) if n else b""
            path, _, qs = target.partition("?")
            req = Request(method, _unquote(path), _parse_query(qs), headers, body, peer)
            head = method == "HEAD"
            try:
                res = None
                if self.before:
                    res = self.before(req)
                if res is None:
                    fn, params = self._match("GET" if head else method, req.path)
                    if fn is None:
                        raise HTTPError(params)
                    req.params = params
                    res = fn(req)
                    if hasattr(res, "send"):  # coroutine (MicroPython generator / CPython coroutine)
                        res = await res
            except HTTPError as e:
                res = (e.status, {"error": e.message})
            except Exception as e:
                print("http: handler error:", repr(e))
                res = (500, {"error": str(e)})
            extra = None
            if self.extra_headers:
                try:
                    extra = self.extra_headers(req)
                except Exception:
                    extra = None
            await self._send(w, res, head, extra)
        except Exception as e:
            print("http: connection error:", repr(e))
        finally:
            try:
                w.close()
                await w.wait_closed()
            except Exception:
                pass

    async def start(self, port, host="0.0.0.0"):
        srv = await asyncio.start_server(self.handle, host, port, backlog=8)
        print("http: listening on port", port)
        return srv
