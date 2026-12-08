"""Platform API v1 client: every call carries the plugin token and is checked against the
permissions of its manifest (403 when not granted)."""

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from typing import Any


class PlatformError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(f"{status}: {message}")
        self.status = status
        self.message = message


class PlatformApi:
    def __init__(self, url: str | None = None, token: str | None = None) -> None:
        self.url = (url or os.environ["SOLUMIA_API"]).rstrip("/")
        self.token = token or os.environ["SOLUMIA_TOKEN"]

    def _call(self, method: str, path: str, body: Any = None, timeout: float = 300) -> Any:
        data = None if body is None else json.dumps(body).encode()
        request = urllib.request.Request(self.url + path, data=data, method=method)
        request.add_header("Authorization", f"Bearer {self.token}")
        request.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(request, timeout=timeout) as answer:
                raw = answer.read()
        except urllib.error.HTTPError as e:
            raise PlatformError(e.code, _detail(e.read())) from e
        return json.loads(raw) if raw else None

    def me(self) -> dict[str, Any]:
        return self._call("GET", "/me")

    # llm.chat
    def chat(self, messages: list[dict[str, Any]], think: bool = True) -> str:
        return str(
            self._call("POST", "/llm/chat", {"messages": messages, "think": think})["content"]
        )

    # notes.read / notes.write (scoped by folder)
    def notes(self, q: str = "") -> list[dict[str, Any]]:
        return self._call("GET", "/notes?" + urllib.parse.urlencode({"q": q}))

    def note(self, note_id: str) -> dict[str, Any]:
        return self._call("GET", "/notes/" + urllib.parse.quote(note_id))

    def create_note(self, title: str, body: str = "", folder: str = "", kind: str = "nota") -> Any:
        payload = {"titulo": title, "corpo": body, "pasta": folder, "tipo": kind}
        return self._call("POST", "/notes", payload)

    # storage (own key-value under the plugin data dir)
    def get(self, key: str) -> Any:
        try:
            return self._call("GET", f"/storage/{key}")
        except PlatformError as e:
            if e.status == 404:
                return None
            raise

    def put(self, key: str, value: Any) -> None:
        self._call("PUT", f"/storage/{key}", value)

    def delete(self, key: str) -> None:
        self._call("DELETE", f"/storage/{key}")

    # events.publish / events.subscribe
    def publish(self, topic: str, data: Any) -> int:
        return int(self._call("POST", f"/events/{topic}", data)["seq"])

    def events(self, since: int = 0) -> list[dict[str, Any]]:
        return self._call("GET", f"/events?since={since}")

    # worker:<task>
    def worker(self, task: str, payload: dict[str, Any], timeout_s: float = 120) -> Any:
        body = {"payload": payload, "timeout_s": timeout_s}
        return self._call("POST", f"/worker/{task}", body, timeout=timeout_s + 30)


def _detail(raw: bytes) -> str:
    try:
        data = json.loads(raw)
    except ValueError:
        return raw.decode(errors="replace")
    error = data.get("error") if isinstance(data, dict) else None
    if isinstance(error, dict):
        return str(error.get("message"))
    return str(data)
