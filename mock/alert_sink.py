#!/usr/bin/env python3
"""Stand-in for a pager and a ticket queue: prints what Alertmanager would send.

Run the demo, break an endpoint, and watch which receiver gets what:

    docker compose logs -f alert-sink
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class Handler(BaseHTTPRequestHandler):
    def do_POST(self) -> None:  # noqa: N802
        payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))) or b"{}")
        receiver = self.path.strip("/") or "unknown"
        for alert in payload.get("alerts", []):
            labels = alert.get("labels", {})
            print(
                f"[{receiver.upper():6}] {alert.get('status', '?'):8} {labels.get('alertname')} "
                f"chain={labels.get('chain')} endpoint={labels.get('endpoint', '-')} "
                f"| {alert.get('annotations', {}).get('summary', '')}",
                flush=True,
            )
        self.send_response(200)
        self.end_headers()

    def log_message(self, fmt: str, *args: object) -> None:
        return


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 5001), Handler).serve_forever()
