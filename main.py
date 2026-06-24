"""Entrada compatible para Uvicorn y ejecución local.

La composición real de la aplicación vive en :mod:`kyo.bootstrap`.
"""

from kyo.bootstrap import app


if __name__ == "__main__":
    import uvicorn

    from kyo import settings

    uvicorn.run("main:app", host="127.0.0.1", port=settings.PORT, reload=False)
