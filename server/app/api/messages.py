"""Client -> server messages (spec §6). Everything a client sends is validated here first."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, TypeAdapter

from app.engine.types import ActionKind


class _Message(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Join(_Message):
    type: Literal["join"]
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]


class ActionMessage(_Message):
    type: Literal["action"]
    kind: ActionKind
    amount: Annotated[int, Field(ge=0)] = 0


class Rebuy(_Message):
    type: Literal["rebuy"]
    amount: Annotated[int, Field(gt=0)]


ClientMessage = Annotated[Join | ActionMessage | Rebuy, Field(discriminator="type")]
client_message = TypeAdapter(ClientMessage)
