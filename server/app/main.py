from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.rooms import router as rooms_router
from app.rooms.room import RoomManager


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    app.state.rooms = RoomManager()
    yield
    await app.state.rooms.close_all()


app = FastAPI(title="Tilt", lifespan=lifespan)
app.include_router(rooms_router)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
