import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI

from app.api.profiles import router as profiles_router
from app.api.rooms import router as rooms_router
from app.data.store import Store
from app.rooms.room import RoomManager

# Hand histories and bot profiles. Override with TILT_DB (":memory:" keeps nothing).
DEFAULT_DB = Path(__file__).resolve().parent.parent / "data" / "tilt.db"


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.store = Store(os.environ.get("TILT_DB", DEFAULT_DB))
    app.state.rooms = RoomManager(store=app.state.store)
    yield
    await app.state.rooms.close_all()
    app.state.store.close()


app = FastAPI(title="Tilt", lifespan=lifespan)
app.include_router(rooms_router)
app.include_router(profiles_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
