from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response
from fastapi.responses import JSONResponse
from fastapi.security import OAuth2PasswordRequestForm

from app.api.deps import Auth, CurrentUser, codes
from app.core.errors import Unauthorized
from app.errors import app_error
from app.schemas.auth import RefreshIn, Register, TokenPair, UserPublic

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=201, responses=codes(409))
async def register(data: Register, auth: Auth, response: Response) -> UserPublic:
    # дубль пошти ловить унікальний індекс (409), а не попередній SELECT з вікном між ним і INSERT
    user = await auth.register(data.email, data.password.get_secret_value())
    response.headers["Location"] = "/api/v1/auth/me"
    return UserPublic.model_validate(user)


@router.post("/token", responses=codes(401))
async def login(form: Annotated[OAuth2PasswordRequestForm, Depends()], auth: Auth) -> TokenPair:
    # поле зветься username за специфікацією OAuth2, хоча в ньому пошта
    pair = await auth.login(form.username.lower(), form.password)
    if pair is None:
        # один текст для «немає пошти» і «не той пароль»: відповідь не перелічує акаунти
        raise Unauthorized("невірна пошта або пароль")
    return pair


@router.post("/refresh", response_model=TokenPair, responses=codes(401))
async def refresh(data: RefreshIn, auth: Auth, request: Request) -> TokenPair | JSONResponse:
    pair = await auth.refresh(data.refresh_token)
    if pair is None:
        # відповідь, а не виняток: виняток відкотив би транзакцію разом зі скасуванням родини
        return app_error(request, Unauthorized("недійсний refresh-токен"))
    return pair


@router.post("/logout", status_code=204)
async def logout(data: RefreshIn, auth: Auth) -> None:
    # повтор і невідомий токен теж 204: кінцевий стан той самий — родина не діє
    await auth.logout(data.refresh_token)


@router.get("/me", responses=codes(401))
async def me(user: CurrentUser) -> UserPublic:
    return UserPublic.model_validate(user)
