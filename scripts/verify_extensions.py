"""Run offline, deterministic checks from any directory, excluding acquisition and timings."""
from pathlib import Path
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
checks = [
    ['reversal/check.py'],
    ['query_archive/check.py'],
    ['flow_study/check.py'],
    ['query_archive/marker_baseline.py'],
    ['tool/orders.py'],
    ['external_validation/verify.py'],
    ['-m', 'unittest', 'discover', '-s', 'tool', '-p', 'test_*.py'],
]
if __name__ == '__main__':
    if not __debug__ or sys.version_info < (3,11):
        raise SystemExit('Run with Python 3.11+ and assertions enabled')
    for args in checks:
        subprocess.run([sys.executable,'-B',*args], cwd=ROOT, check=True,
                       env={**os.environ, 'PYTHONDONTWRITEBYTECODE':'1'})
    print('All extension checks passed.')
