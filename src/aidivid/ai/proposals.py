"""Propuestas de edición con IA: se calculan, se revisan y se aplican en UNA transacción (F-15).

Una propuesta es una lista de comandos del timeline más la huella del estado sobre el que se
calculó. Si el timeline cambia entre la propuesta y la aplicación, se rechaza (propuesta caduca).
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field

from aidivid.core.commands import Command, CommandStack
from aidivid.core.errors import AIDividError
from aidivid.core.timeline import Timeline, timeline_to_dict

MAX_COMMANDS = 500


class ProposalError(AIDividError):
    """La propuesta no se puede aplicar."""


def digest(timeline: Timeline) -> str:
    raw = json.dumps(timeline_to_dict(timeline), sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()


@dataclass(frozen=True)
class Proposal:
    kind: str
    title: str
    commands: tuple[Command, ...]
    base: str
    duration_before: int
    duration_after: int
    id: str = field(default_factory=lambda: str(uuid.uuid4()))

    @property
    def saved_frames(self) -> int:
        return self.duration_before - self.duration_after


def make_proposal(
    kind: str, title: str, timeline: Timeline, commands: Sequence[Command]
) -> Proposal:
    """Valida la propuesta aplicándola a una copia; no modifica el timeline real."""
    if not commands:
        raise ProposalError("no hay nada que proponer")
    if len(commands) > MAX_COMMANDS:
        raise ProposalError(f"la propuesta supera {MAX_COMMANDS} comandos")
    trial = CommandStack(timeline)
    try:
        after = trial.execute_transaction(list(commands))
    except AIDividError as exc:
        raise ProposalError(f"la propuesta no es válida: {exc}") from exc
    return Proposal(
        kind, title, tuple(commands), digest(timeline), timeline.duration, after.duration
    )


def apply_proposal(stack: CommandStack, proposal: Proposal) -> Timeline:
    """Aplica la propuesta como una sola transacción deshacible (un único Ctrl+Z)."""
    if digest(stack.timeline) != proposal.base:
        raise ProposalError("el proyecto cambió desde que se calculó la propuesta")
    return stack.execute_transaction(list(proposal.commands))
