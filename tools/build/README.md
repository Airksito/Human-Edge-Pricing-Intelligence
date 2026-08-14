# tools/build — construcción del ejecutable de Windows

Todo lo necesario para convertir el código fuente en `dist\HE\HE.exe`.
Nada de esta carpeta se usa en tiempo de ejecución.

## Uso

Desde Windows, doble clic en `build.bat` (o desde una consola, en cualquier
directorio — el script se sitúa solo en la raíz del proyecto):

```
tools\build\build.bat
```

| Opción | Para qué |
|---|---|
| `--python "C:\ruta\python.exe"` | Forzar el intérprete cuando la detección automática no lo encuentra |
| `--skip-deps` | No tocar pip (útil si la red bloquea PyPI y ya está todo instalado) |
| `--clean` | Reconstrucción total, ignorando la caché de PyInstaller |

El resultado es una **carpeta**, no un archivo suelto: `dist\HE\` contiene
`HE.exe` más `_internal\`. Se distribuye comprimiendo la carpeta entera en un
ZIP — `HE.exe` no funciona separado de `_internal\`.

## Qué hace, en 4 pasos

1. **Elegir Python.** Busca un 3.11–3.14 de 64 bits: primero con el lanzador
   `py`, luego en el `PATH`, y por último en las rutas de instalación
   habituales de python.org (el instalador deja el intérprete fuera del `PATH`
   si no se marca *"Add python.exe to PATH"*, y ese era el motivo más común de
   que la construcción no arrancara). Si aun así no aparece, `--python` acepta
   la ruta a mano.
2. **Crear `.venv\`** en la raíz del proyecto, si no existe.
3. **Instalar dependencias** con pip, fijando versiones con
   `constraints-build.txt`. Antes exporta los certificados raíz en los que
   Windows ya confía y se los pasa a pip vía `PIP_CERT`: sin eso, una red
   corporativa con inspección TLS (Netskope, Zscaler) rompe la descarga.
4. **Empaquetar** con PyInstaller usando `HE.spec`.

Si un paso falla, se imprime el error real de pip o de PyInstaller y debajo qué
hacer con ese error concreto. `dist\` no se borra hasta que el nuevo
empaquetado termina bien, así que una construcción fallida no te deja sin la
versión anterior.

## Archivos

| Archivo | Qué es |
|---|---|
| `build.bat` | El proceso completo. Único punto de entrada. |
| `HE.spec` | Receta de PyInstaller: qué se empaqueta y cómo. |
| `constraints-build.txt` | Versiones exactas, para que el mismo commit produzca el mismo `.exe` meses después. |
| `requirements-build.txt` | Dependencias que sólo hacen falta para construir. |

## Rango de Python

**3.11 a 3.14**, 64 bits. Un solo conjunto de pines cubre todo el rango: numpy,
scipy, pandas y scikit-learn publican ruedas `cp311`–`cp314` en las versiones
fijadas.

El piso lo marcan las dependencias, no un capricho: `numpy 2.5` y `scipy 1.18`
exigen Python ≥ 3.12, por lo que quedan fijados en `2.4.6` y `1.17.1`, las
últimas que aún publican ruedas para 3.11. Si algún día se sube ese pin, 3.11
deja de funcionar y hay que subir también el piso en `build.bat` (`PYMIN`),
en `run.bat` y en los tests.

Los contratos de esta carpeta están cubiertos por `tests/test_build_config.py`,
que corre en cualquier sistema operativo porque sólo lee archivos.

## Nota

PyInstaller no hace compilación cruzada: el `.exe` **sólo** puede generarse
desde Windows. Desde macOS o Linux se puede validar el `.spec` (análisis,
imports y recursos empaquetados), pero no producir el ejecutable final.
