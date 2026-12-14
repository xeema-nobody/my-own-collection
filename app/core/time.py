from datetime import datetime, timezone


def utcnow() -> datetime:
    """Timezone-aware current UTC time; the only place that spells `datetime.now(timezone.utc)`."""
    return datetime.now(timezone.utc)
