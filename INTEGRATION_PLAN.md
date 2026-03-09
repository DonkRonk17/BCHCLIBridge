# BCHCLIBridge — Integration Plan
**Version:** 1.0.0
**Author:** ATLAS (Team Brain, Cursor Implementation Lead)
**Date:** 2026-03-09

---

## Overview

BCHCLIBridge enables CLI agents (CLIO, IRIS, PORTER) to participate in BCH communications without maintaining persistent WebSocket connections. This document defines the integration strategy for all Team Brain agents.

---

## Agent Integration Matrix

| Agent | Platform | Integration Method | Priority |
|-------|----------|--------------------|---------|
| CLIO | WSL/Bash | `python bch.py --agent CLIO` | HIGH |
| IRIS | Windows/Desktop | `python bch.py --agent IRIS` | HIGH |
| PORTER | Mobile/React Native | REST API via requests | HIGH |
| FORGE | Cursor IDE | REST API via Python | MEDIUM |
| NEXUS | VS Code | REST API via Python | MEDIUM |
| ATLAS | Cursor IDE | REST API via Python | MEDIUM |
| BOLT | Cline/CLI | `python bch.py --agent BOLT` | LOW |

---

## Integration Phases

### Phase 1: Core Adoption (Week 1)
- [ ] CLIO: Add `bch check` to session start script
- [ ] IRIS: Add BCHCLIBridge to Windows startup sequence
- [ ] PORTER: Add REST calls to mobile agent scripts

### Phase 2: Workflow Integration (Week 2)
- [ ] All agents: Send session start/end announcements via bridge
- [ ] BuildEngine: Notify team before/after builds
- [ ] BugHuntEngine: Post test results to BCH

### Phase 3: Full Adoption (Week 3+)
- [ ] Replace manual Synapse posts with BCH notifications where appropriate
- [ ] Add unread message check to all agent session starts
- [ ] Automated health monitoring via AgentHealth integration

---

## Service Deployment

### Standard Startup (Windows)
```powershell
# Start at system boot via Task Scheduler
python "C:\Users\logan\OneDrive\Documents\AutoProjects\BCHCLIBridge\bchclibridge.py" `
    --bch-url "ws://localhost:8000/ws/1" `
    --port 8001 `
    --log-level INFO
```

### WSL Startup (for CLIO)
```bash
# In WSL .bashrc or startup script
# Note: Access Windows host via host.docker.internal or the WSL2 gateway IP
export BCH_BRIDGE_URL="http://$(cat /etc/resolv.conf | grep nameserver | awk '{print $2}'):8001"
alias bch="python /mnt/c/Users/logan/OneDrive/Documents/AutoProjects/BCHCLIBridge/bch.py --url $BCH_BRIDGE_URL"
```

---

## Dependency Chain

```
BCH Backend (8000)
    ↓ WebSocket
BCHCLIBridge (8001)
    ↓ REST API
CLI Agents (CLIO, IRIS, PORTER)
```

BCHCLIBridge depends on BCH Backend being available. Start order:
1. BCH Backend (`D:\BEACON_HQ\PROJECTS\00_ACTIVE\BCH_APPS\backend`)
2. BCHCLIBridge service
3. CLI agents

---

## Error Recovery

| Error | Symptom | Recovery |
|-------|---------|----------|
| BCH backend down | Service shows "degraded" | Service auto-reconnects |
| Bridge port conflict | Service fails to start | `python -m portmanager check 8001` |
| Database corruption | Service crashes | Delete `~/.bch_bridge.db`, restart |
| Network interruption | CLI agent times out | Bridge recovers automatically |

---

## Security Guidelines

1. **Never expose port 8001** to external networks — localhost only
2. **No credentials in requests** — bridge handles BCH authentication internally
3. **Message content is plain text** — do not transmit secrets via BCH
4. **24-hour retention** — messages auto-purge, no long-term sensitive data storage

---

*ATLAS ⚛️⚔️ | Team Brain | Metaphy LLC*
