import unittest
from pathlib import Path

import yaml

from rpc_alerts.catalog import load
from rpc_alerts.compile import compile_catalog

ROOT = Path(__file__).resolve().parents[1]


class CompileTest(unittest.TestCase):
    def setUp(self):
        self.catalog = load(ROOT / "catalog/chains.yaml")
        self.doc = yaml.safe_load(compile_catalog(self.catalog))
        self.groups = {g["name"]: g["rules"] for g in self.doc["groups"]}

    def rule(self, group, alert):
        return next(r for r in self.groups[group] if r["alert"] == alert)

    def test_one_group_per_chain(self):
        self.assertEqual(set(self.groups), {"rpc-ethereum", "rpc-arbitrum"})

    def test_every_rule_is_scoped_to_its_chain(self):
        for group, rules in self.groups.items():
            chain = group.removeprefix("rpc-")
            for rule in rules:
                self.assertIn(f'chain="{chain}"', rule["expr"], rule["alert"])
                self.assertEqual(rule["labels"]["chain"], chain)

    def test_every_rule_has_severity_and_runbook(self):
        for rules in self.groups.values():
            for rule in rules:
                self.assertIn(rule["labels"]["severity"], {"page", "ticket"})
                self.assertTrue(rule["annotations"]["runbook_url"].endswith(".md"))

    def test_only_chain_capacity_pages(self):
        paging = {r["alert"] for rules in self.groups.values() for r in rules if r["labels"]["severity"] == "page"}
        self.assertEqual(paging, {"RPCChainCapacityLow"})

    def test_per_chain_thresholds(self):
        self.assertIn("> 3", self.rule("rpc-ethereum", "RPCHeadLag")["expr"])
        self.assertIn("> 120", self.rule("rpc-arbitrum", "RPCHeadLag")["expr"])
        self.assertIn("> 0.5", self.rule("rpc-ethereum", "RPCHighLatency")["expr"])
        self.assertIn("> 0.4", self.rule("rpc-arbitrum", "RPCHighLatency")["expr"])

    def test_peer_alert_skipped_when_min_peers_is_zero(self):
        self.assertIn("RPCLowPeers", {r["alert"] for r in self.groups["rpc-ethereum"]})
        self.assertNotIn("RPCLowPeers", {r["alert"] for r in self.groups["rpc-arbitrum"]})

    def test_generated_file_is_current(self):
        committed = (ROOT / "generated/rpc-alerts.rules.yml").read_text()
        hint = "run: python -m rpc_alerts.compile catalog/chains.yaml -o generated/rpc-alerts.rules.yml"
        self.assertEqual(committed, compile_catalog(self.catalog), hint)


if __name__ == "__main__":
    unittest.main()
