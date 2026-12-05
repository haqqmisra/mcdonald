"""WG4 diagnostic (scratch): test_gui's sound-outputs test alone."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
for _s in (sys.stdout, sys.stderr):
    _s.reconfigure(encoding="utf-8", errors="replace")
import test_gui as t  # noqa: E402
t.test_sound_outputs_and_graphics_cards()
print(f"\n{'ALL PASS' if not t.FAIL else str(len(t.FAIL)) + ' FAILED: ' + ', '.join(t.FAIL)}")
sys.exit(1 if t.FAIL else 0)
