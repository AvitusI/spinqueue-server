import pytest

from tests.conftest import _auth, make_session

pytestmark = pytest.mark.asyncio

SONG = {"title": "Sinaki", "artist": "Diamond Platnumz", "note": "for the birthday crew"}


async def _submit(client, code, user, song=SONG):
    resp = await client.post(
        f"/api/v1/sessions/{code}/requests", json=song, headers=_auth(user["token"])
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_patron_submits_request(client, dj, patron):
    session = await make_session(client, dj["token"])
    item = await _submit(client, session["join_code"], patron)
    assert item["status"] == "pending"
    assert item["vote_count"] == 0
    assert item["requester_name"] == "Patron One"


async def test_cannot_submit_to_closed_session(client, dj, patron):
    session = await make_session(client, dj["token"])
    await client.patch(
        f"/api/v1/sessions/{session['join_code']}",
        json={"is_active": False},
        headers=_auth(dj["token"]),
    )
    resp = await client.post(
        f"/api/v1/sessions/{session['join_code']}/requests",
        json=SONG,
        headers=_auth(patron["token"]),
    )
    assert resp.status_code == 409


async def test_voting_ranks_the_queue(client, dj, patron, patron2):
    code = (await make_session(client, dj["token"]))["join_code"]
    first = await _submit(client, code, patron, {"title": "Song A", "artist": "X"})
    second = await _submit(client, code, patron2, {"title": "Song B", "artist": "Y"})

    # patron and patron2 both upvote the second song -> it should rank first.
    r1 = await client.post(
        f"/api/v1/requests/{second['id']}/vote", headers=_auth(patron["token"])
    )
    assert r1.status_code == 200
    assert r1.json()["vote_count"] == 1
    await client.post(
        f"/api/v1/requests/{second['id']}/vote", headers=_auth(patron2["token"])
    )

    queue = await client.get(
        f"/api/v1/sessions/{code}/requests", headers=_auth(patron["token"])
    )
    ordered = queue.json()
    assert [q["id"] for q in ordered] == [second["id"], first["id"]]
    assert ordered[0]["vote_count"] == 2
    assert ordered[0]["has_voted"] is True  # patron voted for it


async def test_cannot_vote_twice(client, dj, patron):
    code = (await make_session(client, dj["token"]))["join_code"]
    item = await _submit(client, code, patron)
    first = await client.post(
        f"/api/v1/requests/{item['id']}/vote", headers=_auth(patron["token"])
    )
    assert first.status_code == 200
    second = await client.post(
        f"/api/v1/requests/{item['id']}/vote", headers=_auth(patron["token"])
    )
    assert second.status_code == 409


async def test_unvote(client, dj, patron):
    code = (await make_session(client, dj["token"]))["join_code"]
    item = await _submit(client, code, patron)
    await client.post(
        f"/api/v1/requests/{item['id']}/vote", headers=_auth(patron["token"])
    )
    resp = await client.delete(
        f"/api/v1/requests/{item['id']}/vote", headers=_auth(patron["token"])
    )
    assert resp.status_code == 200
    assert resp.json()["vote_count"] == 0


async def test_dj_moves_request_through_lifecycle(client, dj, patron):
    code = (await make_session(client, dj["token"]))["join_code"]
    item = await _submit(client, code, patron)

    for new_status in ["queued", "playing", "played"]:
        resp = await client.patch(
            f"/api/v1/requests/{item['id']}",
            json={"status": new_status},
            headers=_auth(dj["token"]),
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["status"] == new_status


async def test_illegal_status_transition(client, dj, patron):
    code = (await make_session(client, dj["token"]))["join_code"]
    item = await _submit(client, code, patron)
    # pending -> played is not allowed
    resp = await client.patch(
        f"/api/v1/requests/{item['id']}",
        json={"status": "played"},
        headers=_auth(dj["token"]),
    )
    assert resp.status_code == 409


async def test_patron_cannot_change_status(client, dj, patron):
    code = (await make_session(client, dj["token"]))["join_code"]
    item = await _submit(client, code, patron)
    resp = await client.patch(
        f"/api/v1/requests/{item['id']}",
        json={"status": "queued"},
        headers=_auth(patron["token"]),
    )
    assert resp.status_code == 403


async def test_played_songs_hidden_from_default_queue(client, dj, patron):
    code = (await make_session(client, dj["token"]))["join_code"]
    item = await _submit(client, code, patron)
    for new_status in ["queued", "playing", "played"]:
        await client.patch(
            f"/api/v1/requests/{item['id']}",
            json={"status": new_status},
            headers=_auth(dj["token"]),
        )
    default_queue = await client.get(
        f"/api/v1/sessions/{code}/requests", headers=_auth(patron["token"])
    )
    assert default_queue.json() == []

    full = await client.get(
        f"/api/v1/sessions/{code}/requests?include_all=true",
        headers=_auth(patron["token"]),
    )
    assert len(full.json()) == 1
