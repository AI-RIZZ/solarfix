import json
from functools import partial
from http.server import ThreadingHTTPServer
from threading import Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from evals.run import request_for
from solarfix.app import PreviewApp
from solarfix.local import PreviewHandler


def test_http_returns_json_and_keeps_private_input_out_of_logs(caplog):
    handler = partial(PreviewHandler, app=PreviewApp())
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/diagnose"
            payload = request_for(location="Rumah Bada, resident@example.test")
            body = json.dumps(payload).encode("utf-8")
            request = Request(url, data=body, headers={"Content-Type": "application/json"})
            with caplog.at_level("INFO", logger="solarfix.preview"):
                with urlopen(request, timeout=3) as reply:
                    assert reply.headers["Cache-Control"] == "no-store"
                    assert json.load(reply)["energy_check"]["total_wh"] == 3470
            assert "route=/diagnose status=complete" in caplog.text
            assert "resident@example.test" not in caplog.text
            request.add_header("Origin", "https://example.test")
            try:
                urlopen(request, timeout=3)
            except HTTPError as error:
                assert error.code == 403
                assert json.load(error)["status"] == "invalid_request"
            else:
                raise AssertionError("Cross-origin POST was accepted")
        finally:
            server.shutdown()
            worker.join(timeout=3)
