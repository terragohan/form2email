from app.countries import COUNTRY_NAMES, COUNTRY_OPTIONS, ISO_COUNTRY_CODES


def test_iso_country_code_set_is_complete():
    assert len(ISO_COUNTRY_CODES) == 249
    assert {"US", "GB", "GI", "LK"} <= ISO_COUNTRY_CODES
    assert COUNTRY_NAMES["US"] == "United States of America"
    assert COUNTRY_NAMES["GB"].startswith("United Kingdom")
    assert len(COUNTRY_OPTIONS) == 249
    names = [name for _, name in COUNTRY_OPTIONS]
    assert names == sorted(names, key=str.casefold)
