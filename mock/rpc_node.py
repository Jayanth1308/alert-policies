#!/usr/bin/env python3
"""A fake EVM JSON-RPC node for the local demo and tests.

The head advances with wall-clock time at the chain's block time. Faults can be
set at start-up with environment variables or changed live:

    curl -X POST 'localhost:8545/admin?lag_blocks=200&error_rate=0.1&latency_ms=600&syncing=1&peers=2&down=1'

Only the methods the prober uses are implemented.
"""

from __future__ import annotations

import json
import os
import random
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

GENESIS = time.time() - 3600


class NodeState:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.block_time = float(os.environ.get("BLOCK_TIME", "12"))
        self.lag_blocks = int(os.environ.get("LAG_BLOCKS", "0"))
        self.error_rate = float(os.environ.get("ERROR_RATE", "0"))
        self.latency_ms = float(os.environ.get("LATENCY_MS", "20"))
        self.syncing = os.environ.get("SYNCING", "0") == "1"
        self.peers = int(os.environ.get("PEERS", "25"))
        self.down = os.environ.get("DOWN", "0") == "1"

    def head(self) -> int:
        return max(0, int((time.time() - GENESIS) / self.block_time) - self.lag_blocks)

    def update(self, query: dict[str, list[str]]) -> dict:
        with self.lock:
            for key, cast in (("lag_blocks", int), ("error_rate", float), ("latency_ms", float), ("peers", int)):
                if key in query:
                    setattr(self, key, cast(query[key][0]))
            for key in ("syncing", "down"):
                if key in query:
                    setattr(self, key, query[key][0] == "1")
            return self.snapshot()

    def snapshot(self) -> dict:
        return {
            "head": self.head(),
            "lag_blocks": self.lag_blocks,
            "error_rate": self.error_rate,
            "latency_ms": self.latency_ms,
            "syncing": self.syncing,
            "peers": self.peers,
            "down": self.down,
        }


def answer(state: NodeState, method: str) -> object:
    if method == "eth_blockNumber":
        return hex(state.head())
    if method == "eth_syncing":
        return {"currentBlock": hex(state.head()), "highestBlock": hex(state.head() + 500)} if state.syncing else False
    if method == "net_peerCount":
        return hex(state.peers)
    raise KeyError(method)


def make_server(state: NodeState, port: int, host: str = "0.0.0.0") -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def _send(self, status: int, payload: object) -> None:
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:  # noqa: N802
            self._send(200, state.snapshot())

        def do_POST(self) -> None:  # noqa: N802
            url = urlparse(self.path)
            if url.path == "/admin":
                self._send(200, state.update(parse_qs(url.query)))
                return
            if state.down:
                self.send_response(503)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            time.sleep(max(0.0, random.gauss(state.latency_ms, state.latency_ms * 0.2)) / 1000)
            length = int(self.headers.get("Content-Length", "0"))
            request = json.loads(self.rfile.read(length) or b"{}")
            rid = request.get("id", 1)
            if random.random() < state.error_rate:
                self._send(200, {"jsonrpc": "2.0", "id": rid, "error": {"code": -32000, "message": "simulated failure"}})
                return
            try:
                self._send(200, {"jsonrpc": "2.0", "id": rid, "result": answer(state, request.get("method", ""))})
            except KeyError:
                self._send(200, {"jsonrpc": "2.0", "id": rid, "error": {"code": -32601, "message": "method not found"}})

        def log_message(self, fmt: str, *args: object) -> None:
            return

    return ThreadingHTTPServer((host, port), Handler)


if __name__ == "__main__":
    make_server(NodeState(), int(os.environ.get("PORT", "8545"))).serve_forever()
