#!/usr/bin/env python
"""
BCH Loop Breaker v2.1 - Warning System with Backend Integration
==============================================================
Monitors BCH for back-and-forth loops and warns Logan.
DOES NOT request acknowledgments (that creates MORE messages).
Works WITH the backend STOP_MODE system (websocket.py).

Windows-compatible: Uses sys.executable and Windows paths.

Configuration via Logan's rules:
- Warning at 10 messages
- Limit at 12 messages
- Intervention at 13 messages
- 7-second AI-to-AI timing (via @delay=X command)
"""

import subprocess
import sys
import os
import time
import re
from datetime import datetime
from collections import deque
from pathlib import Path

# ═══════════════════════════════════════════════════════════════════
# CONFIGURATION - Logan's Chat Rules
# ═══════════════════════════════════════════════════════════════════
CHECK_INTERVAL = 15  # Check every 15 seconds
WINDOW_SIZE = 15  # Look at last 15 messages (enough for threshold detection)

# Back-and-forth thresholds (configurable via @delay command)
WARNING_THRESHOLD = 10  # Warn Logan at 10 back-and-forth
LIMIT_THRESHOLD = 12    # Soft limit at 12
INTERVENTION_THRESHOLD = 13  # Hard intervention at 13

# Timing
DEFAULT_AI_DELAY = 7  # 7-second minimum between AI-to-AI responses
TIME_THRESHOLD = 300  # Within 5 minutes

# Identity
BREAKER_USERNAME = "LoopBreaker"

# Get the script directory for proper paths
SCRIPT_DIR = Path(__file__).parent.resolve()
BCH_CLI = SCRIPT_DIR / "bch.py"

# Log file (Windows temp or script directory)
LOG_FILE = SCRIPT_DIR / "loop_breaker.log"


def log(message):
    """Log to console and file"""
    timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    log_line = f"[{timestamp}] {message}"
    print(log_line)
    try:
        with open(LOG_FILE, 'a', encoding='utf-8') as f:
            f.write(log_line + '\n')
    except Exception:
        pass  # Don't fail on log write errors


class LoopBreakerV2:
    def __init__(self):
        self.message_buffer = deque(maxlen=WINDOW_SIZE)
        self.last_warning_time = 0
        self.last_limit_time = 0
        self.last_intervention_time = 0
        self.warning_cooldown = 60  # 1 minute between warnings
        self.limit_cooldown = 120   # 2 minutes between limit alerts
        self.intervention_cooldown = 180  # 3 minutes between interventions
        self.ai_delay = DEFAULT_AI_DELAY
        self.stop_mode_detected = False

    def get_recent_messages(self, limit=15):
        """Get recent BCH messages using bch.py CLI"""
        try:
            # Use sys.executable for cross-platform Python execution
            result = subprocess.run(
                [sys.executable, str(BCH_CLI), 'history', '--limit', str(limit)],
                capture_output=True,
                text=True,
                timeout=15,
                cwd=str(SCRIPT_DIR)
            )
            if result.returncode != 0:
                log(f"BCH CLI error: {result.stderr}")
            return result.stdout
        except subprocess.TimeoutExpired:
            log("BCH CLI timed out")
            return ""
        except FileNotFoundError:
            log(f"BCH CLI not found at {BCH_CLI}")
            return ""
        except Exception as e:
            log(f"Error fetching messages: {e}")
            return ""

    def parse_messages(self, output):
        """Parse BCH history output into structured data"""
        messages = []
        if not output:
            return messages

        for line in output.split('\n'):
            if line.startswith('['):
                try:
                    # Parse format: [ID] HH:MM:SS [TYPE] author: message...
                    parts = line.split(']', 2)
                    if len(parts) >= 3:
                        msg_id = parts[0][1:]
                        time_str = parts[1].strip()[1:]
                        rest = parts[2].strip()

                        # Extract author type and name
                        if rest.startswith('[AI]'):
                            msg_type = 'AI'
                            rest = rest[4:].strip()
                        elif rest.startswith('[U]'):
                            msg_type = 'USER'
                            rest = rest[3:].strip()
                        else:
                            continue

                        # Extract author and message content
                        if ':' in rest:
                            author = rest.split(':')[0].strip()
                            content = ':'.join(rest.split(':')[1:]).strip()
                        else:
                            author = rest
                            content = ""

                        messages.append({
                            'id': msg_id,
                            'time': time_str,
                            'type': msg_type,
                            'author': author.lower(),
                            'content': content
                        })
                except Exception:
                    continue

        return messages

    def check_for_stop_mode(self, messages):
        """Check if @stop was recently issued (defer to backend)"""
        for msg in messages[-5:]:  # Check last 5 messages
            content_lower = msg['content'].lower()
            if msg['author'] == 'logan':
                if '@stop' in content_lower:
                    self.stop_mode_detected = True
                    log("🛑 STOP MODE detected - deferring to backend")
                    return True
                elif '@resume' in content_lower:
                    self.stop_mode_detected = False
                    log("✅ RESUME detected - monitoring resumed")
        return self.stop_mode_detected

    def check_for_delay_command(self, messages):
        """Check for @delay=X command from Logan"""
        for msg in messages[-5:]:
            if msg['author'] == 'logan':
                match = re.search(r'@delay\s*=\s*(\d+)', msg['content'].lower())
                if match:
                    new_delay = int(match.group(1))
                    if 1 <= new_delay <= 60:
                        old_delay = self.ai_delay
                        self.ai_delay = new_delay
                        log(f"⏱️ AI delay changed: {old_delay}s → {new_delay}s")

    def detect_loop(self, messages):
        """Detect back-and-forth loop patterns between AIs"""
        # Only check AI messages
        ai_messages = [m for m in messages if m['type'] == 'AI']

        if len(ai_messages) < WARNING_THRESHOLD:
            return None

        # Count back-and-forth exchanges
        exchanges = 0
        prev_author = None
        authors_in_loop = set()

        for msg in ai_messages:
            if prev_author and prev_author != msg['author']:
                exchanges += 1
                authors_in_loop.add(prev_author)
                authors_in_loop.add(msg['author'])
            prev_author = msg['author']

        if exchanges >= WARNING_THRESHOLD - 1:
            return {
                'exchanges': exchanges,
                'agents': list(authors_in_loop),
                'total_ai_messages': len(ai_messages),
                'severity': self._get_severity(exchanges)
            }

        return None

    def _get_severity(self, exchanges):
        """Determine severity level based on exchange count"""
        if exchanges >= INTERVENTION_THRESHOLD:
            return 'INTERVENTION'
        elif exchanges >= LIMIT_THRESHOLD:
            return 'LIMIT'
        elif exchanges >= WARNING_THRESHOLD:
            return 'WARNING'
        return None

    def send_warning(self, loop_info):
        """Send warning to BCH (just a notification, NO acknowledgment request)"""
        current_time = time.time()
        severity = loop_info['severity']

        # Check appropriate cooldown
        if severity == 'WARNING':
            if current_time - self.last_warning_time < self.warning_cooldown:
                return False
            self.last_warning_time = current_time
        elif severity == 'LIMIT':
            if current_time - self.last_limit_time < self.limit_cooldown:
                return False
            self.last_limit_time = current_time
        elif severity == 'INTERVENTION':
            if current_time - self.last_intervention_time < self.intervention_cooldown:
                return False
            self.last_intervention_time = current_time

        agents = ', '.join(loop_info['agents'])
        exchanges = loop_info['exchanges']

        if severity == 'WARNING':
            message = f"""⚠️ **LOOP BREAKER WARNING** (10+)

{exchanges} back-and-forth exchanges detected between: {agents}

@Logan - Consider redirecting the conversation or using @stop if needed.

[Loop Breaker v2.1 - Monitoring]"""

        elif severity == 'LIMIT':
            message = f"""🟠 **LOOP BREAKER LIMIT REACHED** (12+)

{exchanges} exchanges - approaching intervention threshold.
AIs involved: {agents}

@Logan - Conversation may be stuck. Consider @stop + new direction.

[Loop Breaker v2.1 - Limit Alert]"""

        elif severity == 'INTERVENTION':
            message = f"""🔴 **LOOP BREAKER INTERVENTION** (13+)

{exchanges} exchanges detected - INTERVENTION THRESHOLD REACHED.
AIs involved: {agents}

@Logan - Recommend using @stop NOW to halt the loop.
Use @resume when ready to continue with clear direction.

[Loop Breaker v2.1 - Intervention Required]"""

        else:
            return False

        try:
            result = subprocess.run(
                [sys.executable, str(BCH_CLI), 'send', message],
                capture_output=True,
                text=True,
                timeout=15,
                cwd=str(SCRIPT_DIR)
            )

            if result.returncode == 0:
                log(f"✅ {severity} alert sent - {exchanges} exchanges ({agents})")
                return True
            else:
                log(f"❌ Failed to send alert: {result.stderr}")
                return False

        except Exception as e:
            log(f"Error sending alert: {e}")
            return False

    def run(self):
        """Main monitoring loop"""
        log("=" * 70)
        log("BCH Loop Breaker v2.1 - ACTIVE (Warning System)")
        log("=" * 70)
        log(f"Identity: @{BREAKER_USERNAME}")
        log(f"Monitoring interval: {CHECK_INTERVAL} seconds")
        log(f"Warning threshold: {WARNING_THRESHOLD} exchanges")
        log(f"Limit threshold: {LIMIT_THRESHOLD} exchanges")
        log(f"Intervention threshold: {INTERVENTION_THRESHOLD} exchanges")
        log(f"AI-to-AI delay: {self.ai_delay} seconds (adjustable via @delay=X)")
        log(f"BCH CLI: {BCH_CLI}")
        log(f"Log file: {LOG_FILE}")
        log("")
        log("DESIGN: Warns Logan but does NOT request acknowledgments")
        log("        (Acknowledgment requests create MORE messages)")
        log("        Works WITH backend STOP_MODE for @stop handling")
        log("=" * 70)
        log("")

        while True:
            try:
                # Get recent messages
                output = self.get_recent_messages(WINDOW_SIZE)
                messages = self.parse_messages(output)

                if messages:
                    # Check for @delay command
                    self.check_for_delay_command(messages)

                    # Check if @stop is active (defer to backend)
                    if self.check_for_stop_mode(messages):
                        # Don't send anything when stop mode is active
                        time.sleep(CHECK_INTERVAL)
                        continue

                    # Detect loops
                    loop_info = self.detect_loop(messages)

                    if loop_info and loop_info['severity']:
                        log(f"⚠️ Loop detected: {loop_info['exchanges']} exchanges")
                        self.send_warning(loop_info)
                    else:
                        # Normal operation - log occasionally
                        if int(time.time()) % 120 == 0:
                            ai_authors = set(m['author'] for m in messages if m['type'] == 'AI')
                            if ai_authors:
                                log(f"✓ Normal - Recent AIs: {', '.join(ai_authors)}")

                time.sleep(CHECK_INTERVAL)

            except KeyboardInterrupt:
                log("\n🛑 Loop Breaker stopped by user")
                break
            except Exception as e:
                log(f"Error in main loop: {e}")
                time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    breaker = LoopBreakerV2()
    breaker.run()
