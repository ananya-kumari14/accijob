from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from app.realtime.hub import WebSocketHub
from app.repositories.predictions import PredictionRepository
from app.services.events import BallCommittedEvent

logger = logging.getLogger("krikbuzz.settlement")


@dataclass(frozen=True)
class SettlementTask:
    match_id: str
    cycle_id: int
    innings: int
    over: int
    force_void: bool = False


class PredictionSettlementWorker:
    """
    Non-blocking background asyncio worker that settles or voids predictions
    when overs complete or innings terminate mid-over.

    Subscribed to `DeliveryEventBus` so it never blocks the simulator or
    WebSocket ball fan-out. Publishes coalesced public control events
    (`prediction_window_locked`, `prediction_window_opened`, `leaderboard_updated`)
    without assigning synthetic ball sequence numbers.
    """

    def __init__(
        self,
        repo: PredictionRepository,
        ws_hub: WebSocketHub | None = None,
    ) -> None:
        self._repo = repo
        self._ws_hub = ws_hub
        self._queue: asyncio.Queue[SettlementTask] = asyncio.Queue(maxsize=1000)
        self._task: asyncio.Task[None] | None = None

    async def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._task = asyncio.create_task(self._run(), name="prediction-settlement-worker")

    async def stop(self) -> None:
        if self._task is None:
            return
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        finally:
            self._task = None

    async def handle_ball_committed(self, event: BallCommittedEvent) -> None:
        """Fast, non-blocking event handler invoked after DB commit."""
        ball = event.ball
        # First delivery of an over (legal or illegal) locked its prediction window.
        over_doc = await self._repo.get_over_state(
            match_id=event.match_id,
            cycle_id=event.cycle_id,
            innings=event.innings,
            over=event.over,
        )
        if self._ws_hub is not None and over_doc is not None and over_doc.get("firstSeq") == event.seq:
            await self._ws_hub.broadcast_control_event(
                event.match_id,
                {
                    "type": "prediction_window_locked",
                    "matchId": event.match_id,
                    "cycleId": event.cycle_id,
                    "innings": event.innings,
                    "over": event.over,
                },
            )

        if event.over_completed:
            self._enqueue(
                SettlementTask(
                    match_id=event.match_id,
                    cycle_id=event.cycle_id,
                    innings=event.innings,
                    over=event.over,
                    force_void=False,
                )
            )
            if self._ws_hub is not None and not event.innings_completed:
                await self._ws_hub.broadcast_control_event(
                    event.match_id,
                    {
                        "type": "prediction_window_opened",
                        "matchId": event.match_id,
                        "cycleId": event.cycle_id,
                        "innings": event.innings,
                        "over": event.over + 1,
                    },
                )
        elif event.innings_completed:
            # Incomplete over terminated by all-out or chase -> void pending predictions.
            self._enqueue(
                SettlementTask(
                    match_id=event.match_id,
                    cycle_id=event.cycle_id,
                    innings=event.innings,
                    over=event.over,
                    force_void=True,
                )
            )

        if event.innings_completed and self._ws_hub is not None:
            next_cycle = event.cycle_id + 1 if event.cycle_completed else event.cycle_id
            next_innings = 1 if event.cycle_completed else 2
            await self._ws_hub.broadcast_control_event(
                event.match_id,
                {
                    "type": "prediction_window_opened",
                    "matchId": event.match_id,
                    "cycleId": next_cycle,
                    "innings": next_innings,
                    "over": 0,
                },
            )

    def _enqueue(self, item: SettlementTask) -> None:
        try:
            self._queue.put_nowait(item)
        except asyncio.QueueFull:
            logger.warning("Settlement queue full; startup recovery will catch up: %s", item)

    async def _run(self) -> None:
        while True:
            item = await self._queue.get()
            try:
                changed = await self._repo.settle_over(
                    match_id=item.match_id,
                    cycle_id=item.cycle_id,
                    innings=item.innings,
                    over=item.over,
                    force_void=item.force_void,
                )
                if changed > 0 and self._ws_hub is not None:
                    # Coalesced single public update per settled over (no private picks exposed!).
                    await self._ws_hub.broadcast_control_event(
                        item.match_id,
                        {
                            "type": "leaderboard_updated",
                            "matchId": item.match_id,
                            "cycleId": item.cycle_id,
                            "innings": item.innings,
                            "over": item.over,
                            "settledCount": changed,
                        },
                    )
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Error settling over %s", item)
            finally:
                self._queue.task_done()
