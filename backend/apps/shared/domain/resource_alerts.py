"""Pure state transitions for VPS resource alerts."""

from dataclasses import dataclass
from datetime import datetime

ALERT = "alert"
REMINDER = "reminder"
RECOVERY = "recovery"


@dataclass(frozen=True)
class AlertState:
    above_since: datetime
    last_notified_at: datetime


@dataclass(frozen=True)
class AlertTransition:
    event: str | None
    state: AlertState | None


def evaluate(value, threshold, state, *, now, reminder_interval):
    above = value > threshold
    if above:
        if state is None:
            return AlertTransition(ALERT, AlertState(above_since=now, last_notified_at=now))
        if now - state.last_notified_at >= reminder_interval:
            return AlertTransition(
                REMINDER,
                AlertState(above_since=state.above_since, last_notified_at=now),
            )
        return AlertTransition(None, state)
    if state is not None:
        return AlertTransition(RECOVERY, None)
    return AlertTransition(None, None)


def format_duration(delta):
    total_minutes = max(int(delta.total_seconds() // 60), 0)
    days, remainder = divmod(total_minutes, 24 * 60)
    hours, minutes = divmod(remainder, 60)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"
