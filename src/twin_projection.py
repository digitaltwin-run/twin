"""Public, read-only projection of private twin events.

``project_public`` is a pure function. It reads events and command receipts and returns plain data; it cannot send
a command, call a connector or change the stream. Everything that the contract does not name stays private.
"""

from __future__ import annotations

import json
import re
from typing import Any, Iterable, Mapping

CONTRACT_SCHEMA = "twin.public-projection-contract/v1"
PROJECTION_SCHEMA = "twin.public-projection/v1"
_CONTRACT_KEYS = {"schema", "tenant", "aggregate_type", "aliases", "events"}
_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}")
_ALIAS = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,127}")
_SECRET = re.compile(r"secret|password|passwd|token|credential|api_?key|private_?key", re.IGNORECASE)


class ProjectionRefused(ValueError):
    """The input cannot be published. The message names the rule and never quotes private values."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code


def _refuse(code: str, message: str) -> None:
    raise ProjectionRefused(code, message)


def _text(source: Any, key: str) -> str:
    value = source.get(key) if isinstance(source, Mapping) else None
    if not isinstance(value, str) or not value:
        _refuse("TWIN-PROJECTION-SHAPE", f"{key} must be a non-empty string")
    return value


def _number(source: Mapping[str, Any], key: str) -> int:
    value = source.get(key)
    if isinstance(value, bool) or not isinstance(value, int) or value < 1:
        _refuse("TWIN-PROJECTION-SHAPE", f"{key} must be a positive integer")
    return value


def _canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False)


def _check_contract(contract: Mapping[str, Any]) -> None:
    code = "TWIN-PROJECTION-CONTRACT"
    if not isinstance(contract, Mapping) or set(contract) != _CONTRACT_KEYS or contract["schema"] != CONTRACT_SCHEMA:
        _refuse(code, f"the contract must have schema {CONTRACT_SCHEMA} and exactly the fields {sorted(_CONTRACT_KEYS)}")
    _text(contract, "tenant")
    _text(contract, "aggregate_type")
    aliases, events = contract["aliases"], contract["events"]
    if not isinstance(aliases, Mapping) or not isinstance(events, Mapping):
        _refuse(code, "aliases and events must be objects")
    if len(set(aliases.values())) != len(aliases) or not all(
        isinstance(alias, str) and _ALIAS.fullmatch(alias) and alias != private for private, alias in aliases.items()
    ):
        _refuse(code, "each published aggregate needs its own public alias that differs from its private id")
    for fields in events.values():
        if not isinstance(fields, Mapping):
            _refuse(code, "each event type maps public names to payload fields")
        for public, private in fields.items():
            if not isinstance(private, str) or not _NAME.fullmatch(public) or _SECRET.search(public + " " + private):
                _refuse(code, "a public name must be lower-case text and no field may hold a secret or credential")


def _once(items: Iterable[Mapping[str, Any]], key: str) -> list[Mapping[str, Any]]:
    """Drop exact repeats. The same id with other content is a conflict, not a repeat."""
    seen: dict[str, tuple[str, Mapping[str, Any]]] = {}
    for item in items:
        identity, body = _text(item, key), _canonical(item)
        if seen.setdefault(identity, (body, item))[0] != body:
            _refuse("TWIN-PROJECTION-CONFLICT", f"one {key} has two different contents")
    return [item for _, item in seen.values()]


def _accepted_events(receipts: Iterable[Mapping[str, Any]]) -> dict[str, Mapping[str, Any]]:
    accepted: dict[str, Mapping[str, Any]] = {}
    commands: dict[str, list[str]] = {}
    for receipt in _once(receipts, "receipt_id"):
        if receipt.get("status") != "accepted":
            continue
        command, event_ids = _text(receipt, "command_id"), receipt.get("event_ids")
        if not isinstance(event_ids, list) or not event_ids or not all(isinstance(item, str) for item in event_ids):
            _refuse("TWIN-PROJECTION-SHAPE", "an accepted receipt must list its event_ids")
        # A second receipt for the same command may only confirm the same events.
        if commands.setdefault(command, event_ids) != event_ids:
            _refuse("TWIN-PROJECTION-DUPLICATE-EFFECT", "one command has receipts for different events")
        for event_id in event_ids:
            if accepted.setdefault(event_id, receipt)["command_id"] != command:
                _refuse("TWIN-PROJECTION-DUPLICATE-EFFECT", "one event is claimed by two commands")
    return accepted


def project_public(
    events: Iterable[Mapping[str, Any]], receipts: Iterable[Mapping[str, Any]], contract: Mapping[str, Any]
) -> dict[str, Any]:
    """Build the public state from the complete event stream of one tenant and aggregate type.

    Repeating events or receipts gives the same result. A stream with another tenant, a gap, a conflict or an event
    without an accepted receipt is refused as a whole, so a caller never publishes a partly correct state.
    """
    _check_contract(contract)
    accepted = _accepted_events(receipts)
    ordered = sorted(_once(events, "event_id"), key=lambda event: _number(event, "sequence"))
    if len({event["sequence"] for event in ordered}) != len(ordered):
        _refuse("TWIN-PROJECTION-CONFLICT", "two events have the same sequence")

    versions: dict[str, int] = {}
    effects: dict[tuple[str, str], str] = {}
    published: dict[str, dict[str, Any]] = {}
    for event in ordered:
        if _text(event.get("actor_ref"), "tenant") != contract["tenant"]:
            _refuse("TWIN-PROJECTION-TENANT", "the stream has an event of another tenant")
        if _text(event, "aggregate_type") != contract["aggregate_type"]:
            _refuse("TWIN-PROJECTION-SHAPE", "the stream has an event of another aggregate type")
        aggregate, command = _text(event, "aggregate_id"), _text(event, "causation_id")
        receipt = accepted.get(event["event_id"])
        if receipt is None or receipt["command_id"] != command or receipt.get("aggregate_id") != aggregate:
            _refuse("TWIN-PROJECTION-RECEIPT", "an event has no accepted receipt for its command and aggregate")
        if effects.setdefault((aggregate, _text(event, "idempotency_key")), command) != command:
            _refuse("TWIN-PROJECTION-DUPLICATE-EFFECT", "two commands with one idempotency_key changed the aggregate")
        if _number(event, "aggregate_version") != versions.get(aggregate, 0) + 1:
            _refuse("TWIN-PROJECTION-GAP", "aggregate versions must start at 1 and have no gap or repeat")
        versions[aggregate] = event["aggregate_version"]

        alias = contract["aliases"].get(aggregate)
        if alias is None:
            continue
        state = published.setdefault(alias, {})
        payload = event.get("payload")
        for public, private in contract["events"].get(event.get("event_type"), {}).items():
            if not isinstance(payload, Mapping) or private not in payload:
                continue
            value = payload[private]
            # An object or a list could carry private fields that the contract does not name.
            if value is not None and not isinstance(value, (str, int, float, bool)):
                _refuse("TWIN-PROJECTION-NESTED", f"public field {public} must be a single value")
            state[public] = value
    return {
        "schema": PROJECTION_SCHEMA,
        "aggregate_type": contract["aggregate_type"],
        "aggregates": {alias: published[alias] for alias in sorted(published)},
    }
