from fastapi import APIRouter, Depends
from fastapi.responses import HTMLResponse, PlainTextResponse

from app.config import Settings, get_settings
from app.ratelimit import limit_meta
from app.render import render
from app.terms import TERMS_EFFECTIVE_DATE, TERMS_VERSION

router = APIRouter(tags=["meta"], dependencies=[Depends(limit_meta)])

FIELD_LIMITS = {
    "name": 200,
    "email": 320,
    "subject": 500,
    "message": 20_000,
    "extra_fields": 20,
    "extra_field_key": 100,
    "extra_field_value": 1000,
}

ERROR_SEMANTICS = {
    "403": "Email not verified, Origin/Referer mismatch, or the detected country is missing or not allowed",
    "410": "Endpoint expired — extend it from the manage page to revive it",
    "413": "Submission body over the size cap",
    "422": "A field is over its length cap, or the origin or ISO country code is invalid",
    "429": "Rate limited — slow down and retry (Retry-After header on submit)",
    "502": "The mail provider failed to deliver — the submission is still stored; try again",
}


@router.get("/llms.txt", response_class=PlainTextResponse)
def llms_txt(settings: Settings = Depends(get_settings)) -> str:
    return render("llms.txt", settings=settings)


@router.get("/for-coding-tools", response_class=HTMLResponse)
def for_coding_tools(settings: Settings = Depends(get_settings)) -> str:
    return render(
        "for-coding-tools.html", settings=settings, canonical_path="/for-coding-tools"
    )


@router.get("/api/info")
def api_info(settings: Settings = Depends(get_settings)) -> dict:
    base = settings.base_url.rstrip("/")
    return {
        "name": "Form2Email",
        "description": (
            "Turn any HTML form into an email. Create an endpoint with a "
            "destination address and the domain your form lives on, verify "
            "the email and accept the Terms of Service through the link we "
            "send, then point your form at the public URL — every submission "
            "lands in the destination inbox."
        ),
        "base_url": base,
        "docs": {
            "prompt_guide": f"{base}/for-coding-tools",
            "llms_txt": f"{base}/llms.txt",
            "openapi": f"{base}/openapi.json",
            "how_it_works": f"{base}/how-it-works",
            "terms": f"{base}/terms",
        },
        "authentication": "None — the API is unauthenticated; tokens are issued in responses",
        "terms": {
            "url": f"{base}/terms",
            "version": TERMS_VERSION,
            "effective_date": TERMS_EFFECTIVE_DATE,
            "acceptance_required": "Selecting the email activation link constitutes acceptance of the presented Terms version",
        },
        "verification_flow": [
            "POST /api/endpoints with destination_email + origin; allowed_countries defaults to ['US'] (null worldwide, [] block all)",
            "Open the email activation link (single-use, expires in 24h); its email includes the Terms summary and full-terms link",
            "Activating the endpoint constitutes acceptance of the presented Terms version and starts the 7-day active window",
            "Extend any time (+7 days per call, free) via POST <manage_url>/extend",
        ],
        "operations": {
            "create_endpoint": {
                "method": "POST",
                "path": "/api/endpoints",
                "content_type": "application/json",
                "request_fields": {
                    "destination_email": "EmailStr — inbox that receives submissions",
                    "origin": "Bare domain or http(s):// origin the form lives on; normalized to a hostname; exact match on submit, subdomains must be registered separately",
                    "allowed_countries": "Optional ISO-3166-1 alpha-2 list; default ['US']; null allows worldwide; [] blocks all; uppercase and deduplicated",
                },
                "response_fields": {
                    "public_url": "Form target URL — submissions POST here",
                    "manage_url": "API URL for status/countries/extend/resend (secret)",
                    "manage_page_url": "Human-friendly manage page (secret)",
                    "destination_email": "Echoed back",
                    "origin": "Normalized origin",
                    "allowed_countries": "Effective list, null for worldwide, or [] for block-all",
                    "verification": "always 'pending' on creation",
                },
            },
            "endpoint_status": {"method": "GET", "path": "<manage_url>"},
            "update_countries": {
                "method": "PUT",
                "path": "<manage_url>/countries",
                "body": {"allowed_countries": ["US", "CA"]},
                "note": "Use null for worldwide or [] to block all; takes effect immediately",
            },
            "extend": {
                "method": "POST",
                "path": "<manage_url>/extend",
                "note": "+7 days, free; revives expired endpoints; no-op on permanent endpoints",
            },
            "resend_verification": {"method": "POST", "path": "<manage_url>/verification"},
            "submit": {
                "method": "POST",
                "path": "<public_url>",
                "content_type": "application/x-www-form-urlencoded or application/json",
                "fields": {
                    "name": "optional, becomes part of the relay",
                    "email": "optional, becomes Reply-To on the relay",
                    "subject": "optional",
                    "message": "the body of the relay email",
                    "_redirect": "optional; browser submitters get a 303 here",
                    "anything else": "listed as additional fields in the relay",
                },
                "origin_rule": (
                    "Browser posts must carry an Origin/Referer matching the "
                    "registered origin exactly; requests with no origin "
                    "headers (curl, server-to-server) are always accepted."
                ),
                "country_rule": (
                    "Non-empty allowlists require CF-IPCountry to match; "
                    "missing/unknown locations are rejected. null allows all "
                    "countries and [] blocks all. Best-effort IP geolocation; "
                    "checked before submission storage or relay."
                ),
            },
        },
        "errors": ERROR_SEMANTICS,
        "rate_limits": {
            "endpoint_creation_per_ip_per_hour": settings.rate_limit_create_per_hour,
            "submissions_per_ip_per_minute": settings.rate_limit_submit_per_minute,
            "verification_emails_per_address_per_day": settings.rate_limit_verification_per_email_per_day,
            "submit_backoff_seconds": {
                "base": settings.rate_limit_submit_backoff_base_seconds,
                "max": settings.rate_limit_submit_backoff_max_seconds,
                "rule": "each attempt past the submit cap doubles the lockout",
            },
        },
        "limits": {
            "max_submission_body_bytes": settings.max_submission_body_bytes,
            "field_length_limits": FIELD_LIMITS,
            "endpoint_ttl_days": settings.default_ttl_days,
            "verification_token_ttl_hours": settings.verification_token_ttl_hours,
        },
        "deliverability": (
            f"Verification and relay emails are sent from {settings.mail_from} — "
            "destination inboxes should add it as a trusted sender."
        ),
    }
