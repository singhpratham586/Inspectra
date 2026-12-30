"""Single same-origin ASGI function on Vercel. Keep the SPA static at the edge."""
import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("INSPECTRA_HOME", "/tmp/inspectra")

from services.api.main import app  # noqa: E402

__all__ = ["app"]
