def register_and_login(client, email: str):
    client.post("/auth/register", json={"name": "Medication User", "email": email, "password": "StrongPass123!"})
    login = client.post("/auth/login", json={"email": email, "password": "StrongPass123!"})
    token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def create_medication(client, headers):
    created = client.post(
        "/medications",
        headers=headers,
        json={
            "medicine_name": "Vitamin C",
            "dosage": "500mg",
            "time": "08:00",
            "frequency": "Daily",
            "notes": "After breakfast",
            "active": True,
        },
    )
    assert created.status_code == 201
    return created.json()["id"]


def test_add_medication(client):
    headers = register_and_login(client, "med-add@example.com")
    medication_id = create_medication(client, headers)
    assert medication_id


def test_list_medications(client):
    headers = register_and_login(client, "med-list@example.com")
    create_medication(client, headers)
    response = client.get("/medications", headers=headers)
    assert response.status_code == 200
    assert len(response.json()) == 1


def test_mark_taken(client):
    headers = register_and_login(client, "med-taken@example.com")
    medication_id = create_medication(client, headers)
    response = client.patch(f"/medications/{medication_id}/taken", headers=headers)
    assert response.status_code == 200
    assert response.json()["streak_days"] >= 1


def test_mark_skipped(client):
    headers = register_and_login(client, "med-skipped@example.com")
    medication_id = create_medication(client, headers)
    response = client.patch(f"/medications/{medication_id}/skipped", headers=headers)
    assert response.status_code == 200
    assert response.json()["medication"]["id"] == medication_id


def test_delete_medication(client):
    headers = register_and_login(client, "med-delete@example.com")
    medication_id = create_medication(client, headers)
    deleted = client.delete(f"/medications/{medication_id}", headers=headers)
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True


def test_cannot_access_another_users_medication(client):
    user_a = register_and_login(client, "med-a@example.com")
    user_b = register_and_login(client, "med-b@example.com")
    medication_id = create_medication(client, user_a)
    response = client.patch(f"/medications/{medication_id}/taken", headers=user_b)
    assert response.status_code == 404
