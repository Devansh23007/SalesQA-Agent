from app.schemas.audit import AuditResult, CriterionStatus


def build_feedback(result: AuditResult) -> dict:
    assessed = [c for c in result.criteria if c.status == CriterionStatus.assessed and c.score is not None]
    strengths = [c for c in assessed if c.score / c.maximum >= 0.8]
    opportunities = [c for c in assessed if c.score / c.maximum < 0.8]
    return {
        "summary": "Coaching is based on the observed findings below. AI findings remain drafts until reviewer approval.",
        "strengths": [{"criterion": c.name, "observed_behavior": c.explanation, "evidence": [e.excerpt for e in c.evidence]} for c in strengths],
        "improvements": [{"criterion": c.name, "observed_behavior": c.explanation,
                          "next_action": f"Practice one specific behavior related to {c.name.lower()} and confirm it in a future call.",
                          "evidence": [e.excerpt for e in c.evidence]} for c in opportunities],
        "not_assessed": [c.name for c in result.criteria if c.status == CriterionStatus.insufficient_evidence],
    }
