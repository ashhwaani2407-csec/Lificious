"""Phase 0 tests: UUIDv7 ordering, AES-GCM field & passphrase crypto, backup/restore, snapshots."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.core.crypto import ENC_PREFIX, CryptoService
from app.database import get_conn, uuid7
from app.main import create_app


@pytest.fixture()
def client(tmp_path: Path) -> TestClient:
    app = create_app(data_dir=tmp_path / "data", db_path=tmp_path / "test.db")
    return TestClient(app)


def test_uuid7_time_sortable() -> None:
    id1 = uuid7()
    time.sleep(0.002)
    id2 = uuid7()
    assert len(id1) == 36
    assert id1 < id2


def test_field_and_passphrase_crypto(tmp_path: Path) -> None:
    crypto = CryptoService(tmp_path / ".master.key")
    secret = '{"mood": 2, "note": "private entry"}'
    token = crypto.encrypt_text(secret)
    assert token.startswith(ENC_PREFIX)
    assert crypto.decrypt_text(token) == secret

    envelope = CryptoService.encrypt_with_passphrase(secret, "my-strong-pass")
    assert envelope["format"] == "lifeos-encrypted-backup-v1"
    assert CryptoService.decrypt_with_passphrase(envelope, "my-strong-pass") == secret
    with pytest.raises(Exception):
        CryptoService.decrypt_with_passphrase(envelope, "wrong-pass")


def test_health_profile_and_encrypted_backup_restore(client: TestClient, tmp_path: Path) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"

    # Update profile
    r = client.put(
        "/api/profile",
        json={
            "display_name": "Alex",
            "weight_kg": 75.0,
            "height_cm": 175.0,
            "fitness_goal": "cut",
            "bio": "Stay consistent",
            "occupation": "Developer",
            "city": "Bengaluru",
            "sleep_target_hours": 8.0,
            "daily_water_liters": 3.5,
            "daily_steps_goal": 10000,
            "risk_profile": "aggressive",
            "avatar_data": "data:image/jpeg;base64,ZmFrZQ==",
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["display_name"] == "Alex"
    assert body["nutrition_targets"]["goal"] == "cut"
    assert body["nutrition_targets"]["required_calories"] < body["nutrition_targets"]["tdee"]
    assert body["bmi"] == 24.5
    assert body["bmi_category"] == "Healthy"
    assert body["occupation"] == "Developer"
    assert body["avatar_data"].startswith("data:image/jpeg")

    # Insert an encrypted weird entry directly to verify backup roundtrip
    db_path = client.app.state.settings.db_path
    crypto: CryptoService = client.app.state.crypto
    enc_payload = crypto.encrypt_text('{"secret": "diary thought"}')
    with get_conn(db_path) as conn:
        conn.execute(
            """
            INSERT INTO weird_entries (id, entry_date, title, payload_raw, is_encrypted, tags_json, created_at, updated_at)
            VALUES (?, '2026-12-20', 'Hidden', ?, 1, '["privacy"]', '2026-12-20T00:00:00Z', '2026-12-20T00:00:00Z')
            """,
            (uuid7(), enc_payload),
        )

    # Export encrypted backup
    exp = client.post("/api/backup/export", json={"passphrase": "vault-password"})
    assert exp.status_code == 200
    bundle = exp.json()
    assert bundle["format"] == "lifeos-encrypted-backup-v1"

    # Restore into a brand-new app/db instance
    fresh_app = create_app(data_dir=tmp_path / "fresh_data", db_path=tmp_path / "fresh.db")
    fresh_client = TestClient(fresh_app)

    bad = fresh_client.post("/api/backup/restore", json={"bundle": bundle, "passphrase": "wrong"})
    assert bad.status_code == 400

    ok = fresh_client.post("/api/backup/restore", json={"bundle": bundle, "passphrase": "vault-password"})
    assert ok.status_code == 200
    assert ok.json()["counts"]["weird_entries"] == 1

    # Verify fresh app decrypted and re-encrypted with its own key cleanly
    prof = fresh_client.get("/api/profile").json()
    assert prof["display_name"] == "Alex"
    with get_conn(fresh_app.state.settings.db_path) as conn:
        row = conn.execute("SELECT payload_raw, is_encrypted FROM weird_entries").fetchone()
        assert row["is_encrypted"] == 1
        assert fresh_app.state.crypto.decrypt_text(row["payload_raw"]) == '{"secret": "diary thought"}'


def test_consistency_endpoint_smoke(client: TestClient) -> None:
    r = client.get("/api/consistency?days=7")
    assert r.status_code == 200
    data = r.json()
    assert data["window_days"] == 7
    assert len(data["daily_series"]) == 7


def test_profile_auth_register_login_and_lock(client: TestClient) -> None:
    st0 = client.get("/api/auth/status").json()
    assert st0["has_accounts"] is False
    assert st0["lock_enabled"] is False

    reg = client.post(
        "/api/auth/register",
        json={"username": "aswan", "email": "a@example.com", "password": "secret123"},
    )
    assert reg.status_code == 201
    token = reg.json()["token"]

    # Enable lock
    lk = client.post("/api/auth/lock", json={"enabled": True}, headers={"Authorization": f"Bearer {token}"})
    assert lk.status_code == 200
    assert lk.json()["lock_enabled"] is True

    # Unauthenticated request blocked with 401; authenticated request passes
    assert client.get("/api/profile").status_code == 401
    assert client.get("/api/profile", headers={"Authorization": f"Bearer {token}"}).status_code == 200

    # Logout invalidates token, then login issues a fresh one
    client.post("/api/auth/logout", headers={"Authorization": f"Bearer {token}"})
    assert client.get("/api/profile", headers={"Authorization": f"Bearer {token}"}).status_code == 401

    bad = client.post("/api/auth/login", json={"username": "aswan", "password": "wrong"})
    assert bad.status_code == 401

    ok = client.post("/api/auth/login", json={"username": "aswan", "password": "secret123"})
    assert ok.status_code == 200
    new_token = ok.json()["token"]
    assert client.get("/api/profile", headers={"Authorization": f"Bearer {new_token}"}).status_code == 200

    # Login by email works too
    ok_email = client.post("/api/auth/login", json={"username": "a@example.com", "password": "secret123"})
    assert ok_email.status_code == 200
    tok2 = ok_email.json()["token"]

    # Sessions list shows multiple active sessions without raw tokens
    sess_res = client.get("/api/auth/sessions", headers={"Authorization": f"Bearer {tok2}"})
    assert sess_res.status_code == 200
    assert len(sess_res.json()["sessions"]) >= 2
    assert "token" not in sess_res.json()["sessions"][0]

    # Change password + revoke other sessions invalidates old token
    cp = client.post(
        "/api/auth/change-password",
        json={"current_password": "secret123", "new_password": "newSecret!9", "revoke_other_sessions": True},
        headers={"Authorization": f"Bearer {tok2}"},
    )
    assert cp.status_code == 200
    assert cp.json()["revoked_other_sessions"] >= 1
    assert client.get("/api/profile", headers={"Authorization": f"Bearer {new_token}"}).status_code == 401
    assert client.get("/api/profile", headers={"Authorization": f"Bearer {tok2}"}).status_code == 200

    # Old password fails, new password works
    assert client.post("/api/auth/login", json={"username": "aswan", "password": "secret123"}).status_code == 401
    assert client.post("/api/auth/login", json={"username": "aswan", "password": "newSecret!9"}).status_code == 200
