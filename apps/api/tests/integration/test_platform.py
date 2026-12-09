"""Feature flags (GET /features, flags.is_on) and the audit log (insert-only)."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.api import API_PREFIX
from app.db.session import AsyncSessionLocal
from app.platform import audit_log, flags
from tests.integration.test_organisation_users import add_learner, headers_for

FEATURES = f"{API_PREFIX}/features"


def add_flag(db, key: str, enabled: bool, organisation_ids: list[int] | None = None) -> None:
    db.execute(
        text("INSERT INTO feature_flags (key, enabled, organisation_ids) VALUES (:k, :e, :o)"),
        {"k": key, "e": enabled, "o": organisation_ids or []},
    )
    db.commit()


def add_organisation(db, name: str, member_id: int) -> int:
    org_id = db.execute(
        text("INSERT INTO organisations (name) VALUES (:n) RETURNING id"), {"n": name}
    ).scalar_one()
    db.execute(
        text(
            "INSERT INTO organisation_members (organisation_id, learner_id, role) "
            "VALUES (:o, :l, 'owner')"
        ),
        {"o": org_id, "l": member_id},
    )
    db.commit()
    return org_id


async def test_with_no_flags_every_feature_is_off(client):
    response = await client.get(FEATURES)
    assert response.status_code == 200
    assert response.json()["data"] == {"features": {}}
    async with AsyncSessionLocal() as session:
        assert await flags.is_on(session, "not_created_yet") is False


async def test_a_flag_on_for_one_organisation_is_on_only_for_its_members(client, db):
    member = add_learner(db, "ada")
    outsider = add_learner(db, "bola")
    stranger_org_member = add_learner(db, "chidi")
    org_id = add_organisation(db, "Acme", member)
    other_org = add_organisation(db, "Globex", stranger_org_member)
    add_flag(db, "assessment_builder", enabled=False, organisation_ids=[org_id])
    add_flag(db, "everyone", enabled=True)

    def features(response) -> dict:
        assert response.status_code == 200
        return response.json()["data"]["features"]

    expected_off = {"assessment_builder": False, "everyone": True}
    assert features(await client.get(FEATURES)) == expected_off
    assert features(await client.get(FEATURES, headers=headers_for(db, outsider))) == expected_off
    assert (
        features(await client.get(FEATURES, headers=headers_for(db, stranger_org_member)))
        == expected_off
    )
    assert features(await client.get(FEATURES, headers=headers_for(db, member))) == {
        "assessment_builder": True,
        "everyone": True,
    }

    async with AsyncSessionLocal() as session:
        assert await flags.is_on(session, "assessment_builder", org_id) is True
        assert await flags.is_on(session, "assessment_builder", other_org) is False
        assert await flags.is_on(session, "assessment_builder") is False
        assert await flags.is_on(session, "everyone") is True


async def test_an_expired_or_bad_token_still_gets_the_public_flags(client, db):
    add_flag(db, "everyone", enabled=True)
    response = await client.get(FEATURES, headers={"Authorization": "Bearer not-a-token"})
    assert response.status_code == 200
    assert response.json()["data"]["features"] == {"everyone": True}


async def test_an_audit_entry_is_saved_with_the_change_and_never_holds_the_ip(db):
    async with AsyncSessionLocal() as session:
        entry = await audit_log.record(
            session,
            action="feature_flag.updated",
            actor_kind="system",
            target_type="feature_flag",
            target_id="assessment_builder",
            ip="203.0.113.7",
            details={"enabled": True},
        )
        await session.commit()
        entry_id = entry.id

    row = db.execute(
        text("SELECT action, actor_kind, target_id, ip_hash, metadata FROM audit_logs")
    ).one()
    assert row.action == "feature_flag.updated"
    assert row.actor_kind == "system"
    assert row.target_id == "assessment_builder"
    assert row.metadata == {"enabled": True}
    assert row.ip_hash and "203.0.113.7" not in row.ip_hash and len(row.ip_hash) == 64
    assert entry_id == 1


async def test_an_audit_entry_rolled_back_with_its_change_is_not_saved(db):
    async with AsyncSessionLocal() as session:
        await audit_log.record(session, action="x", actor_kind="system")
        await session.rollback()
    assert db.execute(text("SELECT count(*) FROM audit_logs")).scalar_one() == 0


async def test_audit_entries_cannot_be_changed(db):
    async with AsyncSessionLocal() as session:
        await audit_log.record(session, action="x", actor_kind="admin", actor_id=1)
        await session.commit()
    with pytest.raises(DBAPIError, match="cannot be changed"):
        db.execute(text("UPDATE audit_logs SET action = 'y'"))
    db.rollback()
    assert db.execute(text("SELECT action FROM audit_logs")).scalar_one() == "x"


async def test_the_actor_kind_is_checked_by_the_database(db):
    with pytest.raises(DBAPIError, match="ck_audit_logs_actor_kind"):
        db.execute(text("INSERT INTO audit_logs (actor_kind, action) VALUES ('robot', 'x')"))
    db.rollback()
