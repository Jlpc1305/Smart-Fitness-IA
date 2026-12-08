"""Configuracion de pytest para el modulo ML.

Anade a sys.path la raiz del repositorio (para importar ``ml``), la raiz del
modulo ML y la carpeta de pruebas (para ``_helpers``). No importa torch,
sklearn ni mediapipe.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ML_ROOT = HERE.parent
PROJECT_ROOT = ML_ROOT.parent

for path in (str(PROJECT_ROOT), str(ML_ROOT), str(HERE)):
    if path not in sys.path:
        sys.path.insert(0, path)
