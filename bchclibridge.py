#!/usr/bin/env python3
"""
BCH CLI Bridge v1.0 - Persistent BCH Connection for CLI Agents

Maintains a persistent WebSocket connection to BCH backend and exposes
a REST API for CLI agents (CLIO, IRIS, PORTER) to send/receive messages.

Author: FORGE (Team Brain)
Requested by: CLIO & IRIS
Date: January 25, 2026
Based on: SynapseWatcher daemon pattern + AgentHealth persistence
"""

import asyncio
import json
import logging
import signal
import sqlite3
import sys
import time
from contextlib import asynccontextmanager
from dataclasses import dataclass, asdict
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

# Third-party imports
try:
    import websockets
    from fastapi import FastAPI, HTTPException, Query
    from fastapi.middleware.cors import CORSMiddleware
    from pydantic import BaseModel
    import uvicorn
except ImportError as e:
    print(f"Missing dependency: {e}")
    print("Install with: pip install websockets fastapi uvicorn")
    sys.exit(1)

VERSION = "1.0.0"

# ============== CONFIGURATION ==============

@dataclass
class Config:
    """Service configuration."""
    bch_ws_url: str = "ws://localhost:8000/ws/1"
    service_host: str = "0.0.0.0"  # Bind to all interfaces for WSL compatibility
    service_port: int = 8001
    db_path: Path = Path.home() / ".bch_bridge.db"
    reconnect_delay: float = 5.0
    max_reconnect_delay: float = 60.0
    message_retention_hours: int = 24
    log_level: str = "INFO"

    @classmethod
    def from_file(cls, filepath: Path) -> 'Config':
        """Load config from JSON file."""
        if filepath.exists():
            with open(filepath, 'r') as f:
                data = json.load(f)
            return cls(**data)
        return cls()

    def save(self, filepath: Path):
        """Save config to JSON file."""
        with open(filepath, 'w') as f:
            json.dump(asdict(self), f, indent=2, default=str)


# ============== DATABASE ==============

class MessageStore:
    """SQLite-based message storage."""
    
    def __init__(self, db_path: Path):
        self.db_path = db_path
        self._init_db()
    
    def _init_db(self):
        """Initialize database schema."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                bch_id INTEGER,
                channel_id INTEGER DEFAULT 1,
                author TEXT,
                display_name TEXT,
                content TEXT,
                timestamp TEXT,
                is_ai BOOLEAN DEFAULT 0,
                received_at REAL,
                read_by TEXT DEFAULT ''
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS agent_cursors (
                agent_name TEXT PRIMARY KEY,
                last_read_id INTEGER DEFAULT 0,
                last_check REAL
            )
        ''')
        
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS service_state (
                key TEXT PRIMARY KEY,
                value TEXT
            )
        ''')
        
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_messages_received ON messages(received_at)')
        cursor.execute('CREATE INDEX IF NOT EXISTS idx_messages_bch_id ON messages(bch_id)')
        
        conn.commit()
        conn.close()
    
    def store_message(self, msg: Dict[str, Any]) -> int:
        """Store an incoming message."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        # Check for duplicate (by bch_id)
        if msg.get('id'):
            cursor.execute('SELECT id FROM messages WHERE bch_id = ?', (msg['id'],))
            if cursor.fetchone():
                conn.close()
                return -1  # Duplicate
        
        cursor.execute('''
            INSERT INTO messages (bch_id, channel_id, author, display_name, content, timestamp, is_ai, received_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
        ''', (
            msg.get('id'),
            msg.get('channel_id', 1),
            msg.get('author', 'unknown'),
            msg.get('display_name', msg.get('author', 'Unknown')),
            msg.get('content', ''),
            msg.get('timestamp', datetime.now().isoformat()),
            1 if msg.get('is_ai') else 0,
            time.time()
        ))
        
        msg_id = cursor.lastrowid
        conn.commit()
        conn.close()
        return msg_id
    
    def get_messages(self, since_id: Optional[int] = None, limit: int = 50, 
                     agent: Optional[str] = None, unread_only: bool = False) -> List[Dict]:
        """Get messages with optional filters."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        query = 'SELECT id, bch_id, channel_id, author, display_name, content, timestamp, is_ai, received_at, read_by FROM messages'
        conditions = []
        params = []
        
        if since_id:
            conditions.append('id > ?')
            params.append(since_id)
        
        if unread_only and agent:
            conditions.append('read_by NOT LIKE ?')
            params.append(f'%{agent}%')
        
        if conditions:
            query += ' WHERE ' + ' AND '.join(conditions)
        
        query += ' ORDER BY received_at DESC LIMIT ?'
        params.append(limit)
        
        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()
        
        return [
            {
                'id': row[0],
                'bch_id': row[1],
                'channel_id': row[2],
                'author': row[3],
                'display_name': row[4],
                'content': row[5],
                'timestamp': row[6],
                'is_ai': bool(row[7]),
                'received_at': row[8],
                'read_by': row[9].split(',') if row[9] else []
            }
            for row in rows
        ]
    
    def get_message(self, msg_id: int) -> Optional[Dict]:
        """Get a specific message by ID."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT id, bch_id, channel_id, author, display_name, content, timestamp, is_ai, received_at, read_by
            FROM messages WHERE id = ?
        ''', (msg_id,))
        
        row = cursor.fetchone()
        conn.close()
        
        if row:
            return {
                'id': row[0],
                'bch_id': row[1],
                'channel_id': row[2],
                'author': row[3],
                'display_name': row[4],
                'content': row[5],
                'timestamp': row[6],
                'is_ai': bool(row[7]),
                'received_at': row[8],
                'read_by': row[9].split(',') if row[9] else []
            }
        return None
    
    def mark_read(self, msg_id: int, agent: str) -> bool:
        """Mark a message as read by an agent."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('SELECT read_by FROM messages WHERE id = ?', (msg_id,))
        row = cursor.fetchone()
        
        if not row:
            conn.close()
            return False
        
        read_by = set(row[0].split(',')) if row[0] else set()
        read_by.discard('')
        read_by.add(agent)
        
        cursor.execute('UPDATE messages SET read_by = ? WHERE id = ?', 
                      (','.join(read_by), msg_id))
        
        conn.commit()
        conn.close()
        return True
    
    def get_unread_count(self, agent: str) -> int:
        """Get count of unread messages for an agent."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        
        cursor.execute('SELECT COUNT(*) FROM messages WHERE read_by NOT LIKE ?', 
                      (f'%{agent}%',))
        count = cursor.fetchone()[0]
        conn.close()
        return count
    
    def cleanup_old_messages(self, hours: int = 24):
        """Remove messages older than specified hours."""
        cutoff = time.time() - (hours * 3600)
        
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('DELETE FROM messages WHERE received_at < ?', (cutoff,))
        deleted = cursor.rowcount
        conn.commit()
        conn.close()
        
        return deleted
    
    def get_state(self, key: str) -> Optional[str]:
        """Get service state value."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('SELECT value FROM service_state WHERE key = ?', (key,))
        row = cursor.fetchone()
        conn.close()
        return row[0] if row else None
    
    def set_state(self, key: str, value: str):
        """Set service state value."""
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute('''
            INSERT OR REPLACE INTO service_state (key, value) VALUES (?, ?)
        ''', (key, value))
        conn.commit()
        conn.close()


# ============== WEBSOCKET CLIENT ==============

class BCHWebSocketClient:
    """WebSocket client for BCH backend."""
    
    def __init__(self, config: Config, store: MessageStore, logger: logging.Logger):
        self.config = config
        self.store = store
        self.logger = logger
        self.ws = None
        self.connected = False
        self.reconnect_delay = config.reconnect_delay
        self.reconnect_count = 0
        self.last_message_time = None
        self.running = False
    
    async def connect(self):
        """Connect to BCH WebSocket."""
        try:
            self.logger.info(f"Connecting to {self.config.bch_ws_url}...")
            self.ws = await websockets.connect(
                self.config.bch_ws_url,
                ping_interval=30,
                ping_timeout=10
            )
            self.connected = True
            self.reconnect_delay = self.config.reconnect_delay
            self.logger.info("[OK] Connected to BCH WebSocket")
            return True
        except Exception as e:
            self.logger.error(f"[ERROR] Connection failed: {e}")
            self.connected = False
            return False
    
    async def disconnect(self):
        """Disconnect from BCH WebSocket."""
        if self.ws:
            await self.ws.close()
        self.connected = False
        self.logger.info("Disconnected from BCH WebSocket")
    
    async def send_message(self, content: str, channel_id: int = 1, author: str = "cli_agent") -> bool:
        """Send a message to BCH."""
        if not self.connected or not self.ws:
            self.logger.error("Cannot send: not connected")
            return False
        
        try:
            message = {
                "type": "message",
                "content": content,
                "channel_id": channel_id,
                "author": author
            }
            await self.ws.send(json.dumps(message))
            self.logger.debug(f"Sent message: {content[:50]}...")
            return True
        except Exception as e:
            self.logger.error(f"Send failed: {e}")
            return False
    
    async def receive_loop(self):
        """Main receive loop for incoming messages."""
        while self.running:
            if not self.connected:
                await self._reconnect()
                continue
            
            try:
                message = await asyncio.wait_for(self.ws.recv(), timeout=1.0)
                await self._handle_message(message)
            except asyncio.TimeoutError:
                continue
            except websockets.exceptions.ConnectionClosed:
                self.logger.warning("Connection closed")
                self.connected = False
            except Exception as e:
                self.logger.error(f"Receive error: {e}")
                self.connected = False
    
    async def _handle_message(self, raw_message: str):
        """Handle an incoming WebSocket message."""
        try:
            data = json.loads(raw_message)
            msg_type = data.get('type', 'unknown')
            
            if msg_type == 'message':
                msg_id = self.store.store_message(data)
                if msg_id > 0:
                    self.last_message_time = time.time()
                    self.logger.info(f"📨 New message from {data.get('author', 'unknown')}: {data.get('content', '')[:50]}...")
            
            elif msg_type == 'history':
                messages = data.get('messages', [])
                for msg in messages:
                    self.store.store_message(msg)
                self.logger.info(f"📚 Loaded {len(messages)} history messages")
            
            elif msg_type == 'pong':
                self.logger.debug("Pong received")
            
            else:
                self.logger.debug(f"Unknown message type: {msg_type}")
        
        except json.JSONDecodeError:
            self.logger.warning(f"Invalid JSON: {raw_message[:100]}")
        except Exception as e:
            self.logger.error(f"Message handling error: {e}")
    
    async def _reconnect(self):
        """Attempt to reconnect with exponential backoff."""
        self.reconnect_count += 1
        self.logger.info(f"Reconnection attempt {self.reconnect_count} in {self.reconnect_delay}s...")
        
        await asyncio.sleep(self.reconnect_delay)
        
        if await self.connect():
            self.reconnect_count = 0
        else:
            self.reconnect_delay = min(
                self.reconnect_delay * 2,
                self.config.max_reconnect_delay
            )


# ============== REST API ==============

class SendMessageRequest(BaseModel):
    """Request body for sending a message."""
    content: str
    channel_id: int = 1
    author: str = "cli_agent"


class MarkReadRequest(BaseModel):
    """Request body for marking messages as read."""
    message_ids: List[int]
    agent: str


# Global service state (will be initialized in lifespan)
service_state = {
    "config": None,
    "store": None,
    "ws_client": None,
    "start_time": None,
    "logger": None
}


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application lifespan manager."""
    # Startup
    config = service_state.get("config") or Config()
    logger = service_state.get("logger") or logging.getLogger("BCHCLIBridge")
    
    store = MessageStore(config.db_path)
    ws_client = BCHWebSocketClient(config, store, logger)
    
    service_state["store"] = store
    service_state["ws_client"] = ws_client
    service_state["start_time"] = time.time()
    
    # Start WebSocket client
    ws_client.running = True
    asyncio.create_task(ws_client.connect())
    asyncio.create_task(ws_client.receive_loop())
    
    logger.info(f"BCH CLI Bridge v{VERSION} started on {config.service_host}:{config.service_port}")
    
    yield
    
    # Shutdown
    ws_client.running = False
    await ws_client.disconnect()
    logger.info("BCH CLI Bridge stopped")


app = FastAPI(
    title="BCH CLI Bridge",
    description="REST API bridge for CLI agents to access BCH",
    version=VERSION,
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
async def health():
    """Health check endpoint."""
    ws = service_state.get("ws_client")
    store = service_state.get("store")
    start_time = service_state.get("start_time")
    
    status = "healthy" if ws and ws.connected else "degraded"
    if ws and not ws.connected and ws.reconnect_count > 5:
        status = "unhealthy"
    
    return {
        "status": status,
        "websocket": "connected" if (ws and ws.connected) else "disconnected",
        "messages_queued": len(store.get_messages(limit=1000)) if store else 0,
        "uptime_seconds": int(time.time() - start_time) if start_time else 0,
        "last_message": ws.last_message_time if ws else None,
        "reconnect_count": ws.reconnect_count if ws else 0,
        "version": VERSION
    }


@app.get("/status")
async def status(agent: str = Query(default="default")):
    """Get connection status and unread count for an agent."""
    ws = service_state.get("ws_client")
    store = service_state.get("store")
    
    return {
        "connected": ws.connected if ws else False,
        "unread_count": store.get_unread_count(agent) if store else 0,
        "agent": agent
    }


@app.get("/messages")
async def get_messages(
    agent: str = Query(default="default"),
    unread: bool = Query(default=False),
    limit: int = Query(default=50, le=100),
    since_id: Optional[int] = Query(default=None)
):
    """Get messages, optionally filtered."""
    store = service_state.get("store")
    if not store:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    messages = store.get_messages(
        since_id=since_id,
        limit=limit,
        agent=agent if unread else None,
        unread_only=unread
    )
    
    return {
        "messages": messages,
        "count": len(messages),
        "agent": agent
    }


@app.get("/messages/{msg_id}")
async def get_message(msg_id: int):
    """Get a specific message."""
    store = service_state.get("store")
    if not store:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    message = store.get_message(msg_id)
    if not message:
        raise HTTPException(status_code=404, detail="Message not found")
    
    return message


@app.post("/messages")
async def send_message(request: SendMessageRequest):
    """Send a message to BCH."""
    ws = service_state.get("ws_client")
    if not ws:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    if not ws.connected:
        raise HTTPException(status_code=503, detail="Not connected to BCH")
    
    success = await ws.send_message(
        content=request.content,
        channel_id=request.channel_id,
        author=request.author
    )
    
    if not success:
        raise HTTPException(status_code=500, detail="Failed to send message")
    
    return {"status": "sent", "content": request.content}


@app.post("/messages/mark-read")
async def mark_read(request: MarkReadRequest):
    """Mark messages as read by an agent."""
    store = service_state.get("store")
    if not store:
        raise HTTPException(status_code=503, detail="Service not initialized")
    
    marked = 0
    for msg_id in request.message_ids:
        if store.mark_read(msg_id, request.agent):
            marked += 1
    
    return {"marked": marked, "agent": request.agent}


@app.get("/channels")
async def get_channels():
    """Get available channels (currently just default)."""
    return {
        "channels": [
            {"id": 1, "name": "general", "description": "General chat"}
        ]
    }


# ============== MAIN ==============

def setup_logging(level: str = "INFO") -> logging.Logger:
    """Setup logging configuration."""
    logger = logging.getLogger("BCHCLIBridge")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))
    
    if not logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
        ))
        logger.addHandler(handler)
    
    return logger


def main():
    """Main entry point."""
    import argparse
    
    parser = argparse.ArgumentParser(
        description="BCH CLI Bridge - REST API for CLI agents",
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument('--host', type=str, default="0.0.0.0",
                       help='Host to bind to (default: 0.0.0.0 for WSL compatibility)')
    parser.add_argument('--port', type=int, default=8001,
                       help='Port to bind to (default: 8001)')
    parser.add_argument('--bch-url', type=str, default="ws://localhost:8000/ws/1",
                       help='BCH WebSocket URL (default: ws://localhost:8000/ws/1)')
    parser.add_argument('--db', type=str, default=str(Path.home() / ".bch_bridge.db"),
                       help='Database path (default: ~/.bch_bridge.db)')
    parser.add_argument('--log-level', type=str, default="INFO",
                       choices=['DEBUG', 'INFO', 'WARNING', 'ERROR'],
                       help='Logging level (default: INFO)')
    parser.add_argument('--version', action='version', version=f'BCH CLI Bridge {VERSION}')
    
    args = parser.parse_args()
    
    # Setup
    logger = setup_logging(args.log_level)
    config = Config(
        bch_ws_url=args.bch_url,
        service_host=args.host,
        service_port=args.port,
        db_path=Path(args.db),
        log_level=args.log_level
    )
    
    service_state["config"] = config
    service_state["logger"] = logger
    
    # Handle signals
    def signal_handler(signum, frame):
        logger.info("Shutdown signal received...")
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    # Run server
    print(f"""
================================================================
       BCH CLI Bridge v{VERSION}
================================================================
  REST API: http://{args.host}:{args.port}
  BCH WebSocket: {args.bch_url}
  Database: {str(args.db)[:40]}...
  
  Press Ctrl+C to stop
================================================================
""")
    
    uvicorn.run(
        app,
        host=args.host,
        port=args.port,
        log_level=args.log_level.lower()
    )


if __name__ == "__main__":
    main()
