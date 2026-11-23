#!/usr/bin/env python3
"""
Launcher script for launchd - simpler wrapper to avoid permission issues
"""
import subprocess
import sys

result = subprocess.run([
    sys.executable,
    '/Users/santoshgorti/Documents/NKR/main.py',
    '--once'
], cwd='/Users/santoshgorti/Documents/NKR')

sys.exit(result.returncode)
