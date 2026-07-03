# SpinQueue — Real-Time DJ Song-Request API

The API behind a "request a song to the DJ" app for bars, restaurants and clubs.
A DJ opens a **session** and shares a short **join code** with the room. Patrons
enter the code, request songs, and **upvote** each other's picks — the queue is
ranked by votes and **streams live over WebSocket** to any screen watching.

Built with **FastAPI**, **async SQLAlchemy 2.0**, and native **WebSockets**.

> Part of a two-project backend portfolio. See also **SwiftShip** (a logistics &
> delivery tracking API) in the sibling folder.

---

## Highlights

- **Real-time queue over WebSocket** — submit, vote, or advance a song via REST and
  every connected screen updates instantly (`/ws/sessions/{code}`). The broadcast is
  handled by an in-memory `ConnectionManager` (swap for Redis pub/sub to scale out).
- **Vote-ranked queue** — the live queue is ordered by upvotes, ties broken by who
  asked first. One vote per user per song, enforced by a DB unique constraint.
- **Two roles** — `dj` (hosts sessions, controls the queue) and `patron` (requests &
  votes), with permission checks throughout.
- **Request lifecycle state machine** — `pending → queued → playing → played`
  (or `rejected`), with illegal transitions rejected.
- **Short, human-typable join codes** — 6 chars from an unambiguous alphabet
  (no `0/O`, `1/I`), guaranteed unique.
- **JWT auth** via the OAuth2 password flow.
- **21 passing tests**, including a true end-to-end WebSocket broadcast test.

## Tech stack

| Concern     | Choice                                   |
| ----------- | ---------------------------------------- |
| Framework   | FastAPI (REST + WebSocket)               |
| ORM         | SQLAlchemy 2.0 (async, typed `Mapped`)   |
| Database    | SQLite (via `aiosqlite`) — swap the URL for Postgres |
| Auth        | JWT (PyJWT) + bcrypt password hashing    |
| Validation  | Pydantic v2                              |
| Tests       | pytest + pytest-asyncio + httpx + TestClient |

## Architecture

```
app/
├── core/          # config, async DB engine, security (JWT/bcrypt), DI deps,
│   └── realtime.py    #   the WebSocket ConnectionManager (pub/sub fan-out)
├── models/        # ORM models (User, Session, SongRequest, Vote) + state machine
├── schemas/       # Pydantic request/response models
├── services/      # business logic (sessions, the vote-ranked queue, broadcasts)
├── routers/       # auth, sessions, requests, and the /ws WebSocket endpoint
└── main.py        # app factory + lifespan
tests/             # async REST suite + a live WebSocket test
scripts/seed.py    # demo DJ, patrons, a session and a pre-voted queue
```

## Quick start

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Interactive docs: **http://127.0.0.1:8000/docs**

Seed a live demo session (prints login creds + a join code):

```bash
python -m scripts.seed
```

## The flow, end to end

```bash
# 1. DJ registers and logs in
curl -X POST localhost:8000/api/v1/auth/register \
  -H 'Content-Type: application/json' \
  -d '{"email":"dj@x.io","display_name":"DJ X","password":"password1","role":"dj"}'

DJ=$(curl -s -X POST localhost:8000/api/v1/auth/login \
  -d 'username=dj@x.io&password=password1' | jq -r .access_token)

# 2. DJ opens a session -> returns a join_code
curl -X POST localhost:8000/api/v1/sessions -H "Authorization: Bearer $DJ" \
  -H 'Content-Type: application/json' \
  -d '{"name":"Friday Set","venue_name":"Club Bongo"}'

# 3. A patron submits a song, others upvote it
curl -X POST localhost:8000/api/v1/sessions/<CODE>/requests -H "Authorization: Bearer $PATRON" \
  -H 'Content-Type: application/json' -d '{"title":"Jibebe","artist":"Mbosso"}'
curl -X POST localhost:8000/api/v1/requests/1/vote -H "Authorization: Bearer $PATRON2"

# 4. The DJ advances the queue
curl -X PATCH localhost:8000/api/v1/requests/1 -H "Authorization: Bearer $DJ" \
  -H 'Content-Type: application/json' -d '{"status":"playing"}'
```

### Watching the queue live

Point any WebSocket client at the session — no auth needed (it's a read-only display,
like the screen behind the booth). Every REST mutation above pushes a fresh
`queue_update` message:

```js
const ws = new WebSocket("ws://localhost:8000/ws/sessions/<CODE>");
ws.onmessage = (e) => console.log(JSON.parse(e.data));
// { "type": "queue_update", "session_code": "...", "queue": [ ...ranked songs... ] }
```

## API overview

| Method & path                         | Who     | Purpose                              |
| ------------------------------------- | ------- | ------------------------------------ |
| `POST /auth/register`                 | public  | Register as patron or dj             |
| `POST /auth/login`                    | public  | Get a JWT                            |
| `GET  /auth/me`                       | any     | Current user                         |
| `POST /sessions`                      | dj      | Open a session (returns join code)   |
| `GET  /sessions`                      | dj      | List my sessions                     |
| `GET  /sessions/{code}`               | any     | Look up a session by code            |
| `PATCH /sessions/{code}`              | dj (owner) | Open / close a session            |
| `POST /sessions/{code}/requests`      | any     | Request a song                       |
| `GET  /sessions/{code}/requests`      | any     | The vote-ranked live queue           |
| `POST /requests/{id}/vote`            | any     | Upvote a song                        |
| `DELETE /requests/{id}/vote`          | any     | Remove your upvote                   |
| `PATCH /requests/{id}`                | dj (owner) | Advance a song's status           |
| `WS   /ws/sessions/{code}`            | public  | Live queue feed                      |

REST endpoints are under `/api/v1`; the WebSocket is at the root.

## Tests

```bash
pytest
```

Includes `test_websocket.py`, which stands up a real DB, opens a WebSocket, submits a
song over REST, and asserts the update arrives on the socket.

## Notes for reviewers

- Tables auto-create on startup for zero-setup demoing; **Alembic** would slot in for
  real deployments.
- The fan-out is in-memory (single process). The `ConnectionManager` is deliberately
  isolated so it can be swapped for Redis pub/sub without touching route code.
- SQLite keeps it one-command-runnable; switch `DATABASE_URL` to
  `postgresql+asyncpg://...` for Postgres.
