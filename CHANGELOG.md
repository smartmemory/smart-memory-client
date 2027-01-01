## Unreleased - Adapters for LangGraph, LlamaIndex and the Claude Agent SDK (DIST-INTEGRATIONS-1, 2027-01-01)

- Added: SmartMemory as a LangGraph store (`SmartMemoryStore`) and three memory tools for LangGraph and LangChain agents (`memory_tools`), in `smartmemory_client.integrations.langgraph`. Install with `pip install "smartmemory-client[langgraph]"`.
- Added: `smartmemory_client.integrations.llama_index`: `SmartMemoryBlock` recalls a person's notes on every turn, `memory_tools` gives remember, recall and forget. With `save_messages=True` it also keeps chat, and a kept message that was deleted does not come back when the same chat is replayed. For this a record with one-way digests and no text stays in the person's memory. Install with `pip install "smartmemory-client[llama-index]"`.
- Added: Claude Agent SDK adapter: `memory_server(notes)` and `recall_hook(notes)` in `smartmemory_client.integrations.claude_agent`. Install with `pip install "smartmemory-client[claude-agent]"`.
- test: the `dev` extra installs the three frameworks, so CI runs the adapter tests.
- fix: an adapter says that no notes are saved only when the person has none in any space (DIST-ADAPTER-EMPTY-ANSWER-1). After LangGraph saved under `("memories",)`, the LlamaIndex and Claude tools, block and hook (and the other way round) now say that nothing is saved here and that another part of the app keeps notes, without showing any of them. Which notes an adapter recalls is unchanged.
- fix: the descriptions of `remember`, `recall` and `forget` say when to call them, not only what they do (DIST-ADAPTER-RECALL-WORDS-1). A real model in a new LangChain chat answered "Where do I live?" without calling `recall`, although the note was saved. All three adapters share the words. They also ask for notes and questions in the user's own words ("I live in Lisbon."), as the Claude adapter already did for notes: in Lite, "Where do I live?" did not find "The user lives in Lisbon." The README has a line of system text for the same purpose.
- fix: with `save_messages=True`, chat whose handled record could only be written in part is no longer skipped on a retry (BUG-DIST-ADAPTER-PARTIAL-CHAT-RETRY-1). When a record fails, the records of that call are taken back, one that arrived without a reply too. Records of earlier calls stay. If taking back fails, a warning gives the number of messages.
- docs: the README section "Memory for agent frameworks" and a guide on the documentation site. The three adapters were run from a built wheel in Lite and on a local service.

## Unreleased - Shared core of the framework adapters (DIST-ADAPTER-SHARED-1, 2027-01-01)

- feat: `smartmemory_client.integrations.Memories` keeps notes per person, in Lite (`Memories.lite(folder)`, one folder per person, no account) or hosted (`Memories.hosted(workspace_for=...)`, one workspace per person). `for_user(user)` gives `put`, `get`, `list`, `search` and `delete`. Saving again on a key replaces the text.
- feat: `MemoryTools` has remember, recall and forget for any framework. No tool takes a user.
- A memory that cannot be reached raises `MemoryUnavailableError` and is never an empty answer. Two people on one workspace, a missing user, missing credentials and an edit held for review are errors too. No error, log line or printed object carries the key or a note's text.
- feat: the extras `langgraph`, `llama-index`, `claude-agent` and `lite`.
- The hosted key needs the scopes `read:memories`, `write:memories` and `delete:memories`.
- test: `tests/adapters/test_shared.py`, with the notes, questions and answers in `tests/adapters/expectations.py`.

## Unreleased - The rules of the installed packs: preview, activate, findings, state of the check (PACKS-RULES-SURFACES-1, 2026-12-28)

- feat: `SmartMemoryClient` has `preview_pack_rules`, `activate_pack_rules`, `list_pack_rule_findings` and `get_pack_rules_check`. A finding is listed only for a person who can read every record it leans on, and the page does not tell that one was left out.
- feat: an error of these methods carries `code` and `reasons`. A failure is never an empty page.
- Needs a service that carries PACKS-RULES-SURFACES-1 with the `packs_rules` switch on. Everywhere else they give a 404 with the code `switch_off`.
- test: `tests/test_pack_rules.py`.

## Unreleased - What an empty value does in an update (BUG-PATCH-CLEAR-FIELD-DROPPED-1, 2026-12-25)

- docs: `SmartMemoryClient.update` says that `None`, `""` and `{}` in `metadata` or `properties` remove the field, that `[]` is a value, and that a field which may not be emptied raises `SmartMemoryValidationError` (422 `field_not_clearable`). The client already sent the values as given. No code change.
- Needs a service that carries BUG-PATCH-CLEAR-FIELD-DROPPED-1.
- test: `tests/test_update_empty_values.py`.
## Unreleased - Review of types and patterns: undo, decisions and notes (SDK-ONTOLOGY-REVIEW-1, 2026-12-25)

- feat: `SmartMemoryClient` has `undo_ontology_decision`, `list_reviewed_types`, `get_ontology_decisions`, `get_type_notes`, `get_pattern_notes`, `list_ontology_patterns`, `list_review_patterns`, `add_ontology_pattern`, `update_ontology_pattern` and `delete_ontology_pattern`.
- feat: errors of the review queue and pattern methods carry `code` and `decision` (the decision that stands now, else `None`).
- change: a write of the review queue methods whose answer was lost now raises `WriteOutcomeUnknown` with the code `outcome_unknown`. Before, it raised `SmartMemoryTransportError` or `SmartMemoryServerError`, so code that catches those for these methods must catch `WriteOutcomeUnknown` too. It is sent once and never repeated by the client. Only `could_not_save` says that nothing changed.
- fix: a type or pattern name is sent as one encoded path segment, also in `get_ontology_type`, `get_ontology_type_audit` and `migrate_ontology_type_instances`. A name that is empty, `.` or `..` raises `ValueError` before a request, because a URL drops it and would reach another route.
- Needs a service that carries the review contract (`ontology-review-contract.json`, WEB-ONTOLOGY-REVIEW-PAGE-1).
- test: `tests/test_ontology_curate_methods.py`.

## Unreleased - What changed in the rules between two dates (DECISION-COMPARE-DATES-1, 2026-12-24)

- feat: `SmartMemoryClient.compare_decision_dates(start, end, *, site=None)` reads `GET /memory/decisions/compare`: the rules added, replaced, retracted, restored or ended between two dates, with the old and new text, when each took effect and who recorded it, plus `counts` (with `unchanged`) and `undated`. A bare day is the end of that day, UTC. 400 `invalid_date`, `reversed_dates` and `invalid_site` raise `SmartMemoryValidationError` with `error_code`.
- fix: `compare` is a reserved segment under `/memory/decisions/`, so an id spelled that way is refused before a request.
- Needs a service that carries DECISION-COMPARE-DATES-1.
- test: `tests/test_compare_dates_sdk.py` (recorded responses). The real-service check is `smart-memory-service` `tests/security/test_decision_compare_dates_notes.py::TestCompareDatesNotes::test_sdk_client_returns_the_route_answer`.

## Unreleased - A review answer can say which recorded answer it was given on (BUG-REVIEW-SETTLE-NO-EXPECTED-ANSWER-1, 2026-12-24)

- feat: `settle_conflict_review(..., expected_answer_tag=...)` sends the `answer_tag` of the row that was read. When the recorded answer changed since, the service answers 409 (`SmartMemoryValidationError`) and your answer is not recorded. Without it nothing changes.
- Needs a service that carries this change. An older one refuses the field with 422, and its rows have no `answer_tag`.

## Unreleased - An import leaves out notes deleted in the workspace (BUG-SERVICE-IMPORT-BRINGS-BACK-DELETED-1)

- feat: `import_okf(..., restore_deleted=True)` brings back notes that were deleted in the workspace after the backup was made. Without it they stay out, and `deleted_here` in the result says so (`left_out`, `others_left_out`).
- Needs a service that carries BUG-SERVICE-IMPORT-BRINGS-BACK-DELETED-1. An older one ignores the option and brings deleted notes back.
- test: `tests/test_okf_portability.py`.
## Unreleased - A save receipt that says failed or deleted is read (BUG-SDK-RECEIPT-REFUSES-END-STATES-1)

- fix: a hosted background save that ends `processing_stage` `failed` or `deleted` (receipt contract 1.2) returns a `Receipt` from `add()`, `ingest()` and `await_receipt()`. Before, they raised `ReceiptError` `unsupported_state`. `failed` has `outcome` `failed` and `error.code` `extraction_failed`; it is not a completed save.
- A receipt that breaks the contract's conditions for these states or for a queued save raises `ReceiptError` `malformed_receipt`. A 1.1 receipt with a 1.2 value raises `unsupported_state`, and a queued 1.1 receipt with a `reason` is now refused.
- test: `tests/test_save_receipt.py`, `tests/data/save_receipt_background_fixtures.json`.

## Unreleased - Choose what an export writes and what an import takes (EXPORT-IMPORT-FILTERS-1)

- feat: `export_okf(filters=...)` and `import_okf(..., filters=...)` take the same filter object (`OkfFilters`): `kinds`, `from_date`, `to_date`, `date_field`, `tags`, `sources`, `note_ids`, `withheld_fields` and `leave_out`. Without it nothing changes: the export is the full copy and the import takes the whole file.
- An empty list raises `ValueError` before any call, because it would have asked for the full copy. A filter name the server does not know raises `SmartMemoryValidationError`.
- Needs a service that carries EXPORT-IMPORT-FILTERS-1. An older one ignores the filters and answers with the full copy.
- test: `tests/test_okf_portability.py`.
## Unreleased - The delete answer can say why a decision's note stays (BUG-DASH-DECISION-ROWS-DOUBLED-1, 2026-12-24)

- docs: `delete()` names the new optional answer field `source_note_kept`. The method still returns nothing. No behavior change.
## Unreleased - Work checkpoints (CONTINUITY-SDK-1)

- feat: `save_checkpoint()`, `get_latest_checkpoint()`, `list_checkpoints()` and `get_checkpoint()` call the `/memory/checkpoints` routes. A saved checkpoint holds the progress, what blocks it and one next action. When nothing was saved the answer is `state: "none"`.
- feat: typed errors per server code in `smartmemory_client.errors`: `CheckpointNotFoundError`, `PlanNotFoundError`, `CheckpointsOffError`, `NextActionNotReadyError` (`unmet_dependencies`), `CheckpointInvalidError` (`field`). `get_checkpoint()` raises `ValueError` without a request for text that is not a checkpoint id.
- feat: these five errors are exported from the package root too.
- fix (CONTINUITY-PILOT-WAVE-1): an empty `thread` or `plan_id` raises `CheckpointInvalidError` with the field name before any request, instead of selecting other work. Leaving it out works as before. `save_checkpoint()` raises `WriteOutcomeUnknown` when the answer names no stored checkpoint: look at the thread before saving again.
- test: `tests/test_checkpoints.py`.

## Unreleased - Installing a pack can bring the packs it builds on (PACKS-BUILDS-ON-1)

- feat: `install_pack(pack, bundle=, expected_plan=)`. Both are sent only when given.
- test: `tests/test_pack_install.py`.
## Unreleased - approval rules (DECISION-APPROVAL-RULES-1 slice 1, 2026-12-23)

- feat: `get_approval_rules()`, `list_waiting_changes(limit, offset)`, `approve_waiting_change(review_id, reason)`, `reject_waiting_change(review_id, reason)` (one per `/memory/approval-rules` route) and `set_approval_rules(hold_types=..., approver_role=..., self_approval=...)` (through the workspace settings). A refused approval raises `SmartMemoryPermissionError` with the service's sentence; an unknown or another workspace's id raises `SmartMemoryNotFoundError`.
- test: `tests/test_approval_rules_methods.py`.

## Unreleased - Edits that wait for review are recognisable (WS-NOTE-EDIT-REVIEW-SDK-1)

- feat: `update()` returns the service's 202 answer as a dict, `{"status": "held_for_review", "review_id", "item_id"}`, when the workspace holds note edits for review (`review.note_edits=review`) and the edit changes the content or memory type. Nothing was written and the note is unchanged until a person approves it. New `is_held_for_review(result)` (package root export) tests for it. With the setting unset every answer is unchanged (receipt or `None`).
- feat: a 503 `review_setting_unavailable` raises the new `ReviewSettingUnavailableError` (a `SmartMemoryServerError`; `error_code`, `setting`, `status_code` 503); nothing was written, retry shortly. Exported from the package root.
- test: `tests/test_note_edit_held_for_review.py`.

## Unreleased - Read one review by id (REVIEW-SINGLE-READ-1, 2026-12-22)

- feat: `get_conflict_review(review_id)` reads `GET /memory/reasoning/reviews/{review_id}` (contract `OUTREACH-MARIUS-HITL-SURFACE-1/review-queue-contract.json` version 4). A missing, hidden or foreign id raises `SmartMemoryNotFoundError`.
- test: `tests/test_conflict_review_methods.py`.

## Unreleased - A failed audit export keeps the earlier export (BUG-LITE-CLI-UNINSTALL-SYNC-DECIDE-1)

- fix: `export_audit_events(dest=...)` writes beside `dest` and renames over it only when the export is complete. A failed or interrupted export leaves the existing file as it was and logs a WARNING.
- test: `tests/test_audit_export_keeps_old_file.py`.

## Unreleased - Search error tests follow the no-echo messages (BUG-CLIENT-PY-ERROR-ECHOES-NOTE-TEXT-1 post-land F1)

- test: `tests/test_search_metadata_filter.py` and `tests/contracts/test_lexical_channel_contract.py` assert the status-prefixed, no-echo search error message (raw detail stays on `.detail`, kept as asserted); tests only, no client change.

## Unreleased - Company defaults for members, inherited, private workspace handover count (WEB-MGMT-COMPANY-DEFAULTS-1)

- feat: `get_private_workspace_handover()` reads `GET /memory/tenant/private-workspace-handover` (signed-in company admin, names only): `{people: [{user_id, display_name, private_workspaces}], total}`, how many private workspaces pass to the company admins if a person is removed. Typed errors as every other method (403, 503 `private_handover_count_unavailable`).
- docs: `get_workspace_settings` answers carry `inherited` (the value a reset lands on); `get_tenant_settings` answers a member read only (`read_only.editable` false, company-only knobs left out). Contract: smart-memory-docs `docs/features/WS-MGMT-1/workspace-lifecycle-contract.json`.
- test: `tests/test_workspace_settings_methods.py` (route and method of the new read).

## Unreleased - Who can open a workspace, and why (WEB-MGMT-ACCESS-REASONS-1)

- feat: `get_workspace_people(workspace_id)` reads `GET /memory/workspaces/{id}/people` (contract `WorkspacePeople`, smart-memory-docs `docs/features/WEB-MEMBERSHIP-UX-1/workspace-people-contract.json`): the caller's `access_reason`, the teams with access and each person with their reason, names only. Typed errors as every other method (404 for every refusal of the id).
- test: `tests/test_client_workspace_people.py` (new: body, path, 400/401/403/404/500).
- docs (WEB-MGMT-ACCESS-REASONS-1 review 1): `get_workspace_people` answers carry `withheld_people_count`; people and teams the caller may not see have no row.

## Unreleased - Error messages no longer echo the note text (BUG-CLIENT-PY-ERROR-ECHOES-NOTE-TEXT-1)

- fix: the printable message of an HTTP error (`_request`, `search`, `ask_stream` HTTP and stream-error failures, audit export) no longer carries the response body of a 422. Known validation types print fixed guidance (for example "field required"); reflected `input`, `ctx`, `loc` and free-text `msg` are dropped, and an unknown or malformed 422 body prints `validation failed (422)`. `status_code`, the typed class, `retry_after_s` and the raw `.detail` are unchanged. Other statuses keep their body text.
- fix (r1): the same fixed text now covers 400 and 409 on every path (they print `validation failed (400|409)`), and the printable message is built from the status and fixed text, never from the HTTPX exception, so a query-parameter URL (`list_memories(q=...)`) no longer appears in `str` or `repr`. Raw body stays on `.detail`. `test_400_bad_request_raises_error_with_detail` now asserts the body is not printed.
- test: `tests/test_http_error_note_privacy.py`.

## Unreleased - Export response always closed (AUDIT-LOG-FU-CLIENT-1)

- fix: `export_audit_events` closes its opened response when the destination file cannot be created, when the returned lines are closed before the first read, and when they are dropped unread. The lines are now a closable stream (`close()`); a refusal still raises before any line is returned.

## Unreleased - Install one domain pack into a workspace (ONTO-PACKS-INSTALL-1)

- feat: `install_pack(pack, dry_run=False, expected_pack_id=None, expected_pack_version=None)` posts to `/memory/ontology/packs/install` and `list_installed_packs()` reads `/memory/ontology/packs` (contract `smart-memory-docs/docs/features/ONTO-PACKS-INSTALL-1/install-contract.json`). Both routes exist only while the service's `packs_install` switch is on (default off, 404 otherwise). Only a workspace admin may install or preview; refusals come back as typed errors whose `.detail` carries `{"detail": {"code", "reasons"}}` (400 and 409 as `SmartMemoryValidationError`, 403 as `SmartMemoryPermissionError`). The expected id and version go together; the service refuses a half pair.
- docs (r2): `install_pack` no longer says a refusal writes nothing. A refusal or repeat changes no pack state and adds no `pack_installed` event; where workspace auditing applies, an install that reaches the audited write door (a denied edit-grant install, a repeat) is recorded as a workspace attempt; a preview writes neither.
- fix (r1): docstrings name the two 403 answers (view only: plain `.detail` string from the workspace permission check; edit without admin: `not_admin`), every 409 code including `concurrent_install`, and that `installed_by`, `installed_at`, `fingerprint` and `kit` may be `None` on older records.
- test: `tests/test_pack_install.py`.

## Unreleased - A replace can name a decision already saved (CORE-DECISION-CURRENT-BY-TIME-1)

- feat: `supersede_decision(decision_id, None, reason, replacement_id=...)` links a decision already saved as the replacement, never rewritten; only `reason` is sent with it and any replacement field is a `TypeError` before a request. `new_content` may be None only with `replacement_id`. The service answers 409 with code `same_record`, `replacement_not_current` or `replacement_older`, 404 for an id this workspace cannot read, and `held_for_review` in a propose workspace (the saved decision stays current meanwhile).

## Unreleased - Default address is the hosted service (CLIENT-PY-DEFAULT-HOSTED-URL-1)

- change: `SmartMemoryClient()` with no `base_url` and none of `SMARTMEMORY_CLIENT_HOST`, `SMARTMEMORY_SERVER_HOST`, `SMARTMEMORY_SERVER_PORT` set now talks to `https://api.smartmemory.ai` (was `http://localhost:9001`). Self-hosting: pass `base_url=` or set those env names (any one of them set keeps the old `http://<host>:<port>` fallback, host `localhost`, port `9001`). An explicit `base_url` always wins.
- test: `tests/test_client_default_base_url.py`.

## 2.0.28

- Version copied from the smartmemory-core 2.0.28 release (single-source lockstep).

## Unreleased - Audit export connection reuse (BUG-REDBOARD-CLIENT-MCP-1)

- Import the audit stream response and error types directly so the connection guard recognizes that exports use the existing client pool.
## Unreleased - Caller-default workspace routing (BUG-CLIENT-PY-DEFAULT-DEMO-WORKSPACE-1)

- test: Request-header coverage selects an explicit workspace and checks its exact header value, plus omission without a workspace setting. Tests that open loopback HTTP servers are marked integration for offline CI runs.
- fix: Without a workspace argument or workspace/team environment setting, scoped requests omit `X-Workspace-Id` so the service resolves the caller default. Removed the hard-coded demo workspace. Explicit workspace choices keep their existing precedence.

## Unreleased - Credential-safe client logs (BUG-CLIENT-PY-KEY-PREFIX-IN-LOG-1)

- fix: Client initialization logs only the credential kind (live key, test key, other key or token). API key fragments and token lengths are no longer logged.

- fix: URL diagnostics omit usernames, passwords, query values and fragments without changing request destinations.
## Unreleased - `verify_audit_chain` (PLAT-AUDIT-VERIFY-MCP-1)

- feat: `verify_audit_chain(item_id=None, item_limit=100, item_offset=0, *, workspace_id=None)` reads `GET /memory/audit/verify` and returns the body verbatim (item or workspace mode). A 402 (not Enterprise) or 503 raises the client's error with its code, never a result; per-item status stays free through `explain()`.
- test: `tests/integration/test_audit_verify_client.py`.

## 2.0.27

- Version copied from the smartmemory-core 2.0.27 release (single-source lockstep).

## Unreleased - `supersede_decision` takes tags and domain; `get_decision_depends_on` (BUG-DEC-SUPERSEDE-API-1)

- feat: `supersede_decision(..., domain=None, tags=None)` sends them for the replacement (BUG-DECISIONS-SUPERSEDE-TAGS-AND-SHAPE-1). The returned dict now also carries `decision_id` (equal to `new_decision_id`), the replacement's fields and `new_decision`; existing keys are unchanged.
- feat: `get_decision_depends_on(decision_id)` reads `GET /memory/decisions/{id}/depends-on`: `depends_on`, `depended_on_by` and the `*_links` lists (DECISIONS-LINKS-REST-READ-1).
- test: `tests/test_decisions_supersede_links.py`.

## Unreleased - `delete` docstring names the erasure fields it does not return (BUG-ERASE-DURABLE-CLEANUP-1, 2026-12-10)

- docs: `SmartMemoryClient.delete` still returns `None`; its docstring says the service answer now carries `erasure_incomplete`, `erasure_pending` and `cleanup_queued`, read over HTTP. Returning them is an open question for the unit lead (it changes the return type).

## Unreleased - List and export audit events (AUDIT-LOG-SDK-1, 2026-12-09)

- feat: `SmartMemoryClient.list_audit_events(workspace_id, *, since, until, kinds, actor, result, cursor, limit)` reads `GET /memory/audit/events` (one page: `events`, `next_cursor`, `retention_days`, `recording_since`; Team and Enterprise, workspace and tenant admins)
- feat: `SmartMemoryClient.export_audit_events(workspace_id, *, since, until, format="jsonl", kinds, actor, result, dest=None)` reads `GET /memory/audit/events/export` (Enterprise): with `dest` it writes the file and returns its `Path` (a stream that fails midway leaves no partial file), without it it returns an iterator of lines. A refusal raises before any line is returned
- the workspace is the one the caller names (sent as `X-Workspace-Id`); nothing is added. 402 (`audit_log_plan_required`, `audit_export_enterprise_only`, with `upgrade_url`) raises `SmartMemoryClientError`, 403 `SmartMemoryPermissionError`, 404 `SmartMemoryNotFoundError`, 422 `SmartMemoryValidationError`; `smartmemory_client.audit_log.audit_error_code(exc)` reads the contract code
- test: `tests/integration/test_audit_log_client.py` (9 tests against the service on throwaway Postgres, Redis, Mongo and FalkorDB with the audit log running)

## Unreleased - All rules at one site on one date (SITE-RULES-ON-DATE-1, 2026-12-09)

- feat: `SmartMemoryClient.get_site_rules(scope, *, at=None, as_of=None)` reads `GET /memory/decisions/site-rules`: every rule in force at one site on one date in one call, as known now or on `as_of` (`in_force` rows with since when, what each replaced there and the change already scheduled there, plus `starts_later`, `undated`, `unplaced` and `count`). The site is sent once as a JSON `scope`; dates only when set, datetimes in UTC. 400 `invalid_scope` / `invalid_at_or_scope` raise `SmartMemoryValidationError` with `error_code`.
- fix: `site-rules` is a reserved segment under `/memory/decisions/` (`path_guard.RESERVED_SEGMENTS`), so `get_decision_history("site-rules")` and the other id paths refuse it before a request instead of reaching the new route.
- test: `tests/test_site_rules_sdk.py` (recorded responses, contract shape; the reserved id); the real-service check is `smart-memory-service` `tests/security/test_site_rules_on_date_notes.py::test_sdk_client_returns_the_route_rows`.

## Unreleased - `wait` on `add`, background-save wording (INGEST-BG-SDK-1, 2026-12-09)

`SmartMemoryClient.add()` and `add_detailed()` take `wait="stored"|"extracted"` (sent only when set, like `ingest()`'s existing `wait`). Without it a hosted service answers once the note is stored (`receipt.processing_stage == "stored"`) and reads it with the model in the background: `client.await_receipt(receipt, target="extracted")` waits for the rest, and `wait="extracted"` holds the call until the model reader is done. `wait="extracted"` with `use_pipeline=False` and any other `wait` value raise `SmartMemoryValidationError` before a request. The `ingest()` docstring no longer says "quick-return 202" (the service answers 200 with the stored receipt). Tests: `tests/test_ingest_bg_client.py` (frozen note B8, real service and extract reader on a local stack).

## 2.0.26

- Version copied from the smartmemory-core 2.0.26 release (single-source lockstep).

## 2.0.25

- Version copied from the smartmemory-core 2.0.25 release (single-source lockstep).

## 2.0.24

- Version copied from the smartmemory-core 2.0.24 release (single-source lockstep).
## Unreleased - `mark_decision_ripple_reviewed` (DECISION-RIPPLE-ALERT-1 slice 1, 2026-12-06)

`SmartMemoryClient.mark_decision_ripple_reviewed(decision_id, note)` marks a rule the effects read flags for review "reviewed, still fine" (`POST /memory/decisions/{id}/ripple-review`). A rule that is not flagged raises `SmartMemoryValidationError` (409 `nothing_to_review`); a caller the workspace's review approval refuses raises `SmartMemoryPermissionError`.

- fix r1 (review r1 M1-M3): docstrings name the 409 `change_unsettled` refusal (source replaced more than 64 times; its effects review row carries `chainCut: True`) and the history entry's `answered_change`; the vendored effects contract gains `Review.chainCut`; a test for the new refusal.

## 2.0.23

- Version copied from the smartmemory-core 2.0.23 release (single-source lockstep).

## Unreleased - workflows, placements and moves (SM-WORKFLOW-CLIENTS-1, 2026-12-05)

- feat: `workflows_list/create/get/update/list_versions/propose_change/accept/dismiss/archive` and `placements_create/list/get/delete/append_move/list_moves/for_item` read and write the SM-WORKFLOW-SERVICE-1 routes (`/memory/workflows*`, `/memory/placements*`, `/memory/items/placements`). Typed shapes in `smartmemory_client.models.workflows` (TypedDicts: `Workflow`, `WorkflowPlacement`, `WorkflowMove` and the page answers).
- feat: `placements_history(item_ref)`: every move of an item across the workflows the caller may see, newest first, each with who, when and which workflow; reads every page and the full move list of a truncated placement.
- feat: `admin_open="<reason>"` on reads opens another member's private workflow on purpose (sent as `X-Workflow-Admin-Open`, logged by the service); without it such an id answers 404 exactly like an id that does not exist. `workflow_error_code(exc)` reads the contract code (`workflow_not_found`, `version_conflict`, `move_immutable` ...).
- test: `tests/test_client_workflows.py` (every route on the wire, typed errors), `tests/integration/test_workflows_roundtrip.py` (notes B6 and P1 against a running service).

## Unreleased - `create_api_key` can bind a key to a workspace (SVC-API-KEY-WORKSPACE-1, 2026-12-05)

- feat: `create_api_key(..., workspace_id=None)` sends `workspace_id` when given; without it the request is unchanged. `list_api_keys()` rows carry `workspace_id` (`null` = not bound; absent on an older server).
- test: `tests/test_client_api_key_workspace.py`.

## 2.0.22

- Version copied from the smartmemory-core 2.0.22 release (single-source lockstep).

## 2.0.21

- Version copied from the smartmemory-core 2.0.21 release (single-source lockstep).

## Unreleased - `get_decision_digest`: what happened to the team's rules in a window (DECISION-WEEKLY-DIGEST-1, 2026-12-03)

- feat: `SmartMemoryClient.get_decision_digest(since, until)` reads `GET /memory/decisions/digest`: the rules decided, changed and now in dispute between two times, each with its reason and link, plus `quiet`, `coverage` and `truncated`. A window that is backwards, unreadable or longer than 31 days raises `SmartMemoryValidationError` with `error_code` `invalid_window`.
- test: the service's `tests/security/test_decision_digest_route.py` runs it against the real route.

## 2.0.20

What changes for a user: `ask_stream` reads the new streaming Ask route (the notes found first, then the answer's words, then the final answer).

## Unreleased - `ask_stream`: Ask's facts first, then the answer's words (PERF-FIX-ASK-STREAM-1, 2026-12-03)

- feat: `SmartMemoryClient.ask_stream(question, limit=5, reasoning=True)` reads `POST /memory/ask/stream` and yields `(event, data)`: `facts` once (before the server calls the model), `answer_delta` (`{"text"}`) as the words arrive, then `done`, exactly what `ask` returns. Errors are `ask`'s: before the first event, or in place of `done` when the stream ends with an `error` event (then drop the facts you showed).
- `smartmemory_client/_sse.py`: a small server-sent events reader.
- test: the service's `tests/security/test_ask_stream_http.py` runs `ask_stream` against the real route (order, `done` equals `ask`, another tenant's notes never appear, a 502 after the facts raises `SmartMemoryServerError`, a blank question is refused before any event).
- fix r1 (PERF-FIX-ASK-STREAM-1 pre-land review, the owner's pick (a)): `ask_stream`'s docstring states the server's hide rule: a question already in flight when a workspace is hidden may finish; every question started after the hide is refused. Nothing after the final recheck fails open (an `error`, raised, never `done`).

## 2.0.19

- Version copied from the smartmemory-core 2.0.19 release (single-source lockstep).

## 2.0.18

- Version copied from the smartmemory-core 2.0.18 release (single-source lockstep).

## Unreleased - IMPORT-CARRY-LOOSENED-SETTINGS-1 (2026-12-02)

- `import_okf(archive, carry_loosened_settings=True)` sends `carry_loosened_settings=true`. The server honours it only for an API key with the `admin:settings` scope importing an export of its own account; otherwise each loosening setting stays named in `settings.not_applied` with the reason. `settings.carry_loosened` reports `requested`, `honoured`, `why_not`. Off by default. Test: `tests/test_okf_portability.py`.
## Unreleased - `ask()` documents the related decisions and notes lists (DEMO-1204-ASK-RELATED-LISTS-1, 2026-12-02)

- `SmartMemoryClient.ask` passes `answer_lead`, `related_decisions` and `related_notes` (`[{"id", "text"}]`) through from the hosted response; the docstring describes them. `answer` is unchanged.
- test: `tests/test_ask.py`.
- fix r1: the docstring describes `answer_notice` (lines appended to `answer` after composition).

## Unreleased - Every package carries core's version again (OPS-RELEASE-SYNC-VERSIONS-1, 2026-12-01)

- `sync-core.yml` runs again on core's `core-released` dispatch and only commits the version (VERSION, CHANGELOG heading); the GitHub release, PyPI publish dispatch and Maya dispatch it had are removed. New `scripts/check-version.sh` refuses a version that differs from core's; `publish.yml` runs it before publishing (skipped with a warning on a reconciliation override).
- Review fixes: `sync-core.yml` always works on `main` (a run from another branch may only dry-run) and pushes exactly one version commit; `publish.yml` checks a reconciliation override too (it must be a released core version and the ref must carry it).
- New `scripts/check-workflow-triggers.sh`: fails if a deploy or publish workflow has any trigger other than `workflow_dispatch`, or another workflow calls or dispatches one; `sync-core.yml` runs it on `main` before its push.

## 2.0.11

## Unreleased - GRAPH-REFRESH-NOT-FULL-1

- `get_graph_full(limit=None)`: sends `If-None-Match` with the ETag of the last body for the same base URL, workspace and limit. On `304 Not Modified` it returns a copy of the kept body, so an unchanged graph costs no body on the wire. Internal `_request(..., return_response=True)` now lets a 304 through instead of raising. Test: `tests/test_graph_api_methods.py`.

## Unreleased - BUG-ASK-LIMIT1-SOURCE-NOTE-OUTRANKS-DECISION-1

- `ask(...)`: the `decision` block documents `in_force_on` and `rationale`. On a question about one day ("on 1 January 2026") the decision is the one in force on that day, which may have been replaced since: `in_force_on` is that day (YYYY-MM-DD) and `status` may be `superseded`. `in_force_on` is absent on any other question. The client returns the service JSON unchanged. Test: `tests/test_ask.py::TestAsk::test_dated_decision_block_keeps_its_day`.

## Unreleased - DECISION-CREATE-CONFLICT-CHECK-ALL-PATHS-1

- `create_decision(..., conflict_choices=None)`: the service now checks a new decision against the rules in force. A contradiction raises `DecisionConflictError` (a `SmartMemoryValidationError`, HTTP 409 `decision_conflict`) and stores nothing. `.conflicts` lists the rules (`id`, `content`, `kind` replaces|clash, `why`), `.choices` the answers. Call again with `conflict_choices={rule_id: "replace" | "keep_both" | "cancel"}` (or `{"choice": "keep_both", "scope": "..."}`) naming exactly the rules listed.

## 2.0.9

## Unreleased - TEST-MCP-CLIENT-BOARD-TRIAGE-1 (tests only, 2026-11-28)

- Removed the save-then-read census (`tests/test_save_then_read_census.py`, `scripts/save_then_read_census.py`, `tests/data/save_then_read_census.json`): a census over this repo's own tests, red since before TEST-TEARDOWN-1. The prepared waits stay covered by `tests/test_public_wait.py`. Same change in smart-memory-mcp.
- `test_client_conn_reuse.py`: the loopback server fixture clears proxy settings and sets `NO_PROXY` for 127.0.0.1. A proxy (environment or macOS system settings) opened one upstream connection per call, so the reuse rows were red although the SDK reused its connection. The rows still fail on a client that opens a connection per call.
- `test_client.py`: `test_health_check`, `test_add_memory_requires_auth` and `test_search_requires_auth` run on a real loopback HTTP server instead of a live service on localhost:9001, so they no longer skip. The auth rows now assert the typed `SmartMemoryPermissionError` with status 401 and that no credentials were sent.
- Moved `tests/integration/test_decision_history_cursor_walk.py` (note H2, skipped without a seed file nothing wrote) to smart-memory-service `tests/security/test_decision_history_cursor_notes_route.py::TestHistoryCursorNotes::test_h2_client_cursor_walk_returns_all_six_once_in_order`.
- Fix r1 (review r1): `test_add_memory_requires_auth` / `test_search_requires_auth` name their real-service cover, smart-memory-service `tests/security/test_sdk_requires_auth_route.py`. New `tests/test_prepared_waits.py` keeps the census's prepared-wait check (body unchanged) over the deferred rows, now in `tests/data/prepared_waits.json`.

## Unreleased

- `ask` documents two new response fields from the hosted API (SAME-ANSWER-U4): `decision`, the current decision that matches the question (rule, what it replaced, the reason), and `lanes_failed`, the search lanes that failed for the answer.

## Unreleased - Decision effects

- Read, preview and commit decision effects with per-conflict resolutions. Add, confirm and remove dependencies. HTTP 429 raises `SmartMemoryRateLimitError`, a subclass of `SmartMemoryClientError`.

- TEST-TEARDOWN-1 fix round 1 (2026-11-25): put back `test_save_then_read_census.py::test_the_engine_is_pinned_by_its_hash` (it also checks that an engine edit changes the hash) and `test_client_conn_reuse.py::test_no_other_module_in_the_package_opens_connections` (recorded flip). Four removed, not six.
- TEST-TEARDOWN-1: Remove five source and census checks and one duplicate metadata-filter case from the Python SDK tests.

## 2.0.7

## Unreleased - BUG-DECISION-HISTORY-PAGE-TIE-1: history cursor (2026-11-23)

- `get_decision_history(..., cursor=...)`: pass the previous page's `next_cursor`; entries recorded at one instant are no longer skipped. `before` is deprecated (lossy at ties) and still sent as before. 400 `invalid_cursor` surfaces as `SmartMemoryValidationError.error_code`. New `tests/integration/test_decision_history_cursor_walk.py` (note H2, real HTTP, needs `SM_DV_HISTORY_SEED`).

## Unreleased - BUG-SUPERSEDE-ISOLATES-REPLACEMENT-1: typed link rows for neighbors and decision provenance (2026-11-23)

- New `smartmemory_client.models.NeighborRow` and `InheritedLink` (TypedDict, typing only; the client still returns dicts). `get_neighbors` rows carry `link_class`, `inherited`, `inherited_from`, `inherited_depth`; `get_provenance_chain` carries `inherited_links`. Contract: `smart-memory-docs/docs/features/BUG-SUPERSEDE-ISOLATES-REPLACEMENT-1/inherited-links-contract.json`. Needs the service change of the same unit.
## Unreleased - BUG-OKF-IMPORT-SLOW-1: background import and export vectors option (2026-11-23)

- `import_okf(archive, background=True)`, new `okf_import_job(run_id)`, `export_okf(vectors=False)`.

## Unreleased - BUG-EXPORT-CLEAR-IMPORT-DUPLICATE-DECISIONS-1: add without re-mined decisions, import merge counts (2026-11-23)

- `add(..., extract_decisions=False)` (also `add_detailed`): adds the note with decision extraction off (`POST /memory/add` `extract_decisions`). Sent only when set.
- `import_okf` docstring names the merge counts the service now returns: `created`, `merged`, `links_added`, `replacements_restored`, `replacements_not_restored`.
- Tests: `tests/test_embed_control_and_supersede_link.py` (forwarded when set, omitted when not).

## 2.0.4

## Unreleased - BUG-FAIL-IF-CONFLICTED-SOURCE-DATE-1: a strict read that could not decide raises its own error (2026-11-21)

- New `ConflictCheckUndecidedError` (a `SmartMemoryValidationError`, `code = "conflict_check_undecided"`, `pairs` and `reason` read from the response). The service answers 409 `conflict_check_undecided` when `fail_if_conflicted=True` and two notes share a product-code-like name but give different numbers the checker could not compare. It is not a `RecallConflictError`: no disagreement was proven. `search` and `recall_pack` raise it. It was a generic `SmartMemoryValidationError`.
- New `SmartMemoryClient.last_conflict_check`: the `conflict_check` marker of the most recent `search()` when the server setting `conflict_check_unsure` is `mark` (`None` otherwise, reset on every call). `recall_pack` returns it as `manifest["conflict_check"]`.
- `RecallConflictError.method` and `ConflictCheckUndecidedError.method`, `.hint`, `.pairs_not_checked`: read unchanged from the 409 body when the service sends them (core's Jev judge build), `None` otherwise.
- Tests: `tests/test_conflict_check_undecided.py` (new, real `httpx` client on a `MockTransport`, the service's real response bodies). Needs the service change of the same unit.
## 2.0.3

## Unreleased - DECISION-DOOR-1 shape (b): typed refusal of generic writes to a decision's history (2026-11-19)

- New `DecisionHistoryProtectedError` (a `SmartMemoryValidationError`, `error_code = "decision_history_protected"`). The service answers 409 with that code when `update()`, an edge or link call, or a graph bulk call would change a decision's status, supersession or lifecycle links through a generic write. `update()` raises it as is (before, any 409 became a `SaveConflictError`). Decision history changes only through the decision methods (`supersede_decision`, ...).
## Unreleased - STUDIO-DECISION-VIEW-1 U5: the three decision reads (2026-11-18)

- `SmartMemoryClient.get_decision_history(decision_id, limit=, before=, as_of=)`, `get_decision_sites(decision_id, at=, scopes=)` and `list_decision_auto_changes(since=, status=, limit=, offset=)` read `/memory/decisions/{id}/history`, `/memory/decisions/{id}/sites` and `/memory/decisions/auto-changes`. Refusals raise the existing typed errors (404 `SmartMemoryNotFoundError`, 400 `SmartMemoryValidationError` with `error_code`). Datetimes are sent in UTC.
- Decision detail examples explain the rollout display label and lifecycle status. Site table documentation covers the 503 response when site history is unavailable.
- `auto-changes` is now a reserved decision id segment (it is a route name), so `get_decision("auto-changes")` raises `ValueError` before any request.
- History documents the service’s named 400 response for an invalid limit. Added decision read examples and coverage for permission and server errors. Decision read validation errors carry the named service code on the 2.0 client.

## 2.0.2

- REL-2-0-2-MERGED-TIP-1: `set_supersession_policy` docstring and README now say turning the review hold off (`retire`, or `None` when the inherited value is `retire`) needs a workspace owner or admin. Docs only.

## Unreleased - OUTREACH-MARIUS-HITL-SURFACE-1 part 8: an API key can approve a held decision (2026-11-16)

- `set_review_approval` accepts `person_or_key` (the service default since part 8: a signed-in person or an API key approves). Docstrings name the three values and that loosening needs a workspace admin.

## Unreleased - OUTREACH-MARIUS-HITL-SURFACE-1 part 7: only a person approves by default (2026-11-16)

- Only a person approves a review by default now (service side). New `get_review_approval` and `set_review_approval` (`person_only`, `anyone` or `None` to inherit) on the workspace settings route.
- `settle_conflict_review` raises `SmartMemoryPermissionError` whose message is the service's 403 sentence as written. `list_conflict_reviews` documents `total`.

## Unreleased - OUTREACH-MARIUS-HITL-SURFACE-1 part 4: list replaced and retracted decisions (2026-11-16)

- `list_decisions(status=...)`: `active` (default), `superseded`, `retracted` or `pending`, sent as the `GET /memory/decisions` route's existing `status` filter. Any other value raises `ValueError` before a request. Proven against the real service app in smart-memory-mcp `tests/real_service/test_hosted_decisions_connector_notes.py`.

## Unreleased - OUTREACH-MARIUS-HITL-SURFACE-1 part 2: a replacing decision waits for a person in propose mode (2026-11-16)

- `supersede_decision` documents the `held_for_review` answer (`review_id`, `new_decision_id` None) a propose workspace returns. No code change: the response is returned as sent.

## Unreleased - DECISION-RESTORE-ONE-ACTION-1: restore a wrongly retired decision (2026-11-15)

- `SmartMemoryClient.restore_decision(decision_id, reason)` posts to `/memory/decisions/{decision_id}/restore`.
- Review fix round 1: new `smartmemory_client/path_guard.py`. Every decision method refuses, before any request, an id that could reach another route (`/`, `\\`, `.`, `..`, control characters, a route name such as `search`) and sends any other id as one encoded path segment.
- `restore_decision` docstring: the lifecycle notes a decision read returns come from its history, and gain `retired_by` and `retracted_by`.

## Unreleased - CLAIMS-BUILD-21: search results name the lanes that found them (2026-11-14)

- `MemoryItem.matched_by` (`Optional[List[str]]`): the retrieval lanes that found a search result, as the service returns them (for example `["lexical", "semantic"]`). `None` means not recorded on that server path; an older server without the field reads as `None`, no error.

## Unreleased - CLAIMS-BUILD-20: optional `decided_by` and `recommended_by` on decisions (2026-11-14)

- `create_decision`, `create_pending_decision` and `supersede_decision` take keyword-only `decided_by` and `recommended_by`: who decided and who recommended, as the caller states it. Sent only when given. Caller-supplied, not verified, never used for authorization. The service enforces the 256-character limit (422).

## Unreleased - CLAIMS-BUILD-02: ask returns the ids it cited (2026-11-14)

- Docs (CLAIMS-02-FIX1): the `ask()` docstring names both fixed texts: "No stored record matches this question." when nothing matched, "The answer could not be tied to a stored record." when the model cited none of the evidence.
- Docs: `SmartMemoryClient.ask()` docstring names the new response fields `used_evidence_ids` and `grounded`, and `memory_type` and `created_at` on every evidence item. The fixed "No stored record matches this question." answer comes back with `grounded: false` when nothing matches or the model cites no evidence. No request change.

## 2.0.1

Version bump to 2.0.1, every SmartMemory repo reads the same version (REL-2.0-VERSION-BUMP-2.0.1-1).

## SVC-2.0-SAVE-KEY-REPLAY-1

- Document hosted save-key replay across add, ingest, document and conversation routes, scoped conflicts, 30-day retention and current-authority checks.

## Unreleased - WS-POLICY-10 B: members create private workspaces (2026-11-09)

- `create_workspace(name, team_id=None, description=None)`: `team_id` is optional. Without it the service creates your own private workspace with no Team, which nobody else can see, and the body carries no `team_id` (WS-POLICY-10 B, OWNER D-0147). The new workspace is not made the session default.

## Unreleased - WS-MGMT-16-FU client (2026-11-09)

- Added `get_workspace_settings`, `update_workspace_settings(patch, workspace_id=None, if_match=None)`, `get_tenant_settings` and `update_tenant_settings(patch, if_match=None)` over `GET/PATCH /memory/workspaces/{id}/settings` and `/memory/tenant/settings` (contract `modules.settings`). `patch` is `{block: {knob: value | None}}`; `If-Match` is sent when `if_match` is given. 403/409/503 raise the existing typed errors. `get_supersession_policy` and `set_supersession_policy` now run on them, same return shapes.

## Unreleased - BILL-2.0-SPINE-PURGE-DECISION-1 (2026-11-08)

- Docs only: `delete_workspace` now says what happens after the 30-day restore window. Content is erased for good, and the workspace's billing records are kept 7 years for accounting, marked deleted and never shown. No behaviour change in the client.

## Unreleased - REL-2.0-VERSION-BUMP-1: version 2.0.0 (2026-11-08)

- Version set to 2.0.0 on the 2.0 branch. No tag, no publish (D-0138).

## Unreleased - OUTREACH-MARIUS-HITL-SURFACE-1 (2026-11-08)

- Added `list_conflict_reviews(status, limit, offset)` and `settle_conflict_review(review_id, action, reason)` over `GET /memory/reasoning/reviews` and `POST /memory/reasoning/reviews/{review_id}/settle` (the server records the authenticated caller as the actor; the SDK sends none). Added `get_supersession_policy(workspace_id=None)` and `set_supersession_policy(policy, workspace_id=None, if_match=None)` over the workspace settings knob `review.supersession`. Contract: smart-memory-docs `docs/features/OUTREACH-MARIUS-HITL-SURFACE-1/review-queue-contract.json`.

## Unreleased - SDK-2.0-STAGE-STORAGE-STRATEGY-FU-1 (2026-11-08)

- `run_storage_stage(storage_strategy=...)` is typed `Optional[StorageStrategy]` (`Literal["dual_node", "single_node", "memory_only"]`, exported from `smartmemory_client.client`). The service answers any other value with a 422 naming them.

## Unreleased - D-0139 on-top merge resolution

- Preserve complete SDK files while combining non-admitted-route guards with safe retry and scope binding.

## Unreleased - D-0139 gate rollback: RECALL-CONFLICT-FLAG-1 (2026-11-07)

## Unreleased - RECALL-CONFLICT-FLAG-1 D-0139 repair

- Format the restored client conflict adapter without changing the typed 409 mapping or fail_if_conflicted payload.

# Changelog

## Unreleased - RECALL-CONFLICT-FLAG-1 continuation

- Preserve recall conflict evidence and expose strict read options with typed RecallConflictError.
## Unreleased - REL-CALLERS-SERVICE-1-FU-404-VIEWER-ROW-1 (2026-11-06)

- Correct record declaration documentation to name the supported add() client method.


- SDK-2.0-RETRY-SAFETY-1: Raise WriteOutcomeUnknown after one ambiguous add attempt instead of duplicating a possibly committed write.
All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## Unreleased
- CLIENT-2.0-ACCEPT-TEST-DRIFT-1: align HTTP integration assertions with 2.0 item-save receipts and typed missing-item errors. Classify workspace restore as lifecycle administration, follow delegated save methods, name newer test dispositions and regenerate the save/read fixture without weakening the census rule.
- SM-SCOPED-VALIDITY-1 U09: add optional business_scope and valid_at to search and decision reads, plus scope_go_lives and global valid_from on replacement methods. Decision creation carries schedules. New options omit None, encode GET scope once and serialize datetimes in UTC. Preserve positional arguments, existing ASOF behavior and typed server errors without write retries. Adds request mapping tests and real local HTTP golden flows.
- SM-EVIDENCE-TYPE-1 (2026-11-04; service routes on smart-memory-service `wk/SM-EVIDENCE-TYPE-1`): `record_evidence(record)` (`POST /memory/evidence`, a Compose `ev:` record, idempotent on its id), `get_evidence(evidence_id)` (`GET /memory/evidence/{id}`, node id or `ev:` ref) and `link_decision_evidence(decision_id, evidence_id)` (`POST /memory/decisions/{id}/evidence`, confidence unchanged). Path ids are URL-quoted. Tests: `TestEvidenceMethods` in `tests/test_decision_methods.py`, three rows in `tests/test_url_contracts.py`.

- SM-ASOF-DECISIONS-1: optional `as_of` (ISO 8601) on `get_decision`, `list_decisions`, `search_decisions`, `get_provenance_chain` and `policy_bundle` (the `as_of` query param) and on `recall_pack` (the `as_of` body key). Each read answers from the decision state at that instant: the status, statement and version live then, never notes added later; the server echoes `as_of` and the recall manifest lists `dropped_sections` (active plan, anchors have no history). Sent only when set, so a call without it is byte-identical. The value passes through unchanged; a bad one is a 400 `invalid_as_of` (`SmartMemoryValidationError`). `as_of` with `provenance_memory_id` is a server 400. Tests: `tests/test_decision_as_of.py`.

- FWD-MERGE-4 (main -> 2.0 catch-up, 2026-11-04): main's 23 commits merged whole. Conflicts resolved onto the 2.0 contract: the HTTP error classes stay in `errors.py`, which gains main's `SmartMemoryClientError.error_code` and `SmartMemoryRoutingConflictError` (still re-exported from `client` and the package). `add()` keeps returning the `Receipt` (G52); main's `add_detailed()` is kept with the same arguments plus `idempotency_key` and also returns the `Receipt`, and `routing_echo()` now reads a `Receipt` (the WS-ROUTING-2 write echo rides in `receipt.raw`). `ingest()` keeps the 2.0 receipt docstring plus a routing-echo note; main's 1.x `held`/low-confidence result wording (CORE-CONSOLIDATION-MIN-CONF-1) is not carried, it describes the 1.x result dict. `list_memories()` keeps the 2.0 twin text and test table (both skip counts).

- security, SVC-BILLING-TRIAL-DAYS-1 (2026-11-03): `create_checkout_session(tier, billing_period)` loses its `trial_days` parameter and no longer sends a `trial_days` key. The service now owns the trial length (`POST /subscription/checkout` dropped the request field); a caller passing `trial_days=` gets a `TypeError` instead of a checkout that silently has no trial.
- **AUTH-ORG-DOMAIN-SSO-1 rescope (c):** new `set_team_member_read_only(team_id, member_user_id, read_only)` (`PUT /memory/teams/{team_id}/members/{member_user_id}/read-only`, body `{"read_only": bool}`): an organization admin sets or clears another member's read-only flag (session only, never an API key or the caller's own membership; an admin target is 409). The team, member list and permissions responses now carry `read_only`.

- fix, SDK-2.0-STAGE-STORAGE-STRATEGY-1: `run_storage_stage(predecessor, storage_strategy=None)` no longer sends the invalid default `"standard"` (core refuses it, surfacing as a 500). The key is omitted when `None` so the server default (`dual_node`) applies; allowed values `dual_node|single_node|memory_only` are documented. An explicit value passes through unchanged.

- ci, CI-2.0-MANUAL-ONLY-SWEEP-1 (2.0 port of main GH-ACTIONS-MANUAL-1, owner policy 2026-10-29): the Actions workflow triggers on this line are `workflow_dispatch` only (no push or pull_request triggers). Workflow trigger blocks only, no job body change.

- CLIENT-2.0-DOCUMENT-INGEST-1: `ingest_document(source, source_type=None, chunk_size=None, chunk_strategy=None, reference=None, context=None, idempotency_key=None)` posts `POST /memory/ingest/document` (Python twin of JS `ingestDocument`) and returns the `document_save` `Receipt` (`item_id` is the document id). Strict decode: a 1.x body raises `ReceiptError(not_a_receipt)`, no legacy bridge (`_save(..., legacy_bridge=False)`). A non-http(s) `source` raises `ValueError` before any request. No async client exists, so no async twin.

- PYCLIENT-2.0-RECEIPT-LEGACY-BRIDGE-1 (Python twin of SDKJS-2.0-RECEIPT-LEGACY-BRIDGE-1): `add()` and `ingest()` read the legacy hosted save 2xx body (`id` or `item_id`, `status` in created/unchanged/replaced) as a stored `Receipt` with `legacy=True`, no `run_id`/`status_url`, one WARNING per process, until the hosted receipt producer lands. `await_receipt` on it raises `ReceiptError(code="legacy_receipt_no_status")`. Every other non-receipt body is still `not_a_receipt`; edits, stages and status reads stay strict. TODO(SVC-INGEST-WAIT-STATUS-1): remove the bridge with that unit.

- docs(client): SVC-2.0-LIST-SKIPPED-ROWS-EXPOSE-TWIN-1 (2026-10-29; 2.0 twin of main SVC-LIST-SKIPPED-ROWS-EXPOSE-1 `49b9aafcedcf`): `list_memories` documents `skipped_rows` and `unattributable_skipped_rows`. No code change: it already returns the raw response dict. `tests/test_url_contracts.py` `test_list_memories_surfaces_skip_counts` (4 rows: both counts pass through, a missing key stays missing, no fabricated 0).
- WS-MGMT-12: workspace lifecycle methods `get_workspace`, `update_workspace(workspace_id, name=None, description=None)` (PATCH, only the fields passed; neither raises `ValueError` before any request), `delete_workspace` (hide, returns the 202 body) and `restore_workspace`; `list_workspaces(include_hidden=False)` adds `?include=hidden` when true. Errors use the existing mapping (403 `SmartMemoryPermissionError`, 404 `SmartMemoryNotFoundError`, 409 `SmartMemoryValidationError`, 503 `SmartMemoryServerError`).

- REL-CALLERS-PYSDK-AWAIT-RETRY-AFTER-FU-1: `await_receipt` honours `retry_after_ms` after a successful held status read: the delay is slept as a minimum, and one that cannot fit the remaining deadline returns the pending receipt with `client_timed_out=True` without another request. A held read with no delay still re-reads at once. The only other early-`continue` in the await/poll helpers was that held branch (`_save_transport.py`); the save retry loop already checks the deadline before its sleep.

- REL-CALLERS-PYSDK-1 (2.0.0, breaking): `add()` and `ingest()` return a `Receipt` (`.item_id`, `.run_id`, `.status_url`, `.revision`, `.terminal`, `.result_availability`, `.client_timed_out`), never a bare id or result dict (G52). `ingest_full()` is removed: use `ingest(content, wait="extracted")` (G51). New `await_receipt(receipt, timeout=30.0)` returns the pending receipt with `client_timed_out=True` at the deadline instead of raising (G53). One `sm2_` UUID v4 `idempotency_key` per logical save, at most 4 attempts on transport loss and 408/429/500/502/503/504 with the same key and body, never on 400/401/403/404/409/422 (ST14). `update(..., expected_revision=)` sends the edit precondition and a stale edit raises `RevisionConflictError` (G131). `promote_procedure_candidate` loses `remove_working_items` (G129). `run_extraction_stage` ... `run_grounding_stage` return the `stage_job` receipt, dependent stages take the awaited receipt or its `pipeline_state_run_id`, and chaining failures raise `StageChainError` (G169, ST33). Migration: `smart-memory-ops/units/REL-CALLERS-PYSDK-1/migration-note.md`.

- DEPS-LATEST-2.0-1-py (2026-10-22): no exact pins and no lock or Dockerfile in this repo (floors only: httpx, pydantic, python-dateutil), so nothing was bumped. `tests/` (not integration) on the latest resolved set (httpx 0.28.1, pydantic 2.14.1, python-dateutil 2.9.0.post0): 637 passed, 4 xfailed.

- **SVC-LIST-SKIPPED-ROWS-EXPOSE-1:** `list_memories()` documents `skipped_rows` in its return envelope (rows in scope the server could not read, left out of `items` and `total`; a destructive caller must not treat the listing as complete while it is above 0). The method already returns the response dict as sent, so no code change: an older server omits the key, read it with `.get("skipped_rows")` and treat `None` as unknown. Test row table in `tests/test_url_contracts.py` (2 surfaces, 0 surfaces, missing stays missing). No version bump.

- **WS-ROUTING-4:** new `set_session_workspace(workspace_id, client_key, context_key=None)` (`PUT /memory/routing/session`) and `clear_session_workspace(client_key, context_key=None)` (`DELETE /memory/routing/session`, keys as query params). A pick makes header-less writes carrying `X-SM-Client: <client_key>` (and `X-SM-Context` for a context pick) land in that workspace until it goes idle (service default 24 h). Typed errors: 403 `SmartMemoryPermissionError` (not usable, same for a missing workspace), 409 / 422 / 400 `SmartMemoryValidationError` (workspace-bound key, bad key grammar), 404 `SmartMemoryNotFoundError` (an older service), 5xx `SmartMemoryServerError`. Tests: `tests/test_client_session_workspace.py` (method, URL, body and params per call, every error status for both methods).

- **WS-ROUTING-2b:** mirrors the WS-ROUTING-2 service routes (service `89001b76c898`). `get_routing_prefs()` (`GET /memory/routing/prefs`, no row reads `{None, 0, None}`), `set_routing_prefs(account_default_workspace_id, version)` (`PUT`, compare-and-set on `version`, `None` clears) and `explain_routing(client_key=None, context_key=None, file_workspace_id=None)` (`GET /memory/routing/explain`, only given args go on the query). A lost CAS (`409 routing_prefs_version_conflict`) raises the new `SmartMemoryRoutingConflictError` (a `SmartMemoryValidationError`): re-read and retry. Every other 403/409/422 keeps its existing class and gains `error_code` (the server `error`: `routing_prefs_human_only`, `client_bound_to_workspace`, `insufficient_team_permissions`; `None` for a 422 list or plain text). Write echo: new `add_detailed()` (same args as `add()`, returns the whole response; `add()` still returns the id) and `SmartMemoryClient.routing_echo(result)` / `routing_echo()` read `workspace_id`, `workspace_name`, `routed_by` and `notices` off `add_detailed`/`ingest`/`ingest_full`/`ingest_conversation` results as typed fields, `None`/`[]` on an older server. New TypedDicts `RoutingPrefs`, `RoutingExplain`, `RoutingEcho`. `X-SM-Client` is not sent (no hint value exists in the client yet, WS-ROUTING-3). Tests: `tests/test_client_routing.py` (mocked `httpx.Client.request`, one row per documented error shape).

- **CLIENT-CONN-REUSE-1:** the pooled `httpx.Client` now keeps idle connections for 30 s (httpx default 5 s), so a caller that pauses more than 5 s between calls no longer re-pays TCP + TLS (3 round trips, about 0.6 s at 260 ms RTT) on every call. Measured against `api.smartmemory.ai/health`: calls 6 s apart went from 4 connects to 1, 12 s apart from 3 to 1. New optional extra `smartmemory-client[http2]` (installs `h2`): when present the client speaks HTTP/2, so 8 concurrent calls share 1 connection instead of opening 8. No new hard dependency. Tests: `tests/test_client_conn_reuse.py` (real loopback keep-alive server counting connections, one row per request-path class, plus an AST guard that only `__init__` builds an `httpx.Client`).

- **VEC-CONTRACT-NULLABLE-SAMPLED-1:** `vector_projection()` documents that `["sampled"]` is `None` when `["total"]` is withheld (docstring only; the dict passes through untouched). One new null round-trip row in `tests/test_client_vector.py`.

- **VEC-CONTRACT-NULLABLE-COUNTS-1:** the vector methods document that `vector_query()["truncated"]`, `vector_stats()["collections"][i]["count"]` and `["missing_count"]`, `vector_missing()["total"]` and `vector_projection()["total"]` can be `None` (core withholds a figure when the store's scope filters do not pin the caller; contract `vector-contract.json`). Results are plain dicts handed back untouched, so there is no model or parser to change. Tests: one null round-trip row per figure in `tests/test_client_vector.py`.

- **WEB-VECTOR-SEARCH-TAB-1 (VEC-TAB-U6):** `vector_projection(dims=3, method="pca", limit=None, collection="memory")` for `GET /memory/vector/projection` (the Vectors tab map view): the caller's in-scope vectors as 2D/3D coordinates and ids, never an embedding. `limit` is sent as given (server clamps to 2000) and omitted when None. Errors map like the other vector methods: 400 validation, 404 unknown collection, 501 `SmartMemoryUnsupportedError` (umap not enabled, or the backend cannot sample), 503 `SmartMemorySubstrateError`. Tests: request-shape and typed-error rows in `tests/test_client_vector.py`.

- **SVC-LIST-EXCLUDE-ENTITY-1 (part B):** `list_memories(exclude_node_category=None, q=None)` for the new `GET /memory/list` filters. `exclude_node_category` (a list, tuple or one string) is sent as a repeated `exclude_node_category` param, `q` as a case-insensitive substring over content. Both are applied by the service before pagination, so `total` counts the filtered set. `None` omits the param, an empty list sends nothing, and over-limit input (more than 20 categories, `q` over 200 characters) is passed through untouched so the service answers 422 and nothing is truncated. `order` already existed and is unchanged. Tests: `tests/test_client_list_filters.py` (exact wire query per input shape, mocked `httpx.Client.request`). Contract: `GRAPH-API-1l/list-filters-contract.json` 1.1.0.

- **UPGRADE-NUDGES-9:** `get_next_upgrade_nudge(surface="web")` (`GET /upgrade-nudges/next?surface=`, returns `{"nudge": None}` or `{"nudge": {nudge_key, kind, surface, target_tier, audience, anchor, copy, actions}}`) and `record_upgrade_nudge_shown(nudge_key)`, `record_upgrade_nudge_clicked(nudge_key)`, `record_upgrade_nudge_dismissed(nudge_key)` (`POST /upgrade-nudges/{nudge_key}/shown|clicked|dismissed`, each returns `{"recorded": bool}`, `False` for an ineligible caller or the kill switch off). Bodies are returned untouched, `nudge_key` is URL-quoted and an empty or non-string key raises `ValueError` before any request. 404 `unknown_nudge_key` raises `SmartMemoryNotFoundError`, 422 `validation_error` raises `SmartMemoryValidationError`. Tests: `tests/test_client_upgrade_nudges.py` (real `_request`, mocked `httpx.Client.request`). Service pair: UPGRADE-NUDGES-8 (service `11c04b30277e`).

- **WEB-VECTOR-SEARCH-TAB-1 (VEC-TAB-U4):** `vector_query(text, embedding, top_k, memory_type, origin_prefix, collection, include_embedding)`, `vector_stats()`, `vector_inspect(item_id, top_k, collection, include_embedding)` and `vector_missing(limit, cursor, collection)` for the read-only `/memory/vector/*` routes. Clamps (`top_k` 50 and 20, `limit` 200) and the opaque `cursor` are the server's, passed through unchanged. New typed errors `SmartMemoryUnsupportedError` (501) and `SmartMemorySubstrateError` (503), both subclasses of `SmartMemoryServerError`, raised by the `vector_*` methods only; 404, 400 and 403 use the existing types. Tests: `tests/test_client_vector.py` (every route, parameter and contract status).

- **DEV-ONBOARD-FU-SCOPED-SEARCH-NEARMISS-1** (tests only, no client code change): parity check with the service's 422 and the JS SDK's throw on a misspelt filter name. `search()` has no `**kwargs`, so `filters`, `filter`, `metadata_filters`, `metadataFilter`, `metadataFilters`, `where` and `meta_filter` already raise `TypeError` before any request, and a non-dict `metadata_filter` raises `ValueError`. New `tests/test_search_filter_nearmiss.py` pins both (7 near-miss rows, 5 non-dict rows), so a later `**kwargs` that would swallow a typo turns it red.

- **DEV-ONBOARD-FU-SCOPED-SEARCH-1:** `search(..., metadata_filter={...})` narrows ranked results to items whose stored properties match (e.g. one end customer). Empty or None sends nothing. A refused filter raises `SmartMemoryValidationError` (422); `last_search_coverage["metadata_filter_incomplete"]` reports a short pool.

- `export_okf()` docstring: WS-MGMT-20. `GET /memory/okf/export` needs workspace admin or tenant admin, any other caller gets a 403.
- `ingest()` docstring: CORE-CONSOLIDATION-MIN-CONF-1 documents the receipt `status` values (`created`, `unchanged`, `replaced`, `held`) and the low-confidence outcomes. Low extraction is pruned or returned as `created` with `extraction_held`; `held` now comes only from a low caller confidence with no measured extraction, or the server's `veto` rollback mode. Docs only, no behavior change.
- `get_me()` / `SessionResponse.tenant_name`: SVC-AUTH-ME-TENANT-NAME-1. `GET /auth/me` returns the display name of the active tenant (`tenant_id`) as `tenant_name`, `null` when the tenant is unnamed. Optional in the typed dict and passed through unchanged by `normalize_session_response`; a server that predates the field leaves the key absent.
- `get_workspace_access(workspace_id)`: SVC-WORKSPACE-ACCESS-1, `GET /memory/workspaces/{workspace_id}/access`. Returns `{workspace_id, teams: [{team_id, name, permission, team_exists}], users: [{user_id, permission}]}`. A grant whose Team was deleted is listed with `team_exists` False and `name` None. Readable by a tenant admin or a Workspace admin (the share and revoke check), `SmartMemoryPermissionError` for anyone else in the tenant, `SmartMemoryNotFoundError` for another tenant's or an unknown id. Tests: `tests/test_client_workspace_access.py` (body and URL, 400/401/403/404/422/500 to the typed errors).
- `list_billing_managers()` and `get_subscription()`: SVC-BILLING-MEMBERS-1. `list_billing_managers()` returns `members` (`user_id`, `email`, `name`, `is_admin`, `listed` per current member) for an organization admin only, no `members` key for anyone else, `user_ids` unchanged. `get_subscription()` returns `billing_refusal` (`""`, `api_key`, `not_admin` or `comp`) next to `can_manage_billing`. Both are the service body passed through, so older clients keep working.
- `grant_billing_manager(user_id)` and `revoke_billing_manager(user_id)`: SVC-BILLING-ROLE-1, `PUT` and `DELETE /subscription/billing-managers/{user_id}`. An organization admin lets a member of the same organization manage billing, or takes that back. Both return `{user_id, listed}` (`listed` is the explicit list entry, not the effective permission) and are idempotent. `get_subscription()` now documents the new `can_manage_billing` field of `GET /subscription/current`. Tests: `tests/test_client_full_coverage.py` subscription row.
- `list_billing_managers()`: SVC-BILLING-ROLE-FU-1, `GET /subscription/billing-managers`. Returns `{user_ids: [...]}` of the current members an admin let manage billing, readable by any signed-in member, `SmartMemoryPermissionError` for an API key. `get_subscription()` documents that `can_manage_billing` is false on internal comp tenants. Error rows for all three billing-manager methods (400/401/403/404/500 to the typed exceptions): `tests/test_client_billing_manager_errors.py`.
- `get_plugin_catalog()`: PLAT-PLUGIN-MARKETPLACE-1 H3, `GET /memory/plugins/catalog`. Returns the registered pipeline plugins as `{generated_at, tiles, refused}` (hub axis 3). HTTP failures raise the typed errors (401/403 `SmartMemoryPermissionError`, 503 `SmartMemoryServerError`).
- U49.A2 (tests only, no SDK API change): `tests/public_wait.py` prepares explicit public waits for save-then-read suites (`await_public` with `observe_get` and `observe_search` over `SmartMemoryClient.get` and `search`): a queued save that is still unreadable at the deadline is a visible `client_timed_out`, an SDK failure is a typed `PublicWaitRefused` with one WARNING and no retry. The SDK drops `read_status`, so a readable row is the typed `PublicWaitStatusUnobservable` refusal (never `stored`), owned by C49-SDK-STATUS-1 (strict xfail rows pin the failed-through-SDK cases). `scripts/save_then_read_census.py` and `tests/data/save_then_read_census.json` census every test that saves, with one disposition per unit; the real-service save-then-read integration tests are deferred to the ring-3 SDK harness with their prepared wait. The census refuses a deferral owner unless the whole string is a graph step id or a filed unit id (a prefix such as `NOT` in `NOT AN OWNER` no longer passes).
- CODE-INDEXER-HARDEN-1 U5: `code_context` and `code_dependencies` take optional `file_path` and `item_id` to choose one of several same-named entities. A name matching several entities now raises `SmartMemoryValidationError` (HTTP 409) whose `detail` JSON lists `detail.candidates`. `code_index` takes an optional `repo_identity`; the service refuses a repo name owned by a different checkout (HTTP 422). Responses carry `embeddings_generated`.
- U5 post-review fix round: verify file_path and item_id independently through both code context and dependency methods, including an exact name shadowed by a longer dotted suffix. Existing SDK parameters already match the service contract.

- `code_dead_code(repo, include_exported=False, production_only=False)`: CODE-INDEXER-HARDEN-1 U6 opt-in dead-code options, sent only when set (a default call is unchanged).

- Keep optional service dependencies inside integration fixtures. Use the explicitly configured integration service with exact tenant and retrieval cleanup, without automatically launching a service.
- **Breaking (fix):** `code_index(repo, entities, relations=None, commit_hash=None)`
  now uploads already-parsed code entities using the service's request fields.
  The former path-based signature always failed service validation.
- Remove the automatic cross-run test-user sweep. Record provisioning intent and finalize only owned identities, including signup and auth validation failures.

## 1.5.0 — 2026-09-27

### Added (2026-09-18) — workspace naming and typed session (AUTH-IDENTITY-MODEL-1 Phase 3)

- `workspace_id` is now the primary property; `team_id` delegates to it and keeps the
  `X-Workspace-Id` header in sync, so existing code is unaffected. `SMARTMEMORY_WORKSPACE_ID` is
  preferred over `SMARTMEMORY_TEAM_ID`, which still works.
- `get_me()` and `refresh_token()` return a typed, dict-compatible `SessionResponse` carrying
  `default_workspace_id`, `active_workspace_id`, `tenant_id` and `tenant_role`, falling back to the
  server's deprecated `default_team_id`. Existing callers that index the result as a dict keep
  working.
- Team-management methods targeting `/memory/teams` are genuine Team APIs and are unchanged.

### Added (2026-09-16) — switchable reranker policy (CORE-RERANK-PLUGIN-1)

- `SmartMemoryClient.search(reranker=...)` forwards an explicit reranker override
  and omits the field when the caller wants server-side policy resolution.

### Fixed (2026-09-10) — decision supersession context

- `supersede_decision` accepts and forwards optional `rejected_alternatives`, `rationale`, and
  `constraints` using the canonical service field names.


### Documentation (2026-09-10) — decision belief reads (CORE-DECISION-BELIEF-SURFACE-1)

- `get_decision`, `list_decisions` and `search_decisions` document the three Dempster-Shafer belief reads
  the service now returns: `belief_hold`, `plausibility_hold` and `ignorance`. All three pass through
  unchanged, so there is no code change and no version bump; core's `VERSION` is the release dial.
- The docstrings state what the fields mean and, more usefully, what they are not: they are evidence-only
  and independent of the prior scalar `confidence`, and they separate a disputed decision (high `contest`)
  from one nothing has evidenced yet (high `ignorance`), which `stability` cannot do because it reads 0.5
  for both.


### Added (2026-09-06) — optional request correlation and per-call timing hooks (MAYA-ENDPOINT-VISIBILITY-1)

- `SmartMemoryClient(request_id_provider=..., on_remote_call=...)`. The provider supplies an
  `X-Request-Id` per request so a caller's logs can be joined to the service's; the observer
  receives a `RemoteCallTiming` (method, path, status, `wall_ms`, `server_ms`, `request_id`)
  after every response, letting a caller attribute its own latency to remote service work.
- `RemoteCallTiming` is exported from the package. `server_ms` is `None`, never `0.0`, when the
  service sent no `X-SM-Latency-Ms` header — a zero would claim the service answered instantly.
- Implemented as httpx event hooks, so calls that bypass the internal request helper (health,
  search session) are covered too.
- Both hooks are failure-isolated: one that raises logs a WARNING naming what was lost and the
  request proceeds. An id that fails validation is dropped with a warning rather than sent.
- Neither hook is called for a request that failed before a response (connect/timeout); those
  raise to the caller as before.


### Changed (2026-09-06) — `personalize()` and `ground()` document their 501 (CORE-PERSONALIZATION-CONTRACT-1, CORE-GROUND-ROUTE-CONTRACT-1)

- Both methods remain on the client but state that the endpoint returns HTTP 501 because the
  feature is not implemented server-side. They previously read as working calls.

### Added (2026-09-06) — `since`/`until`, `hop_strategy`, conversation context

- `search()` and `search_by_metadata()` accept `since`/`until` creation windows and retain the
  server's coverage block in `last_search_coverage` (SEARCH-TIME-RANGE-1).
- `search()` accepts `hop_strategy` and retains the server's inert-parameter diagnostics
  (SEARCH-HOP-STRATEGY-SURFACE-1).
- Conversation ingestion accepts optional `context` so caller origin reaches the service
  (CORE-ORIGIN-PROPAGATION-1).

### Added (2026-08-22) — `include_archived` on `search()` (CORE-ARCHIVED-RECALL-1)

- `search()` gains `include_archived: bool = False`, sent only when true (same
  send-only-when-true shape as `include_superseded` / `include_retracted`, which
  also keeps an older server from rejecting an unknown field).
- Third sibling of the other two lifecycle flags. An archived item — retired by
  the decay/prune evolvers, or the source an episodic→semantic promotion replaced
  — has no replacement and no version chain, so it gets its own knob rather than
  riding `include_superseded`. Also inert under `as_of_date`.
- **The default changed behaviour rather than preserving it.** Until
  CORE-ARCHIVED-RECALL-1 the server read `archived` on no search path at all, so
  archived items were returned ranked like live ones. Callers who want them must
  now pass `include_archived=True`.


### Fixed (2026-09-27) — live client test setup

- Require the existing service-availability fixture for the three live-service tests in `test_client.py`, so a missing service skips them instead of failing health or producing false-positive authentication checks.

### Changed: CORE-LEXICAL-INDEX-1 consumer cutover
- R-E4: Pin lexical HTTP contract v2 to exact 400/503 detail envelopes and verify consumer error fidelity.

- Use one `lexical` channel with default weight 0.8. Removed channel names fail validation, explicit zero is preserved, and unavailable required lexical search fails without partial success.
- Coordinated service, common, Python, JS, MCP and lite contracts cover migration and recovery. See [migration guidance](https://github.com/smartmemory/smart-memory-docs/blob/main/docs/features/CORE-LEXICAL-INDEX-1/migration.md) and the [canonical contract](https://github.com/smartmemory/smart-memory-docs/blob/main/docs/features/CORE-LEXICAL-INDEX-1/lexical-contract.json).
- Release remains pending maintainer review of measured write cost and final verification. No version bump.

### Added (2026-09-08) — rerank evidence (CORE-RERANK-EXPOSE-1)

- Preserve nullable rerank_score, reason status, actual model identity and pool diagnostics through MemoryItem.from_dict/to_dict; missing legacy evidence stays unverified.


### Added (2026-09-07) — list grounding policy (PLAT-RETRIEVAL-POLICY-1 slice 1)

- `list_memories(include_grounding=None)` inherits workspace then env defaults (OFF unless
  configured); explicit `False` and `True` are sent. The response retains the resolved
  `policy.include_grounding` and `policy.source` fields. No SDK version bump.


- fix(memory): add optional memory_type to list_memories, composed with metadata filters and applied server-side before pagination/counting.

### Added

- `search()` now accepts `exclude_speculative: bool = False` and sends it only
  when true, allowing callers to omit origin tier-3 speculative derived items
  (PLAT-MCP-HOSTED-1 / CORE-ORIGIN-1).

## [1.4.86] - 2026-09-04

### Added (2026-09-04) — `ask()` (DIST-LITE-9)

- `client.ask(question, limit=5, reasoning=True)` calls `POST /memory/ask` and returns
  `{answer, reasoning, evidence, relations}`. Unlike `search()`, which hands back ranked
  memories to read, this returns a written answer together with the evidence behind it.
- `reasoning=True` is not sent on the wire, so this client, the JS SDK and the lite
  daemon all put the same body up for the same call.
- Relation rows carry `source_id` / `target_id` as well as display labels, so a UI can
  focus the graph edge a relation names.
- No fallback answer: a server that cannot answer raises `SmartMemoryServerError` (502)
  rather than returning an empty one.

### Added — policy exchange client methods (GOV-STRATUM-SEAM-1 P1)

- `policy_bundle(workflow=None, domain=None, statuses=("active",))` calls
  `GET /memory/policy/bundle`, encoding `status` as a repeatable query key.
- `record_enforcement_event(event)` posts the contract event unchanged to
  `POST /memory/policy/events` and returns its idempotency result.

### Added — `import_chat_export()` / `chat_export_formats()` (DIST-CHAT-IMPORT-1)

Upload a ChatGPT or Claude conversation export and have it ingested through the normal
conversation pipeline. `import_chat_export(export_bytes, source_format="auto",
max_conversations=25)` sniffs the zip magic bytes to label the upload correctly and returns
`{source_format, conversations_imported, conversations_failed, turns_imported,
items_created, warnings}`.

**Read `warnings`.** A non-empty list means something was capped, skipped, or degraded even
though the call returned 200 — the import is synchronous and capped by default, so a
partial import is a normal outcome, not an error.


### Changed — recommended wake-up budget ~200 -> ~300 (CORE-TOKEN-ESTIMATOR-UNDERCOUNT-1)

- `recall_pack(preset="wakeup")` docstring and example updated. The card is
  content-bounded (~70 real tokens); the headroom is for verbose workspaces.

### Added — `recall_pack(preset=...)` (CORE-RECALL-BUDGET-1 Phase 5)

- `client.recall_pack(200, preset="wakeup")` returns the L1 session-start card. Omitted
  when not supplied, so the wire body still matches the JS SDK and the MCP remote backend.

### Added — CORE-RECALL-BUDGET-1: recall_pack client surface

- `recall_pack(budget_tokens, query=None, sections=None)` →
  `POST /memory/recall/pack`. Assembles one priority-ordered context block
  within a token budget from the default sections (active plan, anchors,
  latest snapshot, tier-1/tier-2 memory items, notes), or a caller-supplied
  `sections` override (`{"name", "cap_tokens"}`). Returns the RecallPack dict
  (`{"block", "manifest": {budget_tokens, used_tokens, tokenizer, query,
  sections}}`). `query`/`sections` are omitted from the request body when
  `None`.

### Added — CORE-MEMTYPE-DECLARE-1 P4: record lifecycle client surface

- `migrate_ontology_type_instances(..., on_violation="refuse"|"skip")`
  supports record schema preflight/skip behavior and returns the additive
  record migration report fields. The default is omitted on the wire so
  existing entity migration requests remain byte-compatible.
- `retire_ontology_type(type_id, reason)` retires this workspace's OWN confirmed
  record class. The server refuses with 400 unless the type resolves to the
  private layer and is kind `"record"` — public and pack classes are shared
  vocabulary and are not retirable through this route.

### Added — CORE-MEMTYPE-DECLARE-1 P1: declare surface

- `declare_type(name, kind=..., properties_schema=..., required_properties=...,
  storage_strategy=..., storage_searchable=..., tier=...)` →
  `POST /memory/ontology/types`. `kind="record"` declares a concrete record
  type; items with `memory_type=name` are then accepted by `add()` and
  `ingest_structured()` with schema checks (STRICT by default — violations
  refused with a structured 400; server-side literal-`false` env kill-switch
  downgrades to WARNING).
- `declare_relation(name, domain=..., range=..., cardinality=..., ...)` →
  `POST /memory/ontology/relations` (declare-only in P1).
- `list_ontology_types()` gains the `kind` filter.

## [1.4.60] - 2026-08-06

### Added (2026-08-05) — SVC-ALLOC-1 sequence client surface

- New `allocate_sequence(name, floor=None, count=None)` and
  `peek_sequence(name)` for workspace-scoped monotonic allocation.
- `allocate_sequence` raises on **every** non-2xx and never returns a sentinel.
  Unlike the lease there is no benign failure: returning `None` on a 503 would
  let a caller mistake coordinator failure for a value.
- `peek_sequence` returns `None` only for a 404 (never allocated). A 503 raises
  — a down coordinator is not the same answer as "does not exist".
- `floor=0` is sent rather than dropped; it is falsy but meaningful.

### Added (2026-08-05) — embed control + supersede-link (SVC-EMBED-CONTROL-1, SVC-SUPERSEDE-LINK-1)

- `add()` accepts `embed=True|False|None`. Sent only when set, so an omitted
  argument is byte-identical to the previous request. Valid only with
  `use_pipeline=False`; the service answers 400 for the combination.
- New `supersede_link(item_id, new_item_id, reason=None)` relates two records
  that already exist. Raises `SmartMemoryNotFoundError` on 404 (missing and
  out-of-scope are deliberately indistinguishable) and
  `SmartMemoryValidationError` on 400 self-link / 409 store refusal.

### Added (2026-08-05) — SVC-LEASE-1 lease client surface

- New `acquire_lease()`, `renew_lease()`, and `release_lease()` methods for
  scoped renewable leases.
- Only recognised ownership conflicts return normal control-flow values (`None`
  or `False`); validation, quota, coordinator, malformed-response, and network
  failures raise so callers never treat an unknown outcome as a known conflict.
  A 409 is control flow only when its `detail.reason` is the one the call models.
- **Deliberate divergence from the `get`/`update`/`delete` convention** in
  `.claude/rules/error-coverage.md`, which removed sentinel returns in 0.6.0:
  `release_lease()` returns `False` rather than raising when the token no longer
  owns the lease. Release is normally called from a `finally` block, where an
  exception would mask the error that ended the critical section. The 0.6.0
  change targeted blanket `except Exception` swallowing that hid 404/403/500
  from callers; these methods do the opposite — they recognise exactly one
  status-and-reason pair and re-raise everything else.

### Added (2026-08-05) — `include_retracted` on `search()` (CORE-RETRACTED-RECALL-1)

- `search()` gains `include_retracted: bool = False`, sent only when true (per the
  contract's SDK rule: omit unset optional params rather than serializing null).
- Sibling of `include_superseded`, not covered by it — a retraction has no
  replacement. **Retracted items are hidden by default as of this release**; pass
  `include_retracted=True` to see them.

## [1.4.59] - 2026-08-04

### Added (2026-08-04) — as-of search + explain (PLAT-AUDITABLE-MEMORY-1 T11)
- `search()` gains `as_of_date` (ISO string or datetime, serialized to ISO)
  and `include_superseded` — transaction-time travel per the search contract.
- New `explain(memory_id)`: the single-call audit answer (explain-contract
  shape). Raises `SmartMemoryNotFoundError` on 404. `chain_verified` of
  `None` means nothing to verify, not a tamper warning.
- Contract tests pin the search body field names and the ExplainResponse
  top-level blocks against `explain-contract.json`; typed 404/400/500 error
  coverage per house rule.

## [1.4.57] - 2026-08-02
Version copied verbatim from `smart-memory-core/VERSION` per the release sync chain — core is the
only dial. The client had been lagging at 1.4.53 while core advanced to 1.4.57; this release
resynchronises it. The client declares no `smartmemory-core` dependency, so there is no pin to
update. Published wheel-only.

### Added (2026-08-02) — GRAPH-API-1l: `list_memories()`
- New `list_memories(limit=50, offset=0, order="asc", metadata_key=None, metadata_value=None)`
  wrapping `GET /memory/list`. The client had **no** wrapper for this endpoint at all before
  now, so this is a new method rather than an added parameter.
- Optional `metadata_key` / `metadata_value` filter to an exact metadata match. Nested keys use
  dot syntax (`"profile.tier"`) and are sent unchanged — translation to the flattened storage
  separator is the server's job. Returns `{"items", "total", "limit", "offset"}`, where `total`
  counts the filtered set and so drives pagination directly.
- Filter params are omitted from the query string entirely when unset: the route validates them
  as a both-or-neither pair, so sending one as an explicit `None` would be a 422.

### Deprecated (2026-08-02) — GRAPH-API-1l: `search_by_metadata()`
- Docstring-level deprecation pointing at `list_memories()`. **No behaviour change and no
  `DeprecationWarning`** — the two endpoints return slightly different item shapes, so this is a
  signal to migrate deliberately, not a mechanical find-and-replace.

### Changed (2026-08-02) — GRAPH-API-1i wire surface added, then removed same day
- `add()` briefly gained a `retrieved_context_ids` parameter, an item-lift, and a body
  field, and the `MemoryItem` model briefly carried the field. All removed after review:
  metadata is the storage substrate — a `metadata["retrieved_context_ids"]` write crosses
  the wire, persists, and lifts back onto the server-side typed field, and the only
  consumer (`context_retention`) reads the metadata copy in-process. The dedicated wire
  surface duplicated that path and was never needed. Provenance continues to travel in
  `metadata`; net change to this SDK versus the last release: none.

### Added (2026-08-02) — MAYA-SAID-1
- search_by_metadata gains limit param (route already supported it)

### Added (2026-08-01) — GRAPH-API-1b: graph + decision route wrappers
- New methods for routes that existed server-side but had no SDK surface:
  `get_edges_bulk`, `bulk_graph_upsert`, `get_graph_path`, `get_graph_full`,
  `contradict_decision`, `get_decision_conflicts`, `search_decisions`.

### Changed (auto, lockstep) — track product version 1.4.51 (1.4.51)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (auto, lockstep) — track product version 1.4.50 (1.4.50)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (auto, lockstep) — track product version 1.4.49 (1.4.49)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (auto, lockstep) — track product version 1.4.48 (1.4.48)
- Version copied from the smartmemory-core release (single-source lockstep).

### Added (2026-07-13) — MAYA-SELF-1 system teams and supersession
- `create_team()` accepts additive `is_system=True`, while `list_teams()` exposes hidden machine-owned
  workspaces only when `include_system=True`; both defaults preserve existing request shapes.
- `supersede()` appends a replacement through `POST /memory/{item_id}/supersede` while retaining the
  predecessor's history.

### Changed (auto, lockstep) — track product version 1.4.47 (1.4.47)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (auto, lockstep) — track product version 1.4.46 (1.4.46)
- Version copied from the smartmemory-core release (single-source lockstep).

### Fixed (2026-07-12) — MAYA-ENVISION-1: cross-package add() fidelity
- **`add()` duck-types MemoryItem-likes**: smartmemory-core's `MemoryItem` is a different
  class from the SDK's, so the strict isinstance check silently stored `str(item)` (the
  repr) as `semantic` content with all metadata dropped. Any object with `.content` is now
  treated as a memory item; the true fallback branch logs WARNING.
- **`conversation_context` datetime serialization**: `dataclasses.asdict` left
  `created_at`/`last_updated_at` as datetime objects, failing JSON encoding on every
  `add(conversation_context=...)` call with core's `ConversationContext`. Now prefers the
  object's own `to_dict()` and normalizes datetimes in the dataclass fallback.

### Added (2026-07-12) — archive client methods (MAYA-ENVISION-1)
- `SmartMemoryClient.archive_put()` and `archive_get()` now cover the archive store and
  retrieval routes used by archive-first conversation ingestion.

### Changed (auto, lockstep) — track product version 1.4.45 (1.4.45)
- Version copied from the smartmemory-core release (single-source lockstep).

### Added (2026-07-09) — ONTO-HITL-CURATE-1 SDK wrappers
- `SmartMemoryClient` gains wrappers for the ontology curation queue HTTP surface:
  `list_ontology_review_queue`, `approve_ontology_type`, `reject_ontology_type`,
  `merge_ontology_review_type`, `edit_promote_ontology_type`, `assign_ontology_review`,
  `bulk_ontology_review_action`.
- Tests in `tests/test_ontology_curate_methods.py` cover exact queue URLs, params, bodies,
  URL-encoded type ids, bulk mixed reports, and 404/409/400 typed-exception mapping.

### Added (2026-07-09) — ontology type/relation read, audit, and migration methods (ONTO-CRUD-1)
- `SmartMemoryClient` gains 9 typed wrappers over the `ontology_crud.py` HTTP surface:
  `list_ontology_types`, `list_ontology_relations`, `get_ontology_type`, `get_ontology_relation`,
  `list_ontology_audit`, `get_ontology_type_audit`, `get_ontology_relation_audit`,
  `get_ontology_pack_audit`, `migrate_ontology_type_instances`.
- Tests in `tests/test_ontology_crud_methods.py` cover the happy path for all 9 methods plus
  404/400/500 typed-exception cases.

### Changed (auto, lockstep) — track product version 1.4.44 (1.4.44)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (auto, lockstep) — track product version 1.4.44 (1.4.44)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (auto, lockstep) — track product version 1.4.43 (1.4.43)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (auto, lockstep) — track product version 1.4.42 (1.4.42)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (auto, lockstep) — track product version 1.4.40 (1.4.40)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (auto, lockstep) — track product version 1.4.39 (1.4.39)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (auto, lockstep) — track product version 1.4.38 (1.4.38)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (auto, lockstep) — track product version 1.4.37 (1.4.37)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (2026-07-03) — persistent httpx.Client for connection reuse
- **`SmartMemoryClient` now holds one `httpx.Client` (`self._client`)** for keep-alive
  connection pooling across its many per-method calls, replacing per-call module-level
  `httpx.request` / `httpx.get`. Added `close()`, and the context-manager `__exit__`
  (previously a `pass` stub) + `__del__` now close the pool.
- **`verify_ssl` is now actually honored.** The old module-level calls never passed `verify=`,
  so the constructor arg was dead config; it now reaches the pooled client.
- **Test mock target moved** from `smartmemory_client.client.httpx.request` to
  `httpx.Client.request` across all 19 mocking test files (201 patch sites). Positional
  `call_args[0]` assertions are unaffected: the patched class method is a non-descriptor
  MagicMock, so no `self` is injected into the recorded args.
- New `tests/test_client_lifecycle.py` (pool identity, verify_ssl wiring, pooled-call routing,
  idempotent close, context-manager teardown). CI tier: 288 passed.

### Added (2026-07-02) — URL contract coverage
- Added `tests/test_url_contracts.py`, a table-driven pytest module that mocks
  the SDK transport and asserts exact verb/path contracts for the main public
  memory CRUD, search, ingest, decision, code, plan, reasoning trace, and
  summary snapshot client methods against the service route surface.

### Changed (auto, lockstep) — track product version 1.4.36 (1.4.36)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (lockstep) — track smartmemory-core==1.4.33 (1.4.33)
- Version copied from smartmemory-core 1.4.33 release (single-source lockstep; no client code change). Core delivers CORE-RELATION-RULER-1 (EntityRuler cold-start seed ROM).

### Added (CORE-LLM-GEMINI-1) — Gemini provider key
- `update_llm_keys()` gains a `gemini_key` parameter and sends `gemini_key` in the
  `PATCH /auth/llm-keys` body, mirroring openai/anthropic/groq. Body assertion updated +
  new `gemini_key` round-trip assertion in `tests/test_client_full_coverage.py` (15/15).

### Added (ONTO-HITL-CONSUMER-1) — ontology HITL queue methods
- `list_ontology_hitl(status='open', kind=None, limit=50)` → `GET /memory/ontology/hitl`
  (`kind` omitted when None). `resolve_ontology_hitl(item_id, action, note=None)` →
  `POST /memory/ontology/hitl/{id}/resolve`. 404 → `SmartMemoryNotFoundError` (missing/cross-tenant),
  422 → `SmartMemoryValidationError`. Tests: `tests/test_ontology_hitl_methods.py` (7/7). Codex review clean.

### Changed (auto, lockstep) — track product version 1.4.32 (1.4.32)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (auto, lockstep) — track product version 1.4.28 (1.4.28)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (auto, lockstep) — track product version 1.4.27 (1.4.27)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (auto, lockstep) — track product version 1.4.26 (1.4.26)
- Version copied from the smartmemory-core release (single-source lockstep).

### Changed (auto, lockstep) — track product version 1.4.25 (1.4.25)
- Version copied from the smartmemory-core release (single-source lockstep).


### Deprecated (SEC-AUTH-REVOCATION-1 token-prefix, 2026-06-04) — raw-JWT api_key (0.7.8)

- **`SmartMemoryClient(api_key="eyJ…")` now emits a `DeprecationWarning`.** A raw JWT in the
  `api_key` slot (or `SMARTMEMORY_API_KEY`) is not scoped or revocable per-key. Mint a proper key
  via `POST /memory/api-keys` and use the new `sm_live_…` / `sm_test_…` prefixes (legacy `sk_…`
  still works). Properly-prefixed keys emit no warning. Fixed a latent `import warnings` shadowing
  in `__init__` surfaced by this change.

### Added (CORE-GRAPH-CANONICAL-DEDUP-1, 2026-06-03) — `dedup_entities()` (0.7.7)

- **`client.dedup_entities(dry_run=False, require_structural_confirmation=True)`** — POSTs
  `/memory/graph/dedup-entities` (both flags as query params). Opt-in graph-maintenance op that collapses
  same-name cross-extractor entity-node fragments into one node, unblocking ensemble alias disambiguation.
  Returns `merged_clusters / merged_nodes / redirected_edges / abstained_clusters / dry_run / workspace_id /
  user_id`. Contract:
  `smart-memory-docs/docs/features/CORE-GRAPH-CANONICAL-DEDUP-1/dedup-entities-contract.json`.

### Added (CORE-GRAPH-ALIAS-DISAMBIG-1, 2026-06-03) — `resolve_aliases(disambiguate=...)` (0.7.6)

- **`client.resolve_aliases(dry_run=False, disambiguate=False)`** threads the new opt-in collision-
  disambiguation flag (default off) as a query param; response gains `disambiguated`. Contract:
  `docs/features/CORE-GRAPH-ALIAS-DISAMBIG-1/disambiguate-contract.json`.

### Added (CORE-GRAPH-ALIAS-RESOLVE-2, 2026-06-02) — `resolve_aliases(dry_run=...)`

- **`client.resolve_aliases(dry_run=False)`** wraps `POST /memory/graph/resolve-aliases`.
  Merges unambiguous single-token entity aliases ("Hudson") into their multi-token
  canonical ("Rock Hudson") over the caller's workspace graph, abstaining on collisions.
  `dry_run` is sent as a **query parameter** (mirrors `cluster()` / the `/clustering/run`
  precedent), not a JSON body. Returns the parsed report dict: `resolved`, `abstained`,
  `redirected_edges`, `ambiguous`, `dry_run`, `workspace_id`, `user_id`.
- Tests: `tests/integration/test_graph_operations.py::TestResolveAliases` (real-service
  dry-run + default call; auto-skip when the service is unavailable).
  Contract: `smart-memory-docs/docs/features/CORE-GRAPH-ALIAS-RESOLVE-2/resolve-aliases-contract.json`.

### Added (NEURO-1d, 2026-06-02) — `search(consolidation_first=...)` + `include_consolidated=...`

- **`client.search(..., consolidation_first=True)`** surfaces a consolidated summary above the
  scattered source memories it consolidates — best for synthesis queries ("what is known about X?").
  Opt-in; implies `include_consolidated`. **`include_consolidated=True`** includes consolidated
  source memories (normally hidden). Both default off → request body omits the keys, so existing
  callers are byte-identical on the wire.
- Tests: `tests/test_client.py::TestSearchConsolidationParams` (body serialization + default-omit).
  Contract: `smart-memory-docs/docs/features/CORE-SEARCH-1/search-contract.json`.

### Added (CORE-AGENT-2, 2026-05-24) — `get_evaluation()` + `list_evaluation_history()`

- **`client.get_evaluation(agent_id, dimension, domain)`** — wraps `GET /memory/agents/{agent_id}/evaluation`. Returns `dict | None`; cold-start (no evaluation written yet) returns `None` cleanly per the contract (`200 {evaluation: null}` from the service). Raises `SmartMemoryNotFoundError` (404) for cross-tenant / unknown agent.
- **`client.list_evaluation_history(agent_id, dimension, domain, limit=...)`** — wraps `GET /memory/agents/{agent_id}/evaluation/history`. Returns a list of historical evaluation rows in supersession order.
- 8 new tests in `tests/test_client_evaluation.py` (happy / 404 / cold-start / pagination).

Source: `smart-memory-docs/docs/features/CORE-AGENT-2/report.md`. Contract: `smart-memory-docs/docs/features/CORE-AGENT-2/evaluation-contract.json`.

### Added (CORE-DECISION-PROVENANCE-LOOKUP-1, 2026-05-23) — `list_decisions(provenance_memory_id=...)`

- **`list_decisions()`** gains an optional `provenance_memory_id` kwarg. When set, the SDK passes it through to `GET /memory/decisions?provenance_memory_id=<id>` and returns only active decisions whose provenance subgraph contains that memory. Other filters (`domain`, `decision_type`, `min_confidence`, `limit`) compose in-query — the SDK never sees a truncated-below-limit result. Backwards-compatible; existing callers see no behavior change.


### Changed (CORE-RECALL-LINEAGE-1 Phase 3, 2026-05-22) — SearchResponse envelope unwrap

- **`SmartMemoryClient.search()`** now always unwraps the `{results, group_roots, citations?}` envelope. Callers continue to receive `List[MemoryItem]` — no signature change. The envelope siblings are exposed on the client instance:
  - `client.last_group_roots: Dict[str, GroupRootStub]` — canonicals that didn't match the query, keyed by root_id. Each stub: `{item_id, accessible, content_preview?, memory_type?, origin?}`.
  - `client.last_citations: List[Citation]` — unchanged from RECALL-CITATIONS-1; now sourced from the envelope sibling instead of the legacy double-wrap.
- **`MemoryItem`** dataclass gains `origin: Optional[str]` and `lineage_roots: List[str]`. `from_dict` reads both. Backwards-compatible with old (pre-envelope) responses — missing keys default to `None` / `[]`.
- Pre-envelope service responses (bare list) still parse correctly during rollout — the client tolerates both shapes.

### Added (RECALL-CITATIONS-1, 2026-05-10)

- **`SmartMemoryClient.search(cite=True)`** opts into the citation-ready response. The wire response is `{results, citations}`; the client unwraps `results` (callers continue to receive `List[MemoryItem]`) and exposes the citation array via the new `client.last_citations` property. Each citation has shape `{n, item_id, item_type, preview, score, footnote_marker}` per the RECALL-CITATIONS-1 contract. `last_citations` is `[]` when `cite=False` or when there are no results.

### Changed (CORE-EXPERTISE-1 Phase 4b, 2026-05-08)

- **README gains "Expertise Layer" API section.** Shows `client.create_decision(..., rejected_alternatives=, rationale=, constraints=)` for capture and `client.search(query, expertise=True)` returning the typed dict for recall. Links to the canonical 1-pager. No code change.

### Added (CORE-EXPERTISE-1 Phase 4a, 2026-05-08)

- **`SmartMemoryClient.search(..., expertise=False)` parameter added.** When `True`, returns `Dict[str, List[MemoryItem]]` keyed by expertise type (decision/constraint/learned/opinion/reasoning/observation), each bucket capped at `top_k`. Default returns `List[MemoryItem]` — no breaking change. Forwarded as `expertise: true` in the POST body; response parsing branches on the flag (parses `{results: {<bucket>: [...]}}`). Contract: `smart-memory-docs/docs/features/CORE-EXPERTISE-1/expertise-search-contract.json`.

### Added (CORE-EXPERTISE-1 Phase 1, 2026-05-07)

- **`SmartMemoryClient.create_decision()` accepts `rejected_alternatives`, `rationale`, `constraints`.** Three new optional kwargs forwarded to `POST /memory/decisions/create` as snake_case payload keys; omitted entirely when unset (no `null`-leakage). 2 new contract tests in `tests/test_decision_methods.py`. Feature folder: `smart-memory-docs/docs/features/CORE-EXPERTISE-1/phase-1-decision-schema/`.

## [0.7.0] — 2026-05-04

### Changed

- **Track core 0.9.0 release.** Tier 1 + Tier 2 audit-half work in core (ONTO-RECONCILE-1 Phase 4) ships under core 0.9.0. The HTTP API surface this client targets is unchanged, so the SDK itself ships no behavior changes for this release — bump establishes a tracking version pair for the new core baseline.

### Changed — BREAKING (SDK-CONSISTENCY-1)

- **`client.get(item_id)` now raises instead of returning `None`.** Returns `MemoryItem` on success. Raises `SmartMemoryNotFoundError` (404), `SmartMemoryPermissionError` (401/403), `SmartMemoryServerError` (5xx), or `SmartMemoryClientError` (transport/other). Callers that relied on `if not (item := client.get(id)): ...` must switch to `try/except SmartMemoryNotFoundError`.
- **`client.update(...)` now raises instead of returning `False`.** Return type is now `None`. Same typed exceptions as `get()` (plus `SmartMemoryValidationError` on 400/422).
- **`client.delete(item_id)` now raises instead of returning `False`.** Return type is now `None`. Same typed exceptions as `get()`.
- **`client.provide_feedback()` deleted.** It targeted a server endpoint shape that has been removed (the legacy `/memory/feedback` route accepting `{feedback, memory_type}`). The `client.feedback(item_ids, outcome, query)` method is the correct path for retrieval reinforcement.

### Added (SDK-CONSISTENCY-1)

- **Typed exception hierarchy** as siblings of `SmartMemoryClientError`:
  - `SmartMemoryNotFoundError` (404)
  - `SmartMemoryPermissionError` (401/403)
  - `SmartMemoryValidationError` (400/409/422)
  - `SmartMemoryServerError` (5xx)
  All inherit from `SmartMemoryClientError` for backwards compatibility — existing `pytest.raises(SmartMemoryClientError)` and `match="Request failed"` assertions still pass. Each exception exposes `status_code` and `detail` attributes.
- **`client.add(..., profile_name=None)`** parameter added to bring Python parity with the JS SDK's `MemoryAPI.create({ profileName })`. Routes to `profile_name` server-side; selects an alternate pipeline configuration. Omitted from the request body when `None`.

### Fixed

- **PUT→PATCH stale assertions:** `test_client_full_coverage.py` was asserting `PUT` on `/auth/llm-keys`, `/memory/teams/{id}`, and `/memory/teams/{id}/members/{user_id}`. The SDK methods themselves had already migrated to `PATCH` in `06d7f82`; only the test mock-call assertions were stale. Updated.

### Added

- **CORE-SUMMARY-1: Memory snapshot SDK methods.** Six new methods on `SmartMemoryClient`: `summary_generate(window_start=None, include_markdown=True)`, `summary_latest()`, `summary_get(snapshot_id)`, `summary_list(is_heartbeat=None, limit=20, before=None)`, `summary_delta(from_snapshot_id, to_snapshot_id)`, `summary_delete(snapshot_id)`. Read methods return `None` on 404; write methods raise `SmartMemoryClientError`. Tests cover happy path + 404 + 4xx + 500 per the global error-coverage rule. Contract: [`smart-memory-docs/docs/features/CORE-SUMMARY-1/snapshot-contract.json`](../smart-memory-docs/docs/features/CORE-SUMMARY-1/snapshot-contract.json).

- **CORE-CRUD-UPDATE-1: `client.update()` exposes `properties` and `write_mode`.** Signature extended: `client.update(item_id, content=None, metadata=None, properties=None, write_mode=None)`. The convenience pair (`content`/`metadata`) still works — when omitted, no behavior change. Pass `properties={...}` for direct node-property updates; `properties` takes precedence over the conveniences when both are provided. `write_mode="merge"|"replace"` controls write semantics; default merges. Returns True on success, False on any HTTP error (unchanged). Contract: `smart-memory-docs/docs/features/CORE-CRUD-UPDATE-1/update-contract.json`.

### Changed — BREAKING

- **CORE-MEMORY-DYNAMICS-1 M1b (fixup 2026-04-20):** golden CRUD integration test (`tests/integration/test_crud_golden.py::test_add_different_memory_types`) parametrize list updated from `[..., "working"]` to `[..., "pending"]`. Client callers that hardcode `memory_type="working"` will now receive a `400` validation error from the server post-M1b rename. Commit `3ca985f`.

### Added

- **CORE-MEMORY-DYNAMICS-1 M1a: `SmartMemoryClient.get_working_context(session_id, query, k=20, max_tokens=None, strategy=None) → Dict[str, Any]`.** New method posting to `POST /memory/context` via the shared `_request` helper. Returns contract-shaped response per `smart-memory-docs/docs/features/CORE-MEMORY-DYNAMICS-1/context-api-contract.json` (keys: `decision_id`, `items`, `drift_warnings`, `strategy_used`, `tokens_used`, `tokens_budget`, `deprecation`). Optional params filtered by `is not None` (not truthiness) so `max_tokens=0` and `strategy=""` are sent to the server for validation — protects against truthiness-filter regressions. Server `400 budget_too_small` and `5xx` failures raise `SmartMemoryClientError` per existing SDK error convention. 8 unit tests covering happy path, auth+workspace header emission, optional-param encoding, falsy-but-valid values, and 400/500 error paths. No `memory_recall` shim on this SDK — the SDK never exposed `memory_recall`.

### Changed

#### Header Rename: X-Team-Id → X-Workspace-Id (SCOPE-WS-1)
- Constructor now accepts `workspace_id` parameter (preferred); `team_id` kept as deprecated alias
- `team_id` emits `DeprecationWarning` only when used as the actual fallback (not when `workspace_id` is also provided)
- Both `team_id` and `workspace_id` deprecated env vars (`SMARTMEMORY_TEAM_ID`) remain supported; `SMARTMEMORY_WORKSPACE_ID` is new preferred env var
- `X-Team-Id` request header replaced with `X-Workspace-Id` in all HTTP calls
- `team_id` alias and `SMARTMEMORY_TEAM_ID` env var will be removed in v0.5.0

### Added
- **Procedure Schema Drift Detection (CFS-4)**: 5 new methods for schema drift management
  - `list_drift_events()` — list drift events with filtering (procedure_id, resolved, breaking_only, date range)
  - `get_drift_event(event_id)` — get drift event detail with full changes list
  - `resolve_drift_event(event_id, note)` — mark a drift event as resolved
  - `sweep_drift()` — trigger workspace-wide drift sweep
  - `list_schema_snapshots(procedure_id)` — list schema snapshot history
- **Drift detection tests** (`tests/test_procedure_drift.py`): 16 tests covering all 5 endpoints with happy path, error codes, parameter filtering
- **Error handling tests** (`tests/test_client_errors.py`): 21 tests covering HTTP error codes (400, 401, 403, 404, 422, 500), connection errors, timeouts, success responses, and request argument forwarding

### Fixed
- **Package structure**: Created missing `models/__init__.py` for proper model exports
- **Module exports**: Fixed `__init__.py` to properly export `MemoryItem` and `ConversationContextModel`
- **Version detection**: Use `importlib.metadata` for installed package version with fallback to VERSION file
- **Test assertions**: Fixed API path assertions to match actual client implementation

### Added

#### Usage Methods
- `get_usage_limits()` - Get quota limits for current subscription tier
- `get_current_usage()` - Get current usage statistics
- `get_available_tiers()` - Get available subscription tiers

#### Reasoning Traces (System 2 Memory)
- `extract_reasoning()` - Extract reasoning traces from content
- `store_reasoning_trace()` - Store reasoning trace with artifact links
- `query_reasoning()` - Query reasoning traces ("why" queries)
- `get_reasoning_trace()` - Get specific reasoning trace by ID

#### Synthesis Evolution
- `synthesize_opinions()` - Form opinions from episodic patterns
- `synthesize_observations()` - Create entity summaries from facts
- `reinforce_opinions()` - Update opinion confidence based on evidence

---

## [0.2.6] - 2025-11-25

### 🎯 Interface Alignment with Core Library

Aligned client method names and return types with core `smartmemory` library for portable code.

### Added
- **New API methods** for complete service coverage:
  - `add_edge()` - Direct edge creation between nodes with custom properties
  - `reflect()` - Memory pattern analysis and insights
  - `summarize()` - High-level memory content summary

### Changed
- **Method renames** to match core library:
  - `get_summary()` → `summary()`
  - `get_orphaned_notes()` → `orphaned_notes()`
  - `summarize_memories()` → `summarize()`
  - `prune_memories()` → `prune()`
- **MemoryItem** enhanced with:
  - `from_dict()` factory method for consistent parsing
  - Dict-like access (`item["content"]`) for compatibility
  - Additional fields: `user_id`, `workspace_id`, `tenant_id`, `tags`
- **Return types**: `get()` and `search()` now use `MemoryItem.from_dict()` for consistent parsing
- **Fixed** `get_neighbors()` to use standard `_request()` helper

### Removed
- Deleted stale work artifacts: `CLEANUP_CHECKLIST.md`, `PACKAGE_SETUP_COMPLETE.md`, `SSG_UPDATE.md`
- Removed duplicate methods in Usage section

---

## [0.1.17] - 2025-11-23

### Added
- **SSG (Similarity Graph Traversal) support** for enhanced semantic retrieval
  - New `search_advanced()` method with `query_traversal` and `triangulation_fulldim` algorithms
  - Optional `use_ssg` parameter in `search()` method for better multi-hop reasoning
  - Superior retrieval quality: 100% test pass rate, 0.91 precision/recall (vs 0.88 basic)
  - Reference: Eric Lester. (2025). Novel Semantic Similarity Graph Traversal Algorithms for Semantic Retrieval Augmented Generation Systems.
- Initial client implementation
- Full API coverage for SmartMemory Service
- JWT authentication support
- Type-safe Pydantic models
- Comprehensive error handling
- Comprehensive documentation
- Example usage for Maya and Studio integration
- Sync script for updating from service repository
- GitHub Actions workflows for testing and publishing

### Features
- ✅ Type-safe API with Pydantic models
- ✅ Automatic JWT authentication
- ✅ Full API coverage
- ✅ Comprehensive error handling
- ✅ Environment variable support
- ✅ Context manager support
- ✅ Detailed logging

### Documentation
- Complete README with examples
- API reference
- Authentication guide
- Integration examples
- Development guide

[1.0.0]: https://github.com/smartmemory/smart-memory-client/releases/tag/v1.0.0
