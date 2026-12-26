# Instalar VisionSet

El paquete wheel de VisionSet incluye el SDK de Python, la API REST, la CLI, el servidor MCP y la
aplicación web compilada. La instalación base requiere Python 3.11 o posterior y espacio para
la base de datos del workspace y las copias de tus activos. Usa un navegador para abrir la
aplicación o importar video. El paquete declara compatibilidad con Python 3.11 a 3.15. En Python
3.15, CI solo compila e instala el wheel y el extra `mlflow` no se puede instalar. La suite
completa se ejecuta en una sola versión de Python. Consulta la
[matriz de compatibilidad](support-matrix.md#platforms-and-runtimes).

## Instalación

Instala la release publicada en [PyPI](https://pypi.org/project/visionset/):

```bash
uv tool install visionset
```

Para instalar en un entorno de Python activo, usa `python -m pip install visionset`.

Esta documentación sigue la rama `main`, que incluye cambios posteriores a la última release.
Para usar esas funciones, compila el wheel desde tu checkout. Necesitas `uv`, pnpm y la
versión de Node indicada en [`.nvmrc`](../../.nvmrc).

```bash
git clone https://github.com/Robomous/VisionSet
cd VisionSet
uv sync --locked
bash scripts/build_dist.sh
uv tool install --reinstall dist/visionset-*.whl
```

El [script de compilación](../../scripts/build_dist.sh) instala las dependencias del frontend
desde el lockfile con `pnpm install --frozen-lockfile`, sin interacción. Después compila y
empaqueta la aplicación web antes de generar el wheel. Si instalas con
`pip install git+https://github.com/Robomous/VisionSet` o directamente desde el checkout sin
usar el script, podrás usar el SDK, la CLI, la API REST y el servidor MCP. Al abrir `/app/`
verás un aviso de que la aplicación web no está incluida. `visionset server` también lo
registra al iniciar. Consulta la [guía de compilación](../../CONTRIBUTING.md#building-the-distribution).

## Verificar la instalación

```bash
visionset --version
visionset format list
```

`format list` lee los puntos de entrada instalados, incluidos los formatos de terceros.
Para ver los destinos de entrenamiento disponibles, ejecuta `visionset target list`.

## Dónde se decodifica el video

La importación desde el navegador usa WebCodecs. VisionSet envía al servidor los fotogramas
seleccionados y su procedencia, y conserva el video original en el navegador. Los códecs
disponibles dependen del navegador y la plataforma. Consulta la
[ingesta desde el navegador](ingest.md#in-the-browser).

La CLI, MCP y la API REST también pueden importar el clip en el servidor. Para ello, instala
FFmpeg 6.1 o posterior. VisionSet no incluye ni instala FFmpeg, y el navegador no lo necesita.
Consulta la [ingesta de video en el servidor](ingest.md#server-side-video-ingest).

## Ejecutar un modelo local

El runtime de inferencia para conexiones `local` viene con la instalación de `visionset`.
Puedes usar `uv tool install visionset` o `python -m pip install visionset` sin indicar un extra.
La instalación incluye PyTorch y Transformers cuando hay soporte para el entorno: CPython en
Linux x86_64 y aarch64, Windows AMD64 y macOS con Apple Silicon. En otros entornos se omite
el runtime. La aplicación no instala dependencias al iniciar y los pesos se descargan por separado.

En Linux x86_64, el wheel de torch de PyPI incluye CUDA: descarga unos 3 GB y ocupa unos
5.5 GB instalado. En Windows, el wheel de PyPI solo admite CPU y pesa unos 127 MB. Para CUDA
necesitas elegir el índice de paquetes de PyTorch. Consulta [CUDA en Windows](#cuda-on-windows).
En macOS anterior a 14, el resolvedor puede elegir torch 2.11.0 porque las versiones más recientes
no tienen un wheel compatible. Apple Silicon usa `mps`. En Mac con Intel, Windows ARM y PyPy se
instala el producto base. La inferencia local devuelve un error con código definido. El
etiquetado manual y las operaciones del SDK, REST, CLI y MCP que no requieren un modelo
siguen disponibles, al igual que las conexiones HTTP y los modelos que se ejecutan en el navegador.

El runtime requiere torch 2.10 o posterior, excepto 2.14.x, y transformers 5.17 o posterior.
Consulta los [requisitos del runtime](inference.md#checked-before-anything-costs). Si el wheel
más reciente para tu equipo es anterior a esos mínimos, no puedes instalar el runtime.

La instalación falla en plataformas que coinciden con los marcadores de dependencias para
torch pero no tienen un wheel compatible: Linux con musl en x86_64 o aarch64, Linux con glibc
anterior a 2.28 (incluido x86_64 desde que el mínimo de torch es 2.10) y CPython de 32 bits en
Windows de 64 bits. En esos entornos, `pip install visionset` no encuentra una distribución
compatible de `torch`. Los marcadores excluyen Windows ARM64, macOS Intel, PyPy, otras
arquitecturas y versiones de Python anteriores a 3.11 de las dependencias del runtime.
CPython sin GIL sí tiene un wheel de torch. Para instalar con uv sin el runtime en una de las
plataformas donde falla la instalación, excluye sus paquetes de la resolución:

```bash
printf "%s; python_version < '0'\n" torch torchvision transformers accelerate huggingface-hub > without-runtime.txt
uv pip install --override without-runtime.txt visionset
```

Este comando instala el producto base y las solicitudes de inferencia local devuelven el error
correspondiente. Se verificó en Linux x86_64 con glibc, simulando con el override la ausencia
del wheel. En musl y las otras plataformas afectadas queda pendiente la verificación.
`pip` carece de una opción equivalente. Consulta la [tabla por plataforma](support-matrix.md#local-inference-by-platform)
y [por qué no se incluye un PyTorch anterior para Mac con Intel](architecture/decisions/local-inference-ships-by-default-and-is-assessed-before-it-runs.md#the-legacy-runtime-was-investigated-and-is-not-shipped).

### CUDA en Windows

Los wheels de torch y torchvision de PyPI para Windows solo admiten CPU. Para usar una GPU
NVIDIA, instala primero torch y torchvision desde un índice CUDA de PyTorch. En ese mismo
entorno virtual, instala VisionSet. El requisito `torch>=2.10` acepta versiones con un
identificador local, como `2.15.0+cu132`.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu130
pip install visionset
```

Instala torchvision desde el mismo índice que torch. El wheel de torchvision de PyPI solo
admite CPU. Elige la variante que admita tu controlador (`cu130` en el ejemplo). CUDA 13.x
requiere un controlador NVIDIA 580 o posterior. Las builds de CUDA 12.x funcionan con un
controlador 525 o posterior mediante la compatibilidad entre versiones menores de CUDA, con
algunas restricciones. El comando fija la variante y `pip` elige la versión más reciente de
torch disponible en ese índice.

El comando `pip install visionset --extra-index-url https://download.pytorch.org/whl/cu132`
elige CUDA solo si ese índice ofrece la versión más reciente de torch. Para las demás
variantes, `pip` puede instalar la build de CPU de PyPI sin aviso. Usa los dos pasos anteriores.

Con uv, `--torch-backend` cambia el índice de torch y sus paquetes asociados. Los demás
paquetes siguen instalándose desde PyPI:

```powershell
uv venv --python 3.12
.\.venv\Scripts\Activate.ps1
uv pip install visionset --torch-backend cu130    # or: --torch-backend auto
uv tool install visionset --torch-backend cu130   # or: auto
```

`auto` detecta el controlador y usa la build de CPU si no encuentra una GPU. Está pendiente
verificar si `uv tool upgrade` conserva el backend elegido. Un wheel de torch con CUDA ocupa
alrededor de 2 GB.

Verifica la instalación con `visionset inference providers` (la lista de dispositivos debe
incluir `cuda`) y `python -c "import torch; print(torch.cuda.is_available())"`.

La resolución de dependencias se verificó contra los índices reales. La ejecución en hardware
Windows queda pendiente de verificación. Si administras torch en un entorno virtual existente
o en conda, se reutiliza la versión instalada si cumple los mínimos. Si es anterior, `pip`
la actualiza. Si algo impide la actualización, la inferencia local se rechaza al ejecutarse.

### Licencias de las bibliotecas CUDA

En Linux, `pip install visionset` también instala desde PyPI los wheels de CUDA de PyTorch
(`nvidia-*` y `cuda-toolkit`). Son software propietario de NVIDIA y se rigen por los términos
incluidos en cada wheel. El wheel y la distribución fuente de VisionSet no incluyen esas
bibliotecas. `pip` las descarga desde PyPI. Los archivos de Docker del repositorio son para
compilaciones locales de desarrollo. Consulta el archivo de licencia del wheel que instales:
los metadatos del paquete y ese archivo pueden diferir.

El comando `pip install "visionset[local-inference]"` de releases anteriores sigue funcionando
como alias vacío. Para reparar el runtime, ejecuta `python -m pip install --upgrade visionset`.

Usa `visionset inference download CONNECTION` para descargar los pesos de una conexión
configurada. VisionSet los guarda en el caché de Hugging Face del usuario que lo ejecuta
(`HF_HUB_CACHE`, `HF_HOME` o `~/.cache/huggingface`). Todos los workspaces del equipo
pueden reutilizar esa copia si usan la misma revisión del modelo. Consulta
[inferencia](inference.md) para configurar modelos locales, del navegador o mediante HTTP.

Antes de descargar, cargar o ejecutar un modelo, VisionSet
[verifica el runtime](inference.md#checked-before-anything-costs) y devuelve un error si el
equipo no puede ejecutarlo. `visionset inference providers` muestra el resultado por modelo.
Las funciones que no requieren pesos, incluido el etiquetado manual, siguen disponibles.
Solo la descarga requiere conexión a la red. Si el caché contiene el snapshot completo,
puedes preparar y usar la conexión sin conexión a internet. Una copia o restauración del
workspace conserva la revisión y el identificador del modelo, así que en otro equipo debes
preparar la conexión de nuevo. Los modelos con acceso restringido, como SAM 3, también
requieren `HF_TOKEN`. Consulta [descargar pesos](inference.md#fetching-weights).

RTMPose usa ONNX Runtime y requiere el extra opcional `onnx`, que fija `onnxruntime` 1.29.0
para CPU. Instálalo con `python -m pip install 'visionset[onnx]'`. Para una GPU NVIDIA,
sustituye ese paquete por `onnxruntime-gpu` en la misma versión. Si instalas ambos, VisionSet
devuelve `BROKEN_RUNTIME_DEPENDENCY`. Si falta el runtime, devuelve
`LOCAL_INFERENCE_UNAVAILABLE`. Los otros modelos no requieren extras. Consulta
[limitaciones de los modelos](limitations.md#models).

## Registrar ejecuciones en MLflow

El seguimiento es opcional y está desactivado de forma predeterminada. Para habilitarlo,
instala el extra `mlflow` en el mismo entorno que VisionSet:

```bash
python -m pip install 'visionset[mlflow]'
```

El extra requiere `mlflow-skinny` 3.18.0 o posterior. La guía de
[seguimiento de experimentos](tracking.md) explica cómo activarlo, qué configuraciones
admite y qué datos envía. La instalación base no importa el cliente.

## Dependencias opcionales para verificar exportaciones

Si contribuyes al proyecto, puedes usar los grupos `yolo`, `coco` y `mot` para verificar
exportaciones con Ultralytics, pycocotools y motmetrics, respectivamente. Las versiones están
fijadas en `uv.lock`. CI usa el job `format-smoke` y pruebas de pytest para esta tarea.
Consulta [qué verifica cada lector](examples.md#what-each-reader-checks) y
[cómo reproducir las verificaciones](examples.md#reproduce-the-independent-consumer-evidence).

## Dónde se guardan los datos

Crea un workspace y ejecuta el servidor desde ese directorio:

```bash
visionset init ~/datasets/road-signs
cd ~/datasets/road-signs
visionset server
```

Abre `http://127.0.0.1:8000/app`. El workspace guarda los metadatos en `visionset.db`
y los archivos multimedia en `blobs/`, identificados por su contenido. VisionSet crea
directorios de carga y exportación según sea necesario. Los pesos de modelos se guardan
en tu caché de Hugging Face. Consulta [workspaces](workspaces.md) para conocer la estructura
completa y cómo se resuelven `--workspace`, `VISIONSET_WORKSPACE` y el directorio actual.

## Actualizar VisionSet

Detén el servidor y ejecuta `python -m pip install --upgrade visionset`. La primera vez que
la nueva versión abre un workspace de una versión anterior, prueba la migración sobre una
copia temporal. Después crea una copia de seguridad en
`backups/pre-migration-v<old>-to-v<new>-<time>-<suffix>/` y migra el workspace en el mismo
directorio. La versión anterior solo puede abrir el workspace si restauras esa copia.
Se verifica la actualización de workspaces creados con las versiones 0.0.1b1 a 0.0.1b6, 0.1.0,
0.2.0 y 0.3.0.

Si también quieres guardar una copia en otro disco, ejecuta `visionset workspace backup DEST`
después de instalar la versión nueva y antes de abrir el workspace. Ese comando no abre ni
migra el workspace y solo está disponible a partir de las versiones que lo incluyen.
Consulta [recuperar un workspace](recovery.md#upgrading) para revertir una actualización o
resolver un rechazo de migración.

## Siguientes pasos

- [Crea tu primer dataset](tutorial.md).
- [Usa la línea de comandos](cli.md).
- [Configura un cliente MCP](mcp.md).
