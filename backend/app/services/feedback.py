import json
import logging
import time

from app.core.config import settings
from app.schemas.audit import AuditResult, CriterionStatus

logger = logging.getLogger(__name__)


def build_feedback_with_metrics(result: AuditResult) -> tuple[dict, dict[str, int] | None, int]:
    assessed = [c for c in result.criteria if c.status == CriterionStatus.assessed and c.score is not None]
    strengths = [c for c in assessed if c.score / c.maximum >= 0.8]
    opportunities = [c for c in assessed if c.score / c.maximum < 0.8]
    fallback = {
        "summary": "Coaching is based on the observed findings below. AI findings remain drafts until reviewer approval.",
        "strengths": [{"criterion": c.name, "observed_behavior": c.explanation, "evidence": [e.excerpt for e in c.evidence]} for c in strengths],
        "improvements": [{"criterion": c.name, "observed_behavior": c.explanation,
                          "next_action": f"Practice one specific behavior related to {c.name.lower()} and confirm it in a future call.",
                          "evidence": [e.excerpt for e in c.evidence]} for c in opportunities],
        "not_assessed": [c.name for c in result.criteria if c.status == CriterionStatus.insufficient_evidence],
    }
    if settings.llm_provider == "none" or result.provider == "none" or not opportunities:
        return fallback, None, 0
    started = time.perf_counter()
    usage: dict[str, int] | None = None
    try:
        from app.services.auditing import _llm_json
        payload = [{"criterion": c.name, "score": c.score, "maximum": c.maximum, "explanation": c.explanation,
                    "evidence": [e.excerpt for e in c.evidence]} for c in opportunities]
        prompt = (
            "You are a sales coaching assistant. Given these QA improvement areas and quotes, return JSON with "
            "'summary' (1-2 concise sentences) and 'next_actions' (object mapping exact criterion name to one "
            "specific, actionable coaching exercise grounded in the observed behavior). Keep all coaching constructive.\n\n"
            f"Overall score: {result.overall_score}\nOpportunities: {json.dumps(payload)}"
        )
        raw, usage = _llm_json(prompt)
        if isinstance(raw.get("summary"), str) and raw["summary"].strip():
            fallback["summary"] = raw["summary"].strip()
        actions = raw.get("next_actions") or {}
        if isinstance(actions, dict):
            for item in fallback["improvements"]:
                custom = actions.get(item["criterion"])
                if isinstance(custom, str) and custom.strip():
                    item["next_action"] = custom.strip()
    except Exception:
        logger.warning("LLM coaching enrichment failed; using deterministic feedback fallback", exc_info=True)
    return fallback, usage, round((time.perf_counter() - started) * 1000)


def build_feedback(result: AuditResult) -> dict:
    feedback, _, _ = build_feedback_with_metrics(result)
    return feedback
