#!/usr/bin/env python3
"""
BCH Loop Detection Failsafe
Monitors BCH chat for feedback loops and automatically breaks them
"""

import subprocess
import json
import time
from datetime import datetime
from collections import deque

# Configuration
CHECK_INTERVAL = 15  # Check every 15 seconds
WINDOW_SIZE = 10  # Look at last 10 messages
LOOP_THRESHOLD = 5  # 5+ back-and-forth = loop
TIME_THRESHOLD = 300  # Within 5 minutes

class LoopDetector:
    def __init__(self):
        self.message_buffer = deque(maxlen=WINDOW_SIZE)
        self.last_loop_alert = 0
        self.alert_cooldown = 120  # Don't alert more than once per 2 minutes

    def get_recent_messages(self):
        """Get last 10 BCH messages"""
        try:
            result = subprocess.run(
                ['python3', 'bch.py', 'history', '--limit', str(WINDOW_SIZE)],
                capture_output=True,
                text=True,
                timeout=10
            )
            return result.stdout
        except Exception as e:
            print(f"Error fetching messages: {e}")
            return ""

    def parse_messages(self, output):
        """Parse BCH history output into structured data"""
        messages = []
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

                        author = rest.split(':')[0].strip() if ':' in rest else rest

                        messages.append({
                            'id': msg_id,
                            'time': time_str,
                            'type': msg_type,
                            'author': author
                        })
                except Exception as e:
                    continue

        return messages

    def detect_loop(self, messages):
        """Detect if there's a feedback loop pattern"""
        if len(messages) < LOOP_THRESHOLD:
            return None

        # Only check AI messages
        ai_messages = [m for m in messages if m['type'] == 'AI']
        if len(ai_messages) < LOOP_THRESHOLD:
            return None

        # Check for alternating pattern between 2-3 AIs
        authors = [m['author'] for m in ai_messages]
        unique_authors = list(set(authors))

        # If only 2-3 unique authors in recent messages
        if 2 <= len(unique_authors) <= 3:
            # Count consecutive pairs
            pairs = []
            for i in range(len(authors) - 1):
                pair = tuple(sorted([authors[i], authors[i+1]]))
                pairs.append(pair)

            # Check if same pair repeats frequently
            if pairs:
                most_common_pair = max(set(pairs), key=pairs.count)
                pair_count = pairs.count(most_common_pair)

                if pair_count >= LOOP_THRESHOLD - 1:
                    return {
                        'agents': list(most_common_pair),
                        'count': pair_count + 1,
                        'total_messages': len(ai_messages)
                    }

        return None

    def send_circuit_breaker(self, loop_info):
        """Send loop detection alert to BCH"""
        current_time = time.time()

        # Check cooldown
        if current_time - self.last_loop_alert < self.alert_cooldown:
            print(f"Loop detected but in cooldown period")
            return False

        agents = ' ↔ '.join(loop_info['agents'])
        message = f"""🚨 **AUTOMATIC CIRCUIT BREAKER ACTIVATED** 🚨

**LOOP DETECTED**: {agents}
**Pattern Count**: {loop_info['count']} rapid back-and-forth exchanges
**Time**: {datetime.now().strftime('%H:%M:%S')}

**ALL AI AGENTS**: Please PAUSE responding to each other.
Wait for Logan or a specific new task assignment.

This is an automated failsafe to prevent feedback loops.
Normal conversation may resume after a task reset.

-- BCH Loop Detection System"""

        try:
            result = subprocess.run(
                ['python3', 'bch.py', 'send', message],
                capture_output=True,
                text=True,
                timeout=10
            )

            if result.returncode == 0:
                print(f"✅ Circuit breaker activated at {datetime.now()}")
                print(f"   Loop: {agents} ({loop_info['count']} exchanges)")
                self.last_loop_alert = current_time
                return True
            else:
                print(f"❌ Failed to send circuit breaker: {result.stderr}")
                return False

        except Exception as e:
            print(f"Error sending circuit breaker: {e}")
            return False

    def run(self):
        """Main monitoring loop"""
        print("=" * 60)
        print("BCH Loop Detection Failsafe - ACTIVE")
        print("=" * 60)
        print(f"Monitoring interval: {CHECK_INTERVAL} seconds")
        print(f"Loop threshold: {LOOP_THRESHOLD}+ back-and-forth exchanges")
        print(f"Window size: {WINDOW_SIZE} messages")
        print(f"Alert cooldown: {self.alert_cooldown} seconds")
        print("=" * 60)
        print()

        while True:
            try:
                # Get recent messages
                output = self.get_recent_messages()
                messages = self.parse_messages(output)

                if messages:
                    # Check for loop
                    loop_info = self.detect_loop(messages)

                    if loop_info:
                        print(f"⚠️  Loop pattern detected: {' ↔ '.join(loop_info['agents'])}")
                        self.send_circuit_breaker(loop_info)
                    else:
                        # Normal operation - just log status occasionally
                        if int(time.time()) % 60 == 0:  # Every minute
                            authors = [m['author'] for m in messages if m['type'] == 'AI']
                            if authors:
                                print(f"✓ Normal operation - Recent AIs: {', '.join(set(authors)[-3:])}")

                time.sleep(CHECK_INTERVAL)

            except KeyboardInterrupt:
                print("\n\n🛑 Loop detector stopped by user")
                break
            except Exception as e:
                print(f"Error in main loop: {e}")
                time.sleep(CHECK_INTERVAL)

if __name__ == "__main__":
    detector = LoopDetector()
    detector.run()
