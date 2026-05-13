from app.services.facility_dedupe import (
    cluster_by_normalized_phone,
    name_token_jaccard,
    pair_duplicate_strength,
    pick_cluster_keeper,
)
from app.services.facility_validation import looks_like_synthetic_name_clone


def test_cluster_by_normalized_phone():
    rows = [
        {"id": "1", "name": "Addington Hospital", "phone": "+27313272000", "latitude": -29.86, "longitude": 31.04},
        {"id": "2", "name": "Addington Hospital X", "phone": "+27 31 327 2000", "latitude": -29.861, "longitude": 31.041},
        {"id": "3", "name": "Other", "phone": "+27110000000", "latitude": -29.0, "longitude": 31.0},
    ]
    c = cluster_by_normalized_phone(rows)
    assert "27313272000" in c
    assert len(c["27313272000"]) == 2


def test_pick_cluster_keeper_prefers_non_synthetic():
    cluster = [
        {"id": "x", "name": "Beatrice Street Clinic Berea 15", "phone": "+27310000000", "verified": False},
        {"id": "y", "name": "Beatrice Street Clinic", "phone": "+27310000000", "verified": True},
    ]
    k = pick_cluster_keeper(cluster, same_phone=True)
    assert k["id"] == "y"


def test_name_token_jaccard():
    assert name_token_jaccard("Addington Hospital", "Addington Hospital South") > 0.4


def test_pair_duplicate_strength_phone_and_geo():
    a = {"name": "A", "phone": "+27111222333", "latitude": -29.86, "longitude": 31.02, "address": "1 Main Rd"}
    b = {"name": "A Branch", "phone": "+27111222333", "latitude": -29.8601, "longitude": 31.0201, "address": "1 Main Rd"}
    s = pair_duplicate_strength(a, b, same_phone=True)
    assert s >= 0.7


def test_unjani_suburb_clone_detected():
    assert looks_like_synthetic_name_clone("Unjani Clinic Durban Amanzimtoti 13") is True
    assert looks_like_synthetic_name_clone("Unjani Clinic Durban") is False
