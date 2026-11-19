"""WebSocket hub for live positions.

Each connection holds the signed-in Ctx and its subscriptions. Every event is
re-checked against the Phase 1 visibility service (cached ~20 s per socket),
so a socket never receives an out-of-scope employee's position.
"""
import time
from dataclasses import dataclass, field

from fastapi import WebSocket

from core.deps import Ctx


@dataclass(eq=False)
class Conn:
    ws: WebSocket
    ctx: Ctx
    team: bool = False
    users: set = field(default_factory=set)
    regions: set = field(default_factory=set)
    visible: set = field(default_factory=set)
    visible_at: float = 0.0


class Hub:
    def __init__(self) -> None:
        self.conns: dict[str, set[Conn]] = {}

    def add(self, conn: Conn) -> None:
        self.conns.setdefault(conn.ctx.company_id, set()).add(conn)

    def remove(self, conn: Conn) -> None:
        self.conns.get(conn.ctx.company_id, set()).discard(conn)

    async def visible_ids(self, conn: Conn) -> set:
        from services.visibility import visible_user_ids

        if time.monotonic() - conn.visible_at > 20:
            conn.visible = set(await visible_user_ids(conn.ctx))
            conn.visible_at = time.monotonic()
        return conn.visible

    async def publish(self, company_id: str, user_id: str, region_ids: list[str], message: dict) -> None:
        for conn in list(self.conns.get(company_id, ())):
            wants = conn.team or user_id in conn.users or bool(conn.regions & set(region_ids))
            if not wants:
                continue
            if user_id not in await self.visible_ids(conn):
                continue
            try:
                await conn.ws.send_json(message)
            except Exception:
                self.remove(conn)


    async def to_user(self, company_id: str, user_id: str, message: dict) -> None:
        """Personal events (notifications) go to every socket of that user."""
        for conn in list(self.conns.get(company_id, ())):
            if conn.ctx.user_id != user_id:
                continue
            try:
                await conn.ws.send_json(message)
            except Exception:
                self.remove(conn)


hub = Hub()
