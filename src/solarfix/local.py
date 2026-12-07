import argparse
import json
import logging
from decimal import Decimal
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from solarfix.app import PreviewApp, envelope
from solarfix.contracts import MAX_BODY, ROOT, encode_json

log = logging.getLogger("solarfix.preview")


class PreviewHandler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".webp": "image/webp"}

    def __init__(self, *args, app: PreviewApp, **kwargs):
        self.app = app
        super().__init__(*args, directory=str(ROOT / "web/dist"), **kwargs)

    def log_message(self, *_):
        pass

    def list_directory(self, _):
        self.send_error(404)
        return None

    def end_headers(self):
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' blob: data:; object-src 'none'; frame-ancestors 'none'")
        super().end_headers()

    def do_POST(self):
        if self.path not in ("/diagnose", "/chat"):
            self._send_json(404, envelope("en", "invalid_request", "invalid_request"))
            return
        host = self.headers.get("Host")
        request_origin = self.headers.get("Origin")
        loopback_hosts = (f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}")
        if host not in loopback_hosts or (request_origin and request_origin != f"http://{host}"):
            self._send_json(403, envelope("en", "invalid_request", "invalid_request"))
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if size < 1 or size > MAX_BODY or self.headers.get_content_type() != "application/json":
                raise ValueError
            self.connection.settimeout(10)
            body = json.loads(self.rfile.read(size).decode("utf-8"), parse_float=Decimal, parse_constant=_invalid_number)
        except (UnicodeError, ValueError, TimeoutError, RecursionError):
            self._send_json(400, envelope("en", "invalid_request", "invalid_request"))
            return
        try:
            status, response = self.app.handle(self.path, body)
            content = encode_json(response)
        except Exception:
            log.error("route=%s status=internal_error", self.path)
            self._send_json(503, envelope("en", "unavailable", "temporarily_unavailable"))
            return
        log.info("route=%s status=%s", self.path, response["status"])
        self._send_json(status, response, content)

    def _send_json(self, status: int, data: dict, content: bytes | None = None):
        content = content if content is not None else encode_json(data)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        try:
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass


def _invalid_number(_):
    raise ValueError("Non-finite JSON number")


def main():
    parser = argparse.ArgumentParser(description="Run the fixture-backed SolarFix preview on loopback.")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if not (ROOT / "web/dist/index.html").is_file():
        parser.error("Build the web app with npm run build --prefix web first.")
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    with ThreadingHTTPServer(("127.0.0.1", args.port), partial(PreviewHandler, app=PreviewApp())) as server:
        print(f"SolarFix local preview at http://127.0.0.1:{server.server_port}", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
