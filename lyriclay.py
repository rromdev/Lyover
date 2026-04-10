#!/usr/bin/env python3
# LyricLay — Entry Point
"""
Uso:
    python lyriclay.py

Requiere:
    - Windows 10 1809+
    - Python 3.11+
    - pip install -r requirements.txt
"""

import sys
import os
from pathlib import Path

# Asegurar que src/ está en el path
sys.path.insert(0, str(Path(__file__).parent))

if __name__ == "__main__":
    from src import main
    main()
