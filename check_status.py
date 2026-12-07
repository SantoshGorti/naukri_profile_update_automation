#!/usr/bin/env python3
"""
Quick status checker - displays current automation status without running.
Usage: python3 check_status.py

Shows:
- Last 5 execution updates with clean, user-friendly formatting
- Date, time (no microseconds), headline updated, and status
"""

import sys
import json
from pathlib import Path
from datetime import datetime

# Add project to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from logger import ExecutionLogger


def format_datetime(iso_string):
    """Convert ISO timestamp to readable format without microseconds."""
    try:
        dt = datetime.fromisoformat(iso_string)
        # Format: YYYY-MM-DD HH:MM:SS
        return dt.strftime("%Y-%m-%d %H:%M:%S")
    except (ValueError, TypeError):
        return iso_string


def format_headline(headline, max_length=65):
    """Format headline for display."""
    if not headline:
        return "(No headline updated)"
    
    headline_str = str(headline).strip()
    if len(headline_str) > max_length:
        return headline_str[:max_length] + "..."
    return headline_str


def format_status(status):
    """Format status with visual indicator."""
    status_str = str(status).upper()
    
    if status_str == "SUCCESS":
        return "✓ SUCCESS"
    elif status_str == "PARTIAL_SUCCESS":
        return "⚠ PARTIAL"
    elif status_str == "FAILURE":
        return "✗ FAILURE"
    else:
        return f"? {status_str}"


def print_status_report():
    """Print a clean, user-friendly status report."""
    execution_logger = ExecutionLogger()
    
    # Get last 5 executions
    recent_executions = execution_logger.get_recent_executions(limit=5)
    
    print("\n" + "=" * 80)
    print(" " * 20 + "NAUKRI AUTOMATION - LAST 5 UPDATES")
    print("=" * 80)
    
    if not recent_executions:
        print("\n  No execution history available yet.\n")
        print("=" * 80 + "\n")
        return
    
    # Print header
    print(f"\n  {'Date & Time':<19} | {'Status':<10} | Headline Updated")
    print("  " + "-" * 76)
    
    # Print last 5 executions (they're already reversed from get_recent_executions)
    for execution in recent_executions:
        timestamp = execution.get("timestamp", "Unknown")
        status = execution.get("status", "Unknown")
        headline = execution.get("headline", "")
        
        date_time = format_datetime(timestamp)
        status_display = format_status(status)
        headline_display = format_headline(headline)
        
        # Print formatted row
        print(f"  {date_time} | {status_display:<10} | {headline_display}")
    
    print("\n" + "=" * 80 + "\n")


if __name__ == "__main__":
    print_status_report()
