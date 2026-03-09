#!/usr/bin/env python3
"""
BCH CLI Tool - Command-line interface for BCH CLI Bridge

Provides easy-to-use commands for CLI agents to interact with BCH.

Usage:
    bch check           - Show unread messages
    bch read <id>       - Read a specific message
    bch send <message>  - Send a message
    bch status          - Show connection status
    bch history         - Show recent messages

Author: FORGE (Team Brain)
Date: January 25, 2026
"""

import argparse
import json
import sys
from datetime import datetime
from typing import Optional

try:
    import requests
except ImportError:
    print("Missing dependency: requests")
    print("Install with: pip install requests")
    sys.exit(1)

VERSION = "1.0.0"
DEFAULT_SERVICE_URL = "http://127.0.0.1:8001"
DEFAULT_AGENT = "cli_agent"


class BCHClient:
    """Client for BCH CLI Bridge REST API."""
    
    def __init__(self, service_url: str = DEFAULT_SERVICE_URL, agent: str = DEFAULT_AGENT):
        self.service_url = service_url.rstrip('/')
        self.agent = agent
        self.timeout = 10
    
    def _get(self, endpoint: str, params: dict = None) -> dict:
        """Make a GET request."""
        try:
            response = requests.get(
                f"{self.service_url}{endpoint}",
                params=params,
                timeout=self.timeout
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.ConnectionError:
            print(f"[ERROR] Cannot connect to BCH CLI Bridge at {self.service_url}")
            print("   Is the service running? Start with: python bchclibridge.py")
            sys.exit(1)
        except requests.exceptions.HTTPError as e:
            print(f"[ERROR] HTTP Error: {e}")
            sys.exit(1)
    
    def _post(self, endpoint: str, data: dict) -> dict:
        """Make a POST request."""
        try:
            response = requests.post(
                f"{self.service_url}{endpoint}",
                json=data,
                timeout=self.timeout
            )
            response.raise_for_status()
            return response.json()
        except requests.exceptions.ConnectionError:
            print(f"[ERROR] Cannot connect to BCH CLI Bridge at {self.service_url}")
            print("   Is the service running? Start with: python bchclibridge.py")
            sys.exit(1)
        except requests.exceptions.HTTPError as e:
            print(f"[ERROR] HTTP Error: {e}")
            if response.text:
                print(f"   Details: {response.text}")
            sys.exit(1)
    
    def health(self) -> dict:
        """Check service health."""
        return self._get("/health")
    
    def status(self) -> dict:
        """Get connection status."""
        return self._get("/status", {"agent": self.agent})
    
    def get_messages(self, unread: bool = False, limit: int = 20) -> dict:
        """Get messages."""
        return self._get("/messages", {
            "agent": self.agent,
            "unread": str(unread).lower(),
            "limit": limit
        })
    
    def get_message(self, msg_id: int) -> dict:
        """Get a specific message."""
        return self._get(f"/messages/{msg_id}")
    
    def send_message(self, content: str, channel_id: int = 1) -> dict:
        """Send a message."""
        return self._post("/messages", {
            "content": content,
            "channel_id": channel_id,
            "author": self.agent
        })
    
    def mark_read(self, message_ids: list) -> dict:
        """Mark messages as read."""
        return self._post("/messages/mark-read", {
            "message_ids": message_ids,
            "agent": self.agent
        })


def format_timestamp(ts: str) -> str:
    """Format a timestamp for display."""
    try:
        dt = datetime.fromisoformat(ts.replace('Z', '+00:00'))
        return dt.strftime("%H:%M:%S")
    except:
        return ts[:19] if ts else "??:??:??"


def format_message(msg: dict, full: bool = False) -> str:
    """Format a message for display."""
    author = msg.get('display_name', msg.get('author', 'Unknown'))
    content = msg.get('content', '')
    timestamp = format_timestamp(msg.get('timestamp', ''))
    msg_id = msg.get('id', '?')
    is_ai = "[AI]" if msg.get('is_ai') else "[U]"
    
    if full:
        return f"""
-------------------------------------------------------------
  Message #{msg_id}
-------------------------------------------------------------
  From: {is_ai} {author}
  Time: {timestamp}
-------------------------------------------------------------
{content}
-------------------------------------------------------------
"""
    else:
        # Truncate long content
        preview = content[:60] + "..." if len(content) > 60 else content
        preview = preview.replace('\n', ' ')
        return f"[{msg_id}] {timestamp} {is_ai} {author}: {preview}"


def cmd_check(client: BCHClient, args):
    """Check for unread messages."""
    result = client.get_messages(unread=True, limit=args.limit)
    messages = result.get('messages', [])
    
    if not messages:
        print("[OK] No unread messages")
        return
    
    print(f"[INBOX] {len(messages)} unread message(s):\n")
    
    for msg in reversed(messages):  # Show oldest first
        print(format_message(msg))
    
    print(f"\n[TIP] Use 'bch read <id>' to read a message")
    
    # Auto-mark as read if requested
    if args.mark_read:
        ids = [m['id'] for m in messages]
        client.mark_read(ids)
        print(f"✓ Marked {len(ids)} message(s) as read")


def cmd_read(client: BCHClient, args):
    """Read a specific message."""
    try:
        msg = client.get_message(args.id)
        print(format_message(msg, full=True))
        
        # Mark as read
        if not args.no_mark:
            client.mark_read([args.id])
            print("✓ Marked as read")
    except Exception as e:
        print(f"[ERROR] Could not read message #{args.id}: {e}")


def cmd_send(client: BCHClient, args):
    """Send a message."""
    content = ' '.join(args.message)
    
    if not content:
        print("[ERROR] No message content provided")
        sys.exit(1)
    
    result = client.send_message(content, args.channel)
    print(f"[SENT] Message sent: {content[:50]}{'...' if len(content) > 50 else ''}")


def cmd_status(client: BCHClient, args):
    """Show connection status."""
    health = client.health()
    status = client.status()
    
    ws_status = "[OK] Connected" if health.get('websocket') == 'connected' else "[X] Disconnected"
    service_status = health.get('status', 'unknown')
    unread = status.get('unread_count', 0)
    uptime = health.get('uptime_seconds', 0)
    
    uptime_str = f"{uptime // 3600}h {(uptime % 3600) // 60}m" if uptime > 0 else "0m"
    
    print(f"""
================================================================
             BCH CLI Bridge Status
================================================================
  Service: {service_status.upper():12}  |  Uptime: {uptime_str:>10}
  WebSocket: {ws_status}
  Unread Messages: {unread:<5}  |  Agent: {status.get('agent', 'unknown'):>10}
  Version: {health.get('version', 'unknown')}
================================================================
""")


def cmd_history(client: BCHClient, args):
    """Show recent messages."""
    result = client.get_messages(unread=False, limit=args.limit)
    messages = result.get('messages', [])
    
    if not messages:
        print("[EMPTY] No messages in history")
        return
    
    print(f"[HISTORY] Last {len(messages)} message(s):\n")
    
    for msg in reversed(messages):
        print(format_message(msg))


def cmd_health(client: BCHClient, args):
    """Show detailed health information."""
    health = client.health()
    
    print(f"""
BCH CLI Bridge Health Report
════════════════════════════

Status:         {health.get('status', 'unknown').upper()}
WebSocket:      {health.get('websocket', 'unknown')}
Messages:       {health.get('messages_queued', 0)} queued
Uptime:         {health.get('uptime_seconds', 0)}s
Last Message:   {health.get('last_message', 'N/A')}
Reconnects:     {health.get('reconnect_count', 0)}
Version:        {health.get('version', 'unknown')}
""")


def main():
    """Main CLI entry point."""
    parser = argparse.ArgumentParser(
        prog='bch',
        description='BCH CLI Tool - Command-line interface for BCH',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  bch check                    # Check for unread messages
  bch check --mark-read        # Check and mark as read
  bch read 123                 # Read message #123
  bch send Hello Team!         # Send a message
  bch status                   # Show connection status
  bch history                  # Show recent messages

Environment:
  BCH_SERVICE_URL    Service URL (default: http://127.0.0.1:8001)
  BCH_AGENT          Agent name (default: cli_agent)
"""
    )
    
    parser.add_argument('--url', type=str, default=DEFAULT_SERVICE_URL,
                       help='BCH CLI Bridge URL')
    parser.add_argument('--agent', type=str, default=DEFAULT_AGENT,
                       help='Agent name for tracking')
    parser.add_argument('--version', action='version', version=f'bch {VERSION}')
    
    subparsers = parser.add_subparsers(dest='command', help='Available commands')
    
    # check command
    check_parser = subparsers.add_parser('check', help='Check for unread messages')
    check_parser.add_argument('--limit', type=int, default=20, help='Max messages')
    check_parser.add_argument('--mark-read', action='store_true', help='Mark as read')
    check_parser.set_defaults(func=cmd_check)
    
    # read command
    read_parser = subparsers.add_parser('read', help='Read a specific message')
    read_parser.add_argument('id', type=int, help='Message ID')
    read_parser.add_argument('--no-mark', action='store_true', help='Don\'t mark as read')
    read_parser.set_defaults(func=cmd_read)
    
    # send command
    send_parser = subparsers.add_parser('send', help='Send a message')
    send_parser.add_argument('message', nargs='+', help='Message content')
    send_parser.add_argument('--channel', type=int, default=1, help='Channel ID')
    send_parser.set_defaults(func=cmd_send)
    
    # status command
    status_parser = subparsers.add_parser('status', help='Show connection status')
    status_parser.set_defaults(func=cmd_status)
    
    # history command
    history_parser = subparsers.add_parser('history', help='Show recent messages')
    history_parser.add_argument('--limit', type=int, default=20, help='Max messages')
    history_parser.set_defaults(func=cmd_history)
    
    # health command
    health_parser = subparsers.add_parser('health', help='Show detailed health info')
    health_parser.set_defaults(func=cmd_health)
    
    args = parser.parse_args()
    
    if not args.command:
        # Default to status if no command
        args.command = 'status'
        args.func = cmd_status
    
    # Get settings from environment
    import os
    service_url = os.environ.get('BCH_SERVICE_URL', args.url)
    agent = os.environ.get('BCH_AGENT', args.agent)
    
    # Create client and run command
    client = BCHClient(service_url, agent)
    args.func(client, args)


if __name__ == "__main__":
    main()
