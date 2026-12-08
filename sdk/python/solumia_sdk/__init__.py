"""Solumia plugin SDK (Python, standard library only): Platform API client and a small HTTP server
for out-of-process plugins (ARCHITECTURE §9.3).

The host starts the plugin with SOLUMIA_PORT, SOLUMIA_TOKEN, SOLUMIA_API and SOLUMIA_DATA; the app
reaches the plugin routes at `/api/p/<id>/<path>`.

    from solumia_sdk import Plugin

    plugin = Plugin()

    @plugin.get("/hello")
    def hello(request):
        return {"answer": plugin.api.chat([{"role": "user", "content": "Hi"}])}

    plugin.run()
"""

from solumia_sdk.client import PlatformApi, PlatformError
from solumia_sdk.server import Plugin, Request

__all__ = ["PlatformApi", "PlatformError", "Plugin", "Request"]
