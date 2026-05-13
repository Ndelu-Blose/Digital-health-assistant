from app.services.facility_trust import compute_verification_score, verification_tier


def test_verification_tier_buckets():
    assert verification_tier(80) == "VERIFIED"
    assert verification_tier(60) == "IMPORTED"
    assert verification_tier(40) == "NEEDS_REVIEW"
    assert verification_tier(10) == "LOW_SIGNAL"


def test_score_penalizes_synthetic_name():
    good = {"name": "Beatrice Street Clinic", "verified": True, "phone": "+2711", "latitude": -29.0, "longitude": 31.0, "source_urls": ["a", "b"]}
    bad = {**good, "name": "Beatrice Street Clinic Berea 15"}
    assert compute_verification_score(bad) < compute_verification_score(good)
