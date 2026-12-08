"""Minimal HTTP server for a plugin: JSON routes on 127.0.0.1:SOLUMIA_PORT (only the host reaches
it; the app goes through the host proxy)."""

import json
import os
from collections.abc import Callable
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlparse

from solumia_sdk.client import PlatformApi, PlatformError

Handler = Callable[["Request"], Any]


@dataclass
class Request:
    method: str
    path: str
    query: dict[str, str]
    body: bytes

    def json(self) -> Any:
        return json.loads(self.body or b"null")


class Plugin:
    def __init__(self) -> None:
        self.routes: dict[tuple[str, str], Handler] = {}
        self.data_dir = os.environ.get("SOLUMIA_DATA", ".")
        self._api: PlatformApi | None = None

    @property
    def api(self) -> PlatformApi:
        if self._api is None:
            self._api = PlatformApi()
        return self._api

    def route(self, method: str, path: str) -> Callable[[Handler], Handler]:
        return _Register(self, method.upper(), path).add

    def get(self, path: str) -> Callable[[Handler], Handler]:
        return self.route("GET", path)

    def post(self, path: str) -> Callable[[Handler], Handler]:
        return self.route("POST", path)

    def handle(self, request: Request) -> tuple[int, Any]:
        handler = self.routes.get((request.method, request.path))
        if handler is None:
            return 404, {"error": {"message": "Route not found", "type": "error"}}
        try:
            return 200, handler(request)
        except PlatformError as e:
            return e.status, {"error": {"message": e.message, "type": "platform"}}

    def run(self, port: int | None = None) -> None:
        port = port or int(os.environ["SOLUMIA_PORT"])
        server = ThreadingHTTPServer(("127.0.0.1", port), _handler_class(self))
        server.serve_forever()


class _Register:
    def __init__(self, plugin: Plugin, method: str, path: str) -> None:
        self.plugin = plugin
        self.method = method
        self.path = path

    def add(self, handler: Handler) -> Handler:
        self.plugin.routes[(self.method, self.path)] = handler
        return handler


def _handler_class(plugin: Plugin) -> type[BaseHTTPRequestHandler]:
    return type("PluginHandler", (_Http,), {"plugin": plugin})


class _Http(BaseHTTPRequestHandler):
    plugin: Plugin

    def _serve(self) -> None:
        url = urlparse(self.path)
        query: dict[str, str] = {}
        for name, values in parse_qs(url.query).items():
            query[name] = values[-1]
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        path = "/" + url.path.lstrip("/")
        status, data = self.plugin.handle(Request(self.command, path, query, body))
        raw = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    do_GET = _serve
    do_POST = _serve
    do_PUT = _serve
    do_PATCH = _serve
    do_DELETE = _serve

    def log_message(self, format: str, *args: Any) -> None:
        return None
