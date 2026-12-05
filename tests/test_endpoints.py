from asyncio import run

from app.config import Settings, get_settings
from app.main import app
from app.security import hash_token
from app.terms import TERMS_VERSION
from tests.conftest import (
    create_endpoint,
    create_verified_endpoint,
    get_verification_url,
    verify_endpoint,
)


def test_create_endpoint_returns_urls_and_sends_verification(client, fake_mailer):
    payload = create_endpoint(client)

    assert payload["verification"] == "pending"
    assert payload["destination_email"] == "owner@example.com"
    assert payload["origin"] == "example.com"
    assert payload["allowed_countries"] == ["US"]
    assert payload["public_url"].startswith("http://testserver/f/")
    assert payload["manage_url"].startswith("http://testserver/api/endpoints/")
    assert payload["manage_page_url"].startswith("http://testserver/manage/")
    assert len(fake_mailer.sent) == 1
    assert fake_mailer.sent[0]["to"] == "owner@example.com"
    assert "http://testserver/verify/" in fake_mailer.sent[0]["html"]
    assert f"terms_version={TERMS_VERSION}" in get_verification_url(fake_mailer)
    assert "example.com" in fake_mailer.sent[0]["html"]
    assert "http://testserver/terms" in fake_mailer.sent[0]["html"]
    assert "Verify email &amp; activate endpoint" in fake_mailer.sent[0]["html"]
    assert "Terms summary" in fake_mailer.sent[0]["html"]
    assert "Only US" in fake_mailer.sent[0]["html"]
    assert "spam, phishing, malware" in fake_mailer.sent[0]["html"]
    assert "By selecting the activation button below, you agree" in fake_mailer.sent[0]["html"]
    assert 'name="terms_accepted"' not in fake_mailer.sent[0]["html"]
    # The email must also carry the URLs — raw tokens are unrecoverable later.
    assert payload["public_url"] in fake_mailer.sent[0]["html"]
    # The email links to the manage page, not the raw manage API URL.
    assert payload["manage_page_url"] in fake_mailer.sent[0]["html"]
    assert payload["manage_url"] not in fake_mailer.sent[0]["html"]


def test_origin_is_normalized_from_url(client):
    payload = create_endpoint(client, origin="https://Example.com")
    assert payload["origin"] == "example.com"


def test_origin_is_normalized_from_bare_domain_with_port(client):
    payload = create_endpoint(client, origin="Example.com:443")
    assert payload["origin"] == "example.com"


def test_create_endpoint_rejects_origin_with_path(client):
    response = client.post(
        "/api/endpoints",
        json={
            "destination_email": "owner@example.com",
            "origin": "https://example.com/some/page",
        },
    )
    assert response.status_code == 422


def test_create_endpoint_rejects_non_http_origin(client):
    response = client.post(
        "/api/endpoints",
        json={"destination_email": "owner@example.com", "origin": "ftp://example.com"},
    )
    assert response.status_code == 422


def test_origin_accepts_localhost(client):
    payload = create_endpoint(client, origin="http://localhost:3000")
    assert payload["origin"] == "localhost"


def test_create_endpoint_rejects_invalid_origin(client):
    response = client.post(
        "/api/endpoints",
        json={"destination_email": "owner@example.com", "origin": "not a domain!"},
    )
    assert response.status_code == 422


def test_country_codes_are_normalized_and_deduplicated(client):
    payload = create_endpoint(
        client, allowed_countries=[" us", "CA", "US", " ca "]
    )
    assert payload["allowed_countries"] == ["US", "CA"]


def test_country_filter_null_and_empty_roundtrip(client):
    for allowed in (None, []):
        payload = create_endpoint(client, allowed_countries=allowed)
        assert payload["allowed_countries"] == allowed
        status = client.get(payload["manage_url"]).json()
        assert status["allowed_countries"] == allowed


def test_create_endpoint_rejects_invalid_country_code(client):
    response = client.post(
        "/api/endpoints",
        json={
            "destination_email": "owner@example.com",
            "origin": "example.com",
            "allowed_countries": ["US", "ZZ"],
        },
    )
    assert response.status_code == 422


def test_create_endpoint_requires_origin(client):
    response = client.post(
        "/api/endpoints", json={"destination_email": "owner@example.com"}
    )
    assert response.status_code == 422


def test_create_endpoint_rejects_invalid_email(client):
    response = client.post("/api/endpoints", json={"destination_email": "not-an-email"})
    assert response.status_code == 422


def test_verify_activates_endpoint(client, fake_mailer, store):
    payload = create_endpoint(client)
    verify_endpoint(client, fake_mailer)

    status = client.get(payload["manage_url"]).json()
    assert status["origin"] == "example.com"
    assert status["verified"] is True
    assert status["active"] is True
    assert status["expires_at"] is not None
    assert 6.9 < status["days_remaining"] <= 7.0

    manage_token = payload["manage_url"].rsplit("/", 1)[-1]
    endpoint = run(store.get_by_manage_token(hash_token(manage_token)))
    assert endpoint.terms_version == TERMS_VERSION
    assert endpoint.terms_accepted_at == endpoint.email_verified_at


def test_outdated_terms_link_requires_review_before_activation(
    client, fake_mailer, store
):
    payload = create_endpoint(client)
    verify_url = get_verification_url(fake_mailer)
    outdated_url = verify_url.split("?")[0] + "?terms_version=outdated"

    response = client.get(outdated_url)

    assert response.status_code == 200
    assert 'name="terms_accepted"' not in response.text
    assert 'meta name="robots" content="noindex, nofollow"' in response.text
    assert "Terms of Service have changed" in response.text
    assert TERMS_VERSION in response.text
    assert client.get(payload["manage_url"]).json()["verified"] is False
    assert client.post(payload["public_url"], data={}).status_code == 403
    manage_token = payload["manage_url"].rsplit("/", 1)[-1]
    endpoint = run(store.get_by_manage_token(hash_token(manage_token)))
    assert endpoint.terms_version is None
    assert endpoint.terms_accepted_at is None

    assert client.get(verify_url).status_code == 200
    assert client.get(payload["manage_url"]).json()["verified"] is True


def test_verification_link_is_single_use(client, fake_mailer):
    create_endpoint(client)
    verify_url = get_verification_url(fake_mailer)

    assert client.get(verify_url).status_code == 200
    assert client.get(verify_url).status_code == 404


def test_unknown_verification_token_is_404(client):
    response = client.get(
        f"/verify/does-not-exist?terms_version={TERMS_VERSION}"
    )
    assert response.status_code == 404


def test_manage_url_requires_valid_token(client):
    assert client.get("/api/endpoints/nope").status_code == 404


def test_manage_updates_all_country_filter_states(client):
    payload = create_endpoint(client)

    for allowed in ([], None, [" ca ", "US", "ca"]):
        response = client.put(
            f"{payload['manage_url']}/countries",
            json={"allowed_countries": allowed},
        )
        assert response.status_code == 200
        expected = ["CA", "US"] if allowed else allowed
        assert response.json()["allowed_countries"] == expected
        assert client.get(payload["manage_url"]).json()["allowed_countries"] == expected


def test_manage_country_update_rejects_invalid_code_and_bad_token(client):
    payload = create_endpoint(client)
    response = client.put(
        f"{payload['manage_url']}/countries",
        json={"allowed_countries": ["ZZ"]},
    )
    assert response.status_code == 422
    assert client.get(payload["manage_url"]).json()["allowed_countries"] == ["US"]

    response = client.put(
        "/api/endpoints/nope/countries", json={"allowed_countries": None}
    )
    assert response.status_code == 404


def test_resend_verification_rotates_token(client, fake_mailer):
    payload = create_endpoint(client)
    first_url = get_verification_url(fake_mailer)
    assert client.put(
        f"{payload['manage_url']}/countries",
        json={"allowed_countries": ["CA"]},
    ).status_code == 200

    response = client.post(f"{payload['manage_url']}/verification")
    assert response.status_code == 200
    second_url = get_verification_url(fake_mailer)
    assert second_url != first_url
    assert "Only CA" in fake_mailer.sent[-1]["html"]
    # Resending can't re-include the URLs — raw tokens are unrecoverable server-side.
    assert payload["public_url"] not in fake_mailer.sent[-1]["html"]

    # Old token is dead, new token verifies.
    assert client.get(first_url).status_code == 404
    assert client.get(second_url).status_code == 200


def test_resend_verification_after_verified_conflicts(client, fake_mailer):
    payload = create_verified_endpoint(client, fake_mailer)
    response = client.post(f"{payload['manage_url']}/verification")
    assert response.status_code == 409


def test_create_rolls_back_when_verification_email_fails(client, fake_mailer, store):
    deleted_ids: list[str] = []
    real_delete = store.delete_endpoint

    async def spy_delete(endpoint_id: str) -> None:
        deleted_ids.append(endpoint_id)
        await real_delete(endpoint_id)

    store.delete_endpoint = spy_delete
    fake_mailer.fail = True
    response = client.post(
        "/api/endpoints",
        json={"destination_email": "owner@example.com", "origin": "example.com"},
    )
    assert response.status_code == 502
    assert len(deleted_ids) == 1  # the orphan endpoint was rolled back


def test_create_rate_limited_per_ip(client):
    body = {"destination_email": "owner@example.com", "origin": "example.com"}
    for _ in range(5):
        assert client.post("/api/endpoints", json=body).status_code == 201
    response = client.post("/api/endpoints", json=body)
    assert response.status_code == 429


def _cap_verification_emails(limit: int) -> None:
    app.dependency_overrides[get_settings] = lambda: Settings(
        base_url="http://testserver",
        rate_limit_verification_per_email_per_day=limit,
        rate_limit_create_per_hour=50,
    )


def test_verification_emails_capped_per_address(client):
    _cap_verification_emails(2)
    body = {"destination_email": "owner@example.com", "origin": "example.com"}
    assert client.post("/api/endpoints", json=body).status_code == 201
    assert client.post("/api/endpoints", json=body).status_code == 201
    assert client.post("/api/endpoints", json=body).status_code == 429
    # A different destination address has its own bucket.
    other = {"destination_email": "someone-else@example.com", "origin": "example.com"}
    assert client.post("/api/endpoints", json=other).status_code == 201


def test_resend_verification_shares_the_per_address_cap(client):
    _cap_verification_emails(1)
    payload = create_endpoint(client)  # sends the one allowed email
    response = client.post(f"{payload['manage_url']}/verification")
    assert response.status_code == 429
