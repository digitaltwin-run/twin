from __future__ import annotations

import ast
import copy
import json
from pathlib import Path
import random
import sys
import unittest

import twin_projection
from twin_projection import CONTRACT_SCHEMA, ProjectionRefused, project_public


def event(number: int, tenant: str, aggregate: str, version: int, kind: str, payload: dict) -> dict:
    return {
        "event_id": f"evt-{number}", "aggregate_id": aggregate, "aggregate_type": "pump", "aggregate_version": version,
        "sequence": number, "event_type": kind, "schema_version": 1,
        "actor_ref": {"subject": "operator@private.example", "tenant": tenant}, "causation_id": f"cmd-{number}",
        "idempotency_key": f"key-{number}", "payload": payload,
    }


def receipt(item: dict, **changes) -> dict:
    return {
        "receipt_id": f"rcp-{item['event_id']}", "command_id": item["causation_id"], "aggregate_id": item["aggregate_id"],
        "aggregate_version": item["aggregate_version"], "event_ids": [item["event_id"]], "status": "accepted", **changes,
    }


def contract(tenant: str, aliases: dict) -> dict:
    return {
        "schema": CONTRACT_SCHEMA, "tenant": tenant, "aggregate_type": "pump", "aliases": aliases,
        "events": {"Registered": {"name": "label"}, "Measured": {"pressure": "mbar"}},
    }


ACME = [
    event(1, "acme", "acme-pump-1", 1, "Registered", {"label": "Pump A", "customer": "ACME-CONFIDENTIAL"}),
    event(2, "acme", "acme-pump-1", 2, "Measured", {"mbar": 12, "command": "proc://pump/stop"}),
    event(3, "acme", "acme-pump-2", 1, "Registered", {"label": "HIDDEN-PUMP"}),
    event(4, "acme", "acme-pump-1", 3, "CostChanged", {"label": "COST-CONFIDENTIAL", "mbar": 99}),
]
OTHER = [event(5, "other", "other-pump-1", 1, "Registered", {"label": "OTHER-PUMP"})]
ACME_CONTRACT = contract("acme", {"acme-pump-1": "pump-a"})


class PublicProjectionTests(unittest.TestCase):
    def refused(self, code: str, events=ACME, receipts=None, rules=ACME_CONTRACT) -> None:
        with self.assertRaises(ProjectionRefused) as caught:
            project_public(events, [receipt(e) for e in events] if receipts is None else receipts, rules)
        self.assertEqual(caught.exception.code, code)
        self.assertNotIn("CONFIDENTIAL", str(caught.exception))

    def test_only_named_fields_are_published(self) -> None:
        result = project_public(ACME, map(receipt, ACME), ACME_CONTRACT)
        self.assertEqual(result["aggregates"], {"pump-a": {"name": "Pump A", "pressure": 12}})
        text = json.dumps(result)
        for private in ("CONFIDENTIAL", "HIDDEN", "acme", "operator", "proc://", "evt-", "cmd-", "key-"):
            self.assertNotIn(private, text)

    def test_replay_and_second_receipt_do_not_repeat_the_effect(self) -> None:
        receipts = [receipt(e) for e in ACME]
        expected = project_public(ACME, receipts, ACME_CONTRACT)
        events = ACME * 3
        again = receipts * 2 + [receipt(ACME[1], receipt_id="rcp-second")]
        random.Random(1).shuffle(events)
        random.Random(2).shuffle(again)
        before = copy.deepcopy((events, again))
        self.assertEqual(project_public(events, again, ACME_CONTRACT), expected)
        self.assertEqual((events, again), before)

    def test_repeated_effect_is_refused(self) -> None:
        extra = event(6, "acme", "acme-pump-1", 4, "Measured", {"mbar": 13})
        self.refused("TWIN-PROJECTION-DUPLICATE-EFFECT", ACME + [{**extra, "idempotency_key": "key-2"}])
        same_command = {**extra, "causation_id": "cmd-2"}
        second = receipt(same_command, receipt_id="rcp-second")
        self.refused("TWIN-PROJECTION-DUPLICATE-EFFECT", ACME + [same_command], [*map(receipt, ACME), second])
        claimed = receipt(ACME[1], receipt_id="rcp-second", command_id="cmd-9")
        self.refused("TWIN-PROJECTION-DUPLICATE-EFFECT", ACME, [*map(receipt, ACME), claimed])
        self.refused("TWIN-PROJECTION-CONFLICT", ACME + [{**ACME[1], "payload": {"mbar": 14}}])
        self.refused("TWIN-PROJECTION-CONFLICT", ACME + [{**extra, "sequence": 2}])

    def test_one_command_may_have_several_events(self) -> None:
        more = [{**event(n, "acme", "acme-pump-1", n - 2, "Measured", {"mbar": n}), "causation_id": "cmd-6", "idempotency_key": "key-6"}
                for n in (6, 7)]
        both = receipt(more[0], event_ids=["evt-6", "evt-7"])
        result = project_public(ACME + more, [*map(receipt, ACME), both], ACME_CONTRACT)
        self.assertEqual(result["aggregates"]["pump-a"]["pressure"], 7)

    def test_tenants_are_isolated(self) -> None:
        other = project_public(OTHER, map(receipt, OTHER), contract("other", {"other-pump-1": "pump-a"}))
        self.assertEqual(other["aggregates"], {"pump-a": {"name": "OTHER-PUMP"}})
        self.refused("TWIN-PROJECTION-TENANT", ACME + OTHER)
        self.refused("TWIN-PROJECTION-TENANT", OTHER, rules=contract("acme", {"other-pump-1": "pump-a"}))
        self.refused("TWIN-PROJECTION-SHAPE", [{**ACME[0], "actor_ref": {"subject": "x"}}])

    def test_incomplete_or_unconfirmed_streams_are_refused(self) -> None:
        self.refused("TWIN-PROJECTION-GAP", ACME[1:2])
        self.refused("TWIN-PROJECTION-GAP", [ACME[0], ACME[3]])
        self.refused("TWIN-PROJECTION-RECEIPT", receipts=[])
        self.refused("TWIN-PROJECTION-RECEIPT", receipts=[receipt(e, status="rejected") for e in ACME])
        self.refused("TWIN-PROJECTION-RECEIPT", receipts=[receipt(e, aggregate_id="acme-pump-2") for e in ACME])

    def test_nested_values_are_refused(self) -> None:
        for value in ({"customer": "ACME-CONFIDENTIAL"}, ["ACME-CONFIDENTIAL"]):
            self.refused("TWIN-PROJECTION-NESTED", [{**ACME[0], "payload": {"label": value}}])

    def test_contract_is_an_explicit_list(self) -> None:
        for change in (
            {"commands": ["proc://pump/stop"]}, {"schema": "x"}, {"aliases": {"acme-pump-1": "acme-pump-1"}},
            {"aliases": {"acme-pump-1": "a", "acme-pump-2": "a"}}, {"events": {"Measured": {"value": "api_key"}}},
            {"events": {"Measured": {"access_token": "mbar"}}}, {"events": {"Measured": ["mbar"]}},
        ):
            with self.subTest(change):
                self.refused("TWIN-PROJECTION-CONTRACT", rules={**ACME_CONTRACT, **change})

    def test_module_has_nothing_to_execute_with(self) -> None:
        tree = ast.parse(Path(twin_projection.__file__).read_text(encoding="utf-8"))
        imported = {alias.name for node in ast.walk(tree) if isinstance(node, ast.Import) for alias in node.names}
        imported |= {node.module for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        self.assertEqual(imported, {"__future__", "json", "re", "typing"})
        self.assertLessEqual(imported, set(sys.stdlib_module_names))
        called = {node.func.id for node in ast.walk(tree) if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}
        self.assertFalse(called & {"open", "exec", "eval", "compile", "__import__", "getattr"})


if __name__ == "__main__":
    unittest.main()
