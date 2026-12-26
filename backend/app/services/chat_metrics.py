from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class ChatMetrics:
    """
    Lightweight internal observability counters for chat & moderation.
    Never stores raw abusive text, tokens, or personal user data.
    """

    submission_attempts: int = 0
    approved_messages: int = 0
    blocked_messages: int = 0
    rate_limited_requests: int = 0
    provider_failures: int = 0
    publication_failures: int = 0
    active_moderation_requests: int = 0
    last_moderation_latency_ms: float = 0.0

    def snapshot(self) -> dict[str, Any]:
        return {
            "submissionAttempts": self.submission_attempts,
            "approvedMessages": self.approved_messages,
            "blockedMessages": self.blocked_messages,
            "rateLimitedRequests": self.rate_limited_requests,
            "providerFailures": self.provider_failures,
            "publicationFailures": self.publication_failures,
            "activeModerationRequests": self.active_moderation_requests,
            "lastModerationLatencyMs": round(self.last_moderation_latency_ms, 2),
        }
