import argparse
from pathlib import Path

from sqlalchemy import select

from app.database.base import Base
from app.database.session import engine, SessionLocal
from app.models import User, UserRole
from app.api.v1.auth import password_hash
from app.models import Scorecard
from app.schemas.audit import ScorecardDefinition


def ensure_starter_scorecard(db) -> None:
    if db.scalar(select(Scorecard).limit(1)):
        return
    definition = ScorecardDefinition.model_validate_json((Path(__file__).resolve().parents[2] / "sample_data/scorecards/initial.json").read_text(encoding="utf-8"))
    db.add(Scorecard(name=definition.name, version=1, definition_json=definition.model_dump_json()))


def main() -> None:
    parser = argparse.ArgumentParser(description="SalesQA local administration")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-admin", help="Create the first or another administrator")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    admin.add_argument("--password", required=True)
    args = parser.parse_args()
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        email = args.email.strip().lower()
        if db.scalar(select(User).where(User.email == email)):
            parser.error("A user with that email already exists")
        db.add(User(email=email, full_name=args.name.strip(), password_hash=password_hash.hash(args.password), role=UserRole.admin))
        ensure_starter_scorecard(db)
        db.commit()
    print(f"Created administrator {email}")


if __name__ == "__main__":
    main()
