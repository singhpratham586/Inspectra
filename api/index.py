"""Single same-origin ASGI function on Vercel. Keep the SPA static at the edge."""

import os

for name in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[name] = "1"
os.environ.setdefault("INSPECTRA_HOME", "/tmp/inspectra")

from services.api.main import app

__all__ = ["app"]
