# Inferencia

[*`src/visionset/inference/`](../../../../src/visionset/inference/) Es la raíz
de composición para modelos: una fila de configuración en, un corriendo *`ModelProvider` fuera.

## Por qué  es su envase propio

Corriendo un modelo significa linterna y transformadores, y el *kernel puede importar tampoco -
el puerto describe un protocolo, y el *kernel se tiene que quedar *implementable en una
máquina que no podría correr cualquier cosa. Así que el código que turnos una fila a un modelo
de correr no puede vivir en el *kernel. No tiene que vivir en un envase de entrega tampoco:
el CLI, el *API y un trabajador de fondo todos lo necesitan, y movimientos de lógica compartida
*abajo*, nunca de lado. Un envase por encima del *kernel y junto a *`formats`, *`wire`
y *`jobs` es el sitio único dejó.

## La resolución es dos pasos

```mermaid
flowchart LR
    Conn["InferenceConnection\na row somebody wrote"]
    Kind{"connection kind"}
    Cfg["the downloaded config\nmodel_type"]
    Rec["the endpoint's recorded family"]
    Prov{"provider_id recorded?"}
    Fam["driver that serves the family"]
    Named["the recorded driver\nrefused if it does not serve the family"]
    Refuse["refused: no adapter"]
    Drivers["sam, grounding-dino, owl, rf-detr, dfine\nupernet, siglip, rtmpose, stub, http"]

    Conn --> Kind
    Kind -->|local| Cfg
    Kind -->|http| Rec
    Cfg --> Prov
    Rec --> Prov
    Prov -->|yes| Named
    Prov -->|no| Fam
    Fam -->|none serves it| Refuse
    Fam --> Drivers
    Named --> Drivers
```

La familia proviene el *config encima disco para una conexión local y de qué el *endpoint era
último pedido un *`http` un. Una #motor grabada en la conexión bate un derivado uno; la familia
está derivada sólo cuándo ninguno estuvo grabado. Qué la #motor entonces las respuestas es su declaró ofertas:
un texto o clase-detector de lista, un punto o boxear *segmenter, un *classifier, un semántico *segmenter o una
caja-estimador de pose apuntada.

**Las #motor están descubiertas a través del *`visionset.providers` entrada-grupo de punto**,
como *importers y los exportadores son a través de *`visionset.formats`. Qué las cosechas de grupo
es un *`Provider` descriptor -  declara las familias  sirve y construye un
corredor cuándo pedido - más que algo aguantando pesos, el cual es lo que  marcas él
*registrable en absoluto: un adaptador que lleva un modelo, un aparato y una precisión tiene
nada para ser *instantiated *de* antes de que una conexión existe.

La conexión se queda el registro de qué puede ser corrido - una fila que nombra una clase, un
modelo y donde  corre - y el descubrimiento sólo suministra la resolución de mesa de la #motor
consulta. Instalando una #motor *fetches nada y carga nada, así que un *workspace
no puede adquirir la capacidad de pronosticar a través de un no relacionado *`pip install`, el cual es
lo que  "*VisionSet nunca descarga un modelo en su propio" existe para impedir.

La clase de la conexión dice *dónde*; el modelo  propio *config dice *qué familia*.
Un familiar esta complexión no sirve está rechazado más que adivinado en - un *fallback
respuestas en el vocabulario del adaptador incorrecto, el cual es una frase segura  sobre un
modelo el usuario no tiene.

## Un hecho, dos lecturas, un módulo

Cada #motor declara las familias  sirve **y** lo que cada uno puede ser pedido
 **y qué  contesta en**, en un mapeo, porque  son el mismo hecho
leídos varios tiempo: qué #motor puede correr este modelo, el cual apunta una visita lo
puede enviar, y qué formas una respuesta puede llegar como.  Son uno  *declaration más que
 un conjunto y un mapa junto a él, así que un adaptador y su capacidad son uno edita - un
familiar una #motor servida sin declarar qué  toma correría bien y declarar
nada, y cada cliente que filtros en el *declaration  pararía ofrecer lo.

El vocabulario él es el *kernel es (*`ModelCapability`) y el mapeo no es:
qué una herramienta puede pedir es una palabra de ámbito, mientras qué *`model_type` valores esta
instalación sirve es un hecho sobre las #motor  ha instalado, el cual el *kernel
tiene ninguna vista de.

## La compatibilidad es una relación  sobre ofertas

Qué unas respuestas familiares es un *tuple de **ofertas** - *`(task, prompt, produces, modality)`,
cada indivisibles ([el *decision](../decisions/a-model-is-offered-as-tuples-never-as-sets.md)).
El *kernel posee la relación, *`compatible_offers(family, question)`, y cada tarea,
puntual o lista de forma es una proyección  de su respuesta:

```mermaid
flowchart LR
    D["Driver declaration<br/>families: ServedFamily(offers)"] --> R
    H["http endpoint<br/>capability or offers, negotiated"] -->|recorded as the family| D
    R["kernel: compatible_offers"] --> P["Projections<br/>tasks, prompts, shapes"]
```

| Capa | Donde | Qué  posee |
| --- | --- | --- |
| Oferta y mesa de tarea | *`kernel/domain/offers.py` | *`ServedCapability`, *`TASK_GEOMETRIES`, el solos-Relación de |
| adaptador puntual | *`kernel/domain/compatibility.py` | *`CompatibilityQuestion`, *`compatible_offers`, *`shapes_of` |
| Proyecciones | *`inference/families.py` | *`offers_of`, *`capabilities_of`, *`produces_of(..., prompt=)` - leer uno axial de la relación, nunca *paired atrás |

*Runtime, los pesos y la admisión no son separar de la relación. Cada cual está contestado por
el dueño él ya tenido - *`inference.runtime` para si esta máquina puede correr
el modelo, los pesos *cache para si  está aguantado, evidencia de admisión para
si un punto de asistencia está admitido - y una superficie que les asoma les lee junto a
las ofertas, nunca a ellos.

**Nada está almacenado y nada emigra.** Las ofertas están derivadas de la #motor
*declaration en tiempo leído. El hecho grabado  dependen encima es la columna que
ya existió: *`model_family`, el cual para una conexión local es el *config
*`model_type` (capacitado por su arquitectura donde una #motor sirve uno encabeza del tipo, ve
[*`providers.md`](providers.md)) y para un *`http` la conexión es lo que  el *endpoint declarado - una
capacidad nombra tan antes, o la ortografía canónica de un conjunto de oferta negociado,
el cual el *`http` la #motor lee atrás. Cada fila escrita antes de las ofertas existieron lee
tan  hizo.

## La familia está grabada, no sólo resolvió

La resolución utilizó para pasar en cada complexión de proveedor y ser echado fuera. Una conexión
ahora almacena lo que su *config declarado, escrito cuándo las llegadas de descarga - el
primer momento la respuesta existe sin lograr una red, y la razón nada
está leído en creación *de conexión*.

**El *backfill para las filas más viejas es en la ruta leída, y aquello es un *layering hecho.**
Una migración sería la casa natural  y no puede ser uno: las migraciones corridas dentro del
*kernel, y el *kernel no puede importar este envase o dirigir el modelo *cache las
vidas de respuesta en. Tan *`with_families` llena una fila en en el primer leído de él, de
limas ya en el disco, una vez - una fila que tiene una respuesta nunca es pedida otra vez,
incluyendo cuándo la respuesta es "el *config declaró nada". Una complexión sin el
*runtime graba nada más que grabar que  encontró nada,
porque una complexión que puede no el cariz no ha mirado. Cada superficie lee una conexión a través de
*`read_connections`, el cual aplica este *backfill y reúne las carreras más tardías y el *cache estado,
así que RESTO, el CLI y *MCP publicar el mismo documento.

## Importando este envase importa nada pesado

Cada remisión a linterna, transformadores, acelera y *huggingface_*hub es dentro de una
función. El *runtime es un *default dependencia de la distribución
([el *decision](../decisions/local-inference-ships-by-default-and-is-assessed-before-it-runs.md)),
pero  es todavía nunca cargado hasta un modelo local está pedido: unos inicios de servidor, unas huevas de trabajador y estas importaciones
de módulo sin él, y
[*`tests/architecture/test_optional_runtime.py`](../../../../tests/architecture/test_optional_runtime.py)
prueba él en un intérprete fresco.

**Aquella prueba necesita un entorno donde las bibliotecas son de hecho instaladas.**
En una máquina sin ellos, "importando el producto linterna dejada fuera de *`sys.modules`"
es cierto cualquier cosa el código , así que los pases de aserción y dice nada. Único
*`inference-smoke` carreras él con el *runtime instalado; CI  *`python` trabajo *syncs sin él (el
*`sync-without-runtime` acción) para probar las obras de producto en una máquina que lo carece de. Las dos mitades de aquella matriz, y la
variable de entorno que mantiene el con-*runtime medio sincero, está descrito en
[*CONTRIBUTING](../../../../CONTRIBUTING.md#the-two-halves-of-the-inference-matrix).

El *`local-inference` el extra todavía existe, como un alias vacío así que la orden las
emisiones más viejas imprimieron mantiene obrar. Nada lo requiere y nada lo lee atrás.
*`_extra.py` Gira un desaparecido *runtime a una frase que lleva el *reinstall orden.

*ONNX *Runtime Es el *runtime aquello no es un *default dependencia.  Corre *RTMPose y proviene
 el optar-en *`onnx` extra (*`onnxruntime==1.29.0`), o como *`onnxruntime-gpu==1.29.0` para *CUDA.
Las dos complexiones instalan el mismo *`onnxruntime` módulo, tan *`_extra.onnx_runtime()` residuos con
*`BROKEN_RUNTIME_DEPENDENCY` cuándo ambos son presentes, y con *`LOCAL_INFERENCE_UNAVAILABLE` cuándo
tampoco es. La misma pruebadeintérprete fresco prueba que importando el *RTMPose #motor y las hojas
de tubería de la pose *`onnxruntime` fuera de *`sys.modules`. La puerta de linterna bajo carreras quietas primero para cada
*`local` conexión, *RTMPose  incluido.

## El *runtime puerta de compatibilidad

Un *default instala logra máquinas el *runtime nunca fue medido encima, así que "es
instalado" no es la cuestión. *`runtime.py` Contesta la cuestión que asuntos -
*poder este modelo, para esta tarea, en este aparato, corrido en esta máquina?* - En uno coloca,
y cada visita lo pide antes de que él  cualquier cosa aquellos costes.

```mermaid
flowchart TD
    Req["a local request
suggest, pre-label, download, size"]
    Tier{"require(): tier is modern?
platform, importable, torch 2.10+
not 2.14.x, transformers 5.17+"}
    Dev{"admit(): requested
device present?"}
    Safe{"revision publishes
safetensors weights?"}
    Go["download, load or enqueue"]
    Refuse["typed refusal with details
nothing downloaded, loaded or enqueued"]

    Req --> Tier
    Tier -->|no| Refuse
    Tier -->|yes| Dev
    Dev -->|no| Refuse
    Dev -->|yes| Safe
    Safe -->|no| Refuse
    Safe -->|yes| Go
```

- **El perfil lee *metadata, no módulos.** Las versiones provienen *`importlib.metadata`, así que
  edificio uno importa nada pesado; la biblioteca de variedad está importada sólo para pedir qué aparatos
  existen. La #programa es la intérprete  es, así que un *x86_64 Pitón debajo Rosetta es *profiled como un
  *Intel *Mac y el mensaje dice tan.
- **Cuatro *tiers, uno *runnable.** *`modern` (Linterna 2.10 o más nuevo, no 2.14.*x, con transformadores 5.17 o más nuevos) corre
  modelos. *`legacy` Es la linterna 2.2 / transformadores 4.57 *stack: reconocido así que la negativa lo puede nombrar,
  y rechazó. *`absent` Es ninguna linterna; *`unsupported` es cualquier cosa más, con la razón.
- **Descubrimiento de aparato es optar-en.** El *default el perfil no importa linterna y aparatos de informes
  como *`not_probed`. *`probe_devices()` Lo importa y enumera aparatos sin cargar un modelo,
  descargando cualquier cosa o abriendo un *workspace; sólo *`visionset inference providers
  --probe-devices` lo llama. Resto y *MCP nunca sonda ellos y llevar *`not_probed` a no ser que el
  proceso ya *probed. El resultado es el aditivo *`runtime.device_probe` (*`status`: *`not_probed`,
  *`probed`, *`no_accelerator`, *`runtime_not_installed`, *`unsupported_platform`, *`probe_failed`;
  *`runtime.devices` es *null en *`probe_failed`). El descubrimiento no es *readiness: *`admit()` y el
  no-*fallback la regla abajo es sin cambios.
- **Cada negativa es un *kernel error con un código.** *`LOCAL_INFERENCE_UNAVAILABLE` (Una #programa
  soportada cuyo *runtime falta) era ya allí; cinco es nuevo: *`UNSUPPORTED_PLATFORM`, *`UNSUPPORTED_RUNTIME_VERSION`, *`BROKEN_RUNTIME_DEPENDENCY`,
  *`INFERENCE_SECURITY_RESTRICTED` (por *tier, y para una revisión sin *safetensors pesos) y
  *`INFERENCE_DEVICE_UNAVAILABLE` (aparato). Un puntual un modelo no puede tomar estancias *`UNSUPPORTED_PROMPT`; una
  negativa para un familiar aquello no contesta unas esperas de tarea para el *multi-obra de adaptador de la tarea. Todos llevan igual estructuró detalles: #programa,
  arquitectura, Pitón, *runtime versiones, aparatos disponibles, modelo, revisión, tarea, aparato,
  razón, alternativas. Sus mensajes están publicados porque el mensaje es el remedio ; ve
  [error *codes](../../error-codes.md).
- **La misma respuesta, listó.** Resto *`GET /inference/providers`, *`visionset inference providers`
  y *MCP *`list_providers` regresar el perfil y, por familiar y por modelo comisariado, la decisión
Una carrera local cogería, así que un cliente ve una negativa antes de que  pide. Los aparatos están incluidos sólo
  después de una sonda.
- **No *fallback.** Un pedido *`cuda` o *`mps` aquello es ausente está rechazado; el *CPU está escogido sólo
  cuándo la conexión dice *`cpu`.
- **Por qué no el *kernel.** El *kernel mantiene sólo los tipos de error. Envase de necesidades de la compatibilidad
  *metadata y un registro de #motor instaladas, y no tiene que importar un marco.

## Dónde  sienta

*`visionset.inference` No puede importar *`visionset.server`, *`visionset.cli`,
*`visionset.mcp` o *`visionset.jobs`. El último no es *tidiness: la descarga
*handler importa *esto*, así que el revés cerraría un ciclo - y pondría el
pesado *runtime atrás en la ruta un trabajador toma en hueva.

El portuario él está aguantado a una regla más estrecha por
[*`tests/architecture/test_model_provider_port.py`](../../../../tests/architecture/test_model_provider_port.py):
*`kernel/ports/model_provider.py` puede importar el *kernel  ámbito propio y la
biblioteca estándar, y nada más. Una firma que nombra un *`Path` dice  hay un
*filesystem en común; uno nombrando un tensor dice  hay una biblioteca de variedad en común
. Tampoco sobrevive una red, y el puerto tiene que ser *implementable a través de
uno.

## Compartió pesos: controles, reparación y coordinación

Los pesos viven en el *runtime usuario  *Hugging Cara *cache (*`hub_cache.py`), compartido con
cada *workspace y con otras aplicaciones. *VisionSet Escribe nada dentro
 exceptúa a través de *`huggingface_hub` él, y mantiene sus récords propios en
*`visionset-meta/<cache key>/` junto a él: el publicado digiere (*`digests.py`), una
cerradura por *snapshot y el veredicto de daño (*`snapshot_guard.py`), cada cual *keyed por el
eficaz *cache, el repositorio y la revisión clavada. Por qué los pesos no son
*workspace el contenido es la decisión
[los pesos pertenecen al usuario, no el *workspace](../decisions/weights-belong-to-the-user-not-the-workspace.md).

```mermaid
flowchart LR
    Check["check_integrity\nread-only"]
    Verdict[("visionset-meta\ndamage verdict")]
    Plain["download_weights"]
    Repair["download_weights\nrepair=true"]
    Hub["hf_hub_download\nforce_download, damaged files only"]
    Load["provider resolution\nany workspace"]

    Check -->|damaged| Verdict
    Check -->|intact| Verdict
    Plain -->|re-reads recorded files| Verdict
    Repair --> Hub
    Hub -->|re-read, then clear| Verdict
    Verdict -->|refuses while damage stands| Load
```

- **Un control está leído-único.** *`integrity.verify_snapshot` Lee e informes;  es
  *`check_integrity` que récords un veredicto de daño, cae copias cargadas y está
  la conexión abajo. Averiado, incompleto y *unverifiable es errores distintos.
- **La reparación es explícita** y sienta en *`fetch_weights(repair=True)`, el ente la descarga de cada
  superficie ya acciones, así que  necesitó no acción nueva, puerta o tipo de trabajo:
  *`integrity.repair_snapshot` *re-*fetches exactamente las limas de fallar de aquel
  repositorio y revisión a través de la biblioteca  *`force_download` y les verifica
  antes de que el veredicto está aclarado.
- **Coordinación.** *`fetch_weights` Y *`check_integrity` aguantar el *snapshot  cerradura
  (*`flock`, o *`msvcrt` en Ventanas) para su enteros leídos o escribir, tan *VisionSet
  procesos *serialise por *snapshot; las cerraduras propias de la biblioteca cubren cada traslado.
  Otras aplicaciones en el *cache no es coordinado con, y el *docs decir tan.
- ***Residency Sigue el veredicto.** *`ProviderPool` Tonos un proveedor cargado en la identidad del
  récord de veredicto así como la conexión es, así que un veredicto o reparar
  escrito por cualquier proceso hace la petición próxima *re-resolver; el proceso que lo
  escribió también llamadas *`ProviderPool.evict`. Residuos de resolución con *`WeightsDamaged`
  mientras estands de daño.
- **No *lifecycle lo logra.** Eliminando una conexión, un proyecto o un *workspace
  tactos *workspace *metadata sólo.

## Disponibilidad: qué el compartido *cache controles ahora

*`setup_state` Es un *workspace  récord que lo puesto una conexión arriba;  puede no
también ser la respuesta a *es este utilizable ahora*, porque el *cache debajo  cambia
sin el *workspace. Aquella respuesta está computada en *`availability.py`, bajo cada
superficie, de evidencia local sólo: el artefacto de una revisión comisariada manifiesta
([*backend punto de asistencia *manifests](model-admission.md#backend-checkpoint-manifests)),
más la biblioteca  *cached listado del cometer (*`get_cached_repo_tree`, el
*`trees/<commit>.json` un *snapshot la descarga escribe), más el digiere *VisionSet
grabado, entonces la presencia de cada lima listada, con
un daño de estar veredicto *outranking ambos. Ninguna red, ningún escribir, ninguna cerradura.

```mermaid
flowchart LR
    Manifest[("inference/checkpoint_manifests
curated artifact manifest")]
    Tree[("trees/&lt;commit&gt;.json
library listing")]
    Digests[("visionset-meta
digest record")]
    Verdict[("visionset-meta
damage verdict")]
    Inventory["availability.snapshot_inventory"]
    Status["WeightsCache
available · unverified · incomplete · missing · damaged"]
    Wire["ConnectionOut.weights_cache
CuratedModelOut.weights_cache
REST · CLI · MCP · browser"]
    Setup["fetch_weights
pre- and post-condition"]

    Manifest --> Inventory
    Tree --> Inventory
    Digests --> Inventory
    Verdict --> Inventory
    Inventory --> Status
    Status --> Wire
    Status --> Setup
```

- **El *kernel controles el vocabulario, no la lectura.** *`WeightsAvailability`
  Y *`WeightsCache` es *kernel el ámbito valora tan *`visionset.wire` y el servidor
  les puede proyectar; la lectura necesita el *Hub biblioteca y estancias aquí.
  *`weights.weights_cache_of` Es el la entrada señala cada llamadas de superficie, y
   contesta *`None` para un *`http` conexión, una base instala, o una #motor cuya
  fuente de pesos no informa su *cache (un opcional *`inventory` método,
  el cual el en-delegado de #motor del árbol a *`HuggingFaceWeights`).  Cambia no
  *`allowed_actions`: un cliente etiqueta el estado, no deriva licitud
  de él.
- **El catalogar lee a través del mismo punto de entrada.** *`weights.curated_cache_of`
  Pide la #motor que declara una entrada comisariada para el *`inventory` una
  conexión en aquel par cogería, tan *`CuratedModelOut.weights_cache` (RESTO)
  y *`visionset.wire` está comisariado entrada (*MCP, CLI) no puede discrepar con la
  conexión creada de él. *`WeightsCache.bytes_needed` Deriva lo que un conjunto-arriba
   todavía *fetch. La obra por entrada es acotada por su revisión es listó
  limas; nada anda el resto del *cache, y nada logra la red.
- **Pone-arriba es *gated en la misma lectura.** Off-line, *`fetch_weights` rechaza un
  *snapshot la evidencia asoma parcial (*`WeightsIncomplete`) o no puede listar
  (*`WeightsUnverifiable`) antes de que cualquier cosa corre; después de cualquier traslado  rechaza
  más que récords a punto sobre las mismas dos lecturas. Un completo *snapshot
  conjuntos arriba de off-line sin traslado.
- **Conjuntos de creación arriba de un disponibles *snapshot.** *`InferenceConnectionService.create`
  Toma un *`CachedSetUp` puerto; cada pases de superficie *`weights.CachedSnapshotSetUp`.
  El *kernel pide sólo cuándo la conexión puede descargar pesos y *`cached`
  lee *`available`, entonces llamadas *`set_up_offline`: *`fetch_weights(offline_only=True)`,
  la misma secuencia bajo *`hub_cache.local_only`, una variable de contexto que marcas
  *`offline()` ciertos para aquella llamada sólo (así que *`snapshot_download` carreras
  *`local_files_only`, y *sizing y digerir el registro pide no *hub) sin
  tocar el proceso-ancho *`HF_HUB_OFFLINE` una descarga concurrente confía encima.
   Rechaza más que esperas en un aguantados *snapshot cerradura. Cualquier negativa deja la
  conexión *`not_set_up`; creación él nunca falla encima lo, incluso en un
  error inesperado. Sólo una revisión clavó a una totalidad comete está pedido: una rama
O etiqueta el *cache resuelto más temprano puede haber movido, así que  mantiene la descarga
  explícita. El estand-en #motor y tercer-fuentes de pesos de la fiesta no son pedidas,
  desde únicos embarcó las fuentes están sabidas para honrar el alcance.
- **El progreso cuenta el traslado, no la revisión.** La medida es el publicado
  (o localmente listado) total menos lo que el *cache aguantado cuándo la carrera empezó, y
  el dechado de byte resta los bytes del repositorio en su inicio, así que un *cache el golpe
  informa *`0 of 0`.

## Añadiendo una familia, y el valor de candidatos que añade

Un modelo cuyo familiar y contrato de salida ya empareja una #motor instalada puede
ser comisariada sin cambiar el *resolver. Para una familia nueva, añadir su
*`model_type` a la #motor  *`families` mapeo y verificar cómo su apunta y
partido queprocesaposte la capacidad declarada y geometrías de salida. Añadiendo una
capacidad también requiere cambiar el *kernel  vocabulario de capacidad y las
visitas que lo consume.

El familiar una conexión resuelve encima está leído literalmente fuera del *snapshot
*`config.json`, no resuelto a través de *`transformers`, los cuales sólo pueden nombrar un tipo
se registra. Aquello es qué deja una #motor instalada de exterior esta
distribución sirve un familiar nada aquí ha oído de.

Los puntos de asistencia de ejemplo abajo ilustran rutas de integración diferente. Sus
tipos de modelo listados y las licencias reflejan una reseña encima agosto 10, 2026. Verificar el
punto de asistencia y revisión antes de comisariarlo.

### Cuatro reglas para comisariar un

**Una licencia está verificada por punto de asistencia, nunca por familiar.** Leído la LICENCIA del
 ser de punto de asistencia comisarió, y grabar la licencia, la revisión y la cita
 estuvo verificado junto a él, como la evidencia de admisión de la entrada: uno récord por axial -
código, pesos, modelo de base, entrenando dato, *runtime bibliotecas, redistribución,
*provenance, integridad - bajo la póliza en [modelo *admission](model-admission.md).
Una entrada está añadida sólo una vez su evidencia lo admite. Interior de puntos de asistencia una familia discrepa -
*`OpenGVLab/InternVL3-8B` declara *`apache-2.0` mientras *`OpenGVLab/InternVL3-78B`
declara *`other`, así que un veredictodenivel familiar habría sido mal para uno de ellos
*whichever manera  estuvo escrito. Segundo-resúmenes de mano discrepan con los repositorios
también: una #estudio en circulación clasifica SAM 2 como hecho de encargo-autorizado, donde el
repositorio embarca apache sencillo-2.0.

**Los pesos provienen los editores originales, a través de *`transformers`.**
Tercer-inferencia de fiesta y marcaje-marcos de ecosistema no son tomados como *runtime
dependencias; la obra externa en aquel espacio es remisión de diseño sólo. Un candidato
que existe sólo interior uno está excluido en aquella tierra sólo.

***Copyleft Y licenciasdefuente empresarial nunca son *bundled y nunca comisarió.** Como máximo
  son *reachable a través del **modelo Hecho de encargo...** Ruta un usuario los
escribe, en el riesgo de conformidad propia de aquel usuario.

**Un *gated el modelo puede ser comisariado, y nunca puede ser el *default** (2026-08-15,
*superseding la regla más estrecha esto reemplaza, el cual excluyó *gated licencias
junto a *copyleft unos). Nada es *bundled cualquier manera: los pesos son *fetched por
el usuario, del editor, después de aquel usuario ha aceptado el editor es los
denomina, el cual es la misma ley  si el *id provino una lista comisariada o estuvo
escrito en. Qué *curation añade es que el requisito está *declarado* - la entrada
lleva la frase y la página donde el acceso está pedido, y la forma asoma
ambos antes de una descarga está ofrecido. Dejando tal modelo fuera no ahorra cualquiera
sus plazos;  significa las personas quiénes quieren  encuentra el *id en otro lugar y tipo él en,
habiendo leído nada. El *default la entrada se tiene que quedar uno que cualquiera puede *fetch, de modo que
 abriendo la forma nunca se es una negativa. *Gating Y la admisión es hechos
separados : *gating es cómo los pesos son *fetched, admisión si sus plazos son
*permissive. El *default tiene que ser admitido así como *ungated, y una prueba lo aguanta
a ambos; un *gated la entrada mantiene su veredicto propio, el cual para *`facebook/sam3` está negado
(2026-12-03).

***`transformers`-Nativo es fuertemente preferido**, porque  es una superficie
de integración . Un candidato publicó sólo como crudo *`.pt` o *`.onnx` el punto de asistencia necesita su
propio *loader y su adaptador propio, el cual es un orden diferente  de costado de una entrada
de conjunto aun así pequeña el modelo es.

**Comisarió las entradas están declaradas por la #motor que les corre**, como *tuple de
*`CuratedModel` en su *`curated` miembro, y el servidor entrega el conjunto instalado
entero a una forma a través de *`GET /inference/providers`. No son una constante en este
repositorio  *frontend, y no podría ser: la lista unos espectáculos de forma tiene que incluir las
entradas de una #motor alguien instalado de en otro lugar.

Una entrada graba un modelo *id, una revisión clavada, la familia  declara, una línea
de pista, y - como par o en absoluto - el requisito de acceso y la página  está
pedido encima. No graba **ninguna medida**: qué unos costes de descarga está leído vivos para el
par exacto mientras alguien todavía está decidiendo, y un número congelado a una lista sería
 una segunda respuesta  a una cuestión ya contestada con exactitud.

La licencia está grabada por entrada, como dato, porque un veredictodenivel familiar es mal
para cualquier familiar cuyos puntos de asistencia discrepan: cada entrada lleva su *`evidence`, el
compartió partes del cual vivo en *`inference/evidence.py`, y su admisión está derivada
de aquella evidencia en la revisión propia de la entrada. Los viajes de requisito del acceso como
datos también, en *`access_note` y *`access_url`, porque aquello es el medio una interfaz
tiene que *render. Las entradas añadieron antes de esta póliza estuvo revisada en contra él encima
2026-12-03 y mantenido, cualquier cosa su veredicto, así que #ninguno cambios de conexión configurados;
los veredictos están publicados en [modelo *admission](model-admission.md).

### Qué barcos hoy

| Familia (*`model_type`) | la capacidad | Comisarió Admisión | de | Licencia de los puntos de asistencia |
| --- | --- | --- | --- | --- |
| *`sam` | *`point_suggest`, *`box_suggest` | *`Zigeng/SlimSAM-uniform-77` | apache-2.0 | admitió |
| *`sam2`, *`sam2_video` | *`point_suggest`, *`box_suggest` | *`facebook/sam2.1-hiera-{tiny,small,base-plus,large}` | apache-2.0 | admitió |
| *`sam3_video` | *`point_suggest` | *`facebook/sam3` | SAM Licencia, el acceso concedido por pedir | negado |
| *`grounding-dino` | *`text_detect` | *`IDEA-Research/grounding-dino-{tiny,base}` | apache-2.0 | admitió |
| *`mm-grounding-dino` | *`text_detect` | ninguno | - | - |
| *`rf_detr` | *`class_list` | *`Roboflow/rf-detr-{nano,small,medium,large}` | apache-2.0 | admitió |
| *`rf_detr.RfDetrForInstanceSegmentation` | *`class_list` | *`Roboflow/rf-detr-seg-{nano,small,medium,large,xlarge,xxlarge}` | apache-2.0 | admitió |
| *`d_fine` | *`class_list` | *`ustc-community/dfine-{small,medium,large,xlarge}-coco` | apache-2.0, COCO-único | admitido |
| *`siglip` | *`text_detect`, contestado como *`classification_tag` | *`google/siglip2-base-patch16-224` | apache-2.0 | admitió |
| *`owlv2` | *`text_detect` | *`google/owlv2-base-patch16-ensemble` | apache-2.0 | admitió |
| *`owlvit` | *`text_detect` | *`google/owlvit-base-patch32` | apache-2.0 | admitió |
| *`upernet.UperNetForSemanticSegmentation` | *`class_list`, contestado como uno *`mask` por clase | *`openmmlab/upernet-convnext-{tiny,base}` | *MIT, *ADE20K dato-apellido *caveat | admitido |
| *`rtmpose` | *`box_suggest`, contestado tan *`keypoints` para *`pose` | *`robomous/rtmpose-m-coco-256x192` (este proyecto está clavado *ONNX conversión de *OpenMMLab  punto de asistencia) | apache-2.0, *AI *Challenger dato-apellido *caveat | admitió |

La columna de capacidad es el puntual; las ofertas llenas cada familia declara es la
matriz en [*`providers.md`](providers.md#declaring-offers).

*`mm-grounding-dino` Está declarado por el texto embarcado-#motor puntual y por tanto
ya resuelve; qué
 carece de es una entrada comisariada. *Resolvable *versus Comisariado es la primera distinción para
comprobar sobre cualquier candidato abajo.

### *`text_detect` - Ya *resolvable, sólo *uncurated

Ambos de estos declarar *`model_type: mm-grounding-dino` y el
*`MMGroundingDinoForObjectDetection` arquitectura, así que  aterrizan en el conjunto
familiar embarcado sin *resolver cambio en absoluto. Ambas necesidad su firma
queprocesaposte confirmado contra el cerró *`transformers` antes de *curation, el cual es
la cosa  que #motor  *declaration es estrecho aproximadamente.

| Coste | de | Licencia | de Editor de candidato |
| --- | --- | --- | --- |
| *`openmmlab-community/mm_grounding_dino_tiny_o365v1_goldg_v3det` | *OpenMMLab | *`apache-2.0` | cataloga entrada sólo |
| *`iSEE-Laboratory/llmdet_base` | *iSEE Laboratorio | *`apache-2.0` | cataloga entrada sólo |

*LLMDet Ilustra por qué el *resolver lee la configuración. Su nombre difiere
de MM-*Grounding-DINO, pero el punto de asistencia declara que familiar.

### *`text_detect` - Familia nueva, integración real

| Candidato | *`model_type` | Coste | de | Licencia del Editor |
| --- | --- | --- | --- | --- |
| *`omlab/omdet-turbo-swin-tiny-hf` | *`omdet-turbo` | *OmLab | *`apache-2.0` etiqueta; leído la lima de LICENCIA antes de comisariar | poste de + entrada familiar-procesando control |

 Toma un poste diferente-procesador del *Grounding DINO familiar - no
*`input_ids`, ningún *`text_threshold` - cuál es exactamente el fallo el conjunto familiar
estrecho existe para impedir, así que no es una adicióndeuna líneas aun así similar los
carices de interfaz.

*OWLv2 Y BÚHO-*ViT es ya no candidatos:  embarcan como el *`owlv2` y *`owlvit`
familias, en su #motor propia (*`owl`) con su poste propio-procesando, porque *OWLv2
tampones el cuadro a un cuadrado antes de que *resizing lo y BÚHO-*ViT  no, así que los dos
restauran coordenadas de manera diferente. Imagen-guió las consultas no son ofrecidas.
*`google/owlvit-large-patch14` No es comisariado:  publica sólo *`pytorch_model.bin`
([modelo *admission](model-admission.md#verdicts-recorded-today)).

### *`point_suggest` - Alternativas ligeras

Evaluado en #1501, medido contra *`sam2.1-hiera-tiny` y *SlimSAM encima uno *CPU y uno *GPU
([el *numbers](model-admission.md#lightweight-promptable-alternatives-evaluated)). Ninguno está comisariado.

| Licencia | de | Pesos de Editor de candidato | Cargas a través de | Resultado |
| --- | --- | --- | --- | --- |
| *EfficientSAM-*Ti, -*S (*`yunyangx/EfficientSAM`) | el repositorio del primer autor | *`apache-2.0` en el *Hub, *permitted por el editor gobierna | un escabechado *`.pt` y el envase del autor; ningún *`transformers` la clase | no comisariada: más lento que *`sam2.1-hiera-tiny` (*Ti) o mucho más lento y más grande (*S); puntos negativos *unsupported; el pepinillo está rechazado por *safetensors-único cargando |
| *MobileSAM (*`ChaoningZhang/MobileSAM`) | los autores' repositorio | ninguno declaró; el *Hub los espejos discrepan (*`mit`, *`apache-2.0`) | un escabechados *`.pt`, el *`mobile_sam` envase y *timm; ningún *`transformers` la clase | no comisariada: los pesos autorizan desconocidos. 1.7*x más rápido que *`sam2.1-hiera-tiny` en un *CPU y 2.3*x en *CUDA, así que  es el  valor *revisiting |

Comisariando tampoco añadiría una #motor con su propio *loader, un *runtime dependencia (*`timm`, o los
autores' envases, o *`onnxruntime` para un *ONNX ruta) y un formato de pesos nuevo que el
*safetensors-residuos de regla única hoy. Una entrada futura es una #motor nueva  junto a *`sam`, no una fila en
*`SAM_FAMILIES`, porque tampoco es un *`transformers` *`Sam*Model`.

### Una capacidad nueva: *`embed`

*Exemplar Filtrando para lote *pre-el marcaje es el uso  que lo justificaría. Ninguna
capacidad está diseñada para cualquier candidato hoy, así que ambos costado un familiar y un
adaptador arriba del vocabulario él.

| Candidato | *`model_type` | Licencia | de Editor |
| --- | --- | --- | --- |
| *`facebook/dinov2-base` | *`dinov2` | *Meta | *`apache-2.0` |

*SigLIP 2 base es ya no una candidata:  embarca como el *`siglip` familia. Su
*`model_type: siglip` está compartido con *SigLIP 1 y afinó jefas - la generación es en
el nombre y no en el *config, el cual es la trampa  el por-regla de punto de asistencia existe para, así que
la #motor rechaza cualquiera otra arquitectura en carga.

### *Multi-Tarea VLM asiste - exploratorio

Nada aquí mapas a una capacidad esta complexión tiene. Listado de modo que las licencias
son oficialmente si uno es nunca diseñado para ellos.

| Licencia | de | Editor del candidato |
| --- | --- | --- |
| *`microsoft/Florence-2-base` | Microsoft | *`mit` |
| *`Qwen/Qwen3-VL-8B-Instruct` | *Alibaba | *`apache-2.0` |
| *`OpenGVLab/InternVL3-8B` | *OpenGVLab | *`apache-2.0`, donde *`InternVL3-78B` es *`other` |

### Vídeo

*`sam2_video` Está servido dos veces por el punto-#motor puntual: una imagen a la vez a través de
*`Sam2Model`, y como [secuencia *session](#a-sequence-session-carries-reviewed-seeds-through-frames)
a través de *`Sam2VideoModel` para el clavó las revisiones admitieron a aquella ruta. Familias de rastreador como
*ByteTrack (*MIT) par con cualquier detector más que reemplazar un, así que  son una cuestión
de tubería  y no una entrada familiar. La respuesta embarcada a aquella cuestión es
[detección-basó *association](#a-sequence-is-tracked-by-linking-per-frame-detections), el cual
añade no familiar y ninguna dependencia.

***Keyframe Carreras de propagación encima SAM 2.1** ([#1729*](https://github.com/Robomous/VisionSet/issues/1729)).
*`SamProvider.build` Regresos *`LocalSam2VideoProvider` para un *`sam2` o *`sam2_video` conexión cuyo
modelo *id y la revisión es en *`SEQUENCE_ADMITTED` (*`inference/sam_video.py`). Cualquiera otra revisión,
familia o escrito-en *id está construido como el corredordeimagen sola, el cual *`require_sequence_segmenter`
residuos con *`SEQUENCE_SESSION_UNSUPPORTED`. La admisión es por *runtime ruta, así que el punto-el
veredicto puntual no lleva encima; la evidencia propia de la ruta de vídeo y sus límites son en
[modelo *admission](model-admission.md#sam-21-mask-propagation).

- **Cargando.** Un *runtime el punto de asistencia no fue admitido encima está rechazado antes de que cualquier cosa carga.
  Introduciendo la sesión comprueba cada marco descodifica a su medida declarada, entonces carga
  *`Sam2VideoProcessor` y *`Sam2VideoModel` off-line, en la revisión de la conexión, aparato y
  precisión. Un marco está descodificado y *resized en el *CPU sólo cuándo el modelo lo lee; los pesos y
  el siguiendo estatales mantenerse a base de el aparato. Dejando la sesión libera ambos en cada ruta, una
  excepción o una anulación incluida.
- **Corriendo.** Cada cual carreras de objeto sembrado sólo en una sesión de inferencia, reinicialización entre objetos, el
  más tempranos-sembrados último. Sus semillas están condicionadas primero, entonces  está llevado adelante de su
  semilla más temprana al último marco y *backward al primero. Una semilla de caja está contestada como la caja alrededor de la máscara, una semilla de máscara como
  máscara; un marco donde la máscara es respuestas vacías  ninguna región para aquel objeto. La confianza es el
  modelo   marcador de objeto.
- **Respuestas.** Un marco está contestado, en orden de marco, apenas cada objeto lo ha seguido. Cuándo el
  último objeto está sembrado en el primer marco, corriente de respuestas como  está seguido y la parón de una visita
  entre las respuestas para el modelo; *otherwise los objetos más tempranos totalidad corrida, y los marcos antes de
  primera espera de semilla del último objeto para su *backward pase. *`cancel()` De otro hilo está
  honrado entre pasos de modelo. Corriendo fuera de memoria en un paso, una semilla  *placement o el impulso de
  una máscara es *`INFERENCE_OUT_OF_MEMORY`.

**El modo de seguir *`mask_propagation` es todavía rechazado** (*`TRACKING_MODE_UNSUPPORTED`).  Estuvo
evaluado para [#1585*](https://github.com/Robomous/VisionSet/issues/1585) y no construido: la ruta
de propuesta de la pista llama ninguna sesión de secuencia, así que admitiendo la #motor para *keyframe la propagación no cambia
 lo que una carrera de propuesta de la pista acepta.

### La puerta un *gated golpes de modelo

El comisariado *`facebook/sam3` el punto de asistencia requiere *gated acceso. Su descarga utiliza
el *Hugging cliente de Cara, los cuales pueden leer *`HF_TOKEN` del entorno del
servidor o CLI después del usuario ha pedido y sido acceso concedido. La forma
asoma el requisito de acceso antes de que descarga. La descarga-medida *lookup usos
*Hub *metadata, el cual es disponible antes de que el acceso está concedido.

El *downloader usos el *Hub el tipo de excepción del cliente para identificar un fallo
de acceso. El mismo estado de HTTP también puede significar el modelo ID es desconocido.

El punto apunta corrido a través de la mitad de rastreador de la arquitectura, el cual está de acuerdo con
SAM 2 firma para firma; la segmentación de concepto el modelo está nombrado para no
es integrado, y la entrada declara *`point_suggest` sólo.

**Qué nombre una conexión resuelve encima es la trampa aquí, y  costó una revisión.**
El repositorio publica un artefacto que lleva la arquitectura entera, y la
familia está leída de la copa de su *config:

```
Sam3VideoConfig            model_type = sam3_video          <- what resolves
|-- detector_config        model_type = sam3                <- concepts and words
+-- tracker_config         model_type = sam3_tracker_video  <- the promptable half
```

Sólo *`sam3_video` pertenece en el punto-#motor puntual  *declaration. *`sam3` Es el detector de concepto,
y admitiéndolo  ruta un modelo de texto al adaptador de punto. Un registro construido
por razonar del *`transformers` nombres de clase produce *`sam3` y
*`sam3_tracker`, tampoco del cual cualquier punto de asistencia publicado declara, y la
capacidad es entonces *unreachable mientras cada prueba está de acuerdo con la suposición que lo
construyó. La regla esto reafirma: una entrada familiar es una serie  leído fuera de un *config, y
la prueba que controles  nombra el *configs lo estuvo leído de.

## Una sugerencia de punto es una propuesta ; sólo un aceptado uno está escrito

```mermaid
sequenceDiagram
    participant E as editor
    participant S as POST /inference/suggest
    participant P as point-prompt runner
    participant B as browser runtime (worker)
    participant A as annotation write

    alt server connection
        E->>S: asset, positive and negative points, allowed_geometries
        S->>P: points in the asset's pixels
        P-->>S: masks (the image embedding is cached, not recorded)
        S-->>E: regions, model_ref, confidence, nothing stored
    else browser model
        E->>B: prepareImage once, then suggest with the accumulated points
        B-->>E: regions, model_ref, confidence, nothing stored
    end
    E->>A: accept: provenance model, the answer's model_ref and confidence
    Note over E,A: discarding a suggestion costs nothing
```

Ambas rutas regresan las mismas tres cosas unas necesidades de #sello para nombrar su fuente, y tampoco escribe: una
sugerencia hecha y caído deja el *workspace como  era. La ruta de navegador nunca llama la
ruta de servidor; el editor envía igual acumulado señala cualquier manera, no un *diff. Propuestas de lote toman la otra carretera, abajo, y llegar *`pre_labeled`.

## Un *schema la propuesta está comprobada, no almacenado

*`visionset.inference.propose` Carreras el *pre-plan de #sello encima una ventaja y regresa
*`Proposal` valores con *ids derivados de su origen y contenido; nada está escrito.
*`ProposalService.accept` En el *kernel *recomputes aquellos *ids, compara el origen con la
ventaja, el alfiler del lote y la conexión como  son ahora, y escribe la selección a través de
*`add` (revisado) o *`enter_unreviewed` (*unreviewed) en una unidad de obra. Plan, corrido y proponer
acción *`resolve_offers` y *`plan_for`, tan lo que un plan dice es lo que una carrera pide. Por qué las propuestas son
*stateless, y qué aquello hace y no prueba, es en
[las ofertas *decision](../decisions/a-model-is-offered-as-tuples-never-as-sets.md#amended-1491-what-shipped-and-where-it-differs).

La reseña del editor de una propuesta es lugareña  hasta la persona lo acepta. Rehusado y *discarded
las propuestas nunca logran el servidor.

Qué propuestas reafirman una #sello almacenada es un *kernel regla,
[*`already_labeled.py`](../../../../src/visionset/kernel/domain/already_labeled.py), y cada
función de proponer llena *`already_labeled` a través de él después de que las respuestas de modelo.  Es en el conjunto,
no en una propuesta, porque una propuesta está enviada atrás entera de ser aceptado y su *id no tiene que depender
encima lo que los controles de ventaja. *`accept` No Lo lee: cada superficie  *default hojas el listados unos
fuera, y una selección deliberada está almacenada.

```mermaid
sequenceDiagram
    participant E as Editor
    participant R as Routes
    participant S as ProposalService

    E->>R: save local edits (commit)
    E->>R: POST /jobs/{job}/assets/{asset}/proposals
    R-->>E: proposals with origin and already_labeled (nothing stored)
    Note over E: filter, select, reject locally
    E->>R: save local edits (commit)
    E->>R: POST .../proposals/accept (kept only, unchanged, intent reviewed)
    R->>S: accept
    S-->>R: stored rows, or a refusal
    R-->>E: rows
    Note over E: adopted as one undo step
```

## Las cajas de un detector apuntan un *segmenter, y ambas fases están nombradas

*`visionset.inference.propose_pipeline` Es *`propose` con dos conexiones: un detector que ofrece
*`(detect, text_detect, bbox)` y un *segmenter ofrenda *`(segment, box_suggest, polygon)`. Ambas
conexiones y sus ofertas están resueltas, y el trabajo, ventaja, *schema y la selección comprobó,
antes de cualquier corredor está construido. El plan es *`plan_for` encima uno *composite oferta -
*`(segment, text_detect, polygon)` - así que las clases pedidas y su mapeo es un modelo solo  es,
y los polígonos únicos están escritos. El *segmenter está pedido una vez por ventaja con cada caja mantenida como uno
*`BoxPrompt`, y contesta uno *`SegmentedMask` por cajas en orden de cajas: la #puesto es identidad , una caja
no podría contestar mantiene su sitio con una máscara de ninguna fila, y una respuesta de otra #periodo es
*`SegmenterAnswerMisaligned`. Cada máscara pasa por *`masks.shapes_from`, la tubería de clic,
centrado en su caja.

```mermaid
sequenceDiagram
    participant C as caller (REST, CLI, MCP)
    participant P as propose_pipeline
    participant D as detector (text_detect)
    participant S as segmenter (box_suggest)
    participant M as masks.shapes_from

    C->>P: job, asset, detector, segmenter
    P->>P: resolve both offers, job, asset, schema, plan (no runner yet)
    P->>D: TextPrompt(schema classes)
    D-->>P: boxes with labels and scores
    P->>P: map to classes, drop unmapped and off-frame, clip to the frame
    alt no box kept
        P-->>C: empty ProposalSet (segmenter not asked)
    else boxes kept
        P->>S: BoxPrompt(boxes, native pixels)
        S-->>P: one mask per box, in box order
        P->>M: each mask, the class's shapes, the box centre
        M-->>P: one polygon, or none (counted unsegmented)
        P-->>C: ProposalSet, origin.components = [detector, segmenter]
    end
```

Una propuesta  *`confidence` es el detector es y *`mask_confidence` el *segmenter es; el segundo es
fuera del *id, como *`label`. El origen nombra el *segmenter como el autor de la #sello y lleva
ambas fases, así que la aceptación de existir escribe el *composite récord y va *stale cuándo cualesquier
movimientos de fase. Nada aquí está escrito. *Pre-Carreras de #sello todavía piden un modelo.

Una vez aceptado, una #sello sólo puede ser escrita otra vez a través de *`add`, cuándo un deshecho elimina lo trae
atrás en el editor. Su *`suggested_by` la reclamación entonces lleva las fases del origen como
*`SuggestionSource.components` (el mismo *`OriginComponent` valores), y *`AnnotationService.add`
resuelve la conexión de cada fase en el escribir es transacción. *`suggestion_inference` Controles cada
fase al control *`ProposalService` marcas en las fases de un origen - la conexión existe y
todavía corre el modelo de la fase, revisión y #motor grabada - y residuos con
*`InvalidAnnotation`, no *`ProposalStale`, porque una reclamación no es una propuesta. El récord
*`components` es el alegó fases; su modelodenivel superior, la revisión y la #motor son todavía leídas de
la conexión de la última fase.

## Una secuencia está seguida por enlazar por-detecciones de marco

*`visionset.inference.propose_tracks` Pide un detector  *`(detect, *, bbox)` oferta sobre cada
ocurrencia de una gama de secuencia y enlaza las cajas con el *kernel  puros *`associate`
(*`kernel/domain/tracking.py`). Un modo de seguir no es una oferta: *`TrackingMode` nombres
*`detection_association`, el cual corre en las ofertas ya declaradas, y *`mask_propagation`, el cual se queda
rechazado. *`ServedCapability.modality` Estancias *`image`, así que ninguna lista de modelos obtiene un *temporal
reclamación.

```mermaid
sequenceDiagram
    participant C as caller (REST, CLI, MCP)
    participant Q as background job (REST only)
    participant P as propose_tracks
    participant D as detector (detect, bbox)
    participant A as associate (kernel, pure)
    participant T as TrackService.accept_proposals

    C->>P: job, connection, source, start..end, parameters
    P->>P: mode, offers, job, source kind, range, schema, plan (no runner yet)
    P->>P: stop before the first occurrence not unannotated in the job
    Note over C,Q: REST answers 202; the run is a row with processed/total
    loop each occurrence, ascending position
        P->>P: should_stop? (cancel: answer nothing, write nothing)
        P->>D: the occurrence's asset, once per distinct asset
        D-->>P: boxes, labels, scores
    end
    P->>A: (position, mapped boxes) per occurrence, parameters
    A-->>P: tracks as (frame, box) links
    P-->>C: TrackProposalSet: origin, tracks, stopped_at (nothing stored)
    C->>T: selected tracks + origin, unchanged
    T->>T: ids, pin, revision, occurrences, content, write gates
    T-->>C: boxes (model, reviewed), tracks, observations: one transaction
```

**Por qué propuestas, no un corridos aquello escribe.** Un *pre-etiquetar corrido introduce *unjudged #sello en
*`pre_labeled`, y [una pista observa marco *occurrences](../decisions/a-track-observes-frame-occurrences.md)
resuelve que *`pre_labeled` salida de modelo no lleva ninguna pista: observando es *withheld allí. Así que una
carrera de seguir escribe nada. Sus pistas logran la tienda sólo a través de la aceptación de una persona,
el cual escribe cada caja a través de *`add` y la pista y observaciones en la misma transacción.
Anulación, un accidente o un falló corrido por tanto dejar estado de reseña exactamente como  era. La respuesta de
la carrera es el resultado de la fila de fondo, acotado por *`MAX_TRACKING_OCCURRENCES` (300).

**Determinismo.** Los candidatos son canónicamente ordenados dentro de un marco. Los pares están tomados por
descender *IoU, entonces orden de creación de la pista, entonces orden de candidato. Ninguna iteración de conjunto decide
cualquier cosa. Una caja  *id está derivado de qué contestado (trabajo, alfiler, conexión, modelo, revisión,
*`model_ref`, #motor, clase puntual), la ocurrencia, el contenido de ventaja, la clase, la caja y su
marcador, y no de la gama o los parámetros de asociación. La misma detección propuesta por dos
*overlapping las carreras es por tanto una caja, y aceptando tanto no lo puede almacenar dos veces: la segunda
aceptación lo cumple ya observó. Una pista  *id está derivado del origen entero (añadiendo la
gama, modo, *`greedy_iou_v1`, parámetros y piso) y su caja *ids. Las entradas iguales dan iguales
*ids, y una aceptación *re-les deriva. Como máximo *`MAX_DETECTIONS_PER_FRAME` (100) cajas de un
marco, la mayoría de seguro, está enlazado. Opcional *gating (*`greedy_gated_v1`) añade mocióndevelocidad
constante, visita-aspecto suministrado *embeddings y un margen de ambigüedad que hojas una llamada cercana
*unlinked;  consta en el origen y ausente por *default - ver
[*annotations](../../annotations.md#gated-association-motion-appearance-and-ambiguity).

**Revisó fronteras.** Las parones de carrera antes de la primera ocurrencia cuya ventaja el trabajo no aguanta
 en *`unannotated`, o cuál lleva cualquier #sello (un marco *skipped y restaurado lee
*`unannotated` con las #sello de una persona todavía encima él). Aceptación *re-aplica el escribir puertas: *`require_writable`, y el
*`observe` *withholding para *`pre_labeled`. Un marco resuelto o *pre-*labeled después de la carrera rechaza la
aceptación entera.

**El contrato el editor de pista consume ([#1515*](https://github.com/Robomous/VisionSet/issues/1515)).**
Entradas: *`connection_id`, *`source_id`, *`start`, *`end`, opcional *`mode`, *`prompt`, *`association`
(*`iou_threshold`, *`max_gap`, *`minimum_track_length`) y *`minimum_confidence`. Salidas:
*`TrackProposalSetOut` con *`origin`, *`tracks` (cada cual con *`id`, *`label_class` y *`frames` de
ocurrencia, #puesto, ventaja, contenido *hash, anotación *id, caja y confianza), *`frames_run`,
*`stopped_at`, *`stopped_progress` y el *discard cuentas. Una aceptación también rechaza una caja fuera de
la gama del origen o bajo su piso (*`PROPOSAL_MISMATCH`), y una caja almacenada editó desde entonces
(*`PROPOSAL_STALE`). El progreso es la fila de fondo
*`processed` / *`total`, contado en ocurrencias. La anulación es entre ocurrencias y propone
nada. Negativas antes de correr es *`TRACKING_MODE_UNSUPPORTED`, *`INVALID_SEQUENCE_RANGE`,
*`SOURCE_NOT_SEQUENCE`, *`UNSUPPORTED_MEDIA`, *`UNSUPPORTED_TASK`, *`UNSUPPORTED_PROMPT` y
*`GEOMETRY_NOT_PRODUCED`, más el trabajo, lote y *schema negativas un *pre-etiquetar corrido tiene. Leyendo un
corrido temprano es *`TRACK_PROPOSALS_NOT_READY`. Negativas de aceptación son *`PROPOSAL_MISMATCH`,
*`PROPOSAL_STALE`, *`ASSET_NOT_WRITABLE`, *`ASSET_NOT_JUDGED` y el escribir la puerta es. No apoyado:
propagación de máscara, sembrando de una pista de existir o *keyframe, extendiendo una pista de existir,
interpolación, y suprimiendo las cajas duplicadas de un detector.

## Una sesión de secuencia lleva revisó semillas a través de marcos

Un puertodeimagen sola no puede decir *llevar este objeto adelante*, así que la propagación es un puerto separado ,
[*`SequenceSegmenter`](../../../../src/visionset/kernel/ports/sequence_segmenter.py), junto a
*`ModelProvider` y *`PointSegmenter` más que un ensanchando de cualquier. Los puertosdeimagen sola
y cada corredor embarcado son sin cambios.

- **Petición.** Un *`SequenceRequest` es una fuente  *`FrameOccurrence` valores en estrictamente
  #puesto creciente, cada cual con sus bytes y medida de píxel, y uno o más *`SequenceSeed`
  valores: un objeto *id, la ocurrencia  está colocado encima, una #sello, y una caja o una máscarademarco entero
  en píxeles de ventaja. Un objeto puede ser sembrado en varios marcos, una vez en cada. La petición lleva
  *`SequenceLimits`, como máximo *`MAX_SEQUENCE_FRAMES` (la carrera de seguir  300) marcos y
  *`MAX_SEQUENCE_SEEDS` (32) semillas.  Rechaza encima construcción, antes de que cualquier cosa carga:
  *`INVALID_SEQUENCE_REQUEST` (vacío, *unordered, repetido, dos fuentes, una semilla de la carrera o
  repetido en un marco), *`SEQUENCE_LIMIT_EXCEEDED`, y *`PROMPT_POINT_OUT_OF_BOUNDS` para un pasado
  de caja de la semilla su marco o una máscara de semilla de otra medida.
- **Sesión.** *`open_session(request)` Regresos una sesión que aguanta nada hasta que introdujo.
  Dentro del *`with` bloque, *`propagate()` cede uno *`OccurrencePrediction` por marco en
  orden de #puesto, cada estampado con *`model_ref`, aproximadamente sembró objetos sólo; *`reset()` gotas
  qué propagación acumulada e impulsos una anulación; *`cancel()` es cooperativo,
  idempotente y el el método seguro de otro hilo. Dejando el bloque libera
  todo en cada ruta - fin normal, anulación, o una excepción en cualquier lado.
- **Negociación.** Ninguna oferta y no *`ModelCapability` implica una sesión. Una visita angosta el
  construyó *`Runner` con *`require_sequence_segmenter`, el cual rechaza un corredordeimagen sola con
  *`SEQUENCE_SESSION_UNSUPPORTED`. *`propagate_sequence` Posee la sesión  *lifetime, lo anula
  cuándo su *`should_stop` dice tan, y rechaza una respuesta fuera de orden, perdiendo, repetido o
  sobre un *unseeded objeto con *`SEQUENCE_ANSWER_MISALIGNED`.
- **Propuestas sólo.** Las respuestas son valores ; nada en esta ruta escribe o edita una anotación,
  y una semilla está leída, nunca cambió. Admitiendo una #motor a esta ruta es un separado *runtime
  admisión; [SAM 2.1*](#video) es el admitió hoy. El *weightless estand-en abre una sesión en
  revisión *`sequence` y corre ningún modelo, tan  hay nada para admitir.

**Propagación de *keyframes es la primera visita.** *`propose_propagation` Planes con
*`PropagationService.plan` (semillas, gama, dirección, progreso; ningún corredor todavía), construye el corredor
a través de *`ProviderPool.get`, así que el *runtime la puerta nunca es *skipped, y angosta él con
*`require_sequence_segmenter`.  Pide una sesión sobre las ocurrencias contiguas las semillas logran,
cada semilla bajo su propio *`object_id` (*`seed_object_id`), y filas *overlapping respuestas en el
*kernel (*`nearest_seed_v1`). Nada en la ruta es modelo-concreto: cualquier #motor que satisface el puerto
lo sirve. El contrato, sus negativas y la aceptación son en
[Propagando de *keyframes](../../annotations.md#propagating-from-keyframes). El modo de seguir
*`mask_propagation` las estancias rechazaron: la ruta de propuesta de la pista no utiliza este puerto.
*`refresh_propagation` Reestrena sólo las ocurrencias un *keyframe la corrección afecta, en la misma
conexión a través de la misma puerta, y cada corrido *re-lee sus semillas entre respuestas así que un *superseded
uno está anulado. *Queued,  es su tipo de trabajo propio , *`annotation.sequence_refresh`, cuyo *payload es
el origen y las propuestas de la carrera corregida y el *keyframes leídos ahora, así que el servidor mantiene estado corrido
no allende la fila; ve
[*Recomputing después de un *correction](../../annotations.md#recomputing-after-a-correction).

## Las cajas de un detector apuntan un modelo de pose, y ambas fases están nombradas

*`visionset.inference.propose_pose_pipeline` Tiene la misma formadedos fases, con un
*`KeypointEstimator` en sitio del *segmenter. El detector ofrece *`(detect, *, bbox)` bajo
cualquier *schema puntual (*`text_detect`, *`class_list` o *`unprompted`). El estimador ofrece
*`(pose, box_suggest, keypoints)`. El plan es *`plan_for` sobre *`(pose, <detector prompt>,
keypoints)`, así que un *schema sin un *`keypoints` la clase está rechazada allí. Construyendo el estimador
carga nada, el cual es por qué su *`joints` está leído antes de las carreras de detector. *`pose_plan` Mantiene
sólo el pidió clases cuyo *keypoint *spec nombres exactamente aquellas juntas, en aquel orden (caso, *`_`,
*`-` y espacios aparte). Cada otra clase va al plan  *`excluded` como *`incompatible_skeleton`,
y un plan dejó con ninguno es *`KeypointSkeletonMismatch` (409). Las juntas nunca son *reordered a un
*spec.

```mermaid
sequenceDiagram
    participant C as caller (REST, CLI, MCP)
    participant P as propose_pose_pipeline
    participant D as detector (bbox)
    participant E as KeypointEstimator (box_suggest)

    C->>P: job, asset, detector, pose connection
    P->>P: resolve both offers, job, asset, schema, plan (no model loaded)
    P->>E: joints (build loads nothing)
    P->>P: pose_plan: keep classes whose spec names those joints, else refuse
    P->>D: the schema as the detector's prompt
    D-->>P: boxes with labels and scores
    P->>P: map to classes, clip to the frame, keep the 100 most confident
    alt no box kept
        P-->>C: empty ProposalSet (estimator not asked)
    else boxes kept
        P->>E: BoxPrompt(boxes, native pixels)
        E-->>P: one EstimatedPose per box, one point per joint, in box order
        P->>P: clamp points to the frame, marking a moved one unlabeled; a non-finite pose is counted unestimated
        P-->>C: ProposalSet, origin.components = [detector, pose estimator]
    end
```

Una respuesta de otra #periodo, o una pose con otro número de puntos, es
*`PoseAnswerMisaligned` (500). *`confidence` Es el detector es; el por-la junta puntúa los regresos
de estimador no son escritos y nunca decidir visibilidad. Un pasado de punto el marco es *clamped a su
borde y marcado *`UNLABELED`, el resto entonces *`VISIBLE`; con cada interior de punto, *`visibility` queda
 *unset, el cual los exportadores leídos como visibles. Una ventaja
cuyo *EXIF turnos de orientación o espejos  es *`UnsupportedMedia` antes de cualquier corredor está construido: el
*RF-*DETR, D-FINO y *Grounding DINO #motor leído el almacenó píxeles mientras *RTMPose aplica la
orientación, así que sus marcos diferirían. El origen nombra el estimador, así que la aceptación escribe el *composite récord y va *stale cuándo cualesquier
movimientos de fase. Una petición que nombra tanto un *segmenter y una conexión de pose es *`UnsupportedTask`
(*`require_one_second_stage`). *Pre-Carreras de #sello no ofrecen la tubería de pose: *`resolve_offers`
residuos una pose-modelo único con *`UnsupportedPrompt` nombrando el detector y par de modelo de la pose.

*RTMPose  los pesos no son un *Hugging Cara *snapshot. *OpenMMLab Publica el punto de asistencia como
*PyTorch *`.pth`, el cual este repositorio no carga, así que la entrada comisariada es un *ONNX lima esto
proyecta convertido con *`scripts/pose_models/rtmpose/export.py` y publica en
*`models.robomous.ai`. El punto de asistencia manifiesta clava su medida y *SHA-256, y graba el
río arriba el punto de asistencia es digerir y el *mmpose comete. *`pinned_artifacts.py` Mantiene una lima ya encima
disco sólo cuándo su medida y *SHA-256 partido, *fetches lo *otherwise bajo los mismos controles, informa un
traslado que fines temprano tan *`LocalInferenceUnavailable` más que *`WeightsDamaged`, rechaza una
descarga cuándo *`HF_HUB_OFFLINE` está puesto, acepta sólo un https *`VISIONSET_MODEL_HOST` y rechaza un
redirigir a cualquier cosa más, y mantiene la lima junto al *Hub *cache más que en él. Esto enmienda
[los pesos pertenecen al *user](../decisions/weights-belong-to-the-user-not-the-workspace.md) como
declaró allí.

## Una tubería es una especificación , comprobado antes de cualesquier cargas de modelo

Ambas tuberíasdedos modelos encima son los casos de uno contraen:
[*`PipelineSpec`](../../../../src/visionset/kernel/domain/pipeline_spec.py), un valor una visita envía
con una petición y nada almacena ([*decision](../decisions/a-pipeline-is-a-specification-with-a-content-derived-id.md)).

```json
{
  "stages": [
    {"id": "detector", "role": "detector", "connection_id": "<uuid>",
     "parameters": {"minimum_confidence": 0.3}},
    {"id": "segmenter", "role": "segmenter", "connection_id": "<uuid>", "input": "detector",
     "model_revision": "<revision>"}
  ]
}
```

| Contrato | de campo |
| --- | --- |
| *`id` | Un *token, único en la tubería, nunca *`image`. |
| *`role` | *`detector`, *`segmenter` o *`pose_estimator`, el cerró puesto un *composite récord ya nombres. Cada cual parece una vez. |
| *`input` | *`image` (El *default) o el *id de la fase cuya salida esto uno lee. |
| *`connection_id` | La conexión que carreras la fase; una conexión corre uno escenifica. |
| *`model_revision` | Opcional. Cuándo puesto, la conexión tiene que todavía corrida exactamente esta revisión. |
| *`parameters` | *Replayable Valores sólo, en el *composite las reglas del récord: ningún contenido puntual, texto libre o *credentials. Un detector y un *segmenter tomar *`minimum_confidence` (0 a 1); un estimador de pose toma ninguno. |

Cada función tiene escribió puertos: un detector lee *`image` y escribe *`boxes`; un *segmenter lee *`boxes`
y escribe *`masks`; un estimador de pose lee *`boxes` y escribe *`keypoints`. Esta complexión corre dos
composiciones, un detector entonces un *segmenter y un detector entonces un estimador de pose; *`segmenter_connection_id`
y *`pose_connection_id` junto a un detector es taquigrafía  para exactamente estos
(*`PipelineSpec.detector_and_segmenter`, *`PipelineSpec.detector_and_pose`), sin parámetros, así que
las riñas de petición de estancia de pisos.

*`validate_pipeline` Es el puerta, para un escrito-fuera tubería y para la taquigrafía igualmente, y
construye ningún corredor. En orden:

1. ***Graph** (*`require_runnable_pipeline`, puro): único *ids, cada *`input` nombres *`image` o una
   fase, una cadena de la imagen en el orden listado (ningún ciclo, ningún tenedor, nada *unreachable),
   cada función una vez, partido de tipos portuarios, parámetros *replayable y en gama - más
   *`INVALID_PIPELINE`; un parámetro el corredor de la fase  no leído, o una composición esta complexión
   no corre - *`PIPELINE_STAGE_UNSUPPORTED`; una conexión encima dos fases -
   *`PIPELINE_CONNECTION_REUSED`.
2. **Petición contra la composición**: la tarea, puntual y la forma gobierna las dos tuberías siempre
   han aplicado (*`UNSUPPORTED_TASK`, *`UNSUPPORTED_PROMPT`, *`GEOMETRY_NOT_PRODUCED`).
3. **Conexiones**, en orden corrido, entonces cada alfiler: una fase que clava una revisión su conexión ya no
    las carreras es *`PIPELINE_REVISION_MISMATCH` (409).
4. **Ofertas**: el detector a través de *`resolve_offers`, la segunda fase contra la oferta sus necesidades
   de función, entonces el sintéticos *composite oferta el plan está hecho debajo - la misma negociación la
   taquigrafía corrió antes de que.

*`propose_with_pipeline` Entonces entrega el validado escenifica al mismo corredor los usos de taquigrafía.
Una fase  *`minimum_confidence` es el piso la taquigrafía toma como una riña; la petición
*`minimum_confidence` es el detector es cuándo su fase pone ninguno, y está rechazado cuándo ambos están puestos
y diferir. Una petición  *`connection_id` está mirado arriba primero y tiene que ser la primera fase es, y una
tubería junto a un *segmenter o conexión de pose es *`INVALID_PIPELINE`, como es un *`pipeline` aquello no
es un objeto. En el CLI una lima que no es *JSON es un error de uso, antes de que cualquier cosa está leída.

**Identidad.** *`pipeline_id` Es el *SHA-256 del canónico *JSON del *parsed especificación:
*defaults llenado, los tonos ordenaron, enteros-el número flota escrito como enteros. El contenido igual es un igual
*id *wherever  está escrito abajo; una conexión cambiada, alfiler, parámetro o escenificar *id es otra
tubería, y así que es un parámetro dejó fuera junto al mismo parámetro puesto al valor  tomaría
: el *id nombres qué estuvo escrito, no qué  resuelve a. No es grabado en una propuesta o una #sello: *`origin.components` ya lleva la conexión de cada
fase, modelo, revisión, #motor y parámetros, y añadiendo un campo al origen cambiaría
 el *id de cada *composite propuesta. Las fases un escritos-fuera récords de tubería son
byte -idénticos a la taquigrafía es, así que las mismas fases proponen las mismas propuestas, *ids incluidos.

**Protocolo de evaluación.** Una tubería está aceptada cuándo, para sus fases:

- Cada negativa encima está criada sin el corredor construido (*`pool.get` nunca llamado) y ningún modelo pidió;
- la misma especificación propone el mismo *`ProposalSet` dos veces, *ids incluido, y valida al mismo
   *`pipeline_id`;
- un escrito-fuera construido-en la tubería propone exactamente lo que su taquigrafía , y el origen de
  la taquigrafía, componentes y propuesta *ids iguales los  grabó antes de las especificaciones existieron;
- RESTO, el CLI y *MCP acordar en el resultado y en cada código de negativa.

*`tests/kernel/test_pipeline_spec.py`, *`tests/inference/test_pipeline_specs.py` y el
*`pipeline-*` escenarios de *`tests/surfaces/families/pipelines.py` es que protocolo.

## Fusión de candidato

Uno objeta puede ser contestado más de una vez: por un modelo, por una tubería, o por varios atropella
la misma imagen. *`fuse_candidates` En *`visionset.kernel.domain` decide qué estand de candidatos para
el mismo objeto, mantiene uno para cada, y récords por qué
([*`candidate_fusion.py`](../../../../src/visionset/kernel/domain/candidate_fusion.py)).  Es un
*SDK contrato: sin descanso ruta, CLI orden o *MCP la herramienta lo corre todavía, y un *pre-etiquetar corrido o un
conjunto de propuesta no es cambiado por él.

```python
from visionset.kernel.domain import FusionCandidate, FusionMode, FusionPolicy, fuse_candidates

outcome = fuse_candidates(
    candidates,  # FusionCandidate(key, label_class, confidence, geometry)
    annotations=existing,  # the labels already on the asset; only read
    policy=FusionPolicy(
        mode=FusionMode.SUPPRESS,
        iou_threshold=0.5,
        class_iou_threshold={"person": 0.7},
        class_aware=True,
    ),
)
outcome.kept  # FusedCandidate(key, label_class, confidence, geometry, members), in rank order
outcome.decisions  # one FusionDecision per candidate, in rank order
```

**Cuándo dos candidatos son uno  objeta.** Ambos son axiales-alineó cajas de una clase, y su
intersección encima la unión es estrictamente más suma que el umbral. Las cajas únicas están comparadas, porque
sólo una caja es su alcance propio : dos polígonos cuyo *bounding cajas *overlap puede compartir ninguna área en absoluto.
Cada otra forma - polígono, máscara, *keypoints, *rotated caja, ruta, etiqueta, 3D #sello - es siempre mantenido,
y una caja nunca es comparada con uno, el cual también mantiene ambas formas de un corridos aquello escribe una caja y
un polígono para cada región. *`class_iou_threshold` Reemplaza *`iou_threshold` para las clases  nombra;
ambos son en [0, 1]. Porque la comparación es estricta, *`0.0` fusiona cualquier par que área de acciones -
cajas que el tacto único comparte ninguno y es ambos mantenido - y *`1.0` fusiona nada. Con
*`class_aware=False`, las clases están comparadas a través de y el umbral del más alto-*ranked
la clase del candidato aplica.

**Qué un grupo acaece.** *`suppress`, el *default, mantiene el más alto-*ranked el candidato
sin cambios. *`fuse` Reemplaza el grupo con una caja cuyas esquinas son las miembros '
confianza-*weighted malo, manteniendo el más alto-*ranked el tono del candidato, clase y confianza. Un
grupo forma *greedily alrededor de su más alto-*ranked candidato y está comparado contra la caja propia de aquel
candidato, nunca un fusionado uno.

**#Sello ya en la ventaja nunca es sacó.** Una caja de candidato que *overlaps una #sello de caja en
*`annotations` allende su umbral de clase, bajo la misma regla de clase, está caído tan *`covered` por
el primera tal #sello en *id orden, y  absorbe nada. El resultado tiene ninguna manera de nombrar una #sello
para traslado, así que una anotación revisada no puede ser perdida a través de este paso.

**El *ranking es total.** Confianza, más alto primero; entonces nombre de clase; entonces el superior y entonces el
dejado del alcance; entonces la geometría  canónico *JSON; entonces el tono de candidato. El resultado no
depende en el orden los candidatos llegan en. Los tonos tienen que ser únicos: un tono repetido está rechazado
con *`ValueError`, y una póliza fuera de estos *bounds o con un campo desconocido no construye.

**La evidencia.** Cada *`FusionDecision` nombres el candidato y su *`disposition`: *`kept`,
*`fused` (mantenido como el representante de una caja fusionada), *`suppressed` (por el candidato mantenido nombrado
en *`by`) o *`covered` (por la anotación cuyo *id es en *`by`). Un candidato caído también lleva
el *`iou` aquello superó el *`threshold`. Cada *`FusedCandidate` listas los tonos  absorbió en
*`members`, su propio primero. El resultado lleva la póliza  estuvo hecho debajo.

## Un *recognizer  los textos están escritos a una clase de texto

*`text_recognize` Es el la tarea pedida con el *`text_recognize` puntual, y su oferta es *gated por
punto de asistencia encima evidencia de admisión por
[*`recognition_admission_of`](../../../../src/visionset/inference/recognition.py), tan *`depth` es en
evidencia métrica: el grupo  *`served` y *`offers_for` tanto caer la oferta para una conexión cuyo
punto de asistencia exacto no es un admitido, entrada comisariada , local. Ninguna #motor embarca uno y ningún punto de asistencia está
admitido ([modelo *admission](model-admission.md#text-recognition-candidates)).

Una carrera que lo pide (*`task: text_recognize`) es el *pre-etiquetar corrido, resuelto por *`resolve_offers`: una
carrera que nombra ninguna tarea nunca lo pide, así que un familiar ofreciendo ambos *`text_detect` y el reconocimiento mantiene
contestar palabras tan antes. La #motor construye un *`TextRecognizer`, cuyo
*`recognize` regresos *`AssetRecognition`, cada *`RecognizedText` un *bbox, *obb o polígono con su serie,
confianza y un *`legible` bandera. El plan pide sólo las clases que designa una transcripción
(*`prompt_plan`, con *`not_a_text_class` para el resto), así que un *schema con ninguno está rechazado antes de cualesquier
carreras de modelo. *`recognized_annotations` Escribe cada texto como región del la clase pedida que admite
su forma, con la serie en el atributo de transcripción designado y el *legibility el atributo
falso para un texto ilegible. Un texto ninguna clase, o más de una clase, admite es *discarded y
contado más que asignado, y un texto ilegible junto a una clase sin *legibility el atributo es
*discarded también: no podría decir tan. El piso cae textosdeconfianza baja primero, y cada
anotación graba el modelo, revisión, tarea y apuntar como cualquier *pre-propuesta de #sello hace.

## Uno lanzador, *whichever la superficie pide

```mermaid
sequenceDiagram
    participant S as REST route, CLI or MCP tool
    participant R as visionset.inference.prelabel_run
    participant P as provider pool (served, never built)
    participant Q as JobQueue + uq_job_live_pre_label
    participant L as pre_label

    S->>R: prepare_job / batch / project _launch
    R->>P: served: set-up, runtime, device, weights
    R->>R: offers, batches, jobs, pinned schemas, live runs asked differently
    R-->>S: PreLabelLaunch, or one refusal before any row
    alt REST
        S->>R: enqueue_or_join_launch
        R->>Q: add_live per job (join if equivalent, else conflict)
        R-->>S: rows, joined flags (202)
    else CLI or MCP
        S->>R: run_launch
        R->>Q: add_live per job, row running as inline:host:pid:ticks
        R->>L: execute_pre_label, one job after another
        R-->>S: PreLabelFanOutReport
    end
```

Las tres superficies difieren sólo en entrega. Cada control atropella la **selección entera antes de que
cualquier cosa pasa**, así que unas hojas lanzadoras rechazadas el *workspace como  lo encontró. El *inline el informe
lista cada trabajo como *`completed`, *`joined` (la carrera equivalente de otra visita cubrió él), *`failed`,
*`cancelled` o *`skipped` (después de un fallo o anular); un fallo está informado en el informe y no
cria interior él, y trabajos antes de que  mantiene qué  introdujeron, así que el informe nunca alega
*atomicity. Ve [uno vivo *pre-etiquetar corrido por *job](jobs.md#one-live-pre-label-run-per-job).

Pruebas: *`tests/inference/test_prelabel_run.py` (*preflight, une, conflicto, informe),
*`tests/kernel/test_pre_label_runs.py` y *`tests/kernel/test_migrations.py` (el índice y
migración 35), *`tests/jobs/test_inline_tracking.py` (dueño y recuperación), y
*`tests/surfaces/test_pre_label_run_parity.py` (uno corre observado, y un conflicto, en cada puerta).

## La #sello de un modelo logra una emisión sólo después de una persona lo juzgó

```mermaid
sequenceDiagram
    participant M as model provider
    participant L as pre_label
    participant J as annotation job
    participant R as reviewer
    participant D as dataset
    participant X as release

    M->>L: regions with model_ref and confidence
    L->>J: enter_unreviewed (provenance model, frame pre_labeled)
    R->>J: confirm (annotated), edit geometry, or skip
    Note over J: an edit keeps provenance model and model_ref
    J->>J: complete refused while any frame is pre_labeled
    J->>D: promote the batch (judged frames only)
    D->>X: publish
    X-->>X: manifest copies labels with provenance, model_ref, confidence
```

Un *composite tubería, un detector cuyas cajas apuntan un *segmenter, cambia nada en esta
secuencia. Su origen de propuesta y el almacenado *`InferenceProvenance` llevar *`components`, las fases
en orden corrido con el último ser el autor de la #sello, y una propuesta es *stale cuándo la conexión de
cualquier fase, el modelo o la revisión ha cambiado, no sólo el último. Ve
[un *composite la #sello graba cada *stage](../decisions/a-composite-label-records-every-stage.md).

Nada un modelo propuso puede completar un trabajo, promueve o publicar mientras  es *`pre_labeled`; un
*skipped estancias de marco fuera de la emisión; un confirmado o editó uno llega todavía nombrando el modelo
y revisión que lo propuso, y la COCO exportación lleva ambos en su *`visionset` objeto.
*`tests/inference/test_model_label_release_path.py` Carreras esta ruta con un grupo de proveedor de la falsificación y
un *`http`-conexión escrita, así que  prueba el *lifecycle y el *provenance campos, no cualquier modelo.

## Narrado

[*`model-admission.md`](model-admission.md) Es qué puede ser ofrecido: la póliza
de admisión, el veredicto en cada punto de asistencia comisariado, y el artefacto manifiesta.

[*`providers.md`](providers.md) Es lo que una #motor declara, cómo  registra, la
versión lo clava tiene que llevar, y el *conformance *suite  tiene que pase.

[*`docs/content/inference.md`](../../inference.md) Es la superficie: las conexiones, por qué
nada está descargado en vuestro *behalf, las dos clases, por qué la revisión está clavada,
y donde tierra de pesos.

El *`http` la #motor rechaza *endpoint anfitriones bajo la póliza descrita en
[*`docs/content/security.md`](../../security.md) y
[Cuál anfitriones un *endpoint poder *be](../../inference.md#which-hosts-an-endpoint-may-be).
