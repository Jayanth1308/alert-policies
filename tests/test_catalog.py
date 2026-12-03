import copy
import unittest
from pathlib import Path

import yaml

from rpc_alerts.catalog import CatalogError, load, parse

ROOT = Path(__file__).resolve().parents[1]
RAW = yaml.safe_load((ROOT / "catalog/chains.yaml").read_text())


class CatalogTest(unittest.TestCase):
    def test_repo_catalog_loads(self):
        catalog = load(ROOT / "catalog/chains.yaml")
        self.assertEqual([c.name for c in catalog.chains], ["ethereum", "arbitrum"])

    def test_lag_threshold_means_similar_time_on_each_chain(self):
        eth, arb = load(ROOT / "catalog/chains.yaml").chains
        # Different block counts, roughly the same staleness in seconds.
        self.assertNotEqual(eth.max_head_lag_blocks, arb.max_head_lag_blocks)
        self.assertLess(abs(eth.max_head_lag_seconds - arb.max_head_lag_seconds), 15)

    def test_rejects_unknown_key(self):
        data = copy.deepcopy(RAW)
        data["chains"][0]["latency_p99_seconds"] = 1
        with self.assertRaisesRegex(CatalogError, "unknown keys"):
            parse(data)

    def test_rejects_bad_duration(self):
        data = copy.deepcopy(RAW)
        data["chains"][0]["head_lag_for"] = "five minutes"
        with self.assertRaisesRegex(CatalogError, "duration"):
            parse(data)

    def test_rejects_error_ratio_above_one(self):
        data = copy.deepcopy(RAW)
        data["chains"][1]["max_error_ratio"] = 2
        with self.assertRaisesRegex(CatalogError, "between"):
            parse(data)

    def test_rejects_duplicate_chain(self):
        data = copy.deepcopy(RAW)
        data["chains"].append(copy.deepcopy(data["chains"][0]))
        with self.assertRaisesRegex(CatalogError, "duplicate"):
            parse(data)


if __name__ == "__main__":
    unittest.main()
