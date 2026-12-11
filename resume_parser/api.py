"""Small local JSON API implemented with Python's standard library."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import base64
import json

from .parser import ResumeParseError, parse_resume

MAX_BODY = 15 * 1024 * 1024


class ResumeAPIHandler(BaseHTTPRequestHandler):
    def _json(self, status: int, payload: dict) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/health":
            self._json(200, {"status": "ok", "service": "resume-parser"})
        else:
            self._json(404, {"error": "Endpoint not found"})

    def do_POST(self):
        if self.path != "/api/parse":
            self._json(404, {"error": "Endpoint not found"})
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0 or length > MAX_BODY:
                raise ResumeParseError("Request must contain a file and be under 15 MB.")
            request = json.loads(self.rfile.read(length))
            filename = request["filename"]
            content = base64.b64decode(request["content_base64"], validate=True)
            result = parse_resume(filename, content)
            self._json(200, {"result": result})
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            self._json(400, {"error": str(exc) or "Invalid request"})

    def log_message(self, fmt, *args):
        return


def serve(host: str = "127.0.0.1", port: int = 8765) -> None:
    server = ThreadingHTTPServer((host, port), ResumeAPIHandler)
    print(f"Resume Parser API listening on http://{host}:{port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nAPI stopped.")
    finally:
        server.server_close()


if __name__ == "__main__":
    serve()
