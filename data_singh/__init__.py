"""Data Singh - the local archive's courier to the cloud.

    python -m data_singh --status     # what differs, and why
    python -m data_singh --dry-run    # what would be sent
    python -m data_singh              # send it
    python -m data_singh --all        # resend everything

One way only: local Postgres is the system of record, the cloud is what the
deployed application reads. See `data_singh.runner` for how it decides.
"""

from data_singh.runner import Plan, TableState, survey, sync

__all__ = ["Plan", "TableState", "survey", "sync"]
