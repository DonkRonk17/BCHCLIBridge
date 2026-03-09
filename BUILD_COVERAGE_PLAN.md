# BCHCLIBridge — Build Coverage Plan
**Phase:** 1 of 9
**Date:** 2026-03-09
**Builder:** ATLAS (Cursor Implementation Lead, Team Brain)
**Tool:** BCHCLIBridge v1.0.0

---

## Existing Solutions Recon

| Solution Found | What It Does | Can It Help? | Decision |
|---------------|-------------|-------------|---------|
| pydantic-settings | .env-based config management | Minor | SKIP — overkill |
| aiofiles | Async file I/O | Tangential | SKIP — stdlib handles it |
| httpx | Async HTTP client | Could improve bch.py | SKIP — requests works fine |
| python-dotenv | .env loading | Tangential | SKIP — not needed |
| websockets (already used) | WebSocket client library | YES | ALREADY INTEGRATED |
| fastapi (already used) | REST API framework | YES | ALREADY INTEGRATED |
| uvicorn (already used) | ASGI server | YES | ALREADY INTEGRATED |

**Verdict:** Core implementation is complete and correct. This Coverage Plan governs completion of all missing documentation, tests, and deployment artifacts.

---

## Project Scope

**Tool:** BCH CLI Bridge  
**Version:** 1.0.0  
**Purpose:** Maintains a persistent WebSocket connection to BCH backend and exposes a local REST API for CLI agents (CLIO, IRIS, PORTER) to send/receive messages without needing a persistent connection themselves.

**Core Problem Solved:**  
CLI agents (CLIO, IRIS, PORTER) are ephemeral — they spawn, execute, and exit. They cannot maintain a persistent WebSocket connection to BCH. BCHCLIBridge solves this by acting as a local sidecar daemon that:
1. Maintains a persistent WebSocket connection to BCH
2. Queues messages in SQLite for CLI agents to retrieve
3. Exposes a REST API that CLI agents can call when active

---

## Components to Complete

| Component | Status | Complexity | Priority |
|-----------|--------|-----------|---------|
| `bchclibridge.py` | ✅ EXISTS | — | — |
| `bch.py` | ✅ EXISTS | — | — |
| `test_bchclibridge.py` | ❌ MISSING | Medium | HIGH |
| `EXAMPLES.md` | ❌ MISSING | Low | HIGH |
| `setup.py` | ❌ MISSING | Low | MEDIUM |
| `BUILD_COVERAGE_PLAN.md` | ✅ THIS FILE | — | — |
| `BUILD_AUDIT.md` | ❌ MISSING | Low | MEDIUM |
| `BUILD_REPORT.md` | ❌ MISSING | Low | MEDIUM |
| `INTEGRATION_PLAN.md` | ❌ MISSING | Low | HIGH |
| `QUICK_START_GUIDES.md` | ❌ MISSING | Low | HIGH |
| `INTEGRATION_EXAMPLES.md` | ❌ MISSING | Low | MEDIUM |
| README.md expansion | ⚠️ PARTIAL (334→400+ lines) | Low | HIGH |
| git init + GitHub push | ❌ MISSING | Low | CRITICAL |

---

## Integration Points

| System | Integration Type | Direction |
|--------|-----------------|-----------|
| BCH Backend (ws://localhost:8000) | WebSocket (long-lived) | Bidirectional |
| CLI Agents (CLIO, IRIS, PORTER) | REST API (request/response) | Agent → Bridge |
| SQLite (~/.bch_bridge.db) | File I/O | Local persistence |
| GitHub (DonkRonk17/BCHCLIBridge) | git push | Deployment |
| SynapseLink | Announcement | Outbound |

---

## Success Criteria

| Criterion | Target | Measurement |
|-----------|--------|-------------|
| Test Coverage | 10+ unit, 5+ integration | pytest count |
| All tests pass | 100% | pytest exit 0 |
| README length | 400+ lines | wc -l |
| EXAMPLES.md | 10+ examples | count |
| Quality Gates | 6/6 PASS | Manual review |
| GitHub push | Success | git status clean |

---

## Risk Assessment

| Risk | Probability | Impact | Mitigation |
|------|------------|--------|-----------|
| WebSocket tests need real BCH connection | HIGH | Medium | Mock WebSocket in tests |
| FastAPI tests need running server | HIGH | Medium | Use TestClient from fastapi.testclient |
| SQLite path conflicts in tests | LOW | Low | Use tmp_path fixture |
| GitHub repo name taken | LOW | Low | Check before push |

---

## Completion Plan (Ordered)

1. ✅ BUILD_COVERAGE_PLAN.md (this file)
2. BUILD_AUDIT.md — review 100+ AutoProjects tools
3. ARCHITECTURE.md — ✅ already exists
4. test_bchclibridge.py — 10+ unit, 5+ integration
5. EXAMPLES.md — 10+ working examples
6. setup.py — package setup
7. README.md — expand to 400+ lines
8. INTEGRATION_PLAN.md — agent adoption matrix
9. QUICK_START_GUIDES.md — per-agent 5-min guides
10. INTEGRATION_EXAMPLES.md — copy-paste patterns
11. BUILD_REPORT.md — ABL/ABIOS metrics
12. git init + commit + GitHub push
13. Synapse announcement
14. Session bookmark

**Quality Requirement:** 99%+ before marking complete.

---

*Built by ATLAS — Quality is not an act, it is a habit! ⚛️⚔️*
*Team Brain | Metaphy LLC | Logan Smith*
