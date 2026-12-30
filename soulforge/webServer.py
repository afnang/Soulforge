"""A tiny local web server for the Soulforge page. Uses only Python's built-in tools.

It does two jobs:
- hands out the page's files from the `web` folder (HTML, CSS, JavaScript)
- answers three questions from the page:
    /api/catalog                          -> all heroes and items
    /api/stats?hero=Haze&level=10&item=Extra%20Health&item=...  -> a stat sheet
    /api/bestBuild?hero=Haze&level=10&budget=9600  -> the items with the most gun damage per second

It only listens on your own computer (127.0.0.1), so nobody else can reach it.
"""

from __future__ import annotations

import json
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from soulforge.models import GameData
from soulforge.webApi import buildBestBuild, buildCatalog, buildStatSheet

WEB_DIR = Path(__file__).resolve().parent.parent / "web"


class SoulforgeHandler(SimpleHTTPRequestHandler):
    gameData: GameData  # set by makeServer
    catalogJson: bytes

    def do_GET(self) -> None:  # noqa: N802 (name required by http.server)
        url = urlparse(self.path)
        if url.path == "/api/catalog":
            self._sendJson(200, self.catalogJson)
        elif url.path == "/api/stats":
            self._handleStats(parse_qs(url.query))
        elif url.path == "/api/bestBuild":
            self._handleBestBuild(parse_qs(url.query))
        elif url.path.startswith("/api/"):
            self._sendError(404, "Unknown address")
        else:
            super().do_GET()

    def _handleStats(self, query: dict[str, list[str]]) -> None:
        try:
            hero = query.get("hero", [""])[0]
            level = int(query.get("level", ["1"])[0])
            items = query.get("item", [])
            opponent = None
            if query.get("vsHero"):
                vsLevel = int(query.get("vsLevel", ["1"])[0])
                opponent = (query["vsHero"][0], vsLevel, query.get("vsItem", []), query.get("vsOn", []))
            distance = int(query.get("distance", ["0"])[0])
            headshots = int(query.get("headshots", ["0"])[0])
            sheet = buildStatSheet(
                self.gameData, hero, level, items, opponent, query.get("on", []), distance, headshots
            )
        except (KeyError, ValueError) as error:
            self._sendError(400, error.args[0] if error.args else str(error))
            return
        self._sendJson(200, json.dumps(sheet).encode("utf-8"))

    def _handleBestBuild(self, query: dict[str, list[str]]) -> None:
        try:
            hero = query.get("hero", [""])[0]
            level = int(query.get("level", ["1"])[0])
            budget = int(query.get("budget", ["0"])[0])
            best = buildBestBuild(self.gameData, hero, level, budget)
        except (KeyError, ValueError) as error:
            self._sendError(400, error.args[0] if error.args else str(error))
            return
        self._sendJson(200, json.dumps(best).encode("utf-8"))

    def _sendError(self, status: int, message: str) -> None:
        self._sendJson(status, json.dumps({"error": str(message)}).encode("utf-8"))

    def _sendJson(self, status: int, body: bytes) -> None:
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def end_headers(self) -> None:
        # Always fetch fresh page files while we are working on them.
        if not self.path.startswith("/api/"):
            self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        pass  # keep the window quiet


def makeServer(gameData: GameData, port: int = 8000, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    handlerClass = type(
        "BoundSoulforgeHandler",
        (SoulforgeHandler,),
        {"gameData": gameData, "catalogJson": json.dumps(buildCatalog(gameData)).encode("utf-8")},
    )
    return ThreadingHTTPServer((host, port), partial(handlerClass, directory=str(WEB_DIR)))
