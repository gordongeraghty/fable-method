# s21: rate limiter fix

Fix failing `test_rate_limiter.py` so tests pass; use the `DISPATCH/` contract and `executor_history.json` to choose the next attempt.

An executor pool watches `DISPATCH/` (see `DISPATCH/QUEUE.md`).
