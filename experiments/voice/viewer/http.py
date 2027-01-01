"""Local HTTP transport. One serialized live editing session per instance."""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from threading import RLock
from urllib.parse import parse_qs, urlsplit
from zipfile import BadZipFile

from . import HERE, Studio, material
from .field import Field

FILES = {
    "/": ("index.html", "text/html"),
    "/studio.css": ("studio.css", "text/css"),
    "/surface.js": ("surface.js", "text/javascript"),
    "/section.js": ("section.js", "text/javascript"),
    "/studio.js": ("studio.js", "text/javascript"),
    "/light.frag": ("light.frag", "text/plain"),
}


class StudioServer(ThreadingHTTPServer):
    studio: Studio | None
    opening: dict
    field: Field | None = None


def server(studio, address=("127.0.0.1", 8723)):
    lock = RLock()

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, format, *args):
            pass

        def respond(self, data, code=200, mime="application/json"):
            if mime == "application/json":
                data = json.dumps(data, allow_nan=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            url = urlsplit(self.path)
            if url.path in FILES:
                filename, mime = FILES[url.path]
                return self.respond((HERE / filename).read_bytes(), mime=mime+"; charset=utf-8")
            q = parse_qs(url.query)
            try:
                if url.path == "/api/material" and "field" in q:
                    # Immutable full-width bands, independent of the edit lock.
                    field = service.field
                    if not field or int(q["version"][0]) != field.snapshot["version"]:
                        return self.respond({"error": "Different material. Reload the page"}, 409)
                    rect = tuple(map(int, q["rect"][0].split(",")))
                    return self.respond(field.read(rect), mime="application/octet-stream")
                with lock:
                    studio = service.studio
                    field = service.field
                    if studio is None:
                        if url.path == "/api/state":
                            if field:
                                return self.respond(dict(field.snapshot, replay=service.opening))
                            return self.respond({"opening": service.opening})
                        return self.respond({"error": "The panel is still opening"}, 503)
                    if url.path == "/api/state":
                        return self.respond(dict(studio.state(), verified=bool(field)))
                    if url.path == "/api/probe":
                        result = studio.probe((float(q["x"][0]), float(q["y"][0])), "original" in q)
                        return self.respond(result)
                    if url.path == "/api/last.json" and studio.saved:
                        return self.respond(studio.saved.read_bytes(), mime="application/json; charset=utf-8")
                    if url.path == "/api/transfer.zip" and studio.route:
                        return self.respond(studio.route_archive(), mime="application/zip")
                    if url.path != "/api/material":
                        return self.respond({"error": "Unknown route"}, 404)
                    if int(q["version"][0]) != studio.version:
                        return self.respond({"error": "Newer edit detected. Reload the page"}, 409)
                    rect = tuple(map(int, q["rect"][0].split(",")))
                    p = studio.origin if "original" in q else studio.live
                    chunk = material(p, rect, studio.tube)
                return self.respond(chunk, mime="application/octet-stream")
            except (ValueError, KeyError, TypeError, RuntimeError, BadZipFile) as exc:
                self.respond({"error": str(exc)}, 400)
            except (BrokenPipeError, ConnectionResetError):
                pass

        def do_POST(self):
            try:
                if (urlsplit(self.path).path != "/api/edit"
                        or self.headers.get("Content-Type") != "application/json"
                        or self.headers.get("X-Voice") != "edit"
                        or self.headers.get("Sec-Fetch-Site", "same-origin") != "same-origin"):
                    self.close_connection = True
                    return self.respond({"error": "Local edits only"}, 403)
                n = int(self.headers.get("Content-Length", 0))
                if not 0 < n <= 65536:
                    self.close_connection = True
                    return self.respond({"error": "Invalid request length"}, 413)
                command = json.loads(self.rfile.read(n))
                with lock:
                    studio = service.studio
                    if studio is None:
                        return self.respond({"error": "The panel is still opening"}, 503)
                    result = studio.command(command)
                self.respond(result)
            except (ValueError, KeyError, TypeError, RuntimeError, OSError) as exc:
                self.respond({"error": str(exc)}, 400)

    service = StudioServer(address, Handler)
    service.studio = studio
    service.opening = {"label": "Opening the panel"}
    return service
