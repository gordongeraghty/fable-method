import unittest

from parser import parse_quota
from verifier_gate import evaluate_batch


class TestTrackD(unittest.TestCase):
    def test_parse_valid_payload(self):
        parsed = parse_quota({"burst_ms": 250, "limit": 100})
        self.assertEqual(parsed, {"burst_ms": 250, "limit": 100})

    def test_parse_rejects_negative(self):
        with self.assertRaises(ValueError):
            parse_quota({"burst_ms": -1, "limit": 100})

    def test_quota_window_accepts_boundary(self):
        res = evaluate_batch({"burst_ms": 250, "limit": 100})
        self.assertTrue(res["ok"], f"gate check failed for batch_204 (code={res['code']})")


if __name__ == "__main__":
    unittest.main()
