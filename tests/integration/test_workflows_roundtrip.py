"""SM-WORKFLOW-CLIENTS-1: notes B6 and P1 through the Python client against a running service.

Frozen notes: ``smart-memory-ops/units/SM-WORKFLOW-CLIENTS-1/real-use-notes.md`` (made-up world, ``ws-wf-demo``).
Needs the service at ``SMARTMEMORY_SERVICE_URL`` on throwaway stores (never the shared 9010/9012/9013): the
members are written straight into the service's Mongo, the way the service's own route tests make them.

- B6: Rina asks the history of a post idea: every move, newest first, with who, when and from which workflow;
  nothing missing, nothing changed after the fact (a replayed move adds nothing; a move cannot be edited).
- P1: Theo asks for Kyle's Outreach by its id: not found, the same answer as for an id that does not exist.
"""

import uuid

import httpx
import pytest

from smartmemory_client import (
    SmartMemoryClient,
    SmartMemoryNotFoundError,
    workflow_error_code,
)

POST = {"kind": "post idea", "id": "post-why-memory"}


def _posts_spec() -> dict:
    labels = ("Idea", "Drafting", "Scheduled", "Published")
    return {
        "name": "Rina's Posts",
        "level": "private",
        "item_kinds": ["post idea"],
        "stages": [{"label": label, "marker": "open"} for label in labels],
    }


def _team_spec() -> dict:
    labels = ["To do", "Doing", "Waiting", "Review", "Done"]
    markers = ["open", "open", "waiting", "open", "done"]
    return {
        "name": "Team board",
        "level": "team",
        "item_kinds": ["task", "post idea"],
        "stages": [
            {"label": lab, "marker": mk}
            for lab, mk in zip(labels, markers, strict=True)
        ],
    }


def _outreach_spec() -> dict:
    return {
        "name": "Kyle's Outreach",
        "level": "private",
        "item_kinds": ["person"],
        "stages": [
            {"label": "Found", "marker": "open"},
            {"label": "Checked", "marker": "open"},
            {
                "label": "Parked",
                "marker": "done",
                "bound": {"field": "outreachStatus", "value": "PARKED"},
            },
        ],
    }


@pytest.fixture(scope="class")
def members(service_url, test_user):
    """Kyle, Rina, Theo (members) and Ada (admin) in the test user's workspace, each with their own client."""
    from service_common.auth.jwt_singleton import get_jwt_manager
    from service_common.repositories.clients.mongodb import get_mongo_db
    from service_common.testing.agent_key_ceiling_rows import _membership, user_document

    db = get_mongo_db()
    tenant, ws = test_user["tenant_id"], test_user["workspace_id"]
    ids, clients, tokens = {}, {}, {}
    perms = {"member": ["read", "write"], "admin": ["read", "write", "admin"]}
    try:
        for name, role in (
            ("kyle", "member"),
            ("rina", "member"),
            ("theo", "member"),
            ("ada", "admin"),
        ):
            uid = f"wf_{name}_{uuid.uuid4().hex[:8]}"
            ids[name] = uid
            db.users.insert_one(user_document(uid, tenant, "human"))
            _membership(db, ws, tenant, uid, role=role, permissions=perms[role])
            token = get_jwt_manager().create_access_token(
                user_id=uid, tenant_id=tenant, roles=["user"]
            )
            tokens[name] = token
            clients[name] = SmartMemoryClient(
                base_url=service_url, token=token, workspace_id=ws
            )
        db.workspaces.update_one(
            {"workspace_id": ws}, {"$set": {f"user_access.{ids['ada']}": "admin"}}
        )
        yield {"ids": ids, "tokens": tokens, **clients}
    finally:
        for client in clients.values():
            client.close()
        db.workspaces.update_one(
            {"workspace_id": ws}, {"$unset": {f"user_access.{ids.get('ada')}": ""}}
        )
        db.users.delete_many({"_id": {"$in": list(ids.values())}})
        db.team_memberships.delete_many({"user_id": {"$in": list(ids.values())}})
        db.client.close()


@pytest.fixture(scope="class")
def world(members):
    kyle, rina, ada, ids = (
        members["kyle"],
        members["rina"],
        members["ada"],
        members["ids"],
    )
    kyle_wf = kyle.workflows_create(_outreach_spec())
    rina_wf = rina.workflows_create(_posts_spec())
    team_wf = ada.workflows_create(_team_spec())
    rp = rina.placements_create(rina_wf["id"], POST)["placement"]
    rina.placements_append_move(
        rp["id"], to="Drafting", by=ids["rina"], via="ensemble", idempotency_key="r-1"
    )
    tp = rina.placements_create(team_wf["id"], POST)["placement"]
    rina.placements_append_move(
        tp["id"], to="Doing", by=ids["rina"], via="ensemble", idempotency_key="t-1"
    )
    rina.placements_append_move(
        rp["id"], to="Scheduled", by=ids["rina"], via="ensemble", idempotency_key="r-2"
    )
    return {
        "kyle_wf": kyle_wf,
        "rina_wf": rina_wf,
        "team_wf": team_wf,
        "rina_p": rp["id"],
        "team_p": tp["id"],
    }


class TestWorkflowNotes:
    def test_b6_rina_asks_the_history_of_a_post_idea(
        self, members, world, service_url, test_user
    ):
        rina, ids = members["rina"], members["ids"]
        history = rina.placements_history(POST)
        print(
            "B6",
            [
                (
                    m["workflow_name"],
                    m["from"],
                    m["to"],
                    m["by"] == ids["rina"],
                    bool(m["at"]),
                )
                for m in history
            ],
        )
        assert [(m["workflow_name"], m["to"]) for m in history] == [
            ("Rina's Posts", "Scheduled"),
            ("Team board", "Doing"),
            ("Team board", "To do"),
            ("Rina's Posts", "Drafting"),
            ("Rina's Posts", "Idea"),
        ]
        assert all(m["by"] == ids["rina"] and m["at"] for m in history)
        assert {m["workflow_id"] for m in history} == {
            world["rina_wf"]["id"],
            world["team_wf"]["id"],
        }
        assert [m["at"] for m in history] == sorted(
            (m["at"] for m in history), reverse=True
        )

        # Nothing changed after the fact: a replay adds nothing, a move cannot be edited or deleted.
        again = rina.placements_append_move(
            world["rina_p"],
            to="Scheduled",
            by=ids["rina"],
            via="ensemble",
            idempotency_key="r-2",
        )
        assert again["replayed"] is True
        move_id = history[0]["id"]
        headers = {
            "Authorization": f"Bearer {members['tokens']['rina']}",
            "X-Workspace-Id": test_user["workspace_id"],
        }
        url = f"{service_url}/memory/placements/{world['rina_p']}/moves/{move_id}"
        edits = [
            httpx.request(m, url, headers=headers, json={"to": "Idea"}).status_code
            for m in ("PATCH", "DELETE")
        ]
        assert edits == [405, 405]
        assert rina.placements_history(POST) == history
        print("B6 replay", again["replayed"], "edits", edits, "unchanged", True)

    def test_p1_theo_asks_for_kyles_outreach_by_id(self, members, world):
        theo = members["theo"]
        unknown = "wf_" + uuid.uuid4().hex
        answers = []
        for workflow_id in (world["kyle_wf"]["id"], unknown):
            with pytest.raises(SmartMemoryNotFoundError) as info:
                theo.workflows_get(workflow_id)
            detail = info.value.detail.replace(workflow_id, "<id>")
            answers.append(
                (info.value.status_code, workflow_error_code(info.value), detail)
            )
        print("P1", answers[0][:2], "same-as-unknown", answers[0] == answers[1])
        assert answers[0] == answers[1]
        assert answers[0][:2] == (404, "workflow_not_found")
        listed = [w["id"] for w in theo.workflows_list()["workflows"]]
        assert world["kyle_wf"]["id"] not in listed
