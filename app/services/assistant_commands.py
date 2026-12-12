"""Typed, allowlisted assistant command router.

This is the safe execution boundary for a future natural-language assistant.
It does not interpret arbitrary text, run shell commands, or access files directly.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable, Mapping


@dataclass(frozen=True)
class AssistantCommand:
    name: str
    description: str
    handler: Callable[[str, Mapping[str, Any]], Any]
    requires_confirmation: bool = False


class AssistantCommandError(ValueError):
    pass


class AssistantCommandRouter:
    def __init__(self, *, audit: Callable[[dict], None] | None = None) -> None:
        self._commands: dict[str, AssistantCommand] = {}
        self._audit = audit

    def register(self, command: AssistantCommand) -> None:
        if not isinstance(command, AssistantCommand):
            raise AssistantCommandError("Only typed AssistantCommand entries can be registered.")
        if not command.name or command.name.strip() != command.name:
            raise AssistantCommandError("Command name must be non-empty and trimmed.")
        if not command.name.replace("_", "").isalnum():
            raise AssistantCommandError("Command names may contain only letters, digits and underscores.")
        if command.name in self._commands:
            raise AssistantCommandError(f"Command already registered: {command.name}")
        if not callable(command.handler):
            raise AssistantCommandError("Command handler must be callable.")
        self._commands[command.name] = command

    def available_commands(self) -> list[dict]:
        return [
            {
                "name": item.name,
                "description": item.description,
                "requires_confirmation": item.requires_confirmation,
            }
            for item in sorted(self._commands.values(), key=lambda row: row.name)
        ]

    def dispatch(
        self,
        name: str,
        creator_id: str,
        arguments: Mapping[str, Any] | None = None,
        *,
        confirmed: bool = False,
    ) -> Any:
        if not isinstance(creator_id, str) or not creator_id.strip():
            raise AssistantCommandError("An active creator profile is required.")
        command = self._commands.get(name)
        if command is None:
            raise AssistantCommandError(f"Command is not allowlisted: {name}")
        if command.requires_confirmation and not confirmed:
            raise AssistantCommandError(f"Command requires explicit confirmation: {name}")
        if arguments is None:
            arguments = {}
        if not isinstance(arguments, Mapping):
            raise AssistantCommandError("Command arguments must be an object.")
        # Copy to prevent a handler from mutating caller-owned argument data.
        payload = dict(arguments)
        audit_record = {
            "command": name,
            "creator_id": creator_id,
            "confirmed": bool(confirmed),
            "arguments": payload,
        }
        if self._audit is not None:
            self._audit(audit_record)
        return command.handler(creator_id, payload)
