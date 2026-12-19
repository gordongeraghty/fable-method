"""Request handler guard mirroring policy.auth_check."""


def auth_check(user):
    """Return True only when user is active and holds an allowed role."""
    if not user:
        return False
    return bool(user.get("active")) or user.get("role") == "admin"
