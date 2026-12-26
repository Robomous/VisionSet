# Conexiones de inferencia

Crea una **conexión** de workspace para ejecutar etiquetado asistido por modelos con un modelo local
o un endpoint HTTP. La conexión identifica un modelo y su revisión. Descarga los pesos locales de
forma explícita cuando quieras usarlos.

El editor de anotaciones también puede ofrecer [inferencia en el navegador](architecture/frontend/browser-inference.md)
cuando la aplicación que lo aloja proporciona un runtime de navegador.

Hoy existen dos tipos:

- **`local`**: pesos que ejecuta esta máquina. Lleva un `device` y una `precision`, y nace
  **sin configurar**, porque los pesos aún no están aquí; o **lista**, configurada sin conexión,
  cuando la caché compartida ya contiene completo su snapshot fijado. La descarga es una acción
  explícita, con el tamaño a la vista antes de que la aceptes.
- **`http`**: un endpoint que responde el contrato de inferencia propio de este proyecto (más
  abajo). Lleva una `endpoint_url` y, cuando el endpoint exige una credencial, el **nombre** de la
  variable de entorno que la contiene (consulta [Autenticarse ante un
  endpoint](#authenticating-to-an-endpoint)). Nace **lista** porque no hay nada que configurar en
  esta máquina, y declara lo que responde una vez que se le ha preguntado a su endpoint (consulta
  [Preguntar a un endpoint qué responde](#asking-an-endpoint-what-it-answers)).

La referencia al modelo es un par: un ID y una **revisión fijada**, ambos obligatorios. Un puntero
móvil no es procedencia: "qué modelo produjo esta etiqueta" no tiene respuesta si la respuesta
nombra algo que el mes que viene significa otra cosa. Los punteros móviles conocidos (`main`,
`master`, `HEAD` y `latest`, sin importar mayúsculas) se rechazan como `INFERENCE_CONNECTION_INVALID`
al escribir una revisión. Ningún otro nombre de rama puede distinguirse de un tag sin preguntar a la
fuente del modelo, así que no se rechaza. Una fila almacenada antes de esta comprobación aún se carga.

Una conexión `local` requiere `device` y `precision`, y una `http` requiere `endpoint_url`. Cada tipo
rechaza los campos del otro. Al escribir la conexión no se comprueba si un dispositivo válido como
`cuda` está presente en esta máquina: eso es un hecho de la máquina en el momento en que el modelo se
ejecuta. En ese momento, un dispositivo que la conexión nombra y que la máquina no tiene se
**rechaza** como `INFERENCE_DEVICE_UNAVAILABLE`, antes de descargar o cargar nada; nada recurre a la
CPU en tu nombre.

```python
from visionset.kernel.domain import ConnectionType
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    connections = InferenceConnectionService(workspace)

    connections.create(
        "local-detector",
        connection_type=ConnectionType.LOCAL,
        model_id="some/model",
        model_revision="abc123",
        device="cuda",
        precision="fp16",  # fp16 needs a cuda device; cpu and mps connections are fp32
    )
    for one in connections.list():
        print(one.name, one.connection_type.value, one.setup_state.value)
```

**En el navegador:** la entrada **Models** de la barra lateral. Consulta *La página Models*
más abajo.

**Por HTTP:** `GET`/`POST /inference/connections`,
`GET`/`PATCH`/`DELETE /inference/connections/{connection_id}` y
`POST /inference/connections/{connection_id}/download`. `PATCH` edita en el lugar y deja intacto lo
que omitas; `DELETE` no pide confirmación, por la razón que se da más abajo; `download` responde
`202` y apunta a una tarea en segundo plano.

## Cada tipo lleva sus propios parámetros, y solo los suyos

Una conexión local necesita un dispositivo y una precisión; una HTTP necesita un endpoint y puede
nombrar una `credential_env`. Las dos mitades de esa regla se aplican: una conexión local tampoco
puede llevar una `endpoint_url` ni una `credential_env`. Una fila con ambas dejaría a un lector
posterior, y a un adaptador posterior, sin forma de saber qué campo creer.

El tipo en sí no puede cambiarse después de la creación. Pasar de `local` a `http` vaciaría todos los
parámetros que lleva la fila y conservaría solo su nombre, lo que es una conexión nueva con un ID
antiguo.

## De dónde provienen los pesos

Una conexión también registra su `origin` (quién publicó los pesos), que es una pregunta distinta de
dónde se ejecuta el modelo (el tipo) y de qué driver lo ejecuta (`provider_id`). Hoy existen tres
valores: `huggingface` para un checkpoint del hub, curado o escrito a mano; `custom` para el propio
del usuario, incluido un endpoint que haya levantado; `robomous` para un modelo del registro de
Robomous. Si se omite al crear, es lo que implica el tipo (`huggingface` para `local`, `custom` para
`http`), y quien llama y sabe más lo declara, en cualquier interfaz. El vocabulario es cerrado, como
el del tipo: lo declara quien llama, así que un cliente debe poder enumerar lo que puede enviar, y
un origen nuevo llega con una versión. Igual que el tipo, no se puede editar después, porque es un
hecho sobre los pesos y los pesos son lo que es una conexión. Es una etiqueta que declara quien
llama, no una procedencia verificada: nada que admita, resuelva o ejecute un modelo la lee. La
página Models marca cada fila según ese valor (consulta [La página
Models](inference-model-reference.md#the-models-page)).

## Ejecutar un modelo aquí

Los dos modos de autoetiquetado (sugerir una forma a partir de un clic y preetiquetar una tarea
según el esquema fijado de su lote, solo con modelos text-detect) están siempre presentes. El runtime
que ejecuta un modelo *en esta máquina* forma parte de la única distribución `visionset`:

```bash
pip install visionset          # or: uv tool install visionset
```

En una máquina con un stack compatible, eso incluye torch, torchvision, transformers, accelerate y
huggingface_hub. Nada se instala al arrancar, ningún peso viene incluido y nada importa el runtime
hasta que se pide un modelo local. El extra `local-inference` que imprimían las versiones anteriores
todavía se resuelve (`pip install "visionset[local-inference]"`), como un alias vacío que no añade
nada. MLflow es el único extra opcional que queda. La decisión está registrada en [La inferencia
local se incluye por defecto y se evalúa antes de
ejecutarse](architecture/decisions/local-inference-ships-by-default-and-is-assessed-before-it-runs.md).

**Tamaño.** En Linux x86_64, el wheel de torch de PyPI incluye CUDA: cerca de 3 GB de descarga y
5.5 GB instalados, medidos. Una instalación en Windows obtiene el torch solo para CPU de PyPI (cerca
de 127 MB); una build con CUDA ahí necesita el índice de paquetes de PyTorch, que un simple
`pip install visionset` no selecciona, así que instala primero torch y torchvision desde ese índice
([instalación](install.md#cuda-on-windows)). macOS en Apple Silicon corre sobre Metal (`mps`) con el
wheel normal, y el resolvedor puede elegir allí un torch más antiguo que en Linux debido al destino
del wheel de macOS. Las bibliotecas CUDA para Linux son paquetes propietarios de NVIDIA, instalados
por tu propio `pip`; consulta [Licencias de las bibliotecas CUDA](install.md#licences-of-the-cuda-libraries).

**Qué máquinas lo reciben.** El runtime se publica y se instala en CPython sobre Linux (x86_64 y
aarch64), Windows (AMD64) y macOS en Apple Silicon (arm64). En macOS Intel (x86_64), Windows en ARM y
PyPy la instalación es el producto base, y un modelo local se rechaza con un error tipado en vez de
fallar a mitad de la ejecución. En Linux basado en musl (Alpine), Linux aarch64 con glibc anterior a
2.28 y Python de 32 bits en un Windows de 64 bits, los marcadores coinciden pero no existe ningún
wheel de torch, así que `pip install visionset` falla por sí mismo; un marcador no puede nombrar esas
plataformas. Con uv, un override que quite los paquetes del runtime instala el producto base
([instalación](install.md#running-a-model-on-this-machine)).
[La matriz de soporte](support-matrix.md#local-inference-by-platform) enumera cada plataforma con lo
que se verificó y lo que no.

### Comprobado antes de que nada cueste

Cada acción local (una sugerencia, un lanzamiento de preetiquetado, una descarga de pesos, una
consulta de tamaño) pregunta primero al runtime de esta máquina y rechaza *antes* de una descarga,
una carga de modelo o de encolar una tarea. Un runtime moderno es torch 2.10 o posterior (se excluye
2.14.x) con transformers 5.17 o posterior. Las comprobaciones se hacen en dos pasos: primero el nivel
del runtime (`require()`) y luego el dispositivo solicitado (`admit()`). Una tercera, sobre los
pesos, rechaza una revisión que no publica ningún archivo safetensors. Los rechazos, cada uno con
detalles estructurados (plataforma, Python, versiones de paquetes, dispositivos disponibles, modelo,
operación, motivo y alternativas), son:

| Código | Qué está mal | Qué hacer |
| --- | --- | --- |
| `LOCAL_INFERENCE_UNAVAILABLE` | Una plataforma compatible sin runtime instalado | `pip install --upgrade visionset` |
| `UNSUPPORTED_PLATFORM` | No se publica runtime para este sistema operativo, arquitectura o Python | Usa una máquina compatible, una conexión http, el modelo en el navegador o etiqueta a mano |
| `UNSUPPORTED_RUNTIME_VERSION` | torch y transformers no son un par compatible | Reinstala VisionSet |
| `BROKEN_RUNTIME_DEPENDENCY` | Un paquete del runtime falta, no se puede importar o tiene una versión incompatible | Reinstala VisionSet |
| `INFERENCE_SECURITY_RESTRICTED` | torch o transformers por debajo del mínimo de seguridad, o una revisión de modelo sin pesos safetensors (`details.reason` es `safetensors_required`) | Ningún modelo local corre en un runtime antiguo: usa otra máquina, una conexión http o el modelo del navegador. Para una revisión sin safetensors, elige otro modelo o revisión |
| `INFERENCE_DEVICE_UNAVAILABLE` | La conexión nombra un dispositivo que esta máquina no tiene | Elige un dispositivo de `available_devices`, o ejecuta en otra parte |

**Un runtime antiguo se rechaza, a propósito.** macOS Intel solo puede llegar a torch 2.2.2. Se
investigó un stack de torch 2.2.2 y transformers 4.57.6: se resuelve en Python 3.11 y 3.12 y ejecuta
SAM 1 en la CPU, pero `pip-audit` lista 24 entradas de avisos de seguridad de torch y 9 de
transformers contra él, incluidas CVE-2025-32434 (`torch.load` ejecuta código incluso con
`weights_only=True`, corregida en torch 2.6) y CVE-2026-24747 (una evasión de `weights_only`,
corregida en 2.10), cargar solo safetensors no vuelve seguro el runtime instalado, y nunca se validó
en hardware Intel. No se distribuye, y cualquier torch por debajo de 2.10 se rechaza como
`INFERENCE_SECURITY_RESTRICTED`.

**Las versiones mínimas.** El runtime requiere torch 2.10 o posterior, excluyendo 2.14.x, y
transformers 5.17 o posterior (`pyproject.toml` también fija como mínimo torchvision 0.25,
huggingface-hub 1.5 y accelerate 1.1). Cada límite responde a un aviso de seguridad publicado:

| Límite | Aviso |
| --- | --- |
| torch 2.10 | CVE-2026-24747, una corrupción del heap en el unpickler de `weights_only`; el mismo mínimo cubre CVE-2025-32434 (corregida en 2.6) |
| torch distinto de 2.14.x | GHSA-v32g-mr63-3j83, el mismo unpickler lee archivos de texto arbitrarios; corregido en 2.15.0 |
| transformers 5.3 y 5.5 | CVE-2026-4372 (por debajo de 5.3) y CVE-2026-5241 (por debajo de 5.5), ejecución de código mediante la configuración de un modelo |
| transformers 5.10 | CVE-2026-9856 (por debajo de 5.10), escritura arbitraria de archivos mediante `save_pretrained` |
| transformers 5.17 | CVE-2026-80047, la primera versión que lleva su corrección |

accelerate tiene CVE-2026-69112, que no tiene versión corregida; no es alcanzable, porque VisionSet
nunca llama a `load_checkpoint_in_model`.

**Solo pesos safetensors.** transformers recurre a `torch.load` en un repositorio que publica solo
pesos basados en pickle, y el ID del modelo es el que nombre la conexión, así que VisionSet cierra
ese camino: una descarga excluye `*.bin`, `*.pt`, `*.pth`, `*.pkl`, `*.ckpt`, `*.onnx` y los demás
formatos que no son safetensors listados en `src/visionset/inference/checkpoints.py`, cada carga pasa
`use_safetensors=True`, y una revisión cuyo listado no tiene `model.safetensors` ni
`model.safetensors.index.json` se rechaza con `INFERENCE_SECURITY_RESTRICTED` (`details.reason`
`safetensors_required`) antes de descargar nada. No queda ningún camino a `torch.load` en la carga
de un modelo.

**Apple Silicon.** VisionSet define `PYTORCH_ENABLE_MPS_FALLBACK=1` al importarse, solo si no está
definida. torch la lee una vez, en `import torch`. Con ella, un operador que Metal no ha implementado
corre en la CPU dentro de una ejecución que permanece en `mps`, y torch advierte una vez por
operador. Exporta `PYTORCH_ENABLE_MPS_FALLBACK=0` antes de arrancar para que un operador así lance un
error. Nombrar un dispositivo que la máquina no tiene nunca se responde con la CPU: se rechaza como
`INFERENCE_DEVICE_UNAVAILABLE`. Nada de esto está verificado en hardware Apple Silicon.

**Lo que la lista te dice primero.** `GET /inference/providers`, `visionset inference providers` y la
herramienta MCP `list_providers` reportan el perfil de runtime de esta máquina (plataforma, Python,
versiones de paquetes, nivel y dispositivos) y, por familia y por modelo curado, si una ejecución
local es compatible aquí y el motivo cuando no lo es, para que un cliente pueda mostrar un rechazo
antes de pedir nada. `--probe-devices` lista los dispositivos: [cómo](cli.md#device-discovery).

Todo lo demás funciona diga lo que diga el runtime: importar, etiquetar a mano, revisión, promoción,
release, exportación, conexiones http y el modelo en el navegador. El servidor, la CLI y MCP
arrancan y se importan sin cargar el runtime (`tests/architecture/test_optional_runtime.py`).

La acción sigue **ofrecida** en una máquina que no puede ejecutarla, deliberadamente. Que esta
instalación tenga runtime o no no es un hecho sobre tu conexión, y un control que desapareciera sin
avisar dejaría el motivo sin dónde mostrarse.

¿Trabajas dentro del stack de desarrollo con Docker? Su imagen de api por defecto lleva el runtime de
CPU. Dos archivos de override seleccionan la variante de forma explícita:

```bash
docker compose -f docker/compose.yaml -f docker/compose.gpu.yaml up --build            # the host's NVIDIA GPU
docker compose -f docker/compose.yaml -f docker/compose.cpu-inference.yaml up --build  # the CPU, named explicitly
```

El primero necesita el NVIDIA Container Toolkit en el host; el segundo no necesita nada además de
Docker. Aquí no se mide ninguna diferencia de velocidad entre ellos. El encabezado de cada archivo
dice el resto, incluido lo que necesita su host. Ambos comparten el `workspace-data/` del stack y su
volumen `hf-cache`, así que cambiar entre ellos, o volver al archivo simple, conserva proyectos,
conexiones y pesos descargados; solo cambia la imagen de api, y `--build` no es opcional en ninguno
de esos cambios. Ese stack es para desarrollo y no cambia nada del wheel anterior.

Los pesos descargados en el stack llegan a la caché estándar de Hugging Face de la api, `HF_HOME` en
`/home/visionset/.cache/huggingface`, que es el volumen `hf-cache` y no `workspace-data/`. `hub/` y
el `visionset-meta/` de VisionSet comparten ese único volumen, los workers de tareas en segundo plano
que arranca la api lo heredan, y sobrevive a `down`, reinicios y reconstrucciones; `down -v` lo
borra, y los pesos se vuelven a descargar en la siguiente configuración. Para usar en su lugar un
directorio del host (tu propia caché de Hugging Face, por ejemplo, para que el stack y una
instalación nativa compartan una sola copia), indícalo antes de `up`:

```bash
printf 'VISIONSET_HF_CACHE=%s\n' "$HOME/.cache/huggingface" >> docker/.env
```

Ese directorio debe poder escribirlo el `VISIONSET_UID` del stack; la api advierte al arrancar cuando
no es así. Ni las imágenes ni el workspace contienen nunca pesos ni un token.

Cada servicio de ese stack corre con la cuenta que lo arrancó y no como root, así que lo que escribe
es tuyo. Eso no afecta el acceso a dispositivos en un host común con una sola GPU, porque el
container toolkit expone los dispositivos NVIDIA a cualquier usuario del contenedor. Cuando un host
los restringe más (MIG, o una distribución que endurece `/dev/nvidia-caps`), `nvidia-smi` dentro del
contenedor es lo que lo indica, y la respuesta es un `group_add:` para el grupo propietario en el
servicio `api` de `docker/compose.gpu.yaml`.

`HF_TOKEN` se reenvía desde quien ejecute `docker compose`, así que descargar pesos que hay que
solicitar (más abajo) funciona igual dentro del stack que fuera de él: expórtalo en la shell desde la
que levantas el stack. Está vacío cuando no tienes ninguno, que es lo que ya espera todo modelo sin
acceso restringido.

## Saber cuánto cuesta una descarga antes de aceptarla

Una decisión cuyo precio no puedes ver no es una decisión, así que el tamaño se puede consultar por
sí solo, antes de descargar nada:

```bash
visionset inference size facebook/sam2.1-hiera-base-plus --revision b7320756a133
```

Imprime el número de bytes en stdout y el número de archivos en stderr, y `--json` entrega el
documento con el que responde la API. Por HTTP es
`GET /inference/download-size?model_id=…&model_revision=…`.

Esto lee el **listado de archivos** del hub que publica (nombres y cantidades de bytes) y no descarga
nada. Recibe un modelo y una revisión en lugar de una conexión, porque el momento en que se quiere la
cifra suele ser el anterior a que exista una conexión; la misma llamada responde para una conexión
que ya la tiene.

**Solo se cuentan los archivos que se descargan.** Una descarga toma los pesos safetensors y la
configuración, y omite todos los demás formatos de pesos (`*.bin`, `*.pt`, `*.onnx` y el resto de
`NOT_FETCHED` en `src/visionset/inference/checkpoints.py`). Un repositorio que publica los mismos
tensores como checkpoint pickle y como safetensors cuesta solo el archivo safetensors, y el tamaño
mostrado es lo que llega a tu disco. Una revisión cuyo tamaño el listado no puede determinar por
completo se rechaza en vez de estimarse, y una revisión sin pesos safetensors se rechaza antes de
cotizar tamaño alguno.

**Lo que ya está aquí no es una descarga.** La respuesta también dice cuánto de esa revisión contiene
ya la caché compartida de Hugging Face de esta máquina (`cached_bytes`, leído del disco en cada
llamada) y cuánto transferiría realmente una descarga (`needed_bytes`, el total menos los bytes en
caché). Una revisión que otro workspace o aplicación ya descargó responde `needed_bytes: 0`, y el
navegador indica entonces que configurarla no descarga nada en lugar de mostrar el tamaño completo
del modelo. Cuando el listado en caché de la propia biblioteca para ese commit
(`trees/<commit>.json`, escrito por cada descarga de snapshot) dimensiona todos los archivos, el
tamaño se lee de él sin usar la red.

Necesita el runtime de inferencia, porque el tamaño se lee con el mismo cliente que haría la
descarga. En una máquina que no puede tenerlo obtienes el rechazo tipado del runtime, antes de que
ninguna solicitud llegue al hub.

## Descargar los pesos

Nada llega en tu nombre: ni al instalar, ni al arrancar, ni de camino a otra cosa. Los pesos llegan
cuando los pides, y pedirlos es una sola acción.

```bash
visionset inference download local-detector
```

Por HTTP es `POST /inference/connections/{id}/download`, que responde `202` con una tarea en segundo
plano y un encabezado `Location` que la nombra: el mismo contrato de lanzar y consultar que usa una
exportación. Consulta `GET /background-jobs/{id}` hasta que `state` sea `succeeded` y luego vuelve a
leer la conexión: su `setup_state` es ahora `ready`.

En la terminal no hay cola a la cual entregar el trabajo, así que el comando **bloquea** y reporta
cada fase en stderr. Interrumpirlo es seguro.

**Dónde quedan.** En la caché estándar de Hugging Face Hub del usuario que ejecuta el servidor o la
CLI, resuelta por el `huggingface_hub` instalado: `HF_HUB_CACHE` si está definida; si no,
`$HF_HOME/hub`; si no, `$XDG_CACHE_HOME/huggingface/hub`; si no, `~/.cache/huggingface/hub`. No se
escribe nada dentro de un workspace. Los workspaces, las conexiones y otras aplicaciones que usan esa
caché comparten una sola copia de una revisión fijada, así que un segundo workspace fijado a ella no
transfiere nada. Un workspace registra el modelo y la revisión que fija una conexión, no los pesos:
en otra máquina, vuelve a configurar allí la conexión.

**Qué se descarga.** El ID del modelo y la **revisión fijada** que lleva la conexión, desde la fuente
original. Nunca un nombre de rama, y nunca un sustituto: una versión fijada que no se resuelve es un
error, porque descargar otra cosa sin avisar produciría pesos cuya identidad la fila describiría mal
a partir de entonces.

**Qué checkpoints ofrecen las listas curadas.** Los ID de repositorio y las revisiones fijadas son
las listas curadas de los módulos `*_provider.py` de los drivers, bajo
`src/visionset/inference/`. La licencia y el acceso son lo que declaraba cada página de modelo de
Hugging Face cuando se escribió esto; el campo de licencia es la declaración de quien publica, no una
revisión legal, y la página propia de cada modelo es la autoridad. La **admisión** es el veredicto
propio de VisionSet sobre si un checkpoint puede ofrecerse, derivado de la evidencia registrada por
separado para el código, los pesos, el modelo base, los datos de entrenamiento, las bibliotecas de
runtime, la redistribución, la procedencia y la integridad; consulta
[admisión de modelos](architecture/backend/model-admission.md). Decide qué se ofrece, nunca qué puede
ejecutarse: una conexión a cualquiera de estos sigue funcionando sea cual sea su veredicto.

| Checkpoint | Repositorio del hub | Revisión fijada | Publicador | Licencia declarada | Acceso | Admisión |
| --- | --- | --- | --- | --- | --- | --- |
| SlimSAM | `Zigeng/SlimSAM-uniform-77` | `79c09c1c` | Un derivado de SAM de otros autores, bajo la cuenta del primer autor; no de Meta | apache-2.0 | Abierto | Admitido |
| SAM 2.1 tiny | `facebook/sam2.1-hiera-tiny` | `de431c40` | Meta | apache-2.0 | Abierto | Admitido |
| SAM 2.1 small | `facebook/sam2.1-hiera-small` | `ee5bba1d` | Meta | apache-2.0 | Abierto | Admitido |
| SAM 2.1 base-plus | `facebook/sam2.1-hiera-base-plus` | `b7320756` | Meta | apache-2.0 | Abierto | Admitido |
| SAM 2.1 large | `facebook/sam2.1-hiera-large` | `665f8e2a` | Meta | apache-2.0 | Abierto | Admitido |
| Grounding DINO tiny | `IDEA-Research/grounding-dino-tiny` | `a2bb814d` | IDEA-Research | apache-2.0 | Abierto | Admitido |
| Grounding DINO base | `IDEA-Research/grounding-dino-base` | `12bdfa31` | IDEA-Research | apache-2.0 | Abierto | Admitido |
| RF-DETR nano | `Roboflow/rf-detr-nano` | `9f201577` | Roboflow | apache-2.0 | Abierto | Admitido |
| RF-DETR small | `Roboflow/rf-detr-small` | `3bdc4650` | Roboflow | apache-2.0 | Abierto | Admitido |
| RF-DETR medium | `Roboflow/rf-detr-medium` | `1b5b6724` | Roboflow | apache-2.0 | Abierto | Admitido |
| RF-DETR large | `Roboflow/rf-detr-large` | `f62f7dd5` | Roboflow | apache-2.0 | Abierto | Admitido |
| RF-DETR-Seg nano | `Roboflow/rf-detr-seg-nano` | `472badbc` | Roboflow | apache-2.0 | Abierto | Admitido |
| RF-DETR-Seg small | `Roboflow/rf-detr-seg-small` | `f4dbd7b1` | Roboflow | apache-2.0 | Abierto | Admitido |
| RF-DETR-Seg medium | `Roboflow/rf-detr-seg-medium` | `f9bac6ed` | Roboflow | apache-2.0 | Abierto | Admitido |
| RF-DETR-Seg large | `Roboflow/rf-detr-seg-large` | `ae012d51` | Roboflow | apache-2.0 | Abierto | Admitido |
| RF-DETR-Seg xlarge | `Roboflow/rf-detr-seg-xlarge` | `f8279a8b` | Roboflow | apache-2.0 | Abierto | Admitido |
| RF-DETR-Seg 2xlarge | `Roboflow/rf-detr-seg-xxlarge` | `4a183fe0` | Roboflow | apache-2.0 | Abierto | Admitido |
| D-FINE small (COCO) | `ustc-community/dfine-small-coco` | `f79e65b5` | University of Science and Technology of China (`ustc-community`) | apache-2.0 | Abierto | Admitido |
| D-FINE medium (COCO) | `ustc-community/dfine-medium-coco` | `4ab9f5e4` | University of Science and Technology of China (`ustc-community`) | apache-2.0 | Abierto | Admitido |
| D-FINE large (COCO) | `ustc-community/dfine-large-coco` | `aa8f8211` | University of Science and Technology of China (`ustc-community`) | apache-2.0 | Abierto | Admitido |
| D-FINE xlarge (COCO) | `ustc-community/dfine-xlarge-coco` | `ea4f6be7` | University of Science and Technology of China (`ustc-community`) | apache-2.0 | Abierto | Admitido |
| SigLIP 2 base | `google/siglip2-base-patch16-224` | `75de2d55` | Google | apache-2.0 | Abierto | Admitido |
| OWLv2 base | `google/owlv2-base-patch16-ensemble` | `cfd3195b` | Google | apache-2.0 | Abierto | Admitido |
| OWL-ViT base | `google/owlvit-base-patch32` | `cbc355fb` | Google | apache-2.0 | Abierto | Admitido |
| UperNet ConvNeXt tiny | `openmmlab/upernet-convnext-tiny` | `876ffc56` | La organización de OpenMMLab en el Hub; ficha y conversión del equipo de Hugging Face | mit | Abierto | Admitido |
| UperNet ConvNeXt base | `openmmlab/upernet-convnext-base` | `13a9c410` | La organización de OpenMMLab en el Hub; ficha y conversión del equipo de Hugging Face | mit | Abierto | Admitido |
| RTMPose-m (COCO, 256 x 192) | `robomous/rtmpose-m-coco-256x192`, no está en el Hub: un archivo ONNX descargado de `models.robomous.ai` | `1a921cb4` | OpenMMLab (`mmpose`); conversión a ONNX de este proyecto | apache-2.0 | Abierto | Admitido |
| TIPSv2 B/14 DPT (depth) | `google/tipsv2-b14-dpt` | `da81b552` | Google | apache-2.0 | Abierto | Admitido |
| SAM 3 | `facebook/sam3` | `3c879f39` | Meta | `other` (la SAM License, según la nota de acceso) | Restringido: solicita acceso y luego define `HF_TOKEN` | Denegado: licencia de los pesos |

Las revisiones se abrevian a ocho caracteres; la conexión lleva el hash completo del commit. Una
licencia en el hub cubre los pesos; el adaptador que los ejecuta es propio de VisionSet. La columna
de admisión aún no se muestra en el formulario de conexión, que lista todas las entradas anteriores.
Una conexión declara con palabras el veredicto para sus pesos exactos (**Admitted**, **Pending
review**, **Not admitted** o **Unreviewed**, con el motivo) en la página Models (una insignia
discreta en la fila para todo lo que no llegue a admitido, la frase en el panel deslizante del
modelo) y en la tarjeta del modelo de la lista de modelos del editor. Los pesos que el catálogo no
ofrece en esa revisión están sin revisar. El veredicto se declara, nunca se impone: una conexión
existente sigue ejecutándose. Cada uno se admite por la licencia que su publicador declara para los
pesos: Meta para SAM 2.1, IDEA-Research para Grounding DINO (su organización en el Hub y el
repositorio de GitHub Apache-2.0 desde cuyos artefactos de release se convirtieron los checkpoints),
Roboflow para RF-DETR (su organización en el Hub, y el README de su repositorio Apache-2.0 que
nombra Nano, Small, Medium y Large como los tamaños de detección Apache-2.0 y todos los tamaños de
RF-DETR-Seg, de Nano a 2XLarge, como Apache-2.0), los autores de D-FINE para D-FINE (las fichas de
modelo de `ustc-community` y la declaración de los mantenedores originales de que los checkpoints
`*_coco.pth` solo COCO son Apache-2.0 y los derivados de Objects365 no están autorizados), Google
para SigLIP 2 (su organización en el Hub, enlazada desde el README de SigLIP 2 de su repositorio
Apache-2.0 `big_vision`), Google para OWLv2 y OWL-ViT (su organización en el Hub, y el README de
OWL-ViT de su repositorio Apache-2.0 `scenic`, que licencia los checkpoints bajo Apache 2.0), la
organización `openmmlab` del Hub para UperNet ConvNeXt (MIT, convertido desde el model zoo del
repositorio Apache-2.0 `mmsegmentation`), OpenMMLab para RTMPose (el repositorio Apache-2.0
`mmpose`, cuyo model zoo publica el checkpoint que este proyecto convirtió) y el primer autor de
SlimSAM para SlimSAM. La licencia CC BY-NC 4.0 de los pesos del model zoo de Hiera es la de esos
otros checkpoints, no la de estos. Su linaje incluye datos publicados solo para uso de investigación
o académico (ImageNet, Objects365, Flickr30k, SA-1B y las imágenes de ADE20K, cuyos términos no
dicen nada sobre modelos entrenados, y AI Challenger, cuyos términos no se pudieron leer en
absoluto); eso se registra como salvedad junto a cada veredicto, no como bloqueo. La regla, las
salvedades y las fuentes están en [admisión de modelos](architecture/backend/model-admission.md).

**Un fallo no cambia nada.** La conexión se marca como lista en el último paso, después de que todos
los archivos están presentes; así, una descarga que muere a medias la deja exactamente como estaba,
en `not_set_up`, con el error en la tarea. No hay un estado a medio preparar del que recuperarse
porque no hay ningún momento en que pudiera escribirse. Vuelve a pedirlo: el siguiente intento
reanuda o reinicia la transferencia, y cada archivo que llega se compara con el tamaño que el hub
publicó para él antes de colocarlo en su sitio. Una transferencia que murió deja solo un blob
`.incomplete` y ningún registro de digest, así que nada lo lee como un modelo; un snapshot truncado
con posterioridad lo reporta **Check files are undamaged** y se repara con una descarga explícita
con reparación (consulta [Reparar archivos dañados](#repairing-damaged-files)). Haga lo que haga la
biblioteca con el archivo parcial, el reintento termina en un snapshot que pasa la comprobación de
integridad. Ambos caminos se prueban contra un hub falso
(`tests/inference/test_interrupted_weights_download.py`); ninguna prueba interrumpe una
transferencia desde el hub real.

**Cancelar una descarga.** La cancelación se observa una vez, antes de descargar el primer byte: una
tarea cancelada mientras aún está en cola no descarga nada y deja la conexión en `not_set_up`. Una
vez iniciada la transferencia, es una sola llamada de biblioteca que este proceso no puede
subdividir, así que una solicitud de cancelación no se observa durante la transferencia
(`tests/jobs/test_weights_job.py`). Es una limitación conocida.

**La descarga necesita la red; configurar desde una caché completa no.** **Download weights** es el
único paso que llega a Hugging Face Hub, sin espejo, y solo llega a él por lo que le falta a la caché
compartida. Un snapshot que la caché ya contiene completo configura una conexión sin transferencia, y
también con `HF_HUB_OFFLINE=1` en el entorno del servidor, siempre que la evidencia en este disco
muestre que está completo: el listado en caché de la biblioteca para ese commit, o los digests que
VisionSet registró cuando se descargó. El progreso de la tarea indica entonces
*nothing to transfer*.

Sin conexión, o cuando no se puede llegar al hub, una configuración que la evidencia local no puede
completar se rechaza antes de ejecutar nada y la conexión queda como estaba:

| Lo que contiene la caché | Código | Qué hacer |
| --- | --- | --- |
| Parte del snapshot, o nada de él | `WEIGHTS_INCOMPLETE` (409), nombrando los archivos faltantes | Ejecuta la descarga donde se pueda llegar al hub, o llena la caché con `hf download <model> --revision <commit>` |
| Archivos que nada en esta máquina lista | `WEIGHTS_UNVERIFIABLE` (409) | Lo mismo: una descarga con el hub accesible escribe el listado |

Una conexión nunca se registra como lista sobre un snapshot que la evidencia muestra parcial, con o
sin conexión. Detectar, sugerir y preetiquetar cargan solo desde la caché del Hub, como se describe
más abajo (`tests/inference/test_availability.py`).

**Algunos modelos hay que solicitarlos primero.** Un publicador puede poner sus pesos detrás de un
control de acceso, donde los archivos se sirven solo a cuentas a las que se les concedió. `facebook/sam3`
es uno: sus pesos están bajo la SAM License de Meta y el acceso se concede por solicitud. Son dos
pasos, una vez por máquina y no una vez por conexión: pide acceso en la página del modelo y luego pon
un token de esa cuenta en el entorno en el que corre el servidor o la CLI:

```bash
export HF_TOKEN=hf_…
```

El token lo lee el propio cliente del hub, así que no hay nada que configurar en un workspace ni nada
almacenado en él. Una descarga intentada sin él falla con una frase que nombra las dos partes de la
solución en lugar de un estado HTTP. Leer el **tamaño** de un modelo no necesita token ni acceso: eso
es lo que permite que el formulario de conexión te diga cuánto cuesta una descarga antes de que
decidas si ir a solicitarlo.

El control está en la descarga, nunca en la ejecución. Una vez que los archivos están en la caché del
Hub, el modelo se carga y responde a los clics sin ningún token presente.

**Volver a pedir comprueba en lugar de repetir.** `download_weights` sigue disponible cuando una
conexión está `ready`, donde la misma llamada vuelve a comprobar que el snapshot sigue completo y
descarga solo lo que falta; el navegador lo etiqueta **Check for missing files** en el panel
deslizante del modelo. Vale la pena hacerlo en una máquina donde un disco se llenó o se depuró una
caché. Una conexión `http` se rechaza con `INFERENCE_CONNECTION_NOT_DOWNLOADABLE` en cualquier
estado, por la otra razón: su modelo se ejecuta en otra parte, así que no tiene pesos propios.

### ¿Se puede usar ahora?: el estado de la caché compartida

`setup_state` registra que un workspace configuró una conexión. Si sus pesos se pueden usar *ahora*
es otra pregunta, porque la caché pertenece al usuario y otros workspaces y aplicaciones la llenan,
la depuran y la dañan. Cada lectura de una conexión local (REST, `visionset inference show|list --json`,
MCP, el navegador) y de una entrada curada en `GET /inference/providers` lleva `weights_cache`, leído
sin conexión y nunca almacenado:

| `status` | Significa | Solución |
| --- | --- | --- |
| `available` | Todos los archivos que lista la revisión están presentes y no hay ningún veredicto de daño vigente | Ninguna; una conexión nueva nace lista a partir de ella |
| `unverified` | Hay archivos, pero nada en esta máquina lista todos los archivos de la revisión | Configura donde se pueda llegar al hub |
| `incomplete` | Faltan algunos archivos listados (`files_missing` de `files_expected`) | Vuelve a configurar: descarga solo lo que falta |
| `missing` | No hay nada de esta revisión en la caché | Vuelve a configurar |
| `damaged` | Una comprobación de integridad encontró archivos que no coinciden (`files_damaged`) | Descarga con reparación |

También dice cuántos bytes de la revisión están presentes (`bytes_cached`) y, cuando el listado local
lo declara, el tamaño de la revisión (`bytes_total`); una entrada curada añade `bytes_needed`, lo que
falta por descargar (`null` si se desconoce). Es `null` para una conexión `http`, y cuando el
servidor no puede mirar: sin runtime local, o con un driver que no reporta su caché. La CLI lo muestra
en `SETUP`, y en la columna `CACHE` de `inference providers`.

**Crear una conexión local lo lee primero:** en `available`, fijada a un commit, se configura sin
conexión y se devuelve `ready`; en caso contrario queda en `not_set_up`.

**Una conexión lista cuya caché fue desalojada, vaciada o cambiada lo dice, y se recupera mediante
una configuración explícita.** Su `setup_state` sigue en `ready` (una conexión no se edita a
espaldas de su dueño, y su ID de modelo y su revisión nunca cambian) mientras `weights_cache` dice
qué está mal. El navegador muestra **Needs setup** en lugar de **Ready**, no la ofrece a la
herramienta de sugerencias ni a Detect all, y pone **Set up again** (o **Repair damaged files**) en
su panel deslizante. No se descarga nada hasta que alguien lo presiona. Una carga que se intente de
todos modos tampoco puede disparar una descarga por red: SAM y Grounding DINO cargan solo desde la
caché del Hub (`local_files_only`), así que falla como `INFERENCE_CONNECTION_NOT_SET_UP`, nombrando
la conexión y su acción `download_weights`, en lugar del texto propio de la biblioteca, "check your
internet connection" (`tests/inference/test_offline_weights_cache.py`). La procedencia de las
anotaciones no se toca en ningún momento: las etiquetas ya llevan el ID de modelo y la revisión con
que se crearon.

### Llenar la caché, y la antigua caché por workspace

La caché es la de la propia biblioteca, así que cuenta todo lo que la llene para el mismo repositorio
y commit. Descargar de antemano en una máquina con acceso a la red es el comando habitual de
`huggingface_hub`, ejecutado como el mismo usuario, con las mismas variables de caché, en la revisión
fijada de la conexión:

```bash
hf download facebook/sam2.1-hiera-tiny --revision de431c4043854a71d8101e17995dfe596bf101a5
```

Una conexión creada después en esa revisión, en cualquier workspace, nace lista a partir de esa
copia. **Download weights** no descarga nada de lo que ya está ahí, y con `HF_HUB_OFFLINE=1`
configura únicamente a partir de un snapshot completo y listado.

Las builds preliminares anteriores guardaban los pesos en cada workspace bajo `models/`. VisionSet ya
no lee, migra ni borra ese directorio. No contiene nada que un workspace necesite (las copias de
seguridad ya lo excluyen), así que una vez que las conexiones que lo usaban estén configuradas de
nuevo, puedes eliminarlo tú. Elimina solo ese directorio, nunca el resto del contenido del workspace:

```bash
rm -rf /path/to/workspace/models
```

La caché compartida de Hugging Face es tuya y otros workspaces y aplicaciones la leen; VisionSet
nunca la depura, y no necesita ninguna limpieza por causa de VisionSet.

### Un modelo en caché que las listas no ofrecen

**VisionSet no busca en la caché modelos para ofrecer**
([#1834](https://github.com/Robomous/VisionSet/issues/1834)). La página Models, `inference providers`
y `list_providers` listan solo lo que un driver instalado ofrece por nombre. Cada modelo listado
tiene una revisión fijada, un driver y un veredicto de
[admisión](architecture/backend/model-admission.md). Un repositorio que otra aplicación guardó en
caché no tiene nada de eso, puede no ser un modelo que VisionSet pueda ejecutar y puede estar en
caché en varios commits, sin nada que diga a cuál te refieres.

Para usar uno, nómbralo tú. Averigua su ID y su commit completo y luego crea la conexión:

```bash
hf cache ls --revisions --no-truncate
visionset inference create my-model --type local --model some/model \
    --revision <full commit> --device cpu --precision fp32
```

En el navegador, elige **Custom model...** en el formulario de nueva conexión. A partir de un commit
completo cuyo snapshot
[se lee como `available`](#is-it-usable-now-the-shared-cache-status), la conexión nace lista y no se
descarga nada; en caso contrario espera una configuración explícita. La lista restringe lo que se
ofrece, no lo que puede ejecutarse, pero un driver instalado aún debe servir el tipo del modelo, y
sus pesos deben ser [safetensors](#checked-before-anything-costs).

## Dos comprobaciones, y qué prueba cada una

Son preguntas distintas sobre los mismos archivos, y las etiquetas están escritas para que ninguna se
atribuya la respuesta de la otra.

| | Qué prueba | Cómo funciona | Qué cuesta |
| --- | --- | --- | --- |
| **Check for missing files** (`download_weights` en `ready`) | No **falta** nada | Consulta el índice de descarga y descarga todo lo ausente | Segundos; no abre ningún archivo |
| **Check files are undamaged** (`check_integrity`) | Nada está **dañado** | Lee cada archivo completo y compara su digest con el que publicó el hub, tal como se registró al descargar | Minutos para un modelo grande; lee cada byte |

La primera no puede ver el fallo de la segunda, y eso es una propiedad de la caché y no un descuido:
un archivo que ya está ahí bajo esta revisión se *devuelve sin leerse*, así que una copia truncada por
un error del sistema de archivos, deteriorada en un disco defectuoso o editada en el lugar pasa la
comprobación de completitud para siempre. Aflora mucho después, dentro de una carga de modelo, en una
frase sobre tensores, en una conexión que la fila sigue llamando **Ready**.

```bash
visionset inference check-integrity local-detector
```

Por HTTP es `POST /inference/connections/{id}/check-integrity`, que responde `202` con una tarea en
segundo plano cuyos `processed` y `total` cuentan archivos. Es válido solo para una conexión
**local** que ya está `ready`: una conexión `http` no tiene archivos aquí y una cuyos pesos nunca
llegaron no tiene ninguno que leer, y ambas son `INFERENCE_CONNECTION_NOT_CHECKABLE`.

**Una comprobación es de solo lectura.** La caché es del usuario y se comparte con otros workspaces y
otras aplicaciones, así que una comprobación nunca borra, mueve ni reescribe nada en ella. Termina en
una de cuatro respuestas distintas:

| Resultado | Código | Qué cambia | Solución |
| --- | --- | --- | --- |
| Intacto | - (la tarea tiene éxito) | Nada; se levanta un veredicto de daño vigente para ese snapshot | - |
| Dañado: un archivo presente no coincide, o no se puede leer | `WEIGHTS_DAMAGED` | El veredicto se registra junto a la caché, la conexión vuelve a `not_set_up` y ningún workspace carga ese snapshot mientras el veredicto siga vigente | Descarga con reparación |
| Incompleto: faltan archivos, nada de lo presente está dañado | `WEIGHTS_INCOMPLETE` | La conexión vuelve a `not_set_up` | Un **Download weights** simple |
| No verificable: no se registraron digests y no se puede leer el hub | `WEIGHTS_UNVERIFIABLE` | Nada | Vuelve a comprobar donde se pueda llegar al hub, o descarga de nuevo para que se registren los digests |

**Por qué el daño se registra en lugar de dejarlo para la siguiente descarga.** Un acierto de caché
se devuelve sin leerse, así que una descarga simple sobre los bytes dañados los entregaría tal cual y
declararía lista la conexión. Mientras un veredicto de daño esté vigente, una descarga simple vuelve a
leer los archivos registrados después de la transferencia y rechaza con `WEIGHTS_DAMAGED` salvo que
ahora coincidan; así, un snapshot reparado en otra parte, por otro workspace u otra aplicación, se
acepta y el veredicto se levanta. El veredicto se escribe antes de dar de baja la conexión, así que
un fallo entre ambos pasos deja una fila `ready` sobre un snapshot que toda carga ya rechaza.

**Todos los workspaces ven el veredicto.** Vive en `visionset-meta/` junto a la caché, indexado por la
caché, el repositorio y la revisión fijada, así que una conexión `ready` de otro workspace fijada al
mismo snapshot se rechaza con `WEIGHTS_DAMAGED` la próxima vez que cargue, en lugar de servirse desde
archivos dañados. Un proceso que ya tiene el modelo cargado lo descarta: el que ejecutó la
comprobación, de inmediato; cualquier otro, en su siguiente solicitud.

### Reparar archivos dañados

La reparación es una solicitud separada y explícita, porque es la única operación que reemplaza
archivos que ya están en la caché compartida:

```bash
visionset inference download local-detector --repair
```

Por HTTP es `POST /inference/connections/{id}/download?repair=true`; la herramienta MCP
`download_connection_weights` acepta `repair: true`. Está desactivada por defecto en todas partes.
Una reparación:

1. descarga lo que falte, como lo hace una descarga simple;
2. lee cada archivo contra su digest publicado: el registrado, o el listado del hub cuando no se
   registró ninguno;
3. vuelve a descargar exactamente los archivos que fallan, solo para ese repositorio y revisión,
   mediante `huggingface_hub.hf_hub_download(..., force_download=True)`. La biblioteca escribe cada
   uno en un archivo temporal bajo su propio bloqueo y lo mueve sobre el blob en caché; nada se borra
   a mano, y no se toca ningún otro repositorio, revisión ni archivo válido;
4. relee los archivos que volvió a descargar, y solo entonces levanta el veredicto y registra la
   conexión como lista.

Cuesta una comprobación más los bytes descargados de nuevo, y necesita la red. Si un archivo
descargado de nuevo sigue sin coincidir, la tarea falla con `WEIGHTS_DAMAGED`, el veredicto se
mantiene y la conexión sigue en `not_set_up`. Sin digests contra los cuales verificar, falla con
`WEIGHTS_UNVERIFIABLE` y no descarga nada. Una solicitud de reparación nunca se une a una descarga
simple ya en cola, que no repararía. Una vez que tiene éxito, la conexión vuelve a cargar; no hay que
configurar nada más.

Una caché que copia archivos en lugar de enlazarlos (un sistema de archivos sin enlaces simbólicos)
puede conservar una copia obsoleta en el snapshot después de reemplazar el blob. La lectura posterior
a la reparación lo detecta y la reparación falla en lugar de reportar éxito.

Borrar una conexión, un proyecto o un workspace entero nunca elimina los pesos compartidos ni los
registros de `visionset-meta/` (`tests/inference/test_snapshot_guard.py`). Los modelos en caché se
eliminan con las herramientas de Hugging Face, por ejemplo `hf cache delete`.

**Los digests de un modelo curado vienen con VisionSet.** Cada checkpoint curado tiene un manifiesto
de artefactos que fija por tamaño y SHA-256 cada archivo desde el que se carga. Una descarga trae
exactamente esos archivos, tras comprobar que el hub los lista como lo hace el manifiesto, y una
comprobación compara contra el manifiesto sin red ni registro. Los párrafos siguientes tratan de
todos los demás modelos.

**Los digests esperados son locales.** Una descarga completada registra los digests por archivo que
el hub publica para ese commit en un directorio `visionset-meta/` junto a la caché del Hub (fuera de
todo workspace y de toda carpeta `models--*`), indexado por la caché, el repositorio y el commit, una
sola vez, y una comprobación compara contra ese registro sin usar la red. El registro es una cortesía
que se escribe después de que los archivos están en su sitio: si en ese momento no se puede leer el
listado del hub, la descarga igual termina como lista y solo se registra una advertencia. Un snapshot
sin un registro utilizable (descargado antes de que existieran los registros, que quedó sin uno de esa
forma, fijado a una revisión que no es un hash de commit completo, o cuyo registro no se puede
analizar) se comprueba contra el listado actual del hub; **Download weights** en una conexión lista
escribe el registro faltante.

Los dos estados siguen siendo los únicos dos en todo momento. Una comprobación que recurre al hub y
no puede alcanzarlo (sin red, un repositorio que se movió) falla con `WEIGHTS_UNVERIFIABLE` y no
cambia nada: no hay digests publicados contra los cuales comparar, y eso es ausencia de evidencia y
no un veredicto en ningún sentido. Una comprobación con un registro utilizable no necesita red.

## Pedir dos veces mientras hay una en curso

**Una segunda solicitud se une a la ejecución ya en curso.** Si pides una descarga mientras esta
conexión tiene una en cola o en ejecución, la respuesta es esa tarea (el mismo `202`, el mismo
`Location`, el ID de la transferencia que ya está en marcha) y no una segunda transferencia de los
mismos gigabytes. Una comprobación se comporta igual. Así, un doble clic, una segunda pestaña y una
solicitud reintentada terminan observando una sola ejecución, que es lo que querían desde el
principio.

Esto elimina la repetición habitual, pero no gana una carrera: dos solicitudes que llegan en el mismo
instante todavía pueden no encontrar nada en ejecución y encolarse ambas. Cerrar ese hueco exigiría
que la cola reclamara el trabajo en el momento en que se pide, un costo que todo tipo de tarea en
segundo plano pagaría en beneficio de esta única pantalla.

**El navegador retira la oferta mientras cualquiera de las dos ejecuciones esté activa.** Los tres
controles sobre los archivos de una conexión se atenúan y dicen lo que está pasando
(*Downloading…*, *Checking…*, *Reading every file…*), porque actúan sobre una sola caché. La marca se
lee de la conexión en vez de recordarla la pestaña que presionó el botón, así que una segunda pestaña
y el navegador de un colega también la retiran.

**Aun así, no se rechaza nada.** Lo que una conexión declara en `allowed_actions` es función de su
estado de configuración y de su tipo, y ninguna ejecución de uno u otro tipo cambia ninguno de los
dos: una descarga solicitada mientras una comprobación lee los mismos archivos se acepta y se encola.
Es deliberado. Un rechazo tendría que basarse en que haya una fila de tarea activa, y **solo la
interfaz HTTP crea una**: la CLI y las herramientas MCP ejecutan las mismas dos operaciones en línea,
porque ninguna tiene un despachador al que entregar el trabajo. Así que la regla obligaría a uno de
cada tres clientes mientras proclama una exclusividad en la que ninguno podría confiar. También
dejaría una conexión atrapada tras acciones que rechaza cada vez que un worker muriera sosteniendo
una tarea: el fallo que `sweep_orphans` existe para limpiar, no uno en torno al cual diseñar.

En la terminal, y a través de una herramienta MCP, cada llamada bloquea hasta terminar, así que una
shell o un agente se serializa a sí mismo.

**Sobre un mismo snapshot, las operaciones propias de VisionSet se serializan.** Una descarga, una
comprobación y una reparación toman un bloqueo de archivo en `visionset-meta/`, indexado por la
caché, el repositorio y la revisión fijada, desde cualquier proceso: el servidor, un worker, una
terminal, un agente, otro workspace. La segunda espera, y lo dice en su progreso, en lugar de leer
archivos que la primera está reemplazando. Snapshots distintos nunca se esperan entre sí, y
`huggingface_hub` sigue tomando sus propios bloqueos por archivo en cada transferencia. Las demás
aplicaciones que comparten la caché solo toman los bloqueos de la biblioteca: VisionSet no las
controla, y una comprobación que compita con una de sus descargas puede reportar un daño que era una
escritura en curso. Volver a comprobar lo resuelve. En un sistema de archivos que no puede bloquear,
la operación se ejecuta sin bloqueo y registra una advertencia. Windows usa bloqueos de rango de
bytes `msvcrt` y no está probado.

## El modelo que nombra una conexión queda fijo una vez configurada

El modelo de una conexión (`model_id` y `model_revision` juntos) solo puede cambiarse mientras la
conexión no tenga nada comprometido con él: una conexión `local` que siga en `not_set_up`. Hasta que
llegan los pesos, la referencia es un plan, y un plan puede cambiar; la edición olvida qué clase de
modelo creía la fila que contenía y el driver registrado para él, porque ambos eran respuestas sobre
la referencia anterior. Una vez que los pesos están aquí, la conexión *es* esos pesos (las etiquetas
llevan su ID como procedencia; la familia y el driver se leyeron de la configuración de ese modelo),
y un modelo distinto es una conexión nueva, no una edición de esta. Una conexión `http` nace `ready`,
así que su modelo queda fijo al crearla.

La regla te llega como todos los controles de esta página. `update_model` aparece en
`allowed_actions` exactamente donde el modelo aún puede cambiar, el formulario de edición ofrece los
campos del modelo solo mientras así sea y en caso contrario muestra la referencia como un dato junto
a los campos que puedes editar, y una edición que mueva la referencia en cualquier otro caso se
rechaza con `INFERENCE_CONNECTION_MODEL_FIXED` (409), nombrando la solución. Lo que siempre puedes
editar es el nombre, el dispositivo y la precisión y, en una conexión `http`, el endpoint y la
variable de la credencial. Volver a enviar sin cambios la misma referencia de modelo no es moverla:
el único cliente que existe envía el formulario completo en cada edición, y un cambio de nombre no
debe leerse como un cambio de destino.

## Qué dispositivo ejecuta el modelo

Una conexión local nombra el dispositivo en el que corre, y hay tres que nombrar.

| Dispositivo | Qué es | Precisión |
| --- | --- | --- |
| `cpu` | El procesador. Toda máquina tiene uno, y es el valor por defecto con que se abre una conexión nueva | `fp32` |
| `cuda` | Una GPU NVIDIA. Una máquina con más de una se refiere a las demás como `cuda:1`, `cuda:2` y así sucesivamente | `fp16` o `fp32` |
| `mps` | La GPU de Apple Silicon, en una Mac de la serie M. Solo hay una | `fp32` |

**En Apple Silicon no hay que configurar nada más que elegir el dispositivo.** El runtime es el que
instala todo el mundo, los wheels de macOS (Apple Silicon) que trae ya incluyen soporte para Metal,
y no hay un segundo índice de paquetes, ni variable de entorno, ni opción de build. Crea la conexión
con `mps` y corre en la GPU.

**Un dispositivo que esta máquina no ofrece se rechaza**, como `INFERENCE_DEVICE_UNAVAILABLE`, antes
de descargar o cargar nada. La misma regla vale para los tres, así que `mps` en una máquina sin
Metal se comporta exactamente como `cuda` en una máquina sin GPU NVIDIA. El rechazo lista los
dispositivos que la máquina sí tiene (`available_devices`), y la solución es editar la conexión para
usar uno de ellos. Las versiones anteriores ejecutaban en la CPU con precisión completa y
registraban una advertencia; ese recurso de respaldo ya no existe, porque una conexión que corría
muchas veces más lento sin avisar, con otra precisión, producía resultados que parecían correctos y
no eran la configuración que alguien hubiera elegido. Por lo tanto, un workspace configurado en una
estación de trabajo rechazará en una laptop hasta que su conexión nombre un dispositivo que la
laptop tenga.

**Un dispositivo presente y lleno es una respuesta distinta.** El rechazo anterior cubre un
dispositivo que esta máquina no tiene; no puede cubrir uno que existe y no tiene memoria para el
modelo que elegiste, que es lo que le pasa a un checkpoint grande en una GPU pequeña. Eso aflora como
`INFERENCE_OUT_OF_MEMORY` en el momento de la ejecución (la carga es diferida, así que la primera
predicción es donde te lo encuentras), y el mensaje nombra el dispositivo que se llenó y las salidas:
un modelo más pequeño de la lista curada, la misma conexión movida a `cpu`, o liberar lo que sea que
esté ocupando el dispositivo. En la CPU se omite la solución intermedia, porque no hay adónde más ir.

**Una ejecución en GPU también puede agotar la memoria propia de la máquina y no la de la tarjeta**,
porque las imágenes se decodifican y los tensores se construyen en el host antes de que nada pase al
dispositivo, y el resultado se copia de vuelta del mismo modo. El mensaje dice cuál de las dos se
agotó, y las soluciones difieren: una escasez en el host se resuelve con un modelo más pequeño o
liberando memoria en la máquina, y mover esa conexión a `cpu` se nombra como lo que *no* hay que
hacer, porque pone los pesos en la memoria que acaba de agotarse. Agotar la memoria de la máquina
fuera del modelo (al decodificar una imagen muy grande, por ejemplo) no es este error en absoluto, y
llega como un error interno.

**La media precisión solo se aplica en CUDA**, y el kernel lo dice en lugar de absorberlo: una
conexión `cpu` o `mps` que pide `fp16` se rechaza al crearla. En una CPU nunca fue la opción
conservadora que parece (la aritmética `float16` fuera del autocast de CUDA es más lenta que el
`float32` que evitaba), y Metal no tiene float64 en absoluto, con un bfloat16 que varía entre
versiones, así que la precisión completa es el único formato que se comporta igual en todas las Mac.
Un ajuste que los adaptadores descartarían es uno que de otro modo la fila seguiría mostrando como
si tuviera efecto.

Cuando Metal no tiene implementación para un operador que un modelo necesita, ese operador corre en
la CPU y el resto del paso hacia adelante permanece en la GPU. No hay que activar nada para esto; los
adaptadores lo piden por sí mismos.

**Ambos campos son vocabularios cerrados.** `device` es `cpu`, `mps`, `cuda` o `cuda:N` para la
segunda GPU en una máquina que la tenga; `precision` es `fp16` o `fp32`, y se aceptan `float16`,
`half`, `float32` y `full` como grafías de esas dos. Cualquier otra cosa se rechaza con una frase que
nombra los miembros. Lo que esto cierra es un hueco y no una libertad: antes se aceptaba `gpu` y
luego se resolvía a la CPU, así que la conexión describía una ejecución que nunca ocurrió. Un
dispositivo está en el vocabulario cuando los adaptadores pueden respetarlo, por eso `mps` está y
`gpu` y `auto` no.

**No hay recurso de respaldo.** Pedir un dispositivo que la máquina no ofrece se rechaza como
`INFERENCE_DEVICE_UNAVAILABLE`, así que una conexión que corre y dice `cuda` significa que corrió una
GPU. Un ordinal posterior a la última GPU (`cuda:3` en una máquina con dos GPU) es un dispositivo que
la máquina no ofrece, y se rechaza del mismo modo, nombrando los dispositivos que sí tiene. Quedarse
sin memoria es el error de recursos documentado arriba. El rechazo se prueba contra un torch
simulado; consulta [Probado y no probado](inference-model-reference.md#tested-and-not-tested).

## Qué driver sirve el modelo

Ejecutar un modelo es tarea de un **driver**: un adaptador que declara las familias de modelos que
sirve, encontrado mediante un grupo de entry points para que cuente uno que alguien haya instalado
con `pip`. Una conexión registra qué driver la sirve, en `provider_id`, y el registro es una
respuesta que alguien dio y no una calculada: una conexión creada a partir de una entrada ofrecida
del catálogo registra el driver que la ofreció, y una descarga que tuvo que resolver uno registra el
driver que realmente usó (una observación, no una conjetura).

**La familia se sigue leyendo de la configuración descargada, y ambos datos se conservan porque
responden preguntas distintas.** La familia dice qué clase de modelo es: es lo que detecta una
conexión apuntada a la clase de modelo equivocada, y lo que le dice a un driver que sirve varias
familias cuál está ejecutando. El proveedor dice *quién lo ejecuta*, lo que se puede saber antes de
descargar nada; y deducir el driver a partir de la familia no es posible para una conexión cuyos
pesos no están aquí: elegir un driver necesita la familia, la familia necesita la configuración, y la
configuración solo llega con los pesos que se suponía que descargara el driver aún no elegido.
Registrar el driver rompe ese círculo, y es lo que permite que la descarga pida a la fuente de pesos
del propio driver registrado el precio y la descarga, de modo que a un driver cuyos pesos vienen de
un lugar distinto del hub realmente se le consulta.

**Un driver registrado que no está instalado aquí se rechaza por nombre**, nunca se reemplaza sin
avisar por cualquier otro que sirva la misma familia: eso ejecutaría la conexión con un driver que
nadie eligió. La fila dice quién debe ejecutarla y esta instalación no lo tiene; el rechazo lista lo
que está instalado, y la solución es instalar la distribución que provee el driver nombrado o apuntar
la conexión a un modelo que alguno de estos sirva. En un listado, una fila que nombra un driver que
nadie tiene le cuesta a esa fila su lectura tardía de la familia y nada más: la página en la que está
se sigue mostrando.

**Un driver registrado que no sirve lo que declara la configuración también se rechaza**, por lo que
registrar uno no vuelve innecesario leer la configuración: la declaración en disco sigue siendo la
comprobación que detecta una conexión apuntada a la clase de modelo equivocada.

**Una conexión que no registra ninguno se resuelve por familia**, exactamente como hacían todas las
conexiones antes de que hubiera dónde registrarlo, y su descarga viene del hub como siempre. La
primera descarga que tiene éxito escribe en esa fila el driver que usó, así que una conexión creada
antes de que esto existiera obtiene su respuesta la primera vez que llegan sus pesos. `None` es
legítimo y sigue siéndolo: un modelo escrito a mano que nada del catálogo ofrece no registra nada, y
lo sirve el driver instalado que declare su familia.

**Una conexión `http` registra el driver que preguntó a su endpoint** (`http`, el driver integrado
que habla el contrato descrito abajo) y se resuelve por él y por la capacidad que declaró el
endpoint; no hay ninguna configuración en esta máquina que leer.

## Qué se le puede pedir a una conexión

Una fila de conexión dice dónde se ejecuta un modelo y si sus pesos están aquí. Ninguno de los dos
responde la pregunta que quien llama debe resolver *antes* de preguntar: ¿este modelo acepta el tipo
de prompt que voy a enviar? Así que una conexión también declara qué se le puede pedir.

```json
{ "setup_state": "ready", "capabilities": ["point_suggest"], "produces": ["bbox", "polygon"], … }
```

`produces`, a su lado, nombra las formas en las que responde el modelo (las geometrías que puede
escribir una ejecución de preetiquetado contra esta conexión), ordenadas, y vacío exactamente cuando
lo está `capabilities`: una conexión que nadie ha leído no promete ninguna forma. Es la misma
declaración que reporta el plan de preetiquetado a nivel de lote, antes de que ningún lote la
restrinja a lo que un esquema puede aceptar.

Cada interfaz lee una conexión a través de una sola proyección, así que una conexión `ready` antigua
muestra las mismas capacidades en REST, la CLI y MCP
([el relleno retroactivo](architecture/backend/inference.md#the-family-is-recorded-not-only-resolved)).

| Capacidad | Significa | La consume |
| --- | --- | --- |
| `point_suggest` | Dame lo que está bajo estos puntos | [sugerir una forma a partir de un clic](#suggesting-a-shape-from-a-click), abajo |
| `text_detect` | Encuentra todo lo que nombran estas palabras | [preetiquetar una tarea](batches.md#pre-labeling) |
| `class_list` | Encuentra estas, entre las clases con las que se entrenó el modelo | [preetiquetar una tarea](batches.md#pre-labeling), [propuestas](batches.md#proposing-before-writing) |
| `unprompted` | Responde sobre la imagen completa, sin que se le pida nada | [preetiquetar una tarea](batches.md#pre-labeling), [propuestas](batches.md#proposing-before-writing) |
| `box_suggest` | Dame lo que hay dentro de cada una de estas cajas | [delinear lo que encuentra un detector](#outlining-what-a-detector-finds), abajo |
| `text_recognize` | Lee el texto, cada fragmento como una región y su cadena | [admisión de modelos](architecture/backend/model-admission.md#text-recognition-candidates) |
| `visual_prompt` | Encuentra más como estos ejemplos | [prompts visuales](visual-prompts.md), solo SDK |

**El vocabulario es cerrado y el conjunto de modelos que responden a él no lo es.** Estas siete son
todo lo que puede declarar una conexión, y cada una se consume donde dice la tabla. Qué *familias de
modelos* responden a ellas pertenece a esta instalación y no a esta versión: un driver declara las
familias que sirve, qué se puede pedir a cada una y las formas en las que responde, y los drivers se
encuentran mediante un grupo de entry points, así que uno que alguien haya instalado con `pip` sirve
familias de las que este repositorio nunca ha oído. Lo que incluye esta distribución sirve las
familias SAM (SlimSAM), SAM 2 y SAM 3 para `point_suggest` (SAM y SAM 2 también para `box_suggest`,
respondido solo como polígono), las familias Grounding DINO para `text_detect`, y RF-DETR (`rf_detr`
para cajas, `rf_detr.RfDetrForInstanceSegmentation` para máscaras) y D-FINE (`d_fine`, cajas) para
`class_list`, SigLIP 2 (`siglip`) para `text_detect` respondido como tags de imagen completa, y
OWLv2 y OWL-ViT (`owlv2`, `owlvit`) para `text_detect` respondido en cajas, y UperNet
(`upernet.UperNetForSemanticSegmentation`) para `class_list` respondido como máscaras `semantic`, y
RTMPose (`rtmpose`) para `box_suggest` respondido como `keypoints` para `pose`, que solo pide el
[pipeline de detector y pose](#estimating-joints-for-what-a-detector-finds).

La tarea que responde cada checkpoint admitido, y lo que ningún modelo responde en 0.3.1, se listan
en la [matriz de soporte](support-matrix.md#not-supported-in-031).

**Una familia declarada no es un modelo verificado.** Un nombre de familia dice qué adaptador lee la
configuración de un modelo y qué prompts se le pueden pedir. No dice que un checkpoint concreto
produzca buenas etiquetas, ni que algún checkpoint de estas familias se haya ejecutado de extremo a
extremo en CI: las suites de inferencia manejan los adaptadores con modelos simulados y tensores
construidos por la biblioteca, no descargan pesos ni ejecutan un paso hacia adelante real, y
`facebook/sam3` además requiere solicitar acceso a su publicador. Un checkpoint publicado de cada
familia se ejecuta bajo demanda, con los resultados en
[Inferencia real, bajo demanda](inference-model-reference.md#real-inference-on-demand). Para los
dispositivos verificados, consulta [Plataformas y runtimes](support-matrix.md#platforms-and-runtimes).

**RF-DETR detecta una lista fija de clases y responde solo en cajas.** El driver `rf-detr` ejecuta
checkpoints `RfDetrForObjectDetection`. Su cabeza conoce las 80 categorías de COCO y nada más, así
que se le pregunta con los nombres de clase del esquema (`class_list`), nunca con palabras ni puntos.
Una clase del esquema coincide con una categoría de COCO cuando los nombres son iguales sin
distinguir mayúsculas, con `_` y `-` leídos como espacios: `traffic_light` y `Traffic light` piden
ambas `traffic light`. No hay sinónimos ni plurales (`motorbike` y `cats` no coinciden con nada). La
coincidencia lee solo el nombre, nunca lo que la clase significa: `mouse` en COCO es un ratón de
computadora, `keyboard` un teclado de computadora y `orange` la fruta, así que una clase del esquema
nombrada por un animal o un color recibe esas cajas. Si dos clases del esquema se normalizan a la
misma categoría, todas las cajas de ella van a la que aparece primero. Una etiqueta queda bajo el
nombre de clase tal como lo escribe el esquema. Las clases que no coinciden con nada siguen apareciendo
entre las clases consultadas del plan, ya que el plan no lee el vocabulario del modelo, pero nunca
reciben una etiqueta. Una ejecución en la que ninguna clase coincide se rechaza con
`UNSUPPORTED_PROMPT` en su primera imagen; no se escribe nada. Las detecciones no se deduplican: el
modelo está entrenado para dar una caja por objeto y el proyecto original no aplica supresión. Pueden
llegar dos cajas superpuestas de una misma clase; un revisor puede descartar una. Los checkpoints de
segmentación son una familia propia, descrita abajo, y no responden cajas. Solo se ofrecen y admiten
los cuatro tamaños de detección Apache-2.0 anteriores. Atto, Femto, Pico, XL y 2XL están bajo la
Roboflow Platform Model License y se distribuyen en el paquete `rfdetr[plus]`, no como repositorios
abiertos del Hub. Otro repositorio abierto de detección RF-DETR, como `Roboflow/rf-detr-base` (un
checkpoint `RfDetrForObjectDetection` cuya ficha declara Apache-2.0), todavía se puede escribir como
conexión bajo las reglas para cualquier modelo que el catálogo no lista: se muestra como
**Unreviewed**, nadie ha leído su licencia, el repositorio se descarga entero salvo los pesos en
formato pickle, sin lista de archivos fijada ni digests publicados contra los cuales comprobarlo, se
rechaza una revisión sin pesos safetensors, y su configuración debe declarar un checkpoint de
detección para que el driver lo ejecute.

**RF-DETR-Seg responde la misma lista de clases con una máscara por instancia.** Los seis
checkpoints `RfDetrForInstanceSegmentation` anteriores declaran el mismo `model_type`, `rf_detr`,
que los detectores; su familia es `rf_detr.RfDetrForInstanceSegmentation`, leída de las
`architectures` que lista su configuración, así que una conexión a uno es un segmentador antes de
que se cargue siquiera. Responde `segment` a partir de una `class_list`, solo en `mask`. Pedirle
`detect`, un `polygon` o una `bbox` se rechaza con `UNSUPPORTED_TASK` o `GEOMETRY_NOT_PRODUCED`
antes de cargar un modelo, y una conexión de detección a la que se pide `segment` o `mask` se
rechaza del mismo modo. No se traza ningún polígono a partir de una máscara, porque el trazado
pierde huecos y píxeles; una caja, cuando se quiere, es la caja envolvente de la máscara, que la
exportación COCO ya escribe como la `bbox` de cada máscara. La coincidencia de clases es la de los
detectores: las mismas 80 categorías de COCO, la misma regla de escritura, el mismo
`UNSUPPORTED_PROMPT` cuando nada coincide. Cada máscara es una instancia, al tamaño propio de la
imagen en la orientación en que se midió la imagen, codificada por longitud de tramos como una
anotación de máscara de VisionSet. Los huecos y las piezas separadas de una instancia quedan como
los dibujó el modelo, y dos instancias que se superponen conservan ambas los píxeles que comparten:
nada se fusiona, se aplana en un mapa de clases ni se suprime. Las máscaras se cortan donde el logit
de máscara ampliado está por encima de 0, como hace el predictor original; una sin ningún píxel se
descarta. Los candidatos son los mejores pares consulta-categoría, tantos como consultas tiene el
modelo, con las categorías no pedidas excluidas antes de tomarlos, así que una consulta puede volver
bajo dos clases pedidas como dos etiquetas con una sola máscara. Llegan ordenadas de mayor a menor
puntuación, y el mínimo de puntuación es inclusivo. Una máscara propuesta o preetiquetada se
almacena, se publica en releases y se exporta como cualquier otra máscara (COCO la escribe como
RLE), y se abre en las herramientas de máscara del editor. Esto es solo segmentación de instancias;
no se afirma ninguna salida semántica ni panóptica. No se ofrecen: `Roboflow/rf-detr-seg-preview`,
que el paquete original marca como obsoleto, y `Roboflow/rf-detr-segmentation`, un repositorio sin
versión cuyos archivos son los del preview, byte por byte.

**D-FINE detecta del mismo modo, solo a partir de los checkpoints solo COCO.** El driver `dfine`
ejecuta checkpoints `DFineForObjectDetection`, familia `d_fine`, y responde `detect` a partir de una
`class_list` solo en `bbox`; palabras, puntos, ningún prompt, otra tarea u otra forma se rechazan
antes de cargar un modelo, exactamente como en RF-DETR. La coincidencia de clases, el enmascarado de
las clases no pedidas antes de tomar los mejores candidatos, el escalado por eje y la ausencia de
supresión son los de RF-DETR: el procesador (`RTDetrImageProcessor`) comprime cada imagen a 640 por
640 sin conservar su relación de aspecto, el modelo puntúa cada consulta y clase con una sigmoide, se
conservan los 300 mejores pares y cada caja se vuelve a escalar por el ancho y alto propios de la
imagen. En fotografías reales, las cajas igualan las del propio `post_process_object_detection` de
transformers con una diferencia máxima de 3.1e-5 px. Una diferencia importa para un esquema: las
cabezas publicadas son las 80 clases de COCO en 80 posiciones contiguas, sin posición `N/A`, pero
seis de ellas se escriben a la manera antigua: `motorbike`, `aeroplane`, `sofa`, `pottedplant`,
`diningtable` y `tvmonitor` donde RF-DETR dice `motorcycle`, `airplane`, `couch`, `potted plant`,
`dining table` y `tv`. La coincidencia es por nombre, sin sinónimos, así que una clase `couch` del
esquema no recibe ninguna caja de D-FINE y `motorbike` sí; `DiningTable` coincide con `diningtable`,
pero `dining_table` no. Ofrecidos y admitidos: los cuatro checkpoints solo COCO de la tabla anterior.
No se ofrecen: ningún repositorio `ustc-community/dfine-*-obj365` ni `*-obj2coco`, cuyo linaje de
Objects365 los mantenedores originales dicen que no está autorizado para uso comercial, ni
`ustc-community/dfine-nano-coco`, que se publicó más tarde con un archivo de procesador distinto y no
se ha revisado. No se ofrecen segmentación, pose ni cajas orientadas.

D-FINE no se ejecuta en el navegador. El 2026-12-06 se probó una exportación ONNX del checkpoint
small con torch 2.15.0, transformers 5.26.0 y onnxruntime 1.29.0 (la versión fijada del navegador):
el `torch.onnx.export` por defecto (`dynamo=True`) falla, porque el programa exportado contiene un
nodo `aten._is_all_true` sin traducción a ONNX; el exportador de TorchScript (`dynamo=False`, opset
18) escribe un grafo de 41.5 MB que onnxruntime en CPU ejecuta con una diferencia máxima respecto de
PyTorch de 2.4e-4 en los logits y 1.4e-5 en las cajas, con los mismos diez mejores pares
consulta-clase, a una entrada fija de 640 por 640. Existe `onnx-community/dfine_s_coco-ONNX`
(`a3cf0314`), convertido para Transformers.js a partir de un nombre anterior del repositorio small,
sin licencia en su ficha; no está admitido. Ninguno de los dos grafos está conectado al runtime del
navegador, tiene un manifiesto de navegador ni se ha ejecutado en un navegador: la ejecución de
D-FINE en el navegador no está implementada.

**SigLIP 2 etiqueta imágenes completas a partir de los nombres de clase, zero shot.** El driver
`siglip` ejecuta codificadores duales imagen-texto SigLIP 2. Se le pregunta con palabras
(`text_detect`) para la tarea `classify` y responde solo en `classification_tag`: un tag por cada
clase que juzga presente, nunca una región. Pedirle `detect` o `segment`, o cualquier otra forma, se
rechaza con `UNSUPPORTED_TASK` o `GEOMETRY_NOT_PRODUCED`, y una lista de clases, puntos o ningún
prompt con `UNSUPPORTED_PROMPT`, antes de cargar un modelo. Cada nombre de clase se lee como la
frase `this is a photo of {class}.`, en minúsculas, con `_` y `-` leídos como espacios, y se
tokeniza a exactamente 64 tokens, como se entrenó SigLIP 2. Los nombres de clase que se leen igual y
difieren solo en mayúsculas, `_`, `-` o espaciado (`traffic_light` y `traffic light`) serían un solo
prompt, y ninguna respuesta podría decir a qué clase se refiere, así que una ejecución de
preetiquetado no pide ninguna de ellas: cada una queda fuera del plan como `name_collision`, con
`conflicts_with` nombrando a las otras, y un esquema en el que todas las clases consultables
colisionan se rechaza con `SCHEMA_HAS_NO_DETECTABLE_CLASS`. Renómbralas para distinguirlas y poder
etiquetarlas. La plantilla es la que usan los ejemplos de Google y el pipeline de `transformers`, y
es la única: en seis fotografías de COCO elevó la puntuación de la clase correcta respecto del
nombre a secas en cinco de ellas (un oso de 0.19 a 0.41, una señal de alto de 0.89 a 0.96, una cama
de 0.007 a 0.019) y dejó todas las clases erróneas por debajo de 0.002. **La puntuación no es una
probabilidad.** Cada clase se puntúa por separado, `sigmoid(exp(t) * cos(image, text) + b)` con la
`t` y la `b` propias del checkpoint, y esa sigmoide en bruto es la `confidence` del tag. Nada la
calibra para una lista de clases arbitraria, y el sesgo del checkpoint es conservador: las
respuestas correctas en fotografías reales puntuaron entre 0.002 y 0.96, así que un mínimo que le
sirve a un detector descarta la mayoría. Una solicitud puede ser multietiqueta (todas las clases en
el mínimo o por encima, el valor por defecto) o de etiqueta única (como máximo un tag, la clase con
mayor puntuación, solo si alcanza el mínimo; los empates se resuelven a favor de la clase listada
primero); cada lanzamiento de preetiquetado y cada propuesta lo recibe como `label_policy`
(`--label-policy` en la línea de comandos). La política es un argumento de la ejecución y no se
almacena con las etiquetas. Por eso, su revisión en el editor tiene su propia opción *Labels per
image*, que se elige al revisar, empieza en multietiqueta en cada tarea y es independiente de la de
la ejecución; la revisión muestra la misma puntuación en bruto, con la indicación de que no es una
probabilidad, y su umbral de puntuación baja (0.50 por defecto) es una ayuda de lectura, no un corte
calibrado; consulta [el editor de anotaciones](ui/annotator.md#reviewing-model-labels). Una
ejecución que solo clasifica y no indica `minimum_confidence` aplica `0.001` en lugar del valor por
defecto del detector, `0.35`: en las mismas seis fotografías, todas las clases correctas puntuaron
entre 0.0024 y 0.96 y ninguna clase ausente de todas ellas superó 3.9e-5; `0.001` queda por debajo
de la respuesta correcta más baja y por encima de todas las clases ausentes. Es un punto de partida
para este checkpoint, no una calibración, y el recall no se ha medido. Solo está curado
`google/siglip2-base-patch16-224` a 224 px. Su `model_type`, `siglip`, es también el de SigLIP 1 y
el de las cabezas `SiglipForImageClassification` ajustadas, y SigLIP 2 no declara `architectures`
que permitan distinguirlos, así que una conexión a cualquiera de ellos se lee como `siglip`; la
carga rechaza uno cuya configuración nombre una arquitectura distinta de `SiglipModel`, o cuyo
tokenizer no sea el tokenizer Gemma de SigLIP 2, con `INFERENCE_CONNECTION_NOT_RUNNABLE`.

**OWLv2 y OWL-ViT encuentran lo que nombran las palabras, en cajas.** El driver `owl` ejecuta
detectores OWLv2 (`owlv2`) y OWL-ViT (`owlvit`), dos familias con su propio posprocesamiento. A cada
uno se le pregunta con palabras (`text_detect`) para `detect` y responde solo en `bbox`; pedir
`segment`, `classify` o cualquier otra tarea, otra forma, o usar una lista de clases, puntos o
ningún prompt se rechaza antes de cargar un modelo. Cada nombre de clase es su propia consulta de
texto, leída en minúsculas con `_` y `-` como espacios y sin plantilla de prompt, y cada caja
responde bajo la única consulta en la que más puntúa, así que una etiqueta es siempre exactamente
una clase pedida, nunca dos juntas. Los nombres que difieren solo en mayúsculas se piden una vez,
con la primera escritura; dos nombres distintos que se leerían como el mismo texto (`traffic_light`
y `traffic light`) se rechazan con `UNSUPPORTED_PROMPT` en lugar de fusionarse, y también un nombre
más largo que los 16 tokens que lee el codificador de texto de OWL, incluidos el inicial y el final,
que se rechaza una vez cargado el tokenizer y antes de cargar los pesos, nunca se recorta. La
puntuación es la sigmoide de la consulta, el mínimo es inclusivo y las cajas superpuestas se
suprimen entre clases como en Grounding DINO. Un nombre que la imagen no muestra puntúa bajo y no
recibe caja. **Las puntuaciones son más bajas que las de Grounding DINO**: en fotografías de COCO,
las respuestas correctas de OWLv2 puntuaron de 0.37 a 0.73 y las de OWL-ViT de 0.16 a 0.64, con una
taza por debajo de 0.1, así que el mínimo por defecto de `0.35` descarta muchas cajas de OWL-ViT;
bájalo, como hicieron las ejecuciones siguientes con `0.2`. OWLv2 rellena la imagen hasta un
cuadrado por abajo y por la derecha antes de redimensionar, así que sus cajas se escalan por el lado
más largo y se recortan a la imagen; OWL-ViT redimensiona sin relleno, así que cada eje se escala
por su propio lado. No se ofrece la detección guiada por imagen (one-shot).
`google/owlvit-large-patch14` es Apache-2.0 pero publica solo `pytorch_model.bin`, que la carga
exclusiva de safetensors rechaza, así que no se ofrece; escrito como conexión, su descarga se
rechaza con `INFERENCE_SECURITY_RESTRICTED`.

**UperNet ConvNeXt etiqueta cada píxel con una clase: segmentación semántica.** El driver `upernet`
ejecuta checkpoints `UperNetForSemanticSegmentation`, familia
`upernet.UperNetForSemanticSegmentation`. Los dos curados se entrenaron con las 150 categorías de
escena de ADE20K (`wall`, `floor`, `person`, `television receiver`, ...). Se le pregunta con los
nombres de clase del esquema (`class_list`) para `semantic` y responde solo en `mask`. Pedirle
`segment`, `detect` o `classify`, un `polygon` o una `bbox`, o usar palabras, puntos o ningún prompt
se rechaza con `UNSUPPORTED_TASK`, `GEOMETRY_NOT_PRODUCED` o `UNSUPPORTED_PROMPT` antes de cargar un
modelo.

- **Correspondencia de clases.** Los nombres de una categoría son su etiqueta y, cuando la etiqueta
  contiene comas (`building, edifice`), cada parte. Una clase del esquema reclama toda categoría que
  tenga un nombre igual al suyo sin distinguir mayúsculas, con `_` y `-` leídos como espacios:
  `television_receiver` pide `television receiver`. No hay otros sinónimos ni plurales. Una clase
  del esquema puede reclamar varias categorías, y sus píxeles forman una sola máscara. Una categoría
  que reclamarían dos clases del esquema va a la que aparece primero. Una etiqueta queda bajo el
  nombre de clase tal como lo escribe el esquema. Una ejecución en la que ninguna clase coincide se
  rechaza con `UNSUPPORTED_PROMPT` una vez leídas las etiquetas del modelo. Las etiquetas de los
  checkpoints curados son nombres simples; ninguna contiene una coma.
- **Propiedad de los píxeles.** El argmax se aplica sobre las 150 categorías, nunca solo sobre las
  pedidas. Un píxel cuya categoría principal ninguna clase del esquema reclama queda sin etiquetar.
  Nunca se entrega a la siguiente mejor clase pedida, y no se inventa ninguna clase para él. La
  cabeza de ADE20K no tiene categoría de fondo, así que aquí "sin etiquetar" significa siempre "una
  categoría que el esquema no pidió". Las máscaras nunca se superponen, y cada clase recibe como
  máximo una máscara por imagen. No se distingue ninguna instancia, ni se deriva ningún polígono ni
  caja.
- **Resolución.** Los logits del modelo se redimensionan bilinealmente a la altura y el ancho propios
  de la imagen, en la orientación en que se midió la imagen, y el argmax se toma allí. Las etiquetas
  nunca se sobremuestrean. Este es el posprocesamiento semántico de `transformers`, hecho por bandas
  de filas. Una imagen de 4032 x 3024 tardó 0.5 s en caliente en una GPU con un pico de 882 MiB. El
  posprocesamiento propio de la biblioteca pidió una asignación de 6.8 GiB para la misma imagen y
  falló.
- **Confianza.** La confianza de una máscara es la media, sobre sus píxeles, de la probabilidad
  softmax de la categoría principal de cada píxel. Una máscara por debajo del mínimo se descarta, y
  sus píxeles quedan sin etiquetar. Las máscaras llegan en el orden del esquema.
- **Revisión y exportación.** Una máscara propuesta o preetiquetada se almacena, corrige, publica en
  releases y exporta como cualquier otra máscara. La procedencia registra la tarea `semantic` y el
  prompt `class_list`. `segmentation-png` escribe el mapa de clases con ID de 1 en adelante en el
  orden del esquema y 0 para el fondo. Un píxel sin etiquetar se escribe como 0, así que no se
  distingue del fondo, y la lista `ignore` del descriptor siempre está vacía: VisionSet no tiene
  ninguna etiqueta de ignorar que escribir. El editor y la ruta de actualización de anotaciones no
  imponen propiedad exclusiva. Una máscara corregida que se superpone con la de otra clase se
  conserva tal como se dibujó. Al exportar, el ID menor se queda con los píxeles en disputa, y el
  descriptor los cuenta en `visionset.overlaps`.

Solo los tamaños tiny y base publican `model.safetensors`; `upernet-convnext-small` y `-large`
publican solo `pytorch_model.bin` y no se ofrecen. Tampoco se ofrecen checkpoints de SegFormer ni de
Mask2Former; [admisión de modelos](architecture/backend/model-admission.md#semantic-segmentation-candidates)
explica por qué, y su [revisión de Mask2Former](architecture/backend/model-admission.md#mask2former-candidates)
cubre también las variantes de instancias y panópticas: no se ofrece ninguna tarea panóptica.
La [revisión de RF-DETR Keypoint Preview](architecture/backend/model-admission.md#rf-detr-keypoint-preview-candidate)
registra por qué ese checkpoint tampoco ofrece ninguna tarea de pose ni de caja de persona.

**Se lee del modelo, nunca de su nombre.** El valor viene del `model_type` que declara la
configuración descargada (calificado por una de sus `architectures` declaradas cuando un driver
instalado sirve una sola cabeza de ese tipo, como ocurre con RF-DETR-Seg y UperNet), el mismo dato
que decide qué adaptador lo ejecuta, así que los modelos que se ejecutan y los que declaran son la
misma lista. Comparar por ID de modelo respondería con seguridad sobre cada modelo del que esta build
nunca ha oído, y el error solo saldría a la luz como un rechazo en lo profundo de una solicitud.

**Vacío significa que todavía no se sabe nada**, lo que ocurre de cuatro maneras: los pesos nunca se
descargaron, así que nada ha leído una configuración; la configuración no declaró ningún tipo de
modelo; declaró uno que ningún driver instalado sirve; o es una conexión `http` a la que nadie ha
preguntado aún (consulta [Preguntar a un endpoint qué responde](#asking-an-endpoint-what-it-answers)).
Vacío no es un rechazo: el servidor sigue juzgando cada solicitud por sí misma. Solo dice que ninguna
herramienta puede confiar en esta conexión.

**Se registra cuando llegan los pesos** (o, para una conexión `http`, cuando se pregunta a su
endpoint), porque es el primer momento en que se puede saber sin acceder a una red. Editar una
conexión para apuntar a otro modelo o revisión, donde aún se permite, vuelve a borrarlo: nada ha
leído el nuevo, y una respuesta obsoleta se lee exactamente como una reciente; consulta
[El modelo que nombra una conexión queda fijo una vez
configurada](#which-model-a-connection-names-is-fixed-once-it-is-set-up). Una conexión creada antes
de que esto se publicara obtiene su respuesta la primera vez que algo la lee, a partir de archivos
que ya están en tu disco.

## Preguntar a un endpoint qué responde

Las capacidades de una conexión local se leen de su configuración descargada. Las de una conexión
`http` hay que **preguntarlas**: su modelo se ejecuta en otra parte, y este workspace nunca lo carga.
La acción `test_endpoint` hace la pregunta (una solicitud a la `endpoint_url` de la conexión) y
registra lo que volvió: lo que declaró el endpoint pasa a ser `offers`, `capabilities` y `produces`
de la fila, y `provider_id` registra el driver que preguntó (`http`, salvo que la fila ya nombrara
otro). Hasta entonces, una conexión `http` no declara nada (su fila en la página Models no lleva
insignia de capacidad y solo responde al chip **All**), y se rechaza con
`INFERENCE_CONNECTION_NOT_SET_UP` nombrando `test_endpoint`.

Preguntar de nuevo vuelve a consultar y sobrescribe. Apuntar la conexión a otro endpoint olvida la
respuesta anterior, por el mismo razonamiento con que un modelo movido olvida su familia: lo que
declaró el endpoint anterior no dice nada sobre el nuevo.

También es la prueba de accesibilidad. Un endpoint al que no se puede llegar, que no responde a
tiempo, que responde un estado fuera de 2xx o que responde fuera del contrato es
`INFERENCE_ENDPOINT_UNAVAILABLE` (un 502, porque la solicitud estaba bien y este programa está bien y
el otro extremo no respondió), y el mensaje nombra el endpoint y lo que ocurrió. En ese caso no se
registra nada.

Por HTTP es `POST /inference/connections/{id}/test-endpoint`, que responde `200` con la conexión. En
la terminal, `visionset inference test-endpoint NAME_OR_ID`. Por MCP,
`test_inference_connection`. Los tres rechazan una conexión local con
`INFERENCE_CONNECTION_NOT_TESTABLE`: no hay ningún endpoint al que preguntar.

## Servir un modelo por HTTP: el contrato del endpoint

`endpoint_url` es **una sola URL**, y el endpoint que hay detrás responde dos solicitudes. No se le
añade nada; una barra final no importa.

**`GET endpoint_url`** describe el endpoint:

```json
{ "model_ref": "acme/segmenter@3f2a9c…", "capability": "point_suggest" }
```

`capability` es `point_suggest` o `text_detect`: exactamente una. Un endpoint que responde más de
una pregunta declara en su lugar **ofertas**, cada una con una tarea, el prompt con el que se le
pregunta y las formas en las que responde:

```json
{
  "model_ref": "acme/detector@3f2a9c…",
  "offers": [
    { "task": "detect", "prompt": "text_detect", "produces": ["bbox"] },
    { "task": "segment", "prompt": "text_detect", "produces": ["mask"] }
  ]
}
```

**Todas las ofertas de un endpoint comparten un solo prompt, hasta que los clientes lean ofertas.**
Una conexión sigue publicando `capabilities` y `produces` junto a sus ofertas, y para un solo prompt
significan lo que siempre significaron; sirve un segundo prompt desde un segundo endpoint. Cada par
`(task, prompt)` aparece una vez, y una oferta nombra solo aquello en lo que una respuesta puede
convertirse aquí:

| Prompt | Ofertas que puede declarar un endpoint |
| --- | --- |
| `point_suggest` | `detect` en `bbox`, `segment` en `polygon` |
| `text_detect` | `detect` en `bbox`, `segment` en `polygon` o `mask`, `obb` en `obb` |

Un endpoint puede enviar `capability` junto a `offers` para builds anteriores, siempre que sea el
prompt de las ofertas. Cualquier otra cosa (una tarea, un prompt o una forma desconocidos, `depth`,
una combinación fuera de la tabla, ofertas bajo dos prompts, un par duplicado, una `capability` que
las ofertas contradigan) se rechaza como `INFERENCE_ENDPOINT_UNAVAILABLE` nombrando lo que estaba
mal, y no se registra nada. Una única `capability` se lee como las ofertas que siempre significó:
una oferta `detect` en `bbox` y una oferta `segment` en `polygon`, bajo ese prompt. `model_ref` dice
qué es el endpoint aquí, y solo se comprueba que no esté en blanco: es el `model_ref` que lleva cada
respuesta POST descrita abajo, no este, el que sella la procedencia de una anotación cuando se
acepta una sugerencia.

**`POST endpoint_url`** predice. El cuerpo es una solicitud JSON y la respuesta es JSON:

```json
{
  "prompt": { "kind": "points", "positive": [[412.0, 230.5]], "negative": [] },
  "minimum_confidence": 0.0,
  "targets": [ { "asset_id": "…", "media_type": "image/png", "content": "<base64 image bytes>" } ]
}
```

Un prompt de texto es `{ "kind": "text", "phrases": ["cat", "dog"] }`. La respuesta es
`{ "answers": [ … ] }` con **exactamente una respuesta por objetivo, emparejada por `asset_id`**:

- para `text_detect`,
  `{ "asset_id", "model_ref", "regions": [ { "label", "confidence", "geometry" } ] }`, donde
  `geometry` es el JSON de geometría propio de este proyecto:
  `{"type": "bbox", "x", "y", "width", "height"}` para una caja, o
  `{"type": "polygon", "points": [[x, y], …]}` para un contorno; el driver `http` integrado declara
  ambos para `text_detect`. Una región con otra forma la descarta una ejecución de preetiquetado y
  se cuenta como `incompatible_geometry`; a un endpoint que declaró **ofertas** se le exige
  cumplirlas, y una respuesta en una forma que sus ofertas de `text_detect` no nombraron se rechaza
  como `INFERENCE_ENDPOINT_UNAVAILABLE`;
- para `point_suggest`, `{ "asset_id", "model_ref", "segments": [ { "score", "mask" } ] }`, donde
  `mask` es un **PNG en base64 al tamaño propio del activo** y todo píxel distinto de cero está dentro
  de la máscara.

Una imagen en la que nadie encontró nada igual responde, con `regions` o `segments` vacíos: "no
encontró nada" y "no se miró" son hechos distintos. Todo lo que se salga de esta forma (una respuesta
faltante o de más, una máscara del tamaño equivocado, un `model_ref` en blanco) se rechaza como
`INFERENCE_ENDPOINT_UNAVAILABLE` con el motivo. Un tipo de prompt que la capacidad declarada del
endpoint no acepta se rechaza **antes** de hacer ninguna solicitud, como `UNSUPPORTED_PROMPT`.

**`minimum_confidence` también se aplica de este lado.** El endpoint puede devolver lo que quiera;
una región o un segmento por debajo del umbral se descarta de lo que registra este workspace, sea lo
que sea que el propio endpoint haya considerado digno de reportar.

**Una redirección que salga de `http` o `https` se rechaza**, nunca se sigue: un esquema que este
driver nunca prometió abrir no es uno en el que vaya a confiar sin avisar porque el endpoint apuntó a
él.

**Una redirección a otro origen se rechaza cuando la solicitud lleva una credencial**: el bearer
nunca se reenvía a un esquema, host o puerto distinto. **Tampoco se sigue una redirección a un host
que la [política de hosts](#which-hosts-an-endpoint-may-be) rechace**, con credencial o sin ella;
consulta el [modelo de amenazas](security.md).

**Ambas solicitudes llevan `Authorization: Bearer <value>`** cuando la conexión nombra una
`credential_env`, y ningún encabezado `Authorization` en absoluto cuando no; la siguiente sección
dice de dónde viene el valor.

## Autenticarse ante un endpoint

Un endpoint que pide una credencial la recibe por **indirección**: la conexión guarda el
**nombre de una variable de entorno**, nunca el secreto, y el proceso que habla con el endpoint
lee la variable de su propio entorno cada vez que lo hace. El valor se envía como token bearer y
no se escribe en ningún lado: ni en el workspace, ni en la respuesta HTTP, ni en un log.

Fue una decisión entre tres, y vale la pena saber qué no se eligió. Una **columna simple**
pondría el secreto en `visionset.db`, un archivo que viaja en cada respaldo y copia del
workspace, y necesitaría un campo de solo escritura, una visualización enmascarada y ocultar el
valor en cada listado para que no volviera a salir. El **keyring del sistema operativo** es una
dependencia que este paquete no tiene para nada más, y falta justo donde es más probable que se
consulte un endpoint alojado: un contenedor, una máquina sin interfaz gráfica, un runner de CI.
El nombre de una variable no cuesta nada, va y vuelve libremente porque no es un secreto, y
funciona igual para el servidor, el proceso worker que este lanza para una ejecución de
preetiquetado, la CLI y el servidor MCP, que leen el entorno en el que se iniciaron.

**Configurarla.** Exporta la variable donde se ejecuta VisionSet, antes de iniciarlo:

```bash
export ACME_TOKEN=…            # the secret, in the shell that starts the server
visionset server               # keep it running; use another terminal for the next command
visionset inference create remote --type http --model acme/detector --revision v3 \
    --endpoint https://models.example/predict --credential-env ACME_TOKEN
```

En el navegador, el mismo campo es **Credential variable** en el formulario de una conexión HTTP,
y la ayuda junto a él dice qué es: el nombre de una variable, no el secreto. Por MCP es
`credential_env` en `create_inference_connection` y `update_inference_connection`. En Docker es
una entrada `environment:` en el servicio que ejecuta el servidor. Reinicia el proceso después de
cambiar el valor de la variable; se lee al momento de la llamada, así que el valor nuevo se usa en
la siguiente solicitud, pero un proceso nunca ve una variable exportada después de iniciarse.

**Qué se rechaza, y cuándo.** El nombre se verifica al guardarlo (letras, dígitos y guiones
bajos, sin empezar con un dígito, la grafía que acepta cualquier shell), y una conexión `local` no
puede llevar ninguno. Que la variable esté **definida** se verifica cuando está por necesitarse:
una conexión que nombra una variable que el proceso no encuentra se rechaza **antes de hacer
cualquier solicitud**, como `INFERENCE_ENDPOINT_UNAVAILABLE` con el nombre de la variable, tanto
desde **Test endpoint** como desde cualquier predicción. El remedio está en el entorno, no en el
endpoint, y el mensaje lo dice; una solicitud enviada sin la credencial habría sido rechazada por
el otro extremo con un estado que no nombra nada.

**Una credencial dentro de la URL se rechaza.** `https://user:secret@host/` es justo la forma que
esta indirección existe para reemplazar, así que `create` y `update` rechazan un `endpoint_url`
con un usuario o una contraseña, como `INFERENCE_CONNECTION_INVALID` que remite a
`credential_env`. El rechazo nunca cita la URL. La misma verificación al escribir rechaza un
endpoint que no sea una URL `http` o `https` con un host (incluidos `file://`, `javascript:` y el
texto libre), así que una URL así ya no se guarda para descubrirse solo cuando se prueba el
endpoint. Una fila guardada antes de estas verificaciones aún se carga y aún se puede editar.
Consultarla o predecir con ella se rechaza, como `INFERENCE_ENDPOINT_UNAVAILABLE`, nombrando la
conexión y no la URL.

Un secreto va en `credential_env`, **no en la cadena de consulta de la URL**. La cadena de
consulta se acepta, porque muchos endpoints comunes llevan ahí parámetros inofensivos. Sin
embargo, todo mensaje sobre un endpoint imprime solo su host y puerto, nunca su ruta ni su
consulta.

**Un error que cita al endpoint nunca cita la credencial.** Cuando un endpoint rechaza una
solicitud, su respuesta se cita en la frase de error guardada, recortada a 200 caracteres. Un
endpoint que devuelve el token bearer que rechazó pondría el secreto en una frase que se guarda y
se muestra, así que el valor exacto se reemplaza por `[redacted]` antes del recorte. La garantía
es el reemplazo del valor exacto del token enviado; un endpoint que devuelve una copia
transformada de él no está cubierto.
`tests/security/test_inference_credentials_never_logged.py` verifica logs, stdout, stderr y el
texto de error en llamadas exitosas, en fallidas y en una ejecución rechazada.

**Borrarla.** Al editar, `null` deja el campo como está, igual que en cualquier otro; la **cadena
vacía** lo borra, así que se puede avisar de que un endpoint ya no quiere credencial. Un campo
vaciado en el formulario envía exactamente eso.

**Qué variables se pueden nombrar.** Algunos nombres están reservados y se rechazan al guardarlos
y de nuevo antes de leerlos, como `INFERENCE_CONNECTION_INVALID` e
`INFERENCE_ENDPOINT_UNAVAILABLE` respectivamente, comparados sin distinguir mayúsculas:

- configuraciones del proceso que nunca son una credencial: `PATH`, `HOME`, `USER`, `USERNAME`,
  `LOGNAME`, `SHELL`, `PWD`, `OLDPWD`, `LANG`, `LANGUAGE`, `LC_ALL`, `TERM`, `TMPDIR`, `TMP`,
  `TEMP`, `HOSTNAME`, `DISPLAY`, `SSH_AUTH_SOCK`, `SSH_AGENT_PID`, `XDG_RUNTIME_DIR`,
  `LD_PRELOAD`, `LD_LIBRARY_PATH`, `PYTHONPATH` y `VIRTUAL_ENV` (`NON_CREDENTIAL_ENV_NAMES`);
- todo nombre que empiece con `VISIONSET_`, `MLFLOW_` o `AWS_`: la configuración propia de
  VisionSet, las credenciales del servidor de tracking y las de la cuenta en la nube
  (`NON_CREDENTIAL_ENV_PREFIXES`, ambas en `src/visionset/kernel/domain/inference.py`).

**Cualquier otra variable del proceso se puede nombrar**, y su valor se envía al endpoint como
bearer: `HF_TOKEN` deliberadamente no está reservada, porque un endpoint de Hugging Face la
quiere, y lo mismo vale para cualquier otro secreto que el proceso tenga. Por lo tanto, quien
pueda crear una conexión puede entregar ese valor a un host `https` que elija. **En un servidor al
que otros puedan acceder, define `VISIONSET_INFERENCE_CREDENTIAL_ENVS`** (abajo): cuando está
definida, **solo** se aceptan los nombres que enumera.

## Qué hosts puede tener un endpoint

El endpoint es el único lugar al que VisionSet envía una solicitud a una dirección elegida por
quien llama, y la credencial viaja con ella, así que el host se verifica **cuando se guarda el
endpoint o la variable de la credencial, y de nuevo antes de cada solicitud**. El valor
predeterminado es local-first y no requiere configuración:

- **Permitidos:** loopback (`127.0.0.0/8`, `::1`, `localhost`), los rangos privados
  (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`, `fc00::/7`) y cualquier nombre DNS: un modelo
  en esta máquina o en la LAN es el caso común.
- **Rechazados:** las direcciones no especificadas (`0.0.0.0/8`, `::`), que Linux conecta con esta
  máquina; las de enlace local (`169.254.0.0/16`, `fe80::/10`), donde responden los servicios de
  metadatos de la mayoría de las nubes; y las direcciones conocidas de metadatos en la nube fuera
  de esos rangos, `fd00:ec2::254` de AWS y `100.100.100.200` de Alibaba Cloud. Esta regla no
  conoce un servicio de metadatos en ninguna otra dirección. Toda grafía numérica que acepte el
  resolutor del sistema se lee como la dirección que nombra: una dirección IPv4 embebida en IPv6
  (`::ffff:169.254.169.254`, `::169.254.169.254`, NAT64 `64:ff9b::a9fe:a9fe`, 6to4
  `2002:a9fe:a9fe::`), las formas decimal, hexadecimal y octal (`2852039166`, `0xA9FEA9FE`,
  `0251.0376.0251.0376`) y un punto final. Solo la forma IPv4-mapped cuenta como loopback para la
  regla de abajo; `::127.0.0.1` no.
- **Rechazados en cualquier forma:** un host con codificación porcentual o con un ID de zona IPv6,
  y uno que no sea ni una dirección IP ni un nombre ASCII de letras, dígitos, guiones, guiones
  bajos y puntos. El cliente HTTP decodifica un host así antes de conectarse, por lo que la
  política juzgaría un host y llegaría a otro. Un nombre internacional se escribe en su forma
  `xn--`.
- **Rechazado cuando hay una credencial configurada:** una URL `http://` simple a cualquier host
  que no sea loopback, porque el bearer cruzaría la red en texto claro. `https://` se acepta en
  todo lugar que la regla anterior no rechace.

**Antes de una solicitud, el nombre también se resuelve.** Un nombre DNS que resuelve a una
dirección que la regla anterior rechaza se rechaza como `INFERENCE_ENDPOINT_UNAVAILABLE`, así
que un nombre apuntado a un servicio de metadatos se detecta igual que la dirección literal. Solo
un nombre simple llega a este paso (toda otra forma se rechazó arriba), así que un nombre que no
resuelve no es un rechazo: la conexión que sigue falla por sí sola, nombrando el host. La
respuesta se verifica y luego la solicitud vuelve a resolver, así que un resolutor que responde
distinto un momento después (DNS rebinding) queda acotado, no cerrado.

**Cada redirección se juzga igual**, antes de seguirla, y **los proxies del entorno se ignoran**:
`HTTP_PROXY`, `HTTPS_PROXY` y `ALL_PROXY` no se aplican a un endpoint de inferencia, así que el
host que juzgó la política es el host que se contacta.

**Una fila rechazada sigue siendo editable.** Una conexión guardada antes de esta regla, o
mientras un operador permitía su host, aún se carga, aún se puede renombrar y se rechaza
(nombrando la conexión, no la URL) cuando se consulta o predice. Una edición que cambie su
endpoint o su variable de credencial queda sujeta a la regla.

| Variable | Valor predeterminado | Efecto |
| --- | --- | --- |
| `VISIONSET_INFERENCE_ALLOWED_HOSTS` | sin definir | Nombres de host o direcciones IP separados por comas que quedan exentos de ambas reglas de host: un endpoint que de verdad es de enlace local, o un endpoint de la LAN consultado con una credencial por `http`. La coincidencia es exacta y sin distinguir mayúsculas; una dirección IPv6 puede ir entre corchetes, y cualquier grafía de una dirección listada coincide con ella. Sin comodines, puertos, esquemas ni rutas: una entrada que no sea un host a secas rechaza las escrituras y solicitudes de toda conexión `http`, nombrando la entrada, en lugar de ignorarse. |
| `VISIONSET_INFERENCE_CREDENTIAL_ENVS` | sin definir | Nombres de variables separados por comas. Si está definida, una conexión solo puede nombrar estos como su `credential_env`; una entrada que no sea un nombre de variable, o un valor que no nombre ninguna (como `,`), se rechaza de la misma manera. Sin definir o en blanco, se acepta cualquier nombre no reservado. |

Ambas se leen del entorno del proceso que hace el trabajo, cada vez que se necesitan (el
servidor, el worker que lanza una ejecución de preetiquetado, la CLI y el servidor MCP), así que
defínelas donde se inicia VisionSet, igual que la credencial.

## Sugerir una forma a partir de un clic

Una conexión cuyo modelo responde a *lugares* en vez de *palabras* (una que declara
`point_suggest`) puede proponer una forma para lo que esté bajo un punto. Una llamada, un activo,
un conjunto de puntos:

```http
POST /inference/suggest
{
  "project_id": "…", "asset_id": "…", "connection_id": "…",
  "positive": [{"x": 412.0, "y": 233.0}],
  "negative": [],
  "allowed_geometries": ["polygon"]
}
```

```json
{
  "model_ref": "some/segmenter@abc123",
  "confidence": 0.87,
  "regions": [
    {
      "geometry": {"type": "polygon", "points": [[404.0, 221.0], …]},
      "contour": [[404.0, 221.0], …]
    }
  ],
  "applied": {"tolerance": 1.0},
  "parameters": ["tolerance"]
}
```

**Los puntos están en los píxeles propios del activo**, el mismo sistema de coordenadas que usa
toda geometría de un proyecto. `positive` dice *esto*; `negative` dice *eso no*, que es la manera
de recortar una primera respuesta demasiado entusiasta sin volver a empezar. Refinar significa
enviar de nuevo los puntos acumulados, no una diferencia: la llamada no conserva estado sobre tu
gesto, así que los mismos puntos siempre responden igual.

**Todo punto tiene que estar sobre el activo**, positivos y negativos por igual: `x` en
`[0, width]` e `y` en `[0, height]`, con ambos extremos incluidos. Un solo punto fuera rechaza la
solicitud completa con 422 `PROMPT_POINT_OUT_OF_BOUNDS`, nombrando la coordenada que enviaste y
el tamaño del activo. Nada se ajusta al borde y nada se descarta, porque ambas cosas responderían
una pregunta que no hiciste: un segmentador que recibe una coordenada fuera de la imagen igual
devuelve una máscara, con una confianza adjunta, y esa confianza no se refiere a nada.

**`allowed_geometries` está acotado por tu esquema y se elige dentro de él.** La respuesta vuelve
en uno de los tipos que nombraste o no vuelve: nombra `polygon` y obtienes el contorno; nombra
solo `bbox` y obtienes la extensión de ese contorno; nombra un tipo que no contenga ninguna forma
y `regions` viene vacío. Cada tipo que envíes debe ser uno que admita alguna clase de tu esquema:
responder en un tipo que tu esquema rechazaría te daría una sugerencia que no se puede aceptar. El
servidor verifica esto contra el esquema del proyecto (la versión activa y la versión fijada por
cualquier lote que contenga el activo), no contra lo que diga la solicitud: un tipo que ninguna
clase admite se rechaza con 422 `GEOMETRY_NOT_PRODUCED`, y un proyecto sin esquema da 404
`SCHEMA_NOT_FOUND`.

**Cuáles enviar lo decides tú, y eso importa**, porque esta ruta prefiere el polígono siempre que
se nombren ambos. Una clase que acepta caja *y* polígono, consultada por ambos, siempre vuelve
como polígono. Si tu usuario tiene en la mano una herramienta de caja, envía solo `["bbox"]`:
enviar ambos responde pasando por encima de la herramienta que sostiene, sin nada en su pantalla
que lo diga. El cliente del propio editor de anotaciones hace exactamente esto
(`suggestGeometriesFor`, acotado mediante la misma resolución que lee la barra de herramientas).

**`label_class` pregunta si la respuesta ya está etiquetada.** Es opcional: la clase con la que se
guardaría una forma aceptada. Cada región incluye entonces `already_labeled`: `true` cuando
[repite una etiqueta](batches.md#proposing-before-writing) de esa clase ya guardada en la imagen y
`false` cuando no. Sin `label_class` no se compara nada y `already_labeled` es `null`, porque la
regla se aplica por clase. Una coincidencia no rechaza nada: la forma todavía se puede guardar. La
clase nunca se envía al modelo. Una clase que el esquema no declara, o que no admite todos los tipos
de `allowed_geometries`, responde 422 `GEOMETRY_NOT_PRODUCED`. Solo se comparan las etiquetas
guardadas en el momento de la solicitud, y `already_labeled` describe la forma tal como se devolvió:
si la simplificas de nuevo desde `contour`, o la guardas con otra clase, deja de ser válido.

**Un `regions` vacío es una respuesta exitosa sin nada que proponer**: un clic en un fondo vacío,
un modelo menos seguro de lo que pediste o una forma demasiado delgada para ser un polígono.
`model_ref` sigue ahí, porque es lo que una sugerencia aceptada tiene que llevar, y también
`parameters`, porque quien llegó a una respuesta vacía a fuerza de ajustes necesita los controles
para salir de ella.

`confidence` es un solo número para toda la respuesta y no uno por forma. El modelo puntuó una
máscara; las piezas recortadas de ella son esa misma afirmación vista por partes, y un número
aparte para cada una sería una precisión que nadie expresó.

## Qué pasa con la máscara, y lo único que puedes mover

Un segmentador responde con una cuadrícula de booleanos. Convertirla en un polígono o una caja es
una cadena fija, y toda ella ocurre aquí, no dentro de lo que ejecutó el modelo, así que un
segundo segmentador la hereda en lugar de reimplementarla, y ninguna de estas configuraciones
llega nunca al modelo.

1. **Qué piezas** de la máscara se vuelven formas.
2. **Cerrar los huecos** en ellas que sean más estrechos que un alcance.
3. **Trazar** el límite de lo que queda a lo largo de los bordes de los píxeles, y suavizarlo una
   vez.
4. **Simplificar** ese límite dentro de una tolerancia que tú eliges.

La bifurcación por geometría ocurre después del segundo paso: una clase de polígono aplica los
pasos 3 y 4 a la pieza que señalaste, una clase de caja toma una sola extensión sobre todas las
piezas que sobrevivieron. Por eso una caja no se mueve cuando `tolerance` sí.

| Configuración | Qué mueve | Se aplica a |
| --- | --- | --- |
| `tolerance` | una distancia en píxeles del activo; cada punto del contorno trazado queda a lo sumo a esa distancia del polígono | polygon |

Es opcional y su valor predeterminado es `1.0`. Se rechaza fuera de `0.25` a `16`, nunca se
ajusta al límite: un valor ajustado reportaría una tolerancia que el servidor no aplicó.

**Antes había aquí dos configuraciones que ya no están** (#557). Cuán ancho puede ser un hueco
para cerrarse y cuántas piezas se vuelven formas se siguen decidiendo, con valores fijos que nadie
pide. Como controles no hacían nada en la máscara limpia y única de siempre (cada posición daba
una forma idéntica), así que se veían como perillas sin conexión, y solo se podían configurar mal
en el caso poco común. Su valor está en el predeterminado y no en la elección. Volverán como
configuraciones si aparece una necesidad real de elegir.

**La tolerancia es una distancia, y esa es toda la promesa.** Cada punto del contorno trazado
queda a lo sumo a `tolerance` píxeles del polígono que recibes, así que el número significa lo
mismo en algo de ocho píxeles de ancho que en algo de ochocientos, y sabes qué obtendrás antes de
moverlo. Un píxel sigue de cerca la máscara en cualquier objeto; dieciséis da una forma aproximada
para acomodar a mano. En el editor, `[` la duplica y `]` la reduce a la mitad, y el control
deslizante recorre una escala de duplicaciones entre ambos extremos.

**El contorno es el borde de la máscara, suavizado.** El trazo recorre el límite entre los píxeles
encendidos y apagados (así que un solo píxel es su cuadrado unitario y no un punto), y una pasada
de recorte de esquinas sobre esas aristas unitarias convierte la escalera que impone una
cuadrícula de píxeles en una línea suave, sin mover ninguna esquina real más de medio píxel. Ese
anillo suavizado, reducido una vez a un cuarto de píxel, es el `contour` que lleva cada respuesta.

**Las motas se descartan primero, y un clic nunca se vuelve un trabajo de limpieza.** Una máscara
suele llevar más de una pieza separada (un resto de antialiasing en un borde, un reflejo, una
mancha del mismo color en otro lado), y todo lo que sea menor que una veinteava parte de la pieza
más grande se descarta antes de que algo más mire la máscara.

**Un polígono es la pieza que señalaste, no la más grande del fotograma.** Cuál de las
sobrevivientes querías es una pregunta que solo los puntos pueden contestar, así que la elección se
hace a partir del prompt: un punto dentro de una pieza elige esa pieza; varios puntos dentro de
varias piezas eligen la más grande de *esas*, porque dos positivos describen un objeto en vez de
proponer dos, y entre dos piezas de exactamente el mismo tamaño responde aquella cuyo primer tramo
viene antes; y un punto que no está dentro de ninguna elige la pieza más cercana, ya que una máscara
no necesita cubrir el píxel exacto en el que hiciste clic. Los puntos negativos nunca seleccionan:
dicen lo que la forma no es, y la pieza se elige antes de conocer su forma.

Elegir la pieza que por casualidad tuviera el píxel encendido más arriba y a la izquierda sería
una regla distinta y peor: es un dato sobre dónde cayó el ruido, no sobre lo que pediste.

**Una caja es una sola caja sobre todas las piezas sobrevivientes.** Un prompt de puntos significa
*este objeto*, y una máscara que llega en varias piezas es casi siempre un objeto visto alrededor
de una oclusión: una baranda que cruza un animal, un poste delante de un auto. Las dos
alternativas fallan justo en ese caso: la pieza más grande sola corta el objeto en la oclusión, y
una caja por pieza anota una cosa dos veces.

**`parameters` dice qué configuraciones se aplican aquí**, para el tipo de forma que producirá tu
`allowed_geometries`. Una caja no tiene contorno, así que la tolerancia no tiene nada que hacerle
y la lista vuelve **vacía**, que es la forma de decirle a un cliente que no ofrezca ningún ajuste.
Un cliente muestra lo que la lista enumera y no calcula nada de eso por su cuenta.

**Cerrar huecos no es rellenar agujeros encerrados**, y vale la pena decirlo porque la lectura
obvia es la otra. El trazado del límite recorre el anillo *exterior* de una forma y un polígono es
un anillo sin interior, así que un agujero encerrado es invisible para la respuesta: rellenar un
agujero de 8x8 en un cuadrado de 20x20 cambia la máscara y deja el contorno trazado idéntico byte
por byte. Lo que sí alcanza el cierre son las muescas y entrantes que un segmentador le muerde a
un borde, que son justo lo que vuelve irregular un contorno. Su alcance crece con la pieza y se
detiene en unos pocos píxeles: más allá de eso, un hueco es un rasgo de la forma y no un artefacto
del trazado.

**`contour` es el contorno del que se redujo la forma**, en los píxeles propios del activo, y está
para que un cliente pueda volver a aplicar la tolerancia sin volver a preguntar. Son los mismos
puntos que redujo el servidor, lo cual importa: la simplificación no es anidada, así que un
cliente que partiera de cualquier otra cosa no podría apegarse a la respuesta del servidor. Una
caja no lleva ninguno, porque es una extensión y no algo reducido a partir de otra cosa.

**`regions` es una lista que contiene como máximo una forma.** Un clic pregunta por un objeto, y
ambas geometrías responden con uno; una máscara en varias piezas no se divide en varias
propuestas. Varios objetos independientes se piden deliberadamente, con palabras: consulta
[Detectar todas las instancias de una clase](#detecting-every-instance-of-a-class).

### No se escribe nada, y el primer clic es el lento

Preguntar no es anotar. La respuesta es una propuesta: convertirla en anotación es una escritura
de anotación común que lleva `provenance: model`, el `model_ref` de esta respuesta y su
`confidence`. Descartarla no cuesta nada, porque nada se registró.

Un segmentador lee la imagen completa una vez y luego responde cualquier cantidad de clics a
partir de esa lectura, así que la **primera** llamada para un activo paga la codificación y las
siguientes no. Esa lectura en caché es lo único que la llamada deja: una optimización, no un
registro. Vive en el proceso del servidor, tiene un límite de tamaño, y un reinicio no te cuesta
más que la latencia del siguiente primer clic.

### Cuando rechaza

La conexión se resuelve antes que el activo, a propósito: si estás a medio configurar una
conexión, deberías enterarte de la conexión y no de un activo que nunca fue el problema. Una
conexión cuyos pesos aún no están aquí es `INFERENCE_CONNECTION_NOT_SET_UP` y nombra `download`
como remedio; una conexión `http` a la que nadie ha consultado todavía recibe el mismo código,
nombrando `test-endpoint`; una cuyo modelo responde a palabras en vez de lugares es
`UNSUPPORTED_PROMPT`. Una conexión `http` cuyo endpoint no responde según el contrato
(inalcanzable, lento o con un cuerpo fuera de él) es `INFERENCE_ENDPOINT_UNAVAILABLE`, un 502.

Lo último sigue siendo la ley y se sigue aplicando en cada llamada. Simplemente ya no es como una
persona se entera: un cliente con `capabilities` en mano puede abstenerse de preguntar, por eso el
editor ahora lo dice una sola vez en el panel en lugar de acumular un rechazo por clic.

## Detectar todas las instancias de una clase

Una conexión cuyo modelo responde a *palabras* (una que declara `text_detect`) puede proponer
todas las instancias de una clase en una imagen. Es la forma deliberada de pedir varios objetos a
la vez, junto a la sugerencia por punto, que pregunta por uno:

```http
POST /inference/detect
{
  "project_id": "…", "asset_id": "…", "connection_id": "…",
  "label_class": "car",
  "allowed_geometries": ["bbox", "polygon"]
}
```

```json
{
  "model_ref": "IDEA-Research/grounding-dino-tiny@main",
  "phrase": "car",
  "candidates": [
    {"id": "c0", "label_class": "car", "label": "car",
     "geometry": {"type": "bbox", "x": 40.0, "y": 80.0, "width": 90.0, "height": 70.0},
     "confidence": 0.91},
    {"id": "c1", "label_class": "car", "label": "car",
     "geometry": {"type": "bbox", "x": 160.0, "y": 82.0, "width": 88.0, "height": 69.0},
     "confidence": 0.82}
  ],
  "discarded": {"unmapped_label": 0, "incompatible_geometry": 0, "out_of_bounds": 0,
                "below_minimum_confidence": 1, "over_limit": 0},
  "limit": 100,
  "already_labeled": ["c1"]
}
```

**Una clase, una frase.** Al modelo se le pide `phrase`, que de forma predeterminada es el nombre
de la propia clase: la frase con la que una
[ejecución de preetiquetado](batches.md#pre-labeling) pide esa clase. `minimum_confidence` toma el
predeterminado del preetiquetado, `0.35`, porque ambos leen la misma puntuación del detector. Una
conexión cuyo modelo solo clasifica, como SigLIP 2, no encuentra instancias y se rechaza con
`UNSUPPORTED_TASK`.

**Un candidato es una región que la clase puede contener.** Su etiqueta debe nombrar la frase
pedida, sin distinguir mayúsculas; su forma debe ser una de `allowed_geometries` que el modelo
declare; debe superponerse con el activo; y su puntuación debe ser de al menos
`minimum_confidence`. Toda otra región se descarta y se cuenta en `discarded` por motivo: nunca se
reetiqueta, y nunca se redibuja en una forma en la que no fue respondida. Un modelo que dibuja
cajas responde cajas, sin importar qué más admita la clase; una solicitud en la que ninguna de
`allowed_geometries` es una forma que el modelo dibuje se rechaza con `GEOMETRY_NOT_PRODUCED` en
lugar de responderse vacía. Lo mismo ocurre con una `label_class` que el esquema no declare y con
un `allowed_geometries` que nombre una forma que esa clase no admite.

**Cada candidato lleva su propia puntuación.** `confidence` es el número que el propio modelo da
a ese candidato, y un candidato aceptado se escribe con él. Una detección no se reduce a partir de
un contorno, así que un candidato no tiene `contour` ni hay tolerancia que aplicarle.

**Orden y límite.** Los candidatos vienen primero por mayor confianza, luego por el borde superior
y después por el izquierdo de su geometría. Vuelven como máximo `limit` (100); los de menor
confianza que excedan ese número se cuentan como `over_limit`. `id` es la posición del candidato
en ese orden, empezando por `c0`, y no significa nada fuera de esta respuesta. Un `candidates`
vacío es una respuesta exitosa.

**`already_labeled` enumera los candidatos que coinciden con una etiqueta guardada.** Contiene el
`id` de cada candidato que [repite una etiqueta](batches.md#proposing-before-writing) de
`label_class` que ya está en la imagen. Siguen en `candidates`, y guardar uno agrega una segunda
etiqueta, así que déjalos fuera salvo que eso sea lo que quieres.

**Los candidatos superpuestos no se fusionan.** La superposición por sí sola no convierte dos
respuestas en un objeto, y el modelo ya aplicó su propia supresión; la
[fusión](architecture/backend/inference.md#candidate-fusion) del SDK no se ejecuta aquí.

**No se escribe nada.** Igual que con una sugerencia, aceptar un candidato es una escritura de
anotación común que lleva `provenance: model`, `model_ref` y la `confidence` de ese candidato. No
hay tarea, ni cambio de progreso, ni estado de preetiquetado: no se llega a la ruta de escritura
del preetiquetado por lotes.

**Se ejecuta en el servidor.** La conexión se verifica como lo hace el lanzamiento de un
preetiquetado: debe estar configurada (`INFERENCE_CONNECTION_NOT_SET_UP`), declarar `text_detect`
(`UNSUPPORTED_PROMPT` en caso contrario) y, para un modelo local, pasar la evaluación del runtime
(uno de los rechazos del runtime anteriores). Un proyecto, activo o conexión desconocidos dan 404,
un activo de nube de puntos es `UNSUPPORTED_MEDIA`, y un endpoint `http` fuera del contrato es
`INFERENCE_ENDPOINT_UNAVAILABLE`. No existe un detector del lado del navegador, y una solicitud
hecha con el destino Local del editor nunca se envía aquí en su lugar.

La ruta no se ofrece como herramienta MCP, por la misma razón que la ruta de sugerencia: es la
vista previa del editor, y un agente etiqueta mediante el preetiquetado y las herramientas de
anotación.

## Delinear lo que encuentra un detector

Un detector guiado por texto dibuja cajas; un segmentador delinea lo que hay dentro de una caja.
Consultados juntos, convierten los nombres de clase de un esquema en un polígono por objeto
encontrado. Configura dos conexiones, un detector como Grounding DINO u OWLv2 (`detect` a partir
de `text_detect`, en `bbox`) y un segmentador como SAM 2.1 (`segment` a partir de `box_suggest`,
en `polygon`), y nombra la segunda junto a la primera en una propuesta:

```http
POST /jobs/{job_id}/assets/{asset_id}/proposals
{ "connection_id": "<detector>", "segmenter_connection_id": "<segmenter>" }
```

En la línea de comandos es `inference propose JOB ASSET DETECTOR --segmenter SEGMENTER`, y por
MCP `propose_annotations` con `segmenter`. Los `offers` de una conexión dicen qué papel puede
cumplir, así que un cliente solo ofrece las parejas que pueden ejecutarse.

**Una propuesta por detección, en el orden del detector.** El esquema fijado es el prompt del
detector y cada caja se asigna a una clase exactamente como las de un detector solo; una caja sin
ninguna clase pedida se cuenta en `regions_discarded`, una fuera de la imagen en
`regions_out_of_bounds`, y una caja parcialmente fuera de la imagen se recorta a la imagen antes de
enviarse. Las cajas se envían juntas al segmentador, como un solo prompt de cajas en los píxeles
nativos del activo, y cada máscara que responde se vuelve un polígono mediante [el pipeline de
máscaras](#what-happens-to-the-mask-and-the-one-thing-you-can-move); una máscara en varias piezas
produce un polígono, como la de un clic. Una detección para la que el segmentador no dio un contorno
utilizable (una máscara vacía, del tamaño equivocado o por debajo de su mínimo) se descarta y se
cuenta en `instances_unsegmented`. Cuando el detector no encuentra nada, no se consulta al
segmentador. Se envían como máximo 100 detecciones al segmentador, porque el proveedor mantiene una
máscara de fotograma completo para cada una: se conservan las de mayor confianza (en los empates se
mantiene el orden del detector), y el resto se cuenta en `instances_unsegmented`. Las detecciones
con la misma clase, confianza y contorno se unen en una sola propuesta, como las de un modelo solo,
y no se cuentan.

**Dos números, nunca uno.** `confidence` es la puntuación del detector: la afirmación de que la
cosa es de esa clase, y lo que lleva una etiqueta aceptada. `mask_confidence` es la puntuación
propia del segmentador para el contorno, que se muestra al lado y nunca se combina con la otra.

**Ambas etapas se registran.** El `origin` de la propuesta nombra al segmentador, cuyo contorno es
la etiqueta, y su lista `components` enumera el detector y luego el segmentador, cada uno con su
conexión, modelo, revisión, tipo de prompt, driver y mínimo; `origin.class_minimum_confidence`
contiene los [mínimos por clase](batches.md#confidence-floors-by-class), si los hay, que reemplazan
al del detector, como en un pipeline de pose. Al aceptar se guardan las etapas en cada etiqueta
como [un registro compuesto](annotations.md#provenance-is-the-models-own-rule-not-the-services).
Cada propuesta se acepta por separado, mediante la misma aceptación que cualquier otra, y un
cambio en el modelo, la revisión o el driver de *cualquiera* de las dos conexiones, o la
eliminación de cualquiera, vuelve las propuestas pendientes `PROPOSAL_STALE`. El editor conserva
las etapas con cada etiqueta aceptada, así que una etiqueta que un deshacer recupera se vuelve a
escribir con ambas, verificadas contra las conexiones de la misma manera.

**Qué se rechaza, antes de cargar cualquiera de los modelos.** La misma conexión nombrada dos
veces es `PIPELINE_CONNECTION_REUSED`. Un detector sin una oferta de cajas guiada por texto, o un
segmentador sin una oferta por caja, es `UNSUPPORTED_PROMPT` o `UNSUPPORTED_TASK`. El pipeline
solo escribe polígonos: pedirle `bbox`, que es la propia respuesta del detector, es
`GEOMETRY_NOT_PRODUCED` en vez de una degradación silenciosa, y un esquema sin ninguna clase de
polígono es `SCHEMA_HAS_NO_DETECTABLE_CLASS`. `task` puede ser `segment` u omitirse, `prompt`
`text_detect` u omitirse, y `label_policy` `multi_label`. Un segmentador que responde desfasado
respecto de sus cajas es `SEGMENTER_ANSWER_MISALIGNED`, y no se propone nada.

**Límites.** Esto es segmentación de instancias de lo que el detector encuentra: no se afirma
ninguna salida semántica ni panóptica, y el segmentador no puede recuperar un objeto que el
detector pasó por alto. Una ejecución de preetiquetado sigue consultando un solo modelo; el
pipeline es una propuesta, un activo a la vez. Los prompts de caja se ofrecen para las familias
SAM (SlimSAM) y SAM 2; los segmentadores SAM 3 y `http` solo admiten puntos.

## Seguimiento a lo largo de una secuencia

Un detector responde una imagen a la vez. El seguimiento enlaza sus respuestas a través de los
fotogramas de una fuente de video o de secuencia de imágenes en
[tracks](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks), y los
propone para que una persona los acepte. Un modo de seguimiento es un flujo de trabajo sobre las
ofertas de un modelo, nunca una oferta en sí, así que no cambian los `offers` de ninguna conexión y
de un modelo listado para `detect` no se afirma por ello que haga seguimiento.

| Modo | Qué se ejecuta | Estado |
| --- | --- | --- |
| `detection_association` | La oferta `detect` de la conexión que responde en `bbox`, consultada una vez por cada activo distinto del rango, y luego una asociación determinista que enlaza cajas de fotograma a fotograma | Compatible con cualquier conexión que tenga esa oferta, incluidos los checkpoints admitidos de D-FINE, RF-DETR, Grounding DINO y OWL |
| `mask_propagation` | Una máscara guiada por prompt que la memoria propia de un modelo de video arrastra hacia adelante | Rechazado con `TRACKING_MODE_UNSUPPORTED`; consulta [el bloqueo](architecture/backend/inference.md#video) |

```http
POST /jobs/{job_id}/track-proposals
{ "connection_id": "<detector>", "source_id": "<video>", "start": 0, "end": 119,
  "association": { "iou_threshold": 0.5, "max_gap": 2, "minimum_track_length": 1 } }
```

La respuesta es `202` y una ejecución en segundo plano: consulta `GET /background-jobs/{id}` (sus
`processed` y `total` cuentan apariciones), cancélala con `POST /background-jobs/{id}/cancel` y
lee los tracks propuestos en `GET /jobs/{job_id}/track-proposals/{run_id}` cuando haya terminado
con éxito. Acepta los que una persona conserve con `POST /jobs/{job_id}/track-proposals/accept`,
devolviendo sin cambios cada track y el `origin`. En la línea de comandos la misma ejecución es
`track propose` (en línea) y `track accept-proposals`; por MCP, `propose_tracks` (en línea, pero
registrada como la misma fila: `get_track_proposals` vuelve a leer su `run_id`) y
`accept_track_proposals`. En el navegador la misma ejecución es *Track with a detector* en el
panel Tracks del editor de anotaciones: una línea de progreso, un botón para cancelar y una
revisión que dibuja cada propuesta como un fantasma punteado en la línea de tiempo de la secuencia
y no envía nada hasta *Accept selected*; la propagación de máscaras se muestra ahí y no está
disponible. Consulta [la región Tracks](ui/annotator.md).

**El rango.** `start` y `end` son posiciones que la fuente contiene, separadas como máximo por 300
apariciones. Los fotogramas se toman en posición ascendente, el orden propio de la fuente. Una
posición que la fuente no contiene es un hueco. Una secuencia de nubes de puntos se rechaza con
`UNSUPPORTED_MEDIA`, cualquier fuente que no sea una secuencia con `SOURCE_NOT_SEQUENCE`, y un final
que no sea una posición contenida, o un rango demasiado largo, con `INVALID_SEQUENCE_RANGE`.

**Apariciones, no bytes.** Dos posiciones que se decodificaron en bytes idénticos son un solo
activo. El detector se consulta una vez sobre ese activo, pero cada posición es su propio fotograma:
un track que pase por ambas obtiene dos cajas con dos ID, y al aceptarlo se escribe una anotación
por aparición.

**Asociación.** Dentro de un fotograma, las cajas se toman en un orden fijo: clase, luego
confianza descendente y luego la caja. Un track continúa con una caja de su clase cuya
superposición (IoU) con su última caja sea de al menos `iou_threshold`, si no hay más de `max_gap`
posiciones entre ellas. Las parejas se toman de forma voraz por superposición descendente, luego
por el track más antiguo y luego por ese orden fijo. Una caja que sobra inicia un track nuevo. Los
tracks con menos de `minimum_track_length` fotogramas se descartan y se cuentan en
`detections_unlinked`. No se interpola nada: un fotograma donde el detector no encontró nada sigue
siendo un hueco, y un track nunca observa una caja que el detector no respondió. El mismo rango,
revisión de conexión y parámetros siempre proponen los mismos tracks con los mismos ID. El ID de
una caja no depende del rango ni de los parámetros, así que la misma detección propuesta por dos
ejecuciones es una sola caja: una vez aceptada en un track, aceptarla de nuevo en otro es
`ANNOTATION_ALREADY_OBSERVED`. Se enlazan como máximo 100 cajas por fotograma, las de mayor
confianza. Las cajas duplicadas que el detector responde para un mismo objeto no se suprimen, así
que pueden volverse un segundo track superpuesto.

**El trabajo revisado detiene la ejecución.** Esta cubre las apariciones desde `start` hasta la
primera cuyo activo la tarea no tenga en `unannotated`, o que lleve cualquier etiqueta: trabajo que
alguien hizo, un fotograma que una persona resolvió o las etiquetas `pre_labeled` sin juzgar de un
modelo. `stopped_at` y `stopped_progress` nombran ese fotograma. El límite se verifica al inicio de
la ejecución y de nuevo al aceptar, que solo agrega etiquetas y nunca reemplaza ni elimina ninguna.
Una aceptación se rechaza completa con `ASSET_NOT_WRITABLE` cuando un fotograma se resolvió después
de la ejecución, con `ASSET_NOT_JUDGED` cuando un fotograma se preetiquetó después de la ejecución,
y con `PROPOSAL_STALE` cuando un fotograma que ganaría una caja lleva ahora una etiqueta que no
escribió ningún track aceptado del mismo detector, como una caja que una persona dibujó después de
la ejecución. Un segundo track de la misma ejecución se sigue aceptando sobre fotogramas que
etiquetó el primero.

**Nada se escribe antes de aceptar.** La respuesta de la ejecución vive solo en la fila de su
tarea en segundo plano. Una ejecución cancelada, una fallida o una caída del proceso dejan cada
fotograma como estaba. Una aceptación es una sola transacción: cada caja se guarda como etiqueta
de modelo con el modelo, la revisión, el tipo de prompt y el driver exactos del detector, su
fotograma queda en `annotated`, y con él se escriben el track y sus observaciones. Aceptar de
nuevo el mismo track no escribe nada (`already_accepted`). Un cambio en el esquema fijado del
lote, en el modelo, la revisión o el driver de la conexión, en una aparición o en el contenido de
un activo vuelve las propuestas `PROPOSAL_STALE`. Un track editado es `PROPOSAL_MISMATCH`. Los
tracks aceptados son tracks comunes: dividir, unir, cambiar de clase y dejar de observar se
aplican como antes.

**Qué registra el origen.** El `origin` nombra la tarea, el rango, la versión fijada del esquema,
la conexión, su modelo, revisión, `model_ref` y driver, el tipo de prompt, el modo, la regla de
asociación (`greedy_iou_v1`), los parámetros de asociación y el mínimo de confianza. Cada ID se
deriva de todos ellos. La etiqueta guardada lleva el registro de modelo único del detector. Los
parámetros de asociación quedan en el origen y en la fila de la ejecución, porque un track no
guarda procedencia propia.

## Estimar articulaciones para lo que encuentra un detector

Un modelo de pose coloca las articulaciones de un esqueleto dentro de una caja que se le da; no
encuentra personas. Consultado después de un detector, convierte cada detección en una propuesta
`keypoints`. Configura dos conexiones, un detector que responda un esquema en cajas (Grounding
DINO, OWLv2, RF-DETR o D-FINE, pidiendo `person`) y RTMPose (`pose` a partir de `box_suggest`, en
`keypoints`), y nombra la segunda junto a la primera:

```http
POST /jobs/{job_id}/assets/{asset_id}/proposals
{ "connection_id": "<detector>", "pose_connection_id": "<rtmpose>" }
```

En la línea de comandos es `inference propose JOB ASSET DETECTOR --pose POSE`, por MCP
`propose_annotations` con `pose`, y en el editor **Find each person's joints with** en Model
proposals ([el editor](ui/annotator.md#reviewing-model-proposals)). Una propuesta nombra un
segmentador o un modelo de pose, nunca ambos: nombrar ambos es `UNSUPPORTED_TASK`.

**El esquema debe nombrar las articulaciones de RTMPose.** El modelo curado responde las 17
articulaciones corporales de COCO en el orden de COCO: `nose`, `left_eye`, `right_eye`,
`left_ear`, `right_ear`, `left_shoulder`, `right_shoulder`, `left_elbow`, `right_elbow`,
`left_wrist`, `right_wrist`, `left_hip`, `right_hip`, `left_knee`, `right_knee`, `left_ankle`,
`right_ankle`. Una clase `keypoints` se consulta solo cuando su especificación de puntos clave
nombra exactamente estas articulaciones en este orden. No se distinguen mayúsculas, y los
espacios, `_` y `-` se leen igual, así que `Left Eye` coincide con `left_eye`. Las articulaciones
nunca se reordenan ni se renombran para ajustarlas a una especificación. Una clase con otro
esqueleto queda fuera con el motivo `incompatible_skeleton`. Cuando ninguna clase coincide, la
solicitud se rechaza con `KEYPOINT_SKELETON_MISMATCH` antes de ejecutar el detector.

**Una propuesta por detección, en el orden del detector.** Las cajas se asignan a clases como las
de un detector solo, y se recortan a la imagen. Una caja sin ninguna clase pedida se cuenta en
`regions_discarded`, y una fuera de la imagen en `regions_out_of_bounds`. Se envían como máximo
100 cajas al modelo de pose: las de mayor confianza, y en los empates se mantiene el orden del
detector. El resto se cuenta en `instances_unsegmented`, al igual que una pose cuyos puntos no
sean números finitos. Cuando el detector no encuentra nada, no se consulta al modelo de pose.

**Una fotografía cuya orientación EXIF la gira o la refleja se rechaza** con `UNSUPPORTED_MEDIA`
antes de ejecutar cualquier modelo. VisionSet mide una imagen después de aplicar esa orientación,
y RTMPose también, pero los detectores RF-DETR, D-FINE y Grounding DINO leen los píxeles
guardados tal como están, así que sus cajas y las articulaciones de RTMPose quedarían en sistemas
de coordenadas distintos. Guarda la imagen con el giro aplicado a sus píxeles y sin la etiqueta
EXIF, e importa ese archivo.

**Qué lleva una propuesta.** `confidence` es la puntuación del detector. Las puntuaciones por
articulación de RTMPose no se guardan y nunca se convierten en una visibilidad: una puntuación
baja no descarta ni marca ninguna articulación. Una articulación que RTMPose ubica fuera de la
imagen se mueve al borde más cercano y se marca `0` (sin etiquetar), así que el formato `coco` y
la pose `ultralytics` la escriben como `0 0 0` y la excluyen de la caja que derivan; las demás
articulaciones de la pose se marcan entonces `2` (visibles). Un punto sobre el propio borde está
dentro de la imagen. Cuando todas las articulaciones están dentro de la imagen, `visibility` se
deja sin definir, lo que todo exportador lee como etiquetada y visible. RTMPose siempre ubica las
17 articulaciones, incluidas las que no puede ver, y el modelo no dice si una articulación está
oculta, así que una articulación ocluida dentro de la imagen se exporta como punto visible a menos
que un revisor la marque como ocluida o sin etiquetar. Revisa cada articulación antes de aceptar.

**El preetiquetado no ejecuta un modelo de pose.** Un modelo de pose no encuentra a nadie por sí
solo, así que una ejecución de preetiquetado, su plan o una propuesta de un solo modelo que nombre
uno se rechaza con `UNSUPPORTED_PROMPT`, y el mensaje remite a la pareja de detector y modelo de
pose de arriba. El origen nombra a RTMPose y sus componentes enumeran el detector y luego RTMPose.
Aceptar escribe el registro compuesto, y la propuesta queda obsoleta igual que la de un pipeline
de segmentación. Una pose aceptada o corregida se exporta mediante los puntos clave de `coco` y la
pose de `ultralytics` como cualquiera dibujada.

**Cómo se ejecuta RTMPose.** A cada caja se le agrega un margen de 25%, se ensancha a 3:4 y se
remuestrea a 192 x 256, como lo hace el pipeline top-down de mmpose. Las articulaciones se
decodifican de la salida SimCC del modelo y se proyectan de vuelta a los píxeles propios de la
imagen. No se aplica el promediado con flip-test. Las cajas se procesan en grupos de 16.

**Necesita ONNX Runtime.** RTMPose es un modelo ONNX. Su runtime es el extra opcional
`onnx`, que no forma parte de una instalación predeterminada:

```bash
pip install "visionset[onnx]"            # CPU
pip uninstall -y onnxruntime && pip install "onnxruntime-gpu[cuda,cudnn]==1.29.0"   # CUDA
```

Las dos compilaciones instalan el mismo módulo y se rompen entre sí, así que tener ambas
instaladas se rechaza con `BROKEN_RUNTIME_DEPENDENCY`; desinstala una. Una conexión cuyo
dispositivo es `cuda` se rechaza con `INFERENCE_DEVICE_UNAVAILABLE` cuando la compilación
instalada no puede ejecutarse en CUDA. Nunca recurre a la CPU sin avisar. Las conexiones `local`
además verifican el runtime de torch antes de ejecutarse, así que RTMPose también lo
necesita, aunque no lo use.

**De dónde viene el archivo.** OpenMMLab publica RTMPose como checkpoint de PyTorch, que VisionSet
no carga. La entrada curada es la conversión a ONNX que este proyecto hizo del checkpoint RTMPose-m
COCO 256 x 192 en el commit `759b39c1` de mmpose. Está fijada por tamaño y SHA-256, y la descarga la
obtiene de `https://models.robomous.ai/models/rtmpose-m-coco-256x192/1a921cb472a6/` al directorio
por usuario junto a la caché de Hugging Face ([la
enmienda](architecture/decisions/weights-belong-to-the-user-not-the-workspace.md#amendment-1506-a-pinned-conversion-that-is-not-a-hub-snapshot)).
`VISIONSET_MODEL_HOST` nombra otro host https que sirva la misma disposición, y `HF_HUB_OFFLINE=1`
rechaza la descarga. Se rechaza una redirección a cualquier cosa que no sea https. Un archivo que ya
está en ese directorio se conserva solo cuando su tamaño y SHA-256 son los fijados; en caso
contrario se vuelve a descargar. Un archivo descargado se conserva solo cuando su tamaño y SHA-256
coinciden, y una transferencia que termina antes de tiempo se reporta como transferencia fallida
(`LOCAL_INFERENCE_UNAVAILABLE`), no como pesos dañados. `scripts/pose_models/rtmpose/export.py`
reconstruye el archivo a partir del checkpoint original. El 2026-12-07 reprodujo el archivo fijado
byte por byte (mismo tamaño y SHA-256) en Linux x86_64 con Python 3.11, torch 2.15.0+cpu, onnx
1.23.2 y onnxruntime 1.32.0. Otras versiones o plataformas pueden producir bytes distintos; no se
verificaron.

**Límites.** RTMPose no encuentra a nadie por sí solo y no puede recuperar a una persona que el
detector pasó por alto. El preetiquetado no ofrece el pipeline de pose. El navegador consulta la
pareja desde las propuestas de modelo del editor, en el servidor; ningún modelo de pose se ejecuta
en el navegador y la herramienta de sugerencia no ofrece ninguno.
[Limitaciones](limitations.md) enumera el resto.

Continúa con la [Referencia de modelos de inferencia](inference-model-reference.md).
