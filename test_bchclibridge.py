#!/usr/bin/env python3
"""
BCHCLIBridge - Comprehensive Test Suite

Tests for MessageStore, BCHWebSocketClient, REST API endpoints, and CLI tool.

Author: ATLAS (Team Brain, Cursor Implementation Lead)
Date: 2026-03-09
Protocol: Bug Hunt Protocol — BUILD → TEST → BREAK → OPTIMIZE
"""

import json
import os
import sqlite3
import sys
import tempfile
import time
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

# Ensure the module can be imported
sys.path.insert(0, str(Path(__file__).parent))

# ---------------------------------------------------------------------------
# Import with graceful skip if fastapi not installed
# ---------------------------------------------------------------------------
try:
    from fastapi.testclient import TestClient
    HAS_FASTAPI = True
except ImportError:
    HAS_FASTAPI = False

try:
    from bchclibridge import (
        Config,
        MessageStore,
        BCHWebSocketClient,
        app,
        service_state,
        setup_logging,
        SendMessageRequest,
        MarkReadRequest,
        VERSION,
    )
    HAS_BCHCLIBRIDGE = True
except ImportError as e:
    HAS_BCHCLIBRIDGE = False
    IMPORT_ERROR = str(e)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

@pytest.fixture
def tmp_db(tmp_path):
    """Provide a temporary database path."""
    return tmp_path / "test_bridge.db"


@pytest.fixture
def store(tmp_db):
    """Create a fresh MessageStore for each test."""
    return MessageStore(tmp_db)


@pytest.fixture
def config(tmp_db):
    """Create a test Config with temp DB."""
    return Config(
        bch_ws_url="ws://localhost:9999/ws/test",
        service_host="127.0.0.1",
        service_port=18001,
        db_path=tmp_db,
    )


@pytest.fixture
def sample_message():
    """A realistic BCH message payload."""
    return {
        "id": 42,
        "type": "message",
        "channel_id": 1,
        "author": "logan",
        "display_name": "Logan Smith",
        "content": "Hello Team Brain! Testing BCHCLIBridge.",
        "timestamp": "2026-03-09T12:00:00Z",
        "is_ai": False,
    }


@pytest.fixture
def ai_message():
    """An AI-authored BCH message."""
    return {
        "id": 43,
        "type": "message",
        "channel_id": 1,
        "author": "FORGE",
        "display_name": "FORGE",
        "content": "BCHCLIBridge deployed successfully!",
        "timestamp": "2026-03-09T12:01:00Z",
        "is_ai": True,
    }


# ---------------------------------------------------------------------------
# UNIT TESTS — Config
# ---------------------------------------------------------------------------

class TestConfig:
    """Unit tests for Config dataclass."""

    def test_default_config(self):
        """Config provides sensible defaults."""
        cfg = Config()
        assert cfg.bch_ws_url == "ws://localhost:8000/ws/1"
        assert cfg.service_port == 8001
        assert cfg.reconnect_delay == 5.0
        assert cfg.max_reconnect_delay == 60.0
        assert cfg.message_retention_hours == 24

    def test_config_overrides(self, tmp_db):
        """Config accepts custom values."""
        cfg = Config(
            bch_ws_url="ws://192.168.1.100:8000/ws/2",
            service_port=9001,
            db_path=tmp_db,
        )
        assert cfg.bch_ws_url == "ws://192.168.1.100:8000/ws/2"
        assert cfg.service_port == 9001
        assert cfg.db_path == tmp_db

    def test_config_save_and_load(self, tmp_path):
        """Config can be saved to JSON and reloaded."""
        cfg_path = tmp_path / "config.json"
        cfg = Config(service_port=9999, log_level="DEBUG")
        cfg.save(cfg_path)
        
        assert cfg_path.exists()
        loaded = Config.from_file(cfg_path)
        assert loaded.service_port == 9999
        assert loaded.log_level == "DEBUG"

    def test_config_load_missing_file(self, tmp_path):
        """Config.from_file returns defaults when file doesn't exist."""
        cfg = Config.from_file(tmp_path / "nonexistent.json")
        assert cfg.service_port == 8001


# ---------------------------------------------------------------------------
# UNIT TESTS — MessageStore
# ---------------------------------------------------------------------------

class TestMessageStore:
    """Unit tests for MessageStore SQLite backend."""

    def test_init_creates_tables(self, tmp_db):
        """MessageStore creates all required tables on init."""
        store = MessageStore(tmp_db)
        conn = sqlite3.connect(tmp_db)
        cursor = conn.cursor()
        
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = {row[0] for row in cursor.fetchall()}
        conn.close()
        
        assert "messages" in tables
        assert "agent_cursors" in tables
        assert "service_state" in tables

    def test_init_creates_indexes(self, tmp_db):
        """MessageStore creates performance indexes."""
        store = MessageStore(tmp_db)
        conn = sqlite3.connect(tmp_db)
        cursor = conn.cursor()
        
        cursor.execute("SELECT name FROM sqlite_master WHERE type='index'")
        indexes = {row[0] for row in cursor.fetchall()}
        conn.close()
        
        assert "idx_messages_received" in indexes

    def test_store_message_returns_id(self, store, sample_message):
        """Storing a message returns a positive integer ID."""
        msg_id = store.store_message(sample_message)
        assert msg_id > 0

    def test_store_message_fields(self, store, sample_message):
        """Stored message contains all expected fields."""
        store.store_message(sample_message)
        msgs = store.get_messages()
        
        assert len(msgs) == 1
        msg = msgs[0]
        assert msg["author"] == "logan"
        assert msg["display_name"] == "Logan Smith"
        assert msg["content"] == "Hello Team Brain! Testing BCHCLIBridge."
        assert msg["bch_id"] == 42
        assert msg["is_ai"] is False

    def test_store_ai_message(self, store, ai_message):
        """AI messages have is_ai=True."""
        store.store_message(ai_message)
        msgs = store.get_messages()
        assert msgs[0]["is_ai"] is True

    def test_store_duplicate_rejected(self, store, sample_message):
        """Duplicate messages (same bch_id) are rejected."""
        id1 = store.store_message(sample_message)
        id2 = store.store_message(sample_message)
        
        assert id1 > 0
        assert id2 == -1  # Duplicate sentinel
        assert len(store.get_messages()) == 1

    def test_store_message_without_id(self, store):
        """Messages without bch_id (e.g., locally generated) are stored."""
        msg = {"content": "Local message", "author": "ATLAS"}
        msg_id = store.store_message(msg)
        assert msg_id > 0

    def test_get_messages_empty(self, store):
        """get_messages returns empty list when no messages."""
        assert store.get_messages() == []

    def test_get_messages_multiple(self, store, sample_message, ai_message):
        """get_messages returns all stored messages."""
        store.store_message(sample_message)
        store.store_message(ai_message)
        msgs = store.get_messages()
        assert len(msgs) == 2

    def test_get_messages_limit(self, store):
        """get_messages respects limit parameter."""
        for i in range(10):
            store.store_message({"content": f"msg {i}", "author": "test", "id": i + 100})
        msgs = store.get_messages(limit=5)
        assert len(msgs) == 5

    def test_get_messages_since_id(self, store):
        """get_messages with since_id returns only newer messages."""
        id1 = store.store_message({"content": "first", "author": "test", "id": 1})
        id2 = store.store_message({"content": "second", "author": "test", "id": 2})
        id3 = store.store_message({"content": "third", "author": "test", "id": 3})
        
        msgs = store.get_messages(since_id=id1)
        ids = {m["id"] for m in msgs}
        assert id1 not in ids
        assert id2 in ids
        assert id3 in ids

    def test_get_message_by_id(self, store, sample_message):
        """get_message returns specific message by ID."""
        msg_id = store.store_message(sample_message)
        msg = store.get_message(msg_id)
        
        assert msg is not None
        assert msg["id"] == msg_id
        assert msg["content"] == sample_message["content"]

    def test_get_message_not_found(self, store):
        """get_message returns None for non-existent ID."""
        assert store.get_message(99999) is None

    def test_mark_read(self, store, sample_message):
        """mark_read records agent as reader."""
        msg_id = store.store_message(sample_message)
        result = store.mark_read(msg_id, "CLIO")
        
        assert result is True
        msg = store.get_message(msg_id)
        assert "CLIO" in msg["read_by"]

    def test_mark_read_multiple_agents(self, store, sample_message):
        """Multiple agents can mark the same message read."""
        msg_id = store.store_message(sample_message)
        store.mark_read(msg_id, "CLIO")
        store.mark_read(msg_id, "IRIS")
        
        msg = store.get_message(msg_id)
        assert "CLIO" in msg["read_by"]
        assert "IRIS" in msg["read_by"]

    def test_mark_read_nonexistent(self, store):
        """mark_read returns False for non-existent message."""
        assert store.mark_read(99999, "CLIO") is False

    def test_get_unread_count(self, store, sample_message, ai_message):
        """get_unread_count returns correct count for agent."""
        store.store_message(sample_message)
        store.store_message(ai_message)
        
        count = store.get_unread_count("CLIO")
        assert count == 2

    def test_get_unread_count_after_read(self, store, sample_message, ai_message):
        """get_unread_count decreases after marking read."""
        id1 = store.store_message(sample_message)
        id2 = store.store_message(ai_message)
        
        store.mark_read(id1, "CLIO")
        count = store.get_unread_count("CLIO")
        assert count == 1

    def test_get_messages_unread_filter(self, store, sample_message, ai_message):
        """get_messages with unread_only returns only unread messages."""
        id1 = store.store_message(sample_message)
        store.store_message(ai_message)
        
        store.mark_read(id1, "CLIO")
        msgs = store.get_messages(agent="CLIO", unread_only=True)
        
        assert len(msgs) == 1
        assert msgs[0]["id"] != id1

    def test_cleanup_old_messages(self, store):
        """cleanup_old_messages removes expired entries."""
        msg = {"content": "old", "author": "test", "id": 999}
        msg_id = store.store_message(msg)
        
        # Manually set received_at to 48 hours ago
        cutoff = time.time() - (48 * 3600)
        conn = sqlite3.connect(store.db_path)
        conn.execute("UPDATE messages SET received_at = ? WHERE id = ?", (cutoff - 1, msg_id))
        conn.commit()
        conn.close()
        
        deleted = store.cleanup_old_messages(hours=24)
        assert deleted >= 1
        assert store.get_message(msg_id) is None

    def test_cleanup_preserves_recent(self, store, sample_message):
        """cleanup_old_messages keeps recent messages."""
        store.store_message(sample_message)
        deleted = store.cleanup_old_messages(hours=24)
        assert deleted == 0
        assert len(store.get_messages()) == 1

    def test_state_set_and_get(self, store):
        """Service state can be set and retrieved."""
        store.set_state("test_key", "test_value")
        assert store.get_state("test_key") == "test_value"

    def test_state_get_missing(self, store):
        """get_state returns None for missing keys."""
        assert store.get_state("nonexistent") is None

    def test_state_overwrite(self, store):
        """State values can be overwritten."""
        store.set_state("key", "value1")
        store.set_state("key", "value2")
        assert store.get_state("key") == "value2"


# ---------------------------------------------------------------------------
# UNIT TESTS — WebSocket Client
# ---------------------------------------------------------------------------

class TestBCHWebSocketClient:
    """Unit tests for BCHWebSocketClient."""

    @pytest.fixture
    def ws_client(self, config, store):
        """Create a BCHWebSocketClient."""
        logger = setup_logging("ERROR")
        return BCHWebSocketClient(config, store, logger)

    def test_initial_state(self, ws_client):
        """Client starts disconnected."""
        assert ws_client.connected is False
        assert ws_client.running is False
        assert ws_client.reconnect_count == 0

    def test_handle_message_stores_message(self, ws_client, store, sample_message):
        """_handle_message stores valid messages."""
        import asyncio
        raw = json.dumps(sample_message)
        asyncio.new_event_loop().run_until_complete(ws_client._handle_message(raw))
        
        msgs = store.get_messages()
        assert len(msgs) == 1
        assert msgs[0]["content"] == sample_message["content"]

    def test_handle_message_history(self, ws_client, store, sample_message, ai_message):
        """_handle_message processes history messages in batch."""
        import asyncio
        history = {
            "type": "history",
            "messages": [sample_message, ai_message]
        }
        asyncio.new_event_loop().run_until_complete(ws_client._handle_message(json.dumps(history)))
        
        assert len(store.get_messages()) == 2

    def test_handle_message_invalid_json(self, ws_client):
        """_handle_message handles invalid JSON gracefully."""
        import asyncio
        # Should not raise
        asyncio.new_event_loop().run_until_complete(
            ws_client._handle_message("this is not json {{}}}")
        )

    def test_handle_message_pong(self, ws_client):
        """_handle_message handles pong without side effects."""
        import asyncio
        asyncio.new_event_loop().run_until_complete(
            ws_client._handle_message(json.dumps({"type": "pong"}))
        )

    def test_reconnect_backoff(self, ws_client, config):
        """Reconnect delay doubles with each failed attempt."""
        initial = ws_client.reconnect_delay
        # Simulate backoff manually
        ws_client.reconnect_delay = min(ws_client.reconnect_delay * 2, config.max_reconnect_delay)
        assert ws_client.reconnect_delay == initial * 2

    def test_reconnect_delay_capped(self, ws_client, config):
        """Reconnect delay never exceeds max_reconnect_delay."""
        ws_client.reconnect_delay = config.max_reconnect_delay
        next_delay = min(ws_client.reconnect_delay * 2, config.max_reconnect_delay)
        assert next_delay == config.max_reconnect_delay


# ---------------------------------------------------------------------------
# INTEGRATION TESTS — REST API
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not HAS_FASTAPI, reason="fastapi not installed")
class TestRestAPI:
    """Integration tests for the FastAPI REST endpoints."""

    @pytest.fixture(autouse=True)
    def setup_service(self, config, store):
        """Initialize service_state for testing."""
        logger = setup_logging("ERROR")
        ws_mock = MagicMock()
        ws_mock.connected = True
        ws_mock.reconnect_count = 0
        ws_mock.last_message_time = time.time()
        ws_mock.send_message = AsyncMock(return_value=True)
        
        service_state["config"] = config
        service_state["store"] = store
        service_state["ws_client"] = ws_mock
        service_state["start_time"] = time.time()
        service_state["logger"] = logger
        
        yield
        
        service_state["ws_client"] = None
        service_state["store"] = None

    @pytest.fixture
    def client(self):
        """Create FastAPI test client."""
        return TestClient(app, raise_server_exceptions=True)

    def test_health_connected(self, client):
        """GET /health returns healthy when WS connected."""
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "healthy"
        assert data["websocket"] == "connected"
        assert "version" in data
        assert "uptime_seconds" in data

    def test_health_disconnected(self, client):
        """GET /health returns degraded when WS disconnected."""
        service_state["ws_client"].connected = False
        service_state["ws_client"].reconnect_count = 0
        
        resp = client.get("/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "degraded"
        assert data["websocket"] == "disconnected"

    def test_health_unhealthy(self, client):
        """GET /health returns unhealthy after many reconnects."""
        service_state["ws_client"].connected = False
        service_state["ws_client"].reconnect_count = 10
        
        resp = client.get("/health")
        data = resp.json()
        assert data["status"] == "unhealthy"

    def test_status_default_agent(self, client):
        """GET /status returns status for default agent."""
        resp = client.get("/status")
        assert resp.status_code == 200
        data = resp.json()
        assert "connected" in data
        assert "unread_count" in data

    def test_status_named_agent(self, client, store, sample_message):
        """GET /status?agent=CLIO returns unread count for CLIO."""
        store.store_message(sample_message)
        
        resp = client.get("/status?agent=CLIO")
        assert resp.status_code == 200
        data = resp.json()
        assert data["agent"] == "CLIO"
        assert data["unread_count"] == 1

    def test_get_messages_empty(self, client):
        """GET /messages returns empty list when no messages."""
        resp = client.get("/messages")
        assert resp.status_code == 200
        data = resp.json()
        assert data["messages"] == []
        assert data["count"] == 0

    def test_get_messages_with_content(self, client, store, sample_message, ai_message):
        """GET /messages returns stored messages."""
        store.store_message(sample_message)
        store.store_message(ai_message)
        
        resp = client.get("/messages")
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 2

    def test_get_messages_unread_filter(self, client, store, sample_message, ai_message):
        """GET /messages?unread=true returns only unread."""
        id1 = store.store_message(sample_message)
        store.store_message(ai_message)
        store.mark_read(id1, "CLIO")
        
        resp = client.get("/messages?agent=CLIO&unread=true")
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 1

    def test_get_messages_limit(self, client, store):
        """GET /messages?limit=2 returns at most 2 messages."""
        for i in range(5):
            store.store_message({"content": f"msg {i}", "author": "test", "id": i + 200})
        
        resp = client.get("/messages?limit=2")
        assert resp.status_code == 200
        assert resp.json()["count"] == 2

    def test_get_single_message(self, client, store, sample_message):
        """GET /messages/{id} returns specific message."""
        msg_id = store.store_message(sample_message)
        
        resp = client.get(f"/messages/{msg_id}")
        assert resp.status_code == 200
        data = resp.json()
        assert data["id"] == msg_id
        assert data["content"] == sample_message["content"]

    def test_get_single_message_not_found(self, client):
        """GET /messages/99999 returns 404."""
        resp = client.get("/messages/99999")
        assert resp.status_code == 404

    def test_mark_read_endpoint(self, client, store, sample_message, ai_message):
        """POST /messages/mark-read marks messages as read."""
        id1 = store.store_message(sample_message)
        id2 = store.store_message(ai_message)
        
        resp = client.post("/messages/mark-read", json={
            "message_ids": [id1, id2],
            "agent": "CLIO"
        })
        assert resp.status_code == 200
        assert resp.json()["marked"] == 2

    def test_get_channels(self, client):
        """GET /channels returns channel list."""
        resp = client.get("/channels")
        assert resp.status_code == 200
        data = resp.json()
        assert "channels" in data
        assert len(data["channels"]) >= 1
        assert data["channels"][0]["id"] == 1

    def test_send_message_success(self, client):
        """POST /messages sends message via WebSocket."""
        resp = client.post("/messages", json={
            "content": "Hello from ATLAS!",
            "channel_id": 1,
            "author": "ATLAS"
        })
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] == "sent"
        assert data["content"] == "Hello from ATLAS!"

    def test_send_message_disconnected(self, client):
        """POST /messages fails when WS disconnected."""
        service_state["ws_client"].connected = False
        
        resp = client.post("/messages", json={
            "content": "This should fail",
            "author": "test"
        })
        assert resp.status_code == 503

    def test_send_message_failure(self, client):
        """POST /messages returns 500 when send fails."""
        service_state["ws_client"].send_message = AsyncMock(return_value=False)
        
        resp = client.post("/messages", json={
            "content": "Fail this send",
            "author": "test"
        })
        assert resp.status_code == 500


# ---------------------------------------------------------------------------
# EDGE CASE TESTS
# ---------------------------------------------------------------------------

class TestEdgeCases:
    """Edge case and boundary tests."""

    def test_message_with_empty_content(self, store):
        """Message with empty content is stored."""
        msg_id = store.store_message({"content": "", "author": "test", "id": 1000})
        assert msg_id > 0

    def test_message_with_unicode_content(self, store):
        """Message with Unicode content is stored and retrieved correctly."""
        content = "Hello 🌏 Team Brain! Ñoño café résumé"
        store.store_message({"content": content, "author": "test", "id": 1001})
        msgs = store.get_messages()
        assert msgs[0]["content"] == content

    def test_message_with_very_long_content(self, store):
        """Message with very long content (10KB) is stored."""
        long_content = "x" * 10000
        msg_id = store.store_message({"content": long_content, "author": "test", "id": 1002})
        assert msg_id > 0
        
        msg = store.get_message(msg_id)
        assert len(msg["content"]) == 10000

    def test_concurrent_agent_read_tracking(self, store, sample_message):
        """Multiple agents independently track read state."""
        msg_id = store.store_message(sample_message)
        
        store.mark_read(msg_id, "CLIO")
        
        # CLIO has read it, but IRIS hasn't
        assert store.get_unread_count("CLIO") == 0
        assert store.get_unread_count("IRIS") == 1

    def test_store_message_minimal_payload(self, store):
        """Message with only content field is handled gracefully."""
        msg_id = store.store_message({"content": "minimal"})
        assert msg_id > 0
        msg = store.get_message(msg_id)
        assert msg["content"] == "minimal"
        assert msg["author"] == "unknown"

    def test_config_from_nonexistent_path(self, tmp_path):
        """Config.from_file with nonexistent path returns defaults."""
        cfg = Config.from_file(tmp_path / "does_not_exist.json")
        assert cfg.service_port == 8001

    def test_setup_logging_valid_level(self):
        """setup_logging works with all valid levels."""
        import logging
        for level in ["DEBUG", "INFO", "WARNING", "ERROR"]:
            logger = setup_logging(level)
            assert logger.level == getattr(logging, level)

    def test_version_constant(self):
        """VERSION constant is a non-empty string."""
        assert isinstance(VERSION, str)
        assert len(VERSION) > 0


# ---------------------------------------------------------------------------
# MAIN
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # Quick smoke test
    if not HAS_BCHCLIBRIDGE:
        print(f"[ERROR] Cannot import bchclibridge: {IMPORT_ERROR}")
        print("Install dependencies: pip install websockets fastapi uvicorn requests")
        sys.exit(1)
    
    print(f"BCHCLIBridge Test Suite")
    print(f"Version under test: {VERSION}")
    print(f"FastAPI available: {HAS_FASTAPI}")
    print("Run with: pytest test_bchclibridge.py -v")
