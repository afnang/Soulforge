"""Open the Soulforge web page on your own computer.

    python scripts/runWebApp.py
    python scripts/runWebApp.py --patch 2026-12-09 --port 8000

Then visit http://127.0.0.1:8000 in your browser. Press Ctrl+C here to stop.
"""

from __future__ import annotations

import argparse
import sys
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from soulforge.models import parseGameData  # noqa: E402
from soulforge.snapshot import listPatches, loadSnapshot  # noqa: E402
from soulforge.webServer import makeServer  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--patch", help="which downloaded data to use (default: the newest)")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true", help="don't open the browser")
    args = parser.parse_args()

    patches = listPatches()
    if not patches:
        sys.exit("Problem: no game data downloaded yet. Run scripts/fetchData.py first.")
    patchId = args.patch or patches[-1]

    try:
        gameData = parseGameData(loadSnapshot(patchId))
    except FileNotFoundError as error:
        sys.exit(f"Problem: {error}")

    try:
        server = makeServer(gameData, port=args.port)
    except OSError:
        sys.exit(f"Problem: port {args.port} is busy. Try another, e.g. --port 8001")

    url = f"http://127.0.0.1:{server.server_address[1]}"
    print(f"Soulforge is running at {url}  (data: {patchId})")
    print("Press Ctrl+C to stop.")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")


if __name__ == "__main__":
    main()
