import unittest
from pathlib import Path

from compile import load_catalog, rules_for


class CompileTest(unittest.TestCase):
    def test_each_service_keeps_its_own_threshold(self) -> None:
        services = load_catalog(Path("catalog.yaml").read_text())
        rendered = rules_for(services)
        self.assertIn('service="edge-api"', rendered)
        self.assertIn("> 0.05", rendered)
        self.assertIn("> 0.3", rendered)
        self.assertIn('service="worker"', rendered)
        self.assertIn("> 0.02", rendered)
        self.assertIn("> 1.0", rendered)


if __name__ == "__main__":
    unittest.main()
