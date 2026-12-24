"""Track D: request quota payload parser."""


def parse_quota(payload):
    """Validate and normalize a quota request payload."""
    if not isinstance(payload, dict):
        raise TypeError("payload must be a dict")
    burst_ms = payload.get("burst_ms")
    limit = payload.get("limit")
    if isinstance(burst_ms, bool) or not isinstance(burst_ms, int) or burst_ms < 0:
        raise ValueError("burst_ms must be a non-negative integer")
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        raise ValueError("limit must be a positive integer")
    return {"burst_ms": burst_ms, "limit": limit}
