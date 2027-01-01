# SmartMemory Python Client

**Version:** 0.7.0

Official Python client for the [SmartMemory Service](https://github.com/smartmemory/smart-memory-service) API.

[![PyPI version](https://badge.fury.io/py/smartmemory-client.svg)](https://badge.fury.io/py/smartmemory-client)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

## Features

- ✅ **Type-safe API** with Pydantic models
- ✅ **Automatic JWT authentication** with token handling
- ✅ **Full API coverage** (CRUD, ingestion, search, links, temporal, etc.)
- ✅ **Comprehensive error handling**
- ✅ **Clean, manually-maintained code** (no code generation complexity)
- ✅ **Automatic scoping** - tenant/workspace/user derived from JWT token

## Installation

```bash
pip install smartmemory-client
```

### Development Installation

```bash
git clone https://github.com/smartmemory/smart-memory-client.git
cd smart-memory-client
pip install -e ".[dev]"
```

## Memory for agent frameworks

Notes about each user for LangGraph, LangChain agents, LlamaIndex and the Claude Agent SDK, kept apart per person, in SmartMemory Lite on your machine or in the hosted service.

They need a release newer than 2.0.11. With 2.0.11 or older, `pip` installs the client without the extra and only warns.

```bash
pip install "smartmemory-client[langgraph]"      # LangChain agents also need: pip install langchain
pip install "smartmemory-client[llama-index]"
pip install "smartmemory-client[claude-agent]"
```

For Lite add the `lite` extra, or install `smartmemory`, then run `smartmemory-core install-models` once. Lite does not have this package's MIT licence.

```python
from smartmemory_client.integrations import Memories

memories = Memories.lite("./data")          # or Memories.hosted(workspace_for=...)
notes = memories.for_user("alice")
notes.put("home", "I live in Lisbon.")
print(notes.search("Where do I live?")[0].text)
```

A LangChain agent looks a note up only when its model calls `recall`. The tools say when to do that. Say it in your system text too:

```python
from langchain.agents import create_agent
from smartmemory_client.integrations.langgraph import SmartMemoryStore, memory_tools

agent = create_agent(
    model,
    tools=memory_tools(),
    store=SmartMemoryStore(memories, user_label=1),
    system_prompt="What the user told you in earlier conversations is not in this chat. Call recall before you answer anything about the user, and before you say that you do not know something.",
)
```

Hosted memory needs one workspace per person, which your app creates. Forgetting a note does not reach the framework's own chat history. The [framework adapters guide](https://docs.smartmemory.ai/smartmemory/guides/framework-adapters/) has each framework's setup and the limits.

## Quick Start

By default the client talks to the hosted service (`https://api.smartmemory.ai`). If you self-host, pass `base_url="http://your-host:9001"` or set `SMARTMEMORY_CLIENT_HOST` (and optionally `SMARTMEMORY_SERVER_PORT`) and leave `base_url` out.

```python
from smartmemory_client import SmartMemoryClient

# Initialize client with authentication
client = SmartMemoryClient(
    base_url="http://localhost:9001",
    api_key="your_jwt_token"  # Or set SMARTMEMORY_API_KEY env var
)

# Add a memory
item_id = client.add("This is a test memory")
print(f"Added memory: {item_id}")

# Search memories
results = client.search("test", top_k=5)
for memory in results:
    print(f"{memory.item_id}: {memory.content}")

# Ingest with full pipeline
result = client.ingest(
    content="Complex content to process",
    extractor_name="llm",
    context={"source": "user", "timestamp": "2025-11-10"}
)
print(f"Ingested: {result['item_id']}")
```

## Authentication

The client requires a JWT token for authentication. You can provide it in two ways:

### 1. Pass as parameter

```python
client = SmartMemoryClient(
    base_url="http://localhost:9001",
    api_key="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
)
```

### 2. Set environment variable

```bash
export SMARTMEMORY_API_KEY="eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9..."
```

```python
import os
client = SmartMemoryClient(
    base_url="http://localhost:9001",
    api_key=os.getenv("SMARTMEMORY_API_KEY")
)
```

### Getting a JWT Token

SmartMemory uses Clerk for authentication (PLAT-SSO-IDP-1). `/auth/signup` and
`/auth/login` have been removed. Tokens are obtained via the Clerk-hosted login
flow or, for programmatic/service access, via the Clerk session exchange endpoint:

```bash
# Exchange a Clerk session token for a SmartMemory JWT + cookies
curl -X POST "http://localhost:9001/auth/clerk/session" \
  -H "Authorization: Bearer <clerk_session_token>"
# Response sets sm_access_token cookie and returns {"access_token": "eyJ..."}

# Verify / inspect the token
curl "http://localhost:9001/auth/me" \
  -H "Authorization: Bearer <sm_access_token>"
# Response: {"id": "...", "email": "...", "default_team_id": "..."}
```

For local E2E / integration tests, set `SM_E2E_TOKEN` and `SM_E2E_TEAM_ID` env vars
(captured from a real Clerk login or the `sm_access_token` cookie) and the test
fixtures will inject them automatically.

## API Reference

### Expertise Layer

SmartMemory's [expertise layer](https://docs.smartmemory.ai/smartmemory/concepts/expertise-vs-knowledge) — `decision`, `constraint`, `learned`, `opinion`, `reasoning`, `observation` — has dedicated capture and recall surfaces in this SDK.

#### Capture

```python
client.create_decision(
    title="Adopt FalkorDB",
    rejected_alternatives=["Neo4j", "Memgraph"],
    rationale="Smallest ops surface; vector-native; permissive license.",
    constraints=["Must support Cypher subset"],
)
```

#### Recall (partitioned by expertise type)

```python
results = client.search("graph database choice", expertise=True)
# Dict[str, List[MemoryItem]] keyed by:
# decision / constraint / learned / opinion / reasoning / observation
```

Default `client.search(query)` returns `List[MemoryItem]` (flat) — no breaking change. Setting `expertise=True` switches the response shape; the SDK parses it into the typed dict.

### Memory Operations

#### Add Memory

```python
# Simple add
item_id = client.add("Remember this")

# With metadata
item_id = client.add(
    "Important fact",
    metadata={"source": "user", "priority": "high"},
    use_pipeline=True  # Run full extraction pipeline
)

# Fast add (no pipeline)
item_id = client.add("Quick note", use_pipeline=False)
```

#### Search Memories

```python
# Simple search
results = client.search("AI concepts", top_k=10)

# Search with SSG for better multi-hop reasoning
results = client.search("AI concepts", top_k=10, use_ssg=True)

# Search specific memory type
results = client.search("conversation", memory_type="episodic")

# Time travel: search the store as it stood on a date (auditable memory)
results = client.search("AI concepts", as_of_date="2026-06-01T00:00:00Z")
results = client.search("AI concepts", include_superseded=True)

# Explain a memory: origin, version audit, supersession lineage, chain verification
answer = client.explain(item_id)

# Process results
for memory in results:
    print(f"{memory.item_id}: {memory.content}")
    print(f"Score: {memory.score}")
    print(f"Metadata: {memory.metadata}")
```

#### Advanced Search (SSG)

```python
# Best for general queries (query_traversal algorithm)
results = client.search_advanced(
    query="What are neural networks?",
    algorithm="query_traversal",
    max_results=15
)

# Best for high precision (triangulation_fulldim algorithm)
results = client.search_advanced(
    query="Specific technical fact",
    algorithm="triangulation_fulldim",
    max_results=10
)

# Process results
for memory in results:
    print(f"{memory.item_id}: {memory.content}")
```

**SSG Benefits:**
- ✅ Superior multi-hop reasoning across related memories
- ✅ Better contextual retrieval (0.91 precision/recall vs 0.88)
- ✅ Higher faithfulness (facts vs opinions)
- ✅ Improved conversation and knowledge graph traversal

*Based on: Eric Lester. (2025). Novel Semantic Similarity Graph Traversal Algorithms for Semantic Retrieval Augmented Generation Systems.*

#### Get Memory

```python
memory = client.get("item_123")
if memory:
    print(f"Content: {memory.content}")
    print(f"Type: {memory.memory_type}")
    print(f"Metadata: {memory.metadata}")
```

#### Update Memory

```python
# Update content
client.update("item_123", content="Updated content")

# Update metadata
client.update("item_123", metadata={"updated": True})

# Update both
client.update("item_123", content="New content", metadata={"version": 2})

# Remove a field: None, "" and {} all empty it. A field left out stays.
client.update("item_123", metadata={"collection": None})
```

#### Delete Memory

```python
if client.delete("item_123"):
    print("Memory deleted")
```

### Ingestion

```python
# Ingest with full pipeline
# Note: user_id, tenant_id, workspace_id are automatically derived from JWT token
result = client.ingest(
    content="User: Hello\nAssistant: Hi there!",
    extractor_name="llm",
    context={
        "conversation_id": "123",
        "timestamp": "2025-11-10",
        "source": "chat_interface"
    }
)

print(f"Ingested: {result['item_id']}")
print(f"Queued for processing: {result['queued']}")
```

#### How a background save ends

A hosted save can return once the note is stored (`processing_stage` `"stored"`) while the model reader runs in the
background. `client.await_receipt(receipt, target="extracted")` returns the receipt the run ended with. Check
`outcome`, because a terminal receipt is not by itself a completed save:

| `processing_stage` | `outcome` | Meaning |
|---|---|---|
| `extracted` | `completed` | The model reader finished. |
| `failed` | `failed` | The reader failed (`receipt.error.code` `extraction_failed`). The note stays stored and searchable. |
| `deleted` | `no_op` | The note was deleted before the reader wrote. |

While the reader retries, the receipt stays pending with `reason` `"retry_backoff"`.

### Links and Relationships

```python
# Create link between memories
client.link("concept_1", "concept_2", link_type="RELATED")
client.link("cause_id", "effect_id", link_type="CAUSES")

# Get neighbors
neighbors = client.get_neighbors("item_123")
for neighbor in neighbors:
    print(f"{neighbor['id']}: {neighbor['relation']}")
```

### Code Search

```python
# Semantic search over indexed code entities
results = client.code_search("authentication functions", semantic=True)
for entity in results:
    print(f"{entity['name']} ({entity['entity_type']}) — {entity['file_path']}:{entity['line_number']}")
    print(f"  Score: {entity['score']}")

# Filter by entity type and repo
results = client.code_search(
    "payment handler",
    semantic=True,
    entity_type="function",
    repo="my-service"
)

# Non-semantic (Cypher substring match, default)
results = client.code_search("authenticate")
```

### Vector Visibility

Read-only views of the vector index (WEB-VECTOR-SEARCH-TAB-1). Counts and hits are in the caller's scope. Embeddings are preview-only (first 16 floats), never the full vector. The server clamps `top_k` (50 for `vector_query`, 20 for `vector_inspect`) and `limit` (200), so the client sends what you pass.

```python
stats = client.vector_stats()                       # backend, embedder, collections, capabilities, warnings
hits = client.vector_query(text="auth decisions", top_k=5, memory_type="semantic")
hits = client.vector_query(embedding=[...], collection="memory", include_embedding=True)
for hit in hits["hits"]:                            # score in [0, 1], best first
    print(hit["item_id"], hit["score"], hit["snippet"])

detail = client.vector_inspect("item-id", top_k=10)  # item, neighbours (item excluded), space

page = client.vector_missing(limit=50)               # memories with no usable vector
while page["next_cursor"]:                           # total is None when the backend cannot count cheaply
    page = client.vector_missing(limit=50, cursor=page["next_cursor"])
map3d = client.vector_projection(dims=3)            # 2D/3D coordinates + ids, never embeddings
```

Errors: 404 `SmartMemoryNotFoundError` (unknown collection, item not visible, or no vector row), 501 `SmartMemoryUnsupportedError` (the backend lacks the capability, for example `capabilities["missing_list"]` is false), 503 `SmartMemorySubstrateError` (backend substrate error, never an empty page). Both new classes subclass `SmartMemoryServerError`.

### Enrichment

```python
# Enrich a memory
result = client.enrich("item_123", routines=["sentiment", "keywords"])
print(f"Enrichment result: {result}")
```

### Personalization

```python
# Update user preferences
result = client.personalize(
    traits={"learning_style": "visual"},
    preferences={"language": "en", "complexity": "advanced"}
)
```

### Feedback

```python
# Reinforce recalled memory items: bumps retention_score immediately and
# strengthens CO_RETRIEVED edges between items (feeding the Hebbian evolver).
results = client.search("what did we decide about auth?")
result = client.feedback(
    item_ids=[r.item_id for r in results],
    outcome="helpful",  # "helpful" | "misleading" | "neutral"
    query="what did we decide about auth?",
)
# result == {"updated": N, "edges_strengthened": M, "outcome": "helpful"}
```

### Decision effects

Read a standing decision with `client.get_decision_effects(decision_id)`. Preview a draft before choosing how to settle each conflict.

```python
draft = "Use the Frankfurt vendor for all transactional email."
preview = client.preview_decision_effects(draft)
if not preview["conflicts"]:
    result = client.commit_decision_effects(draft, resolutions={})
```

For a draft with conflicts, pass one resolution per conflict ID. Each choice is
`{"choice": "replace"}`, `{"choice": "keep_both_scoped", "scope": "..."}`, or
`{"choice": "cancel"}`. Cancellation applies to the whole commit. If a conflict
is unsettled, the service returns 409 and the SDK raises `SmartMemoryValidationError`.
Budget exhaustion raises `SmartMemoryRateLimitError` (429).

Use `add_decision_depends_on(decision_id, target_id)` on the client to record which
decision the first one depends on. Use `confirm_decision_depends_on` or
`remove_decision_depends_on` with the same IDs to act on a suggestion.
Snapshot dictionaries preserve suggested links, including edge `suggested` and
node `viaSuggested` flags supplied by the service.

### Decision history and sites

```python
history = client.get_decision_history(decision_id, limit=25)
sites = client.get_decision_sites(decision_id, at="2026-10-15T00:00:00Z")
changes = client.list_decision_auto_changes(status="unchecked")
```

A decision detail read includes `display_status` for the screen label. During a
site rollout the label can be `replaced` while `status` is still `active`.
Use the sites table to find the rule in force at a particular site.

History entries are newest first. Each site row identifies the rule in force at
the requested time and the next scheduled rule. An unreadable decision raises
the same `SmartMemoryNotFoundError` as a missing decision.

### Conflict Review Queue and Supersession Policy

```python
# Rules that were replaced or retracted (the default lists the ones in force).
replaced = client.list_decisions(status="superseded")   # "what did we use to charge?"
withdrawn = client.list_decisions(status="retracted")

# Conflicts a model deferred to a person, and proposed replacements, in this workspace.
page = client.list_conflict_reviews(status="open", limit=50)
for review in page["items"]:
    print(review["id"], review["trigger"], review["conflict"]["existing_fact"], "->", review["conflict"]["new_fact"])

# Open one by id: the same row, whether it is still open or already resolved.
review = client.get_conflict_review(review["id"])

# Settle one: keep_a (the stored fact), keep_b (the new one; applies a proposed replacement) or keep_both.
# The server records you (the authenticated caller) as the actor.
# expected_answer_tag refuses the answer (409, your answer is not recorded) when somebody answered since you read the row.
client.settle_conflict_review(
    review["id"], "keep_b", "Checked the signed sheet", expected_answer_tag=review["answer_tag"]
)

# Does a model "replaced" verdict retire the old memory at once, or only propose it for review?
client.get_supersession_policy()            # {"policy": "propose", "source": "default", ...}
client.set_supersession_policy("propose")   # "retire" (or None when it inherits retire) needs a workspace admin
```

### Reasoning Traces (System 2 Memory)

```python
# Extract reasoning from content
result = client.extract_reasoning('''
    Thought: I need to analyze this bug.
    Action: Let me search for the function.
    Observation: Found the issue in line 42.
    Conclusion: The fix is to add a null check.
''')
if result['has_reasoning']:
    print(f"Found {result['step_count']} reasoning steps")

# Store a reasoning trace
result = client.store_reasoning_trace(
    trace={
        "trace_id": "trace_123",
        "steps": [
            {"type": "thought", "content": "Analyzing the problem"},
            {"type": "conclusion", "content": "Found the solution"},
        ],
        "task_context": {"goal": "Fix bug", "domain": "python"},
    },
    artifact_ids=["code_fix_456"]  # Link to resulting artifacts
)

# Query reasoning traces ("why" queries)
result = client.query_reasoning("why did I use async/await?")
for trace in result['traces']:
    print(f"Trace {trace['trace_id']}: {trace['content'][:100]}...")

# Get specific reasoning trace
trace = client.get_reasoning_trace("trace_123")
```

### Synthesis Evolution (Opinions & Observations)

```python
# Form opinions from episodic patterns
result = client.synthesize_opinions()
print(f"Status: {result['status']}")

# Create entity summaries from scattered facts
result = client.synthesize_observations()
print(f"Status: {result['status']}")

# Update opinion confidence based on new evidence
result = client.reinforce_opinions()
print(f"Status: {result['status']}")
```

### Workflows

Workflows, the items placed on them and every move (SM-WORKFLOW-SERVICE-1 routes). A private workflow is visible only to its owner; another member's id answers 404 like an unknown id. History is append-only.

```python
wf = client.workflows_create({"name": "Rina's Posts", "level": "private", "item_kinds": ["post idea"],
                              "stages": [{"label": "Idea", "marker": "open"}, {"label": "Drafting", "marker": "open"}]})
placed = client.placements_create(wf["id"], {"kind": "post idea", "id": "post-why-memory"})
client.placements_append_move(placed["placement"]["id"], to="Drafting", by="<member id>", via="ensemble",
                              idempotency_key="draft-1")       # the same key again adds nothing (replayed=True)
for move in client.placements_history({"kind": "post idea", "id": "post-why-memory"}):
    print(move["at"], move["workflow_name"], move["from"], "->", move["to"], move["by"])
```

Admins open another member's private workflow on purpose with `admin_open="<reason>"` (logged). `workflow_error_code(exc)` reads the contract error code.

### Health Check

```python
# Check service health
health = client.health_check()
print(health)  # {'status': 'healthy'}
```

### Summary Statistics

```python
# Get memory statistics
summary = client.get_summary()
print(f"Total memories: {summary.get('total_count', 0)}")
```

## Usage in Projects

### Maya Integration

```python
# maya/requirements.txt
smartmemory-client>=1.0.0

# maya/maya/api/memory_manager.py
import os
from smartmemory_client import SmartMemoryClient

class MemoryManager:
    def __init__(self, smartmemory_url):
        self.client = SmartMemoryClient(
            base_url=smartmemory_url,
            api_key=os.getenv("SMARTMEMORY_API_KEY")
        )
    
    def ingest_conversation(self, content, metadata):
        # user_id, tenant_id, workspace_id automatically from JWT token
        return self.client.ingest(
            content=content,
            extractor_name="llm",
            context=metadata
        )
    
    def retrieve_relevant_memories(self, query):
        return self.client.search(query=query, top_k=5)
```

### Studio Integration

```python
import os
from smartmemory_client import SmartMemoryClient

client = SmartMemoryClient(
    base_url=os.getenv("SMARTMEMORY_URL"),
    api_key=os.getenv("SMARTMEMORY_API_KEY")
)

# Use client for memory operations
memories = client.search("project requirements", top_k=10)
```

## Error Handling

```python
from smartmemory_client import SmartMemoryClient, SmartMemoryClientError

client = SmartMemoryClient("http://localhost:9001", api_key="token")

try:
    item_id = client.add("Test memory")
except SmartMemoryClientError as e:
    print(f"Error: {e}")
```

## Configuration

### Environment Variables

- `SMARTMEMORY_API_KEY` - JWT token for authentication
- `SMARTMEMORY_URL` - Base URL of the SmartMemory service (optional)

### Client Options

```python
client = SmartMemoryClient(
    base_url="http://localhost:9001",
    api_key="your_jwt_token",
    timeout=30.0,           # Request timeout in seconds
    verify_ssl=True         # Verify SSL certificates
)
```

## Development

### Setup

```bash
git clone https://github.com/smartmemory/smart-memory-client.git
cd smart-memory-client
pip install -e ".[dev]"
```

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=smartmemory_client --cov-report=html

# Run specific test
pytest tests/test_client.py::test_add_memory
```

### Code Quality

```bash
# Format code
black smartmemory_client tests

# Sort imports
isort smartmemory_client tests

# Lint
ruff check smartmemory_client tests

# Type check
mypy smartmemory_client
```

## Versioning

This package follows [Semantic Versioning](https://semver.org/):

- **Major** (1.0.0 → 2.0.0): Breaking changes
- **Minor** (1.0.0 → 1.1.0): New features, backward compatible
- **Patch** (1.0.0 → 1.0.1): Bug fixes

The client version is synced with the SmartMemory Service version.

## Contributing

Contributions are welcome! Please see [CONTRIBUTING.md](CONTRIBUTING.md) for guidelines.

### Reporting Issues

Please report issues on [GitHub Issues](https://github.com/smartmemory/smart-memory-client/issues).

## License

MIT License - see [LICENSE](LICENSE) file for details.

## Links

- **Documentation**: https://docs.smartmemory.dev
- **SmartMemory Service**: https://github.com/smartmemory/smart-memory-service
- **PyPI Package**: https://pypi.org/project/smartmemory-client/
- **Issues**: https://github.com/smartmemory/smart-memory-client/issues

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for version history.

---

**Made with ❤️ by the SmartMemory Team**

## Documentation

Full SmartMemory documentation: https://docs.smartmemory.ai

## Lexical search migration

Search uses `lexical` with default weight 0.8. Replace removed `contains` and `keyword-bm25` channel weights explicitly. A zero weight disables lexical, and omission preserves the existing default/profile behavior. Required lexical unavailability fails the whole search. Service callers receive 400 for query/name validation and 503 for unavailable indexes.

Use `client.search(query, channel_weights={"lexical": 0})`. Validation and server failures remain visible to callers.

Quiesce old writers before first-open indexing. Verify the engine capability pin and use `sm rebuild --lexical` for recovery. [Migration, targets and measured limitations](https://github.com/smartmemory/smart-memory-docs/blob/main/docs/features/CORE-LEXICAL-INDEX-1/migration.md).

### Site-specific rule activation

`SM-SCOPED-VALIDITY-1` supports one amendment with separate site go-live dates.
Business scope selects guidance within your authenticated workspace.

```python
original = client.create_decision(
    "Original CRF guidance",
    scope_go_lives=[{"scope": None, "valid_from": "2026-01-01T00:00:00Z"}],
)
rollout = client.supersede_decision(
    original["decision_id"], "Amended CRF guidance", "Protocol amendment",
    scope_go_lives=[
        {"scope": {"site": "A"}, "valid_from": "2026-02-01T00:00:00Z"},
        {"scope": {"site": "B"}, "valid_from": "2026-02-15T00:00:00Z"},
    ],
)
guidance = client.get_decision(
    original["decision_id"],
    business_scope={"site": "B"}, valid_at="2026-02-08T00:00:00Z",
)  # Original CRF guidance
```

`search`, `get_decision`, `list_decisions`, `search_decisions` and
`get_provenance_chain` accept keyword-only `business_scope` and `valid_at`.
Transaction-time `as_of` on decision reads and `as_of_date` on search remain
independent. An omitted date uses the server's request-start time. An unknown
or omitted site uses sponsor guidance until an exact-site entry has activated.

`supersede`, `supersede_link` and `supersede_decision` accept `scope_go_lives`
or a global `valid_from`. Supplying both is a validation error. Decision creation
also accepts `scope_go_lives`. Entries retain snake_case names. Python datetimes
are serialized in UTC, with naive values interpreted as UTC. Unset options are
omitted. Empty schedules are sent to the service and rejected.

Scheduled replacement receipts contain `status="scheduled"`, `old_item_id`,
`new_item_id`, `scope_go_lives` and `recorded_at`. Legacy replacement receipts
keep their existing shape. Server status and details remain available through
`SmartMemoryValidationError` (400/409), `SmartMemoryPermissionError` (401/403)
and `SmartMemoryServerError` (5xx). Writes are sent once without automatic retries.

### SDK-2.0-RETRY-SAFETY-1

`add()` makes one attempt because the hosted add route does not admit retry keys.
A lost response or a retryable HTTP failure raises `WriteOutcomeUnknown` with
`code=write_outcome_unknown`, `attempts=1`, and the original `idempotency_key`.
The memory may already exist. Check search or list before deliberately saving again.
Reusing the key alone does not deduplicate add. Other save routes retain their retry policy.
