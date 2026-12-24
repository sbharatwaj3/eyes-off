from __future__ import annotations

from typing import Annotated, Literal

from pydantic import Field, TypeAdapter

from .base import FrozenModel
from .narrative import ContactId
from .sensory import HardwareMod


class MoveCommand(FrozenModel):
    kind: Literal["move"] = "move"
    exit_id: str


class ActiveListenCommand(FrozenModel):
    kind: Literal["listen"] = "listen"


class WaitCommand(FrozenModel):
    kind: Literal["wait"] = "wait"


class RenewOpticsCommand(FrozenModel):
    kind: Literal["renew"] = "renew"


class SwapHardwareCommand(FrozenModel):
    kind: Literal["swap_mod"] = "swap_mod"
    mod: HardwareMod


class CommActionCommand(FrozenModel):
    kind: Literal["comm"] = "comm"
    contact: ContactId
    option_id: str


class InspectParcelCommand(FrozenModel):
    kind: Literal["inspect_parcel"] = "inspect_parcel"


class CrackSealCommand(FrozenModel):
    kind: Literal["crack_seal"] = "crack_seal"


PlayerCommand = Annotated[
    MoveCommand
    | ActiveListenCommand
    | WaitCommand
    | RenewOpticsCommand
    | SwapHardwareCommand
    | CommActionCommand
    | InspectParcelCommand
    | CrackSealCommand,
    Field(discriminator="kind"),
]

COMMAND_ADAPTER: TypeAdapter[PlayerCommand] = TypeAdapter(PlayerCommand)
