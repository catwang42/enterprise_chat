"""Reaper loop for zombie chat turns.

If the process that owned a chat dies without running its `finally` block
(SIGKILL, OOM, node failure), the adk_sessions row stays at
`chat_status='running'` forever. The runner writes `chat_heartbeat_at`
every ~30s; rows with a stale heartbeat are reaped to 'cancelled'.

Modelled on the top40 scheduler — single asyncio task, PG advisory lock
so only one replica reaps each tick.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta

from sqlalchemy import text

from app.storage.connection import SessionLocal
from app.storage.models import ADKSession

logger = logging.getLogger(__name__)

REAPER_TICK_SECONDS = 60
# A heartbeat this stale means the owning process is gone.
HEARTBEAT_STALE_SECONDS = 120
# PG advisory lock ID — distinct from top40's locks. Keeps multi-replica
# reaper ticks from double-counting.
REAPER_LOCK_ID = 12360


def _reap_once() -> int:
    """Flip stale 'running' rows to 'cancelled'. Returns the count reaped."""
    cutoff = datetime.utcnow() - timedelta(seconds=HEARTBEAT_STALE_SECONDS)
    db = SessionLocal()
    try:
        acquired = db.execute(
            text(f"SELECT pg_try_advisory_lock({REAPER_LOCK_ID})")
        ).scalar()
        if not acquired:
            return 0
        try:
            rows = (
                db.query(ADKSession)
                .filter(
                    ADKSession.chat_status == "running",
                    ADKSession.chat_heartbeat_at < cutoff,
                )
                .all()
            )
            now = datetime.utcnow()
            for row in rows:
                row.chat_status = "cancelled"
                row.chat_ended_at = now
            db.commit()
            if rows:
                logger.warning(
                    "chat_reaper: reaped %d zombie chat(s): %s",
                    len(rows),
                    [r.session_id for r in rows],
                )
            return len(rows)
        finally:
            db.execute(text(f"SELECT pg_advisory_unlock({REAPER_LOCK_ID})"))
            db.commit()
    except Exception as e:
        logger.error("chat_reaper: reap failed: %s", e)
        db.rollback()
        return 0
    finally:
        db.close()


async def chat_reaper_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(_reap_once)
            await asyncio.sleep(REAPER_TICK_SECONDS)
        except asyncio.CancelledError:
            logger.info("chat_reaper: loop cancelled")
            break
        except Exception as e:
            logger.error("chat_reaper: loop error: %s", e)
            await asyncio.sleep(REAPER_TICK_SECONDS)
