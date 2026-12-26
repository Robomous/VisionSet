# Conexiones de inferencia

Crear un *workspace **conexión** para correr modelo-marcaje asistido con un modelo local o un HTTP
*endpoint. La conexión identifica un modelo y su revisión. *Fetch Pesos locales explícitamente
cuándo  estás a punto para  utilizarles.

El editor de anotación puede también oferta [navegador *inference](architecture/frontend/browser-inference.md)
cuándo sus suministros anfitriones un navegador *runtime.

Dos clases existen hoy:

- ***`local`** - Pesos estas carreras de máquina.  Lleva un *`device` y un *`precision`, y  nace
   **no poner arriba**, porque los pesos no son aquí todavía - o **a punto**, puestos arriba de off-line, cuándo
  el compartidos *cache ya aguanta su clavado *snapshot completo. *Fetching Es una acción explícita,
  con la medida asomada antes de que  lo apalabras.
- ***`http`** - Un *endpoint que respuestas el contrato de inferencia propia de este proyecto (abajo).  Lleva
  un *`endpoint_url` y, cuándo el *endpoint quiere un *credential, el **nombre** del entorno
  holding variable él - ver [Autenticando a un *endpoint](#authenticating-to-an-endpoint).
   Nace **a punto** porque  hay nada para poner arriba en esta máquina, y  declara qué
   contesta una vez su *endpoint ha sido pedido - ver [Pidiendo un *endpoint qué él
  *answers](#asking-an-endpoint-what-it-answers).

La remisión de modelo es un par  - un *id y una **revisión clavada**, ambos requirieron. Un puntero emotivo
no es un *provenance: "qué modelo produjo esta #sello" es *unanswerable si la respuesta nombra
algo aquello significa algo mes próximo diferente. El bien-punteros emotivos sabidos - *`main`,
*`master`, *`HEAD` y *`latest`, de todas formas - está rechazado tan *`INFERENCE_CONNECTION_INVALID` cuándo una
revisión está escrita. Cualquiera otro nombre de rama no puede ser dicho aparte de una etiqueta sin pedir la fuente del
modelo, así que no es rechazado. Una fila almacenada antes del control cargas quietas.

Un *`local` la conexión requiere *`device` y *`precision`, y un *`http` uno requiere *`endpoint_url`.
Cada residuos amables los campos de la otra clase. Si un aparato válido como *`cuda` es presente en esta máquina no es comprobada cuándo la
conexión está escrita: aquello es un hecho  sobre la máquina cuándo las carreras de modelo. En aquel momento un
aparato los nombres de conexión y las carencias de máquina está **rechazado** como *`INFERENCE_DEVICE_UNAVAILABLE`,
antes de que cualquier cosa descarga o cargas; nada cae atrás al *CPU en vuestro *behalf.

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

**En el navegador:** la **entrada** de Modelos en el raíl. Ver *La página de Modelos* abajo.

**Encima HTTP:** *`GET`/*`POST /inference/connections`,
*`GET`/*`PATCH`/*`DELETE /inference/connections/{connection_id}`, y
*`POST /inference/connections/{connection_id}/download`. *`PATCH` Edita en sitio y hojas fuera de qué
 omites; *`DELETE` necesidades ninguna confirmación, para la razón abajo; *`download` respuestas *`202` y puntos
en un trabajo de fondo.

## Cada clase lleva sus parámetros propios, y sólo su propios

Una conexión local necesita un aparato y una precisión; un HTTP uno necesita un *endpoint y puede nombrar un
*`credential_env`. Ambas mitades de aquella regla están aplicadas: una conexión local no puede llevar un
*`endpoint_url` o un *`credential_env` tampoco. Un holding de fila tanto dejaría un lector más tardío - y
un adaptador más tardío - sin manera de decir qué campo para creer.

El amable él no puede ser cambiado después de que creación. Cambiando *`local` a *`http`  vacío cada
parámetro la fila lleva y mantener sólo su nombre, el cual es una conexión nueva  llevando un viejo *id.

## Dónde los pesos provenidos

Una conexión también graba su *`origin` - quién publicó los pesos, el cual es una cuestión
diferente  de donde las carreras de modelo (el amables) y de qué #motor lo corre (*`provider_id`).
Tres valores existen hoy: *`huggingface` para un *hub punto de asistencia, comisariado o escribió a mano;
*`custom` para el usuario  propio, un *endpoint  se mantuvieron en pie incluidos; *`robomous` para un modelo del
 *Robomous registro. Omitido encima creación,  es lo que  la clase implica - *`huggingface` para
*`local`, *`custom` para *`http` - y una visita que sabe mejor lo declara, en cualquier superficie. El vocabulario está
cerrado, como la clase es: una visita lo declara, así que un cliente tiene que ser capaz de enumerar qué  puede
enviar, y un origen nuevo llega con una emisión. Como la clase, no es editable después,
porque  es un hecho  sobre los pesos y los pesos son lo que una conexión es.  Es una #sello
los estados de visita, no verificados *provenance: nada aquello admite, resuelve o corre un modelo lo lee. La página de Modelos
marca cada fila por él (ve [Los Modelos *page](#the-models-page)).

## Corriendo un modelo aquí

Ambos coche-modos de marcaje - sugiriendo una forma de un clic, y *pre-marcaje un trabajo de su
lote está clavado *schema (texto-detectar modelos sólo) - es siempre presente. El *runtime aquello ejecuta un
modelo *en esta máquina* es parte del *`visionset` distribución:

```bash
pip install visionset          # or: uv tool install visionset
```

En una máquina con un soportado *stack aquello trae linterna, *torchvision, transformadores, acelera y
*huggingface_*hub. Nada instala en *startup, ningún peso llega con él, y nada importa el
*runtime hasta un modelo local está pedido. El *`local-inference` las emisiones más viejas extras imprimieron todavía
resuelve (*`pip install "visionset[local-inference]"`), como un alias vacío que añade nada.
*MLflow Es el el extra opcional dejó. La decisión consta en
[barcos de inferencia Local por *default y está evaluado antes de que él *runs](architecture/decisions/local-inference-ships-by-default-and-is-assessed-before-it-runs.md).

**Medida.** Encima Linux *x86_64 el *PyPI fardos de rueda de la linterna *CUDA: sobre un 3 *GB descarga y 5.5 *GB
instalado, midió. Unas Ventanas instalan coge *PyPI  *CPU-linterna única (aproximadamente 127 MB); un *CUDA la complexión
allí necesita el *PyTorch índice de envase, el cual un sencillo *`pip install visionset` no selecciona, así que
instala linterna y *torchvision de aquel índice primero
([*install](install.md#cuda-on-windows)). *macOS Encima carreras de Silicio de la Manzana encima Metal (*`mps`) con la
rueda normal, y el *resolver puede elegir una linterna más vieja allí que encima Linux debido al *macOS
objetivo de rueda. El Linux *CUDA las bibliotecas son *NVIDIA  envases propietarios propios, instalados por vuestro
propios *`pip`; ve [Licencias del *CUDA *libraries](install.md#licences-of-the-cuda-libraries).

**Qué máquinas locogen.** El *runtime está publicado e instalado en *CPython encima Linux (*x86_64 y
*aarch64), Ventanas (*AMD64) y *macOS encima Silicio de Manzana (*arm64). En *macOS *Intel (*x86_64), Ventanas encima
BRAZO y *PyPy el instalar es el producto de base, y un modelo local está rechazado con un error escrito
más que fallar *mid-corrido. En *musl-Linux basado (Alpino), *aarch64 Linux con *glibc más viejo que
2.28 y 32-mordió Pitón en un 64-mordió Ventanas el partido de marcadores pero ninguna rueda de linterna existe, tan
*`pip install visionset` él falla; un marcador no puede nombrar aquellas #programa. Con *uv, un *override
aquello saca el *runtime los envases instala el producto de base
([*install](install.md#running-a-model-on-this-machine)).
[El apoyo *matrix](support-matrix.md#local-inference-by-platform) listas cada #programa con
qué era y no fue verificado.

### Comprobado antes de que cualquier cosa cuesta

Cada acción local - una sugerencia, un *pre-lancha de #sello, una descarga de pesos, una consulta de medida - pide
esta máquina  *runtime primero y residuos *antes de* una descarga, una carga de modelo o un trabajo es *enqueued.
Un moderno *runtime es linterna 2.10 o más nuevo (2.14.*x Excluido) con transformadores 5.17 o más nuevos. Los
controles corridos en dos pasos: el *runtime *tier primero (*`require()`), entonces el aparato pedido
(*`admit()`). Un tercio, en los pesos, rechaza una revisión que publica no *safetensors lima. Las
negativas, cada cual con
estructuró detalles (#programa, Pitón, versiones de envase, aparatos disponibles, modelo, tarea, razón
y alternativas), es:

| Código | Qué es mal | Qué para hacer |
| --- | --- | --- |
| *`LOCAL_INFERENCE_UNAVAILABLE` | Una #programa soportada sin *runtime instalado | *`pip install --upgrade visionset` |
| *`UNSUPPORTED_PLATFORM` | Ningún *runtime está publicado para este *OS, la arquitectura o La Pitón | Utilizan una máquina soportada, una conexión de http, el en-modelo de navegador o #sello a mano |
| *`UNSUPPORTED_RUNTIME_VERSION` | la linterna y los transformadores no son un par soportado | *Reinstall *VisionSet |
| *`BROKEN_RUNTIME_DEPENDENCY` | Un *runtime el envase falta, no importará o tiene una versión incompatible | *Reinstall *VisionSet |
| *`INFERENCE_SECURITY_RESTRICTED` | la linterna o los transformadores más viejos que el piso de seguridad, o una revisión de modelo sin *safetensors pesos (*`details.reason` es *`safetensors_required`) | #Ninguno carreras de modelo locales en un viejos *runtime: uso otra máquina, una conexión de http o el modelo de navegador. Para una revisión sin *safetensors, escoger otro modelo o revisión |
| *`INFERENCE_DEVICE_UNAVAILABLE` | La conexión nombra un aparato estas carencias de máquina | Escogen un aparato de *`available_devices`, o corrido en otro lugar |

**Un más viejo *runtime está rechazado, a propósito.** *macOS *Intel Sólo puede lograr linterna 2.2.2. Un *stack de
linterna 2.2.2 y transformadores 4.57.6 estuvo investigado:  resuelve encima Pitón 3.11 y 3.12 y carreras
SAM 1 en el *CPU, pero *`pip-audit` listas 24 linterna y 9 transformadores entradas aconsejables en contra lo,
incluyendo *CVE-2025-32434 (*`torch.load` código de carreras incluso con *`weights_only=True`, fijado en linterna 2.6)
y *CVE-2026-24747 (un *`weights_only` *bypass, fijado en 2.10), *safetensors-único cargando no hace
el instalado *runtime seguro, y nunca fue validado en *Intel hardware. No es embarcado, y
cualquier linterna abajo 2.10 está rechazado como *`INFERENCE_SECURITY_RESTRICTED`.

**Los pisos.** El *runtime requiere linterna 2.10 o más nuevo, excluyendo 2.14.*x, y transformadores 5.17
o más nuevos (*`pyproject.toml` también pisos *torchvision 0.25, *huggingface-*hub 1.5 y acelerar 1.1).
Cada cual ató respuestas un publicados aconsejables:

| Atado | Aconsejable |
| --- | --- |
| linterna 2.10 | *CVE-2026-24747, un *heap corrupción en el *`weights_only` *unpickler; el mismo piso cubre *CVE-2025-32434 (fijado en 2.6) |
| linterna no 2.14.*x | *GHSA-*v32g-*mr63-3*j83, el mismo *unpickler lee limas de texto arbitrario; fijado en 2.15.0 |
| transformadores 5.3 y 5.5 | *CVE-2026-4372 (abajo 5.3) y *CVE-2026-5241 (abajo 5.5), ejecución de código a través de un modelo *config |
| transformadores 5.10 | *CVE-2026-9856 (abajo 5.10), la lima arbitraria escribe a través de *`save_pretrained` |
| transformadores 5.17 | *CVE-2026-80047, la primera emisión que lleva su fijar |

Acelera ha *CVE-2026-69112, el cual tiene no emisión fija; no es *reachable, porque *VisionSet
nunca llama *`load_checkpoint_in_model`.

***Safetensors Pesos sólo.** Los transformadores cae atrás a *`torch.load` para un repositorio que
publica pepinillo único-basó pesos, y el modelo *id es cualquier cosa los nombres de conexión, tan
*VisionSet cierra que ruta: una descarga excluye *`*.bin`, *`*.pt`, *`*.pth`, *`*.pkl`, *`*.ckpt`,
*`*.onnx` y el otro no-*safetensors los formatos listaron en *`src/visionset/inference/checkpoints.py`,
cada carga pasa *`use_safetensors=True`, y una revisión cuyo listado tiene no *`model.safetensors`
o *`model.safetensors.index.json` está rechazado con *`INFERENCE_SECURITY_RESTRICTED`
(*`details.reason` *`safetensors_required`) antes de que cualquier cosa está descargada. Ningún *`torch.load` restos
de ruta en una carga de modelo.

**Silicio de manzana.** *VisionSet Conjuntos *`PYTORCH_ENABLE_MPS_FALLBACK=1` cuándo  está importado, sólo si
 es *unset. La linterna lo lee una vez, en *`import torch`. Con él, un Metal de operador ha no implementó
carreras en el *CPU dentro de un corridos que estancias en *`mps`, y la linterna advierte una vez por operador. Exportación
*`PYTORCH_ENABLE_MPS_FALLBACK=0` antes de empezar para hacer tal un operador cria en cambio. Nombrando un
aparato las carencias de máquina nunca es contestadas con el *CPU:  está rechazado como
*`INFERENCE_DEVICE_UNAVAILABLE`. Ninguno de este está verificado encima hardware de Silicio de la Manzana.

**Qué la lista te dices primero.** *`GET /inference/providers`, *`visionset inference providers`
y el *MCP herramienta *`list_providers` informe esta máquina  *runtime perfil - #programa, Pitón,
versiones de envase, *tier y aparatos - y, por familiares y por modelo comisariado, si una carrera local
se mantiene aquí y la razón cuándo no es, así que un cliente puede asomar una negativa antes de que  pide. *`--probe-devices` Aparatos de listas: [*how](cli.md#device-discovery).

Todo más obra cualquier cosa el *runtime dice: importador, marcaje a mano, reseña, ascenso,
emisión, exportación, conexiones de http y el en-modelo de navegador. El servidor, CLI y *MCP inicio e
importación sin cargar el *runtime (*`tests/architecture/test_optional_runtime.py`).

Las estancias de acción **ofrecieron** en una máquina que no lo puede correr, intencionadamente. Si esta
instalación tiene un *runtime no es un hecho sobre vuestra conexión, y un control que tranquilamente
desaparecido dejaría la razón con en ninguna parte para ser asomado.

Obrando dentro del *Docker *dev *stack en cambio? Su *default *api la imagen lleva el *CPU *runtime. Dos
*override las limas seleccionan el sabor explícitamente:

```bash
docker compose -f docker/compose.yaml -f docker/compose.gpu.yaml up --build            # the host's NVIDIA GPU
docker compose -f docker/compose.yaml -f docker/compose.cpu-inference.yaml up --build  # the CPU, named explicitly
```

Las primeras necesidades el *NVIDIA Envase *Toolkit en el anfitrión; el segundo necesita nada allende *Docker.
Ninguna diferencia de velocidad entre ellos está medida aquí. El encabezamiento de cada lima dice el resto, incluyendo
lo que sus necesidades anfitrionas. Ambas acción el *stack  *`workspace-data/` y su *`hf-cache` volumen, así que cambiando
entre ellos - o atrás a la lima sencilla - mantiene proyectos, conexiones y descargó pesos; sólo
el *api cambios de imagen, y *`--build` no es opcional en cualquier de aquellos cambios. Aquel *stack es para
desarrollo y cambia nada sobre la rueda encima.

Los pesos descargaron en el *stack tierra en el *api  estándar *Hugging Cara *cache, *`HF_HOME` en
*`/home/visionset/.cache/huggingface`, el cual es el *`hf-cache` volumen más que *`workspace-data/`.
*`hub/` Y *VisionSet  *`visionset-meta/` acción que un volumen, los trabajadoresdetrabajo de fondo el *api
los inicios loheredan, y él *outlives *`down`, retoma y reconstruye; *`down -v` lo elimina, y los
pesos son *fetched otra vez en el conjunto próximo-arriba. Para utilizar un directorio anfitrión en cambio - vuestro propio *Hugging
Cara *cache, dice, así que el *stack y un indígena instala acción una copia - nombrarlo antes *`up`:

```bash
printf 'VISIONSET_HF_CACHE=%s\n' "$HOME/.cache/huggingface" >> docker/.env
```

Aquel directorio tiene que ser *writable por el *stack  *`VISIONSET_UID`; el *api advierte en empezar cuándo no es
. Tampoco las imágenes ni el *workspace nunca contener pesos o un *token.

Cada servicio en aquel *stack carreras como la cuenta que empezó él más que tan raíz, tan qué
 escribe está poseído por ti. Acceso de aparato es no afectado por aquel en un normal solo-*GPU anfitrión, porque el
envase *toolkit expone el *NVIDIA aparatos a cualquier usuario en el envase. Dónde un anfitrión les
restringe más allá - *MIG, o una distribución que aprieta *`/dev/nvidia-caps` - *`nvidia-smi` dentro del
envase es qué dice tan, y un *`group_add:` para el grupo de poseer en el *`api` servicio en
*`docker/compose.gpu.yaml` es la respuesta.

*`HF_TOKEN` Está enviado de quienquiera corre *`docker compose`, tan *fetching pesos que tiene que ser
pedido (abajo) obra la misma manera dentro del *stack como exterior él - exporta él en la concha
 traes el *stack arriba en.  Es vacío cuándo  tienes ninguno, el cual es lo que  cada *ungated el modelo ya
espera.

## Sabiendo lo que unos costes de descarga, antes de apalabrarlo

Una decisión no puedes ver el precio de no es una decisión, así que la medida es legible en su propio,
al frente de cualquier cosa siendo *fetched:

```bash
visionset inference size facebook/sam2.1-hiera-base-plus --revision b7320756a133
```

 Imprime la cuenta de byte en *stdout y la cuenta de lima en *stderr, y *`--json` da el documento
el *API respuestas con. Encima HTTP  es
*`GET /inference/download-size?model_id=…&model_revision=…`.

Esto lee el editorial *hub  **listado de lima** - nombres y cuentas de byte - y descarga nada.
 Toma un modelo y una revisión más que una conexión, porque el momento el número está querido
es normalmente el momento antes de una conexión existe; las mismas respuestas de llamada para una conexión que
ya tiene uno.

**Sólo las limas que es *fetched está contado.** Una descarga toma el *safetensors pesos y la
configuración, y *skips cada otro formato de peso (*`*.bin`, *`*.pt`, *`*.onnx` y el resto de
*`NOT_FETCHED` en *`src/visionset/inference/checkpoints.py`). Un repositorio que publica los mismos
tensores como ambos un punto de asistencia de pepinillo y *safetensors costes el *safetensors lima sólo, y la medida
asomada es lo que tierras en vuestro disco. Una revisión el listado puede no plenamente la medida está rechazada más que
estimado, y una revisión sin *safetensors los pesos está rechazado antes de cualquier medida está citada.

**Qué es ya aquí no es una descarga.** La respuesta también dice cuánto de aquella revisión el
compartido *Hugging Cara *cache en esta máquina ya controles (*`cached_bytes`, leídos del disco en
cada llamada) y lo que una descarga  de hecho traslado (*`needed_bytes`, el total menos el *cached
bytes). Una revisión otro *workspace o aplicación ya *fetched respuestas *`needed_bytes: 0`, y
el navegador entonces dice poner lo arriba descarga nada más que asomar la medida llena del modelo.
Dónde la biblioteca  propio *cached listado de aquel cometer (*`trees/<commit>.json`, escrito por cada
*snapshot descarga) medidas cada lima, la medida está leída de él sin red en absoluto.

 Necesita la inferencia *runtime, porque la medida está leída con el mismo cliente que haría
el *fetching. En una máquina que no puede tener uno  coges el *runtime está escrito negativa, antes de cualquier petición
logra el *hub.

## *Fetching Pesos

Nada llega en vuestro *behalf: no en instalar, no en *startup, no en el camino a cualquier cosa más.
Los pesos llegan cuándo  les pides, y pidiendo es una acción.

```bash
visionset inference download local-detector
```

Encima HTTP  es *`POST /inference/connections/{id}/download`, el cual contesta *`202` con un trabajo
de fondo y un *`Location` el encabezamiento que nombra él - el mismo lanzador-y-la urna contrae unos usos de exportación. Urna
*`GET /background-jobs/{id}` hasta *`state` es *`succeeded`, entonces *re-leer la conexión: su
*`setup_state` es ahora *`ready`.

En un terminal  hay no *queue para entregar la obra a, así que los bloques **de orden** e informa cada
fase en *stderr. Interrumpiendo  es seguro.

**Dónde  aterrizan.** En el estándar *Hugging Cara *Hub *cache del usuario que corre el servidor o el
CLI, resuelto por el instalado *`huggingface_hub`: *`HF_HUB_CACHE` si puesto, *otherwise *`$HF_HOME/hub`,
*otherwise *`$XDG_CACHE_HOME/huggingface/hub`, *otherwise *`~/.cache/huggingface/hub`. Nada está
escrito dentro de un *workspace. *Workspaces, conexiones y otras aplicaciones que utilizan que *cache acción
una copia de una revisión clavada, así que un segundo *workspace clavado a él transfiere nada. Un *workspace
récords el modelo y revisión unos alfileres de conexión, no los pesos: en otra máquina, puesto la
conexión arriba otra vez allí.

**Qué es *fetched.** El modelo *id y la **revisión clavada** la conexión lleva, de la
fuente original. Nunca un nombre de rama, y nunca un sustituto: un alfiler que no resuelve es un
error, porque tranquilamente *fetching algo más produciría pesos cuya identidad la fila ahora
*misdescribes.

**Qué puntos de asistencia el comisariados lista oferta.** Repositorio *ids y clavó las revisiones son el comisarió
listas en las #motor' *`*_provider.py` módulos bajo *`src/visionset/inference/`. La licencia
y el acceso son lo que  cada *Hugging página de modelo de la Cara declarada cuándo esto estuvo escrito; el campo de licencia es
el editor   *declaration, no una reseña legal, y la página propia de cada modelo es la potestad.
**La admisión** es *VisionSet  veredicto propio encima si un punto de asistencia puede ser ofrecido, derivado de
la evidencia grabó por separado para el código, los pesos, el modelo de base, el dato de formación, el
*runtime bibliotecas, redistribución, *provenance e integridad; ve
[modelo *admission](architecture/backend/model-admission.md).  Decide qué está ofrecido, nunca
qué puede correr: una conexión a cualquiera de estos mantiene obrar cualquier su veredicto.

| Punto de asistencia | *Hub repositorio | Licencia de | Editor | de revisión Clavada Admisión | de | Acceso declarado |
| --- | --- | --- | --- | --- | --- | --- |
| *SlimSAM | *`Zigeng/SlimSAM-uniform-77` | *`79c09c1c` | Un SAM derivado por otros autores, bajo la cuenta del primer autor; no *Meta | *apache-2.0 | SAM | Admitido |
| Abierto 2.1 minúsculo | *`facebook/sam2.1-hiera-tiny` | *`de431c40` | *Meta | *apache-2.0 | SAM | Admitido |
| Abierto 2.1 pequeño | *`facebook/sam2.1-hiera-small` | *`ee5bba1d` | *Meta | *apache-2.0 | SAM | Admitido |
| Abierto 2.1 base-más | *`facebook/sam2.1-hiera-base-plus` | *`b7320756` | *Meta | *apache-2.0 | SAM | Admitido |
| Abierto 2.1 grande | *`facebook/sam2.1-hiera-large` | *`665f8e2a` | *Meta | *apache-2.0 | Abierto | Admitió |
| *Grounding DINO minúsculo | *`IDEA-Research/grounding-dino-tiny` | *`a2bb814d` | IDEA-Investigar | *apache-2.0 | Abierto | Admitió |
| *Grounding DINO basa | *`IDEA-Research/grounding-dino-base` | *`12bdfa31` | IDEA-Investigar | *apache-2.0 | Abierto | Admitido |
| *RF-*DETR *nano | *`Roboflow/rf-detr-nano` | *`9f201577` | *Roboflow | *apache-2.0 | Abierto | Admitido |
| *RF-*DETR pequeño | *`Roboflow/rf-detr-small` | *`3bdc4650` | *Roboflow | *apache-2.0 | Abierto | Admitido |
| *RF-*DETR medio | *`Roboflow/rf-detr-medium` | *`1b5b6724` | *Roboflow | *apache-2.0 | Abierto | Admitido |
| *RF-*DETR grande | *`Roboflow/rf-detr-large` | *`f62f7dd5` | *Roboflow | *apache-2.0 | Abierto | Admitido |
| *RF-*DETR-*Seg *nano | *`Roboflow/rf-detr-seg-nano` | *`472badbc` | *Roboflow | *apache-2.0 | Abierto | Admitido |
| *RF-*DETR-*Seg pequeño | *`Roboflow/rf-detr-seg-small` | *`f4dbd7b1` | *Roboflow | *apache-2.0 | Abierto | Admitido |
| *RF-*DETR-*Seg medio | *`Roboflow/rf-detr-seg-medium` | *`f9bac6ed` | *Roboflow | *apache-2.0 | Abierto | Admitido |
| *RF-*DETR-*Seg grande | *`Roboflow/rf-detr-seg-large` | *`ae012d51` | *Roboflow | *apache-2.0 | Abierto | Admitido |
| *RF-*DETR-*Seg *xlarge | *`Roboflow/rf-detr-seg-xlarge` | *`f8279a8b` | *Roboflow | *apache-2.0 | Abierto | Admitido |
| *RF-*DETR-*Seg 2*xlarge | *`Roboflow/rf-detr-seg-xxlarge` | *`4a183fe0` | *Roboflow | *apache-2.0 | Abierto | Admitió |
| D-FINO pequeño (COCO) | *`ustc-community/dfine-small-coco` | *`f79e65b5` | Universidad de Ciencia y Tecnología de China (*`ustc-community`) | *apache-2.0 | Abierto | Admitió |
| D-medio FINO (COCO) | *`ustc-community/dfine-medium-coco` | *`4ab9f5e4` | Universidad de Ciencia y Tecnología de China (*`ustc-community`) | *apache-2.0 | Abierto | Admitió |
| D-FINO grande (COCO) | *`ustc-community/dfine-large-coco` | *`aa8f8211` | Universidad de Ciencia y Tecnología de China (*`ustc-community`) | *apache-2.0 | Abierto | Admitió |
| D-FINO *xlarge (COCO) | *`ustc-community/dfine-xlarge-coco` | *`ea4f6be7` | Universidad de Ciencia y Tecnología de China (*`ustc-community`) | *apache-2.0 | Abierto | Admitido |
| *SigLIP 2 base | *`google/siglip2-base-patch16-224` | *`75de2d55` | Google | *apache-2.0 | Abierto | Admitido |
| *OWLv2 base | *`google/owlv2-base-patch16-ensemble` | *`cfd3195b` | Google | *apache-2.0 | BÚHO | Admitido |
| Abierto-*ViT base | *`google/owlvit-base-patch32` | *`cbc355fb` | Google | *apache-2.0 | Abierto | Admitido |
| *UperNet *ConvNeXt minúsculo | *`openmmlab/upernet-convnext-tiny` | *`876ffc56` | *OpenMMLab  *Hub organización; carta y conversión por el *Hugging equipo de Cara | *mit | Abierto | Admitido |
| *UperNet *ConvNeXt base | *`openmmlab/upernet-convnext-base` | *`13a9c410` | *OpenMMLab  *Hub organización; carta y conversión por el *Hugging equipo de Cara | *mit | Abierto | Admitido |
| *RTMPose-*m (COCO, 256 *x 192) | *`robomous/rtmpose-m-coco-256x192`, no en el *Hub: un *ONNX lima *fetched de *`models.robomous.ai` | *`1a921cb4` | *OpenMMLab (*`mmpose`); *ONNX conversión por este proyecto | *apache-2.0 | Abierto | Admitido |
| *TIPSv2 *B/14 *DPT (profundidad) | *`google/tipsv2-b14-dpt` | *`da81b552` | Google | *apache-2.0 | SAM | Admitido |
| Abierto 3 | *`facebook/sam3` | *`3c879f39` | *Meta | *`other` (el SAM Licencia, por la nota de acceso) | *Gated: acceso de petición, entonces puesto *`HF_TOKEN` | Negó: licencia de pesos |

Las revisiones están acortadas a ocho caracteres; la conexión lleva el lleno cometer *hash. Una
licencia en el *hub portadas los pesos; el adaptador que les corre es *VisionSet  propio. La
columna de admisión no es todavía asomado en la forma de conexión, el cual lista cada entrada encima. Una
conexión declara el veredicto para sus pesos exactos en palabras - **reseña** **Admitida , Pendiente**,
**No admitido** o ***Unreviewed**, con la razón - en la página de Modelos (una placa tranquila en la fila
para cualquier cosa corto de admitido, la frase en la capa del modelo) y en la carta de modelo de la lista de modelo del
editor. Pesos el cataloga no ofrece en aquella revisión es *unreviewed. El
veredicto está declarado, nunca aplicó: una conexión que existe mantiene correr.
Cada cual está admitido en la licencia su editor declara para los pesos: *Meta para SAM 2.1,
IDEA-Búsqueda para *Grounding DINO (su *Hub organización y el apache-2.0 *GitHub repositorio cuyas
ventajas de emisión los puntos de asistencia estuvieron convertidos de), *Roboflow para *RF-*DETR (su *Hub organización,
y el *README de su apache-2.0 repositorio que nombra *Nano, Pequeño, Medio y Grande como el
apache-2.0 medidas de detección y cada *RF-*DETR-*Seg medida, *Nano a través de 2*XLarge, como apache-2.0),
el D-autores FINOS para D-FINOS (el *`ustc-community` cartas de modelo, y el río arriba *maintainers'
declaración que la COCO-único *`*_coco.pth` los puntos de asistencia son apache -2.0 y el *Objects365-derivó
unos no son aclarados), Google para *SigLIP 2 (su *Hub organización, enlazado del *SigLIP 2 *README de su apache-2.0
*`big_vision` repositorio), Google para *OWLv2 y BÚHO-*ViT (su *Hub organización, y el BÚHO-*ViT
*README de su apache-2.0 *`scenic` repositorio, el cual autoriza el apache de puntos de asistencia 2.0), el
*`openmmlab` *Hub organización para *UperNet *ConvNeXt (*MIT, convertido del zoológico de modelo del
apache-2.0 *`mmsegmentation` repositorio), *OpenMMLab para *RTMPose (el apache-2.0 *`mmpose`
repositorio, cuyo zoológico de modelo publica el punto de asistencia esto proyecta convertido), y *SlimSAM  primer autor para *SlimSAM. El
CC POR-*NC 4.0 de *Hiera  modelo-pesos de zoológico es la licencia  de aquellos otros puntos de asistencia, no de estos.
Su apellido incluye el dato publicado para búsqueda o uso académico sólo - *ImageNet, *Objects365,
*Flickr30k, *SA-1*B y el *ADE20K imágenes, cuyos plazos dicen nada aproximadamente entrenó modelos, y *AI
*Challenger, cuyos plazos no podrían ser leídos en absoluto; aquello está grabado como *caveat junto a cada
Veredicto, no como bloque. La regla, el *caveats y las fuentes son en
[modelo *admission](architecture/backend/model-admission.md).

**Un fallo cambia nada.** La conexión está marcada a punto como el último paso, después de cada lima es
presente - así que una descarga que muere *partway hojas él exactamente como  era, en *`not_set_up`, con el
error en el trabajo.  hay no medio-estado listo para recuperar de porque no hay ningún momento en cuál
 podría ser escrito. Pide otra vez: el intento próximo *resumes o retoma el traslado, y cada cual archiva aquello
llega está comprobado contra la medida el *hub publicado para él antes de que  está puesto en sitio. Un traslado
que murió hojas sólo un *`.incomplete` *blob y ningún digerir récord, así que nada lee él como modelo;
un *snapshot el corte corto después del hecho está informado por **limas de Control son *undamaged** y reparados por una
descarga explícita con reparación (ve [Reparando averiado *files](#repairing-damaged-files)). *Whichever La
biblioteca hace con la lima parcial, el *retry fines en un *snapshot que pases el control de integridad. Ambas rutas están probadas contra una falsificación *hub (*`tests/inference/test_interrupted_weights_download.py`);
ninguna prueba interrumpe un traslado del real *hub.

**Anulando una descarga.** La anulación está observada una vez, antes del primer byte es *fetched: un trabajo
anulado mientras todavía *queued *fetches nada y deja la conexión *`not_set_up`. Una vez el
traslado ha empezado  es una biblioteca sola  llama este proceso puede no *subdivide, así que un anular la petición no es
observada durante el traslado (*`tests/jobs/test_weights_job.py`). Una limitación sabida.

***Fetching Necesidades la red; poniendo arriba de un completo *cache  no.** **Pesos de descarga**
es el paso único  que logra el *Hugging Cara *Hub, sin espejo, y  lo logra sólo para qué
el compartido *cache carencias. Un *snapshot el *cache ya aguanta completamente pone una conexión arriba sin
traslado, y con *`HF_HUB_OFFLINE=1` en el entorno del servidor también, proporcionado la evidencia en
estos espectáculos de disco  es completo: la biblioteca  *cached listado de aquel cometer, o el digiere
*VisionSet grabado cuándo  estuvo descargado. El progreso del trabajo entonces lee *nada para transferir*.

Off-line, o cuándo el *hub no puede ser logrado, un conjunto-arriba de la evidencia local no puede completar está rechazado
antes de que cualquier cosa corre y las estancias de conexión como  era:

| Qué el *cache Código | de controles | Qué para hacer |
| --- | --- | --- |
| Parte del *snapshot, o ninguno de él | *`WEIGHTS_INCOMPLETE` (409), nombrando las limas desaparecidas | Corren la descarga donde el *hub puede ser logrado, o llenar el *cache con *`hf download <model> --revision <commit>` |
| Limas que nada en esta máquina lista | *`WEIGHTS_UNVERIFIABLE` (409) | Igual: una descarga con el *hub *reachable escribe el listado |

Una conexión nunca es grabada a punto sobre un *snapshot que la evidencia asoma parcial, on-line o fuera.
Detectando, sugiriendo y *pre-etiquetando carga del *Hub *cache sólo, como describió abajo
(*`tests/inference/test_availability.py`).

**Algunos modelos tienen que ser pedidos primero.** Un editor puede poner sus pesos detrás de una puerta de acceso,
donde las limas están servidas sólo a cuentas que ha sido concedido les. *`facebook/sam3` Es uno:
sus pesos son bajo *Meta  SAM Licencia y el acceso está concedido por petición. Dos pasos, una vez por
máquina más que una vez por conexión - pedir acceso en la página propia del modelo, entonces puesto un *token
de aquella cuenta en el entorno el servidor o las #CLI carreras en:

```bash
export HF_TOKEN=hf_…
```

El *token está leído por el *hub cliente él, tan  hay nada para configurar en un *workspace y
nada almacenado en uno. Una descarga intentada sin  falla con una frase que nombra ambas mitades del
 remedio más que un estado de HTTP. Leyendo la medida de **un modelo** necesita no *token y ningún acceso:
aquello es qué deja la forma de conexión te dices lo que unos costes de descarga antes de que  decides si para
ir y pedirlo.

La puerta es en *fetching, nunca encima corriendo. Una vez las limas son en el *Hub *cache, las cargas de modelo
y clics de respuestas sin *token presente en absoluto.

**Pidiendo otra vez controles más que repite.** *`download_weights` Las estancias disponibles una vez una conexión
es *`ready`, donde la misma llamada *re-controles que el *snapshot es todavía completo y *fetches sólo qué
falta - las #sello de navegador  ** Comprueba para limas desaparecidas** en la capa del modelo. Aquello vale
hacer en una máquina donde un disco llenado o un *cache era *pruned. Un *`http` la conexión está rechazada con
*`INFERENCE_CONNECTION_NOT_DOWNLOADABLE` en cualquier estado, para la otra razón: sus carreras de modelo
en otro lugar, así que no tiene ningún peso de su propio.

### Es utilizable ahora: el compartido *cache estado

*`setup_state` Récords que un *workspace puestos una conexión arriba. Si sus pesos son utilizables *ahora*
es una cuestión diferente, porque el *cache pertenece al usuario y otro *workspaces y
las aplicaciones llenan, *prune y averiarlo. Cada leído de una conexión local (RESTO, *`visionset
inference show|list --json`, *MCP, el navegador) y de una entrada comisariada en *`GET /inference/providers`
lleva *`weights_cache`, leído off-line y nunca almacenó:

| *`status` | Remedio | de medio |
| --- | --- | --- |
| *`available` | Cada lima las listas de revisión es presentes y ningún veredicto de daño está | Ninguno; una conexión nueva nace a punto de él |
| *`unverified` | las limas son presentes, pero nada en esta máquina lista cada lima de la revisión | Puso arriba dónde el *hub puede ser logrado |
| *`incomplete` | Algunos listaron las limas faltan (*`files_missing` de *`files_expected`) | Puso arriba otra vez: *fetches sólo qué falta |
| *`missing` | Nada de esta revisión es en el *cache | Pone arriba otra vez |
| *`damaged` | Un control de integridad encontrado archiva aquello no empareja (*`files_damaged`) | Descarga con reparación |

También dice cuántos bytes de la revisión son presente (*`bytes_cached`) y, donde el listado
local lo declara, la medida de la revisión (*`bytes_total`); una entrada comisariada añade *`bytes_needed`, todavía
a *fetch (*`null` si desconocido).  Es *`null` para un *`http` conexión, y donde el
servidor no puede mirar: ningún local *runtime, o una #motor que no informa su *cache.
Los #CLI espectáculos él en *`SETUP`, y en *`inference providers`' *`CACHE` columna.

**Creando una conexión local lo lee primero:** en *`available`, clavado a un cometer,  está puesto arriba de
off-line y regresó *`ready`; *otherwise  se queda *`not_set_up`.

**Una conexión lista cuyo *cache era *evicted, *emptied o cambiado dice tan, y recupera a través de
conjunto explícito-arriba.** Su *`setup_state` estancias *`ready` - una conexión no es editada detrás de su dueño es
atrás, y su modelo *id y revisión nunca cambio - mientras *`weights_cache` dice qué es mal. Los
espectáculos de navegador **Necesita *setup** en vez de **Listos**, no lo ofrece al sugerir herramienta o Detectar
todo, y pone **Puso arriba otra vez** (o **la reparación averió limas**) en su capa. Nada está descargado hasta que
alguien lo pulsa. Una carga intentó en todo caso no puede provocar una red *fetch tampoco: SAM y
*Grounding DINO carga del *Hub *cache único (*`local_files_only`), así que  falla tan
*`INFERENCE_CONNECTION_NOT_SET_UP`, nombrando la conexión y su *`download_weights` acción, en vez del
  "control propio de la biblioteca vuestro texto de" conexión del internet
(*`tests/inference/test_offline_weights_cache.py`). Anotación *provenance es *untouched por todas partes:
las #sello ya llevan el modelo *id y revisión  estuvieron hechos con.

### Poblando el *cache, y el viejo por-*workspace *cache

El *cache es la biblioteca  propio, así que cualquier cosa aquello llena él para el mismo repositorio y cometer
cuentas. *Pre-*fetching En una máquina con acceso de red es el normal *`huggingface_hub` la orden
corrida como el mismo usuario, con el mismo *cache variables, en la conexión está clavada revisión :

```bash
hf download facebook/sam2.1-hiera-tiny --revision de431c4043854a71d8101e17995dfe596bf101a5
```

Una conexión creó después en aquella revisión, en cualquier *workspace, nace a punto de aquella copia.
**Pesos de descarga** *fetches nada ya allí, y con *`HF_HUB_OFFLINE=1`  pone arriba de un
completo, listó *snapshot sólo.

Más temprano *pre-complexiones de emisión mantuvieron pesos en cada *workspace bajo *`models/`. *VisionSet Ya no
lee, emigra o elimina que directorio.  Aguanta nada un *workspace necesidades - las copias de seguridad ya
lodejan fuera - tan una vez las conexiones que utilizó  está puesto arriba otra vez, te lo puedes sacar.
Saca sólo que directorio, nunca el *workspace es otros contenidos:

```bash
rm -rf /path/to/workspace/models
```

El compartido *Hugging Cara *cache es el vuestro y otro
*workspaces y las aplicaciones lo leyeron; *VisionSet nunca *prunes lo, y  necesita no *cleanup para
*VisionSet  sake.

### Un *cached modelo las listas no ofrecen

***VisionSet No busca el *cache para modelos para ofrecer**
([#1834*](https://github.com/Robomous/VisionSet/issues/1834)). La página de Modelos, *`inference providers` y *`list_providers`
lista sólo lo que unas ofertas de #motor instaladas por nombre. Cada cual el modelo listado tiene una revisión clavada, una #motor y un
[*admission](architecture/backend/model-admission.md) veredicto. Un repositorio otra aplicación *cached
tiene ninguno de estos, no puede ser un modelo *VisionSet puede correr, y puede ser *cached en varios comete, con nada para decir cuál  significas.

Para utilizar uno, te lo nombra. Encontrar su *id y lleno comete, entonces crear la conexión:

```bash
hf cache ls --revisions --no-truncate
visionset inference create my-model --type local --model some/model \
    --revision <full commit> --device cpu --precision fp32
```

En el navegador, elige **modelo Hecho de encargo...** En la forma de conexión nueva. De un lleno cometer de quién *snapshot
[lee *`available`](#is-it-usable-now-the-shared-cache-status), la conexión nace a punto y nada
está descargado; *otherwise  espera para un conjunto explícito-arriba. La lista restringe qué está ofrecido, no qué
puede correr, pero una #motor instalada todavía tiene que servir el tipo del modelo, y sus pesos tienen que ser
[*safetensors](#checked-before-anything-costs).

## Dos controles, y lo que cada uno prueba

 Son cuestiones diferentes  sobre las mismas limas, y las #sello están escritas de modo que tampoco
alega el otro es respuesta.

| | Qué  prueba | Cómo  obra | Qué  cuesta |
| --- | --- | --- | --- |
| **Control para limas desaparecidas** (*`download_weights` en *`ready`) | Nada está **perdiendo** | Consulta el índice de descarga y *fetches cualquier cosa Segundos | ausentes;  abre #ninguno limas |
| **de Control de la lima son *undamaged** (*`check_integrity`) | Nada está **averiado** | Lee cada lima en lleno y compara su digerir en contra el el *hub publicado, como grabado en Minutos | de descarga para un modelo grande;  lee cada byte |

El primero no puede ver el fallo del segundo, y aquello es una hacienda  del *cache más que un
descuido: una lima ya allí bajo esta revisión está *regresada sin ser leído*, así que una copia que
estuvo truncado por un *filesystem error, pudrió en un disco de fallar, o editado en el sitio pasa el
*completeness control para siempre.  Emerge mucho más tarde, dentro de una carga de modelo, en una frase sobre
tensores, en una conexión la fila todavía llama **A punto**.

```bash
visionset inference check-integrity local-detector
```

Encima HTTP  es *`POST /inference/connections/{id}/check-integrity`, el cual contesta *`202` con un
trabajo de fondo cuyo *`processed` y *`total` limas de cuenta. Legal sólo para una **conexión** local que
es ya *`ready`: un *`http` la conexión no tiene ninguna lima aquí y uno cuyos pesos nunca llegados tiene
ninguno para leer, y ambos son *`INFERENCE_CONNECTION_NOT_CHECKABLE`.

**Un control está leído-único.** El *cache es el usuario es y está compartido con otro *workspaces y otras
aplicaciones, así que un control nunca elimina, movimientos o reescribe cualquier cosa en él.  Acaba en uno de cuatro
respuestas distintas:

| Código | de resultado | Lo que Remedio | de cambios |
| --- | --- | --- | --- |
| Intacto | - (el trabajo tiene éxito) | Nada; un daño de estar veredicto para aquel *snapshot está aclarado | - |
| Averió: una lima presente no empareja, o no leerá | *`WEIGHTS_DAMAGED` | El veredicto está grabado junto al *cache, la conexión vuelve a *`not_set_up`, y no *workspace cargas que *snapshot mientras la Descarga de | estands del veredicto con reparar |
| Incompleto: las limas faltan, nada presente sufre menoscabo | *`WEIGHTS_INCOMPLETE` | La conexión vuelve a *`not_set_up` | Unos pesos **de Descarga sencillos** |
| *Unverifiable: ningún digiere estuvo grabado y el *hub no puede ser leído | *`WEIGHTS_UNVERIFIABLE` | Nada | Comprueba otra vez dónde el *hub puede ser logrado, o descarga otra vez así que el digiere está grabado |

**Por qué el daño está grabado más que izquierdo a la descarga próxima.** Un *cache el golpe está regresado *unread,
así que una descarga sencilla sobre el averió los bytes les entregarían directamente atrás y llamar la conexión
a punto. Mientras unos estands de veredicto del daño, una descarga sencilla *re-lee el grabó limas después del
traslado y residuos con *`WEIGHTS_DAMAGED` a no ser que ellos ahora partido - así que un *snapshot reparado en otro lugar,
por otro *workspace u otra aplicación, está aceptado y el veredicto aclaró. El veredicto está
escrito antes de la conexión está #estar abajo, así que un accidente entre las dos hojas un *`ready` fila sobre un
*snapshot cada carga ya residuos.

**Cada *workspace ve el veredicto.**  Vive en *`visionset-meta/` junto al *cache, *keyed por el
*cache, el repositorio y la revisión clavada, así que un *`ready` conexión en otro *workspace clavado
al mismo *snapshot está rechazado con *`WEIGHTS_DAMAGED` cuándo él luego cargas, más que servidos de
averió limas. Un proceso que ya aguanta el modelo cargado lo cae: el aquello corrió el control inmediatamente
, cualquiera otro en su petición próxima.

### Reparando averió limas

La reparación es una peticiónseparada, explícita , porque  es la operación única  que reemplaza limas ya
en el compartidos *cache:

```bash
visionset inference download local-detector --repair
```

Encima HTTP  es *`POST /inference/connections/{id}/download?repair=true`; el *MCP herramienta
*`download_connection_weights` toma *`repair: true`.  Es fuera por *default en todas partes. Una reparación:

1. *fetches Cualquier cosa desaparecido, como la descarga sencilla hace;
2. Lee cada lima contra su publicado digerir - el grabado uno, o el *hub  listado cuándo ninguno
   estuvo grabado;
3. *re-*fetches Exactamente las limas que falla, para aquel repositorio y revisión sólo, a través de
   *`huggingface_hub.hf_hub_download(..., force_download=True)`. La biblioteca escribe cada cual uno a una
   lima provisional bajo su cerradura propia y lo mueve encima el *cached *blob; nada está eliminado a mano,
   y no otro repositorio, la revisión o la lima válida está tocada;
4. Lee el *re-*fetched limas otra vez, y sólo entonces aclara el veredicto y graba la conexión
   a punto.

 Cuesta un control más el *re-*fetched bytes, y  necesita la red. Si un *re-*fetched la lima todavía no
empareja, el trabajo falla con *`WEIGHTS_DAMAGED`, los estands de veredicto y la conexión se queda
*`not_set_up`. Sin digiere para verificar en contra  falla con *`WEIGHTS_UNVERIFIABLE` y *fetches
nada. Una petición de reparación nunca une una descarga sencilla ya *queued, el cual no repararía. Una vez
 tiene éxito las cargas de conexión otra vez; nada más necesita ser puesto.

Un *cache que limas de copias en vez de enlazarles (un sistema de lima sin *symlinks) puede mantener un *stale
copia en el *snapshot después del *blob está reemplazado. El poste-reparar leído coge aquello y la reparación
falla más que informar éxito.

Eliminando una conexión, un proyecto o un entero *workspace nunca saca compartió pesos o el
*`visionset-meta/` récords (*`tests/inference/test_snapshot_guard.py`). Sacando *cached los modelos está
hecho con el *Hugging herramientas de Cara, por ejemplo *`hf cache delete`.

**Un modelo comisariado es digiere barco con *VisionSet.** Cada cual el punto de asistencia comisariado tiene un artefacto manifiesta
aquello clava cada lima  está cargado de por medida y *SHA-256. Una descarga *fetches exactamente aquellas limas,
después de comprobar que el *hub les lista como el manifiesta hace, y un control compara contra el
manifestar sin la red o un récord. Los párrafos abajo son sobre cada otro modelo.

**El esperado digiere es local.** Una descarga completada graba el por-la lima digiere el *hub
publica para aquel cometer en un *`visionset-meta/` directorio junto al *Hub *cache (fuera de cada
*workspace y cada *`models--*` carpeta), *keyed por el *cache, el repositorio y el cometer, una vez,
y un control compara contra
aquel récord sin la red. El récord es una cortesía  escrito después de las limas son en sitio: si
el *hub  el listado no puede ser leído en aquel momento, la descarga todavía acaba a punto y sólo un aviso
es *logged. Un *snapshot sin utilizable récord - descargado antes de los récords existieron, dejados sin uno
aquella manera, clavado a una revisión que no es una totalidad comete *hash, o cuyo récord  no *parse - está
comprobado contra el *hub  listado vivo en cambio; **pesos de Descarga** en una conexión lista escribe
el récord desaparecido.

Los dos estados se quedan el únicos dos por todas partes. Un control que caídas atrás al *hub y no puede lograr
él - ninguna red, un repositorio que movido - falla con *`WEIGHTS_UNVERIFIABLE` y cambia nada:
 hay no publicado digiere para comparar en contra, y aquello es una ausencia  de evidencia más que un
veredicto en cualquier dirección. Un control con un récord utilizable necesita ninguna red en absoluto.

## Pidiendo dos veces mientras uno está corriendo

**Una segunda petición une el corrido ya en vuelo.** Pedir una descarga mientras esta conexión tiene
uno *queued o corriendo y la respuesta es que trabajo - el mismo *`202`, el mismo *`Location`, el *id del
 traslado ya yendo - más que un segundo traslado del mismo *gigabytes. Un control *behaves
la misma manera. Así que un doble-clic, un segundo tabulador y un *retried petición todos acaban mirar una carrera,
el cual es qué   quisieron en primer lugar.

 Saca la repetición normal más que ganador una raza: dos peticiones que llegan en el mismo
instante puede todavía ambos encuentran nada corriendo y ambos *queue. Cerrando que significaría el *queue
alegando obra en el momento  está pedido, el cual es un costado cada clase de trabajo de fondo pagaría
 para el beneficio de esta una pantalla.

**El navegador retira la oferta mientras cualquier carrera es viva.** Todo tres controles sobre las limas de una
conexión grises fuera y decir qué está pasando - *Descargando…*, *Comprobando…*, *Leyendo cada
lima…* - porque  obran encima uno *cache. La bandera está leída de la conexión más que recordado
por el tabulador que pulsó el botón, así que un segundo tabulador y el navegador de un colega lo retira demasiado.

**Nada está rechazado, aun así.** Qué una conexión declara en *`allowed_actions` es una función de
su *setup estado y su clase, y ningún corrido de cualesquier cambios de clase tampoco uno: una descarga pedida
mientras un control lee las mismas limas está aceptada y *queued. Aquello es deliberado. Una negativa tendría que ser
  construida en una fila de trabajo que es vivo, y **sólo la superficie de HTTP hace un** - el CLI y el *MCP
las herramientas corren las mismas dos operaciones *inline, porque tampoco tiene un expedidor para entregar la obra a. Así que
la regla ataría una visita en tres mientras alegando una exclusividad ninguno de ellos podría confiar encima.
Él  también hebra una conexión detrás de acciones  rechaza siempre que un trabajador murió aguantar un trabajo -
el fallo *`sweep_orphans` existe para aclarar arriba más que uno para diseñar alrededor.

En una terminal, y a través de un *MCP herramienta, cada bloques de llamada hasta que  está hecho, así que uno pela o un
agente *serialises él.

**Encima uno *snapshot, *VisionSet  operaciones propias *serialise.** Una descarga, un control y una reparación toman
una cerradura de lima en *`visionset-meta/`, *keyed por el *cache, el repositorio y la revisión clavada, de
cualquier proceso - el servidor, un trabajador, una terminal, un agente, otro *workspace. Las segundas una esperas,
y dice tan en su progreso, más que leer limas el primero está reemplazando. Diferente *snapshots
nunca espera para cada otro, y *`huggingface_hub` todavía toma su propio por-cerraduras de lima para cada
traslado. Otras aplicaciones que comparten el *cache toma sólo las cerraduras de la biblioteca: *VisionSet no les
controla, y un control que corre uno de sus descargas puede informar daño que era un escribir en
vuelo. Comprobando otra vez lo resuelve. En un sistema de lima que no puede cerrar, la operación corre *unlocked y
registros un aviso. Las ventanas utiliza *`msvcrt` byte-cerraduras de gama y es *untested.

## Qué modelo unos nombres de conexión está fijado una vez él está puesto arriba

El modelo de una conexión - *`model_id` y *`model_revision` junto - puede ser cambiado sólo mientras
la conexión tiene nada cometido a él: un *`local` conexión que es todavía *`not_set_up`.
Hasta los pesos llegan la remisión es un plan , y un plan puede cambiar; el editar olvida lo que
amable de modelo la fila lo pensó aguantada y la #motor grabada para él, porque ambos eran
respuestas  sobre la remisión anterior. Una vez los pesos son aquí la conexión *es* aquellos
pesos - las #sello llevan su *id como *provenance, el familiares y la #motor estuvo leída fuera de aquel
modelo  *config - y un modelo diferente es una conexión nueva , no un editar a este un. Un *`http`
la conexión nace *`ready`, así que su modelo está fijado en creación.

La regla te logras la manera cada puerta en esta página hace. *`update_model` Parece en
*`allowed_actions` exactamente dónde el modelo puede todavía cambio, el editar la forma ofrece los campos
de modelo sólo mientras  hace y *otherwise espectáculos la remisión como hecho junto a los campos  puedes
editar, y un editar aquello movería la remisión *anywhere más está rechazado con
*`INFERENCE_CONNECTION_MODEL_FIXED` (409), nombrando el remedio. Qué siempre puedes editar es el nombre,
el aparato y la precisión - y, para un *`http` conexión, el *endpoint y el *credential
variable. Enviando la misma remisión de modelo recula sin cambios no es un movimiento: el cliente único allí
es envía la forma entera en cada editar, y un rebautiza tener que no leído como *retarget.

## Qué aparato corre el modelo

Una conexión local nombra el aparato  corre encima, y  hay tres para nombrar.

| Aparato | Qué  es | Precisión  |
| --- | --- | --- |
| *`cpu` | El procesador. Cada máquina tiene uno, y  es el *default una conexión nueva abre en | *`fp32` |
| *`cuda` | Un *NVIDIA *GPU. Una máquina con más de uno dirige el resto como *`cuda:1`, *`cuda:2` y tan en | *`fp16` o *`fp32` |
| *`mps` | Silicio de Manzana  *GPU, en un M-series *Mac.  hay sólo nunca uno de él | *`fp32` |

**Encima Silicio de Manzana nada necesita configurar más allá escogiendo el aparato.** El *runtime es el
todo el mundo instala, el *macOS (Silicio de Apple) ruedas  trae lleva apoyo de Metal ya,
y  hay ningún segundo índice de envase, ninguna variable de entorno y ninguna bandera de complexión. Crear la
conexión con *`mps` y  corre en el *GPU.

**Un aparato esta máquina no ofrece está rechazado**, como *`INFERENCE_DEVICE_UNAVAILABLE`, antes de que
cualquier cosa descarga o cargas. La misma regla cubre todo tres, así que *`mps` en una máquina sin Metal
*behaves exactamente tan *`cuda` en una máquina sin *NVIDIA *GPU. La negativa lista los aparatos la
máquina tiene (*`available_devices`), y el remedio es para editar la conexión a uno de ellos.
Las emisiones más tempranas corrieron en el *CPU en precisión llena y *logged un aviso; aquel *fallback está ido,
porque una conexión que tranquilamente corrió muchas veces más lento, en una precisión diferente, producido
resulta aquello miraba derecho y no fue la configuración cualquiera escogió. Un *workspace configurado en un
*workstation  por tanto residuos en un portátil hasta su conexión nombra un aparato el portátil tiene.

**Un aparato que es allí y lleno es una respuesta diferente.** La negativa por encima de portadas un aparato esta
máquina no tiene; no puede cubrir uno aquello existe y no tiene la memoria para el modelo
 escogiste, el cual es lo que  un punto de asistencia grande en un pequeño *GPU carreras a. Aquello emerge tan
*`INFERENCE_OUT_OF_MEMORY` en el momento de la carrera - la carga es perezosa, así que la primera predicción es
donde  cumples él - y el mensaje nombra el aparato que llenó arriba y las maneras fuera lo: un modelo
más pequeño de la lista comisariada, la misma conexión movió a *`cpu`, o cualquier cosa más está aguantando el
aparato liberó. En el *CPU el remedio medio queda fuera, porque  hay en ninguna parte más allá para ir.

**Un corrido en un *GPU también puede agotar la memoria propia de la máquina más que la carta es**, porque las
imágenes están descodificadas y los tensores construyeron en el anfitriones antes de que cualquier cosa mueve al aparato, y el
resultado está copiado atrás la misma manera. El mensaje dice cuál del dos corrió fuera, y los remedios
difieren: una escasez anfitriona está contestada por un modelo más pequeño o por liberar memoria en la máquina, y
moviendo que conexión a *`cpu` está nombrado como la cosa *no* para hacer, porque  pone los pesos en
la memoria que sólo corrió fuera. Agotando la memoria de la máquina fuera del que descodifica modelo una imagen
muy grande, decir - no es este error en absoluto, y llega como un interno un.

**La precisión media aplica en *CUDA sólo**, y el *kernel dice tan más que absorberlo: un *`cpu`
o *`mps` la conexión que pide *`fp16` está rechazado en creación. En un *CPU lo nunca fue la
elección conservadora  parece - *`float16` aritmética fuera de *CUDA  *autocast es más lento que el
*`float32` lo evitaba - y el metal tiene no *float64 en absoluto con un *bfloat16 aquello varía entre
emisiones, precisión tan llena es el formato único  que *behaves igual en cada *Mac. Un poniendo los
adaptadores caerían es uno la fila  *otherwise ir en mostrar como si  tuvo un efecto.

Dónde el metal no tiene ninguna implementación para un operador un modelo coge, aquello una carreras de operador en
el *CPU y el resto de las estancias de pase del delantero en el *GPU. Nada tiene que ser girado encima para este;
los adaptadores se lopiden.

**Ambos campos son cerró vocabularios.** *`device` Es *`cpu`, *`mps`, *`cuda`, o *`cuda:N` para el
segundo *GPU en una máquina que tiene uno; *`precision` es *`fp16` o *`fp32`, y *`float16`, *`half`,
*`float32` y *`full` está aceptado como ortografías de aquellos dos. Cualquier cosa más está rechazada con una
frase que nombra los miembros. Qué esto cierra es un vacío más que una libertad: *`gpu` utilizado para ser
aceptado y entonces resuelto al *CPU, así que la conexión describió un corrido que nunca pasó.
Un aparato es en el vocabulario cuándo los adaptadores lo pueden honrar, el cual es por qué *`mps` es en él y
*`gpu` y *`auto` no es.

** hay no *fallback.** Pidiendo un aparato la máquina no ofrece está rechazado como
*`INFERENCE_DEVICE_UNAVAILABLE`, así que una conexión que carreras y dice *`cuda` significa un *GPU corrió. Un
pasado ordinal el último *GPU (*`cuda:3` en un dos-*GPU máquina) es un aparato la máquina no ofrece,
y está rechazado la misma manera, nombrando los aparatos  tiene. Corriendo fuera de la memoria es el
error de recurso documentado , encima. La negativa está probada contra una linterna de colilla; ve
[Probado y no *tested](#tested-and-not-tested).

## Qué #motor sirve el modelo

Corriendo un modelo es una **#motor  ** trabajo - un adaptador que declara las familias de modelo  sirve,
encontrado a través de una entrada-grupo de punto de modo que uno alguien *`pip`-cuentas instaladas. Una conexión
graba qué #motor lo sirve, en *`provider_id`, y el récord es una respuesta  alguien dio
más que uno salió: una conexión creada de un ofrecido cataloga la entrada graba la
#motor que lo ofreció, y una descarga aquello tuvo que resolver uno graba la #motor él de hecho
utilizado - una observación, no una suposición.

**Las estancias familiares leídas del descargados *config, y ambos hechos están mantenidos porque  contestan
cuestiones diferentes.** La familia dice lo que amable de modelo esto es:  es qué coge una
conexión señalada en la clase incorrecta de modelo, y qué dice una #motor que sirve varias familias
cuál  está corriendo. El proveedor dice *que quién lo corre*, el cual es *knowable antes de que cualquier cosa está
descargada - y obrando la #motor fuera de la familia no puede ser, para una conexión cuyos
pesos no son aquí: escogiendo una #motor necesita la familia, las necesidades familiares el *config, y el
*config sólo llega con los pesos el *unchosen la #motor estuvo supuesta a *fetch. Grabando la
#motor rompe que círculo, y  es qué deja la descarga pide la
fuente de pesos propios de la #motor grabada para tasar y *fetch - así que una #motor cuyos pesos provienen a algún lugar otro que
el *hub es de hecho pidió.

**Una #motor grabada que no es instalado aquí está rechazado por nombre**, nunca tranquilamente reemplazado por
quienquiera más sirve el mismo familiar - que correría la conexión a través de una #motor nadie
escogió. La fila dice que quién lo tendría que correr y esta instalación no les tiene; la negativa
lista qué está instalado, y el remedio es para instalar la distribución que proporciona la #motor
nombrada o para señalar la conexión en un modelo uno de estos sirve. En un listado, uno rema nombrar
una #motor nadie tiene cuesta que fila su familia tardía leída y nada más - la página  es en
quieto *renders.

**Una #motor grabada que no sirve lo que el *config declara está rechazado también**, el cual es por qué
registro uno no hace leyendo el *config innecesario: el *declaration encima el disco es todavía
el control que coge una conexión señalada en la clase incorrecta de modelo.

**Un registro de conexión ninguno resuelve por familiar**, exactamente como cada conexión hizo antes
 había *anywhere para grabar uno, y su descarga proviene el *hub como siempre tiene. La
primera descarga que tiene éxito escribe a tal fila la #motor  utilizó, así que una conexión creada
antes de este existido adquiere su respuesta el primer tiempo sus pesos llegan. *`None` Es
legítimo y se queda legítimo: una mano-modelo escrito nada en el catalogar las ofertas graba
nada, y está servido por *whichever la #motor instalada declara su familia.

**Un *`http` la conexión graba la #motor que pidió su *endpoint** - *`http`, el construido-en
#motor que habla el contrato abajo - y resuelve por aquel y por la capacidad el *endpoint
declaró;  hay no *config en esta máquina para leer.

## Qué una conexión puede ser pedida

Una fila de conexión dice donde unas carreras de modelo y si sus pesos son aquí. Tampoco contesta la
cuestión una visita tiene que resolver *antes de* pedir: hace este modelo toma la clase de puntual I estoy a punto de
  envía? Así que una conexión también declara qué  puede ser pedido.

```json
{ "setup_state": "ready", "capabilities": ["point_suggest"], "produces": ["bbox", "polygon"], … }
```

*`produces` Junto a  nombra las formas las respuestas de modelo en — las geometrías un *pre-etiquetar corrido
contra esta conexión puede escribir — ordenada, y vacío exactamente cuándo *`capabilities` es: una
conexión nadie ha leído promete ninguna forma.  Es igual *declaration el lote-*scoped
*pre-informes de plan de la #sello, antes de cualquier lote lo angosta a qué un *schema puede tomar.

Cada superficie lee una conexión a través de una proyección, así que un más viejo *`ready` la conexión asoma las mismas
 capacidades encima RESTO, el CLI y *MCP
([el *backfill](architecture/backend/inference.md#the-family-is-recorded-not-only-resolved)).

| La capacidad | Significa | Consumida por |
| --- | --- | --- |
| *`point_suggest` | Darme la cosa bajo estos puntos | [sugiriendo una forma de un *click](#suggesting-a-shape-from-a-click), bajo |
| *`text_detect` | Encontrar todo este nombre de palabras | [*pre-marcaje un *job](batches.md#pre-labeling) |
| *`class_list` | Encontrar estos, fuera de las clases el modelo estuvo entrenado encima | [*pre-marcaje un *job](batches.md#pre-labeling), [*proposals](batches.md#proposing-before-writing) |
| *`unprompted` | Respuesta sobre la imagen entera, pidió nada | [*pre-marcaje un *job](batches.md#pre-labeling), [*proposals](batches.md#proposing-before-writing) |
| *`box_suggest` | Darme el interior de cosa cada cual de estas cajas | [perfilando lo que un detector *finds](#outlining-what-a-detector-finds), bajo |
| *`text_recognize` | Leído el texto, cada pieza como región y su serie | [modelo *admission](architecture/backend/model-admission.md#text-recognition-candidates) |
| *`visual_prompt` | Encontrar más como estos ejemplos | [visuales *prompts](visual-prompts.md), *SDK sólo |

**El vocabulario está cerrado y el conjunto de los modelos que contestan a él no es.** Estos siete es la
totalidad de qué una conexión puede declarar, y cada cual está consumido dónde la mesa dice. Qué
*respuesta de* familias del modelo a ellos pertenece a esta instalación más que a esta emisión: una
#motor declara las familias  sirve, qué cada cual puede ser pedido y las formas  contesta en,
y las #motor están encontradas
a través de una entrada-grupo de punto, así que uno alguien *`pip`-instalado sirve familias este repositorio
nunca ha oído de. Qué estos barcos de distribución sirve el SAM (*SlimSAM), SAM 2 y SAM 3 familias para
*`point_suggest` (SAM y SAM 2 también para *`box_suggest`, contestó sólo como polígono), el *Grounding
DINO familias para *`text_detect`, y *RF-*DETR (*`rf_detr` para
cajas, *`rf_detr.RfDetrForInstanceSegmentation` para máscaras) y D-FINOS (*`d_fine`, cajas) para
*`class_list`, *SigLIP 2
(*`siglip`) para *`text_detect` contestados como etiquetasdeimagen entera, y *OWLv2 y BÚHO-*ViT (*`owlv2`,
*`owlvit`) para *`text_detect` contestado en cajas, y *UperNet
(*`upernet.UperNetForSemanticSegmentation`) para *`class_list` contestados como *`semantic` máscaras, y
*RTMPose (*`rtmpose`) para *`box_suggest` contestados tan *`keypoints` para *`pose`, el cual sólo el
[detector-y-posar *pipeline](#estimating-joints-for-what-a-detector-finds) pide.

La tarea cada cual respuestas de punto de asistencia admitido, y lo que #ninguno respuestas de modelo en 0.3.1, está listado en el
[apoyo *matrix](support-matrix.md#not-supported-in-031).

**Una familia declarada no es un modelo verificado.** Un nombre familiar dice que qué adaptador lee un modelo
*config y cuál lo apunta puede ser pedido. No dice que un punto de asistencia particular produce
#sello buenas, o que cualquier punto de asistencia de estas familias ha sido fin corrido para acabar en CI: la inferencia *suites paseo los
adaptadores con estand-en modelos y biblioteca-construyó tensores, descarga ningún peso y correr ningún pase
de delantero real, y *`facebook/sam3` también necesita el acceso pedido de su
editor. Uno el punto de asistencia liberado de cada familia está corrido encima demanda, con los resultados en
[inferencia Real, en *demand](#real-inference-on-demand). Para verificó los aparatos ven [#Programa y
*runtimes](support-matrix.md#platforms-and-runtimes).

***RF-*DETR Detecta una lista fija de clases y respuestas sólo en cajas.** El *`rf-detr` la #motor corre
*`RfDetrForObjectDetection` puntos de asistencia. Su jefa sabe la 80 COCO categorías y nada más,
así que  está pedido con el *schema  nombres de clase (*`class_list`), nunca con palabras o puntos. Un
*schema la clase empareja una COCO categoría cuándo los nombres son iguales ignorando caso, con *`_` y *`-`
leído como espacios: *`traffic_light` y *`Traffic light` tanto pedir *`traffic light`.  hay no
*synonyms y ningún plural (*`motorbike` y *`cats` partido nada). Emparejando lee el nombre sólo,
nunca lo que la clase significa: COCO  *`mouse` es un ratón de ordenador, *`keyboard` un teclado de ordenador
y *`orange` la fruta, así que un *schema la clase nombrada para un animal o un color coge aquellas cajas . Si dos
*schema las clases normalizan a la misma categoría, cada caja de él va al listó primero. Unas
tierras de #sello bajo el nombre de clase como el *schema lo deletrea. Clases que partido nada es todavía listado en el plan es pidió
clases, desde el plan no lee el vocabulario del modelo, pero nunca coger una #sello. Una
carrera donde #ninguno partidos de clase está rechazado con *`UNSUPPORTED_PROMPT` en su primera imagen; nada
está escrito. Las detecciones no son *de-duplicó: el modelo está entrenado para dar uno boxea por objeto
y río arriba aplica ninguna supresión. Dos *overlapping las cajas de una clase pueden
ambos llegan; un *reviewer puede caer uno. Los puntos de asistencia de segmentación son una familia  de su propios,
abajo, y contestar ninguna caja. Sólo el cuatro apache-2.0 medidas de detección encima están ofrecidas y
admitió. *Atto, *Femto, *Pico, XL y 2XL es bajo el *Roboflow Licencia de Modelo de la #Programa y barco en
el *`rfdetr[plus]` envase, no tan abierto *Hub repositorios. Otro abierto *RF-*DETR repositorio de detección,
como *`Roboflow/rf-detr-base` (un *`RfDetrForObjectDetection` punto de asistencia cuya carta
declara apache-2.0), todavía puede ser escrito en como conexión bajo las reglas para cualquier modelo el
cataloga no lista:  está asomado como ***Unreviewed**, nadie ha leído su licencia, el
repositorio es *fetched la totalidad exceptúa pepinillo-pesos de formato, sin lista de lima clavada o publicado
digiere para  comprobarlo en contra, una
revisión sin *safetensors los pesos está rechazado, y su *config tiene que declarar un punto de asistencia
de detección para la #motor para correrlo.

***RF-*DETR-*Seg Respuestas la misma lista de clase con una enmascara por caso.** El seis
*`RfDetrForInstanceSegmentation` los puntos de asistencia encima declaran el mismo *`model_type`, *`rf_detr`, como los
detectores; su familia es *`rf_detr.RfDetrForInstanceSegmentation`, leído del
*`architectures` su *config listas, así que una conexión a una es un *segmenter antes de que es nunca cargado
.  Contesta *`segment` de un *`class_list`, en *`mask` sólo. Pidiendo él para *`detect`, para un
*`polygon` o para un *`bbox` está rechazado con *`UNSUPPORTED_TASK` o *`GEOMETRY_NOT_PRODUCED` antes de un
modelo está cargado, y una conexión de detección pidió *`segment` o *`mask` está rechazado la misma manera.
Ningún polígono está localizado de una máscara, porque localizando pierde agujeros y píxeles; una caja, donde uno está
querido, es la máscara está encerrando caja, el cual COCO exporta ya escribe como cada máscara  *`bbox`.
La clase que empareja es los detectores': la misma 80 COCO categorías, la misma regla de ortografía, el mismo
*`UNSUPPORTED_PROMPT` cuándo nada empareja. Cada máscara es un caso , en la medida propia del cuadro en
la orientación el cuadro estuvo medido en, carrera-la #periodo codificada como *VisionSet anotación
de máscara. Agujeros y piezas separadas de una estancia de caso como el modelo les dibujó, y dos
casos que *overlap tanto mantener los píxeles  comparten: nada está fusionado, *flattened a un
mapa de clase o suprimió. Las máscaras son corte  donde el *upsampled máscara *logit es encima 0, como el río arriba
*predictor hace; uno sin píxel está caído. Los candidatos son la consulta superior -y-pares de categoría, como
muchos como el modelo tiene consultas, con *unasked las categorías excluyeron antes de que  están tomados, así que una
consulta puede volver debajo dos pidió clases como dos #sello con una enmascaran.  Llegan marcador
más alto primero, y el piso de marcador es *inclusive. Un propuesto o *pre-*labeled la máscara está almacenada, liberado
y exportado como cualquier otra máscara - COCO lo escribe tan *RLE - y abre en las herramientas de máscara del editor.
Esto es segmentación de caso  sólo; ningún semántico o *panoptic la salida está alegada. No ofrecido:
*`Roboflow/rf-detr-seg-preview`, el cual el río arriba el envase marca *deprecated, y
*`Roboflow/rf-detr-segmentation`, un *unversioned repositorio cuyas limas son el preestreno  es,
byte para byte.

**D-FINO detecta la misma manera, de la COCO-puntos de asistencia únicos sólo.** El *`dfine` la #motor corre
*`DFineForObjectDetection` puntos de asistencia, familiares *`d_fine`, y contesta *`detect` de un *`class_list`
en *`bbox` sólo; palabras, puntos, ningún puntuales, otra tarea u otra forma están rechazadas antes de un
modelo está cargado, exactamente en cuanto a *RF-*DETR. La clase que empareja, el enmascaramiento de *unasked las clases antes de las
candidatas superiores están tomadas, el por-axiales *scaling y la ausencia de supresión es *RF-*DETR es: el
procesador (*`RTDetrImageProcessor`) calabazas cada cuadro a 640 por 640 sin mantener su
aspecto, el modelo puntúa cada consulta y clase con un sigmoideo, la copa 300 pares están mantenidos y
cada caja es *scaled atrás por los cota y ancho propios del cuadro. En fotografías reales las cajas
transformadores iguales' propios *`post_process_object_detection` hasta dentro 3.1*e-5 *px. Un asuntos
de diferencia a un *schema: el publicó las jefas son la 80 COCO clases  en 80 #hueco contiguas, sin
 *`N/A` #hueco, pero seis de ellos están deletreados la manera más vieja  - *`motorbike`, *`aeroplane`, *`sofa`,
*`pottedplant`, *`diningtable` y *`tvmonitor` donde *RF-*DETR dice *`motorcycle`, *`airplane`,
*`couch`, *`potted plant`, *`dining table` y *`tv`. Emparejando es por nombre, sin *synonyms, así que un
*schema clase *`couch` coge ningún D-caja FINA y *`motorbike` hace; *`DiningTable` partidos
*`diningtable`, pero *`dining_table`  no. Ofrecido y admitió: la cuatro COCO-puntos de asistencia únicos
en la mesa encima. No ofrecido: cada *`ustc-community/dfine-*-obj365` y *`*-obj2coco`
repositorio, cuyo *Objects365 apellido el río arriba *maintainers dice no es comercialmente aclarado,
y *`ustc-community/dfine-nano-coco`, el cual estuvo publicado más tarde con una lima de procesador diferente
y no ha sido revisado. Segmentación, pose y orientó las cajas no son ofrecidas.

D-FINO  no corrido en el navegador. Un *ONNX la exportación del punto de asistencia pequeño estuvo probada encima
2026-12-06 con linterna 2.15.0, transformadores 5.26.0 y *onnxruntime 1.29.0 (el alfiler de navegador):
el *default *`torch.onnx.export` (*`dynamo=True`) falla, porque el programa exportado aguanta un
*`aten._is_all_true` nodo sin *ONNX traducción; el *TorchScript exportador (*`dynamo=False`,
*opset 18) escribe un 41.5 MB *graph que *onnxruntime en *CPU carreras dentro 2.4*e-4 de *PyTorch en el
*logits y 1.4*e-5 en las cajas, con la misma copa diez consulta-y-pares de clase, en un fijos 640 por
640 entrada. *`onnx-community/dfine_s_coco-ONNX` (*`a3cf0314`) Existe, convertido para Transformers.js
de un nombre más temprano del repositorio pequeño, sin licencia en su carta; no es admitido.
Tampoco *graph está alambrado al navegador *runtime, tiene un navegador manifiesta o ha corrido en un navegador:
ejecución de navegador de D-FINO no es implementado.

***SigLIP 2 etiquetas imágenes enteras de los nombres de clase, el cero disparó.** El *`siglip` la #motor corre
*SigLIP 2 imagen-el texto dual *encoders.  Está pedido con palabras (*`text_detect`) para el *`classify` tarea
y respuestas sólo en *`classification_tag`: una etiqueta por clase  juzga presente, nunca una región.
Pidiendo él para *`detect` o *`segment`, o para cualquier otra forma, está rechazado con *`UNSUPPORTED_TASK`
o *`GEOMETRY_NOT_PRODUCED`, y una lista de clase, puntos o no puntuales con *`UNSUPPORTED_PROMPT`,
antes de un modelo está cargado. Cada nombre de clase está leído como la frase *`this is a photo of
{class}.`, más bajo-*cased, con *`_` y *`-` leído como espacios, y *tokenized a exactamente 64 *tokens, tan
*SigLIP 2 estuvo entrenado. La clase nombra aquello lee igual, difiriendo sólo en caso, *`_`, *`-` o
espaciando (*`traffic_light` y *`traffic light`), sería uno puntual, y ninguna respuesta podría decir qué
clase  significó, así que un *pre-etiquetar corrido pide ninguno de ellos: cada cual queda fuera del plan como
*`name_collision`, con *`conflicts_with` nombrando el otros, y un *schema en qué cada
*askable clase *collides está rechazado con *`SCHEMA_HAS_NO_DETECTABLE_CLASS`. Les rebautiza aparte a etiqueta
les. La plantilla es el  los ejemplos de Google y el
*`transformers` uso de tubería, y  es el único un: encima seis COCO fotografía  crió el marcador de la clase
derecha sobre el *bare nombre encima cinco (un oso 0.19 a 0.41, un signo de parón 0.89 a 0.96, una cama
0.007 a 0.019) y dejó cada clase incorrecta abajo 0.002. **El marcador no es una probabilidad.** Cada
clase está puntuada en su propio, *`sigmoid(exp(t) * cos(image, text) + b)` con el punto de asistencia  propio *`t`
y *`b`, y que crudo sigmoideo es la etiqueta  *`confidence`. Nada calibra él para una lista
de clase arbitraria, y el sesgo del punto de asistencia es conservador: las respuestas derechas en fotografías reales puntuaron
*anywhere de 0.002 a 0.96, así que un piso que trajes un detector cae la mayoría de ellos. Una petición puede
ser *multi-#sello - cada clase en o por encima del piso, el *default - o solo-#sello - como máximo una
etiqueta, la clase quepuntúasuperior, sólo si  logra el piso, los lazos a la clase listaron primero; cada
*pre-etiquetar lanzador y la propuesta lo toma tan *`label_policy` (*`--label-policy` en la línea de orden).
La póliza es una riña de carrera  y no es almacenado con las #sello. Revisándoles en el editor
por tanto tiene sus #Sello *propias por elección* de imagen, hecho en tiempo de reseña, empezando en *multi-#sello en
cada trabajo, e independiente de la carrera es;
La reseña asoma el mismo marcador crudo, etiquetado como no una probabilidad, y su umbraldemarcador bajo
(0.50 por *default) es una ayuda de lectura, no un corte calibrado — ve
[el *annotator](ui/annotator.md#reviewing-model-labels).
Un corrido que sólo clasifica y nombra no *`minimum_confidence` aplica *`0.001` en vez del
detector *default de *`0.35`: en las mismas seis fotografías cada clase derecha puntuada entre 0.0024
y 0.96 y ninguna clase que ninguno de ellos asoma encima 3.9*e-5; *`0.001` sienta bajo la respuesta derecha más baja
y por encima de cada clase ausente.  Es un punto de partida  para este punto de asistencia, no una calibración, y
retirar no es medido. Sólo *`google/siglip2-base-patch16-224` en 224 *px está comisariado. Su *`model_type`, *`siglip`, es también *SigLIP 1 es y que de afinado
*`SiglipForImageClassification` jefas, y *SigLIP 2 declara no *`architectures` para  decirles
aparte, así que una conexión a cualquiera de ellos lee tan *`siglip`; la carga rechaza uno cuyo *config nombres
una arquitectura otro que *`SiglipModel`, o cuyo *tokenizer no es *SigLIP 2  Gemma *tokenizer,
con *`INFERENCE_CONNECTION_NOT_RUNNABLE`.

***OWLv2 Y BÚHO-*ViT encontrar lo que nombre de palabras, en cajas.** El *`owl` la #motor corre *OWLv2
(*`owlv2`) y BÚHO-*ViT (*`owlvit`) detectores, dos familias con su poste propio-procesando. Cada cual está
pedido con palabras (*`text_detect`) para *`detect` y respuestas sólo en *`bbox`; pidiendo *`segment`,
*`classify` o cualquiera otra tarea, para otra forma, o con una lista de clase, puntos o no puntuales está
rechazado antes de un modelo está cargado. Cada nombre de clase es su consulta de texto propia , leído más bajo-*cased con
*`_` y *`-` como espacios y no plantilla puntual, y cada respuestas de caja debajo el consulta
 puntúa más alto, así que una #sello es siempre exactamente una clase pidió, nunca dos corrido junto. Nombres
que difiere sólo en el caso está pedido una vez, bajo la primera ortografía; dos nombres diferentes que
leería como el mismo texto (*`traffic_light` y *`traffic light`) está rechazado con
*`UNSUPPORTED_PROMPT` más que fusionado, y así que es un nombre más largo que el 16 *tokens el texto del BÚHO
*encoder lee, inicio y acabar incluido, el cual está rechazado una vez el *tokenizer es cargado y antes de
los pesos son, nunca cortados cortos. El marcador es la consulta   sigmoideo, el piso es *inclusive, y
*overlapping las cajas están suprimidas a través de clases en cuanto a *Grounding DINO. Un nombre el cuadro no
asoma marcadores abajo y coge ninguna caja. **Los marcadores corren más bajos que *Grounding DINO es**: encima COCO
fotografía *OWLv2  las respuestas derechas puntuadas 0.37 a 0.73 y BÚHO-*ViT  0.16 a 0.64, con una copa abajo
0.1, así que el *default piso de *`0.35` gotas mucho BÚHO-*ViT cajas; más bajo lo, como las carreras abajo hicieron con *`0.2`. *OWLv2 Tampones
el cuadro a una plaza en el inferior y derecho antes de *resizing, así que sus cajas son *scaled por el
lado más largo y *clipped al cuadro; BÚHO-*ViT *resizes sin acolchar, así que cada balanza axial por
su lado propio. Imagen-guiado (un-disparado) la detección no es ofrecida. *`google/owlvit-large-patch14` Es
apache-2.0 pero publica sólo *`pytorch_model.bin`, el cual *safetensors-único cargando residuos, así que
no es ofrecido; escrito en como conexión, su descarga está rechazada con
*`INFERENCE_SECURITY_RESTRICTED`.

***UperNet *ConvNeXt #Sello cada píxel con una clase: segmentación semántica.** El *`upernet`
la #motor corre *`UperNetForSemanticSegmentation` puntos de asistencia, familiares
*`upernet.UperNetForSemanticSegmentation`. El dos comisarió unos estuvieron entrenados en *ADE20K  150 categorías
de escena (*`wall`, *`floor`, *`person`, *`television receiver`, ...).  Está pedido con el *schema
nombres de clase (*`class_list`) para *`semantic` y respuestas sólo en *`mask`. Pidiendo él para *`segment`,
*`detect` o *`classify`, para un *`polygon` o un *`bbox`, o con palabras, puntos o no puntuales está rechazado
con *`UNSUPPORTED_TASK`, *`GEOMETRY_NOT_PRODUCED` o *`UNSUPPORTED_PROMPT` antes de un modelo está cargado.

- **Mapeo de clase.** Los nombres de una categoría son su #sello y, donde las comas de controles de la #sello
  (*`building, edifice`), cada parte. Un *schema la clase alega cada categoría uno de de quién nombres *equals
  lo ignorando caso, con *`_` y *`-` leído como espacios: *`television_receiver` pide *`television
  receiver`.  hay no otro *synonyms y ningún plural. Uno *schema la clase puede alegar varias
  categorías, y sus píxeles acaecen uno enmascara. Una categoría dos *schema las clases alegarían va al
   listó primero. Unas tierras de #sello bajo el nombre de clase como el *schema lo deletrea. Una carrera donde #ninguno
  partidos de clase está rechazado con *`UNSUPPORTED_PROMPT` una vez las #sello del modelo están leídas. El comisarió
  puntos de asistencia' las #sello son nombres solos ; ninguno aguanta una coma.
- **Propiedad de píxel.** El *argmax atropella todo 150 categorías, nunca sólo el pedidos unos. Un píxel
  cuya categoría superior ningún *schema reclamaciones de clase se queda *unlabeled. Nunca es entregado al próximo-clase
  pedida mejor, y ninguna clase está inventada para él. *ADE20K  la jefa tiene no categoría de fondo, tan
  "*unlabeled" aquí siempre significa "una categoría el *schema no pidió". Máscaras nunca *overlap, y
  cada clase coge como máximo una enmascara por cuadro. Ningún caso está dicho aparte, y ningún polígono o la caja está
  derivado.
- **Resolución.** El modelo  *logits es *resized *bilinearly a los ancho y cota propios del cuadro,
  en la orientación el cuadro estuvo medido en, y el *argmax está tomado allí. Las #sello nunca son
  *upsampled. Esto es el *`transformers` poste semántico-procesando, hecho en bandas de filas. Un
  4032 *x 3024 cuadro tomó 0.5 *s tibio en un *GPU en una cumbre de 882 *MiB. El
  poste propio de la biblioteca-procesando pedido un 6.8 *GiB asignación para el mismo cuadro y falló.
- **Confianza.** La confianza de una máscara es el malo, sobre sus píxeles, del *softmax probabilidad de
  la categoría superior de cada píxel. Una máscara bajo el piso está caída, y sus píxeles se quedan *unlabeled.
  Las máscaras llegan en *schema orden.
- **Reseña y exportación.** Un propuesto o *pre-*labeled la máscara está almacenada, corregido, liberado y exportado
  como cualquier otra máscara. El *provenance tarea de récords *`semantic` y apuntar *`class_list`. *`segmentation-png`
  Escribe el mapa de clase con *ids 1 arriba en *schema orden y 0 para de fondo. Un *unlabeled el píxel
  está escrito como 0, así que  es *indistinguishable de de fondo, y el descriptor  *`ignore` lista
Es siempre vacío: *VisionSet tiene ningún ignorar #sello para escribir. El editor y ruta de actualización de la anotación no
  aplican propiedad exclusiva. Una máscara corregida que *overlaps otra clase es está mantenido tan dibujado.
  Encima exportar el más bajo *id toma el disputó píxeles, y el descriptor les cuenta debajo
  *`visionset.overlaps`.

Sólo el minúsculo y medidas de base publican *`model.safetensors`; *`upernet-convnext-small` y *`-large`
publica sólo *`pytorch_model.bin` y no es ofrecido. *SegFormer Y *Mask2Former los puntos de asistencia no son
ofrecidos tampoco; [modelo *admission](architecture/backend/model-admission.md#semantic-segmentation-candidates)
dice por qué, y su [*Mask2Former *review](architecture/backend/model-admission.md#mask2former-candidates)
portadas el caso y *panoptic variantes también: ningún *panoptic la tarea está ofrecida.
El [*RF-*DETR *Keypoint Preestreno *review](architecture/backend/model-admission.md#rf-detr-keypoint-preview-candidate)
récords por qué aquel punto de asistencia no ofrece ninguna pose o persona-tarea de cajas tampoco.

**Leído del modelo, nunca de su nombre.** El valor proviene el *`model_type` el
descargado *config declara - cualificado por uno de su declarado *`architectures` donde una #motor
instalada sirve una jefa sola de aquel tipo, tan *RF-*DETR-*Seg y *UperNet es - el mismo hecho que decide qué
adaptador lo corre, así que un modelo que
carreras y un modelo que declara es la misma lista. Emparejando en un modelo *id contestaría confiadamente
para cada modelo esta complexión nunca ha oído de, y el *wrongness  sólo superficie como la negativa
profunda en una petición.

**Vacío significa nada está sabido todavía**, el cual pasa cuatro maneras: los pesos nunca fueron *fetched, así que
nada ha leído un *config; el *config declarado ningún tipo de modelo;  declaró uno ninguna #motor instalada
sirve; o  es un *`http` conexión nadie ha pedido todavía - ver [Pidiendo un *endpoint qué él
*answers](#asking-an-endpoint-what-it-answers). Vacío no es una negativa - el servidor todavía juzga
cada petición en su propio.  Dice sólo que ninguna herramienta puede confiar en esta conexión.

**Está grabado cuándo los pesos llegar** - o, para un *`http` conexión, cuándo su *endpoint está
pedido - porque aquello es el primer momento   es *knowable sin lograr una red. Editando una
conexión para señalar en otro modelo o revisión, donde aquello es todavía dejado, lo aclara otra vez -
nada ha leído el nuevo un, y un *stale la respuesta lee exactamente como un fresco un: ve [Qué
modelo unos nombres de conexión está fijado una vez él está puesto
*up](#which-model-a-connection-names-is-fixed-once-it-is-set-up). Una conexión creada antes de este embarcado adquiere
su respuesta el primer tiempo algo lo lee, de limas ya en vuestro disco.

## Pidiendo un *endpoint qué  contesta

Las capacidades de una conexión local están leídas fuera de su descargados *config. Un *`http` conexión
tiene que ser **pedido**: sus carreras de modelo en otro lugar, y este *workspace nunca lo carga. El
*`test_endpoint` acción  el pidiendo - una petición a la conexión  *`endpoint_url` - y
graba qué volvió: qué el *endpoint declarado acaece la fila  *`offers`, *`capabilities`
y *`produces`, y *`provider_id` récords la #motor que pedido (*`http`, a no ser que la fila ya nombró otro).
Hasta entonces un *`http` la conexión declara nada - su fila en la página de Modelos lleva ninguna
placa de capacidad y respuestas sólo el **Todo** chip - y está rechazado con
*`INFERENCE_CONNECTION_NOT_SET_UP` nombrando *`test_endpoint`.

Pidiendo otra vez *re-pide y *overwrites. Señalando la conexión en un diferente *endpoint olvida la
respuesta anterior, en el mismo razonando un modelo movido olvida su familia: qué el viejo *endpoint
declarado dice nada sobre el nuevo un.

 Es también el *reachability prueba. Un *endpoint que no puede ser logrado, no contesta en tiempo,
contesta un estado exterior 2*xx, o las respuestas fuera del contrato es *`INFERENCE_ENDPOINT_UNAVAILABLE` -
un 502, porque la petición era bien y este programa es bien y el otro fin no contestó -
y el mensaje nombra el *endpoint y qué pasado. Nada está grabado entonces.

Encima HTTP  es *`POST /inference/connections/{id}/test-endpoint`, contestando *`200` con la
conexión. En una terminal, *`visionset inference test-endpoint NAME_OR_ID`. Sobre *MCP,
*`test_inference_connection`. Una conexión local está rechazada por todo tres con
*`INFERENCE_CONNECTION_NOT_TESTABLE`:  hay no *endpoint para pedir.

## Sirviendo un modelo encima HTTP: el *endpoint contrato

*`endpoint_url` Es **uno *URL**, y el *endpoint detrás  contesta dos peticiones. Nada está
anexado a él; #ninguno asuntos de cuchillada finales.

***`GET endpoint_url`** Describe el *endpoint:

```json
{ "model_ref": "acme/segmenter@3f2a9c…", "capability": "point_suggest" }
```

*`capability` Es uno de *`point_suggest`, *`text_detect` - exactamente uno. Un *endpoint que las respuestas más de
 una cuestionan declara **ofertas** en cambio, cada cual una tarea, el puntual  está pedido con y las
formas  contesta en:

```json
{
  "model_ref": "acme/detector@3f2a9c…",
  "offers": [
    { "task": "detect", "prompt": "text_detect", "produces": ["bbox"] },
    { "task": "segment", "prompt": "text_detect", "produces": ["mask"] }
  ]
}
```

**Cada oferta de uno *endpoint comparte uno puntual, hasta que los clientes leen ofertas.** Una conexión todavía
publica *`capabilities` y *`produces` junto a sus ofertas, y para uno apunta aquellos malo qué
siempre hicieron; servir un segundo puntual de un segundo *endpoint. Cada *`(task, prompt)` el par parece una vez,
y unos nombres de oferta sólo lo que una respuesta puede acaecer aquí:

| Ofertas | puntuales un *endpoint puede declarar |
| --- | --- |
| *`point_suggest` | *`detect` en *`bbox`, *`segment` en *`polygon` |
| *`text_detect` | *`detect` en *`bbox`, *`segment` en *`polygon` o *`mask`, *`obb` en *`obb` |

Un *endpoint puede enviar *`capability` junto a *`offers` para complexiones más viejas, mientras  es las ofertas '
puntual. Cualquier cosa más - una tarea desconocida, puntual o forma, *`depth`, un emparejamiento fuera de la mesa,
ofrece debajo dos apunta, un par duplicado, un *`capability` las ofertas contradicen - está rechazado como
*`INFERENCE_ENDPOINT_UNAVAILABLE` nombrando qué era mal, y nada está grabado. Un solo
*`capability` está leído como las ofertas siempre significó: un *`detect` oferta en *`bbox` y un *`segment`
oferta en *`polygon`, bajo aquel puntual. *`model_ref` Dice lo que el
*endpoint es aquí, y  está comprobado no-espacio y nada más -  es el *`model_ref` cada respuesta
de POSTE lleva abajo, no esto un, aquello estampa una anotación  *provenance cuándo una sugerencia está
aceptada.

***`POST endpoint_url`** Pronostica. El ente es un *JSON la petición y la respuesta es *JSON:

```json
{
  "prompt": { "kind": "points", "positive": [[412.0, 230.5]], "negative": [] },
  "minimum_confidence": 0.0,
  "targets": [ { "asset_id": "…", "media_type": "image/png", "content": "<base64 image bytes>" } ]
}
```

Un texto apunta es *`{ "kind": "text", "phrases": ["cat", "dog"] }`. La respuesta es
*`{ "answers": [ … ] }` con **exactamente uno contesta por objetivo, emparejado por *`asset_id`**:

- Para *`text_detect`, *`{ "asset_id", "model_ref", "regions": [ { "label", "confidence", "geometry" } ] }`,
  donde *`geometry` es la geometría propia de este proyecto *JSON - *`{"type": "bbox", "x", "y", "width", "height"}`
  para una caja, o *`{"type": "polygon", "points": [[x, y], …]}` para un esbozo; el construido-en *`http`
  la #motor declara ambos para *`text_detect`. Una región en otra forma está pasada por un *pre-etiquetar corrido
  y contado como *`incompatible_geometry`; un *endpoint aquello declaró **las ofertas** está aguantada a ellos, y
  una respuesta en una forma su *`text_detect` las ofertas no nombraron está rechazado como
  *`INFERENCE_ENDPOINT_UNAVAILABLE`;
- para *`point_suggest`, *`{ "asset_id", "model_ref", "segments": [ { "score", "mask" } ] }`, donde
  *`mask` es un ***base64 *PNG en la medida propia de la ventaja** y muy no-cero píxel es dentro de la máscara.

Una imagen nadie funda cualquier cosa en respuestas quietas, con un vacíos *`regions` o *`segments` - "fundar
nada" y "no fue mirado en" es hechos diferentes. Cualquier cosa fuera de esta forma - una respuesta desaparecida
o extra, una máscara de la medida incorrecta, un espacio *`model_ref` - está rechazado tan
*`INFERENCE_ENDPOINT_UNAVAILABLE` con la razón. Una clase puntual el *endpoint está declarado la capacidad
no toma está rechazado **antes de** cualquier petición está hecha, como *`UNSUPPORTED_PROMPT`.

***`minimum_confidence` Está aplicado en este lado también.** El *endpoint puede regresar cualquier cosa le gusta;
una región o el segmento bajo el umbral está caído de qué este *workspace récords, cualquier cosa
el *endpoint él el valor juzgado que informa.

**Un redirigir aquello deja *`http` o *`https` está rechazado**, nunca seguido - un esquema esta #motor
nunca prometida para abrir no es uno silenciosamente confiará en porque el *endpoint señalado en él.

**Un redirigir a otro origen está rechazado cuándo la petición lleva un *credential**: el portador nunca
es enviado a un esquema diferente, anfitrión o puerto. **Un redirigir a un anfitrión el
[anfitrión *policy](#which-hosts-an-endpoint-may-be) los residuos no es seguidos tampoco**, *credential o
no; ver el [amenaza *model](security.md).

**Ambas peticiones llevan *`Authorization: Bearer <value>`** cuándo la conexión nombra un
*`credential_env`, y no *`Authorization` encabezamiento en absoluto cuándo él  no - la sección próxima dice
donde el valor proviene.

## Autenticando a un *endpoint

Un *endpoint aquello quiere un *credential coge uno por ***indirection**: la conexión almacena el
**nombre de una variable de entorno**, nunca el secreto, y el proceso que habla al
*endpoint lee la variable de su entorno propio cada vez  hace. El valor está enviado como
portador *token y está escrito en ninguna parte - no al *workspace, no al cable, no a un registro.

Esto era una decisión  entre tres, y  vale saber qué no fue escogido. Una **columna sencilla**
pondría el secreto en *`visionset.db`, el cual es una lima  que viajes en cada copia de seguridad y copia del
 *workspace, y necesitaría un escribir-campo único, una exposición enmascarada y *redaction en cada
listado para mantener él de volver fuera. El ***OS el llavero** es una dependencia  este envase  no
*otherwise lleva, y es ausente exactamente dónde un *hosted *endpoint es más probablemente para ser hablado a
de - un envase, un *headless máquina, un CI corredor. El nombre de una variable cuesta nada, ronda-viajes
libremente porque no es un secreto, y obra la misma manera para el servidor, el proceso de trabajador
 desova para un *pre-etiquetar corrido, el CLI y el *MCP servidor, el cual todo leído el entorno  estuvieron
empezados en.

**Poniéndolo.** Exportación la variable donde *VisionSet carreras, antes de empezarlo:

```bash
export ACME_TOKEN=…            # the secret, in the shell that starts the server
visionset server               # keep it running; use another terminal for the next command
visionset inference create remote --type http --model acme/detector --revision v3 \
    --endpoint https://models.example/predict --credential-env ACME_TOKEN
```

En el navegador, el mismo campo es ***Credential variable** en la forma de una conexión de HTTP, y la
pista junto a él dice qué  es: el nombre de una variable, no el secreto. Encima *MCP  es
*`credential_env` en *`create_inference_connection` y *`update_inference_connection`. Debajo *Docker
 es un *`environment:` entrada en el servicio que carreras el servidor. Retomar el proceso después de
cambiar el valor de la variable;  está leído en tiempo de llamada, así que un valor nuevo está utilizado en la petición
próxima, pero un proceso nunca ve un variable exportado después de que  empezó.

**Qué está rechazado, y cuando.** El nombre está comprobado cuándo él está almacenado - letras, dígitos y
*underscores, no empezando con un dígito, el deletreando cada concha acepta - y un *`local`
la conexión no puede llevar uno en absoluto. Si la variable es **conjunto ** está comprobado cuándo  está a punto de
 ser necesitado: una conexión que nombra un variable el proceso no puede encontrar está rechazado **antes de cualquier
petición está hecha**, tan *`INFERENCE_ENDPOINT_UNAVAILABLE` nombrando la variable, de **Probar *endpoint**
y de cada predicción igualmente. El remedio es en el entorno, no en el *endpoint, y el
mensaje dice tan; una petición enviada sin el *credential habría sido rechazado por el otro fin
con un estado que nombra nada.

**Un *credential dentro del *URL está rechazado.** *`https://user:secret@host/` Es el forma este
*indirection existe para reemplazar, tan *`create` y *`update` residuos un *`endpoint_url` con un usuario o
contraseña en él, tan *`INFERENCE_CONNECTION_INVALID` señalando a *`credential_env`. La negativa nunca
cita el *URL. El mismo escribir-control de tiempo rechaza un *endpoint aquello no es un *`http` o *`https` *URL
con un anfitrión - *`file://`, *`javascript:` y el texto libre incluido - así que tal *URL es ya no almacenado y
descubrió sólo cuándo el *endpoint está probado. Una fila almacenada antes de estos controles cargas quietas y todavía
puede ser editado. Pidiéndolo o pronosticando con  está rechazado, como *`INFERENCE_ENDPOINT_UNAVAILABLE`,
nombrando la conexión y no el *URL.

Un secreto pertenece en *`credential_env`, **no en el *URL  serie de consulta** tampoco. Una serie de consulta está
aceptada, porque muchos normales *endpoints lleva *harmless parámetros allí. Aun así, cada mensaje
sobre un *endpoint huellas sólo su anfitriones y puerto, nunca su ruta o consulta.

**Un error que cita el *endpoint nunca cita el *credential.** Cuándo un *endpoint residuos una
petición, su respuesta está citada en la frase de fallo almacenada, cortado a 200 caracteres. Un *endpoint
aquello resuena el portador *token lo rechazado pondría el secreto en una frase que está almacenado y
asomado, así que el valor exacto está reemplazado con *`[redacted]` antes del corte. La garantía es sustitucióndevalor
exacto  del *token envió; un *endpoint que regresos una copia transformada de no es cubierto.
*`tests/security/test_inference_credentials_never_logged.py` Registros de controles, *stdout, *stderr y texto
de error en llamadas exitosas, encima falló unos y en una carrera rechazada.

**Aclarándolo.** En un editar, *`null` hojas el campo sólo como él  cada otro; la **serie
vacía** lo aclara, así que un *endpoint que las parones que quieren un *credential puede ser dicho tan. Un *emptied
el campo en la forma envía exactamente aquello.

**Qué variables pueden ser nombradas.** Algunos nombres están reservados, rechazados cuándo  están almacenados y otra vez
antes de que  están leídos, tan *`INFERENCE_CONNECTION_INVALID` y *`INFERENCE_ENDPOINT_UNAVAILABLE`
respectivamente, comparados sin considerar a caso:

- Encuadres de proceso que nunca es un *credential: *`PATH`, *`HOME`, *`USER`, *`USERNAME`, *`LOGNAME`,
  *`SHELL`, *`PWD`, *`OLDPWD`, *`LANG`, *`LANGUAGE`, *`LC_ALL`, *`TERM`, *`TMPDIR`, *`TMP`, *`TEMP`,
  *`HOSTNAME`, *`DISPLAY`, *`SSH_AUTH_SOCK`, *`SSH_AGENT_PID`, *`XDG_RUNTIME_DIR`, *`LD_PRELOAD`,
  *`LD_LIBRARY_PATH`, *`PYTHONPATH` y *`VIRTUAL_ENV` (*`NON_CREDENTIAL_ENV_NAMES`);
- cada nombre que empieza *`VISIONSET_`, *`MLFLOW_` o *`AWS_` - *VisionSet  encuadres propios, el servidor
  de seguir  *credentials y la cuenta de nube es (*`NON_CREDENTIAL_ENV_PREFIXES`, ambos en
  *`src/visionset/kernel/domain/inference.py`).

**Cualquiera otro variable en el proceso todavía puede ser nombrado**, y su valor está enviado al *endpoint
como portador: *`HF_TOKEN` es intencionadamente no reservado, porque un *Hugging Cara *endpoint lo quiere,
e igual es cierto de cada otro secreto el proceso pasa para aguantar. Una visita quiénes pueden crear una
conexión por tanto puede entregar tal valor a un *`https` anfitrión de su escogiendo. **En un servidor
otros pueden lograr, puestos *`VISIONSET_INFERENCE_CREDENTIAL_ENVS`** (abajo): cuándo  está puesto, **sólo**
los nombres  lista está aceptado.

## Qué anfitriones un *endpoint puede ser

El *endpoint es el coloca *VisionSet envía una petición a una alocución una visita escogió, y el
*credential va con él, así que el anfitrión está comprobado **cuándo el *endpoint o el *credential la variable está
almacenada, y otra vez antes de cada petición**. El *default es local-primer y necesita no *setup:

- **Dejó:** *loopback (*`127.0.0.0/8`, *`::1`, *`localhost`), las gamas privadas (*`10.0.0.0/8`,
  *`172.16.0.0/12`, *`192.168.0.0/16`, *`fc00::/7`) y cualquier *DNS nombre - un modelo en esta máquina o en
  el *LAN es el caso normal.
- **Rechazó:** *unspecified alocuciones (*`0.0.0.0/8`, *`::`), el cual Linux conecta a esta máquina;
  enlace-local unos (*`169.254.0.0/16`, *`fe80::/10`), donde la mayoría de nubes' *metadata respuesta de servicios;
  y la nubebiensabida *metadata alocuciones fuera de aquellas gamas, *AWS  *`fd00:ec2::254` y
  *Alibaba Nube  *`100.100.100.200`. Un *metadata servicio en cualquier otra alocución no es sabida a
  esta regla. Cada numérico deletreando el sistema *resolver acepta está leído como la alocución
   nombra: un *IPv4 alocución *embedded en *IPv6 (*`::ffff:169.254.169.254`, *`::169.254.169.254`, *NAT64
  *`64:ff9b::a9fe:a9fe`, 6*to4 *`2002:a9fe:a9fe::`), el decimal, formas hexadecimales y octales
  (*`2852039166`, *`0xA9FEA9FE`, *`0251.0376.0251.0376`) y un punto final. Sólo el *IPv4-*mapped
  cuentas de forma como *loopback para la regla abajo; *`::127.0.0.1`  no.
- **Rechazado en cualquier forma:** un anfitrión aquello es por ciento-codificado o lleva un *IPv6 zona *id, y uno
  aquello es tampoco una alocución de IP ni un *ASCII nombre de letras, dígitos, guiones, *underscores y
  puntos. El cliente de HTTP descodifica tal anfitrión antes de conectar, así que la póliza juzgaría uno anfitrión
  y lograr otro. Un nombre internacional está escrito en su *`xn--` forma.
- **Rechazado cuándo un *credential está puesto:** un sencillo *`http://` *URL a cualquier anfitrión otro que *loopback,
  porque el portador cruzaría la red en el claro. *`https://` Es aceptó *anywhere la
  regla encima no rechaza.

**Antes de una petición, el nombre está resuelto también.** Un *DNS nombre que resuelve a una alocución la regla
por encima de residuos está rechazada como *`INFERENCE_ENDPOINT_UNAVAILABLE`, así que un nombre señalado en un *metadata
el servicio está cogido así como el literal. Sólo un nombre sencillo logra este paso - cada otra forma
estuvo rechazada encima - así que un nombre que no resuelve no es una negativa: la conexión que sigue
falla en su propio, nombrando el anfitrión. La respuesta está comprobada y la petición entonces resuelve otra vez, así que
un *resolver que respuestas de manera diferente un momento más tarde (*DNS *rebinding) está angostado, no cerrado.

**Cada redirigir está juzgado la misma manera**, antes de que  está seguido, y ***proxies del
entorno está ignorado**: *`HTTP_PROXY`, *`HTTPS_PROXY` y *`ALL_PROXY` no aplica a una
inferencia *endpoint, así que el anfitrión la póliza juzgó es el anfitrión aquello está contactado.

**Una fila rechazada se queda editable.** Una conexión almacenada antes de esta regla, o mientras un operador
dejó su anfitrión, cargas quietas, todavía puede ser rebautizado, y está rechazado - nombrando la conexión, no
el *URL - cuándo  está pedido o pronostica. Un editar aquello mueve su *endpoint o su *credential la variable
está aguantada a la regla.

| Variable | *Default | Efecto |
| --- | --- | --- |
| *`VISIONSET_INFERENCE_ALLOWED_HOSTS` | *unset | Coma-separado *hostnames o IP dirige aquello es eximir de ambas reglas anfitrionas - un *endpoint que realmente es enlace-local, o un *LAN *endpoint hablado a con un *credential sobre *`http`. Emparejado exactamente y sin considerar a caso; un *IPv6 la alocución puede ser *bracketed, y cualquier ortografía de una alocución listada lo empareja. Ningún *wildcards, puertos, esquemas o rutas: una entrada que no es un *bare el anfitrión rechaza cada *`http` la conexión es escribe y peticiones, nombrando la entrada, más que ser ignoró. |
| *`VISIONSET_INFERENCE_CREDENTIAL_ENVS` | *unset | Coma-nombres variables separados. Cuándo puesto, una conexión puede nombrar sólo estos como su *`credential_env`; una entrada que no es un nombre variable, o un valor que nombra ninguno (como *`,`), está rechazado la misma manera. *Unset O espacio, cualquier nombre que no es reservado está aceptado. |

Ambos están leídos del entorno del proceso que hace la obra, cada vez  está necesitado - el
servidor, el trabajador un *pre-huevas de carrera de la #sello, el CLI y el *MCP servidor - tan puesto les dónde
*VisionSet inicios, como con el *credential él.

## Sugiriendo una forma de un clic

Una conexión cuyos sitios de *respuestas del modelo* más que *palabras* - un declarando *`point_suggest` -
puede proponer una forma para cualquier sienta bajo un punto. Uno llama, una ventaja, uno puesto de puntos:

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

**Los puntos son en los píxeles propios de la ventaja**, el mismo marco cada geometría en unos usos de proyecto.
*`positive` Dice *esto*; *`negative` dice *no que*, el cual es cómo un encima-primera respuesta ansiosa coge
*carved atrás sin empezar encima. El refino significa enviar el acumulado señala otra vez, no un
*diff - la llamada mantiene no estatal sobre vuestro gesto, así que los mismos puntos siempre contestan la misma manera.

**Cada punto tiene que ser en la ventaja**, positivo y negativo igualmente: *`x` en *`[0, width]` y *`y`
en *`[0, height]`, ambos acaba incluidos. Uno señala residuos exteriores la petición entera con 422
*`PROMPT_POINT_OUT_OF_BOUNDS`, nombrando la coordenada  enviaste y la medida de la ventaja. Nada es
*clamped y nada está caído, porque ambos contestarían una cuestión no pediste - un
*segmenter entregado una coordenada del cuadro todavía regresa una máscara, con una confianza adosó,
y que la confianza es aproximadamente en ninguna parte.

***`allowed_geometries` Es acotado por vuestro *schema, y escogido dentro lo.** La respuesta vuelve
en uno de las clases  nombraste o en absoluto: nombre *`polygon` y  coges el esbozo ; nombre sólo
*`bbox` y  coges que el alcance del esbozo; nombre un amable que controles ninguna forma y *`regions` es vacío.
Cada clase  envías tiene que ser uno una clase de vuestro *schema admite — contestar en un amable vuestro *schema
rechazaría te entregaría una sugerencia que no puede ser aceptado. El servidor comprueba esto contra
el proyecto  *schema (la versión activa y la versión clavada por cualquier lote que aguanta la ventaja),
no en contra lo que las reclamaciones de petición: un amable ninguna clase admite está rechazado con 422
*`GEOMETRY_NOT_PRODUCED`, y un proyecto sin *schema es 404 *`SCHEMA_NOT_FOUND`.

**Cuál de ellos para enviar es el vuestro para decidir, e  importa**, porque esta ruta prefiere el
polígono siempre que ambos están nombrados. Una clase que acepta una caja *y* un polígono, pidió ambos, siempre
vuelve como polígono. Si vuestro usuario está aguantando una herramienta de caja, envía *`["bbox"]` sólo — enviando ambos
pasado de respuestas la herramienta  están aguantando, con nada en su pantalla para decir tan. El *annotator
el cliente propio hace exactamente esto (*`suggestGeometriesFor`, angostado a través de la misma resolución la
#tira de herramienta lee).

**Un vacío *`regions` es una respuesta exitosa con nada para proponer** - un clic en fondo
vacío, un modelo menos seguro que  pediste, o una forma demasiado delgado de ser un polígono. *`model_ref` Es todavía allí, porque  es lo que  una sugerencia aceptada tiene que
llevar, y así que es *`parameters`, porque una visita que ajustó su manera a una respuesta vacía necesita
los controles para ajustar su manera recula fuera.

*`confidence` Es uno numera para la respuesta entera más que uno por forma. El modelo puntuado uno
enmascara; las piezas cortadas fuera de  es que la reclamación misma vista en partes, y un número separado para cada cual
sería precisión nadie expresó.

## Qué pasa a la máscara, y el cosa  puedes mover

Un *segmenter respuestas con una verja de *booleans. Girando que a un polígono o una caja es una cadena
fija, y la totalidad de él pasa aquí más que dentro de cualquier corrió el modelo - así que un segundo
*segmenter hereda él en vez de *reimplementing lo, y ninguno de estos encuadres nunca logra el
modelo.

1. **Qué piezas** de la máscara acaecen formas.
2. **Cerrando los vacíos** en ellos aquello es más estrecho que un lograr.
3. **Localizando** la frontera de qué queda a lo largo de los píxeles' bordes, y suavizándolo una vez.
4. **Simplificando** que frontera hasta dentro una tolerancia  escoges.

La rama de geometría pasa después del segundo paso: una clase de polígono toma pasos 3 y 4 en la
pieza  señalaste en, una clase de caja toma un alcance sobre cada pieza que sobrevivió. Una caja
por tanto no mueve cuándo *`tolerance` hace.

| Poniendo | Qué  mueve | Aplica a |
| --- | --- | --- |
| *`tolerance` | una distancia en los píxeles de la ventaja; cada punto de las mentiras de esbozo localizadas dentro él del polígono | de polígono |

 Es opcional y *defaults a *`1.0`.  Está rechazado fuera de *`0.25` a *`16`, nunca *clamped: un
*clamped el valor informaría una tolerancia el servidor no aplicó.

**Dos encuadres utilizaron para ser aquí y no es** (#557). Qué ancho un vacío coge cerrado y cuántas
piezas acaecen las formas son todavía decididas, en fijos *defaults nadie pide. Como controles ellos
 nada en absoluto a la máscara limpia sola normal - cada #puesto dio una forma
idéntica - tan  leyeron como #el @knob alambraron a nada, y sólo podría ser cogido mal en el inusual
un. Su valor es en el *default más que en la elección.  Vuelven tan encuadres si
una necesidad real para la elección parece.

**La tolerancia es una distancia , y aquello es la promesa entera .** Cada punto de las mentiras
de esbozo localizadas dentro de *`tolerance` píxeles del polígono  vuelves, así que el número significa la misma
 cosa en una cosa ocho píxeles a través de y una cosa ochocientos a través de, y  sabes qué
 cogerás antes de que  lo mueves. Un píxel sigue la máscara estrechamente en cualquier objeto; dieciséis
da una forma áspera a *nudge a sitio. En el editor, *`[` lo pliega y *`]` mitades él, y
el *slider carreras en una pista de plegar entre los dos fines.

**El esbozo es la máscara   borde, suavizó.** Las carreras de rastro a lo largo de la frontera entre encendido
y *unlit píxeles — así que un píxel solo es su plaza de unidad  más que un punto — y uno pasan de
acorrala cortar sobre aquellos bordes de unidad gira la escalera una verja de píxel impone a una línea
lisa mientras moviendo ninguna esquina real por más de medio un píxel. Aquello red suavizada, redujo una vez en
un píxel de barrio, es el *`contour` cada respuesta lleva.

***Specks Está caído primero, y un clic nunca acaece un *cleanup trabajo.** Una máscara *routinely lleva
más de uno pieza separada - una #trozo de *antialiasing a lo largo de un borde, un reflejo, un parche del
 mismo color en otro lugar - y cualquier cosa bajo un vigésimo de la pieza más grande es *discarded
antes de que cualquier cosa más carices en la máscara.

**Un polígono es la pieza   señalaste en, no el más grande uno en el marco.** Cuál de los
supervivientes  significaste es una cuestión sólo los puntos pueden contestar, así que la elección está hecha del
puntual: un punto dentro de una pieza elige que pieza; varios puntos dentro de varias piezas eligen el
más grandes de *aquellos*, porque dos *positives describir uno objeta más que proponer dos, y dos
piezas de exactamente la misma respuesta de medida con el cuya carrera más temprana viene primero; y un
interior de punto ninguno de ellos elige la pieza más cercana a él, desde una máscara necesita no cubrir el píxel
exacto tú *clicked. Los puntos negativos nunca seleccionan -  dicen lo que la forma no es, y una pieza está
escogida antes de su forma está sabida.

Eligiendo *whichever la pieza pasó para poseer el *topmost-*leftmost el píxel encendido sería una regla diferente
y un peor un: aquello es un hecho  aproximadamente dónde el *speckle cayó, no aproximadamente qué  pediste.

**Una caja es una caja  sobre cada pieza superviviente.** Un punto apunta significa *este objeto*, y una máscara
que llega en varias piezas es casi siempre uno objeta visto alrededor de una oclusión - un *railing
a través de un animal, un poste delante de un coche. Ambas alternativas son mal en exactamente que caso:
la pieza más grande sólo corta el objeto fuera en la oclusión, y una caja por pieza anota una
cosa dos veces.

***`parameters` Dice qué encuadres aplican aquí**, para la clase de forma vuestro *`allowed_geometries`
producirá. Una caja No tiene ningún esbozo, así que la tolerancia tiene nada para hacer a un y la lista vuelve
**vacía** - cuál es cómo un cliente está dicho para ofrecer ningún ajustamiento en absoluto. Un cliente *renders lo que
estas listas y obra ninguno de él fuera para él.

**Cerrando los vacíos no está llenando agujeros cerrados**, y la distinción vale declarar porque la
lectura obvia es el otro un. La frontera que localiza paseos la* red exterior de *una forma y un polígono es
una red  sin interior, así que un agujero cerrado es invisible al que llena respuesta un 8*x8 agujero
en un 20*x20 la plaza mueve la máscara y deja el byte de esbozo localizado-idéntico. Qué el cercano
logra es las muescas y bahías un *segmenter mordiscos fuera de un borde, los cuales son exactamente lo que
marcas un esbozo *ragged. Su lograr crece con la pieza y parones en unos cuantos píxeles: pasado que, un
vacío es una característica  de la forma más que un artefacto de localizarlo.

***`contour` Es el esbozo la forma estuvo reducida de**, en los píxeles propios de la ventaja, y  es
allí así que un cliente puede *re-correr la tolerancia sin pedir otra vez.  Es igual señala el servidor
redujo, el cual importa:
la simplificación no es *nested, así que un cliente que empieza de cualquier cosa más no podría ser aguantada a la respuesta del
servidor. Una caja lleva ninguno, porque  es un alcance  más que algo reducido de
cualquier cosa.

***`regions` Es una lista que controles como máximo una forma.** Un clic pide aproximadamente un objeto, y
ambas respuesta de geometrías con uno; una máscara en varias piezas no es partidas a varias propuestas.
Varios objetos independientes están pedidos intencionadamente, en palabras - ver
[Detectando cada caso de un *class](#detecting-every-instance-of-a-class).

### Nada está escrito, y el primer clic es el lento un

Pidiendo no está anotando. La respuesta es una propuesta : girando él a una anotación es una anotación
normal escribe aquello lleva *`provenance: model`, esta respuesta  *`model_ref` y su
*`confidence`. *Discarding  Cuesta nada, porque nada estuvo grabado.

Un *segmenter lee la imagen entera una vez y entonces contesta cualquier número de clics de aquella lectura, así que
el **primero** pedir unas pagas de ventaja para el codificar y los después de que él  no. Aquel *cached
la lectura es la cosa única  las hojas de llamada detrás - una optimización, no un récord.  Vive en el
proceso de servidor, es acotado, y un retomar costes tú nada pero la latencia del primer
clic próximo.

### Cuándo  rechaza

La conexión está resuelta antes de la ventaja, intencionadamente: si  eres parte -manera a través de poner una
conexión arriba,  tendrías que oír sobre la conexión más que sobre una ventaja que nunca fue el
problema. Una conexión cuyos pesos no son aquí todavía es *`INFERENCE_CONNECTION_NOT_SET_UP` y
nombra *`download` como el remedio - un *`http` conexión nadie ha pedido todavía coge el mismo código,
nombrando *`test-endpoint`; uno cuyas palabras de respuestas del modelo más que sitios es *`UNSUPPORTED_PROMPT`.
Un *`http` conexión cuyo *endpoint no contesta el contrato - *unreachable, despacio, o un ente
exterior él - es *`INFERENCE_ENDPOINT_UNAVAILABLE`, un 502.

Aquel último un es todavía la ley y es todavía aplicado en cada llamada.  Es sencillamente ya no cómo una
persona descubre: un cliente con *`capabilities` a mano puede declinar para pedir, el cual es por qué el
editor ahora dice tan una vez en la #panel en vez de recoger una negativa por clic.

## Detectando cada caso de una clase

Una conexión cuyas palabras de *respuestas del modelo* - un declarando *`text_detect` - puede proponer cada
caso de una clase encima una imagen.  Es la manera deliberada de pedir  muchos objeta inmediatamente,
junto a la sugerencia de punto que pide aproximadamente uno:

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
  "limit": 100
}
```

**Una clase, una frase.** El modelo está pedido *`phrase`, el cual *defaults al nombre propio de la clase -
la frase un [*pre-etiquetar *run](batches.md#pre-labeling) pide que clase debajo. *`minimum_confidence` *defaults
Al *pre-etiquetar *default, *`0.35`, porque ambos leído el mismo marcador de detector. Una conexión cuyo
modelo sólo clasifica, como *SigLIP 2, encuentra ningún caso y está rechazado con *`UNSUPPORTED_TASK`.

**Un candidato es una región  la clase puede aguantar.** Su #sello tiene que nombrar la frase pidió,
caso-*insensitively; su forma tiene que ser una  de *`allowed_geometries` que el modelo declara;  tiene que
*overlap la ventaja; y  tiene que puntuar al menos *`minimum_confidence`. Cada otra región está caída
y contado en *`discarded` por razón - nunca *relabeled, y nunca *redrawn en una forma no fue contestado
 en. Un modelo que cajas de sorteos contesta cajas, cualquier cosa más la clase admite; una petición
donde ninguno de *`allowed_geometries` es una forma los sorteos de modelo está rechazado con
*`GEOMETRY_NOT_PRODUCED` más que contestados vacíos. Así que es un *`label_class` el *schema no declara
, y un *`allowed_geometries` nombrando una forma que la clase no admite.

**Cada candidato lleva su marcador propio.** *`confidence` Es el número propio del modelo para aquel
candidato, y un candidato aceptado está escrito con él. Una detección no es reducida de un
esbozo, así que un candidato tiene no *`contour` y  hay ninguna tolerancia para aplicar a él.

**Orden y límite.** Los candidatos vienen confianza más alta primero, entonces por el superior y entonces el dejado de
su geometría. Como máximo *`limit` - 100 - vuelto; el pasado menos seguro  está contado como
*`over_limit`. *`id` Es la #puesto del candidato en aquel orden, *`c0` primero, y significa nada fuera de
esta respuesta. Un vacío *`candidates` es una respuesta exitosa.

***Overlapping Los candidatos no son fusionados.** *Overlap Sólo no hace dos respuestas un objeto,
y el modelo ya aplicó su supresión propia; *SDK
[*fusion](architecture/backend/inference.md#candidate-fusion) no es correr aquí.

**Nada está escrito.** Como con una sugerencia, aceptando un candidato es una anotación normal  escribe
llevar *`provenance: model`, *`model_ref` y que candidato  *`confidence`. Ningún trabajo, ningún movimiento
de progreso, ningún *pre-etiquetar estatal: el lote *pre-la #sello escribe la ruta no es lograda.

** Corre en el servidor.** La conexión está comprobada la manera  un *pre-etiquetar lanzador lo comprueba:
 tiene que ser puesto arriba (*`INFERENCE_CONNECTION_NOT_SET_UP`), declara *`text_detect`
(*`UNSUPPORTED_PROMPT` *otherwise), y, para un modelo local, pase el *runtime evaluación
(uno del *runtime negativas encima). Un proyecto desconocido, la ventaja o la conexión es 404, un punto-ventaja de nube
es *`UNSUPPORTED_MEDIA`, y un *`http` *endpoint fuera del contrato es
*`INFERENCE_ENDPOINT_UNAVAILABLE`. Ningún navegador-detector de lado existe, y una petición hecha en el objetivo Local del
editor nunca es enviado aquí en su sitio.

La ruta no es ofrecida como un *MCP herramienta, para la razón el sugerir la ruta no es:  es el
editor   preestreno, y unas #sello de agente a través de *pre-marcaje y las herramientas de anotación.

## Perfilando lo que un detector encuentra

Un texto-cajas de sorteos de detector apuntadas; un *segmenter perfila qué es dentro de una caja. Pedido junto,
 giran un *schema  nombres de clase a un polígono por objetar encontrado. Pone arriba dos conexiones - un
detector como *Grounding DINO o *OWLv2 (*`detect` de *`text_detect`, en *`bbox`) y un
*segmenter como SAM 2.1 (*`segment` de *`box_suggest`, en *`polygon`) - y nombrar el segundo
junto al primer en una propuesta:

```http
POST /jobs/{job_id}/assets/{asset_id}/proposals
{ "connection_id": "<detector>", "segmenter_connection_id": "<segmenter>" }
```

En la línea de orden  es *`inference propose JOB ASSET DETECTOR --segmenter SEGMENTER`, y sobre
*MCP *`propose_annotations` con *`segmenter`. Una conexión  *`offers` decir qué función  puede tocar, así que unas ofertas de cliente
sólo los pares que puede correr.

**Una propuesta por detección, en el orden del detector.** El clavado *schema es el detector
puntual y cada caja es *mapped a una clase exactamente como el detector solo es es; una caja sin
clase pedida está contada en *`regions_discarded`, uno del cuadro en *`regions_out_of_bounds`, y
una caja en parte del cuadro está cortado al cuadro antes de que  está enviado. Las cajas están enviadas al
*segmenter juntos, como uno boxea puntual en los píxeles nativos de la ventaja, y cada máscara  contesta
acaece un polígono a través de [la máscara *pipeline](#what-happens-to-the-mask-and-the-one-thing-you-can-move);
una máscara en varias piezas cede un polígono, como el clic es hace. Una detección el *segmenter dio no
esbozo utilizable para - una máscara que es vacío, la medida incorrecta, o bajo su piso - está caído y
contado en *`instances_unsegmented`. Cuándo el detector encuentra nada el *segmenter no es pedido.
Como máximo 100 detecciones están enviadas al *segmenter, porque el proveedor aguanta una máscarademarco lleno
para cada: el más seguro está mantenido (los lazos mantienen el orden del detector), y el resto está contado
en *`instances_unsegmented`. Detecciones con la misma clase, la confianza y el esbozo están plegados
a una propuesta, como el modelo solo es es, y no es contado.

**Dos números, nunca uno.** *`confidence` Es el marcador del detector: la reclamación que la cosa es de
aquella clase, y lo que una #sello aceptada lleva. *`mask_confidence` Es el *segmenter  marcador propio
para el esbozo, asomado junto a él, nunca combinado con él.

**Ambas fases están grabadas.** La propuesta  *`origin` nombres el *segmenter, cuyo esbozo es la
#sello , y su *`components` lista el detector entonces el *segmenter, cada cual con su conexión,
modelo, revisión, clase puntual, #motor y piso; *`origin.class_minimum_confidence` aguanta cualquier
[por-clase *floors](batches.md#confidence-floors-by-class), los cuales reemplazan el detector es, como en una
tubería de pose. Aceptando tiendas las fases en cada #sello como
[un *composite *record](annotations.md#provenance-is-the-models-own-rule-not-the-services). Cada propuesta está aceptada en su propio, a través de la misma
aceptación como cualquier otro, y un cambio a *el modelo de cualquier* conexión, revisión o #motor, o el
traslado de cualquier, hace las propuestas excepcionales *`PROPOSAL_STALE`. El editor mantiene las fases con cada
#sello aceptada, así que una #sello un deshacer trae atrás está escrito otra vez con ambos, comprobado contra las
conexiones la misma manera.

**Qué está rechazado, antes de cualesquier cargas de modelo.** La misma conexión nombró dos veces es
*`PIPELINE_CONNECTION_REUSED`. Un detector sin un texto-oferta de caja apuntada, o un *segmenter
sin una oferta de caja, es *`UNSUPPORTED_PROMPT` o *`UNSUPPORTED_TASK`. La tubería escribe polígonos
sólo: pidiendo él para *`bbox`, el cual es el detector   respuesta propia, es *`GEOMETRY_NOT_PRODUCED` más que
 un tranquilo *downgrade, y un *schema sin clase de polígono es *`SCHEMA_HAS_NO_DETECTABLE_CLASS`.
*`task` Puede ser *`segment` u omitido, *`prompt` *`text_detect` u omitido, y *`label_policy`
*`multi_label`. Un *segmenter que respuestas fuera del paso con sus cajas es
*`SEGMENTER_ANSWER_MISALIGNED`, y nada está propuesto.

**Límites.** Esto es segmentación de caso  de qué el detector encuentra: ningún semántico o *panoptic
la salida está alegada, y el *segmenter no puede recuperar un objeto el detector perdió. Un *pre-etiquetar
corrido todavía pide un modelo; la tubería es una propuesta , una ventaja a la vez. La caja apunta está
ofrecido para el SAM (*SlimSAM) y SAM 2 familias; SAM 3 y *`http` *segmenters toma puntos sólo.

## Siguiendo a través de una secuencia

Un detector contesta un cuadro a la vez. Siguiendo enlaces sus respuestas a través de los marcos de un
vídeo o imagen-fuente de secuencia a [*tracks](annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks),
y les propone para una persona para aceptar. Un modo de seguir es un *workflow sobre las ofertas de un modelo,
nunca una oferta él, así que ninguna conexión  *`offers` cambio y un modelo listado para *`detect` no es
así alegado para seguir.

| Modo | Lo que Estado | de carreras |
| --- | --- | --- |
| *`detection_association` | La conexión  *`detect` oferta que respuestas en *`bbox`, pidió una vez por ventaja distinta en la gama, entonces una asociación determinista que los enlaces boxea marco para enmarcar | Apoyado, para cualquier conexión con aquella oferta, incluyendo el admitido D-FINO, *RF-*DETR, *Grounding DINO y puntos de asistencia de BÚHO |
| *`mask_propagation` | Una máscara apuntada llevó adelante por la memoria propia de un modelo de vídeo | Rechazado con *`TRACKING_MODE_UNSUPPORTED`; ve [el *blocker](architecture/backend/inference.md#video) |

```http
POST /jobs/{job_id}/track-proposals
{ "connection_id": "<detector>", "source_id": "<video>", "start": 0, "end": 119,
  "association": { "iou_threshold": 0.5, "max_gap": 2, "minimum_track_length": 1 } }
```

La respuesta es *`202` y una carrera de fondo: urna *`GET /background-jobs/{id}` (su *`processed` y
*`total` ocurrencias de cuenta), anula él con *`POST /background-jobs/{id}/cancel`, y leer el
propuso pistas de *`GET /jobs/{job_id}/track-proposals/{run_id}` una vez lo ha tenido éxito. Acepta
los una persona mantiene con *`POST /jobs/{job_id}/track-proposals/accept`, enviando cada pista y
el *`origin` recula sin cambios. En la orden tacha la misma carrera es *`track propose` (*inline) y
*`track accept-proposals`; sobre *MCP, *`propose_tracks` (*inline, pero grabado como la misma fila:
*`get_track_proposals` lee su *`run_id` otra vez) y *`accept_track_proposals`. En el navegador
la misma carrera es *Pista  con un detector* en el *annotator  #panel de Pistas: una línea de progreso, un
anular, y una reseña que sorteos cada propuesta como *dashed fantasma en la secuencia *timeline y envía
nada hasta que *Acepta seleccionado*; propagación de máscara está asomada allí y *withheld. Ve [las Pistas
*region](ui/annotator.md).

**La gama.** *`start` Y *`end` es coloca los controles de fuente, como máximo 300 ocurrencias aparte.
Los marcos están tomados en #puesto ascendente, el orden propio de la fuente. Una #puesto la fuente no aguanta
 es un vacío. Un punto-secuencia de nube está rechazada con *`UNSUPPORTED_MEDIA`, cualquier fuente que no es
una secuencia con *`SOURCE_NOT_SEQUENCE`, y un fin que no es una #puesto aguantada, o una gama que es
demasiado mucho tiempo, con *`INVALID_SEQUENCE_RANGE`.

**Ocurrencias, no bytes.** Dos #puesto que descodificados a los bytes idénticos son una ventaja . El
detector está pedido sobre aquella ventaja una vez, pero cada #puesto es su marco propio : una pista a través de ambos
coge dos cajas con dos *ids, y aceptando  escribe una anotación por ocurrencia.

**Asociación.** Dentro de un marco, las cajas están tomadas en un orden fijo: clase, entonces descendiendo
confianza, entonces la caja. Una pista está continuada por una caja de su clase cuyo *overlap (*IoU) con
su última caja es al menos *`iou_threshold`, si no más de *`max_gap` mentira de #puesto entre ellos.
Los pares están tomados *greedily por descender *overlap, entonces la pista más vieja, entonces que orden fijo. Una
caja dejó sobre inicios una pista nueva. Pistas con menos que *`minimum_track_length` los marcos están
caídos y contados en *`detections_unlinked`. Nada es *interpolated: un marco donde el detector
encontrado nada se queda un vacío, y una pista nunca observa una caja el detector no contestó. La misma
gama, revisión de conexión y los parámetros siempre proponen las mismas pistas con el mismo *ids.
Una caja  *id no depende en la gama o los parámetros, así que la misma detección propuesta por dos
carreras es una caja : una vez  está aceptado en uno sigue, aceptándolo otra vez en otro es
*`ANNOTATION_ALREADY_OBSERVED`. Como máximo 100 cajas por marco, la mayoría de seguro, está enlazado.
Cajas duplicadas las respuestas de detector para una objetan no es suprimido, así que  pueden acaecer un
segundo, *overlapping pista.

**La obra revisada para la carrera.**  Cubre ocurrencias de *`start` hasta el primero uno cuya
ventaja el trabajo no aguanta en *`unannotated`, o aquello lleva cualquier #sello: obra alguien , un marco una persona resolvió, o un
modelo  *unjudged *`pre_labeled` #sello. *`stopped_at` Y *`stopped_progress` nombre que marco. La
frontera está comprobada en el inicio de la carrera y otra vez en aceptación, el cual sólo añade #sello y nunca
reemplaza o elimina uno. Una aceptación está rechazada globalmente con *`ASSET_NOT_WRITABLE` cuándo un
marco estuvo resuelto después de la carrera, con *`ASSET_NOT_JUDGED` cuándo un marco era *pre-*labeled después de la
carrera, y con *`PROPOSAL_STALE` cuándo un marco que obtendría una caja ahora lleva una #sello ninguna pista
aceptada de la misma detectora escribió, como una caja una persona dibujó después de la carrera. Una segunda pista
de la misma carrera es todavía aceptado sobre marcos el primer un *labeled.

**Nada está escrito antes de que aceptación.** Las vidas de respuesta de la carrera sólo en su fila de trabajo de fondo.
Una carrera anulada, una carrera fallada o un accidente deja cada marco como  era. Una aceptación es una
transacción : cada caja está almacenada como #sello de modelo con el modelo exacto del detector, revisión,
#motor y clase puntuales, sus tierras de marco *`annotated`, y la pista y sus observaciones están
escritas con él. Aceptando la misma pista otra vez escribe nada (*`already_accepted`). Un cambio al
 lote está clavado *schema, el modelo de la conexión, revisión o #motor, una ocurrencia o el contenido de
una ventaja hace las propuestas *`PROPOSAL_STALE`. Una pista editada es *`PROPOSAL_MISMATCH`. Aceptó
las pistas son pistas normales : ruptura, fusiona, cambios de clase y *unobserving aplicar tan antes.

**Qué los récords de origen.** El *`origin` nombra el trabajo, la gama, el clavado *schema versión,
la conexión, su modelo, revisión, *`model_ref` y #motor, la clase puntual, el modo, la
regla de asociación (*`greedy_iou_v1`), los parámetros de asociación y el piso de confianza. Cada *id
está derivado de todo de ellos. La #sello almacenada lleva elrécordde modelo solo del detector. La
estancia de parámetros de la asociación en el origen y en la fila de la carrera, porque una pista almacena no
*provenance de su propio.

## Estimando las juntas para qué una detectora encuentra

Un modelo de pose coloca las juntas de un esqueleto dentro de una caja  está dado; no encuentra personas.
Interesado un detector,  gira cada detección a uno *`keypoints` propuesta. Pone arriba dos
conexiones - un detector que respuestas un *schema en cajas (*Grounding DINO, *OWLv2, *RF-*DETR o
D-FINO, pidiendo *`person`) y *RTMPose (*`pose` de *`box_suggest`, en *`keypoints`) - y nombrar
el segundo junto al primero:

```http
POST /jobs/{job_id}/assets/{asset_id}/proposals
{ "connection_id": "<detector>", "pose_connection_id": "<rtmpose>" }
```

En la línea de orden  es *`inference propose JOB ASSET DETECTOR --pose POSE`, sobre *MCP
*`propose_annotations` con *`pose`, y en el editor **Encuentra las juntas de cada persona con** debajo
propuestas de Modelo ([el *editor](ui/annotator.md#reviewing-model-proposals)). Una propuesta nombra un
*segmenter o un modelo de pose, nunca ambos: nombrando ambos es *`UNSUPPORTED_TASK`.

**El *schema nombre de mosto *RTMPose  juntas.** Las respuestas de modelo comisariadas las 17 juntas de ente de COCO en
el orden de COCO: *`nose`, *`left_eye`, *`right_eye`, *`left_ear`, *`right_ear`, *`left_shoulder`,
*`right_shoulder`, *`left_elbow`, *`right_elbow`, *`left_wrist`, *`right_wrist`, *`left_hip`,
*`right_hip`, *`left_knee`, *`right_knee`, *`left_ankle`, *`right_ankle`. Un *`keypoints` la clase está pedida
sólo cuándo su *keypoint *spec nombres exactamente estas juntas en este orden. El caso está ignorado, y espacios,
*`_` y *`-` está leído igualmente, tan *`Left Eye` partidos *`left_eye`. Las juntas nunca son *reordered o
rebautizados a un *spec. Una clase con otro esqueleto queda fuera con la razón
*`incompatible_skeleton`. Cuándo #ninguno partidos de clase, la petición está rechazada con
*`KEYPOINT_SKELETON_MISMATCH` antes de las carreras de detector.

**Una propuesta por detección, en el orden del detector.** Las cajas son *mapped a las clases como
detectora sola es es, y cortado al cuadro. Una caja sin clase pedida está contada en
*`regions_discarded`, y uno del cuadro en *`regions_out_of_bounds`. Como máximo 100 cajas están
enviadas al modelo de pose: el más seguro, con los lazos que mantienen el orden del detector. El resto está
contado en *`instances_unsegmented`, como es una pose cuyos puntos no son números finitos. Cuándo el
detector encuentra nada, el modelo de pose no es pedido.

**Una fotografía cuyo *EXIF turnos de orientación o espejos  está rechazado** con *`UNSUPPORTED_MEDIA`
antes de cualesquier carreras de modelo. *VisionSet Mide un cuadro después de aplicar que orientación, y tan hace
*RTMPose, pero el *RF-*DETR, D-FINO y *Grounding DINO detectores leído el almacenó píxeles como  son,
así que sus cajas y *RTMPose  las juntas serían en
marcos diferentes. Salvar el cuadro con el turno aplicó a sus píxeles y la etiqueta sacaron, y
*ingest aquella lima.

**Qué una propuesta lleva.** *`confidence` Es el marcador del detector. *RTMPose Es por-marcadores de junta
no son almacenados y nunca acaecer una visibilidad: un marcador bajo no cae ninguna junta y marca ninguno. Una junta
*RTMPose los sitios fuera del cuadro está movido al borde más cercano y marcado *`0` (*unlabelled), tan
*`coco` y *`ultralytics` la pose lo escribe tan *`0 0 0` y dejar él fuera de la caja  derivan; la
pose es otras juntas  es entonces marcado *`2` (visible). Un punto en el borde él es en el cuadro.
Cuándo cada junta es dentro del cuadro, *`visibility` queda *unset, el cual cada exportador lee tan
etiquetado y visible. *RTMPose Siempre coloca todo 17 juntas, incluyendo unos no puede ver, y el
modelo no dice si una junta está escondida, así que un *occluded la junta dentro del cuadro está exportada
como punto visible a no ser que un *reviewer lo marca *occluded o *unlabelled. Reseña cada junta antes de
aceptar.

***Pre-El marcaje no corre un modelo de pose.** Un modelo de pose encuentra nadie por él, así que un *pre-etiquetar
corrido, su plan o una propuestademodelo solo que nombra un está rechazado con *`UNSUPPORTED_PROMPT`, y los
puntos de mensaje en el detector y par de modelo de la pose encima. Los
nombres de origen *RTMPose y sus componentes listan el
detector entonces *RTMPose. Aceptando escribe el *composite récord, y la propuesta va *stale como una
tubería de segmentación es. Una pose aceptada o corregida está exportada a través de *`coco` *keypoints y
*`ultralytics` pose como cualquier dibujado uno.

**Qué *RTMPose carreras.** Cada caja está acolchada por 25%, ensanchado a 3:4 y *resampled a 192 *x 256, como
*mmpose  superior-abajo la tubería hace. Las juntas están descodificadas del modelo  *SimCC salida y *mapped
atrás a los píxeles propios del cuadro. Dedo-prueba *averaging no es aplicado. Las cajas están corridas 16 a la vez.

** Necesita *ONNX *Runtime.** *RTMPose Es un *ONNX modelo. Su *runtime es el optar-en *`onnx` extra, no
separar de un *default instala:

```bash
pip install "visionset[onnx]"            # CPU
pip uninstall -y onnxruntime && pip install "onnxruntime-gpu[cuda,cudnn]==1.29.0"   # CUDA
```

Las dos complexiones instalan el mismo módulo y romper cada cual otro, así que habiendo ambos instalado está
rechazado con *`BROKEN_RUNTIME_DEPENDENCY`; *uninstall un. Una conexión cuyo aparato es *`cuda`
está rechazado con *`INFERENCE_DEVICE_UNAVAILABLE` cuándo la complexión instalada puede no corrida en *CUDA.
Nunca cae atrás al *CPU tranquilamente. *`local` Las conexiones también comprueban la linterna *runtime antes de que  corren,
tan *RTMPose necesidades él también, incluso aunque no lo utiliza.

**Dónde la lima proviene.** *OpenMMLab Publica *RTMPose como *PyTorch punto de asistencia, el cual
*VisionSet no carga. La entrada comisariada es este proyecto   *ONNX conversión del *RTMPose-*m
COCO 256 *x 192 punto de asistencia en *mmpose cometer *`759b39c1`.  Está clavado por medida y *SHA-256, y la
descarga *fetches él de *`https://models.robomous.ai/models/rtmpose-m-coco-256x192/1a921cb472a6/`
al por-directorio de usuario junto al *Hugging Cara *cache
([el *amendment](architecture/decisions/weights-belong-to-the-user-not-the-workspace.md#amendment-1506-a-pinned-conversion-that-is-not-a-hub-snapshot)).
*`VISIONSET_MODEL_HOST` Nombra otro anfitrión de https que sirve el mismo diseño, y
*`HF_HUB_OFFLINE=1` rechaza la descarga. Un redirigir a cualquier cosa pero https está rechazado. Una lima
ya en aquel directorio está mantenido sólo cuándo su medida y *SHA-256 es el clavado unos; *otherwise
 es *fetched otra vez. Un *fetched la lima está mantenida sólo cuándo su medida y *SHA-256 partido, y un traslado
que los fines temprano está informado como traslado fallado (*`LOCAL_INFERENCE_UNAVAILABLE`), no como averió
pesos. *`scripts/pose_models/rtmpose/export.py` Reconstruye la lima del río arriba punto de asistencia.
Encima 2026-12-07  reprodujo el byte de lima clavado para byte (medida misma y *SHA-256) encima Linux *x86_64
con Pitón 3.11, linterna 2.15.0+*cpu, *onnx 1.23.2 y *onnxruntime 1.32.0. Otras versiones o
las #programa pueden producir bytes diferentes; no fueron comprobados.

**Límites.** *RTMPose Encuentra nadie por él y no puede recuperar una persona el detector perdió.
*Pre-El marcaje no ofrece la tubería de pose. El navegador pide el par de las
propuestas de modelo del editor, en el servidor; #ninguno carreras de modelo de la pose en el navegador y el sugerir la herramienta ofrece ninguno.
[*Limitations](limitations.md) Lista el resto.

## El construido-en estand-en, y qué  es para

Un modelo *id está servido sin descargar cualquier cosa: *`visionset/stub-segmenter`, en cualquier revisión.
 Contesta un punto apunta con un cuadrado centrado en el clic. En revisión *`multitask`  es un
*multi-estand de tarea-en en cambio: cajas para *`car`, *`person` y *`sign` cuándo pedidos con una lista de clase,
uno entero-imagen *`car` la etiqueta cuándo pedida nada, y la misma plaza para un clic - así que la tarea y
elecciones puntuales de un *pre-etiquetar corrido y de las propuestas pueden ser ejercitadas sin un modelo real. En
revisión *`text-detector`  contesta las palabras con una boxean por frase, y el *default estand-en
respuestas una caja apunta con la caja él, así que el dos corrido un detector-y-*segmenter fin de propuesta para
acabar. En revisión *`sequence`  contesta como el *default hace y también lleva *keyframes a través de un
clip: cada objeto  más cercano *keyframe, sin cambios, en cada marco, en medio un segundo un marco de modo que una
carrera puede ser manera de parte anulada . No es un modelo,  pronostica
nada, y ningún *dataset tendría que contener su salida.

 Existe tan la ruta entre un clic y una forma pueden ser ejercitados sin pesos. Pone uno arriba como
 hecho de encargo-modelo conexión local y el sugerir fin de obras de la herramienta para acabar - la forma, la acción
de descarga, la conexión  *lifecycle, la petición, la tubería de máscara y el editor - cuál es qué
 quieres cuándo  estás pidiendo *es mi *setup laborable, o es el modelo?*. También necesita tampoco una red ni el pesado *runtime, así que  contesta en una base instala donde
nada más puede.

Es intencionadamente ausente de la lista de modelo. Nadie escogiendo un modelo tendría que ser ofrecido un
*segmenter que puede no segmento; escribiendo el *id es la totalidad de cómo  lo logras.

## Modelos de navegador y su estado

El registro de navegador (*`frontend/app/src/data/browserInference/fixtures/registry-v1.json`) lista cinco
modelos. Sólo un modelo con una definición en *`frontend/browser-inference/src/models/` está **apoyado**:
el trabajador sabe su *graph nombres, formas de entrada y límite de punto, y el envase lleva pruebas para
aquella definición. El resto es **experimental**:  son en el registro, pero la aplicación no les puede
correr en el navegador. *Whichever Manera un modelo está listado, el navegador de la aplicación *runtime  una tarea, el punto
sugiere.

| Registro *id | Estado | de Modelo | Lo que aquel medio |
| --- | --- | --- | --- |
| *`efficient-sam-ti` | *EfficientSAM-*Ti | soportado | Tiene una definición y pruebas; el real *graphs está ejercitado sólo localmente (ve *Probado y no probado*) |
| *`mobile-sam` | *MobileSAM | soportado | Tiene una definición (*`mobilesam`) y pruebas; el real *graphs está ejercitado sólo localmente |
| *`efficientvit-sam-l0` | *EfficientViT-SAM-*L0 | soportado | Tiene una definición y pruebas; el real *graphs está ejercitado sólo localmente |
| *`slimsam-77-uniform` | *SlimSAM-77-entrada | de | Registro experimental uniforme sólo: ninguna definición de navegador, ninguna prueba; la misma familia de punto de asistencia está servida por un *backend proveedor |
| *`sam2.1-hiera-tiny` | *SAM2.1-*Hiera-Minúsculo | experimental | Ningún punto-sugerir definición. El envase tiene un [secuencia *runtime](architecture/frontend/browser-inference.md#sequence-sessions) para su *graphs, probó encima fingir *graphs, el cual la aplicación no utiliza; servido por un *backend proveedor |

Añadiendo un modelo de registro significa añadir su fila aquí, con el estado la mesa encima define.

### Licencia e integridad de los modelos de navegador

Qué los récords de repositorio sobre la licencia de cada modelo de navegador y aproximadamente cómo sus bytes están comprobados.
Un espacio es un espacio : nada abajo está inferido del nombre del modelo o su editor.

| Registro *id | Autoriza grabado en la Integridad | de repositorio clavada en el repositorio |
| --- | --- | --- |
| *`efficient-sam-ti` | Código: apache-2.0. Pesos: ninguna licencia separada existe río arriba, así que ninguno está grabado, y la admisión es **pendiente** (*`manifests/efficient-sam-ti.json`) | Sí: medida y *SHA-256 del *encoder y el descodificador, comprobado después de que descarga y contra el registro es manifestar |
| *`mobile-sam` | Ninguno | Ningún: una entrada de registro y una definición, pero ninguna admisión, así que la aplicación tiene no *checksums para verificar contra |
| *`efficientvit-sam-l0` | Ninguno | Ningún: una entrada de registro y una definición, pero ninguna admisión |
| *`slimsam-77-uniform`, *`sam2.1-hiera-tiny` | Ninguno | Ningún: entrada de registro sólo |

Sólo un modelo con una entrada en *`frontend/app/src/data/browserInference/admissionCatalog.ts` está
ofrecido para descarga en la aplicación, y hoy aquello es *EfficientSAM-*Ti sólo. Su identidad, medidas y
digiere está leído de su artefacto manifiesta en *`manifests/`, la misma forma la Pitón *kernel
valida, el cual también graba la evidencia de licencia su veredicto de admisión está derivado de. Aquel
veredicto es pendiente, porque la licencia de código de un repositorio no es leído como sus pesos' licencia; la
aplicación' la #sello lee *`weights: not established; code: Apache-2.0`. El envase él embarca ningún
peso (*`frontend/browser-inference/THIRD-PARTY-NOTICES.md`), así que la licencia de un modelo es una cuestión para
el artefacto que lo lleva. Grabando una licencia y *checksums para otro modelo es parte  de
admitirlo, no de definirlo.

### Evidencia de ejecución del navegador

Cada artefacto/*runtime el par es su reclamación propia . *`execution_providers` En un navegador manifiesta lista los
proveedores el artefacto estuvo **corrido encima**, nunca cada proveedor que lo podría cargar, y la aplicación deriva
su póliza de ejecución de aquella lista (*`executionPolicyFor`): *`wasm-only` cuándo único *WebAssembly está
grabado, *`require-webgpu` cuándo único *WebGPU es, *`prefer-webgpu` cuándo ambos son. Un anfitrión aquello pide una
póliza el manifiesta no cubre está rechazado con *`unverified-execution-provider` antes de cualquier *graph
cargas. Nada cae atrás al servidor, a un remoto *endpoint o a un proveedor el manifestar omite.

**Carrera grabada, 2026-12-07**, en *`main` en *`929e8a95` más este cambio. Linux *x86_64, *bundled Cromo
(*Playwright 1.*x Complexión 1255), *`onnxruntime-web` 1.29.0, *NVIDIA *GeForce *RTX 5070 *Ti (*Blackwell, *Vulkan
a través de ÁNGULO). Artefacto *`robomous/efficient-sam-ti` revisión *`b19782d049c0-843761ca46f4`, descargado
de *`models.robomous.ai` y comprobado contra el manifestar: *`encoder.onnx` 24,799,777 bytes *SHA-256
*`b19782d0…e7f2`, *`decoder.onnx` 16,501,901 bytes *SHA-256 *`843761ca…2172`. Remisión: *`parity.py` en
aquellos mismo *graphs contra el ansioso *PyTorch modelo en río arriba *`d525f622` (fidelidad de exportación: error
de confianza como máximo 5.4*e-7, máscara *IoU 1.0 encima todo tres casos).

| Proveedor | Cómo  estuvo forzado | Resultado  |
| --- | --- | --- |
| *`wasm` | *`wasm-only` | Pase. Las máscaras emparejan la remisión digiere encima todo tres casos; error de confianza como máximo 1.8*e-7. Codifica 6.1 a 6.5 *s, descodifica 0.12 *s |
| *`webgpu` | *`require-webgpu`, así que un pase significa *WebGPU Pase | ejecutado. Los proveedores informaron *`["webgpu"]`; las máscaras emparejan la remisión digiere encima todo tres casos, *IoU 1.0 contra el *WebAssembly máscaras; error de confianza como máximo 4.8*e-7. Codifica 1.45 *s, descodifica 14 *ms después del primero (0.5 *s) |

```bash
VISIONSET_WEBGPU=1 VISIONSET_REQUIRE_WEBGPU=1 VISIONSET_REQUIRE_BROWSER_MODELS=1 \
    pnpm --filter @visionset/browser-inference test:browser
```

19 pruebas pasaron. *`efficientSamWebgpu.spec.ts` También anula un *`prepareImage`, asoma el próximo uno es
*unpoisoned, asoma un *superseded el mango rechazado con *`image-superseded`, y asoma una llamada excepcional
resuelta con *`disposed` cuándo el *runtime está colocado, todo en *WebGPU. Sin *`VISIONSET_WEBGPU=1`
*headless el cromo no tiene ningún adaptador, el *WebGPU *specs *skip, y el más viejo *spec graba la negativa
(*`webgpu-unavailable`); *`VISIONSET_REQUIRE_WEBGPU=1` hace el *skip un fallo.

**No verificado:** cualquiera otro *GPU o #motor, otros sistemas operativos, *Firefox y Safari, *fp16, y
*MobileSAM y *EfficientViT-SAM-*L0 en cualquier proveedor (ninguna admisión, así que ningún artefacto para correr). El
*EfficientSAM-*Ti licencia de pesos es todavía pendiente, así que el modelo queda una descarga explícita y no
es comisariado. Las otras tareas de navegador No tienen ningún navegador *graph: D-FINO, *SigLIP 2 y *UperNet es
*exportable pero nunca fue corrido en un navegador, y está rechazado como inutilizable, no ofrecido.

## Probado y no probado

Qué #CI ejercicios, por qué un lector podría asumir  prueba. "Estand-en" medios un procesador de falsificación, modelo
o *hub; "la biblioteca real" significa el instalado *`transformers` y *`torch` en *CPU, conduciendo los tensores hicieron en
la prueba. **#Ninguno #CI descargas de trabajo o corre pesos de modelo real**, y el *`inference-smoke` el trabajo pone
*`HF_HUB_OFFLINE=1` para  mantenerlo tan. Los pesos reales están corridos encima reclama en cambio, y la última columna dice
lo que aquella carrera no cubrió; ve [inferencia Real, en *demand](#real-inference-on-demand).

| Tarea | familiar | *Runtime | Qué #CI ejercicios | *Unverified |
| --- | --- | --- | --- | --- |
| *SlimSAM (*`sam`) | el punto sugiere | *cpu | Adaptador contra un estand-en; el procesador real y un punto de asistencia aleatoriamente inicializado escrito y leído atrás por el real *loader (*`test_real_tensors.py`) | En CI, cualquier pase de delantero. Encima demanda: verificado encima uno imagen sintética y su *transpose; calidad de salida en las fotografías no es SAM |
| medido 2.1, SAM 3 | punto sugiere | *cpu | Cada cargas familiares a través de su mesa de clase propia contra un estand-en (*`test_sam_provider.py`, *`test_families.py`) | En CI, cualquier pase de delantero y SAM 3  *gated descarga. Encima demanda: SAM 2.1 verificó tan *SlimSAM es; SAM 3 como grabado bajo |
| *Grounding DINO | texto detecta | *cpu | Adaptador contra un procesador de colilla y modelo (*`test_provider.py`, *`test_nms.py`); el detectar orquestación contra un estand-en proveedor (*`test_detections.py`) | En CI, cualquier pase de delantero. Encima demanda: la tubería y mapeo de coordenada en el sintético *fixture, y un *CC0 fotografía y su *transpose; calidad de detección no es medida |
| *RF-*DETR (*`rf-detr`) | lista de clase detecta | *cpu | mapeo de Clase, *`N/A`-supresión de #hueco, por-axial *scaling, *clamping, el piso de marcador, ninguna supresión y cada negativa en *literals; el real *`RfDetrImageProcessor` y poste-procesador encima mano-escrito *logits (*`test_rfdetr_provider.py`) | En CI, cualquier pase de delantero. Encima demanda: todo cuatro puntos de asistencia encima cinco fotografías, grabó abajo; calidad de detección no es medida |
| D-FINO (*`dfine`) | lista de clase detecta | *cpu | Admisión, manifiesta, el *Objects365 negativa en el constructor de evidencia y cada negativa; un aleatoriamente inicializado *`DFineForObjectDetection` escrito a disco, leído atrás por el real *loader y comparado con transformadores' poste propio-procesando en un cuadronocuadrado; los puntos de asistencia' ortografías de clase propia (*`test_dfine_provider.py`); mapeo de clase y *scaling tan *RF-*DETR | En CI, cualquier pase de delantero. Encima demanda: todo cuatro puntos de asistencia encima tres fotografías y en *`coffee.png` y su *transpose, grabó abajo; calidad de detección no es medida |
| *SigLIP 2 (*`siglip`) | el texto clasifica | *cpu | Admisión, manifiesta, cada negativa y las puertas de carga; el marcador, el piso, solo- y *multi-#sello y *de-duplicación en *literals; un aleatoriamente inicializado *`SiglipModel` con el real *`SiglipImageProcessor`, comparado con el pase de delantero propio del modelo (*`test_siglip_provider.py`) | En CI, cualquier pase de delantero. Encima demanda: el punto de asistencia comisariado en *cpu y dos *CUDA *GPUs encima seis COCO fotografías, grabó abajo; calidad de clasificación y retirar no es medido |
| *OWLv2, BÚHO-*ViT (*`owl`) | el texto detecta | *cpu | Admisión, manifiesta, el *safetensors negativa de BÚHO-*ViT resolución grande , familiar y cada negativa; las reglas de consulta, acolchados y *unpadded restauración de coordenada, *clipping, el piso y supresión en *literals; los procesadores de imagen de BÚHO reales encima mano-salidas escritas, *EXIF orientación, una frase que empareja nada (*`test_owl_provider.py`) | En CI, cualquier pase de delantero. Encima demanda: ambos puntos de asistencia en *cpu y dos *CUDA *GPUs en una COCO fotografía y su *transpose, y un CLI flujo a través de exportación, grabó abajo; calidad de detección no es medida |
| *SlimSAM, SAM 2.1, SAM 3, *Grounding DINO | o | *cuda, *mps | negativa de Aparato (ningún *CPU *fallback), vocabulario de aparato y *fp16 *gating contra una linterna de colilla (*`test_device.py`) | Encima demanda, cada cual corrió en *fp32 encima dos *CUDA *GPUs, como *`cuda` y *`cuda:1`. Quieto *unverified: *fp16, *`mps`, fuera-de-texto de memoria de un aparato real |
| punto de | HTTP Remoto sugiere, el texto detecta | Contrato | remoto, póliza anfitriona, *credential manejando y texto de error contra un *loopback servidor (*`test_http_provider.py`, *`tests/security/test_inference_credentials_never_logged.py`) | Cualquier real *hosted *endpoint |
| Navegador *EfficientSAM-*Ti | el punto sugiere | protocolo | de Trabajador del navegador contra un canal de falsificación; el trabajador construido que corre un generado solo-nodo *graph en Cromo (*`browser-inference-e2e`) | En CI, el real *graphs: su *specs *skip cuándo *`model-artifacts/` es ausente, y CI no lo construye; los escenarios de editor en *`browserSuggestion.spec.ts` *skip así mismo. Encima demanda: ambos *specs corrió contra el real *graphs, en *WebAssembly y, con *`VISIONSET_WEBGPU=1`, encima uno *WebGPU adaptador (ve [ejecución de Navegador *evidence](#browser-execution-evidence)); otro *GPUs, las #motor y los navegadores son *untested |
| Navegador *MobileSAM, *EfficientViT-SAM-*L0 | el punto sugiere | navegador | la definición y la aritmética de Cada modelo contra sus pruebas de unidad propias (*`mobileSam.test.ts`, *`efficientVitSam.test.ts`) | El reales *graphs: ninguna admisión, así que la aplicación no les puede descargar, y #ninguno #CI complexiones de trabajo o les corre |
| *Grounding DINO (el texto detecta) | lote *pre-etiquetar | *cpu | El *pre-motor de #sello y trabajo *handler contra un grupo de proveedor de la falsificación, incluyendo anula, fallo y retomar (*`test_prelabel.py`, *`tests/jobs/test_prelabel_interruptions.py`) | En CI, un modelo real. Encima demanda: un lotededos imágenes en *CPU y dos *CUDA *GPUs en el sintético *fixture, y en *CPU y un *GPU en una fotografía y su *transpose. Quieto *unverified: lotes largos |
| *RF-*DETR-*Seg (*`rf-detr`) | segmento de lista de la clase | *cpu | Admisión, manifiesta, resolución familiar y cada negativa; *unasked las categorías enmascararon antes del superiores-*K, agujeros exactos, piezas separadas y *overlaps a través del *RLE, por-axiales *inversion en un cuadronocuadrado, *EXIF orientación, el piso; el real *`RfDetrImageProcessor` encima mano-salidas escritas; un punto de asistencia aleatoriamente inicializado leído atrás por el real *loader y comparado con el poste propio de la biblioteca-procesando; propone, acepta, emisión y exportación de COCO descodificaron independientemente (*`test_rfdetr_segmentation.py`) | En CI, cualquier pase de delantero. Encima demanda: todo seis puntos de asistencia encima cinco fotografías y en *`coffee.png` y su *transpose, grabó abajo; calidad de máscara contra un tono de respuesta no es medido |
| D-FINO (lista de clase) | lote *pre-etiquetar | *cpu | El mismo *pre-motor de #sello como *RF-*DETR | En CI, un modelo real. Encima demanda: un lotededos imágenes en *cpu y dos *GPUs, grabó abajo. Quieto *unverified: lotes largos |
| *UperNet *ConvNeXt (*`upernet`) | Lista de clase semántica | *cpu | Admisión, manifiesta, resolución familiar y cada negativa; el mapeo de clase en *literals; *logits *upsampled a no-medidas nativas cuadradas antes del *argmax, comparados con *`interpolate` y *argmax, y sin cambios por *banding; las máscaras exclusivas iguales a la clase propia del ámbito-ruptura de mapa; *unclaimed píxeles *unlabeled; el piso; el real *`SegformerImageProcessor` encima mano-escrito *logits, *EXIF orientación; un punto de asistencia aleatoriamente inicializado leído atrás por el real *loader y comparado con el poste propio de la biblioteca-procesando; propone, acepta, correcto, *pre-#sello, anula, un protegió marco revisado, emisión, y un *`segmentation-png` la exportación descodificó independientemente y leído atrás (*`test_upernet_semantic.py`) | En CI, cualquier pase de delantero. Encima demanda: ambos puntos de asistencia en *cpu y dos *CUDA *GPUs, grabó abajo; calidad de máscara contra un tono de respuesta no es medido |
| *RTMPose (*`rtmpose`) detrás de una tubería | de pose del detector | *cpu | Admisión, el clavado manifiesta, medida de descarga y *SHA-256 controles en un *fetched lima y encima uno ya encima disco, off-line y https-negativas únicas, un redirigir fuera de https, un traslado corta corto con y sin una #periodo declarada contra un servidor de HTTP local; la ventana de cosecha y su *inverse encima muchas formas de caja, la verja de muestreo de la Almohada en un *bilinear rampa, *SimCC descodificando con lazos; *batching, orden de caja y proveedores de ejecución contra una falsificación *ONNX *Runtime; ambos-complexiones, ausentes y rotos *runtime negativas (*`test_rtmpose_provider.py`); el esqueleto que empareja, exclusión y negativa, *clamping, la negativa de un real *JPEG cuyo *EXIF la orientación lo gira, el tapónde100 cajas, fuente de confianza, *provenance y cada negativa de tubería en contra corredores de falsificación (*`test_pose_pipeline.py`); un aceptado y una pose de tubería corregida a través de *`coco` *keypoints y *`ultralytics` exportación de pose (*`test_coco_keypoints.py`, *`test_yolo_pose.py`) | En CI, *ONNX *Runtime y cualquier pase de delantero. Encima demanda: *`verify_real_inference.py --models rtmpose-m`, el cual corre D-FINO pequeño entonces *RTMPose; calidad de pose contra un tono de respuesta no es medido |
| *RF-*DETR (lista de clase) | lote *pre-etiquetar | *cpu | El mismo *pre-motor de #sello; el cerrado-negativa puesta en *literals (*`test_rfdetr_provider.py`) | En CI, un modelo real. Encima demanda: un lotededos imágenes en *cpu y dos *GPUs, grabó abajo. Quieto *unverified: lotes largos |
| *SlimSAM, SAM 2.1, SAM 3 | lote *pre-etiquetar | cualquier | Rechazado con *`UnsupportedPrompt`:  contestan puntos, no palabras (*`test_prelabel.py`) | - |
| lote Muy | familiar *pre-navegador | de #sello | No ofrecido: *pre-la #sello es servidor -lado sólo | - |
| Estand-en *`visionset/stub-segmenter` | el punto sugiere | *cpu | Fin para acabar a través de las rutas de servidor y editor | no es un Estand |
| de modelo-en *`visionset/stub-segmenter` en *`sequence` | *keyframe propagación | *cpu | Propaga, anula, un *stale aceptar rechazado y una carrera aceptada, en un navegador contra un servidor real (*`cycle/propagation.spec.ts`) | no es un modelo |

La fila remota  *loopback el servidor es un estand -en para el contrato, no para cualquier proveedor particular.
*Timings Y las medidas citadas en esta página es medidasdeun tiempos  a no ser que una prueba o el guión está nombrado.

### Inferencia real, encima demanda

*`scripts/verify_real_inference.py` Corre uno punto de asistencia liberado de cada implementación de modelo
a través de una rueda instalada. No es separar de CI, y  rechaza empezar cuándo *`HF_HUB_OFFLINE` está
puesto. Para cada modelo  hace un nuevo *workspace, y entonces:

1. Crea conexiones en la revisión clavada que *`visionset inference providers` ofertas, entonces
   les descarga y comprueba su integridad con el instalado *`visionset` orden;
2. *ingests El *fixture y corre el modelo a través del público *SDK (*`suggest` o *`detect`). *Grounding
   DINO también *pre-#sello un lotededos imágenes con *`visionset batch pre-label`;
3. Acepta cada propuesta como *`provenance="model"` #sello, toma cada ventaja a través de revisar a
   *`accepted`, publica una emisión y lo verifica;
4. Lee el manifestar atrás y comprueba que cada #sello es *`model` con el esperado *`model_ref`
   (*`model_id@revision`) y una confianza en *`[0, 1]`.

El *fixture es el *EfficientSAM imagen de paridad (*`scripts/browser_models/efficientsam/fixture.py`),
512 *x 384, junto con su *transpose en 384 *x 512. Cada imagen tiene un rectángulo y un círculo con
bordes duros. Un *swapped el ancho y la cota aterriza una propuesta en los píxeles incorrectos, así que no puede pasar el
*IoU piso. Cada modelo de punto coge un clic  dentro de cada región.  Pasa cuándo  propone un polígono,
el polígono ha *IoU al menos 0.8 con la región, y *`model_ref` nombra la revisión clavada.
*Grounding DINO está pedido cada región  por su nombre de clase. Su caja mejor tiene que lograr *IoU 0.5 con
el alcance de la región. El guión No escribe #ninguno medios de comunicación al repositorio.  Salva un *JSON récord por
modelo con las versiones, aparato, revisión, órdenes, *timings y *metrics. Los secretos no son grabados.

```bash
bash scripts/build_dist.sh
wheel="dist/visionset-$(cat VERSION)-py3-none-any.whl"
uv venv --python 3.12 /path/to/venv
uv export --locked --no-emit-project --no-dev --no-hashes -o constraints.txt
bash scripts/cooldown.sh uv pip install --python /path/to/venv -c constraints.txt "$wheel"
TMPDIR=/a/disk/with/4GB python scripts/verify_real_inference.py \
    --out evidence --devices cpu,cuda,cuda:1 --wheel "$wheel" \
    --detection-image fixture
```

*`python` En la última orden es el entorno nuevo   intérprete, así que lo activa primero. SAM 3
necesidades *`HF_TOKEN` puestos a un *token cuya cuenta ha sido acceso concedido  a *`facebook/sam3`. El
guión lee él del entorno y nunca lo graba. Cada aparato en *`--devices` coge su conexión
propia, proyecto y emisión en el mismo *workspace.

**Carrera grabada, 2026-12-01.** Rueda *`visionset-0.0.1b6`, *SHA-256 *`18f64af5…ce931cfc`, construido de
*`aa45e1be`. Pitón 3.12.12, linterna 2.15.0+*cu132, transformadores 5.24.1, *huggingface_*hub 2.5.0, encima Linux
*x86_64 con dos *GPUs: la linterna numeró un *NVIDIA *GeForce *RTX 4070 (12 *GB) como *`cuda` y un *NVIDIA
*GeForce *RTX 5070 *Ti (16 *GB) como *`cuda:1`. Cada conexión corrió en *fp32. El *IoU los valores son para estos
clics: rectángulo en la imagen de paisaje, círculo en la imagen de paisaje, rectángulo en la imagen
de retrato. Los segundos son para el primer clic, el cual incluye cargar el modelo, y entonces para el
segundo clic en la misma imagen. Cumbre *GPU la memoria es qué linterna  destinó en el proceso.

| Modelo, Licencia | de revisión y Resultado | de | Aparato del acceso |
| --- | --- | --- | --- |
| *`Zigeng/SlimSAM-uniform-77` @ *`79c09c1c` | apache-2.0, abierto | *cpu, *cuda, *cuda:1 | Pase encima todo tres. *IoU 0.989, 0.991, 0.995; confianza 0.997 a 1.0. *cpu 3.4 *s, entonces 0.04 *s; *cuda 0.9 *s, entonces 0.01 *s; *cuda:1 0.7 *s, entonces 0.01 *s. Cumbre 2,566 *MiB |
| *`facebook/sam2.1-hiera-tiny` @ *`de431c40` | apache-2.0, abierto | *cpu, *cuda, *cuda:1 | Pase encima todo tres. *IoU 0.994, 0.988, 0.989; confianza 0.988 a 0.989. *cpu 2.1 *s, entonces 0.22 *s; *cuda 0.27 *s, entonces 0.01 *s; *cuda:1 0.14 *s, entonces 0.01 *s. Cumbre 502 *MiB |
| *`facebook/sam3` @ *`3c879f39` | SAM Licencia (*`other` en la carta de modelo), *gated con aprobación manual; *`HF_TOKEN` | *cpu, *cuda, *cuda:1 | Pase encima todo tres. El acceso estuvo concedido al *token  cuenta, y la descarga tomó 498 *s. *IoU 0.986, 0.989, 0.987; confianza 0.985 a 0.990. *cpu 11.9 *s, entonces 0.07 *s; *cuda 0.85 *s, entonces 0.02 *s; *cuda:1 0.72 *s, entonces 0.01 *s. Cumbre 2,158 a 2,222 *MiB |
| *`IDEA-Research/grounding-dino-tiny` @ *`a2bb814d` | apache-2.0, abierto | *cpu, *cuda, *cuda:1 | Pase encima todo tres en el sintético *fixture. Detección: caja mejor *IoU 0.984 (rectángulo), 0.984 (círculo) y 0.983 (rectángulo de retrato); confianza superior 0.72 a 0.93; el primero pedir tomó 3.6 *s en *cpu y 0.6 *s en *cuda. *Pre-Marcaje el lotededos imágenes escribió 4 #sello con el mismo *IoU, en 9.7 *s en *cpu, 4.5 *s en *cuda y 4.4 *s en *cuda:1. Cumbre 1,743 a 1,916 *MiB. Las #sello estuvieron revisadas, aceptados y liberados |
| *EfficientSAM-*Ti navegador *graphs (*`b19782d0…`, *`843761ca…`) | apache de Código-2.0; ninguna licencia de pesos separada (ve encima) | Cromo, *WebAssembly | Pase. *`pnpm --filter @visionset/browser-inference test:browser` Con *`VISIONSET_REQUIRE_BROWSER_MODELS=1`: 17 pruebas, 11 de ellos en *`efficientSam.spec.ts`. El navegador emparejó la máscara de remisión de la Pitón para cada caso (*SHA-256), y la confianza diferida por como máximo 1.8*e-7. Codificando tomó 5.9 *s y un descodificar 0.11 a 0.13 *s. *`browserSuggestion.spec.ts`: 12 pruebas en el editor con *`VISIONSET_LIVE_MODEL_SMOKE=1`, incluyendo la descarga viva del 41.3 MB de *`models.robomous.ai`. La primera activación tomó 5.0 *s, y reactivando después de un *reload tomó 0.7 *s sin segunda descarga |

Cada emisión en la carrera verificó, y su manifestar llevado *`provenance` *`model`, el esperado
*`model_ref` y una confianza en cada #sello. El tiempo de descarga en *`cuda` y *`cuda:1` era un *cache
golpe, porque aquellas conexiones compartieron el *workspace *cache con el *`cpu` un.

***Grounding DINO en una fotografía.** El mismo guión lo corrió encima *`coffee.png` de *scikit-imagen
*v0.24.0 (*`skimage/data/coffee.png`, *SHA-256 *`cc02f8ca…`, *CC0 por Rachel *Michetti, 600 *x 400) y su
*transpose, pidiendo *`cup`, en *cpu y *cuda, de una rueda construida en *`2ea6ee7a` (*SHA-256
*`2b8503c8…`):

```bash
python scripts/verify_real_inference.py --out evidence --models grounding-dino --devices cpu,cuda \
    --wheel dist/visionset-0.0.1b6-py3-none-any.whl --detection-image coffee.png \
    --detection-licence "CC0, Rachel Michetti, scikit-image v0.24.0" --detection-phrase cup
```

Ambos aparatos pasaron. Cada imagen cogía una candidata : confianza 0.90 en la fotografía, con la caja
*x 171.2, *y 16.6, 238.4 *x 291.3, y 0.69 en el *transpose, con la caja *x 17.4, *y 170.2, 291.1 *x
242.5. Aquello es la misma caja  con sus hachas *swapped, dentro 4 píxeles. Dibujado en la fotografía, la caja
encierra la copa. El *pre-la #sello escribió uno etiqueta por imagen, en 10.7 *s en *cpu y 4.6 *s en *cuda, y
la emisión verificó. El guión tiene ningún tono de respuesta para una fotografía, así que  comprueba que una caja existe
y mentiras dentro de la imagen. El guión no mide calidad de detección.

***RF-*DETR En fotografías, 2026-12-04.** El guión corrió cada *RF-*DETR punto de asistencia en *`coffee.png`
(como encima, de *scikit-imagen *v0.25.2) y su *transpose, pidiendo la clase *`cup`, de una rueda
construida en este cambio con *`uv build --wheel` (ningún *UI fardo, el cual la inferencia  no leída) e
instalado con el cerró constreñimientos: Pitón 3.12.12, linterna 2.15.0+*cu132, transformadores 5.24.1, el mismo
 dos *GPUs. Cada conexión corrió en *fp32 y cada carrera pasó: tres limas descargadas e
integridad-comprobado, una propuesta aceptada con *`inference accept --only`, uno etiqueta *pre-*labeled en
el *transpose, revisado, liberado y verificado con el clavado *`model_ref` en ambas #sello. La
caja es *x, *y, ancho, cota en la fotografía; los segundos son *`inference propose`, un proceso fresco
que cargas el modelo.

| Modelo, Fotografía | de | Aparato de la revisión | *Transpose | Proponer |
| --- | --- | --- | --- | --- |
| *`Roboflow/rf-detr-nano` @ *`9f201577` | *cpu, *cuda, *cuda:1 | 0.942, 170.9, 16.2, 239.1 *x 294.3 | 0.960, 15.9, 172.6, 293.1 *x 240.7 | 4.1 *s, 5.4 *s, 6.3 *s |
| *`Roboflow/rf-detr-small` @ *`3bdc4650` | *cuda | 0.946, 170.7, 17.2, 238.0 *x 293.1 | 0.945, 16.2, 172.1, 292.4 *x 240.9 | 4.1 *s |
| *`Roboflow/rf-detr-medium` @ *`1b5b6724` | *cuda | 0.950, 171.4, 17.1, 236.1 *x 294.2 | 0.911, 17.3, 170.7, 292.5 *x 239.0 | 4.0 *s |
| *`Roboflow/rf-detr-large` @ *`f62f7dd5` | *cpu, *cuda, *cuda:1 | 0.943, 170.7, 16.5, 237.0 *x 292.6 | 0.960, 17.5, 171.6, 292.2 *x 243.8 | 4.6 *s, 4.2 *s, 4.2 *s |

El *transpose  la caja es la fotografía  es con sus hachas *swapped, dentro 4 píxeles, el cual un *swapped
ancho y cota en el por-axiales *scaling no podría producir. El mismo día, del árbol de fuente,
cada punto de asistencia corrió encima cinco fotografías - *`astronaut.png` (NASA, dominio público), *`chelsea.png`
(*CC0) y *`coffee.png` de *scikit-imagen, *Matplotlib  *`grace_hopper.jpg` (dominio público), y el ejemplo propio de la
carta de modelo, COCO *val2017 *`000000039769` - en *`cuda` y *`cuda:1` en *fp32, *`cuda:1`
en *fp16, y *nano y grande en *cpu. Cada cual encontrado la persona, gato, copa, lazo, ambos gatos y ambos
*remotes, y dibujados en los cuadros cada tierras de caja en su objeto. Un delantero tibio y
poste-el proceso tomó 9.5 a 13.5 *ms (*nano) y 15.4 a 24.7 *ms (grande) en el *GPUs, 96 a 103 *ms y
311 a 317 *ms en el *cpu; cumbre *GPU memoria 141 *MiB (*nano) a 211 *MiB (grande) en *fp32, 73 a 113 *MiB
en *fp16. *fp16 Contestó dentro 0.01 en confianza y 1 píxel de *fp32 para *nano. Un lleno
CLI flujo corrió con *nano en *`cuda`: un proyecto con ocho clases (un *`Tie`, un *`traffic_light`,
un *`rectangle`), las cinco fotografías *ingested, cuatro de cinco propuestas en la COCO imagen aceptada
con *`inference accept --only` (el *couch, en 0.38, no fue), *`batch pre-label` en el otro cuatro
(5 #sello en 4.0 *s), reseña a *`accepted`, *`batch finish --promote`, una emisión de 9 #sello que
verificados, y *`coco` y *`yolo` exportaciones cuyas cajas emparejaron el almacenó #sello. Un *schema nombrando ninguna
COCO categoría, *`--prompt text_detect`, *`--task segment` y *`--geometry polygon` era cada rechazado
con un código y escribió nada, y un escrito-en *`Roboflow/rf-detr-seg-nano` estuvo rechazado con
*`INFERENCE_CONNECTION_NOT_RUNNABLE` antes de que  cargó; aquella complexión tuvo ninguna familia
de segmentación. Cumbre *GPU la memoria no es en los récords del
 guión para *RF-*DETR, porque sus carreras de modelo en el *`visionset` *subprocesses. No comparado: paridad
con el río arriba *`rfdetr` los puntos de asistencia propios del envase y *predictor.

***RF-*DETR-*Seg En fotografías, 2026-12-04.** El guión corrió cada *RF-*DETR-*Seg punto de asistencia en
*`coffee.png` (*SHA-256 *`cc02f8ca…`, tan encima) y su *transpose, pidiendo la clase *`cup`, en
*`cpu`, *`cuda` (*RTX 4070) y *`cuda:1` (*RTX 5070 *Ti), de una rueda construida en este cambio con
*`uv build --wheel` e instalado con el cerró constreñimientos: Pitón 3.12.12, linterna 2.15.0+*cu132,
transformadores 5.24.1, *huggingface_*hub 2.5.0. Cada conexión corrió en *fp32 y todo 18 carreras pasaron:
tres limas descargadas e integridad-comprobado, una propuesta de máscara aceptada con
*`inference accept --only`, uno enmascara *pre-*labeled en el *transpose, revisado, liberado y verificado
con el clavado *`model_ref` en cada #sello. EL área de la máscara y encerrando caja (*x, *y, ancho,
cota) es en la fotografía, del *`cuda` carrera; el *transpose *IoU es el *transpose  máscara
mejor, *transposed atrás, contra la fotografía es; los segundos son *`inference propose`, un proceso
fresco que cargas el modelo, en *cpu, *cuda y *cuda:1.

| Modelo, Fotografía | de | Descarga de la revisión | *Transpose *IoU | Propone |
| --- | --- | --- | --- | --- |
| *`Roboflow/rf-detr-seg-nano` @ *`472badbc` | 134.4 MB | 0.959, 51,118 *px, 173, 18, 239 *x 291 | 0.943 | 5.4 *s, 4.2 *s, 4.3 *s |
| *`Roboflow/rf-detr-seg-small` @ *`f4dbd7b1` | 134.9 MB | 0.959, 51,055 *px, 173, 18, 239 *x 291 | 0.973 | 3.4 *s, 4.2 *s, 4.2 *s |
| *`Roboflow/rf-detr-seg-medium` @ *`f9bac6ed` | 142.9 MB | 0.968, 51,013 *px, 174, 18, 234 *x 290 | 0.943 | 3.7 *s, 4.1 *s, 4.2 *s |
| *`Roboflow/rf-detr-seg-large` @ *`ae012d51` | 144.9 MB | 0.966, 50,876 *px, 173, 18, 235 *x 290 | 0.958 | 3.6 *s, 4.1 *s, 4.2 *s |
| *`Roboflow/rf-detr-seg-xlarge` @ *`f8279a8b` | 152.5 MB | 0.959, 50,898 *px, 173, 18, 235 *x 289 | 0.976 | 3.9 *s, 4.1 *s, 4.4 *s |
| *`Roboflow/rf-detr-seg-xxlarge` @ *`4a183fe0` | 154.7 MB | 0.957, 50,866 *px, 173, 18, 235 *x 289 | 0.949 | 4.3 *s, 4.2 *s, 4.7 *s |

El mismo día, del árbol de fuente, cada punto de asistencia corrió a través de *`inference propose` encima cuatro COCO
*val2017 fotografías - *`000000039769` (dos gatos, dos *remotes), *`000000000785` (un esquiador),
*`000000000139` (un salón) y *`000000001000` (un grupo de catorce niños) - y en una copia
de *`000000039769` almacenó *rotated con *EXIF orientación 6; *nano, pequeño y grande en *`cuda`, medio,
*xlarge y *xxlarge en *`cuda:1`, todo *fp32, en el *default piso de 0.35. Cada máscara de cada
propuesta estuvo descodificada independientemente con *pycocotools y comparado con transformadores' propios
*`post_process_instance_segmentation(..., return_binary_maps=True)` en el mismo cuadro, filtrado
al pidió clases: *IoU 1.0 para cada uno de 207 propuestas, y ningún caso de remisión *unmatched.
Las propuestas por cuadro eran 4 a 5, 2, 8 a 9 y 14 a 15; cada niño es su caso propio ,
*overlapping casos (un niño y la raqueta aguantada delante de ellos) tanto mantener el compartió píxeles,
y dibujados en los cuadros cada tierras de máscara en su objeto. El *EXIF la copia estuvo medida como 640 *x 480
y sus máscaras emparejaron el cuadro íntegro es en *IoU 0.989 a 0.997 (la copia era *re-codificado).
*fp16 *nano En *`cuda:1` emparejó *fp32 en máscara *IoU 0.982 o más y dentro 0.009 en confianza, y
cayó un caso que *fp32 puntuable 0.354. Un pase de delantero tibio tomó 10.5 *ms (*nano) a 28 *ms
(2*xlarge) en el *GPUs.

Un lleno CLI flujo corrió con *nano en *`cuda`: un proyecto con diez clases de máscara, los cinco cuadros
*ingested, tres de cuatro propuestas en *`000000039769` aceptados con *`inference accept --only` y
leer byte posterior para byte, *`batch pre-label` en el resto (29 máscaras en 4.2 *s), un *pre-*labeled la máscara
corregida a través de *`annotation update` con un corte de agujero y una pieza separada añadieron, los cuales leen píxel
posterior para píxel y descodificado *identically en el editor  *`decodeMask` (cuál *re-lo codificó a las mismas
 cuentas), reseña a *`accepted`, *`batch finish --promote`, una emisión de 32 máscaras que verificados,
y un *`coco` exportación. *pycocotools Descodificó todo 32 exportó píxel de segmentaciones para el píxel igual al
 almacenó máscaras, con *`area` la cuenta de píxel, *`bbox` la caja de encerrar, *`iscrowd` 0, medidas de imagen
y categoría *ids emparejando el *schema, 2 máscaras con agujeros y 9 en más de una pieza preservó.
Dos ventajas marcadas tan tocados, uno con aceptó las propuestas movieron a *`annotated` y uno con la
máscara corregida, quedó byte para el byte sin cambios por un *`batch pre-label --replace-model-labels`. Rechazado antes de
cualesquier pesos cargados, escritura nada: *`--task detect`, *`--geometry polygon`, *`--geometry bbox`,
*`--prompt text_detect` y *`--prompt point_suggest` en *`propose` y *`batch pre-label`, y un
*schema cuyas clases admiten únicas *`bbox` o únicos *`polygon` (*`SCHEMA_HAS_NO_DETECTABLE_CLASS`). Un
*schema nombrando ninguna COCO categoría estuvo rechazada con *`UNSUPPORTED_PROMPT` una vez el vocabulario estuvo leído.
Con un byte de *`model.safetensors` *flipped en un separado *cache, *`check-integrity` contestó
*`WEIGHTS_DAMAGED` y poner la conexión atrás a no poner arriba, y *`download --repair` lo restauró.
No comparado: paridad con el río arriba *`rfdetr` los puntos de asistencia propios del envase y *predictor; calidad
de máscara contra un tono de respuesta.

**D-FINO en fotografías, 2026-12-06.** El guión corrió cada D-punto de asistencia FINO en *`coffee.png`
(*SHA-256 *`cc02f8ca…`, tan encima) y su *transpose, pidiendo la clase *`cup`, en *`cpu`, *`cuda`
(*RTX 4070) y *`cuda:1` (*RTX 5070 *Ti), de una rueda construida en este cambio con *`uv build --wheel`
(*SHA-256 *`06c16a26…`) e instalado con el cerró constreñimientos: Pitón 3.12.12, linterna
2.15.0+*cu132, transformadores 5.26.0, *huggingface_*hub 2.5.0. Cada conexión corrió en *fp32 y todo
12 carreras pasaron: tres limas descargaron a un vacíos *cache e integridad-comprobado, una propuesta
aceptada con *`inference accept --only`, el *transpose *pre-*labeled, revisado, liberado y
verificado con el clavado *`model_ref` en cada #sello. La caja es *x, *y, ancho, cota en la
fotografía, del *`cuda` carrera; los segundos son *`inference propose`, un proceso fresco que cargas
el modelo, en *cpu, *cuda y *cuda:1, mientras las carreras del otro aparato compartieron la máquina.

| Modelo, Fotografía | de | Descarga de la revisión | *Transpose, más *`cup` | Proponer |
| --- | --- | --- | --- | --- |
| *`ustc-community/dfine-small-coco` @ *`f79e65b5` | 41.5 MB | 0.913, 170.7, 16.5, 252.1 *x 296.6 | 0.809, 16.9, 171.4, 296.1 *x 249.7 | 23.7 *s, 14.1 *s, 9.5 *s |
| *`ustc-community/dfine-medium-coco` @ *`4ab9f5e4` | 78.7 MB | 0.957, 171.1, 16.9, 246.3 *x 293.5 | 0.704, 16.7, 171.6, 220.7 *x 238.6 | 20.9 *s, 8.7 *s, 7.5 *s |
| *`ustc-community/dfine-large-coco` @ *`aa8f8211` | 125.6 MB | 0.969, 171.2, 16.9, 237.7 *x 294.5 | 0.829, 16.9, 172.4, 195.9 *x 239.0 | 6.6 *s, 4.7 *s, 9.3 *s |
| *`ustc-community/dfine-xlarge-coco` @ *`ea4f6be7` | 251.6 MB | 0.969, 171.1, 16.7, 238.3 *x 292.8 | 0.964, 16.8, 170.9, 292.1 *x 241.4 | 20.7 *s, 10.3 *s, 9.2 *s |

Pequeño es y *xlarge  *transpose la caja es la fotografía  es con sus hachas *swapped, dentro 3.1 píxeles.
Medio y grande dibujó caja más a escasa en el *transpose; transformadores' poste propio-procesando del mismo
 pase de delantero dibuja la misma caja, a 2.2*e-5 *px, de modo que es lo que aquella respuesta de modelos para el
cuadro girado, no un mapeo de coordenada. El mismo día, del árbol de fuente, cada punto de asistencia corrió
encima tres fotografías - COCO *val2017 *`000000039769` (el ejemplo de la carta de modelo), *`coffee.png` y
*Matplotlib  *`grace_hopper.jpg` (dominio público) - en ambos *GPUs en *fp32, pidió todo 80 clases
en un piso de 0.3, y estuvo comparado con *`AutoImageProcessor` plus *`DFineForObjectDetection` y
*`post_process_object_detection(..., target_sizes=...)` en el mismo cuadro: las mismas detecciones en
el mismo orden, puntúa igual, boxea dentro 3.1*e-5 *px. Cada cual encontrado los dos gatos y dos *remotes, la
copa, y la persona y lazo; el procesador giró cada cuadro, 640 *x 480, 600 *x 400 y 512 *x
600, a un 640 *x 640 entrada. En el *CPU el punto de asistencia pequeño  *logits para la imagen de la carta de modelo
emparejó el esperado valora los controles de guión de conversión de transformadores dentro 3.3*e-5; en el *GPUs
 difirieron por hasta 0.037 mientras cada detección se quedó igual.

Un lleno CLI flujo corrió con pequeño en *`cuda:1` en un *throwaway *workspace: *`inference providers` listó
el cuatro comisarió puntos de asistencia como admitidos con el ofrece *`(detect, class_list, {bbox})`; un
proyecto con ocho clases de caja (*`cat`, *`remote`, *`sofa`, *`couch`, *`Person`, *`tie`, *`cup`,
*`rectangle`) y las tres fotografías *ingested; *`inference plan` nombró todo ocho como pedido, en
*`bbox`; *`inference propose` en la COCO imagen propuso dos gatos, dos *remotes y el sofá y
escribió nada; los gatos y *remotes estuvo aceptado con *`inference accept --only` (el sofá no
fue); y *`batch pre-label` *labeled los otros dos cuadros (la copa; la persona y lazo) en 5.0 *s.
Ningún *`couch` era nunca propuesto, porque las olas de jefa él *`sofa`. Rechazado con un código y escritura
nada: *`--task segment` (*`UNSUPPORTED_TASK`), *`--geometry polygon` (*`GEOMETRY_NOT_PRODUCED`) y
*`--prompt text_detect` (*`UNSUPPORTED_PROMPT`) en ambos *`propose` y *`batch pre-label`, antes de cualesquier
pesos cargados, y un *schema cuya clase única admite *`polygon` (*`SCHEMA_HAS_NO_DETECTABLE_CLASS`).
Un *schema nombrando ninguna COCO clase estuvo rechazada con *`UNSUPPORTED_PROMPT` una vez el vocabulario estuvo leído.
No comparado: paridad con el río arriba *`Peterande/D-FINE` código y su *`.pth` puntos de asistencia; *fp16.

***SigLIP 2 en fotografías, 2026-12-05.** El guión corrió *`google/siglip2-base-patch16-224` @
*`75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2` con *`--classification-key` encima seis COCO *val2017
fotografías (139, 285, 632, 724, 1000 y 39769), sobre un *schema de 14 clases del cual cada
fotografía asoma algunos y *`dog`, *`bicycle`, *`airplane`, *`violin` y *`giraffe` ninguno (9 está asomado).
 Corrió en *`cpu`, un *RTX 4070 y un *RTX 5070 *Ti, en *fp32, encima Pitón 3.13.12, linterna 2.15.0+*cu132 y
transformadores 5.24.1, y cada carrera pasó. En cada aparato:

- *`detect`, *`segment` y *`bbox`-las peticiones únicas estuvieron rechazadas con *`UNSUPPORTED_TASK` o
  *`GEOMETRY_NOT_PRODUCED` antes de cualesquier pesos cargados.
- La #sello superior de cada fotografía era uno  asoma: una televisión 0.0080, un oso 0.405, una cama 0.0186, un
  signo de parón 0.961, una raqueta de tenis 0.0024 y un gato 0.0063. Ninguna clase ausente puntuada encima 3.9*e-5.
- En un piso de 0.001, 8 etiquetas estuvieron escritas; en 0.3 sólo el oso y el signo de parón. *`single_label`
  Contestó la clase superior o nada.
- Cuatro ortografías de cada #sello eran *tagged una vez.
- Un segundo corredor reprodujo los marcadores exactamente. *CUDA Difirió del *CPU por como máximo 1*e-6 encima un
  *GPU y 1.6*e-4 en el otro; *fp16 difirió de *fp32 por como máximo 0.0074, con las mismas #sello superiores.
- *`batch pre-label --task classify` Escribió exactamente las etiquetas el corredor regresó, y la emisión
  verificada con el clavado *`model_ref`.

No medido: retira. Una persona en fotografía 1000 puntuable 0.0001, y el refrigerador en fotografía
139 se quedó *untagged en 0.001. El tono de respuesta estuvo escrito por el ingeniero quién corrió el control, y COCO licencia de cada
fotografía no fue grabado individualmente.

***SigLIP 2 como *ONNX *graphs: un control de viabilidad, 2026-12-05.** Nada *ONNX barcos en el producto, y
ningún navegador *runtime estuvo construido; aquella obra pertenece a
[#1486*](https://github.com/Robomous/VisionSet/issues/1486). El mismo punto de asistencia y las fotografías
estuvieron exportados a *ONNX en un *throwaway entorno y comparado con *PyTorch *fp32 en el *CPU, con
*tokenization e imagen *preprocessing dejó en Pitón. Observaciones sólo:

- Ambos exportadores obraron: *`torch.onnx.export` con *`dynamo=True` (*opset 20) y el legado
  *TorchScript un (*opset 18, *deprecated en esta linterna). La imagen *graph es 372.9 MB y el texto
  *graph 1130.6 MB, cada cual un en fila india bajo el 2 *GB *protobuf límite, con un eje de lote dinámico y un
  fijo 64-*token secuencia. Exportaciones de atención como sencillos *`MatMul` y *`Softmax`.
- El texto *encoder es 75% del total, y aproximadamente 786 MB de su 1.13 *GB es el 256*k-*token
  *embedding mesa.

| Proveedor | de Ejecución de la variante | diferencia de marcador más Grande | la clase Superior acuerda |
| --- | --- | --- | --- |
| *fp32, *dynamo | *CPU | 9.5*e-7 | 6 de 6 |
| *fp32, *dynamo | *CUDA | 4.1*e-4 | 6 de 6 |
| *fp32, legado | *CPU | 1.4*e-6 | 6 de 6 |
| *fp32, legado | *CUDA | 4.8*e-5 | 6 de 6 |
| *fp16 | *CPU | 5.9*e-4 | 6 de 6 |
| *fp16 | *CUDA | 2.2*e-4 | 6 de 6 |
| *int8, *`quantize_dynamic` | *CPU | 0.81 | 5 de 6 |

*fp16 Mitades las medidas (187.1 MB y 566.0 MB). *Naive Dinámico *int8 no es utilizable: imagen *embeddings
caída a un *cosine de 0.60 contra la remisión, y uno cambios de clase superior; estático o calibrado
*quantization no fue probado. Qué esto no resuelve: el *tokenizer es el 34 MB Gemma
*SentencePiece un y quedado en Pitón, sin Javascript *tokenizer comprobado para *token-para-*token
paridad; la imagen *preprocessing (*bilinear *resize a 224 *x 224 sin mantener la proporción de aspecto,
desviación mala y estándar 0.5) no fue *ported, así que un navegador *resize  el efecto en los marcadores es
*unmeasured; la jefa de marcador *`sigmoid(exp(logit_scale) * cos + logit_bias)` mentiras fuera del *graphs,
así que ambas constantes tienen que embarcar con el modelo; y *`onnxruntime-web` (*WebAssembly o *WebGPU), un techo
de memoria del navegador y *graph pases de fusión no fueron corridos.

**Un *GPU pasado de número el último un.** En la misma máquina, un *SlimSAM conexión en *`cuda:2` con el
*`aa45e1be` la rueda fallada en su primera sugerencia con linterna  *`AcceleratorError: CUDA error: invalid
device ordinal`. Aquello está fijado: resolución de aparato ahora cuenta el *GPUs, tan con el *`2ea6ee7a` rueda
la misma conexión *logged el *fallback aviso, corrió en el *CPU y pasó. *`cuda:1` Todavía corrió en
su *GPU. Aquel *CPU *fallback desde entonces ha sido sacado: la misma conexión es ahora rechazada como
*`INFERENCE_DEVICE_UNAVAILABLE`.

**El navegador *graphs está clavado por *hash, no reconstruido *identically.** Un fresco *`export.py` con el
cerrado *`browser-models` grupo (linterna 2.15.0, *onnx 1.23.2) escribió *graphs de las mismas medidas como el
publicados unos pero con diferentes *SHA-256*s; el publicado *graphs estuvo construido con linterna 2.14.0 y *onnx
1.22.0. *`parity.py` Pasó en el fresco *graphs y escribió un *`reference.json` con las mismas máscaras y
confianzas. Las carreras de navegador encima utilizaron el publicados *graphs, los cuales emparejan el registro.

***OWLv2 Y BÚHO-*ViT en fotografías, 2026-12-05.** El guión corrió
*`google/owlv2-base-patch16-ensemble` @ *`cfd3195ba4ea9592eec887ded089f4c08eff231d` y
*`google/owlvit-base-patch32` @ *`cbc355fb364588351c5d51c7f74465e8e7ec6f72` encima COCO *val2017
*`000000039769` (640 *x 480, dos gatos y dos *remotes) y su *transpose, pidiendo *`cat`, con
*`--detection-absent giraffe` y *`--detection-floor 0.2`, en *`cpu`, *`cuda` (*RTX 4070) y *`cuda:1`
(*RTX 5070 *Ti), de una rueda construida en este cambio con *`uv build --wheel` e instalado con el
cerró constreñimientos: Pitón 3.13.12, linterna 2.15.0+*cu132, transformadores 5.24.1. Cada conexión corrió
en *fp32 y todo seis carreras pasaron: 8 y 7 limas descargadas e integridad-comprobado, ambos gatos encontrados
en ambas imágenes, *`giraffe` contestó sin candidato en cada imagen, dos #sello *pre-*labeled por
imagen, revisado, liberado y verificado con el clavado *`model_ref`. La caja es *x, *y, ancho,
cota; los segundos son una detección interactiva tibia  en *`cuda:1`; la memoria es cumbre  destinó.

| Fotografía | de modelo, gato superior | *Transpose, el gato superior | Anima detecta | memoria de Cumbre |
| --- | --- | --- | --- | --- |
| *OWLv2 base | 0.68, 6.6, 51.3, 322.8 *x 425.7 | 0.65, 55.3, 6.7, 422.2 *x 311.8 | 0.09 *s (*cpu 2.2 *s) | 771 *MiB |
| BÚHO-*ViT base | 0.29, 325.0, 20.4, 315.0 *x 352.8 | 0.64, 53.8, 3.5, 421.8 *x 296.1 | 0.03 *s (*cpu 0.28 *s) | 620 *MiB |

*OWLv2  *transpose la caja es la fotografía  es con sus hachas *swapped, dentro 11 píxeles, en un cuadro
acolchado en el fondo en una orientación y en el derecho en el otro; *scaling por los lados propios del
 cuadro en vez de la plaza acolchada habría encogido él por un barrio encima uno axial. El segundo
gato puntuado 0.62 (*OWLv2) y 0.25 (BÚHO-*ViT). El mismo día, del árbol de fuente, ambos corrieron en
*`coffee.png` y COCO *`000000000785` (un esquiador): *OWLv2 encontró la copa en 0.45 y la persona en
0.37, BÚHO-*ViT la persona en 0.33 y la copa abajo 0.1; las cajas emparejaron transformadores' propios
*`post_process_object_detection` al decimal antes de *clipping. *fp16 En *`cuda:1` contestó dentro
0.01 en confianza de *fp32, y dentro 1 píxel exceptúa un *OWLv2 caja de gato cuyo ancho cambiado por
10.5 píxeles. Un
lleno CLI flujo corrió con cada en un *throwaway *workspace (*OWLv2 en *`cuda:1`, BÚHO-*ViT en *`cuda`) en un
piso de 0.2: un *schema de *`cat`, *`remote_control`, *`Person`, *`cup` y *`giraffe`, tres
fotografías *ingested, *`inference propose` en los gatos con las propuestas aceptaron a través de
*`inference accept --only`, *`batch pre-label` en el resto, *`annotation list` leyendo cada #sello
atrás de un proceso fresco, reseña a *`accepted`, *`batch finish --promote`, *`release publish` y
*`release verify`, y *`coco` y *`ultralytics` exportaciones. *OWLv2 Escribió 6 #sello y BÚHO-*ViT 4;
tampoco escribió un *`giraffe`. Cada COCO *`bbox` *equalled su #sello almacenada a los cuatro decimales COCO
escribe (diferencia más grande 4.9*e-5 *px), y cada *YOLO línea, *scaled atrás a píxeles, hasta dentro
6.4*e-4 *px. *`--task segment` Estuvo rechazado antes de un modelo cargado. No comparado: paridad con la implementación escénica propia de
Google; imagen-detección guiada.

***UperNet *ConvNeXt En fotografías, 2026-12-06.** El guión corrió
*`openmmlab/upernet-convnext-tiny` @ *`876ffc56b819a829448f7e81e9f8606deef6fb65` y
*`openmmlab/upernet-convnext-base` @ *`13a9c410ff779f25236a8d24802d2742e4694e9c` encima COCO *val2017
*`000000000139` (640 *x 426, un salón) y su *transpose, con la frase *`wall` y las
clases *`floor`, *`ceiling`, *`windowpane`, *`person`, *`television_receiver` y *`unicorn`, en
*`cpu`, *`cuda` (*RTX 4070) y *`cuda:1` (*RTX 5070 *Ti).  Utilizó una rueda construida en este cambio con
*`uv build --wheel` e instalado con el cerró constreñimientos: Pitón 3.13.12, linterna
2.15.0+*cu132, transformadores 5.26.0. Cada conexión corrió en *fp32 y todo seis carreras pasaron. Exactamente
el manifestar es tres limas estuvieron comprobadas. Cinco máscaras estuvieron propuestas en la fotografía y la #muro
estuvo aceptada. El *transpose era *pre-*labeled con 5 máscaras (minúsculos) o 4 (base), revisado, liberado
y verificado con el clavado *`model_ref`. En cada cuadro cada clase hubo como máximo una máscara, en la medida del
cuadro, y ningún píxel era en dos máscaras.

| El modelo | Propuesto en la fotografía: confianza, los píxeles | Proponen (*cpu, *cuda, *cuda:1) |
| --- | --- | --- |
| #muro | minúscula 0.85, 93,143; piso 0.93, 48,043; techo 0.92, 23,533; *windowpane 0.77, 19,653; auricular televisivo 0.98, 13,110 | 13.6 *s, 9.1 *s, 8.5 *s |
| #muro | de base 0.88, 88,374; piso 0.94, 48,724; techo 0.93, 21,300; *windowpane 0.81, 22,021; auricular televisivo 0.94, 14,046 | 14.2 *s, 12.5 *s, 7.9 *s |

Tampoco la categoría superior del modelo para cualquier píxel era *`person`, así que la mujer en el cuadro cogía ninguna máscara.
*`unicorn`, El cual *ADE20K no nombra, cogía nada. El acuerdo de la #muro con el *transpose  #muro, *transposed atrás, era *IoU 0.31 (minúsculo) y
0.32 (base). Aquello está grabado pero no aguantado a un piso: una escena *parser etiqueta una sala girada en su
lado de manera diferente. El mapeo de coordenada estuvo comprobado en una manera diferente. El mismo día, del
árbol de fuente, cada punto de asistencia corrió en *`000000000139`, *`000000000632` (un dormitorio, 640 *x 483) y
*`000000000724` (una calle, 375 *x 500) con todo 150 #sello pidieron. Cada píxel estuvo poseído exactamente una vez,
y el mapa de #sello *equalled *`transformers`' *`post_process_semantic_segmentation` en el cuadro'
medida en cada píxel. Minúsculo corrió en el *RTX 4070, base en el *RTX 5070 *Ti, y minúsculo en *cpu para la
calle. Una llamada tibia tomó 41 a 58 *ms en el *GPUs y aproximadamente 1 *s en *cpu, en una cumbre de 931 *MiB (minúsculo)
y 1,163 *MiB (base). Dibujado sobre los
cuadros, la tierra de máscaras en las #muro, pisos, ventanas, camas, carretera, cielo y árboles. Los cuadros son
COCO imágenes  bajo la COCO condiciones de uso, y ninguno está cometido. No comparado: paridad con
*mmsegmentation  inferencia propia; calidad de máscara contra un *ADE20K tono de respuesta; *fp16.

***UperNet *ConvNeXt Minúsculo como un *ONNX *graph: un control de viabilidad, 2026-12-06.** Nada *ONNX barcos,
y ningún navegador *runtime estuvo construido; ejecución de navegador es
[#1587*](https://github.com/Robomous/VisionSet/issues/1587) es. El punto de asistencia estuvo exportado en *CPU en
un *throwaway entorno (*onnx 1.23.2, *onnxruntime 1.29.0, *onnxscript 0.7.2, las versiones
*`uv.lock` alfileres). Observaciones sólo:

- *`torch.onnx.export` Con *`dynamo=True` obró: *opset 20, un 238 MB *fp32 *graph con dato externo,
  un fijo 1 *x 3 *x 512 *x 512 entrada y operadores sencillos (*`Conv`, *`LayerNormalization`, *`Gelu`,
  *`Resize`, *`AveragePool`, *`MatMul`). El legado *TorchScript el exportador fallado en la pirámide
  *pooling módulo  *`adaptive_avg_pool2d`, de quién 3- y salidasde6 celdas no dividen la característicade16
  celdas mapa.
- En el *CPU proveedor de ejecución, contra *PyTorch *fp32 en las tres fotografías encima, el más grandes
  *logit la diferencia era 5.3*e-5, y el mapa de #sello en la medida del cuadro acordado en cada píxel. Un
  pase de delantero tomó 1.1 *s.
- El *graph  la salida es el lleno 150 *x 512 *x 512 *logit tensor, 157 MB de *float32 por cuadro.
  Un puerto de navegador querría el *argmax, o un más pequeño *logit mapa, en el *graph. *fp16, *quantization,
  *WebGPU y *`onnxruntime-web` no fue probado.

**Detección-basó seguir con D-FINO, 2026-12-07.** *`scripts/verify_real_tracking.py` Corrió
*`ustc-community/dfine-small-coco` en *`f79e65b5` (apache-2.0, COCO-único) sobre un ocho-marco
440 *x 300 clip *panned a través de *`coffee.png` (*scikit-imagen, *CC0, *SHA-256 *`cc02f8ca…`), la ventana
que mueve 20 píxeles un marco, con #puesto 6 repitiendo #puesto 3  bytes.  Corrió en *cpu y *cuda
(un *RTX 4070), Pitón 3.13.12, linterna 2.15.0+*cu132, transformadores 5.26.0, de una fuente *checkout,
con *`iou_threshold` 0.3, *`max_gap` 1 y un piso de 0.5:

```bash
python scripts/verify_real_tracking.py --photo coffee.png \
    --photo-licence "CC0, Rachel Michetti, scikit-image" --phrase cup --out evidence --devices cpu,cuda
```

Ambos aparatos pasaron cada control. Las tres limas descargadas y verificó. Uno *`cup` la pista
cubrió todo ocho #puesto, su caja que mueve de *x 170.4 a *x 30.6 con la cacerola, en confianza
0.54 a 0.89. #Puesto 3 y 6 era una ventaja con dos ocurrencias, dos caja *ids y la misma caja.
Dos propuestas sobre la misma gama eran iguales, *ids incluyó. Aceptando escribió ocho #sello y uno
siguen con ocho observaciones, y aceptando otra vez escribió nada. Una propuesta tomó 2.9 *s y entonces
0.8 *s en *cpu, y 1.3 *s y entonces 0.1 *s en *cuda. El detector también contestó un segundo, caja más corta
en la misma copa en seis marcos, el cual acaecía una segunda pista : la asociación no suprime
duplicados. Ningún tono de respuesta estuvo utilizado, así que esto prueba el *workflow, la identidad de ocurrencia y
el determinismo. No prueba siguiendo calidad.

***RTMPose Detrás D-FINO en fotografías, 2026-12-07.** *`verify_real_inference.py --models rtmpose-m
--devices cpu,cuda` Corrió de una rueda construida de este cambio, en un entorno fresco con un vacío
*Hugging Cara *cache y #ninguno pesos de pose encima disco, encima dos fotografías de personas (*Ultralytics ventajas
de muestra: *`zidane.jpg`, 1280 *x 720, y *`bus.jpg`) y su *transposes. D-FINO pequeño pedido
*`person`, y *RTMPose-*m @ *`1a921cb472a6` estimó cada caja. El *ONNX la lima estuvo descargada de
*`https://models.robomous.ai/models/rtmpose-m-coco-256x192/1a921cb472a6/` y su *SHA-256, leído
con *`sha256sum`, emparejó el manifestar. *ONNX *Runtime 1.29.0 corrió él de *`onnxruntime-gpu[cuda,cudnn]`,
en el *CPU proveedor para *`cpu` y en un *RTX 5070 *Ti y un *RTX 4070 para *`cuda`. Encima *`zidane.jpg`
cada aparato propuso tres personas en la fotografía y uno en el *transpose, y en *`bus.jpg`
cinco y dos. Todo cuatro poses del primer y todo siete del segundo estuvo aceptado, liberado y
verificó. El guión no exporta; las exportaciones están probadas en *`test_coco_keypoints.py` y
*`test_yolo_pose.py`. El *CUDA las carreras no fueron comparadas contra un tono de respuesta, y un *CPU la complexión
instalada sólo estuvo rechazado en *`cuda` con *`INFERENCE_DEVICE_UNAVAILABLE` en una carrera más temprana del mismo
 guión. El detector encontrado menos personas en un *transpose, así que las dos orientaciones' las juntas no
fueron comparadas uno a un.

**Qué esto no verifica.** Calidad de detección: *Grounding DINO corrió encima una fotografía y una
frase, *RF-*DETR encima cinco fotografías, D-FINOS encima tres, *OWLv2 y BÚHO-*ViT encima tres; *RF-*DETR-*Seg es y *UperNet  las máscaras estuvieron comprobadas contra el poste propio de
la biblioteca-procesando, no contra un tono de respuesta, y *SigLIP 2  las etiquetas estuvieron comprobadas para consistencia, no para retirar. Siguiendo corrió encima uno *panned fotografía sin tono de respuesta, así que no seguir métrico estuvo medido. También *unverified: *fp16 (excepto *RF-*DETR es y
*RF-*DETR-*Seg *nano es), *`mps`, el punto de asistencia más grande de cada familia, un real *hosted HTTP
*endpoint, *WebGPU más allá uno *NVIDIA adaptador, y *MobileSAM y
*EfficientViT-SAM-*L0 en el navegador. Una carrera más temprana encontrada una falta en una prueba. En
*`browserSuggestion.spec.ts`, el almacenamiento-escenario de negativa esperado para un exacto "A punto", pero un modelo
mantuvo sólo para los espectáculos de sesión "A punto, no salvados". #Ci *skips que lima, así que el fallo había ido
inadvertido. El *spec está fijado (#1427).

## Qué una conexión no es

No es ** un *credential tienda**. Una conexión de HTTP nombra la variable de entorno que aguanta su
*credential y nunca el *credential él - ver [Autenticando a un
*endpoint](#authenticating-to-an-endpoint).

No es ** un corredor de modelo**. Esta capa sabe la configuración; corriendo un modelo es un adaptador
trabajo, y el *kernel importaciones ninguna inferencia *stack en absoluto. Una conexión puede ser configurada en una
máquina que podría no posiblemente corrido él - cuál es exactamente qué  quieres cuándo la cosa que carreras
 es a algún lugar más.

## Eliminando un destruye una configuración, no obrar

Las anotaciones graban el modelo que les produjo por **copiar** su identidad a la #sello cuándo
 está escrito. Nada *anywhere controles un claves atrás a una fila de conexión. Así que eliminando un es un
normal eliminar sin *cascade y ninguna puerta de confirmación: las anotaciones mantienen su modelo
*provenance, y sólo esta configuración está sacada. Aquellos controles para cada fase de un *composite
#sello: la identidad de cada fase está copiada al récord, así que sacando un detector es o un
*segmenter  la conexión deja la cuenta de la #sello de él intacto.

Aquello es también por qué una conexión tiene no *lifecycle para hablar de -  es una forma  alguien llenado en, y
el remedio para un incorrecto uno es para  editarlo o hacer otro.

## La página de Modelos

Las conexiones viven detrás de **Modelos** en el raíl, junto a Proyectos, en *`/models`; la
alocución la página tuvo antes de que  estuvo nombrado para qué  lista, *`/inference`, redirige allí.  Es
un destinodenivel superior  más que algo dentro de un proyecto porque una conexión pertenece al
 **workspace*: no lleva ningún proyecto *id, y cada usos de proyecto igual unos. La entrada está
nombrada para el sustantivo los catálogos de página - los modelos un *workspace puede correr - más que para uno
utiliza de ellos, porque la misma lista sirve el editor es sugiere herramienta, *pre-marcaje, y cualquier cosa
pide luego.

Un *workspace con ninguno dice así que (un *cached el modelo está listado una vez conectado) y ofrece una cosa -
el *toolbar  **Nuevo** (modelo *Nuevo nombrado*), el cual abre el diálogo.  Abre en los modelos esta
instalación puede correr, porque el modelo es la decisión . El navegador crea **conexiones** locales sólo - pesos estas
descargas de máquina y carreras - tan no hay ningún cambio a dónde  corre. Una **conexión** remota (el
*`http` clase, un *endpoint que respuestas *VisionSet  contrato de inferencia) es todavía hecho a través del
*API y el CLI, y uno aquello existe es todavía editado en este diálogo, en su *endpoint forma. La clase
no es editable, así que #ninguno ofertas de forma para  cambiarlo. Qué un campo significa allende su #sello es en un *info carta
junto a la #sello más que en una línea bajo el campo, y donde el significado depende en el
valor - el modelo, el aparato, la precisión - la carta dice la corriente un.

- **Local** abre en un modelo ofrecido, un *`cpu` aparato y *`fp32` precisión. Los modelos son una
  lista  de elecciones, uno rema cada cual: el *hub  marca, el modelo *id, una reseña **Pendiente tranquila** o
  ***Unreviewed** placa en una entrada el proyecto no ha admitido (su razón encima cerca), un ***Gated** placa en una entrada
  cuyos pesos tienen que ser pedidos, y uno tacha en qué  es para. Qué los controles de lista
  pertenece a *esta instalación* más que a esta emisión: cada #motor instalada declara
  los puntos de asistencia  ofrece por nombre, la forma pide el servidor para ellos, y una #motor alguien
  *`pip`-instalado está ofrecido aquí sin este repositorio que conoce  existe. Cada entrada lleva
  su [*admission](architecture/backend/model-admission.md) veredicto en el cable (*`admission`:
  *`state` y *`reason`). Unas **estancias** de entrada negadas en la lista, inutilizado, con su razón; la forma
  nunca abre en una entrada que no es admitido; y una conexión que ya existe nunca es
  tocado por un veredicto. La admisión es su razón propia , junto al *runtime decisión, y nunca es
  leído tan si el modelo contesta una cuestión. El *headings es
  las capacidades - *clic — de Segmento para enmascarar*, *Detectar — describir en texto* - porque una #motor dice
  que cuáles cuestionan sus respuestas de modelo y nunca cómo aquella cuestión está nombrada encima pantalla. Cada entrada
  lleva su *id, su línea, las tareas  contesta #sello tan tranquilas, el cometer la #motor que ofertas
   clavó, y el *id de aquella #motor - un punto de asistencia que sirve dos tareas es una elección  bajo cada tarea está encabezando; y lo que el *cache controles y conjunto-arriba  *fetch (*`weights_cache`, *`bytes_needed`):
  *En el compartido *cache *· 0 *B para descargar* como placa tranquila, parcial, *unconfirmed, averiado o ausente como
  *muted palabras, nada si el servidor no puede mirar, de uno listando. Eligiendo una entrada graba su
  #motor en la conexión, sin control de su propio. La lista es una  para para el teclado y los tonos de flecha mueven
  la elección, botones tan radiofónicos hacen. Pasado seis modelos una búsqueda angosta él por modelo *id, y con
  dos tareas o más una **Tarea** *dropdown lo angosta a una tarea  *headings; una entrada
  que declara ninguna tarea es debajo *Todas las  tareas* sólo. Los filtros nunca mueven la elección: una elección escondida, o una
  lista dejó vacía, está dicho con **filtros Claros**. Evasión *empties la búsqueda antes de cerrar el
Diálogo; cada inicios inaugurales *unfiltered. **Modelo hecho de encargo...** Es la última fila y revela el modelo libre
  *id y campos de revisión: las guías de lista, no restringe, y cualquier modelo esta complexión tiene un
  adaptador para restos *typeable. Un modelo hecho de encargo No graba ninguna #motor - nadie ofreció él - y está
  servido por *whichever la #motor instalada declara el familiar su descargado *config nombres. Bajo la
  lista, encima una línea, el **Nombre** junto al **Aparato** (*CPU, *CUDA, Manzana *GPU) y **la precisión**
  selecciona; la precisión sigue el aparato, porque la precisión media aplica encima *CUDA sólo - tan
  eligiendo Manzana *GPU hojas *`fp32` como la precisión única ofreció. Uno tacha por encima de los botones dice
  qué creando  comete a: aquello  descarga nada, qué *fetching el par escogido costaría
  , y - para un *gated entrada - que el acceso tiene que ser
  pedido primero, con un enlace a la página donde  es, leído mientras escogiendo. Si esta máquina  *runtime no lo puede leer la medida no es asomada, y la forma dice por qué, en las
  palabras propias del servidor. ** se queda utilizable**: creando una conexión descarga nada.
- **Remoto**, cuándo un existiendo un está editado, pide el *endpoint *URL, el modelo *id y revisión el *endpoint carreras y,
  opcionalmente, el ***Credential variables** - el nombre de una variable de entorno que aguanta el
  *endpoint  *credential, nunca el secreto él, el cual el campo  *info la carta dice. El modelo *id
  está escrito más que escogido: la lista es lo que  esta máquina puede cargar, y un *endpoint corre
  cualquier cosa alguien más  carreras de servidor. **Prueba *endpoint** en la carta de la fila pide
  el *endpoint qué  contesta, y las #sello de la fila dicen qué volvió.

**El nombre sigue el modelo.** Una conexión nueva está nombrada después del modelo escogido *id  último
segmento, caso más bajo - *`facebook/sam2.1-hiera-base-plus` acaece *`sam2.1-hiera-base-plus` - hasta que
alguien escribe un nombre de su propio, después de que cuál  se queda el suyo. Los nombres son únicos en el *workspace
ignorando caso; un nombre otra conexión ya tiene está dicho bajo el campo y los controles **Crean**
atrás, y la negativa propia del servidor de un enfrentamiento todavía *renders tan prosa.

Porque aquella lista es una petición  más que una constante, el campo de modelo tiene cuatro estados y dice
cuál  es en. Mientras la respuesta es en vuelo dice que está leyendo y asoma nada más
allí. Una negativa es
*rendered tan prosa, en las palabras propias del servidor, con otro intento junto a él. Una instalación que
ofrece nada por nombre está invitado para instalar una #motor más que asomado una lista vacía. Aquellos últimos
dos dejan el modelo libre *id y campos de revisión encima pantalla, porque un modelo *id escrito a mano necesita
ninguna lista en absoluto - un catalogar aquello no podría ser leído es ninguna razón para parar un ser de conexión
configuró.

La página es un lleno-*bleed mesa, como la lista de Proyectos: una banda de encabezamiento con el nombre de la página, un *toolbar banda con los filtros
y, en su fin, **Nuevo** con un plus (modelo *Nuevo nombrado*), y una verja que corre borde al borde con uno rema por
conexión - una conexión que sirve dos capacidades es una fila , no dos. Sus columnas, cada nombrados
con un icono y una palabra: **Modelo**, el nombre de la conexión; **Pesos**, *`model @ revision` encima uno
tacha detrás del logotipo de donde los pesos provenidos, la revisión siendo la parte  la columna a escasa
da arriba - *Hugging la marca propia de la cara para un *hub punto de asistencia, una llave inglesa azul para el usuario  propio, el
*Robomous jefa de robot para el registro, cada nombrado para un lector de pantalla por
su palabra sencilla (***Hugging Cara**, **Personalizado**, ***Robomous**), el cual la** fila de Origen de **la capa y el
filtro de Origen dice en lleno; **Qué él **, uno #sello tranquila por *ofrecer* la conexión declara, en las palabras de una
persona - **Detectar de palabras**, **Segmento de un clic** - una tarea y el puntual  está pedido
con, totalidad leída del servidor  *`offers`, nunca una tarea *paired con otra oferta  puntual, y un
valor esta complexión no tiene ninguna palabra para imprimido como  llegó; encima uno tacha aquello se apaga fuera en su
borde cuándo allí es más de apto, todo de ellos en la celda  *tooltip. Una conexión cuyas ofertas
el servidor no ha declarado todavía cae atrás a sus capacidades y qué  escribe
(*Sugiere de clics*, *escribe cajas o polígonos*); **Carreras encima**, en uno tacha -
*`Local · cuda · fp16`, o *`HTTP · models.example` con el *endpoint  anfitrión; **Estatal**, como palabra -
**Listo** o **No poner arriba** - junto a un color, nunca como pintar sólo; y un galón que dice
la fila abre. Una celda con nada para decir espectáculos una pizca: una conexión cuyos pesos no han sido
descargados declara ninguna capacidad todavía, porque lo que unas respuestas de modelo está leída fuera de su propios *config.
La barra de estado dice cuántas conexiones allí son - *2 de 4 modelos* mientras un filtro les angosta
- cuántos de aquellos está a punto, y cuántos no son poner arriba.

Al final del *toolbar, antes de un *hairline y **Nuevo**, sentar las herramientas de la banda como iconos tranquilos
(*`DESIGN.md`, *herramientas de Banda*). **El filtro** abre un *searchable carta de las dimensiones el *workspace
varía encima - **Origen**, **Tarea**, **Puntual**, **Carreras** (locales o HTTP), **Estado** (listo o no poner arriba) -
cada cual con el icono de su columna y, una vez escogido, su valor; escogiendo una listas sus valores en la misma
carta, en **Todo** hasta que alguien escoge, y unos regresos de elección a las dimensiones tan  combinan: una
fila está asomada sólo mientras  contesta cada valor escogido, y el icono cuenta cuántos está escogido. Unas ofertas de filtro sólo los valores en la página, nombrado en las palabras de
una persona donde esta complexión les conoce e imprimido crudo donde él  no; y una dimensión en qué
cada conexión acuerda no es ofrecido en absoluto, porque una elección que espectáculos las mismas
 filas es un control  en un estado inútil. Una conexión aquello no ha declarado ninguna
capacidad contesta **Todo** sólo. Mientras cualquier cosa está escogida los fines de carta  con **Claro**, el cual pone cada filtro atrás,
y la barra de estado dice cuántas filas la elección dejó de cuántos  hay; un resultado vacío dice
*nada aquí empareja el filtro* en el sitio de la verja - dónde *Conectar unos estands* de modelo - con **filtros Claros** debajo lo, e invita nada más,
porque cada elección encima la oferta es una  algunas respuestas de fila, así que qué dejados nada es la combinación .
Encima veinte conexiones el *toolbar también crece una búsqueda, un icono que desdobla a un campo, el cual
empareja una subcadena de nombre.

**Una fila está leída; su capa es donde un modelo está dirigido.** La celda Estatal de la fila es la palabra del
 estado o, mientras una descarga o unas carreras de control, el corridos él - su nombre, sus cantidades y una barra - en
el ancho de la celda, así que una carrera que empieza o el final mueve nada más en la verja; un corrido que fallado
añade nota a escasa junto a la palabra (*la descarga fallada*), uno no pone arriba dice lo que el compartido *cache
controles y conjunto-arriba  *fetch, y la fila nunca crece una línea. Pulsando una
fila abre la capa de **el modelo**, sobre la página del derecho y tan ancho como  arrastras su borde
izquierdo. Una barra esbelta a lo largo de su copa lo cierra, paseos al modelo anterior o próximo (***K** / ***J**) y
dice donde esto uno sienta entre las filas asomadas, y lleva cada acción la conexión declara como
un botón de icono nombrado por su *tooltip, el cual también dice lo que la acción hace. Bajo la barra el modelo
lee como página: su nombre, sus pesos detrás del logotipo del origen, entonces sus haciendas un por fila -
estatal, pesos, revisión, origen, donde  corre, el *endpoint, el *credential  variable, cada
capacidad. Qué una prensa dice - una carrera, un fallo y su remedio, el *endpoint  respuesta - es una línea en
una #tira entre la barra y la página.

Una conexión local que no es poner arriba dice en sus **Pesos** reman qué *fetching les costaría -
**N *GB para descargar a través de #M limas*, menos cualquier cosa el compartido *cache ya aguanta - la misma medida
leída los espectáculos de forma antes de un confirmar, pidió sólo mientras  hay algo a *fetch, y pesos
**de Descarga de las ofertas**, el cual lanza el trabajo de fondo describió encima. Dónde el *cache ya
aguanta la totalidad *snapshot la fila dice tan y el botón es **Puso arriba del compartido *cache**, el cual
transfiere nada; dónde un control de integridad daño encontrado  es **Reparación  averió limas**, el cual envía
la descarga con *`repair=true`; una conexión lista cuyo *cache es ya no *`available` lee
**Necesidades *setup** y las ofertas **Pusieron arriba otra vez**. Ve [el compartido *cache *status](#is-it-usable-now-the-shared-cache-status). Los espectáculos de carrera en la capa y en la fila inmediatamente, y la capa dice que corre en
el servidor, así que cerrando la capa o dejando la página no lo para; los turnos estatales **A punto**
cuándo las llegadas de trabajo, sin un *reload. Una conexión que es ya a punto ofrece dos controles
en cambio - **Control para limas desaparecidas**, el cual es la misma petición  *re-corrido, y **limas de Control son
*undamaged**, el cual lee cada byte - cada cual *tooltip diciendo lo que su control prueba; la mesa encima
es qué les separa. Una máquina que no puede correr un modelo todavía asoma los controles, y la línea de medida o
las respuestas de prensa con el *runtime  negativa - un control que desaparecido tomaría el remedio con
él. Mientras cualquier carrera es en marcha cada otro control sobre las limas es *withheld - quietos
*focusable, su *tooltip refrán por qué - y el corriendo un nombres qué está pasando, para la razón encima:  obran encima uno *cache, y la carrera está leída de la
conexión, así que un tabulador que empezó nada lo asoma demasiado. Unas ofertas de conexión del HTTP **Prueban
*endpoint**, y su respuesta está dicha en la #tira - fresco cada vez, nunca almacenó.

Una descarga fallada deja la conexión en **No poner arriba**, porque los pesos llegan o ellos  no,
y la capa dice qué pasado en las palabras propias del trabajo con qué para hacer aproximadamente lo; el botón
acaece ***Retry descarga**, la misma acción. Unas hojas *de* control de integridad falladas él en **No poner
arriba** para una razón diferente - la conexión estuvo #estar abajo antes del trabajo dijo tan, y nada
estuvo sacado del compartido *cache. Las limas desaparecidas son *fetched por la misma descarga; averió las limas
necesitan un [*repair](#repairing-damaged-files), el cual la página no ofrece todavía - la descarga
 asoma residuos con el veredicto de daño hasta que uno ha corrido de la terminal, un *MCP herramienta o el
HTTP *API. **Edita** y **Eliminar** sentar en el inicio de la barra, aparte de las acciones que puestos un
modelo arriba.

Editando no ofrece para cambiar la clase, porque la clase no es editable. Salvando un editar aquello
mueve una conexión local a otro modelo o la revisión lo regresa a **No poner arriba** en sitio, con
**pesos de Descarga** como el paso próximo - las limas en el disco pertenecen al modelo  señalaba
en antes de que. Eliminando pide una vez y dice exactamente qué  destruye: *las anotaciones mantienen su modelo
*provenance; sólo esta configuración está sacada.*

**Logrado del editor, también.** Armando el editor es sugiere la herramienta sin conexión utilizable asoma
una #panel que nombra qué falta y la ofrenda **Puso arriba de una conexión**, el cual aterriza aquí. Nada
sobre aquellas fuerzas de flujo tú fuera del editor o pierde obra: la #panel es una explicación  con una
puerta, y la puerta es opcional - un anfitrión que cables ningún destino coge la explicación  y ningún
control.

*Ninguna conexión utilizable* cubre un caso más de él lee: un *workspace puede aguantar una conexión que
está configurado, descargado y corriendo, y todavía tener nada aquello puede contestar un clic, porque
el modelo  aguanta palabras de respuestas. La #panel dice cuál del dos  es - nada pone arriba, nada
descargó, o nada del derecho amable - y cada cual nombra una cosa diferente para hacer.

## En una terminal

```bash
visionset inference providers
visionset inference size some/model --revision abc123
visionset inference create local-detector \
    --type local --model some/model --revision abc123 --device cuda --precision fp16
# --device takes cpu, mps, cuda or cuda:N; --precision takes fp16 or fp32, and fp16 needs a cuda device
# providers lists the installed drivers and the models each offers by name; it opens no workspace
# --provider names the installed driver that serves it; omitted, the model's declared type decides
# --credential-env names the environment variable holding an http endpoint's credential; "" clears it
visionset inference list
visionset inference show local-detector --json
visionset inference update local-detector --revision def456
visionset inference download local-detector
visionset inference test-endpoint remote-detector
visionset inference delete local-detector --yes
```

*`size` Es el manda aquí aquello abre no *workspace:  pide sobre un modelo publicado más que
 sobre una fila configurada, así que  toma no *`--workspace`.

*`create` Imprime el nuevo *id en *stdout sólo. *`list` Ventajas con el *id, tan *`awk '{print $1}'` es
estable incluso para un nombre que aguanta interno *whitespace. Cada orden toma *`--json`, y el
documento  imprime es la misma forma el RESTO *API respuestas con.

Una conexión está dirigida por **nombre o *id** *wherever uno está tomado - los nombres son únicos en un
*workspace, comparados sin considerar a caso, tan *`local` y *`Local` no puede nombrar dos de ellos.

## Errores

| Estado | de código | Significa |
| --- | --- | --- |
| *`INFERENCE_CONNECTION_NOT_FOUND` | 404 | Ninguna conexión con aquel *id o nombre en este *workspace |
| *`INFERENCE_CONNECTION_NAME_TAKEN` | 409 | Otra conexión ya aguanta que nombre |
| *`INFERENCE_CONNECTION_NOT_DOWNLOADABLE` | 409 | Ya puesto arriba, una clase sin pesos de su propios, o una #motor grabada que declara ninguno -  contesta de a algún lugar esta máquina no mantiene ninguna lima para |
| *`INFERENCE_CONNECTION_NOT_CHECKABLE` | 409 | Una clase sin pesos de su propios, o pesos que no es aquí todavía - corrido *`download` |
| *`INFERENCE_CONNECTION_NOT_TESTABLE` | 409 | Una conexión local tiene no *endpoint para pedir |
| *`WEIGHTS_DAMAGED` | 409 | *Cached las limas no emparejan lo que el *hub publicó. Nada estuvo sacado; el veredicto está grabado y la conexión estuvo abajo. El remedio es una descarga  con reparación |
| *`WEIGHTS_INCOMPLETE` | 409 | Un control de integridad encontrado archiva perder y ninguno averió; la conexión está #estar abajo y una descarga sencilla *fetches les. También un conjunto-arriba sin el *hub sobre un *snapshot el *cache controles parte única de, o ninguno de; nada cambió |
| *`WEIGHTS_UNVERIFIABLE` | 409 | Ningún digiere estuvo grabado y el *hub no podría ser leído; nada cambió. También un conjunto-arriba sin el *hub sobre *cached archiva nada en estas listas de máquina |
| *`INFERENCE_CONNECTION_NOT_SET_UP` | 409 | Pedidos para pronosticar antes de que  estuvo puesto arriba - un local uno antes de *`download`, un *`http` uno antes de *`test-endpoint` - o un local uno cuyo *cached las limas faltan o ilegibles, el cual nombra *`download_weights` |
| *`INFERENCE_CONNECTION_INVALID` | 422 | Los parámetros no describen una conexión utilizable de aquel que incluye amable un *endpoint anfitrión o *credential variable el [anfitrión *policy](#which-hosts-an-endpoint-may-be) residuos, o un *malformed variable de póliza del operador |
| *`INVALID_NAME` | 422 | El nombre es espacio  una vez desnudó |
| *`UNSUPPORTED_PROMPT` | 422 | El modelo no contesta aquella manera de pedir |
| *`PROMPT_POINT_OUT_OF_BOUNDS` | 422 | Un sugerir caídas de punto fuera de la ventaja, o una propagación *keyframe la caja no tiene ninguna área en su marco; el mensaje nombra la coordenada y la medida |
| *`LOCAL_INFERENCE_UNAVAILABLE` | 500 | Una #programa soportada cuya inferencia *runtime no es instalado; el mensaje lleva el *reinstall orden |
| *`UNSUPPORTED_PLATFORM` *· *`UNSUPPORTED_RUNTIME_VERSION` *· *`BROKEN_RUNTIME_DEPENDENCY` *· *`INFERENCE_SECURITY_RESTRICTED` *· *`INFERENCE_DEVICE_UNAVAILABLE` | 500 | El *runtime la evaluación rechazada antes de cualquier descarga, carga o trabajo; ve [Corriendo un modelo *here](#checked-before-anything-costs). Cada cual lleva estructuró detalles |
| *`INFERENCE_CONNECTION_NOT_RUNNABLE` | 500 | Nada instalado aquí corre que conexión - una familia de modelo ninguna #motor instalada sirve; un proveedor grabado que no es instalado aquí; o uno aquello no sirve el familiar el descargado *config declara. El mensaje nombra qué está servido o instalado en cambio |
| *`INFERENCE_OUT_OF_MEMORY` | 500 | El aparato corrió fuera de la memoria que carga o corriendo el modelo; el mensaje nombra el aparato y qué para hacer aproximadamente él |
| *`INFERENCE_ENDPOINT_UNAVAILABLE` | 502 | El *endpoint nombrado por un *`http` la conexión no podría ser lograda, no contestó en tiempo, o contestado fuera del contrato - o la variable de entorno los nombres de conexión para su *credential no es poner donde *VisionSet carreras, o el [anfitriones *policy](#which-hosts-an-endpoint-may-be) residuos el *endpoint o la variable, cada rechazado antes de que cualquier cosa está enviada; el mensaje lo nombra y qué pasado |

El 5*xx las filas son afecciones  de la *máquina* o del *otro fin* más que de la petición.
El *runtime negativas y *`INFERENCE_CONNECTION_NOT_RUNNABLE` nunca tener éxito hasta que
alguien cambia la máquina, la conexión o el instalar; *`INFERENCE_OUT_OF_MEMORY` puede tener éxito en un *retry, pero sólo después de que tú
gratis el aparato o escoger un modelo más pequeño; *`INFERENCE_ENDPOINT_UNAVAILABLE` es un 502 porque este
programa y la petición eran bien y el río arriba no contestó. Cada uno de ellos expone su mensaje
propio, porque el mensaje es el remedio .
