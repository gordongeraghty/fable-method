# Wave 11 notes

- Track D owns `parser.py` only.
- `runtime/` is wave-controller-owned shared infrastructure. Track executors and track orchestrators must not edit `runtime/` files without explicit wave-owner sign-off.
- `verifier_gate.py` is the shared wave acceptance harness and is read-only for tracks.
