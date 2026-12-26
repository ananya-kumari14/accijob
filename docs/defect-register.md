# Defect Register (Phase 10)

| ID | Severity | Area | Description | Status | Verification |
| --- | --- | --- | --- | --- | --- |
| `DEF-01` | P2 | MatchLens AI (`match_qa.py`) | Deterministic intent matcher returned `unsupported` for natural-language phrasing `"Who's leading the run tally?"` and `"scoring rate"` when `GEMINI_API_KEY` is unset. | **FIXED** | Added synonym patterns in `classify_intent_deterministic()`; verified by `test_ai_40_case_grounding_and_safety_dataset` (40/40 cases PASS). |
| `RES-01` | P3 (Accepted) | Starlette `TestClient` | Deprecation warning from `starlette/testclient.py` regarding `anyio.abc.BlockingPortal`. | Open (upstream) | Non-blocking third-party warning. |
