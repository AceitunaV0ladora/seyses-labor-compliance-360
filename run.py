"""Direct launcher for SEYSES Labor Compliance 360 (can be run from any working directory)."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.server import main

if __name__ == "__main__":
    main()
