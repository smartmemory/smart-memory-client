"""BUG-PATCH-CLEAR-FIELD-DROPPED-1: an empty value reaches the service as given, and its refusal is a typed error."""

import json

import pytest

from smartmemory_client import SmartMemoryClient
from smartmemory_client.client import (
    SmartMemoryValidationError,
    _exception_for_status,
)


def _client():
    return SmartMemoryClient(base_url="http://test", api_key="k", workspace_id="w")


def test_empty_values_are_sent_and_a_field_left_out_is_not(monkeypatch):
    client, sent = _client(), []
    monkeypatch.setattr(
        client, "_request", lambda method, path, **kw: sent.append(kw["json_body"])
    )
    client.update("note-1", metadata={"collection": None, "place": "", "map": {}})
    client.update("note-1", properties={"collection": None})
    assert sent[0]["metadata"] == {"collection": None, "place": "", "map": {}}
    assert "content" not in sent[0] and "properties" not in sent[0]
    assert sent[1]["properties"] == {"collection": None}


def test_a_field_that_may_not_be_emptied_is_a_validation_error():
    body = {
        "detail": {
            "error_code": "field_not_clearable",
            "field": "metadata.created_at",
            "message": "'created_at' cannot be emptied",
        }
    }
    raised = _exception_for_status(422, json.dumps(body))
    assert raised is SmartMemoryValidationError
    with pytest.raises(SmartMemoryValidationError):
        raise raised("refused", status_code=422, detail=json.dumps(body))
