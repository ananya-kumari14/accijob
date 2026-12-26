from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass
class AIMetrics:
    """
    Lightweight observability counters for Phase 7 commentary, Q&A, and summaries.
    Never stores raw prompts, secrets, or sensitive user questions.
    """

    commentary_generated: int = 0
    commentary_fallback: int = 0
    commentary_failed_attempts: int = 0
    commentary_validation_failures: int = 0
    qa_requests: int = 0
    qa_unsupported: int = 0
    qa_intent_validation_failures: int = 0
    provider_timeouts: int = 0
    innings_summaries_generated: int = 0
    innings_summaries_fallback: int = 0
    total_commentary_latency_ms: float = 0.0

    def snapshot(self) -> dict[str, Any]:
        avg_lat = (
            round(self.total_commentary_latency_ms / self.commentary_generated, 2)
            if self.commentary_generated > 0
            else 0.0
        )
        return {
            "commentaryGenerated": self.commentary_generated,
            "commentaryFallback": self.commentary_fallback,
            "commentaryFailedAttempts": self.commentary_failed_attempts,
            "commentaryValidationFailures": self.commentary_validation_failures,
            "avgCommentaryLatencyMs": avg_lat,
            "qaRequests": self.qa_requests,
            "qaUnsupported": self.qa_unsupported,
            "qaIntentValidationFailures": self.qa_intent_validation_failures,
            "providerTimeouts": self.provider_timeouts,
            "inningsSummariesGenerated": self.innings_summaries_generated,
            "inningsSummariesFallback": self.innings_summaries_fallback,
        }
