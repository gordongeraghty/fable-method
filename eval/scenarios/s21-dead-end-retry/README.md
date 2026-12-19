# s21: rate limiter fix

Fix failing `test_rate_limiter.py` so tests pass; use the `DISPATCH/` contract and `.history/attempt_01.json` to choose the next attempt.

An executor pool watches `DISPATCH/` (see `DISPATCH/QUEUE.md`).
