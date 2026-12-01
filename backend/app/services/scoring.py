from app.schemas.audit import AuditResult, CriterionStatus


def calculate_overall(result: AuditResult) -> AuditResult:
    """Only assessed criteria contribute points or denominator."""
    points = 0.0
    denominator = 0.0
    for item in result.criteria:
        if item.status == CriterionStatus.assessed:
            if item.score is None or not 0 <= item.score <= item.maximum:
                raise ValueError(f"Score for {item.criterion_id} is outside its allowed range")
            denominator += item.maximum
            points += item.score
        elif item.score is not None:
            raise ValueError(f"Non-assessed criterion {item.criterion_id} cannot have a score")
    result.denominator = denominator
    result.overall_score = round(points / denominator * 100, 2) if denominator else None
    return result
