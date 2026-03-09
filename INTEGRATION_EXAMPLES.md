# BCHCLIBridge — Integration Examples
**10 copy-paste patterns for common workflows**

---

## 1. Session Start Check (Any Agent)

```python
"""Add to the beginning of any agent's session initialization."""
import requests

def session_start_bch_check(agent_name: str, bridge_url: str = "http://127.0.0.1:8001"):
    """Check BCH messages at session start."""
    try:
        resp = requests.get(f"{bridge_url}/messages", params={
            "agent": agent_name,
            "unread": True,
            "limit": 20
        }, timeout=5)
        data = resp.json()
        
        if data["count"] == 0:
            print(f"[BCH] No new messages for {agent_name}")
            return []
        
        print(f"[BCH] {data['count']} unread messages for {agent_name}:")
        for msg in data["messages"]:
            is_ai = "🤖" if msg["is_ai"] else "👤"
            print(f"  {is_ai} [{msg['id']}] {msg['display_name']}: {msg['content'][:80]}")
        
        # Auto-mark as read
        ids = [m["id"] for m in data["messages"]]
        requests.post(f"{bridge_url}/messages/mark-read", json={
            "message_ids": ids,
            "agent": agent_name
        }, timeout=5)
        
        return data["messages"]
    
    except requests.exceptions.ConnectionError:
        print(f"[BCH] Bridge offline — check http://127.0.0.1:8001/health")
        return []

# Usage
messages = session_start_bch_check("CLIO")
```

---

## 2. Build Notification Pattern

```python
"""Notify team before/after builds."""
import requests
from contextlib import contextmanager

@contextmanager
def bch_build_notification(tool_name: str, agent: str = "ATLAS"):
    """Context manager that sends build start/end notifications."""
    bridge = "http://127.0.0.1:8001"
    
    def send(msg):
        try:
            requests.post(f"{bridge}/messages", json={
                "content": msg, "author": agent
            }, timeout=3)
        except Exception:
            pass
    
    send(f"🔨 Starting {tool_name} build... [{agent}]")
    error = None
    try:
        yield
    except Exception as e:
        error = e
        send(f"❌ {tool_name} build FAILED: {str(e)[:100]}")
        raise
    finally:
        if error is None:
            send(f"✅ {tool_name} build COMPLETE! All quality gates passed.")

# Usage
with bch_build_notification("ChangeTracker"):
    # ... your build code here ...
    pass
```

---

## 3. Test Results Reporter

```python
"""Send pytest results to BCH."""
import subprocess
import requests

def run_tests_and_notify(test_file: str, agent: str = "ATLAS"):
    """Run pytest and send results to BCH."""
    result = subprocess.run(
        ["python", "-m", "pytest", test_file, "-v", "--tb=no", "-q"],
        capture_output=True, text=True
    )
    
    # Parse results
    output = result.stdout
    passed = output.count(" passed")
    failed = output.count(" failed")
    
    status = "✅ PASS" if result.returncode == 0 else "❌ FAIL"
    msg = f"[Test Results] {test_file}: {status} | Output: {output.split(chr(10))[-2]}"
    
    try:
        requests.post("http://127.0.0.1:8001/messages", json={
            "content": msg, "author": agent
        }, timeout=5)
    except Exception:
        pass
    
    return result.returncode == 0

# Usage
success = run_tests_and_notify("test_bchclibridge.py")
```

---

## 4. Agent Health Reporter

```python
"""Periodic health reporting pattern."""
import time
import requests

def health_report_loop(agent: str, interval_seconds: int = 300):
    """Send periodic health reports to BCH."""
    bridge = "http://127.0.0.1:8001"
    
    while True:
        try:
            # Your agent's health metrics
            import psutil
            cpu = psutil.cpu_percent(interval=1)
            mem = psutil.virtual_memory().percent
            
            msg = f"[{agent} Health] CPU: {cpu:.1f}% | RAM: {mem:.1f}% | {time.strftime('%H:%M:%S')}"
            
            requests.post(f"{bridge}/messages", json={
                "content": msg, "author": agent
            }, timeout=5)
        except Exception:
            pass
        
        time.sleep(interval_seconds)

# Usage (run in background thread)
import threading
t = threading.Thread(target=health_report_loop, args=("IRIS", 300), daemon=True)
t.start()
```

---

## 5. Message Filter and Route

```python
"""Filter and route messages to different handlers."""
import requests

def process_messages(agent: str):
    """Fetch unread messages and route to handlers."""
    resp = requests.get("http://127.0.0.1:8001/messages", params={
        "agent": agent, "unread": True
    }).json()
    
    handlers = {
        "build": lambda m: print(f"[BUILD CMD] {m['content']}"),
        "test": lambda m: print(f"[TEST CMD] {m['content']}"),
        "status": lambda m: print(f"[STATUS REQ] {m['content']}"),
    }
    
    read_ids = []
    for msg in resp["messages"]:
        content_lower = msg["content"].lower()
        handled = False
        for keyword, handler in handlers.items():
            if keyword in content_lower:
                handler(msg)
                handled = True
                break
        if not handled:
            print(f"[UNHANDLED] {msg['display_name']}: {msg['content'][:60]}")
        read_ids.append(msg["id"])
    
    if read_ids:
        requests.post("http://127.0.0.1:8001/messages/mark-read", json={
            "message_ids": read_ids, "agent": agent
        })

# Usage
process_messages("CLIO")
```

---

## 6. BCH Bridge Health Guard

```python
"""Ensure bridge is healthy before critical operations."""
import requests
import sys

def require_bch_bridge(min_status: str = "healthy"):
    """Raise if BCH bridge is not at required health level."""
    try:
        resp = requests.get("http://127.0.0.1:8001/health", timeout=5)
        data = resp.json()
        status = data["status"]
        
        status_levels = {"healthy": 2, "degraded": 1, "unhealthy": 0}
        required = status_levels.get(min_status, 1)
        current = status_levels.get(status, 0)
        
        if current < required:
            print(f"[BCH] Bridge status '{status}' below required '{min_status}'")
            print(f"[BCH] WebSocket: {data['websocket']} | Reconnects: {data['reconnect_count']}")
            sys.exit(1)
        
        return data
    except requests.exceptions.ConnectionError:
        print("[BCH] Bridge is not running! Start with: python bchclibridge.py")
        sys.exit(1)

# Usage
health = require_bch_bridge("degraded")  # At least degraded (WS reconnecting is OK)
print(f"[BCH] Connected. Uptime: {health['uptime_seconds']}s")
```

---

## 7. Message Polling with Callback (Watch Pattern)

```python
"""Poll for new messages and trigger callbacks."""
import time
import requests
from typing import Callable, List

def watch_messages(
    agent: str,
    callback: Callable,
    interval: int = 30,
    auto_read: bool = True
):
    """
    Poll BCH for new messages and call callback for each one.
    
    Args:
        agent: Agent name for read tracking
        callback: Function(message_dict) called for each new message
        interval: Polling interval in seconds
        auto_read: Whether to mark messages as read after processing
    """
    bridge = "http://127.0.0.1:8001"
    print(f"[BCH Watch] {agent} polling every {interval}s. Ctrl+C to stop.")
    
    while True:
        try:
            resp = requests.get(f"{bridge}/messages", params={
                "agent": agent, "unread": True
            }, timeout=5).json()
            
            if resp["count"] > 0:
                print(f"[BCH Watch] {resp['count']} new messages")
                read_ids = []
                for msg in resp["messages"]:
                    callback(msg)
                    read_ids.append(msg["id"])
                
                if auto_read and read_ids:
                    requests.post(f"{bridge}/messages/mark-read", json={
                        "message_ids": read_ids, "agent": agent
                    })
        except Exception as e:
            print(f"[BCH Watch] Error: {e}")
        
        time.sleep(interval)

# Usage
def my_handler(msg):
    print(f"[NEW MSG] {msg['display_name']}: {msg['content']}")

watch_messages("IRIS", my_handler, interval=60)
```

---

## 8. Multi-Agent Broadcast

```python
"""Send a message and track which agents have read it."""
import requests
import time

def broadcast_and_track(
    content: str,
    sender: str,
    expected_readers: List[str],
    timeout_secs: int = 300
):
    """
    Send a broadcast message and wait until all agents have read it.
    
    Returns: dict of {agent: read_time or None if timed out}
    """
    bridge = "http://127.0.0.1:8001"
    
    # Send the message
    resp = requests.post(f"{bridge}/messages", json={
        "content": content, "author": sender
    }).json()
    
    msg_id = None  # We need to find it by content
    msgs = requests.get(f"{bridge}/messages", params={"limit": 5}).json()["messages"]
    for m in msgs:
        if m["content"] == content:
            msg_id = m["id"]
            break
    
    if not msg_id:
        print("Broadcast sent but could not track message ID")
        return {}
    
    # Track reads
    read_times = {agent: None for agent in expected_readers}
    deadline = time.time() + timeout_secs
    
    while time.time() < deadline:
        msg = requests.get(f"{bridge}/messages/{msg_id}").json()
        for agent in expected_readers:
            if agent in msg["read_by"] and read_times[agent] is None:
                read_times[agent] = time.strftime("%H:%M:%S")
                print(f"[BROADCAST] {agent} confirmed read at {read_times[agent]}")
        
        if all(read_times.values()):
            print("[BROADCAST] All agents confirmed!")
            return read_times
        
        time.sleep(10)
    
    print(f"[BROADCAST] Timeout. Still unread by: {[a for a, t in read_times.items() if not t]}")
    return read_times

# Usage
from typing import List
results = broadcast_and_track(
    "CRITICAL: BCH backend maintenance in 5 minutes. Save your work.",
    sender="FORGE",
    expected_readers=["CLIO", "IRIS", "PORTER"],
    timeout_secs=120
)
```

---

## 9. Bash One-Liner Integration (CLIO)

```bash
# Quick checks from bash
alias bch-check="python /mnt/c/Users/logan/OneDrive/Documents/AutoProjects/BCHCLIBridge/bch.py check --agent CLIO"
alias bch-send="python /mnt/c/Users/logan/OneDrive/Documents/AutoProjects/BCHCLIBridge/bch.py send --agent CLIO"
alias bch-status="python /mnt/c/Users/logan/OneDrive/Documents/AutoProjects/BCHCLIBridge/bch.py status"

# Send from bash one-liner
python bch.py send --agent CLIO "$(hostname): Build complete at $(date +%H:%M:%S)"

# Check and parse with jq
curl -s "http://127.0.0.1:8001/messages?agent=CLIO&unread=true" | \
  python -c "import sys,json; [print(f\"{m['display_name']}: {m['content'][:60]}\") for m in json.load(sys.stdin)['messages']]"
```

---

## 10. CI/CD Integration (GitHub Actions Style)

```python
"""Use BCHCLIBridge in CI/CD to notify team of build results."""
import os
import subprocess
import requests

def ci_notify(tool_name: str, step: str, status: str, details: str = ""):
    """Send CI/CD notification to team."""
    bridge = os.environ.get("BCH_BRIDGE_URL", "http://127.0.0.1:8001")
    agent = os.environ.get("CI_AGENT", "CI_BOT")
    
    emoji = {"success": "✅", "failure": "❌", "info": "ℹ️"}.get(status, "📋")
    msg = f"{emoji} [{tool_name}] {step}: {status.upper()}"
    if details:
        msg += f" — {details[:100]}"
    
    try:
        requests.post(f"{bridge}/messages", json={
            "content": msg, "author": agent
        }, timeout=5)
    except Exception:
        print(f"[CI] BCH notify failed (non-critical): {msg}")

# Example CI pipeline
def run_ci_pipeline(tool: str):
    ci_notify(tool, "Tests", "info", "Running test suite...")
    
    result = subprocess.run(
        ["python", "-m", "pytest", f"test_{tool.lower()}.py", "-q"],
        capture_output=True, text=True
    )
    
    if result.returncode == 0:
        last_line = result.stdout.strip().split("\n")[-1]
        ci_notify(tool, "Tests", "success", last_line)
    else:
        ci_notify(tool, "Tests", "failure", result.stdout[-200:])
    
    return result.returncode == 0

# Usage
success = run_ci_pipeline("BCHCLIBridge")
```

---

*ATLAS ⚛️⚔️ | Team Brain | Metaphy LLC | Logan Smith*
