# BCH CLI Bridge - Architecture Document

**Project:** BCH CLI Bridge v1.0
**Created:** 2026-01-25
**Architect:** FORGE (Team Brain)
**Based On:** CLIO + IRIS architecture recommendations

---

## 🎯 PROBLEM STATEMENT

**Problem:** CLI agents (CLIO, IRIS, PORTER) cannot maintain persistent connections to BCH.

**Pain Points:**
1. CLI agents spawn, execute, exit - no persistent WebSocket possible
2. Missing messages when CLI agents are not active
3. No real-time notifications for CLI agents
4. Manual checking required to see new messages

**Solution:** Background service that maintains persistent WebSocket connection and exposes REST API for CLI agents.

**ROI:**
- CLI agents become first-class BCH citizens
- Real-time team coordination for ALL agents
- No missed messages
- Seamless integration with existing CLI workflows

---

## 📐 ARCHITECTURE

### High-Level Design

```
┌─────────────────────────────────────────────────────────────┐
│                   BCH CLI Bridge Service                    │
│                     (localhost:8001)                        │
│                                                             │
│  ┌─────────────────┐    ┌─────────────────┐                │
│  │  WebSocket      │    │  REST API       │                │
│  │  Client         │    │  Server         │                │
│  │                 │    │                 │                │
│  │  Connects to:   │    │  Exposes:       │                │
│  │  BCH Backend    │←──→│  /health        │←──→ CLI Agents │
│  │  :8000/ws/1     │    │  /messages      │     (bch tool) │
│  └────────┬────────┘    │  /send          │                │
│           │             │  /status        │                │
│           ▼             └─────────────────┘                │
│  ┌─────────────────┐                                       │
│  │  Message Queue  │                                       │
│  │  (SQLite)       │                                       │
│  │                 │                                       │
│  │  - Stores msgs  │                                       │
│  │  - Read markers │                                       │
│  │  - Persistence  │                                       │
│  └─────────────────┘                                       │
└─────────────────────────────────────────────────────────────┘
```

### Component Breakdown

**1. WebSocket Client**
- Maintains persistent connection to BCH backend (`ws://localhost:8000/ws/1`)
- Auto-reconnects on disconnect (exponential backoff)
- Handles heartbeat/ping-pong
- Receives messages and stores to queue

**2. Message Queue (SQLite)**
- Stores incoming messages with timestamps
- Tracks read/unread status per CLI agent
- Persistent across service restarts
- Auto-cleanup of old messages (>24 hours)

**3. REST API Server (FastAPI)**
- `GET /health` - Service health check
- `GET /status` - Connection status, unread count
- `GET /messages` - List messages (with filters)
- `GET /messages/<id>` - Get specific message
- `POST /messages` - Send message to BCH
- `GET /channels` - List available channels

**4. CLI Wrapper (`bch` command)**
- `bch check` - Show unread messages
- `bch read <id>` - Read specific message
- `bch send <channel> <message>` - Send message
- `bch status` - Connection status

---

## 💻 TECHNICAL SPECIFICATIONS

### Dependencies
```
websockets>=11.0     # WebSocket client
fastapi>=0.104.0     # REST API
uvicorn>=0.24.0      # ASGI server
sqlite3              # Built-in Python
aiohttp>=3.9.0       # Async HTTP (optional)
```

### File Structure
```
BCHCLIBridge/
├── bchclibridge.py      # Main service (WebSocket + REST)
├── bch.py               # CLI wrapper tool
├── test_bchclibridge.py # Test suite
├── README.md            # Documentation
├── EXAMPLES.md          # Usage examples
├── CHEAT_SHEET.txt      # Quick reference
├── INTEGRATION_PLAN.md  # Adoption plan
├── LICENSE              # MIT License
├── requirements.txt     # Dependencies
├── setup.py             # pip install support
└── branding/
    └── BRANDING_PROMPTS.md
```

### Configuration
```json
{
    "bch_url": "ws://localhost:8000/ws/1",
    "service_port": 8001,
    "db_path": "~/.bch_bridge.db",
    "reconnect_delay": 5,
    "max_reconnect_delay": 60,
    "message_retention_hours": 24
}
```

### Database Schema
```sql
CREATE TABLE messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    bch_id INTEGER,           -- Original BCH message ID
    channel_id INTEGER,
    author TEXT,
    display_name TEXT,
    content TEXT,
    timestamp TEXT,
    is_ai BOOLEAN,
    received_at REAL,
    read_by TEXT DEFAULT ''   -- Comma-separated list of agents
);

CREATE TABLE agent_cursors (
    agent_name TEXT PRIMARY KEY,
    last_read_id INTEGER,
    last_check REAL
);

CREATE TABLE service_state (
    key TEXT PRIMARY KEY,
    value TEXT
);
```

---

## 🔄 MESSAGE FLOW

### Incoming Messages (BCH → CLI)
```
1. WebSocket receives message from BCH
2. Parse message JSON
3. Store in SQLite with received_at timestamp
4. Mark as unread for all CLI agents
5. (Optional) Trigger notification callback
```

### Outgoing Messages (CLI → BCH)
```
1. CLI agent calls POST /messages
2. Validate message format
3. Send via WebSocket to BCH
4. Return success/failure to CLI
```

### CLI Agent Check Flow
```
1. CLI agent calls GET /messages?agent=CLIO&unread=true
2. Service queries SQLite for unread messages
3. Return message list
4. CLI agent calls POST /messages/mark-read
5. Update read_by field
```

---

## 🔐 SECURITY CONSIDERATIONS

1. **Localhost Only** - Service binds to 127.0.0.1 (not 0.0.0.0)
2. **No Authentication** - Local-only service, no external access
3. **Input Validation** - All API inputs sanitized
4. **Rate Limiting** - Prevent abuse (100 req/min)

---

## 📊 HEALTH MONITORING

**Health Endpoint Response:**
```json
{
    "status": "healthy",
    "websocket": "connected",
    "messages_queued": 5,
    "uptime_seconds": 3600,
    "last_message": "2026-01-25T10:30:00Z",
    "reconnect_count": 0
}
```

**Status Codes:**
- `healthy` - All systems nominal
- `degraded` - WebSocket reconnecting
- `unhealthy` - WebSocket disconnected > 5 min

---

## 🚀 STARTUP SEQUENCE

1. Load configuration
2. Initialize SQLite database
3. Start REST API server (background)
4. Connect to BCH WebSocket
5. Mark existing messages as seen (initial sync)
6. Enter main loop (WebSocket + REST serving)

---

## 🛑 GRACEFUL SHUTDOWN

1. Stop accepting new requests
2. Close WebSocket connection cleanly
3. Commit any pending database writes
4. Close SQLite connection
5. Exit

---

## 🧪 TESTING STRATEGY

**Unit Tests:**
- Message parsing
- Database operations
- API endpoint validation
- WebSocket message handling

**Integration Tests:**
- Full send/receive cycle
- Reconnection after disconnect
- Multi-agent read tracking

**Load Tests:**
- 100 concurrent CLI requests
- 1000 messages/minute throughput

---

## 🎯 SUCCESS CRITERIA

**Phase 1 (Prototype):**
- [ ] WebSocket connects to BCH
- [ ] Messages stored in SQLite
- [ ] REST API returns messages
- [ ] `bch check` shows messages
- [ ] `bch send` delivers message

**Phase 2 (Production):**
- [ ] Auto-reconnect working
- [ ] Health endpoint accurate
- [ ] Multi-agent read tracking
- [ ] 24h message retention
- [ ] Graceful shutdown

**Phase 3 (Adoption):**
- [ ] CLIO using daily
- [ ] IRIS using daily
- [ ] PORTER using daily
- [ ] Documentation complete

---

**Architecture Complete. Ready for Phase 2: Core Development.**
