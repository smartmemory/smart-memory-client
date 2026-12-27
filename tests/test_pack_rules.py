"""PACKS-RULES-SURFACES-1: the pack rules methods send what the contract says and raise typed errors.

Contract: smart-memory-docs/docs/features/PACKS-RULES-1/rules-contract.json (``surfaces``).
"""

import httpx
import pytest

from smartmemory_client import (
    SmartMemoryClient,
    SmartMemoryNotFoundError,
    SmartMemoryPermissionError,
    SmartMemoryServerError,
    SmartMemoryValidationError,
)

BASE = "http://rules.invalid"
DIGEST = "sha256:" + "a" * 64
CALLS = (
    lambda c: c.preview_pack_rules(),
    lambda c: c.activate_pack_rules(DIGEST, "op-1"),
    lambda c: c.list_pack_rule_findings(),
    lambda c: c.get_pack_rules_check(),
)


@pytest.fixture
def ask(monkeypatch):
    """``ask(call, status, body)`` gives what the call returned (or raises) and the one request it made."""

    def run(call, status=200, body=None):
        seen = []

        def request(_self, method, url, **kwargs):
            seen.append(
                (method, url[len(BASE) :], kwargs.get("json"), kwargs.get("params"))
            )
            return httpx.Response(
                status, json=body or {}, request=httpx.Request(method, url)
            )

        monkeypatch.setattr(httpx.Client, "request", request)
        client = SmartMemoryClient(base_url=BASE, api_key="k", workspace_id="ws-acme")
        out = call(client)
        (made,) = seen
        return out, made

    return run


@pytest.mark.parametrize(
    "call,made",
    [
        (lambda c: c.preview_pack_rules(), ("POST", "preview", {}, None)),
        (lambda c: c.preview_pack_rules(policy={}), ("POST", "preview", {"policy": {}}, None)),
        (lambda c: c.preview_pack_rules(rollback_to=DIGEST), ("POST", "preview", {"rollback_to": DIGEST}, None)),
        (
            lambda c: c.activate_pack_rules(DIGEST, "op-1", rollback_to=DIGEST),
            ("POST", "activate", {"operation_id": "op-1", "preview_id": DIGEST, "rollback_to": DIGEST}, None),
        ),
        (lambda c: c.list_pack_rule_findings(), ("GET", "findings", None, {"limit": 50})),
        (lambda c: c.list_pack_rule_findings(after=DIGEST, limit=2), ("GET", "findings", None, {"limit": 2, "after": DIGEST})),
        (lambda c: c.get_pack_rules_check(), ("GET", "check", None, None)),
    ],
)  # fmt: skip
def test_what_is_sent_and_the_answer_unchanged(ask, call, made):
    method, name, body, params = made
    answer = {"findings": [], "next": None, "check": {"checked": "not checked yet"}}
    assert ask(call, body=answer) == (
        answer,
        (method, f"/memory/ontology/packs/rules/{name}", body, params),
    )


@pytest.mark.parametrize("call", CALLS)
def test_a_refusal_is_a_typed_error_with_code_and_reasons(ask, call):
    for status, code, kind in (
        (400, "policy_choice_not_permitted", SmartMemoryValidationError),
        (403, "not_permitted", SmartMemoryPermissionError),
        (404, "switch_off", SmartMemoryNotFoundError),
        (409, "activation_stale", SmartMemoryValidationError),
        (503, "rules_unavailable", SmartMemoryServerError),
    ):
        with pytest.raises(kind) as told:
            ask(call, status, {"detail": {"code": code, "reasons": ["why"]}})
        assert (told.value.status_code, told.value.code, told.value.reasons) == (
            status,
            code,
            ["why"],
        )


def test_an_error_without_a_code_says_so(ask):
    with pytest.raises(SmartMemoryPermissionError) as told:
        ask(
            CALLS[0],
            403,
            {"detail": "Access denied: insufficient workspace permissions"},
        )
    assert told.value.code is None and told.value.reasons == []
