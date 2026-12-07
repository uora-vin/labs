"""Делает модули проекта (life.py, storage.py) видимыми для тестов."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
