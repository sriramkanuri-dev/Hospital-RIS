#!/usr/bin/env python3
"""Run a command and write each stdout line prefixed with elapsed wall seconds: stamp.py LOG command..."""
import subprocess, sys, time
log = open(sys.argv[1], "w"); start = time.monotonic()
child = subprocess.Popen(sys.argv[2:], stdout=subprocess.PIPE, text=True)
for line in child.stdout:
    log.write(f"{time.monotonic() - start:.3f}\t{line}"); log.flush()
sys.exit(child.wait())
