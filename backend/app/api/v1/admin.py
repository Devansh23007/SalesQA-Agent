from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import require_roles
from app.api.v1.auth import password_hash
from app.database.session import get_db
from app.models import Representative, Team, User, UserRole

router = APIRouter(tags=["administration"])


class TeamInput(BaseModel):
    name: str = Field(min_length=1, max_length=160)


class RepresentativeInput(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    email: EmailStr | None = None
    team_id: str | None = None


class UserInput(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=1, max_length=160)
    password: str = Field(min_length=12)
    role: UserRole
    team_id: str | None = None


@router.post("/teams", status_code=201)
def create_team(payload: TeamInput, db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.admin))):
    if db.scalar(select(Team).where(Team.name == payload.name)):
        raise HTTPException(409, "Team already exists")
    team = Team(name=payload.name)
    db.add(team); db.commit()
    return {"team_id": team.id, "name": team.name}


@router.get("/teams")
def list_teams(db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.admin, UserRole.qa_analyst, UserRole.sales_manager))):
    query = select(Team).order_by(Team.name)
    if user.role == UserRole.sales_manager:
        query = query.where(Team.id == user.team_id)
    return [{"team_id": team.id, "name": team.name} for team in db.scalars(query).all()]


@router.post("/representatives", status_code=201)
def create_representative(payload: RepresentativeInput, db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.admin))):
    if payload.team_id and not db.get(Team, payload.team_id):
        raise HTTPException(422, "Team does not exist")
    rep = Representative(name=payload.name, email=str(payload.email).lower() if payload.email else None, team_id=payload.team_id)
    db.add(rep); db.commit()
    return {"representative_id": rep.id, "name": rep.name, "team_id": rep.team_id}


@router.get("/representatives")
def list_representatives(team_id: str | None = None, db: Session = Depends(get_db),
                         user: User = Depends(require_roles(UserRole.admin, UserRole.qa_analyst, UserRole.sales_manager))):
    query = select(Representative).order_by(Representative.name)
    scoped_team_id = user.team_id if user.role == UserRole.sales_manager else team_id
    if user.role == UserRole.sales_manager and not scoped_team_id:
        return []
    if scoped_team_id:
        query = query.where(Representative.team_id == scoped_team_id)
    return [{"representative_id": row.id, "name": row.name, "email": row.email, "team_id": row.team_id}
            for row in db.scalars(query).all()]


@router.post("/users", status_code=201)
def create_user(payload: UserInput, db: Session = Depends(get_db), user: User = Depends(require_roles(UserRole.admin))):
    email = str(payload.email).lower()
    if db.scalar(select(User).where(User.email == email)):
        raise HTTPException(409, "A user with that email already exists")
    if payload.team_id and not db.get(Team, payload.team_id):
        raise HTTPException(422, "Team does not exist")
    created = User(email=email, full_name=payload.full_name, password_hash=password_hash.hash(payload.password), role=payload.role, team_id=payload.team_id)
    db.add(created); db.commit()
    return {"user_id": created.id, "email": created.email, "role": created.role.value, "team_id": created.team_id}
