from app.services.facility_validation import (
    looks_like_synthetic_name_clone,
    normalize_sa_phone_digits,
    validate_facility_row,
)


def test_detects_synthetic_suburb_clones():
    assert looks_like_synthetic_name_clone("Addington Hospital Musgrave 5") is True
    assert looks_like_synthetic_name_clone("Beatrice Street Clinic Berea 15") is True
    assert looks_like_synthetic_name_clone("Daynite Pharmacy Umlazi 7") is True
    assert looks_like_synthetic_name_clone("Overport Medical Clinic Glenwood 17") is True
    assert looks_like_synthetic_name_clone("Ahmed Al-Kadi Private Hospital Berea 19") is True
    assert looks_like_synthetic_name_clone("Scala Pharmacy Sydenham 3") is True
    assert looks_like_synthetic_name_clone("Sparkport City Pharmacy Phoenix 18") is True
    assert looks_like_synthetic_name_clone("Inkosi Albert Luthuli Central Hospital Mayville 2") is True
    assert looks_like_synthetic_name_clone("Life Westville Hospital Musgrave 1") is True
    assert looks_like_synthetic_name_clone("Victoria Mxenge Hospital South Beach 18") is True


def test_keeps_canonical_names():
    assert looks_like_synthetic_name_clone("Addington Hospital") is False
    assert looks_like_synthetic_name_clone("Beatrice Street Clinic") is False
    assert looks_like_synthetic_name_clone("Daynite Pharmacy") is False
    assert looks_like_synthetic_name_clone("Overport Medical Clinic") is False
    assert looks_like_synthetic_name_clone("Ahmed Al-Kadi Private Hospital") is False
    assert looks_like_synthetic_name_clone("Inkosi Albert Luthuli Central Hospital") is False
    assert looks_like_synthetic_name_clone("Life Westville Hospital") is False
    assert looks_like_synthetic_name_clone("Victoria Mxenge Hospital") is False
    assert looks_like_synthetic_name_clone("Scala Pharmacy") is False
    assert looks_like_synthetic_name_clone("Sparkport City Pharmacy") is False


def test_normalize_phone_digits():
    assert normalize_sa_phone_digits("+27 31 327 2000") == "27313272000"


def test_validate_minimal_good_row():
    row = {
        "name": "Test Clinic",
        "latitude": -29.86,
        "longitude": 31.02,
        "phone": "+27310000000",
        "accepts_email_booking": False,
    }
    assert validate_facility_row(row) == []


def test_validate_rejects_synthetic_name_when_enabled():
    row = {
        "name": "Addington Hospital Phoenix 6",
        "latitude": -29.86,
        "longitude": 31.02,
        "phone": "+27310000000",
        "accepts_email_booking": False,
    }
    assert any("synthetic" in e.lower() for e in validate_facility_row(row))


def test_validate_accepts_email_requires_address():
    row = {
        "name": "X",
        "latitude": -29.86,
        "longitude": 31.02,
        "phone": "+27310000000",
        "accepts_email_booking": True,
    }
    errs = validate_facility_row(row, reject_synthetic_names=False)
    assert any("email" in e.lower() for e in errs)
