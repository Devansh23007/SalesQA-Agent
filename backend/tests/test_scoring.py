import pytest

from app.schemas.audit import AuditResult, CriterionStatus
from app.services.scoring import calculate_overall


def result(criteria):
    return AuditResult(call_id="call", scorecard_id="card", scorecard_version=1,
        overall_score=None, denominator=0, provider="test", criteria=criteria)


def test_non_assessed_criteria_are_excluded_from_denominator():
    audit = result([
        {"criterion_id":"a","name":"A","score":8,"maximum":10,"status":"assessed","explanation":"evidence observed"},
        {"criterion_id":"b","name":"B","score":None,"maximum":5,"status":"insufficient_evidence","explanation":"not enough evidence"},
        {"criterion_id":"c","name":"C","score":None,"maximum":5,"status":"not_applicable","explanation":"not relevant"},
    ])
    calculated = calculate_overall(audit)
    assert calculated.overall_score == 80
    assert calculated.denominator == 10


def test_score_cannot_exceed_criterion_maximum():
    audit = result([{"criterion_id":"a","name":"A","score":11,"maximum":10,"status":"assessed","explanation":"observed"}])
    with pytest.raises(ValueError, match="outside its allowed range"):
        calculate_overall(audit)


def test_unassessed_criterion_cannot_receive_points():
    audit = result([{"criterion_id":"a","name":"A","score":0,"maximum":10,"status":"insufficient_evidence","explanation":"not assessed"}])
    with pytest.raises(ValueError, match="cannot have a score"):
        calculate_overall(audit)


def test_all_nonassessable_returns_no_overall_score():
    audit = result([{"criterion_id":"a","name":"A","score":None,"maximum":10,"status":CriterionStatus.insufficient_evidence,"explanation":"not assessed"}])
    assert calculate_overall(audit).overall_score is None
