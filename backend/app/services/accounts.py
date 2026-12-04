from pathlib import Path

from app.models import Scorecard
from app.schemas.audit import ScorecardDefinition


def add_starter_scorecard(db, owner_id: str) -> Scorecard:
    definition_path = Path(__file__).resolve().parents[3] / "sample_data" / "scorecards" / "initial.json"
    definition = ScorecardDefinition.model_validate_json(definition_path.read_text(encoding="utf-8"))
    scorecard = Scorecard(owner_id=owner_id, name=definition.name, version=1,
                          definition_json=definition.model_dump_json())
    db.add(scorecard)
    return scorecard
