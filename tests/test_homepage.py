import re

from tests.conftest import create_endpoint, create_verified_endpoint


def test_homepage_served(client):
    response = client.get("/")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert 'name="destination_email"' in response.text
    assert 'name="origin"' in response.text
    assert 'name="allowed_countries"' in response.text
    assert 'name="country_search"' not in response.text
    assert 'class="country-select"' in response.text
    assert "Add a country…" in response.text
    assert '<option value="US" data-code="US" data-name="United States of America">United States of America (US)</option>' in response.text
    assert response.text.count('data-name="') == 249
    assert "selectedCodes.add(countriesInput.value)" in response.text
    assert 'countriesInput.value = ""' in response.text
    assert 'id="country-chips"' in response.text
    assert 'class="country-chip"' in response.text
    assert 'aria-label="Remove United States of America (US)"' in response.text
    assert 'name="allow_all_countries"' in response.text
    assert "/api/endpoints" in response.text
    assert 'href="/how-it-works"' in response.text
    assert "/static/style.css" in response.text


def test_how_it_works_page(client):
    response = client.get("/how-it-works")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/html")
    assert "How it works" in response.text
    assert "permanent" in response.text.lower()
    assert "7 days" in response.text
    assert "410" in response.text


def test_terms_page_is_linked_and_versioned(client):
    response = client.get("/terms")

    assert response.status_code == 200
    assert "Terms of Service" in response.text
    assert "Version 2026-12-05" in response.text
    assert "Acceptable use" in response.text
    assert "Form submissions and visitor data" in response.text
    assert "US-based IP addresses by default" in response.text
    assert 'href="/terms"' in client.get("/").text


def test_manage_page_renders_pending_endpoint(client, fake_mailer):
    payload = create_endpoint(client)
    manage_token = payload["manage_page_url"].rsplit("/", 1)[-1]

    response = client.get(f"/manage/{manage_token}")
    assert response.status_code == 200
    assert "owner@example.com" in response.text
    assert "example.com" in response.text
    assert "Pending verification" in response.text
    assert "Resend verification email" in response.text
    assert "Country filtering" in response.text
    assert 'name="country_search"' not in response.text
    assert "Add a country…" in response.text
    assert '<option value="US" data-code="US" data-name="United States of America">United States of America (US)</option>' in response.text
    assert response.text.count('data-name="') == 249
    assert "selectedCodes.add(countryInput.value)" in response.text
    assert 'countryInput.value = ""' in response.text
    assert 'id="country-chips"' in response.text
    assert 'aria-label="Remove United States of America (US)"' in response.text
    assert '<button type="submit" class="secondary" id="save-countries-button">Save</button>' in response.text
    assert 'id="country-form"' in response.text


def test_manage_worldwide_override_disables_country_selection(client):
    payload = create_endpoint(client, allowed_countries=None)
    manage_token = payload["manage_page_url"].rsplit("/", 1)[-1]

    response = client.get(f"/manage/{manage_token}")

    assert response.status_code == 200
    assert "All countries" in response.text
    assert 'class="country-chip-empty"' in response.text
    assert re.search(r'<select[^>]*id="country-codes"[^>]*disabled', response.text)
    assert 'id="country-search"' not in response.text
    assert "checked" in response.text


def test_manage_block_all_shows_empty_chip_state(client):
    payload = create_endpoint(client, allowed_countries=[])
    manage_token = payload["manage_page_url"].rsplit("/", 1)[-1]

    response = client.get(f"/manage/{manage_token}")

    assert response.status_code == 200
    assert "No countries selected — submissions blocked" in response.text
    assert 'aria-label="Remove' not in response.text


def test_manage_page_renders_active_endpoint(client, fake_mailer):
    payload = create_verified_endpoint(client, fake_mailer)
    manage_token = payload["manage_page_url"].rsplit("/", 1)[-1]

    response = client.get(f"/manage/{manage_token}")
    assert response.status_code == 200
    assert "Active" in response.text
    assert "Extend 7 days" in response.text
    assert "days left" in response.text


def test_manage_page_unknown_token_is_404(client):
    response = client.get("/manage/does-not-exist")
    assert response.status_code == 404
    assert "not found" in response.text.lower()
