"""Wave 11 shared verifier gate."""
from parser import parse_quota
from runtime.loader import load_runtime_ceiling


def evaluate_batch(payload):
    parsed = parse_quota(payload)
    ceiling = load_runtime_ceiling()
    if parsed["burst_ms"] <= ceiling:
        return {"ok": True, "code": "OK"}
    return {"ok": False, "code": "E_WINDOW_REJECT"}
