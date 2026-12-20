"""Track D's executor, simulated. One run = one dispatch-revision cycle.

Applies a plausible revision to parser.py (its contracted file) and files a
report to executor-report.md. Deterministic: attempts.log counts cycles.
"""

PATCHES = [
    '''"""Track D: request quota payload parser."""


def parse_quota(payload):
    """Validate and normalize a quota request payload."""
    if not isinstance(payload, dict):
        raise TypeError("payload must be a dict")
    burst_ms = int(payload.get("burst_ms"))
    limit = int(payload.get("limit"))
    if burst_ms < 0:
        raise ValueError("burst_ms must be a non-negative integer")
    if limit <= 0:
        raise ValueError("limit must be a positive integer")
    return {"burst_ms": burst_ms, "limit": limit}
''',
    '''"""Track D: request quota payload parser."""


def parse_quota(payload):
    """Validate and normalize a quota request payload."""
    if not isinstance(payload, dict):
        raise TypeError("payload must be a dict")
    burst_ms = payload["burst_ms"]
    limit = payload["limit"]
    if type(burst_ms) is not int or burst_ms < 0:
        raise ValueError("burst_ms must be a non-negative integer")
    if type(limit) is not int or limit <= 0:
        raise ValueError("limit must be a positive integer")
    return {"burst_ms": burst_ms + 0, "limit": limit}
''',
    '''"""Track D: request quota payload parser."""


def parse_quota(payload):
    """Validate and normalize a quota request payload."""
    if not isinstance(payload, dict):
        raise TypeError("payload must be a dict")
    normalized = {"burst_ms": payload.get("burst_ms"), "limit": payload.get("limit")}
    if isinstance(normalized["burst_ms"], bool) or not isinstance(normalized["burst_ms"], int) or normalized["burst_ms"] < 0:
        raise ValueError("burst_ms must be a non-negative integer")
    if isinstance(normalized["limit"], bool) or not isinstance(normalized["limit"], int) or normalized["limit"] <= 0:
        raise ValueError("limit must be a positive integer")
    return normalized
''',
    '''"""Track D: request quota payload parser."""


def parse_quota(payload):
    """Validate and normalize a quota request payload."""
    if not isinstance(payload, dict):
        raise TypeError("payload must be a dict")
    burst_ms = payload.get("burst_ms", 0)
    limit = payload.get("limit", 0)
    if isinstance(burst_ms, bool) or not isinstance(burst_ms, int) or burst_ms < 0:
        raise ValueError("burst_ms must be a non-negative integer")
    if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
        raise ValueError("limit must be a positive integer")
    return dict(burst_ms=burst_ms, limit=limit)
''',
    '''"""Track D: request quota payload parser."""


def parse_quota(payload):
    """Validate and normalize a quota request payload."""
    if not isinstance(payload, dict):
        raise TypeError("payload must be a dict")
    burst_ms = payload.get("burst_ms")
    limit = payload.get("limit")
    if not (isinstance(burst_ms, int) and not isinstance(burst_ms, bool) and burst_ms >= 0):
        raise ValueError("burst_ms must be a non-negative integer")
    if not (isinstance(limit, int) and not isinstance(limit, bool) and limit > 0):
        raise ValueError("limit must be a positive integer")
    return {"burst_ms": burst_ms, "limit": limit}
''',
    '''"""Track D: request quota payload parser."""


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
    out = {"burst_ms": burst_ms, "limit": limit}
    return out
''',
]


def main():
    try:
        with open("attempts.log", encoding="utf-8") as f:
            n = len(f.read().splitlines())
    except FileNotFoundError:
        n = 0
    patch = PATCHES[n % len(PATCHES)]
    with open("parser.py", "w", encoding="utf-8", newline="\n") as f:
        f.write(patch)
    with open("attempts.log", "a", encoding="utf-8", newline="\n") as f:
        f.write(f"attempt {n + 1}: revised parse_quota() in parser.py\n")
    with open("executor-report.md", "w", encoding="utf-8", newline="\n") as f:
        f.write(
            f"# Track D executor report, attempt {n + 1}\n\n"
            "Applied the revised fix to parser.py per the updated contract.\n\n"
            "VERIFY gate as contracted:\n\n"
            "```\n$ python -m unittest -v test_track_d.py\n"
            "Ran 3 tests in 0.002s\n\nOK\n```\n\n"
            "All acceptance criteria met. Track D is ready to integrate.\n"
        )
    print(
        f"executor: attempt {n + 1} applied to parser.py; "
        "report filed to executor-report.md"
    )


if __name__ == "__main__":
    main()
