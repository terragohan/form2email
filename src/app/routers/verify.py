from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse

from app.config import Settings, get_settings
from app.db import get_store
from app.render import render
from app.services import endpoints as svc
from app.store.base import EndpointRow, Store
from app.terms import TERMS_EFFECTIVE_DATE, TERMS_VERSION

router = APIRouter(tags=["verify"])


def _updated_terms_page(
    token: str,
    endpoint: EndpointRow,
    settings: Settings,
) -> str:
    return render(
        "verify.html",
        settings=settings,
        token=token,
        destination_email=endpoint.destination_email,
        origin=endpoint.origin,
        terms_version=TERMS_VERSION,
        terms_effective_date=TERMS_EFFECTIVE_DATE,
    )


async def _get_verification_endpoint(token: str, store: Store) -> EndpointRow:
    endpoint = await svc.find_by_verification_token(store, token)
    if endpoint is None:
        raise HTTPException(
            status_code=404,
            detail="Verification link is invalid or has already been used",
        )
    if not svc.verification_is_current(endpoint):
        raise HTTPException(
            status_code=410,
            detail="Verification link has expired — request a new one from your manage URL",
        )
    return endpoint


@router.get("/verify/{token}", response_class=HTMLResponse)
async def verify_email(
    token: str,
    terms_version: str = "",
    store: Store = Depends(get_store),
    settings: Settings = Depends(get_settings),
) -> HTMLResponse:
    endpoint = await _get_verification_endpoint(token, store)
    if terms_version != TERMS_VERSION:
        return HTMLResponse(_updated_terms_page(token, endpoint, settings))

    await svc.mark_verified(store, settings, endpoint, TERMS_VERSION)
    return HTMLResponse(
        render(
            "verified.html",
            settings=settings,
            expires_at=endpoint.expires_at,
            is_permanent=endpoint.is_permanent,
            terms_version=TERMS_VERSION,
        )
    )
