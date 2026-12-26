# Ejemplos

Corrido estos ejemplos de la raíz de repositorio.  Cubren *workspace creación, *ingest,
anotación, verificación de emisión, y exportación a través del *SDK, RESTO *API, CLI, y *MCP.

| Ejemplo | Qué  demuestra |
| --- | --- |
| [*`sdk_end_to_end.py`](../../examples/sdk_end_to_end.py) | Crear un *workspace, imágenes de #sello, y verificar una emisión a través de la Pitón *SDK. |
| [*`ingest_end_to_end.py`](../../examples/ingest_end_to_end.py) | *Ingest *overlapping Directorios de imagen, inspecciona *deduplication, y aprobar un *partitioned lote. |
| [*`http_end_to_end.py`](../../examples/http_end_to_end.py) | Corrido el *workflow contra un servidor de HTTP local con un portador *token. |
| [*`cli_end_to_end.sh`](../../examples/cli_end_to_end.sh) | Crear una emisión de una concha y control CLI salida y códigos de salida. |
| [*`mcp_end_to_end.py`](../../examples/mcp_end_to_end.py) | Inicio *`visionset mcp` y correr el *workflow sobre *stdio. |
| [*`thirty_minute_flow.py`](../../examples/thirty_minute_flow.py) | Tiempo el *workflow de fotografías a un *YOLO exportación y cargar la salida con un entrenador. |
| [*`task_workflows.py`](../../examples/task_workflows.py) | Tomar cada cual de nueve tareas de marcaje de medios de comunicación generados a una exportación que una herramienta otro que *VisionSet lee. Ve [cada tarea, fin a *end](#every-task-end-to-end). |

```bash
uv run python examples/sdk_end_to_end.py
uv run python examples/ingest_end_to_end.py
uv run python examples/http_end_to_end.py
uv run bash examples/cli_end_to_end.sh
uv run python examples/mcp_end_to_end.py
uv run python examples/thirty_minute_flow.py
uv run python examples/task_workflows.py
```

Ninguno de las siete necesidades unos medios de comunicación binarios de cualquier amables más. Un vídeo está descodificado en el navegador, o por el sistema *FFmpeg
cuándo uno está instalado (un servidor-lado *ingest), así que ningún ejemplo necesita un programa descodificador, y *`ingest_end_to_end.py` y
*`thirty_minute_flow.py` es ambos *stills-único. *`task_workflows.py` Postes el clip generado enmarca la
manera los postes de navegador los marcos  descodificó. Ve [*ingest.*md](ingest.md) Para donde una importación de vídeo
de hecho vidas.

**Por qué *M3 tiene tres.** La regla de estar es un ejemplo  por hito. *M3  criterio de salida es
*el mismo flujo  tres maneras* - RESTO, CLI, *MCP - tan para este hito la cuenta es el
*deliverable más que una excepción a él. El tres corrido como matricial en CI, un trabajo cada cual, así que
un fallo nombra la superficie que rompió.

El HTTP, CLI y *MCP los ejemplos afirman sus resultados en el CI *`e2e` matriz. El
[*SDK](../../tests/examples/test_sdk_end_to_end.py) y
[*ingest](../../tests/examples/test_ingest_end_to_end.py) los ejemplos también corridos como *pytest pruebas de humo.
#Ci carreras [el treinta-minuto *flow](#the-thirty-minute-flow) de la **rueda instalada**, además de
  su [fuente-humo de nivel *test](../../tests/examples/test_thirty_minute_flow.py).

El *SDK, *ingest, HTTP, CLI y *MCP los ejemplos también corridos contra la **rueda instalada**, de un
directorio provisional fuera del repositorio, en el CI *`wheel` trabajo y en cada versión de Pitón
*`wheel-python-versions` portadas
([*`tests/packaging/test_installed_conformance.py`](../../tests/packaging/test_installed_conformance.py)).
Los ejemplos de Pitón corridos bajo *`python -I`, tan tampoco *`examples/` ni el directorio laborable es en
la ruta de importación, y el *venv  *`bin/` viene primero en *`PATH`, tan *`visionset` y *`python3` es la
rueda es. Ninguno del cinco necesita cualquier cosa del árbol de fuente. Para reproducir uno:

```bash
bash scripts/build_dist.sh
uv venv /tmp/vs && uv pip install --python /tmp/vs dist/*.whl
cd /tmp && PATH=/tmp/vs/bin:$PATH python -I "$OLDPWD/examples/http_end_to_end.py" /tmp/http-e2e
```

**Cross-paridad de superficie.** Los ejemplos asoman que cada obras de superficie; no asoman que los
cuatro acuerdan. [*`tests/surfaces/test_cross_surface_parity.py`](../../tests/surfaces/test_cross_surface_parity.py)
Carreras una mesa de operaciones - *schema versiones, creación de lote, la anotación escribe, la emisión
que publica, exportación y su control de consentimiento, *ingest, *dataset importación y su control de consentimiento, anulación
de trabajo - con la misma entrada en un fresco *workspace por superficie (el *SDK, RESTO, el CLI con
*`--json`, y *MCP). *Ids, *timestamps y las rutas son *scrubbed, y los resultados, los códigos de negativa y
detalles, y la lima exportada puesta con el contenido de cada lima *hash tiene que ser igual. Operaciones una
superficie no ofrece - creación de lote y la anotación escribe en el CLI, anulación de trabajo en el
CLI y *MCP, *dataset importación encima RESTO - es nombró filas en la misma lima, cada cual con su razón y la
frase en el *docs aquello lo declara, afirmado contra el árbol de orden real y lista de herramienta, así que
añadiendo un falla una prueba hasta los
movimientos de fila a la mesa a propósito.

Ellos *overlap por diseño y ninguno *subsumes otro. El *SDK el ejemplo anda el ciclo entero
y trata *ingest como uno escenifica de trece; el *ingest parones de ejemplo en un lote aprobado y
pasa su #periodo encima dónde las ventajas provienen - dos fuentes encima una lima, *dedup, progreso y el
por-informe de lima. Los tres ejemplos de superficie andan el ciclo entero otra vez, y qué  prueban no es
el ciclo pero la *superficie*. El flujodetreinta minutos lo anda una vez más y fines fuera del
producto, en un entrenador que carga qué salió.

## Qué las tres superficies no comparten

Conducción un ciclo tres maneras es lo que  marcas las diferencias *legible, y  son todo deliberados:

- ***Ingest Es asíncrono encima HTTP y síncrono sobre *MCP.** El *API respuestas 202 con una fila
  de trabajo y entrega la obra a un trabajador de fondo, así que unas urnas de cliente; el *MCP regresos de herramienta cuándo la
  obra está hecha. Un *stdio el servidor tiene ningún trabajador para entregar cualquier cosa a, así que un trabajo un agente tuvo que encuestar
  bloquearía para exactamente mientras haciendo la obra. Capacidad misma, dos formas sinceras - y el
  remedio para un interrumpido *MCP la carrera es para llamar *`ingest` otra vez, el cual es libre.
- **HTTP único carga bytes.** Inscripción sobre el *API es cargar-único, porque un cliente de HTTP
  tiene bytes y no una ruta en el servidor  *filesystem; el CLI y *MCP ambas mano sobre una ruta,
  porque ambos corrido junto al *workspace. El contenido del servidor-dirigió escenificar el área existe para
  exactamente que vacío y tiene no otra visita.
- **Único *MCP tiene que escala sus coordenadas.** *`get_asset_image` Envía un preestreno *capped en 256
  píxeles en su borde largo mientras geometría de anotación es siempre en los píxeles propios de la ventaja, así que unas
  medidas de agente en una enmarcan y escribe en otro. No otra superficie asoma una imagen en absoluto.
- **El paseo de ciclo del CLI escribe ninguna #sello.** *`job mark` Los récords progresan sólo, así que una emisión de
  un paseo que sólo marca honestamente informa *`annotation_count: 0`; *`visionset annotation` escribe
  las #sello de un *JSON *payload.

---

# El *SDK ejemplo

## El ciclo

| Fase | Qué pasa | Poseído por |
| --- | --- | --- |
| *Workspace | *`WorkspaceService.init` crea *`visionset.db` y *`blobs/` | [*workspaces.*md](workspaces.md) |
| Suscribe | *`event_bus.subscribe(DomainEvent, ...)` - el coger-todo, emparejado por tipo | [casos.*md](events.md) |
| Proyecto | *`ProjectService.create` - el 1:1 *dataset está creado en la misma transacción | [proyectos.*md](projects.md) |
| *Schema | *`SchemaService.create_version` - Versión 1 del contrato de marcaje | [*schemas.*md](schemas.md) |
| Fuente | seis generó *PNGs escrito a *`incoming/`, registrado como un directorio de imagen | [fuentes.*md](sources.md) |
| Ventajas | *`IngestService.ingest` - *hashed, almacenó una vez, y puesto en un lote de borrador | [*ingest.*md](ingest.md) |
| Lote | *`approve(BySize(size=3))` → 2 trabajos, *schema clavados | [lotes.*md](batches.md) |
| Obra | *`JobService.start` / *`next_pending` / *`mark`, una ventaja intencionadamente *skipped | [trabajos.*md](jobs.md) |
| #Sello | *`AnnotationService.add` - una caja, un polígono y una etiquetademarco entero por ventaja | [anotaciones.*md](annotations.md) |
| Tronco | *`DatasetService.promote` - cinco ventajas, no seis | [*datasets.*md](datasets.md) |
| Emisión | *`ReleaseService.publish`, entonces *`verify`, *`manifest` y *`assignment` | [emisiones.*md](releases.md) |

## Tres cosas  está construido para demostrar

**Un *skipped la ventaja resuelve su trabajo pero nunca logra el tronco.** Uno de los seis marcos es marcado
*`skipped` en vez de ser *labeled. Aquello es bastante para *`JobService.complete` - *`skipped` es en
*`SETTLED_PROGRESS`, el conjunto nombrado para *-no-bloque-conclusión* - pero  es ausente de
*`PROMOTABLE_PROGRESS`, así que el tronco acaba con cinco ventajas. Dos conjuntos, dos cuestiones, y el
ejemplo hace la diferencia visible más que describirlo.

**Publicando dos veces de un tronco sin cambios produce el documento idéntico.** El ejemplo
publica *`v1.0`, cambia nada, y publica *`v1.1`; las dos emisiones llevan el mismo
*`manifest_hash` y por tanto compartir uno *blob. Aquello es una consecuencia  del manifestar siendo una función
pura de contenido - no *timestamp, ninguna etiqueta, ninguna emisión *id interior él - más que algo el
servicio arregla.

**El manifestar *hash todavía difiere entre dos carreras, y aquello es correcto.** Un manifestar ventaja
de nombres y anotación *ids, los cuales son frescos *UUIDs cada vez; un manifestar *hash es un **snapshot*
identidad, no una identidad de contenido universal. Qué aguanta a través de las carreras es la ruptura : *`assign_split`
tonos en *`content_hash`, y los marcos son generó *deterministically de su índice, así que la misma
 tierra de cuadros en los mismos pliegues en cada máquina. La prueba de humo afirma exactamente aquello -
comparando pliegues por contentar *hash, nunca por *id.

## Cada paso pasa por el servicio que lo posee

Aquella frase utilizó para llevar una excepción. Creando un *`Asset` tuvo ninguna puerta, así que el ejemplo escribió
la fila a mano - a través del mismo puerto público unos usos de servicio, comentados como el coloca
 logró abajo uno, y *flagged en tres limas como algo #20 eliminaría.  Hizo:

```python
incoming = _write_frames(dest / "incoming", FRAME_COUNT)
source = sources.register_images(project.id, incoming)
ingested = ingest.ingest(source.id, batch_name="batch-001")
```

Los marcos van a disco, la carpeta está registrada como un origen, y [*ingest](ingest.md) *hashes
les, almacena los bytes una vez y les pone en un lote de borrador - cuál es lo que  una visita real hace con
una carpeta real de fotografías. *`BatchService.create` Desaparecido del ejemplo junto con él:
el *ingest es lo que marcas el lote ahora.

Los marcos son todavía generados por el ejemplo  propio seis-tachar *PNG *encoder más que por Almohada,
el cual es una dependencia  estos días. Sus bytes están fijados, y aquello es el punto : la identidad de
una ventaja es el *SHA-256 de su contenido y los tonos de ruptura encima contentan *hash, así que la misma tierra
de cuadros en los mismos pliegues en cada máquina. (El [*ingest *example](#the-ingest-example) coge
 Almohada - no está llevando una riña de determinismo sobre pliegues.)

## Por qué tres clases para "dos clases"

Un *`LabelClass` acepta un *conjunto* de geometrías, así que una clase podría llevar todo tres formas - y
estos son tres clases  en todo caso, porque  significan tres cosas diferentes más que tres
formas de una cosa. *`stop-sign`, *`lane-marking` y *`weather` es lo que una ontología parece;
una clase sola que acepta una caja y un esbozo es qué un *objeto* parece de dos
distancias. Exactamente uno
atribuye está *requerido* (*`occlusion` en *`stop-sign`), el cual es lo que  marcas
*`MissingRequiredAttribute` una regla viva en el ejemplo más que un párrafo.

## #Ninguno medios de comunicación comprometidos, nunca

Los marcos están construidos por a escasos *PNG *encoder utilizando sólo *`zlib` y *`struct`: una firma, un *IHDR
*chunk, *zlib-filtro comprimido-0 *scanlines en *IDAT, y *IEND.  Estuvo escrito cuándo *M1 tuvo ninguna biblioteca
de imagen para apoyar encima, y  se queda para la razón en la sección encima más que fuera de morriña.
*v1 De este producto embarcó 929 MB de imágenes a *git historia, el cual es por qué *`**/workspace-data/`
está ignorado y por qué un ejemplo que cuadros de necesidades hace su propios.

---

# El *ingest ejemplo

Dónde [*`sdk_end_to_end.py`](../../examples/sdk_end_to_end.py) trata *ingest como uno escenifica,
[*`ingest_end_to_end.py`](../../examples/ingest_end_to_end.py) es aproximadamente nada más. Él *ingests una
carpeta de cincuenta fotografías con una archivan aquello no es una imagen, *re-*ingests la misma carpeta para
asomar aquello crea nada, *ingests una segunda carpeta que *overlaps el primer por contenido, y parones
en un lote aprobado cortado a dos trabajos. Nada está anotado y nada está liberado. El vídeo no
es ejercitado: descodificación uno necesita el navegador o un instalado *FFmpeg, el cual un ejemplo no asume
 - ver [*ingest.*md](ingest.md#server-side-video-ingest).

## Qué  hace

| Fase | Qué pasa | Poseído por |
| --- | --- | --- |
| Proyectar | *`ProjectService.create` + *`SchemaService.create_version` - una clase, porque la aprobación necesita una versión para clavar | [proyectos.*md](projects.md), [*schemas.*md](schemas.md) |
| Fuente | *`register_images` sobre una carpeta de 50 fotografías sintéticas más un *`notes.txt` | [fuentes.*md](sources.md) |
| Ventajas | *`IngestService.ingest` → **50 ventajas** en un lote de borrador; *`notes.txt` es uno informó *`IngestFailure` | [*ingest.*md](ingest.md) |
| Progreso | *`IngestService.get(job_id)` → *`processed=50`, *`total=50` | [*ingest.*md](ingest.md) |
| Lote | *`approve(BySize(size=25))` → 2 trabajos de 25, *schema clavados | [lotes.*md](batches.md) |
| *Re-Correr | la misma fuente otra vez → *`created=0`, *`deduplicated=50`, ventaja misma *ids | [*ingest.*md](ingest.md) |
| Segunda carpeta | 2 byte de fotografías-idéntico a la primera carpeta es, 8 nuevo → una *fuente* diferente, *`created=8` | [fuentes.*md](sources.md) |
| Preestrenos | cada ventaja lleva un *`thumbnail_hash` | [medios de comunicación.*md](media.md) |

## Tres cosas  está construido para demostrar

**Un directorio declara su total antes de la primera lima.** *`IngestJob.processed` Sube a 50
contra *`total=50`, ambos escrito a la fila como la carrera va, el cual es qué les hace *pollable
de otro proceso más que un valor de regreso vistió arriba tan progreso. La lima perdida está
informada, no *skipped: *`notes.txt` produce uno *`IngestFailure` - *`name`, *`kind`, *`reason`, donde
la razón nunca repite el nombre así que una superficie puede agrupar por amable en vez de leer prosa - y
el corrido todavía acaba *`completed`, porque adivinando cuál archiva un operador significó a la oferta es una
póliza  el *kernel  sería inventar.

**Dos fuentes diferentes pueden aguantar la misma ventaja, y la identidad no se preocupa cuál cogía allí
primero.** La segunda carpeta es un distinto *`Source` - un directorio diferente es un origen diferente  -
pero dos de sus fotografías son byte -idénticos a unos la primera carpeta ya *ingested, y
el contenido que dirige les colapsa encima vista: *`created=8` para diez limas ofrecieron, no diez. Su
origen grabado se queda la primera carpeta es, porque el origen es *provenance y *provenance nunca es
reescrito una vez una ventaja existe.

***Re-*ingesting Una fuente es un no-*op que todavía tiene éxito.** Corriendo *`ingest` otra vez sobre la fuente
misma exacta crea nada (*`created=0`, *`deduplicated=50`) y regresa la misma ventaja *ids en un
lote de borrador nuevo, porque un lote es una unidad efímera  de obra y dos legítimamente puede nombrar las mismas
 ventajas. Aquello es el remedio entero  para una carrera interrumpida: el contenido que dirige significa un rehacer
costes *re-*hashing y nada más.

El *stills es la obra de la almohada - una dependencia real desde entonces #16 - escrito con *`write_stills`, un generador
de píxel determinista pequeño que deja la segunda reutilización de carpeta un par de índices del
primer y coger byte-idéntico *overlap sin copiar una lima.


---

# El ejemplo de HTTP

## Qué  hace

| Fase | Qué pasa |
| --- | --- |
| *Setup | *`WorkspaceService.init` entonces *`TokenService.create` - el último *SDK las líneas en la lima |
| Sirven | *`visionset server --host 127.0.0.1 --port <free> --workspace <root>` como *subprocess, encuestados en *`/health` hasta que  contesta |
| Proyecto | *`POST /projects`, *`POST /projects/{p}/schema/versions` |
| Carga | *`POST /projects/{p}/sources/images` - cuatro *PNGs como *`multipart/form-data`, construyó a mano |
| *Ingest | *`POST /sources/{s}/ingest-jobs` → **202** + *`Location`, entonces *`GET /ingest-jobs/{id}` hasta que  resuelve |
| Lote | *`approve` con *`{"kind": "by_size", "size": 2}` → *`start` → *`GET /batches/{b}/jobs` |
| Anotar | por trabajo: *`start`, *`GET /jobs/{j}/next?n=10`, *`POST …/annotations`, leído les atrás, *`PUT …/progress`, *`complete` |
| Tronco | *`complete` → *`promote` → *`GET /datasets/{d}/stats` |
| Emisión | *`POST /datasets/{d}/releases`, *`GET …/manifest`, *`GET …/verify` |
| Exportación | *`GET /formats` → *`POST /releases/{r}/export?format=coco` → una cremallera encima Receta |
| de disco | *`POST /projects/{p}/preprocessing-recipes`, entonces *`POST /releases/{r}/export?target=yolo11&recipe=yolo-640` - rechazó **409 *`LOSSY_EXPORT_NOT_CONSENTED`** hasta *`allow_lossy=true` - y el archivo está abierto para *`preprocessing.recipe_hash` en *`visionset-export-report.json` y un *`labels/train/<hash>-aug1.txt` junto a sus Píxeles |
| de imagen | *`GET /projects/{p}/assets/{a}/content`, *hashed contra la ventaja  *`content_hash` |
| Negativa | la misma petición sin *`Authorization` encabezamiento → **401 *`UNAUTHORIZED`** |

## Cuatro cosas  está construido para demostrar

**El contrato es *reachable de cualquier cosa aquello habla HTTP.** El paseo utiliza *`urllib.request` y
nada más - no *`httpx`, no *`requests`, no *`curl`. Aquello es dos riñas  inmediatamente: *`httpx` es una
*dependencia* de desarrollo, así que un ejemplo que lo utiliza podría no corrido de una rueda instalada; y un
contrato sólo un cliente listo puede conducir no es realmente un contrato. El *multipart el ente es veinte-líneas
extrañas en la lima, escrito fuera más que delegado, y  es el precio  de la reclamación.

**El servidor de hecho inicios.** [*`tests/cli/test_server.py`](../../tests/cli/test_server.py) Parches
*`uvicorn.run` y afirma las riñas, el cual es bien para una prueba de unidad y dice nada aproximadamente
si el proceso viene arriba. Este ejemplo ata un puerto efímero, desova la orden embarcada
en contra lo, y esperas para *`/health` - el *unauthenticated ruta, y por eso el *readiness
sonda. Si el proceso muere en *startup el ejemplo informa su código de salida más que cronometrar fuera y
leyendo como una máquina lenta.

**Lanzador-y-urna, el cual #ninguno otros espectáculos de ejemplo.** *Ingest Encima regresos de HTTP antes de la obra ,
así que el cliente mira una fila de trabajo. El ejemplo cuenta sus urnas y pone el número en su resumen,
el cual es una manera pequeña  de decir fuera de fuerte que al menos un viaje de ronda pasado después de la lancha.

**El manifestar llega byte para byte.** *`sha256(body) == release["manifest_hash"]` Es la aserción
mejor sola en el paseo: las corrientes de ruta el almacenados *blob, y una complexión que *parsed y *re-vertió
el documento pondría su propio *JSON *encoder entre un cliente y los bytes el *hash es *de*. Nada
más en el paseo notaría.

## Qué intencionadamente no necesita

Ninguna biblioteca de cliente del HTTP, ningún *`jq`, y ninguna lima encima disco para sus entradas - el cuatro *PNGs está
construido en memoria y cargado como bytes, porque aquello es lo que  un cliente de HTTP tiene. Su un requisito
es que *`visionset` es en *`PATH`, el cual *`uv run` arregla.

---

# El CLI ejemplo

## Qué  hace

*`examples/cli_end_to_end.sh` Es *M3  criterio de salida - *el ciclo lleno sin tocar Pitón* -
escrito como la cosa que el criterio describe.  Corre *`visionset init`, *`project create`,
*`schema apply`, *`ingest`, *`batch approve/start/complete/promote`, un *`job` bucle, *`release
publish/verify`, *`format list` y *`export`, entonces *`recipe create`, un *`export --check` *preflight y un segundo *`export --target
yolo11 --recipe yolo-640`, y entonces afirma - en la emisión  *`--json`, y en el informe de la
exportación de receta y su tres *`-aug1` variantes de tren. La emisión No aguanta ninguna #sello, así que el
*preflight encuentra nada para caer y sale 0, y la exportación necesita no *`--allow-lossy`; el ejemplo
de HTTP es el  aquello cumple la cuestión de consentimiento.

## Tres cosas  está construido para demostrar

***Ids Viaje en *stdout.** *`WS=$(visionset init "$DEST/ws")`, *`BATCH=$(visionset ingest …)`, y
cada listado leído con *`tail -n +2 | awk '{print $1}'` - cuál obra porque un encabezamiento siempre
las huellas y la primera columna es siempre un *id. Nada aquí *parses prosa.

**El *workspace está declarado una vez.** *`export VISIONSET_WORKSPACE="$WS"` Después de *`init`, y ninguna orden
después de que aquello lleva *`-w`. Aquello es el entorno -rama variable de la regla de resolución, y  es
la rama  un guión tendría que utilizar: la bandera es para un un-fuera, y el paseo ascendente es para una persona
que está en un directorio de proyecto.

***`--json` Es bastante estable para afirmar encima.** Paso 9 pipas *`release list --json` a través de *`python3`
y comprueba el *envelope, la etiqueta, la cuenta de ventaja y la receta de ruptura - cuál *es* el "*`--json`
establo de salidas, documentó criterio" de aceptación de las formas, probado más que prometió.

 hay un cuarto, al final: una negativa deliberada. Editorial *`v1.0` dos veces sale 1 con uno
sentencia en *stderr, y el guión afirma que  hizo. Una orden dentro de un *`if` la afección no tropieza
 *`set -e`, el cual es lo que  las marcas que demuestran un fallo seguro.

## Qué intencionadamente no necesita

**Medios de comunicación de cualquier clase.** Sus imágenes son seis *PNGs plus un *`notes.txt` aquello es intencionadamente no una
imagen, así que el por-informe de lima tiene algo en él. **Ningún *`jq`**, porque el formato de columna está
diseñado para ser leído con *`awk`. **Ningún *`curl` y ningún servidor**:
las #CLI llamadas el *SDK en-proceso, el cual es el punto entero  de él siendo un *sibling del RESTO *API
más que un cliente de él.

*`python3` Parece dos veces - una vez para escribir *PNGs, porque una concha puede no, y una vez para afirmar en un *JSON
documento. Tampoco toca el *SDK.

## La nota sincera  lleva

Cada ventaja en esta carrera es marcada *`annotated` y lleva **ninguna #sello**. Dibujando una caja es la aplicación
trabajo; *`visionset job mark` récords que alguien  él. Así que la emisión informa
*`annotation_count: 0`, el manifestar dice tan, y la prueba de humo afirma él - más que el guión
tranquilamente dejando la impresión que una terminal puede etiquetar imágenes.

---

# El *MCP ejemplo

## Qué  hace

| Fase | Qué pasa |
| --- | --- |
| *Setup | *`WorkspaceService.init` - el único *SDK línea.  Crea el *workspace antes de los inicios de servidor. Un agente cuyo servidor tiene ninguno puede llamar *`init_workspace`, el cual no toma ninguna ruta, así que dónde el *workspace va se queda la elección del operador |
| Conecta | *`stdio_client(StdioServerParameters(command="visionset", args=["mcp", "--workspace", root]))` → *`ClientSession` → *`initialize()` |
| Descubrir | *`list_tools()` → las herramientas este servidor anuncia, entonces *`list_projects` en un vacío *workspace |
| Proyecto | *`create_project`, *`create_schema_version`, *`get_schema` |
| *Ingest | *`ingest` con una **ruta local** - una llamada, y  regresa cuándo la obra está hecha |
| Lote  | *`approve_batch(jobs_of=2)` → *`start_batch` |
| Cariz | por ventaja: *`get_asset_image` → un *base64 bloque de imagen junto a *`width`/*`height`/*`image_width`/*`image_height`/*`scale` |
| Anotar | *`add_annotations` con cada borde multiplicado por *`scale`, entonces *`set_asset_progress` para el resto, entonces *`complete_job` |
| Tronco | *`complete_batch` → *`promote_batch` → *`dataset_stats` |
| Emisión | *`publish_release`, *`list_releases`, *`verify_release` |
| Exportación | *`list_formats` → *`export_release(format="coco", dest=…)` - un directorio, no un archivo; un *`format` alocuciones ningún entrenador, así que esto es la llamadadeformato sencillo  y la fila de Receta abajo es la misma emisión dirigida por *`target` |
| Receta | *`create_preprocessing_recipe`, *`list_preprocessing_recipes`, entonces *`export_release(target="yolo11", recipe="yolo-640", allow_lossy=True, dest=…)` - el resultado  *`preprocessing` nombres la receta bajo su *hash y mapas el pliegue de tren  *`-aug1` variante a su fuente, y ambas limas son encima Negativa |
| de disco | *`publish_release` en la misma etiqueta → un **resultado** que lleva un error *envelope, *`retry_with` *null |

## Cuatro cosas  está construido para demostrar

**El transporte, el cual nada más probó.** Cada prueba debajo
[*`tests/mcp/`](../../tests/mcp/) paseos el protocolo sobre un *paired en-interior de corriente de la memoria un
proceso. Aquello prueba las herramientas ellos y dice nada sobre la pipa. Entretanto
[*`tests/cli/test_mcp_command.py`](../../tests/cli/test_mcp_command.py) alfileres *`visionset mcp`
exhaustivamente - y *mocks *`subprocess.run`, tan antes de este ejemplo ningún *JSON-*RPC el byte hubo nunca cruzó
que orden. Aquí las huevas de cliente exactamente lo que un *MCP huevas de configuración, y el *workspace
viajes la manera él realmente viajes: resuelto por el CLI, abrió una vez para correr cualquier migración, declarado en
*`VISIONSET_WORKSPACE`, y heredado por el servidor  empieza.

**Una sesión para el paseo entero.** *`tests/mcp/_flow.py` Abre una sesión fresca por llamada, el cual es
conveniente para una prueba y no es qué un cliente hace. Holding un abierto es seguro porque el servidor
abre y cierra el *workspace *dentro de cada llamada de herramienta* - así que un largo-la sesión vivida aguanta no *SQLite
mango y cierra nadie fuera de *`visionset server`.

**Los píxeles un agente ve no es el marco sus coordenadas viven en.** Los marcos son 640×480 a propósito
. El preestreno es *capped en 256 píxeles en su borde largo, así que qué llega es 256×192 y
*`scale` es 2.5. Cada caja el ejemplo entrega está multiplicado por él, y la prueba de humo afirma
*`scale > 1` - porque si un cambio futuro hizo preestrenos medida llena, el ejemplo todavía pasaría
mientras demostrando nada. Un *unscaled la caja sería individualmente verosímil y uniformemente mal,
y nada río abajo lo podría detectar: cada número sería en la gama y cada forma bien formaron.

**Una negativa es un resultado , no un error.**  Hay dos formas de fallo sobre *MCP. Un *malformed
*la petición* vuelve con *`isError` conjunto y el *validator  ruta de campo; una negativa de ámbito vuelve
como un resultado normal cuyo *payload es un error *envelope, porque la llamada era bien formada y la
respuesta es núm.  Los fines de ejemplo en la segunda clase y comprueba cada clave - que el *`code` es
*`RELEASE_TAG_TAKEN`, tan encima RESTO, y que *`retry_with` es ***null**, porque una emisión es inmutable
y ninguna bandera hace un *reused obra de etiqueta. Aquello es la distinción  un código de estado no podría llevar.

## Qué intencionadamente no necesita

Ninguna dependencia de desarrollo: *`mcp` es un *runtime dependencia, así que su cliente barcos medios con el
envase, y el *async el puente es *`asyncio.run` de la biblioteca estándar más que el *`anyio.run`
el uso de pruebas. Ningún servidor, ningún puerto. Su un requisito es *`visionset` en *`PATH`.

---

# El flujodetreinta minutos

## Qué  hace

*`examples/thirty_minute_flow.py` Es la frase el producto existe para, escrito como programa:
cincuenta fotografías acaecen cincuenta cajas, una emisión verificada y un *YOLO *dataset *`ultralytics` apalabra
 carga.  Conduce el *SDK la manera el [*SDK *example](#the-sdk-example) hace y fines donde ninguno del
 otros hacen — en un entrenador que lee la salida.

## Qué lo hace diferente del otro cinco

** Es una puerta  más que una demostración.** Cada fase está nombrada, cronometrado y afirmado contra una
#muro-techo de reloj, así que un cambio que marcas el ciclo más lento falla más que ser notado más tarde
por alguien con un *stopwatch. El otros cinco afirman en resultados; esto uno afirma en resultados y
encima cuánto tiempo  tomaron.

**#Ci carreras él de la rueda instalada.** El *`30-minute flow (wheel, end to end)` el trabajo construye la
distribución, instala él a un entorno virtual vacío junto con *`ultralytics`, y corre
esta lima de un directorio laborable que no es el repositorio. Qué  ejercita es por tanto lo que
*`pip install visionset` da alguien — puntos de entrada y *plugin el descubrimiento incluido — más que
qué una fuente *checkout pasa para resolver. Aquello es el medio ninguna fuente-árbol *suite puede cubrir, y
es por qué este ejemplo es también el control la beta no puede embarcar sin.

**Localmente  degrada honestamente.** Corrido contra el árbol de fuente él *skips el *`ultralytics` paso cuándo
la biblioteca es ausente y dice tan, más que pasar tranquilamente con la última fase que pierde.
*`tests/examples/test_thirty_minute_flow.py` Carreras la misma lima en proceso en cada empujón, el cual es
la mitad barata .

## Qué  necesita

**#Ninguno medios de comunicación binarios en absoluto.** Sus cincuenta fotografías son Almohada   obra, el mismo *`write_stills`
*helper el *ingest usos de ejemplo. *`ultralytics` Es opcional localmente y requerido en CI.  Escribe
a *`./thirty-minute-flow` sin riña, o *wherever te nombre.

# Cada tarea, fin para acabar

## Qué  hace

[*`examples/task_workflows.py`](../../examples/task_workflows.py) Toma cada cual tarea requerida a través de
uno *lifecycle, en uno *workspace, con uno proyecta por tarea:

```mermaid
flowchart LR
    M["generated media<br/>stills, clip frames, PCD scans"] --> I["ingest under<br/>4 capture groups"]
    I --> A["author<br/>(SDK)"]
    A --> R["review: one label<br/>sent back, corrected"]
    R --> P["accept, complete,<br/>promote"]
    P --> C["quality report,<br/>remove one asset,<br/>correction batch"]
    C --> S["publish v1,<br/>grouped split, verify"]
    S --> X["recipe where allowed,<br/>preflight, export"]
    X --> O["independent<br/>consumer"]
```

Cada fase pasa por el servicio que lo posee. La reseña es el trabajo   mesa de progreso propio:
cada ventaja está entregada (*`review_pending`), uno está enviado atrás (*`annotated`), su primera #sello está
corregida y *resubmitted, y todos están aceptados. Después de que ascenso el informe de calidad tiene que aguantar ningún
asunto bloqueador, una ventaja está sacada del tronco, y un lote de corrección edita la #sello de
una segunda ventaja. La emisión está cortada por *`group_by="group_label"` en 0.5/0.25/0.25 encima cuatro grupos de captura,
así que cada totalidad de tierras del grupo en una pliega. Consentimiento de exportación está dado sólo para qué el *preflight
informado (*`allow_lossy=report.consent_required`).

```bash
uv run python examples/task_workflows.py                     # into examples/workspace-data/task-workflows
uv run python examples/task_workflows.py ./scratch --only obb,tracking
uv run python examples/task_workflows.py ./scratch --only augmentation --train
uv run python examples/task_workflows.py ./scratch --train   # adds the training steps
```

Sin las bibliotecas de lector la carrera toma unos cuantos segundos y graba cada tercer-consumidor de fiesta
como *`skipped`. *`VISIONSET_REQUIRE_READERS=1` Turnos un *skip a un fallo.
[*`tests/examples/test_task_workflows.py`](../../tests/examples/test_task_workflows.py) Carreras él en
el existiendo *`python` trabajo: cada tarea logra una emisión verificada, la ventaja comisariada es en ninguna
emisión, ningún grupo de captura *straddles dos pliegues, y el *augmentation la negativa y el tren de la carrera-los
controles únicos corrieron.

## La ruta de cada tarea

Los autores de ejemplo cada #sello a través del *SDK. La otra columna de rutas nombres donde una persona
 la misma obra. Las #CLI #sello de autores con *`visionset annotation` y *`pre-label`.

| Medios de comunicación | de tarea | Otras rutas para *authoring | *Pre-procesando en el ejemplo | Exporta profundidad | y Consumidor leídos |
| --- | --- | --- | --- | --- | --- |
| Clasificación | *stills | controles de etiqueta del navegador, RESTO, *MCP | *letterbox y *`hflip` en *`classification-dir` | *`classification-dir`, *`yolo11` objetivo | *`ultralytics`: cargado, entrenó una época (*`classification-dir`) |
| *Bounding-detección de cajas | *stills | herramienta de caja del navegador, RESTO, *MCP | *letterbox y *`hflip` en el *`yolo11` objetivo | *`coco`, *`yolo11` objetivo | *`pycocotools`: cargado; *`ultralytics`: cargado, entrenó un Caso |
| de época segmentación | *stills | polígonos: navegador, RESTO, *MCP; máscaras: el pincel del navegador, RESTO, *MCP, *SDK, *importers | *letterbox y *`hflip` en el *`yolo11` objetivo | *`coco`, *`yolo11` objetivo | *`pycocotools`: las máscaras descodificaron; *`ultralytics`: cargado, entrenó una época |
| segmentación Semántica | *stills | máscaras: el pincel del navegador, RESTO, *MCP, *SDK, *importers; los polígonos del navegador son *rasterized encima exportar | *`hflip` | *`segmentation-png` | lector de Ejemplo (Almohada); *`torch`: un pequeño *conv la red entrenó 40 pasos, caídas de pérdida |
| Orientaron cajas | *stills | navegador herramientadecajas orientadas, RESTO, *MCP | *`hflip` en *`dota` | *`dota`, *`yolo-obb` | *`ultralytics` *DOTA convertidor: leído, emparejado contra el *`yolo-obb` exportación, entrenó una época en el árbol convertido |
| *Keypoints y posar | *stills | RESTO, *MCP, *SDK, *importers, o el navegador  *keypoints herramienta | *`brightness_contrast` (los dedos están rechazados bajo un objetivo de pose) | *`coco`, *`yolo11` objetivo | *`COCOeval`: *keypoint *AP 1.0 en contra él; *`ultralytics`: cargado, entrenó una época |
| 2#D caminos | *stills | navegador *polyline herramienta, RESTO, *MCP | *`hflip` en *`tusimple` | *`tusimple`, *`culane`, *`openlane-2d` | lectores de Ejemplo: cada *TuSimple muestra dentro 1 *px de un camino dibujado, *flipped variantes *mirrored; *CULane filas *parsed |
| el vídeo que sigue | cuatro generó clips, enmarca *posted como los postes de navegador les | importación de vídeo del navegador y la #panel de Pistas, RESTO | ninguno: *`unverified` para pistas | *`mot`, *`cvat-video` | *`motmetrics`: *MOTA y *IDF1 1.0 en contra él, cambios de coste de intercambios de identidad; *`cvat-video` pistas *parsed |
| Punto-nube *cuboids | generado binario *PCD escáners con un automovilísticos-*sized navegador | de grupo *cuboid herramienta y 3D vista, RESTO, *MCP; *`kitti` y *`nuscenes` *importers | rechazado por *preflight: una receta transforma imágenes sólo | *`kitti` | *`pykitti` lee la calibración y el escáner cuándo instalados; #sello de ejemplo *parser; la caja exportada encierra igual señala el dibujado *cuboid  |
| *Augmentation (*`augmentation`) | *stills: muchos coches, pocos signos, algunas imágenes con nada | herramienta de caja del navegador, RESTO, *MCP; la receta también del editor de receta del navegador o *`visionset recipe create --preset detection --balance uniform` | *`object_safe_crop`, entonces el *`detection` *preset, *`uniform` saldo, 4 variantes como máximo | *`coco`, *`yolo11` objetivo, cada cual con la receta; *`yolo11` sin él | *`pycocotools`: cargado, etiqueta contado contra el informe; *`ultralytics`: cargado, entrenó una época; controles de ejemplo de pliegues, cuentas y *replay |

## El *augmentation carrera

*`augmentation` Es detección otra vez con una receta de formación una persona utilizaría: el *`detection`
[*preset](preprocessing.md#presets) leído del catalogar con *`recipe_preset("detection")`, un
*`object_safe_crop` delante de él ( tiene que venir antes de cada paso que movimientos una #sello), y un
*`uniform` [*balance](preprocessing.md#balancing-classes). El *schema es intencionadamente *lopsided: una
imagen en tres controles un automovilísticos y un signo, uno aguanta tres coches, y uno aguanta nada y está entregado
tan anotado sin #sello. El corrido entonces espectáculos, en orden:

1. **El consentimiento es sinceramente requirió.** *`coco` Escribe cada caja, así que su *preflight sin la receta
   pide ninguno; con la receta  informa las #sello la cosecha y la gota de agujeros o cortado abajo.
   La exportación sin *`allow_lossy` cria *`LossyExportNotConsented` y el destino nunca es
   creó. La exportación que sigue pases exactamente *`allow_lossy=report.consent_required`.
2. ***`pycocotools` Lee el *`coco` exportación de la receta.** Su cuenta de #sello sobre los tres pliegues
   *equals las #sello de la emisión más cada copia el saldo planeado, menos las copias el informe
   dice el *augmentation corte, y ninguna imagen de variante es en la validación o lima de prueba.
3. **Tren sólo.** Un *`yolo11` exportación sin la receta y uno con él está comparado lima por lima:
   cada validación e imagen de prueba y la #sello es byte-idéntico, y cada *`-aug` la lima es bajo
   *`train`.
4. **El *preflight es qué estuvo escrito.** *`assess_recipe` Antes de la exportación y el informe después de que
    acuerda en el saldo, las limas por pliegue, las variantes y las copias cortaron; las limas de
   #sello de la variante aguantan como máximo las copias planeadas por clase. Aumentos de signo hacia el objetivo y aumentos automovilísticos
   con él, porque una variante copia cada #sello en su imagen y el automovilístico-y-imágenes de signo son los
    equilibró.
5. **El informe *replays.** *`replay_export_report(read_export_report(...), export_environment(drivers))`
   Respuestas *`match`.
6. ***`ultralytics` Cargas la exportación equilibrada**, y con *`--train` entrena uno *CPU época encima lo.

Una carrera grabada (*`--only augmentation --train`, *`VISIONSET_REQUIRE_READERS=1`, *CPython 3.13 encima
Linux *x86_64, *`ultralytics` 8.4.220, *`pycocotools` 2.0.11): 11 liberó ventajas y 20 #sello;
el *`coco` *preflight con la receta informa 1 #sello caída y 7 corte abajo; el saldo toma
signo de 2 a 8 entrenando #sello (objetivo 8) y coche de 8 a 14 con 6 variantes sobre el dos
automovilístico-y-firma entrenar imágenes; 11 #sello de variante están escritas (6 coche, 5 signo, 1 corte);
*`pycocotools` cuentas 31 #sello (21 tren, 5 *val, 5 prueba); 6 planes *replay como *`match`; los fines
de época con pérdidas finitas. *`pycocotools` Y *`ultralytics` es el tercer-lectores de fiesta; el pliegue,
cuenta y *replay los controles son el ejemplo   propios y corridos sin ellos.

Una lima de vídeo real está descodificada en el navegador por *WebCodecs, o por un instalado *FFmpeg; ve
[*ingest](ingest.md#server-side-video-ingest). Los postes de ejemplo los marcos un cliente ya
materializado al vídeo-sesión de importación, sin descodificador implicó. Un *labeled *nuScenes o *KITTI *dataset está importado a través del CLI o *MCP con
*`visionset import`; [*import](import.md#formats) da los diseños, y controlesdedatos reales son optar-en
(ve [dónde el dato viene *from](#where-the-data-comes-from)).

## Corriendo los lectores

Los lectores provienen el *`yolo`, *`coco` y *`mot` grupos de dependencia en el cerró versiones. Puesto
les en un entorno separado: el *`ultralytics` la rueda embarca un superior-nivelar *`tests` envase que
sombras este repositorio es.

```bash
uv export --locked --group yolo --group coco --group mot --no-hashes --no-emit-project > /tmp/readers.txt
uv venv /tmp/readers && uv pip install --python /tmp/readers -r /tmp/readers.txt
uv pip install --python /tmp/readers --no-deps .
bash scripts/cooldown.sh uv pip install --python /tmp/readers pykitti   # optional
cd /tmp && VISIONSET_REQUIRE_READERS=1 YOLO_OFFLINE=true PATH=/tmp/readers/bin:$PATH \
  python -I "$OLDPWD/examples/task_workflows.py" /tmp/task-workflows --train
```

*`pykitti` Es en ningún grupo de dependencia.  Está instalado a través del fresco-abajo *wrapper, y sin él
el ejemplo lee la calibración y el escáner él.

## Carrera grabada

Corrido encima 2026-12-01 encima Linux *x86_64 con *CPython 3.12, en la rama que añade el ejemplo, con
*`ultralytics` 8.4.220, *`torch` 2.15.0, *`pycocotools` 2.0.11, *`motmetrics` 1.4.0, *`numpy` 2.5.3 y
*`pykitti` 0.3.1, *`--train` y *`VISIONSET_REQUIRE_READERS=1`. Cada consumidor en la mesa encima
corrió, ninguno era *skipped, y cada paso de formación acabado con pérdidas finitas. Una época en una docena
generó los cuadros aprende nada; los números dicen que el diseño sobrevive cada biblioteca
*loader, pérdida y *validator, no que un modelo es cualquier bueno.

## Qué  añade a la evidencia

| La tarea | Ya asomada antes de este ejemplo | Añadido |
| --- | --- | --- |
| Clasificación, detección, segmentación de caso, pose | *`format-smoke` cargas y entrena cada exportación; [*`cycle.spec.ts`](../../frontend/app/cycle/cycle.spec.ts) y [*`curation.spec.ts`](../../frontend/app/cycle/curation.spec.ts) paseo el ciclo de navegador y *curation | El lleno *lifecycle en un guión, con reseña, corrección, *curation, una ruptura agrupada y una receta antes de la lectora |
| Orientó cajas | *`ultralytics` trenes en *`yolo-obb`; *`dota` hubo *fixtures y viajes de ronda sólo | *`ultralytics`' propios *DOTA lector, *`convert_dota_to_yolo_obb`, lee el *`dota` exportación a los rectángulos de la emisión, también en *`format-smoke` ([*`test_ultralytics_roundtrip.py`](../../tests/formats/test_ultralytics_roundtrip.py)); los trenes de ejemplo en el árbol convertido |
| segmentación Semántica | Una prueba-local *PNG descodificador | Un paso de formación sobre las máscaras; todavía ningún tercer-lector de diseño de la fiesta |
| 2#D caminos | Prueba-lectores locales de todo cinco diseños | El *lifecycle sólo; ningún tercer-Vídeo de herramienta |
| de camino de fiesta que sigue | *`motmetrics` cargado la exportación | *`motmetrics` lo puntúa, también en *`format-smoke` ([*`test_mot_motmetrics.py`](../../tests/formats/test_mot_motmetrics.py)) |
| Punto-nube *cuboids | Una prueba-local *parser mano de controles-computado valora | Un control geométrico: la caja exportada, movido a través de la calibración exportada, encierra los mismos puntos de escáner como el dibujados *cuboid; *`pykitti` lee la calibración y escanear |
| *Augmentation | *Kernel pruebas de cada paso, el plan de saldo y el *replay; el editor de receta del navegador | Un *preset, un saldo y una cosecha quelee#sello a través de exportaciones reales: rechazado sin consentimiento, aguantado-fuera de byte de pliegues-idéntico a una exportación sencilla, *preflight las cuentas iguales a las limas escritas, leídos por *`pycocotools` y entrenó encima por *`ultralytics` |

## Qué no asoma

- **Receta *semantics** está poseído por [*pre-*processing](preprocessing.md); el ejemplo utiliza uno
  *preset, una póliza de saldo y una #sello-leyendo cosecha, y repite ninguno de las reglas.
- **Modelo-el marcaje asistido** está documentado en [*inference](inference.md) (#1317), e instalando
  el agente *plugins en [agente *plugins](../../agent-plugins/README.md#install) (#1255). El ejemplo
  repite tampoco.
- Ninguna 3D formación: ninguna tarea de entrenador existe para *cuboids. Ningún tercer-lector de fiesta existe aquí para
  *`segmentation-png` o cualquier formato de camino, y el *`kitti` fila de #sello es *parsed por el ejemplo.
- *TuSimple Residuos un camino cuyos puntos no corren superiores a fondo; el otro cuatro camino los escritores
  aceptan uno dibujado cualquier manera. El ejemplo dibuja sus caminos superiores a fondo.

# Reproducir la evidenciadeconsumidor independiente

## Qué  es

El [apoyo *matrix](support-matrix.md) nombres, para cada tarea, si un lector que no es
*VisionSet  propio *plugin ha consumido una exportación. El *`format-smoke` CI trabajo es donde aquello pasa.
 Es un CI trabajo  y un conjunto de limas de prueba, no una orden: *`visionset format` ha sólo *`list` y
*`matrix`.

```bash
uv sync --locked --group yolo --group coco --group mot
VISIONSET_REQUIRE_ULTRALYTICS=1 VISIONSET_REQUIRE_PYCOCOTOOLS=1 VISIONSET_REQUIRE_MOTMETRICS=1 \
YOLO_OFFLINE=true MPLBACKEND=Agg \
  uv run pytest tests/formats/test_ultralytics_roundtrip.py tests/formats/test_ultralytics_train_smoke.py \
    tests/formats/test_coco_smoke.py tests/formats/test_mot_motmetrics.py \
    tests/formats/test_mot_from_existing_boxes.py
uv sync
```

Corrido sólo aquellas limas. El *`ultralytics` la rueda embarca un superior-nivelar *`tests` envase que sombras este
repositorio es, así que corrido *`uv sync` otra vez después. El tres *`VISIONSET_REQUIRE_*` las variables giran una
biblioteca desaparecida de un *skip a un fallo, así que una carrera verde significa los lectores corrieron.

## Qué cada controles de lector

| Lector | versión Clavada (*`uv.lock`) | Qué  comprueba | lima de Prueba |
| --- | --- | --- | --- |
| *`ultralytics` | 8.4.245 | Cargas el *YOLO exportaciones; lee cada *`yolo-depth` mapa atrás como el almacenó metros a través de su *`DepthDataset`; entrena uno *CPU la época encima detecta, segmento, pose, *`yolo-obb`, *`yolo-depth` y *`classification-dir` salida y encuentra la pérdida finita; convierte el *`dota` exportación con su propio *DOTA lector y encuentra los rectángulos de la emisión | *`test_ultralytics_roundtrip.py`, *`test_ultralytics_train_smoke.py` |
| *`pycocotools` | 2.0.11 | Cargas la COCO exporta | *`test_coco_smoke.py` |
| *`motmetrics` | 1.4.0 | Cargas el *`mot` exportación como *MOT15 2D y lo puntúa en contra su fuente: *MOTA y *IDF1 1.0, y dos cambios cuándo dos identidades son *swapped. El *IoU las distancias están computadas en la prueba, porque *`motmetrics`' propio *`iou_matrix` llamadas *`np.asfarray`, el cual *NumPy 2 sacó. También carga un *`mot` exportación de las cajas dibujadas *untracked y enlazados a pistas a través del CLI, y lo puntúa en contra aquellas cajas: *MOTA y *IDF1 1.0, ningún cambio | *`test_mot_motmetrics.py`, *`test_mot_from_existing_boxes.py` |

Los alfileres son las versiones  el *lockfile resuelve, y CI *syncs con *`--locked`. Otros lectores nombraron
en la matriz (semántico *PNG, el cinco 2D camino formatos, *`cvat`, *`open-images`, *`tfrecord`,
*`yolov5-yaml`, el *`kitti` exportación) es prueba-los lectores locales escritos de cada formato está publicado
diseño . No son tercer-herramientas de fiesta, y un *misreading compartidos con su autor no es cogido.

## Dónde el dato proviene

Ningún tercer-fiesta *dataset está cometido. Los cuadros están generados por *`tests/fixtures/media.py`, y
el punto-nube y anotación *fixtures está escrito por los módulos de prueba ellos, así que #CI necesidades
ninguna descarga y ninguna licencia.

Real *KITTI y *nuScenes los controles corridos sólo cuándo *`VISIONSET_POINTCLOUD_SAMPLES` nombres un directorio
fuera del repositorio, y nunca en CI. [Contribuyendo.*md](../../CONTRIBUTING.md#checks-that-must-stay-green)
Estados el diseño, las licencias (*KITTI CC POR-*NC-*SA 3.0, *nuScenes Condiciones de uso, no-comerciales) y
la regla que estas limas nunca son cometidas. El repositorio graba no *hash de su propio para ellos.
El *nuScenes los controles también corridos en un subconjunto de *`v1.0-mini`  escenas: las cuentas de escena siguen el *keyframes
presente, y el punto malo-contar atado, el cual estuvo medido en el lleno 18,538 anotaciones, es *skipped
visiblemente en un subconjunto.
Las muestras utilizaron para el grabó las carreras son:

- *KITTI Detección de objeto enmarca *`000000` a *`000002` (*`velodyne`, *`label_2`, *`calib`), como redistribuido
  por el *`kitti_object_vis` proyecto. El *`velodyne` limas haber *SHA-256
  *`0e09c85e3f6078ecbdd1e706ee9624519f1bd29417437167a9ed7fbe6f54b4b1`,
  *`59a02fdaaab3b7e903713cb618e8f53efcaf71c144436ddfcdf4f28bdbd73d20` y
  *`8bffebb1a97e4c5a13083a84934d68030e6c137f86a4e43d45698ba1f8106c43`.
- El lleno *nuScenes *`v1.0-mini` archivo (10 escenas, 404 *`LIDAR_TOP` *keyframes, 18,538 anotaciones),
  inscripción-*gated en el editor. El archivo *`v1.0-mini.tgz` ha *SHA-256
  *`e5d9c2b5ced29f9e3d39651e2093d27e892d0571f10962409974b21033a254ee`; el *JSON mesas y *`LIDAR_TOP` las limas eran *checksummed después de que extracción, por ejemplo
  *`sample_annotation.json` en *`49703705e98ddea281ca321aae3b7352a8b6495840fe654cf0717c5b7b721080`
  y *`sample_data.json` en *`db18a189bd73648013d3e77ce6f5236d7c5997c0bdbf71166ddd8a6cb5c2c288`.

## Qué no asoma

- Un generado *fallback no es real-validación de campo mundial. Un minúsculo sintético *dataset prueba que un
  diseño *parses y unas carreras de paso, no que  aguanta arriba encima dato alguien recogió.
- *VisionSet Barcos ningún entrenador. El-carreras de época utilizan *`ultralytics` de un modelo construido de su
  *yaml, off-line (*`YOLO_OFFLINE=true`), y afirmar pérdidas finitas. Ninguna exactitud y ninguna actuación está
  prometida.
- Algunos formatos tienen no lector independiente en absoluto, entre ellos *`coco-panoptic`. El
  [apoyo *matrix](support-matrix.md) posee el por-estado de tarea y límites.
