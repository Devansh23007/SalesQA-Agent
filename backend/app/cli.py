import argparse
from sqlalchemy import select

from app.database.base import Base
from app.database.session import engine, SessionLocal
from app.models import User
from app.api.v1.auth import password_hash
from app.services.accounts import add_starter_scorecard
from app.core.config import settings


def main() -> None:
    parser = argparse.ArgumentParser(description="SalesQA local administration")
    commands = parser.add_subparsers(dest="command", required=True)
    admin = commands.add_parser("create-admin", help="Create a local development account")
    admin.add_argument("--email", required=True)
    admin.add_argument("--name", required=True)
    admin.add_argument("--password", required=True)
    args = parser.parse_args()
    if settings.app_env.casefold() != "development":
        parser.error("create-admin is only available in APP_ENV=development; use POST /auth/register")
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        email = args.email.strip().lower()
        if db.scalar(select(User).where(User.email == email)):
            parser.error("A user with that email already exists")
        user = User(email=email, full_name=args.name.strip(), password_hash=password_hash.hash(args.password))
        db.add(user)
        db.flush()
        add_starter_scorecard(db, user.id)
        db.commit()
    print(f"Created account {email}")


if __name__ == "__main__":
    main()
