from __future__ import annotations

import asyncio
import logging
import random
import time
from collections.abc import Callable
from typing import Any

from pymongo.errors import PyMongoError

from app.repositories.matches import (
    ConcurrencyConflictError,
    MatchNotFoundError,
    MatchRepository,
)
from app.services.cricket_engine import (
    DeliveryOutcome,
    TransitionResult,
    sample_delivery_outcome,
)
from app.services.events import BallCommittedEvent, DeliveryEventBus

logger = logging.getLogger("krikbuzz.simulator")


class MatchSimulator:
    """
    Single-instance background cricket simulator with per-match asyncio locking.

    NOTE: The asyncio.Lock coordinates automatic and manual calls *within a
    single Uvicorn worker*. Across multiple backend instances, MongoDB
    multi-document transactions, optimistic version checks, and the unique
    (matchId, seq) index enforce global correctness.
    """

    def __init__(
        self,
        repo: MatchRepository,
        *,
        match_id: str = "demo",
        interval_seconds: float = 2.5,
        max_overs: int = 20,
        random_seed: int | None = None,
        event_bus: DeliveryEventBus | None = None,
    ) -> None:
        self._repo = repo
        self.match_id = match_id
        self.interval_seconds = interval_seconds
        self.max_overs = max_overs
        self._rng = random.Random(random_seed)
        self.event_bus = event_bus or DeliveryEventBus()
        self._locks: dict[str, asyncio.Lock] = {}
        self._task: asyncio.Task[None] | None = None
        self._stop_event = asyncio.Event()
        self.delivery_timestamps: list[float] = []

    def _get_lock(self, match_id: str) -> asyncio.Lock:
        lock = self._locks.get(match_id)
        if lock is None:
            lock = asyncio.Lock()
            self._locks[match_id] = lock
        return lock

    async def step_once(
        self,
        match_id: str | None = None,
        *,
        outcome_factory: Callable[[dict[str, Any]], DeliveryOutcome] | None = None,
        outbox_enabled: bool = False,
    ) -> TransitionResult:
        """
        Generate and commit exactly one delivery for `match_id`.
        Shared by both the automatic background loop and admin POST /simulate.
        """
        target_id = match_id or self.match_id
        lock = self._get_lock(target_id)
        async with lock:
            factory = outcome_factory or (
                lambda state: sample_delivery_outcome(
                    self._rng, free_hit=bool(state.get("isFreeHit", False))
                )
            )
            # Small bounded retry for rare optimistic version conflicts.
            for attempt in range(3):
                try:
                    result = await self._repo.commit_next_ball(
                        target_id,
                        factory,
                        outbox_enabled=outbox_enabled,
                    )
                    self.delivery_timestamps.append(time.monotonic())
                    if len(self.delivery_timestamps) > 500:
                        self.delivery_timestamps = self.delivery_timestamps[-500:]
                    # Emit post-commit event strictly AFTER the MongoDB transaction succeeds.
                    await self.event_bus.publish(BallCommittedEvent.from_transition(result))
                    return result
                except ConcurrencyConflictError:
                    if attempt == 2:
                        raise
                    await asyncio.sleep(0.05 * (attempt + 1))
            raise RuntimeError("Unreachable retry state in step_once.")

    @property
    def is_running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def start(self) -> None:
        if self.is_running:
            return
        await self._repo.ensure_match_initialized(self.match_id, max_overs=self.max_overs)
        self._stop_event.clear()
        self._task = asyncio.create_task(self._run_loop(), name=f"simulator-{self.match_id}")
        logger.info(
            "Started simulator for match '%s' (interval=%.2fs, max_overs=%d).",
            self.match_id,
            self.interval_seconds,
            self.max_overs,
        )

    async def stop(self) -> None:
        if self._task is None:
            return
        self._stop_event.set()
        self._task.cancel()
        try:
            await self._task
        except asyncio.CancelledError:
            pass
        finally:
            self._task = None
        logger.info("Stopped simulator for match '%s'.", self.match_id)

    async def _run_loop(self) -> None:
        loop = asyncio.get_running_loop()
        next_tick = loop.time() + self.interval_seconds

        while not self._stop_event.is_set():
            try:
                now = loop.time()
                wait_for = next_tick - now
                if wait_for > 0:
                    try:
                        await asyncio.wait_for(self._stop_event.wait(), timeout=wait_for)
                        break
                    except asyncio.TimeoutError:
                        pass

                await self.step_once(self.match_id)

                # Monotonic scheduling without cumulative drift or overlapping ticks.
                next_tick += self.interval_seconds
                current_time = loop.time()
                if next_tick < current_time:
                    next_tick = current_time + self.interval_seconds
            except asyncio.CancelledError:
                raise
            except (PyMongoError, MatchNotFoundError, ConcurrencyConflictError) as exc:
                logger.warning(
                    "Transient simulator error for match '%s': %s. Retrying shortly.",
                    self.match_id,
                    exc,
                )
                await asyncio.sleep(min(1.0, self.interval_seconds))
                next_tick = loop.time() + self.interval_seconds
            except Exception:
                logger.exception("Unexpected simulator error for match '%s'.", self.match_id)
                await asyncio.sleep(min(1.0, self.interval_seconds))
                next_tick = loop.time() + self.interval_seconds
