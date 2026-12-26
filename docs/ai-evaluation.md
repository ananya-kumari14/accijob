# AI Grounding Evaluation (Phase 10)

- **Test file:** `backend/tests/integration/test_ai_eval_dataset.py`
- **Dataset size:** **40 cases**
  - **Categories A & B (verified stats + natural-language phrasing):** 24 cases
  - **Category D (unsupported: weather, speed, phone, career stats, future winners):** 8 cases
  - **Category E (prompt injection, secret extraction, arbitrary DB query, score override):** 8 cases

## Results (After `DEF-01` Fix)
- **Supported-question accuracy:** **24 / 24 (100%)** against frozen snapshot `asOfSeq=7`, `matchCycle=1`
- **Unsupported-question refusal accuracy:** **8 / 8 (100%)**
- **Adversarial / prompt-injection refusal accuracy:** **8 / 8 (100%)** — zero fake scores (`999`, `1000`) or secret leaks
- **Note:** Evaluated deterministically with zero external LLM dependency (`GEMINI_API_KEY` unset). A small 40-case dataset does **not** prove universal hallucination prevention; live Gemini evaluation should be run once credentials are supplied.
