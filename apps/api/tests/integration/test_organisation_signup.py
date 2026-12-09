"""Organisation accounts: sign-up with an organisation, unique names, profiles, the viewer role,
suspension, and referral links."""

import asyncio

import pytest
from sqlalchemy import text

from app.api import API_PREFIX
from app.organisations.profile import normalise_organisation_name
from tests.integration.conftest import PASSWORD, assert_error_envelope, login
from tests.integration.test_organisation_users import add_learner, headers_for

API = API_PREFIX


def signup(email: str, organisation: dict | None = None, **extra) -> dict:
    body = {"full_name": "Olu Owner", "email": email, "phone": "08000000000", "password": PASSWORD}
    if organisation is not None:
        body |= {"account_type": "organisation", "organisation": organisation}
    return body | extra


async def register_organisation(client, email: str, name: str, **organisation):
    return await client.post(
        f"{API}/auth/register", json=signup(email, {"name": name, **organisation})
    )


async def me(client, email: str) -> dict:
    token = (await login(client, email)).json()["access_token"]
    response = await client.get(f"{API}/accounts/me", headers={"Authorization": f"Bearer {token}"})
    return response.json()["data"] | {"headers": {"Authorization": f"Bearer {token}"}}


@pytest.mark.parametrize(
    ("name", "normalized"),
    [
        ("Acme Ltd", "acme ltd"),
        ("  ACME   Ltd ", "acme ltd"),
        ("Ａｃｍｅ Ltd", "acme ltd"),  # full-width letters and a no-break space
        ("Straße", "strasse"),
    ],
)
def test_names_are_compared_without_case_spacing_or_unicode_form(name, normalized):
    assert normalise_organisation_name(name) == normalized


async def test_an_organisation_sign_up_creates_the_organisation_with_its_owner(client, db):
    response = await register_organisation(
        client,
        "olu@acme.example.com",
        "Acme Ltd",
        industry="Retail",
        size="11-50",
        website="https://acme.example.com",
        contact_email="hello@acme.example.com",
        country="Nigeria",
        description="Shops",
    )
    assert response.status_code == 200, response.text

    account = await me(client, "olu@acme.example.com")
    assert account["organisation_role"] == "owner"
    assert account["account_type"] == "organisation_admin"
    assert account["account_kind"] == "organisation"
    assert "organisation.manage" in account["permissions"]

    organisation = (await client.get(f"{API}/organisations/me", headers=account["headers"])).json()[
        "data"
    ]
    assert organisation["name"] == "Acme Ltd"
    assert organisation["website"] == "https://acme.example.com/"
    assert (organisation["country"], organisation["contact_email"]) == (
        "Nigeria",
        "hello@acme.example.com",
    )
    assert db.execute(text("SELECT name_normalized FROM organisations")).scalar_one() == "acme ltd"


async def test_an_individual_sign_up_is_unchanged(client, db):
    response = await client.post(f"{API}/auth/register", json=signup("ada@example.com"))
    assert response.status_code == 200, response.text
    account = await me(client, "ada@example.com")
    assert (account["account_kind"], account["organisation_id"], account["permissions"]) == (
        "individual",
        None,
        [],
    )
    assert db.execute(text("SELECT count(*) FROM organisations")).scalar_one() == 0


@pytest.mark.parametrize(
    "body", [{"account_type": "organisation"}, {"organisation": {"name": "X"}}]
)
async def test_organisation_details_go_with_an_organisation_account_only(client, body):
    response = await client.post(f"{API}/auth/register", json=signup("ada@example.com") | body)
    assert response.status_code == 422


@pytest.mark.parametrize("taken", ["acme ltd", "  ACME   LTD", "Ａｃｍｅ Ltd"])
async def test_a_taken_name_is_409_and_leaves_no_account_behind(client, db, taken):
    assert (
        await register_organisation(client, "olu@acme.example.com", "Acme Ltd")
    ).status_code == 200
    response = await register_organisation(client, "bola@other.example.com", taken)
    assert_error_envelope(response, 409, "organisation_name_taken")
    assert (
        db.execute(
            text("SELECT count(*) FROM learner WHERE email = 'bola@other.example.com'")
        ).scalar_one()
        == 0
    )
    assert db.execute(text("SELECT count(*) FROM organisations")).scalar_one() == 1


async def test_two_sign_ups_for_one_name_at_the_same_moment_make_one_organisation(client, db):
    first, second = await asyncio.gather(
        register_organisation(client, "a@one.example.com", "Same Name"),
        register_organisation(client, "b@two.example.com", "same  name"),
    )
    assert sorted([first.status_code, second.status_code]) == [200, 409]
    loser = first if first.status_code == 409 else second
    assert_error_envelope(loser, 409, "organisation_name_taken")
    assert db.execute(text("SELECT count(*) FROM organisations")).scalar_one() == 1
    assert db.execute(text("SELECT count(*) FROM organisation_members")).scalar_one() == 1


async def test_owners_change_the_profile_and_the_name_stays_unique(client, db):
    await register_organisation(client, "olu@acme.example.com", "Acme Ltd")
    await register_organisation(client, "zed@globex.example.com", "Globex")
    owner = await me(client, "olu@acme.example.com")
    url = f"{API}/organisations/{owner['organisation_id']}"

    changed = await client.patch(
        url, headers=owner["headers"], json={"name": "Acme Group", "country": "Ghana"}
    )
    assert changed.status_code == 200, changed.text
    assert (changed.json()["data"]["name"], changed.json()["data"]["country"]) == (
        "Acme Group",
        "Ghana",
    )
    # Its own name in another case is fine; another organisation's is not
    assert (
        await client.patch(url, headers=owner["headers"], json={"name": "ACME GROUP"})
    ).status_code == 200
    taken = await client.patch(url, headers=owner["headers"], json={"name": " globex "})
    assert_error_envelope(taken, 409, "organisation_name_taken")
    assert (
        await client.patch(url, headers=owner["headers"], json={"name": None})
    ).status_code == 422

    # Another organisation's id is 404, never a change
    globex = await me(client, "zed@globex.example.com")
    other = await client.patch(
        f"{API}/organisations/{globex['organisation_id']}",
        headers=owner["headers"],
        json={"name": "Hijacked"},
    )
    assert other.status_code == 404


async def test_a_viewer_reads_everything_and_changes_nothing(client, db):
    await register_organisation(client, "olu@acme.example.com", "Acme Ltd")
    owner = await me(client, "olu@acme.example.com")
    viewer_id = add_learner(db, "vic")
    added = await client.post(
        f"{API}/organisations/{owner['organisation_id']}/users",
        headers=owner["headers"],
        json={"email": "vic@example.com", "role": "viewer"},
    )
    assert added.status_code == 201, added.text
    viewer = headers_for(db, viewer_id)
    oid = owner["organisation_id"]

    account = (await client.get(f"{API}/accounts/me", headers=viewer)).json()["data"]
    assert (account["organisation_role"], account["account_kind"]) == ("viewer", "organisation")
    assert all(permission.endswith(".read") for permission in account["permissions"])

    for path in (
        "/organisations/me",
        f"/organisations/{oid}/members",
        f"/organisations/{oid}/audits",
    ):
        assert (await client.get(f"{API}{path}", headers=viewer)).status_code == 200, path
    assert (await client.get(f"{API}/recruiter/candidates", headers=viewer)).status_code == 200
    refused = [
        await client.patch(f"{API}/organisations/{oid}", headers=viewer, json={"name": "X"}),
        await client.post(
            f"{API}/organisations/{oid}/users",
            headers=viewer,
            json={"email": "olu@acme.example.com", "role": "admin"},
        ),
        await client.post(
            f"{API}/organisations/{oid}/members", headers=viewer, json={"members": []}
        ),
    ]
    assert [r.status_code for r in refused] == [403, 403, 403]

    removed = await client.delete(
        f"{API}/organisations/{oid}/users/{viewer_id}", headers=owner["headers"]
    )
    assert removed.status_code in (200, 204)
    account = (await client.get(f"{API}/accounts/me", headers=viewer)).json()["data"]
    assert account["account_kind"] == "individual"


async def test_a_suspended_organisation_is_refused_on_every_organisation_route(client, db):
    await register_organisation(client, "olu@acme.example.com", "Acme Ltd")
    owner = await me(client, "olu@acme.example.com")
    db.execute(text("UPDATE organisations SET suspended_at = now()"))
    db.commit()
    response = await client.get(f"{API}/organisations/me", headers=owner["headers"])
    assert_error_envelope(response, 403, "organisation_suspended")
    # The account itself still works
    assert (await client.get(f"{API}/accounts/me", headers=owner["headers"])).status_code == 200


async def test_a_referral_link_records_one_sign_up(client, db):
    referrer_id = add_learner(db, "ref")
    headers = headers_for(db, referrer_id)
    link = await client.post(f"{API}/referrals", headers=headers, json={})
    assert link.status_code == 201, link.text
    code = link.json()["data"]["code"]
    assert link.json()["data"]["url"].endswith(f"/sign-up?ref={code}")
    only_for = (
        await client.post(
            f"{API}/referrals", headers=headers, json={"invited_email": "X@Y.example.com"}
        )
    ).json()["data"]

    joined = await client.post(
        f"{API}/auth/register", json=signup("new@x.example.com", referral_code=code)
    )
    assert joined.status_code == 200
    # Used, unknown, or for someone else: the sign-up still works and nothing is recorded
    again = await client.post(
        f"{API}/auth/register", json=signup("two@x.example.com", referral_code=code)
    )
    wrong = await client.post(
        f"{API}/auth/register", json=signup("three@x.example.com", referral_code=only_for["code"])
    )
    unknown = await client.post(
        f"{API}/auth/register", json=signup("four@x.example.com", referral_code="nope")
    )
    assert [again.status_code, wrong.status_code, unknown.status_code] == [200, 200, 200]

    listed = (await client.get(f"{API}/referrals", headers=headers)).json()["data"]
    assert [(r["code"], r["signed_up"]) for r in listed] == [
        (only_for["code"], False),
        (code, True),
    ]
    assert only_for["invited_email"] == "x@y.example.com"
    assert (await client.get(f"{API}/referrals")).status_code == 401
