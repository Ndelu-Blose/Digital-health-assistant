from app.services.gemini_client import build_generate_content_url, normalize_model_name


def test_normalize_passes_short_id_unchanged():
    assert normalize_model_name("gemini-2.0-flash") == "gemini-2.0-flash"
    assert normalize_model_name("gemini-2.5-flash") == "gemini-2.5-flash"


def test_normalize_strips_models_prefix():
    assert normalize_model_name("models/gemini-2.0-flash") == "gemini-2.0-flash"
    assert normalize_model_name("models/gemini-2.5-flash") == "gemini-2.5-flash"


def test_normalize_trims_whitespace_and_falls_back_when_empty():
    assert normalize_model_name("  gemini-2.0-flash  ") == "gemini-2.0-flash"
    assert normalize_model_name("") == "gemini-2.0-flash"
    assert normalize_model_name("   ") == "gemini-2.0-flash"
    assert normalize_model_name("models/") == "gemini-2.0-flash"


def test_build_url_short_id():
    assert (
        build_generate_content_url("gemini-2.0-flash")
        == "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
    )


def test_build_url_does_not_double_prefix_models():
    # Caller passed `models/...` — the URL must not become `.../models/models/...`.
    url = build_generate_content_url("models/gemini-2.0-flash")
    assert url == (
        "https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent"
    )
    assert "models/models/" not in url
