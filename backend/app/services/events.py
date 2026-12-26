from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from app.services.cricket_engine import TransitionResult

logger = logging.getLogger("krikbuzz.events")


@dataclass(frozen=True)
class BallCommittedEvent:
    """
    Immutable internal event emitted strictly AFTER a delivery transaction
    has committed to MongoDB.

    Planned downstream consumers (not implemented in Phase 3):
    - Phase 4: WebSocket broadcasting
    - Phase 5: Prediction settlement & leaderboard updates
    - Phase 6/7: Wicket notifications & AI commentary workers
    """

    match_id: str
    cycle_id: int
    seq: int
    innings: int
    over: int
    ball: dict[str, Any]
    over_completed: bool
    innings_completed: bool
    cycle_completed: bool
    committed_at: datetime | None

    @classmethod
    def from_transition(cls, transition: TransitionResult) -> BallCommittedEvent:
        ball = transition.ball_doc
        return cls(
            match_id=str(ball["matchId"]),
            cycle_id=int(ball["cycleId"]),
            seq=int(ball["seq"]),
            innings=int(ball["innings"]),
            over=int(ball["over"]),
            ball=dict(ball),
            over_completed=transition.over_completed,
            innings_completed=transition.innings_completed,
            cycle_completed=transition.cycle_completed,
            committed_at=ball.get("createdAt"),
        )


DeliveryEventListener = Callable[[BallCommittedEvent], Awaitable[None]]


class DeliveryEventBus:
    """
    Lightweight in-process post-commit event dispatcher.

    Design invariants:
    - Never invoked inside a MongoDB transaction callback.
    - A failing listener is logged and isolated so it cannot crash the
      simulator or corrupt committed database state.
    - The cricket scoring engine has zero dependency on this class.
    """

    def __init__(self) -> None:
        self._listeners: list[DeliveryEventListener] = []

    def subscribe(self, listener: DeliveryEventListener) -> None:
        if listener not in self._listeners:
            self._listeners.append(listener)

    def unsubscribe(self, listener: DeliveryEventListener) -> None:
        if listener in self._listeners:
            self._listeners.remove(listener)

    @property
    def listener_count(self) -> int:
        return len(self._listeners)

    async def publish(self, event: BallCommittedEvent) -> None:
        for listener in tuple(self._listeners):
            try:
                await listener(event)
            except Exception:
                logger.exception(
                    "Post-commit listener failed for match=%s seq=%d.",
                    event.match_id,
                    event.seq,
                )
