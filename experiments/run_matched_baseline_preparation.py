#!/usr/bin/env python3
"""Execute the complete offline matched-v2 stage."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from experiments.lib.matched_cli import main
if __name__ == "__main__":
    raise SystemExit(main(None))
