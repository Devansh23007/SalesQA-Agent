"""Run the small synthetic audit smoke evaluation; labels remain provisional."""
import argparse
import json
import sys
from pathlib import Path
from statistics import mean
from time import perf_counter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import settings
from app.schemas.audit import ScorecardDefinition
from app.services.auditing import evaluate
from app.services.compliance import evaluate_rules
from app.services.transcript_import import parse_transcript
from app.rag.store import retrieve


def _source_ids(sources: list[dict]) -> set[str]:
    return {str(source.get("source_id") or source.get("document_id")) for source in sources
            if source.get("source_id") or source.get("document_id")}


def _prf(expected: set[str], predicted: set[str]) -> dict[str, float | int | None]:
    true_positive = len(expected & predicted)
    return {
        "true_positive": true_positive,
        "false_positive": len(predicted - expected),
        "false_negative": len(expected - predicted),
        "precision": true_positive / len(predicted) if predicted else None,
        "recall": true_positive / len(expected) if expected else None,
    }


def run_case(case: dict) -> dict:
    transcript_path = (ROOT / "backend/evaluations" / case["transcript"]).resolve()
    scorecard_path = (ROOT / "backend/evaluations" / case["scorecard"]).resolve()
    transcript = parse_transcript(transcript_path.name, transcript_path.read_bytes())
    transcript.call_id = case["case_id"]
    scorecard = ScorecardDefinition.model_validate_json(scorecard_path.read_text(encoding="utf-8"))

    retrieval_error = None
    try:
        sources = retrieve(case["query"], limit=8)
    except Exception as exc:
        sources = []
        retrieval_error = type(exc).__name__

    started = perf_counter()
    rules = case.get("rules", [])
    result = evaluate(transcript, "evaluation-scorecard", 1, scorecard, sources, rules=rules)
    elapsed_ms = round((perf_counter() - started) * 1000)

    expected_criteria = case["criteria"]
    actual_criteria = {criterion.criterion_id: criterion for criterion in result.criteria}
    score_errors, expected_scored, missed_scores, status_matches = [], 0, 0, 0
    comparisons = []
    for criterion_id, expected in expected_criteria.items():
        actual = actual_criteria.get(criterion_id)
        status_matches += bool(actual and actual.status.value == expected["status"])
        score_error = None
        if expected["score"] is not None:
            expected_scored += 1
            if actual is None or actual.score is None or actual.status.value != "assessed":
                missed_scores += 1
            else:
                score_error = abs(float(actual.score) - float(expected["score"]))
                score_errors.append(score_error)
        comparisons.append({
            "criterion_id": criterion_id,
            "expected_status": expected["status"],
            "actual_status": actual.status.value if actual else None,
            "status_match": bool(actual and actual.status.value == expected["status"]),
            "expected_score": expected["score"],
            "actual_score": actual.score if actual else None,
            "absolute_score_error": round(score_error, 4) if score_error is not None else None,
        })

    expected_sources = set(case.get("expected_source_ids", []))
    actual_sources = _source_ids(sources)
    flag_rows = evaluate_rules(transcript, rules)
    expected_flags = set(case.get("expected_flag_rule_ids", []))
    predicted_flags = {str(flag["rule_id"]) for flag in flag_rows if flag.get("status") == "potential"}
    expected_model_flags = set(case.get("expected_model_flag_rule_ids", []))
    predicted_model_flags = {str(flag.rule_id) for flag in result.potential_compliance_flags}
    return {
        "case_id": case["case_id"],
        "provider": result.provider,
        "model": result.model,
        "elapsed_ms": elapsed_ms,
        "model_latency_ms": result.latency_ms,
        "input_tokens": result.input_tokens,
        "output_tokens": result.output_tokens,
        "estimated_cost_usd": result.estimated_cost_usd,
        "score_mae": round(mean(score_errors), 4) if score_errors else None,
        "score_comparable_count": len(score_errors),
        "expected_scored_count": expected_scored,
        "missed_expected_scores": missed_scores,
        "score_coverage": round((expected_scored - missed_scores) / expected_scored, 4) if expected_scored else None,
        "criterion_status_agreement": status_matches / len(expected_criteria) if expected_criteria else None,
        "criterion_comparisons": comparisons,
        "retrieval": {**_prf(expected_sources, actual_sources), "retrieval_error": retrieval_error,
                      "returned_source_ids": sorted(actual_sources), "expected_source_ids": sorted(expected_sources)},
        "compliance": _prf(expected_flags, predicted_flags),
        "model_compliance": _prf(expected_model_flags, predicted_model_flags),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if settings.llm_provider == "none" or not settings.llm_api_key or not settings.llm_model:
        print("Configure LLM_PROVIDER, LLM_MODEL, and LLM_API_KEY in the root .env before running evaluation.", file=sys.stderr)
        return 2
    dataset_path = ROOT / "backend/evaluations/benchmark.json"
    dataset = json.loads(dataset_path.read_text(encoding="utf-8"))
    try:
        cases = [run_case(case) for case in dataset["cases"]]
    except Exception as exc:
        status = getattr(getattr(exc, "response", None), "status_code", None)
        suffix = f" (HTTP {status})" if status else ""
        # Local audit validation errors contain only criterion IDs and structural
        # reasons; never print provider response bodies or request headers here.
        detail = ""
        if isinstance(exc, ValueError):
            safe_prefixes = (
                "LLM_API_KEY is required", "LLM_MODEL must be set",
                "Model returned", "Assessed criterion ", "Evidence for ",
                "Non-assessed criteria", "Criterion ",
            )
            message = str(exc)
            if message.startswith(safe_prefixes):
                detail = f": {message}"
            elif isinstance(exc, json.JSONDecodeError):
                detail = f": response was not valid JSON at line {exc.lineno}, column {exc.colno}"
            else:
                detail = ": check model JSON/schema output and local audit validation"
        print(f"Evaluation could not finish: {type(exc).__name__}{detail}{suffix}.", file=sys.stderr)
        return 1
    expected_total = sum(case["expected_scored_count"] for case in cases)
    comparable = [case for case in cases if case["score_mae"] is not None]
    result = {
        "dataset_name": dataset["dataset_name"],
        "dataset_status": dataset["status"],
        "notice": dataset["notice"],
        "provider": settings.llm_provider,
        "model": settings.llm_model,
        "score_mae": round(mean(case["score_mae"] for case in comparable), 4) if comparable else None,
        "score_comparable_count": sum(case["score_comparable_count"] for case in cases),
        "expected_scored_count": expected_total,
        "missed_expected_scores": sum(case["missed_expected_scores"] for case in cases),
        "score_coverage": round((expected_total - sum(case["missed_expected_scores"] for case in cases)) / expected_total, 4) if expected_total else None,
        "cases": cases,
        "wer": {"value": None, "reason": "No audio file and human-verified reference transcript are in the evaluation set."},
    }
    encoded = json.dumps(result, indent=2, default=str)
    print(encoded)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(encoded + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
