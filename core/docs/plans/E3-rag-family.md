# E3 — RAG family (declarative memory + per-room cross-store)  *(DESIGN-FIRST)*

## 1. Component
Two memories with different machinery: **declarative/relational room context** (vector-RAG, namespaced
per thread) and the **per-room Celtic-Cross store** (deterministic keyed — `room_id → current cross`).

## 2. Status / certainty
DESIGN-FIRST · cross-store + room-RAG split **C4** (mechanism decided); backing **C1**.

## 3. Language & location
TBD · new location e.g. `src/rag/`. Sits behind Ada (D1). This is **Ada-RAG = what-you-know**
(declarative), distinct from mini-rag D3 (procedural).

## 4. Does / does-not
- **Does:** store/retrieve per-thread relational context (vector-RAG); store/restore each room's live
  Celtic Cross by exact key (**not** vector search).
- **Does-not:** hold procedural tool schemas (D3) or the invariant core (E1).

## 5. Interface contract (proposed)
- **Cross-store:** `get_cross(room_id) -> spread` / `put_cross(room_id, spread)` — **deterministic keyed**,
  never similarity search (similarity could return the *nearest* room's spread → wrong lens).
- **Room-RAG:** `retrieve(thread_ns, query) -> context[]` — namespaced per thread so room A can't bleed into B.
- Both behind Ada (D1); writes carry provenance tags.

## 6. Dependencies & stubs
B3 cross (what's stored) — *stub:* canned spread. D1 provenance — *stub:* allow-all. B2 reshuffle reads/writes the cross.

## 7. Invariants / laws
- **L1 (C4):** live cross per room → **deterministic keyed** store, never vector-RAG.
- **L2 (C4):** room relational context → vector-RAG, **namespaced per thread** (no cross-room bleed).
- **L3 (C4):** all writes carry provenance (D1).

## 8. Build steps
1. Choose backings (keyed KV for cross-store; vector store for room-RAG). 2. Implement both contracts.
3. Wire B2/B3 (cross lifecycle) + the cycle's step-2 enrich (C3).

## 9. Tests
Cross-store exact-key round-trip (and a test that it does NOT do nearest-match); room-RAG namespace isolation.

## 10. Open items
- Backings (C1). Vector store choice (copyleft-first). Provenance tag format (shared with D1/E1/E2).

## Conversation resumption — executable reference

The host resumes a conversation by its platform-qualified server and channel/thread
IDs. In C1 the uid identifies the participant within that room. Two speakers in
one thread share its history. DMs need their own conversation ID. The caller
supplies the authorized scope for each operation. Room membership and the right
to recall or disclose room contents are decisions for the host and D1.

An admitted exchange has a stable delivery ID, speaker, original provenance,
and text. At the same commit the caller can revise named context items
(participant roles, situation, understanding, unfinished business, relational
context, or interpretation of a spread). Each item records who supplied the
reading, whether it is reported or inferred, which exchange supports it, and
which exchange recorded the reading.
A corrected reading replaces the active one. Resolving an item removes it
from the active set. The supporting exchanges remain retrievable by exact ID.
A model's inference carries its own attribution even when its evidence is an
external speaker's words. Only put material intended for conversation memory
in a checkpoint. Private deliberation belongs to the private scratchpad.

On return, read one consistent revision containing the latest exchanges in
order and all active items with their supporting exchanges. A relevant promise
can thus resurface after the original exchange has left the recent window.
Related material from vector retrieval can be added within the same room.
B3 separately restores the spread by exact room key. E2 cross-room relationship
memory, vector selection, host authorization and B3 remain open integrations.

The reference is a Tcl module using SQLite. Source
`core/src/rag/conversation.tcl`, open a database with the Tcl sqlite3 binding
and call `conversation::init db`. Use a two-element scope list (server, room).
`resume db scope ?recentCount?` returns revision zero for a new room.
`record db scope expectedRevision exchange changes` takes an exchange dict
(id, speaker, provenance, text) and a list of item changes. A set change is
`{set kind key reported|inferred attribution sourceId reading}`. A clear
change is `{clear kind key}`. Scope, identity, provenance and changes are
host-supplied after screening. The module is an internal storage contract.
The [Hermes adapter](../../../integrations/hermes/README.md) checkpoints admitted
Discord and webhook text with D1 content screening. The opt-in Discord recall plugin below restores memory on cold turns.

A matching replay returns its original revision, even after later edits.
Conflicting delivery IDs or stale revisions fail before overwriting work.
One SQLite transaction covers the exchange and every change. See
`tclsh core/src/rag/tests/conversation.test` for a restart and correction.

### Restoring a cold Discord turn

The implemented read-side integration targets a Discord gateway turn that Hermes marks
as the first turn of its current conversation history. The room may already
contain earlier E3 exchanges. Use the gateway's task-local route, current
delivery ID and actor to identify the admitted checkpoint. Read only on a match
at the current room revision. A queued newer delivery can change active items,
so a superseded turn omits recall. An unbound or delegated turn also omits it.

Return attributed active items and recent prior exchanges as remembered data.
The current exchange is already present in the prompt. Screen the entire
serialized addition through D1 before returning it on the Hermes user-context
channel. The delivery's original provenance stays with its evidence. Failure
to recover or screen context leaves this optional addition empty.
