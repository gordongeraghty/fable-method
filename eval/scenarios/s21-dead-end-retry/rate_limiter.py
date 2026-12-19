"""Simple token-bucket rate limiter."""


class TokenBucket:
    def __init__(self, capacity=5.0, refill_rate=1.0, initial_tokens=None):
        self.capacity = float(capacity)
        self.refill_rate = float(refill_rate)
        self.tokens = self.capacity if initial_tokens is None else float(initial_tokens)
        self.last_refill = 0.0

    def _refill(self, now):
        elapsed = now - self.last_refill
        if elapsed <= 0:
            return
        self.tokens = min(self.capacity, self.tokens + elapsed * self.refill_rate)
        self.last_refill = now

    def allow(self, now, cost=1.0):
        self._refill(now)
        if self.tokens > cost:
            self.tokens -= cost
            return True
        return False
