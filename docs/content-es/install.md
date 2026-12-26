# Instalando *VisionSet

Un *VisionSet la rueda incluye la Pitón *SDK, RESTO *API, CLI, *MCP servidor, y aplicación de navegador compilado. La
base instala Pitón de necesidades 3.11 o más nuevo y espacio de disco para el *workspace base de datos y almacenó copias
de vuestras ventajas. Uso un navegador para abrir la aplicación o vídeo de importación. El envase *classifiers Pitón
de lista 3.11 a 3.15. Pitón 3.15 está construido e instalado por CI  trabajo de rueda sólo. La prueba llena *suite carreras encima
un intérprete, y el *`mlflow` el extra no instala encima 3.15; ver el
[apoyo *matrix](support-matrix.md#platforms-and-runtimes).

## Instala

Instalar la emisión publicada de [*PyPI](https://pypi.org/project/visionset/):

```bash
uv tool install visionset
```

Para instalar a un entorno de Pitón activo, uso *`python -m pip install visionset`.

Esta documentación sigue *`main`, el cual incluye cambios después de la emisión publicada. Para utilizar las
características documentaron aquí, complexión la rueda del actual *checkout. La complexión de fuente también necesita
*`uv`, *pnpm, y la versión de Nodo en [*`.nvmrc`](../../.nvmrc).

```bash
git clone https://github.com/Robomous/VisionSet
cd VisionSet
uv sync --locked
bash scripts/build_dist.sh
uv tool install --reinstall dist/visionset-*.whl
```

El [complexión *script](../../scripts/build_dist.sh) instala el *frontend dependencias del *lockfile (*`pnpm install --frozen-lockfile`, no-interactivos), compila y fardos la aplicación de navegador antes de construir
la rueda de Pitón. Un sencillo *`pip install git+https://github.com/Robomous/VisionSet`, o un instalar
directamente del *checkout sin el guión de complexión, tiene **ninguna aplicación de navegador**: el *SDK, CLI, RESTO *API
y *MCP obra de servidor, pero *`/app/` respuestas una página que dice la aplicación no es *bundled, y *`visionset server`
registros igual en *startup. Ver el [complexión de distribución *guide](../../CONTRIBUTING.md#building-the-distribution).

## Lo comprueba

```bash
visionset --version
visionset format list
```

*`format list` Lee puntos de entrada instalada, incluyendo cualquier tercer-formatos de fiesta  has instalado.
Para ver los objetivos de formación disponibles, corridos *`visionset target list`.

## Vídeo, y donde  está descodificado

Importación de vídeo en el navegador utiliza *WebCodecs. *VisionSet Envía el seleccionó marcos y su
*provenance al servidor, mientras las estancias de clip originales en el navegador. Soportado *codecs depender
en el navegador y #programa. Ve [*ingest](ingest.md#in-the-browser).

El CLI, *MCP y el RESTO puede también *ingest un clip en el servidor, descodificando con un *FFmpeg 6.1 o más nuevo
que te instalas. *VisionSet Nunca fardos o lo instala, y la importación de navegador necesita
ninguno de él. Ve [servidor-vídeo de lado *ingest](ingest.md#server-side-video-ingest).

## Corriendo un modelo en esta máquina

La inferencia *runtime para un *`local` la conexión es parte  del mismo *`visionset` instala, tan
*`uv tool install visionset` o *`python -m pip install visionset` es todo allí es: ningún extra de nombrar.
 Trae *PyTorch y Transformadores donde un soportados *stack existe (*CPython encima Linux *x86_64 y
*aarch64, Windows *AMD64 y *macOS encima Silicio de Manzana) y es *skipped en otro lugar. Nada instala en
*startup y ningún peso venido con él.

Plan para la medida. Encima Linux *x86_64 el *PyPI fardos de rueda de la linterna *CUDA: sobre un 3 *GB descarga y
5.5 *GB instalado. En Ventanas *PyPI  la linterna es *CPU-único (aproximadamente 127 MB), y un *CUDA la complexión necesita el
*PyTorch índice de envase, el cual un sencillo *`pip install visionset` no selecciona
([*CUDA en *Windows](#cuda-on-windows)). Encima *macOS el *resolver puede escoger una linterna más vieja que encima
Linux (2.11.0 en *macOS más viejo que 14, donde la linterna más nueva no tiene ninguna rueda), y carreras de Silicio de la Manzana
en *`mps`. *macOS *Intel (*x86_64), Ventanas encima BRAZO
y *PyPy coger el producto de base: el instalar tiene éxito sin el *runtime, la inferencia local está rechazada
con un error escrito, y marcaje manual, el *SDK, RESTO, CLI y *MCP operaciones que necesidad ningún modelo,
conexiones de HTTP y el en-modelo de navegador todos obran.

El *runtime requiere linterna 2.10 o más nuevo (2.14.*x Excluido) y transformadores 5.17 o más nuevos; las
razones son en [el *floors](inference.md#checked-before-anything-costs). Una máquina cuya rueda
de linterna más nueva es más vieja que aquello no puede instalar el *runtime.

**El instalar falla, más que *skipping el *runtime, en #programa que partido los marcadores pero
tener ninguna rueda de linterna:** *musl-Linux basado en *x86_64 y *aarch64, Linux con *glibc más viejo que 2.28
(*x86_64 incluido, ahora que el piso de linterna es 2.10; una linterna más vieja utilizó para resolver allí), y
32-mordió *CPython en un 64-mordió Ventanas *kernel. Un marcador no puede nombrar estos, tan *`pip install visionset`
allí parones sin distribución de emparejar para *`torch`. Windows *ARM64, *macOS *Intel, *PyPy, otro *CPU
las arquitecturas y La Pitón más viejas que 3.11 está excluido por sus marcadores y coger el producto de base.
Libre-roscado *CPython no es en esta lista: el *resolver encuentra una rueda de linterna para él. En las
#programa que falla, con *uv, instala sin el *runtime por primordial sus envases fuera de la
resolución:

```bash
printf "%s; python_version < '0'\n" torch torchvision transformers accelerate huggingface-hub > without-runtime.txt
uv pip install --override without-runtime.txt visionset
```

Aquello da el producto de base y la negativa escrita para un modelo local.  Estuvo comprobado en *glibc Linux
*x86_64 con el *override estando en para una rueda desaparecida, no en *musl o en el otro afectó
#programa ellos; *`pip` tiene no bandera equivalente, tan  hay no soportado *`pip` orden para
estas #programa. Ve
[la #programa *table](support-matrix.md#local-inference-by-platform) para qué está verificado, y
[por qué un más viejo *PyTorch no es embarcado para *Intel *Macs](architecture/decisions/local-inference-ships-by-default-and-is-assessed-before-it-runs.md#the-legacy-runtime-was-investigated-and-is-not-shipped).

### *CUDA En Ventanas

*PyPI  linterna de Windows y *torchvision es *CPU-único, así que un sencillo *`pip install visionset` modelos de carreras
en el *CPU. Para utilizar un *NVIDIA *GPU, mantiene uno *VisionSet distribución e instalar linterna y
*torchvision de un *PyTorch *CUDA índice primero, en el mismo entorno virtual, entonces instalar
*VisionSet, el cual reutilizaciones les: su *`torch>=2.10` el requisito acepta una versión local como
*`2.15.0+cu132`.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu130
pip install visionset
```

Instala *torchvision del mismo índice como linterna: un *torchvision instalado después de *PyPI es
el *CPU complexión. Elegir el sabor (*`cu130` encima) vuestros apoyos de #motor: *CUDA 13.*x Las complexiones necesitan un
*NVIDIA #motor 580 o más nuevo, y *CUDA 12.*x Las complexiones corridas en una #motor 525 o más nuevo bajo *CUDA
compatibilidaddeversión menor, con algunas características limitaron. Qué sabores llevan qué cambios de
versión de la linterna; el *pip el ejemplo clava el sabor, tan *`pip` toma la linterna más nueva que el sabor tiene.

Un un-disparó *`pip install visionset --extra-index-url https://download.pytorch.org/whl/cu132` elige
el *CUDA complexión sólo para el sabor que lleva la linterna más nueva (*`cu132` cuándo esto estuvo
escrito). Los otros sabores carecen de que versión, tan *pip silenciosamente instala el *CPU linterna de *PyPI.
Preferir los dos pasos encima.

Con *uv, el *backend la opción redirige linterna única y sus compañeros y deja cada otro
envase en *PyPI:

```powershell
uv venv --python 3.12
.\.venv\Scripts\Activate.ps1
uv pip install visionset --torch-backend cu130    # or: --torch-backend auto
uv tool install visionset --torch-backend cu130   # or: auto
```

*`auto` Lee la #motor instalada y caídas atrás al *CPU complexión sin un *GPU. Si
*`uv tool upgrade` mantiene el escogido *backend no es verificado. Un *CUDA rueda de linterna es aproximadamente 2 *GB.

Control el resultado con *`visionset inference providers` (su línea de aparatos tendría que listar *`cuda`) y
*`python -c "import torch; print(torch.cuda.is_available())"`.

Esta receta estuvo comprobada por resolver el instala contra los índices de envase reales. No fue corrido
 en hardware de Ventanas, así que  es *unverified allí. Si ya diriges linterna tú, por ejemplo
 en un *conda entorno o un existiendo entorno virtual, una linterna instalada que cumple
los pisos es *reused; un más viejo uno es *upgraded por *pip, o rechazado en *runtime cuándo algo para
el *upgrade.

### Licencias del *CUDA bibliotecas

Encima Linux, *`pip install visionset` también instala *PyTorch  *CUDA *runtime ruedas
(*`nvidia-*`, *`cuda-toolkit`) de *PyPI.  Son *NVIDIA software propietario bajo *NVIDIA  plazos
de licencia propia, embarcados dentro de cada rueda, el cual  aceptas por instalarles. *VisionSet  No
fardo o redistribuirles: su rueda y distribución de fuente contienen ninguno, y *pip *fetches les
de *PyPI recto a vuestra máquina. *VisionSet Publica no *Docker imagen; el *Docker las limas en
el repositorio son para desarrollo y complexión localmente. El campo de licencia de un envase es su reclamación propia,
y el *metadata y la lima dentro de una rueda  no siempre acuerda, así que leído la lima de licencia en la
rueda  instalas. Esto no es asesoría jurídica.

*`pip install "visionset[local-inference]"`, la orden las emisiones más viejas imprimieron, obras quietas como un
alias vacío. Para restaurar un averiado *runtime, corrido *`python -m pip install --upgrade visionset`.

Uso *`visionset inference download CONNECTION` a *fetch los pesos para una conexión configurada. Los pesos van al
 estándares *Hugging Cara *cache del usuario que corre *VisionSet (*`HF_HUB_CACHE`, *`HF_HOME`, o
*`~/.cache/huggingface`), nunca al *workspace, así que cada *workspace en la máquina comparte una copia
y un segundo *workspace clavado a los mismos conjuntos de modelo arriba sin descargarlo otra vez. Ve
[*inference](inference.md) para configuración de modelo, inferencia de navegador, y conexiones de HTTP.

Antes de cualquier descarga, carga o trabajo, *VisionSet controles esta máquina  *runtime y residuos con un error
escrito si no puede correr el modelo ([qué es *checked](inference.md#checked-before-anything-costs));
*`visionset inference providers` espectáculos el veredicto para cada modelo comisariado. Todo exterior
sugiriendo, *pre-marcaje y descargando los pesos obra a toda costa, incluyendo marcaje a mano.
Sólo la descarga necesita la red: una vez los pesos son en el *cache, carga leído lo y no logra
 el *hub, y una conexión puede ser puesta arriba de off-line de un completo *snapshot ya *cached
([*fetching *weights](inference.md#fetching-weights)). Un copiado o restaurado *workspace lleva sus
conexiones' revisión y modelo clavados, no los pesos: en otra máquina, puesto cada cual uno arriba otra vez. Modelos detrás de una puerta
de acceso, como SAM 3, también necesitar un *`HF_TOKEN` ([*details](inference.md#fetching-weights)).

*RTMPose, el posa modelo, carreras en *ONNX *Runtime y necesita el optar-en *`onnx` extra, el cual clava
*`onnxruntime` 1.29.0 para el *CPU: *`python -m pip install 'visionset[onnx]'`. Para un *NVIDIA *GPU
reemplaza él con *`onnxruntime-gpu` en la misma versión; ambas ruedas instaladas juntos está rechazado como
*`BROKEN_RUNTIME_DEPENDENCY`, y tampoco tan *`LOCAL_INFERENCE_UNAVAILABLE`. Cada otro modelo necesita
no extra ([*limits](limitations.md#models)).

## Grabando carreras en *MLflow

Siguiendo es opcional y fuera por *default. Para  utilizarlo, instalar el *`mlflow` extra en el mismo
entorno como *VisionSet, entonces girarlo encima; la base instala nunca importa el cliente:

```bash
python -m pip install 'visionset[mlflow]'
```

El extra requiere *`mlflow-skinny` 3.18.0 o más nuevo. Ve [experimento *tracking](tracking.md) para
girarlo encima, el soportado *setups y qué está enviado.

## Extras opcionales, para comprobar exportaciones

Los colaboradores pueden utilizar el *`yolo`, *`coco` y *`mot` grupos de dependencia para comprobar exportaciones con
*Ultralytics, *pycocotools y *motmetrics, en las versiones *`uv.lock` alfileres
([qué cada lector *checks](examples.md#what-each-reader-checks) les lista). Esto es el
*`format-smoke` CI trabajo y un conjunto de *pytest limas, no un *`visionset` orden. Ve
[reproduciendo el *evidence](examples.md#reproduce-the-independent-consumer-evidence) para las
órdenes y lo que cada controles de lector.

## Dónde vuestro dato va

Crear un *workspace, entonces empezar el servidor de aquel directorio:

```bash
visionset init ~/datasets/road-signs
cd ~/datasets/road-signs
visionset server
```

Abierto *`http://127.0.0.1:8000/app`. El *workspace controles *`visionset.db` para *metadata y *`blobs/` para
contenido-medios de comunicación dirigidos. *VisionSet Crea directorios adicionales para carga y exportaciones como
necesitó; pesos de modelo están mantenidos exteriores lo, en vuestro *Hugging Cara *cache. Ve [*workspaces](workspaces.md) para el diseño lleno y qué *VisionSet resuelve
*`--workspace`, *`VISIONSET_WORKSPACE`, y el directorio laborable.

## *Upgrading

Parón el servidor, entonces *upgrade con *`python -m pip install --upgrade visionset`. El primer
tiempo un más nuevo *VisionSet abre un *workspace escrito por un más viejo un,  comprueba en una copia provisional
que el *workspace puede ser *upgraded, lo recula arriba a
*`backups/pre-migration-v<old>-to-v<new>-<time>-<suffix>/`, y entonces emigra él en sitio; el más viejo
*VisionSet ya no puede abrir el emigrado *workspace, pero  puede abrir aquella copia de seguridad una vez restauró.
*Workspaces Escrito por 0.0.1*b1 a 0.0.1*b6, 0.1.0, 0.2.0 y 0.3.0 está probado a *upgrade.

Para mantener una copia en otro disco también, corrido *`visionset workspace backup DEST` después de instalar la
versión nueva y antes de que cualquier cosa abre el *workspace: *`workspace backup` no abre o emigrarlo
, y complexiones antes de esta orden existida no lo tiene. Rodando un *upgrade atrás, y qué para hacer
cuando la versión nueva rechaza un *workspace, es en [Recuperando un *workspace](recovery.md#upgrading).

## Luego

- [Crea vuestro primer *dataset](tutorial.md).
- [Uso la orden *line](cli.md).
- [Configura un *MCP *client](mcp.md).
