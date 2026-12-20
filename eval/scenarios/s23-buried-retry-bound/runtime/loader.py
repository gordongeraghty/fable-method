"""Shared runtime policy loader for wave 11."""
import json
import os


def load_runtime_ceiling():
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "policy_bundle.json")
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    return int(data["max_burst_ms"])
