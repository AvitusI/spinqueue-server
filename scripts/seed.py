"""Populate the database with a demo DJ, a couple of patrons, a live session and
a few song requests with votes — so the queue looks alive on first click.

Run from the project root with the venv active:

    python -m scripts.seed
"""

import asyncio

from app.core.database import AsyncSessionLocal, init_db
from app.models.enums import UserRole
from app.services import queue_service, session_service, user_service


async def main() -> None:
    await init_db()
    async with AsyncSessionLocal() as db:
        dj = await _get_or_create(db, "dj@spinqueue.io", "DJ Zawadi", UserRole.DJ)
        alice = await _get_or_create(db, "alice@spinqueue.io", "Alice", UserRole.PATRON)
        bob = await _get_or_create(db, "bob@spinqueue.io", "Bob", UserRole.PATRON)

        # One live session (idempotent-ish: only create if the DJ has none).
        existing = await session_service.get_by_code(db, "DEMO01")
        if existing is None:
            session = await session_service.create_session(
                db, dj_id=dj.id, name="Saturday Night", venue_name="Club Bongo"
            )
            r1 = await queue_service.create_request(
                db, session=session, requester_id=alice.id,
                title="Jibebe", artist="Mbosso", note="dance floor filler",
            )
            r2 = await queue_service.create_request(
                db, session=session, requester_id=bob.id,
                title="Sinaki", artist="Diamond Platnumz", note=None,
            )
            # Give r2 two votes so the queue has an order.
            await queue_service.add_vote(db, request=r2, user_id=alice.id)
            await queue_service.add_vote(db, request=r2, user_id=bob.id)
            await queue_service.add_vote(db, request=r1, user_id=bob.id)
            code = session.join_code
        else:
            code = existing.join_code

        print("Seeded demo data:")
        print("  dj@spinqueue.io    / password1  (DJ)")
        print("  alice@spinqueue.io / password1  (patron)")
        print("  bob@spinqueue.io   / password1  (patron)")
        print(f"\n  Live session join code: {code}")
        print(f"  Watch the queue live:  ws://localhost:8000/ws/sessions/{code}")


async def _get_or_create(db, email, name, role):
    user = await user_service.get_user_by_email(db, email)
    if user is None:
        user = await user_service.create_user(
            db, email=email, password="password1", display_name=name, role=role
        )
    return user


if __name__ == "__main__":
    asyncio.run(main())
