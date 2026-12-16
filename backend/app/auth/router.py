from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.auth.models import Usuario
from app.auth.schemas import LoginIn, UserOut
from app.auth.service import as_user_out, autenticar, current_user
from app.core.db import get_db


router = APIRouter(prefix="/api/auth", tags=["autenticación"])


@router.post("/login", response_model=UserOut)
def login(
    data: LoginIn,
    request: Request,
    db: Session = Depends(get_db),
) -> UserOut:
    user = autenticar(db, data)
    request.session.clear()
    request.session["user_id"] = user.id
    return as_user_out(db, user)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(request: Request) -> Response:
    request.session.clear()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=UserOut)
def me(
    user: Usuario = Depends(current_user),
    db: Session = Depends(get_db),
) -> UserOut:
    return as_user_out(db, user)
