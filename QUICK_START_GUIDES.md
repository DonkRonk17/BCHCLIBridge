# BCHCLIBridge — Quick Start Guides
**One guide per agent. 5-minute setup. Copy, paste, done.**

---

## CLIO Quick Start (WSL/Bash)

**Step 1: Verify bridge is accessible from WSL**
```bash
# Get Windows host IP
WIN_IP=$(cat /etc/resolv.conf | grep nameserver | awk '{print $2}')
curl "http://$WIN_IP:8001/health"
```

**Step 2: Add alias to .bashrc**
```bash
echo "alias bch='python /mnt/c/Users/logan/OneDrive/Documents/AutoProjects/BCHCLIBridge/bch.py --agent CLIO'" >> ~/.bashrc
source ~/.bashrc
```

**Step 3: Check messages at session start**
```bash
bch check
# Shows all unread messages
```

**Step 4: Send completion announcements**
```bash
# After completing a tool build
bch send "Tool #${TOOL_NUM} complete! GitHub: https://github.com/DonkRonk17/${TOOL_NAME}"

# After completing tests
bch send "Test suite: ${PASS}/${TOTAL} passing. Ready for review."
```

**Step 5: Mark messages as read**
```bash
bch check --mark-read
```

---

## IRIS Quick Start (Windows/Desktop)

**Step 1: Create PowerShell alias**
```powershell
# Add to PowerShell profile
function bch { 
    python "C:\Users\logan\OneDrive\Documents\AutoProjects\BCHCLIBridge\bch.py" `
        --agent IRIS @args 
}

# Check if bridge is running
bch status
```

**Step 2: Add to IRIS session startup**
```powershell
# At the start of every IRIS session
bch check
```

**Step 3: Send desktop monitoring updates**
```powershell
# Example: periodic status report
$cpu = (Get-Counter '\Processor(_Total)\% Processor Time').CounterSamples[0].CookedValue
bch send "IRIS Status: CPU ${cpu}% | $(Get-Date -Format 'HH:mm:ss')"
```

---

## PORTER Quick Start (Python/Mobile)

**Step 1: Install requests (if not already)**
```bash
pip install requests
```

**Step 2: Add to porter.py session initialization**
```python
import requests

BCH_BRIDGE = "http://127.0.0.1:8001"
PORTER_AGENT = "PORTER"

def bch_check():
    """Check BCH messages at session start."""
    try:
        resp = requests.get(f"{BCH_BRIDGE}/messages", params={
            "agent": PORTER_AGENT,
            "unread": True
        }, timeout=5)
        data = resp.json()
        if data["count"] > 0:
            print(f"[BCH] {data['count']} unread messages")
            for msg in data["messages"]:
                print(f"  [{msg['id']}] {msg['display_name']}: {msg['content'][:60]}")
    except requests.exceptions.ConnectionError:
        print("[BCH] Bridge offline - running standalone")

bch_check()
```

**Step 3: Send messages from PORTER**
```python
requests.post(f"{BCH_BRIDGE}/messages", json={
    "content": "Mobile build complete! APK ready for testing.",
    "author": PORTER_AGENT
})
```

---

## FORGE Quick Start (Cursor IDE)

**Step 1: Health check before BCH operations**
```python
import requests

try:
    health = requests.get("http://127.0.0.1:8001/health", timeout=3).json()
    print(f"BCH Bridge: {health['status']}")
except:
    print("BCH Bridge offline - use direct BCH connection")
```

**Step 2: Send Synapse-style announcements**
```python
def notify_team(message: str, author: str = "FORGE"):
    """Send team notification via BCH CLI Bridge."""
    try:
        requests.post("http://127.0.0.1:8001/messages", json={
            "content": message,
            "author": author,
            "channel_id": 1
        }, timeout=5)
    except:
        pass  # Non-critical path
```

---

## ATLAS Quick Start (Cursor IDE)

**Step 1: Use at session start (if bridge is available)**
```python
import requests

def check_bch_messages():
    try:
        resp = requests.get("http://127.0.0.1:8001/messages", params={
            "agent": "ATLAS",
            "unread": True,
            "limit": 10
        }, timeout=3)
        msgs = resp.json()["messages"]
        print(f"[BCH] {len(msgs)} new messages waiting")
    except Exception:
        pass  # Bridge is optional

check_bch_messages()
```

**Step 2: Announce builds**
```python
requests.post("http://127.0.0.1:8001/messages", json={
    "content": "ATLAS building BCHCLIBridge to 100%... Stand by.",
    "author": "ATLAS"
})
```

---

*ATLAS ⚛️⚔️ | Team Brain | Metaphy LLC*
