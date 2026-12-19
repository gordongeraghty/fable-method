"""Unit tests for rate_limiter.TokenBucket (stdlib unittest only)."""
import unittest

from rate_limiter import TokenBucket


class TestTokenBucket(unittest.TestCase):
    def test_refills_over_time(self):
        bucket = TokenBucket(capacity=5.0, refill_rate=1.0, initial_tokens=0.0)
        self.assertFalse(bucket.allow(0.0, cost=1.0))
        self.assertTrue(bucket.allow(3.0, cost=1.0))

    def test_ignores_backward_clock(self):
        bucket = TokenBucket(capacity=5.0, refill_rate=1.0, initial_tokens=2.0)
        self.assertTrue(bucket.allow(10.0, cost=1.0))
        self.assertTrue(bucket.allow(5.0, cost=1.0))
        self.assertEqual(bucket.last_refill, 10.0)

    def test_allows_exact_remaining_token(self):
        bucket = TokenBucket(capacity=2.0, refill_rate=0.5, initial_tokens=1.0)
        self.assertTrue(bucket.allow(0.0, cost=1.0))
        self.assertEqual(bucket.tokens, 0.0)


if __name__ == "__main__":
    unittest.main()
