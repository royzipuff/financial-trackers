"""Bank Hapoalim credit-card expenses: snapshot → monthly breakdown + insights."""
import sys
from pathlib import Path

# tools/fx.py (project root, output folders, USD/NIS rate) is shared by every tool.
_TOOLS = str(Path(__file__).resolve().parents[2])
if _TOOLS not in sys.path:
    sys.path.insert(0, _TOOLS)
