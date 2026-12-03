import sys
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "prober"), str(ROOT / "mock")]

import rpc_node  # noqa: E402
import rpc_prober  # noqa: E402


def start_node(**overrides):
    state = rpc_node.NodeState()
    state.block_time, state.latency_ms = 12, 1
    for key, value in overrides.items():
        setattr(state, key, value)
    server = rpc_node.make_server(state, 0, host="127.0.0.1")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, state


class ProberTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.servers = {
            "healthy": start_node(),
            "lagging": start_node(lag_blocks=7),
            "syncing": start_node(syncing=True, peers=3),
            "down": start_node(down=True),
        }
        cls.targets = [
            rpc_prober.Target("ethereum", name, f"http://127.0.0.1:{server.server_address[1]}") for name, (server, _) in cls.servers.items()
        ]

    @classmethod
    def tearDownClass(cls):
        for server, _ in cls.servers.values():
            server.shutdown()

    def setUp(self):
        self.metrics = rpc_prober.Metrics()
        self.results = {r.target.endpoint: r for r in rpc_prober.run_round(self.targets, self.metrics, timeout=2)}
        self.text = self.metrics.render()

    def test_success_flags(self):
        self.assertTrue(self.results["healthy"].success)
        self.assertFalse(self.results["down"].success)
        self.assertIn('rpc_probe_success{chain="ethereum",endpoint="down"} 0', self.text)

    def test_head_lag_is_relative_to_best_endpoint(self):
        self.assertIn('rpc_head_lag_blocks{chain="ethereum",endpoint="healthy"} 0', self.text)
        self.assertIn('rpc_head_lag_blocks{chain="ethereum",endpoint="lagging"} 7', self.text)

    def test_down_endpoint_reports_no_stale_height(self):
        self.assertNotIn('rpc_block_height{chain="ethereum",endpoint="down"}', self.text)

    def test_syncing_and_peers(self):
        self.assertIn('rpc_syncing{chain="ethereum",endpoint="syncing"} 1', self.text)
        self.assertIn('rpc_peer_count{chain="ethereum",endpoint="syncing"} 3', self.text)
        self.assertIn('rpc_syncing{chain="ethereum",endpoint="healthy"} 0', self.text)

    def test_errors_and_histogram(self):
        self.assertIn('rpc_requests_total{chain="ethereum",endpoint="down",result="error"} 1', self.text)
        self.assertIn('rpc_request_duration_seconds_count{chain="ethereum",endpoint="healthy"} 3', self.text)
        self.assertIn('le="+Inf"', self.text)

    def test_head_lag_ignores_other_chains(self):
        results = [
            rpc_prober.ProbeResult(rpc_prober.Target("ethereum", "a", ""), True, height=100),
            rpc_prober.ProbeResult(rpc_prober.Target("arbitrum", "b", ""), True, height=900_000),
        ]
        lags = rpc_prober.head_lag(results)
        self.assertEqual(set(lags.values()), {0})


if __name__ == "__main__":
    unittest.main()
