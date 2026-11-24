"""Local servers, this machine only. Sample data; nothing leaves the machine.

- The page: site/ on http://127.0.0.1:8765
- The listener: POST http://127.0.0.1:8766/hooks with the two signature headers and the raw event body. It answers with
  the listener's status code and a small JSON answer (202 accepted, 200 already done, 409 in progress, 401 refused).
"""
import functools
import http.server
import pathlib

HERE = pathlib.Path(__file__).resolve().parent
PORT = 8765


class Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


LISTEN_PORT = 8766


def listener_handler(listener):
    import json

    import hooks

    class Hook(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def do_POST(self):
            if self.path != "/hooks":
                self.send_error(404)
                return
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            hdrs = {hooks.TS_HEADER: self.headers.get(hooks.TS_HEADER, ""), hooks.SIG_HEADER: self.headers.get(hooks.SIG_HEADER, "")}
            status, answer = listener.receive(hdrs, body)
            out = json.dumps(answer).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(out)))
            self.end_headers()
            self.wfile.write(out)
    return Hook


def listen(make_listener, port=LISTEN_PORT):
    """One listener for the life of the server, so a delivery that arrives while an event is being worked on sees it."""
    httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), listener_handler(make_listener()))
    return httpd


def main(port=PORT):
    handler = functools.partial(Quiet, directory=str(HERE / "site"))
    with http.server.ThreadingHTTPServer(("127.0.0.1", port), handler) as httpd:
        print(f"Week One on http://127.0.0.1:{port}/  (Ctrl+C to stop)")
        httpd.serve_forever()


if __name__ == "__main__":
    main()
