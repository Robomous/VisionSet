# *Ingest

*Ingest Trae medios de comunicación crudos a un proyecto como ventajas para anotación. Directorio de uso *ingest para
punto o imágenes quietos-escáners de nube. Para traer en medios de comunicación con existir #sello, uso
[*labeled *dataset *import](import.md).

*`IngestService` Lee un registrado [directorio *source](sources.md), almacena cada lima por contentar
*hash, y récords *metadata del descodificador. Una carrera puede crear un borrador [*batch](batches.md)
o añadir ventajas a un borrador de existir.

Un vídeo entra uno de dos maneras, y ambos fin en el mismo
[importación de vídeo *session](#a-video-import-is-a-session-not-a-run). En el navegador, el uso **Añade imágenes**:
el navegador descodifica el clip localmente y necesita no otro programa. En cada superficie, un
[servidor-vídeo de lado *ingest](#server-side-video-ingest) descodifica el clip con el *FFmpeg instalado
en la máquina que carreras *VisionSet. El [superficie *guide](surfaces.md) lista los puntos de entrada.

Para entrenar en un clip con pliegues sinceros, *ingest lo cualquier manera - cada marco mantiene su fuente,
#puesto y *timestamp - entonces publicar con
*`visionset release publish --split 0.7,0.15,0.15 --group-by sequence --block-size N`, el cual mantiene
cada bloque de *N los marcos vecinos en uno pliegan (ve
[emisiones.*md](releases.md#keeping-a-sequences-neighbours-apart)). Los marcos extrajeron fuera de
*VisionSet y *ingested tan *stills llevar ninguna #puesto: *ingest cada tramo del clip bajo su propio
*`--group-label` y publicar con *`--group-by group_label` en cambio.

El [*runnable *ingest *example](../../examples/ingest_end_to_end.py) demuestra inscripción
de directorio, *deduplication, y por-archiva informar.

```python
source = sources.register_images(project.id, Path("~/dashcam/monday").expanduser())
result = ingest.ingest(source.id, batch_name="monday")

result.created  # assets new to this project
result.deduplicated  # items whose bytes the project already held
result.failures  # entries with a reported issue
result.failed  # entries that produced no asset
```

## *`IngestService` No sabe lo que un vídeo es

 Lee un origen *este proceso puede abrir* - un directorio de *stills, y nada más. Un *`VIDEO`
la fuente es un recibo  para marcos un cliente ya materializado, y señalado en uno este servicio tiene
nada para leer;  hay no *`SourceKind` rama aquí en absoluto, y ningún *`register_video` junto a
*`register_images` para él a despacho entre - ver [fuentes.*md](sources.md) Para por qué aquel segundo
método de inscripción está ido más que meramente *unused. Un servidor-clip de lado está leído por
*`VideoIngestService`, un cliente del vídeo-sesión de importación; ve
[Servidor-vídeo de lado *ingest](#server-side-video-ingest).

## La identidad es contenido ; el origen es *provenance

Una ventaja **es** sus bytes : *`content_hash` es el *SHA-256 de la lima, y los mismos bytes *ingested
dos veces es una ventaja encima uno *blob. *`uq_asset_project_content_hash` Es el índice bajo aquella regla.
Por proyecto, no global - dos proyectos *ingesting una fotografía es dos ventajas  compartiendo un *blob,
el cual es exactamente lo que marcas *`project_id` el padre de la ventaja.

*`source_id`, *`frame_index`, *`frame_timestamp` y *`group_label` es una clase diferente de hecho.
 Graban donde los bytes eran **primero** vistos, y un segundo avistamiento nunca les reescribe - la regla
*`Source.registered_at` ya sigue. Una imagen en dos registró las carpetas mantiene la ruta de la primera
carpeta en su *`uri` y la primera fuente  *id en su origen, porque la alternativa es una
ventaja  de quién origen grabado depende en qué *ingest pasado para correr último.

La consecuencia deliberada: una ventaja graba **un** origen, y un duplicado a través de dos fuentes
pierde el segundo. Una importación de vídeo es la excepción  que mantiene cada #puesto: cada marco comprometido
escribe un *`FrameOccurrence` - *`(source_id, position, timestamp, asset_id)`, único en
*`(source_id, position)` - tan dos verja coloca aquello descodifica a los mismos bytes son dos ocurrencias
de una ventaja, y una segunda importación de un clip es una segunda fuente con ocurrencias de su propios. Vacíos
y *unselected las gamas son #puesto ausentes . Estancias de afiliación del lote por ventaja.

Una ventaja  *`calibration` es tampoco identidad ni *provenance:  es un opcional *override del cámara de su
fuente, declarado después del hecho y *replaceable, o *clearable, hasta una 3D #sello está dibujada
en contra lo.  Es la manera única  una calibración logra una ventaja importada, el cual tiene no *`source_id` -
ver [fuentes.*md](sources.md#camera-calibration).

*Re-Corriendo un *ingest es por tanto no un error y no un no-*op el valor que evita:  crea nada,
informa cada elemento como *deduplicated, y es cómo una carpeta que creció por tres limas está cogida arriba. Una
carrera cuya cada ventaja ya sienta en un lote no **crea ningún lote** - un segundo borrador sobre las mismas
ventajas es obra nadie pedido - a no ser que la visita nombrada o apuntó uno; un corrido aquello lee nada
nunca crea uno. Su trabajo completa con *`batch_id` *null. Una ventaja en ningún lote - nuevo, o almacenado por
una carrera interrumpida antes de que  logró su lote - coge uno, tan *re-corriendo se cura que carrera.

## Qué una imagen-directorio *ingest hace

Cada lima en el **nivel superior** está leída, en *filename orden, descodificado por *`ImageProcessor.stills` -
cualquier cosa la almohada lee, normalizado a *JPEG/*PNG. *`uri` Es la ruta absoluta de la lima, o
*`/path/anim.gif#frame=3` para un marco de animación descompuesto, el cual es también el caso donde
*`frame_index`/*`frame_timestamp` está puesto para un todavía *ingest. El daño es uno  informa línea por lima,
la lima entera rechazó, y la carrera lleva encima. Una línea de informe  *`kind` es *`unsupported` (no una
imagen; los puntos de razón de un vídeo en la importación de navegador o el vídeodelima sola *ingest), *`corrupt` (una imagen que no descodificará),
*`unreadable` (el sistema operativo no abriría él) o *`skipped` (no una lima regular). Un
directorio este proceso no puede listar o la búsqueda falla el corrido en cambio. Una lima cuyos bytes repiten uno
ya leído en la carrera es una ventaja , contado como *deduplicated.

Un enlace simbólico cuyas mentiras de objetivo fuera del directorio que es leído es *`skipped` *unread, así que un enlace
no puede estirar en una lima de en otro lugar en la máquina; un directorio hizo sólo de tales enlaces *ingests
nada. Un enlace que las estancias dentro del directorio está leída tan antes.

Los subdirectorios están dados un paso encima e informados como *`skipped`. La recursión no es un por-opción corrida pero una
cuestión aproximadamente lo que *la fuente es* - "la misma fuente cede las mismas ventajas" - tan  pertenece a
un futuro *`register_images(..., recursive=True)` más que aquí, donde lo silenciosamente cambiaría
lo que una fuenteyaregistrada significa.  Hay ningún filtro de sufijo tampoco: un *`notes.txt` está
informado tan *unsupported más que *skipped, porque adivinando cuál archiva un operador significó a
la oferta es una póliza  el *kernel  sería inventar.

## Qué un punto-nube-directorio *ingest hace

El mismo paseo sobre el mismo nivel superior, en *filename orden, con cada lima leída por
*`PointCloudProcessor` en cambio (ve [medios de comunicación.*md](media.md#point-cloud-scans)): Uno *PCD o escáner de CHAPA es
uno  *`point_cloud` ventaja, cuyo *`uri` es su ruta y cuyo *`point_cloud` lleva lo que la sonda
encontró. El escáner está descodificado totalidad  antes de sus bytes están almacenados, así que una lima rechazada deja no *blob y
ninguna ventaja. Un quieto en el directorio está informado *`unsupported`, como un *`notes.txt`; un escáner cuyo
dato está truncado, o cuyo cada punto es no-finito, es *`corrupt`. El preestreno está dibujado de arriba
 en el marco la fuente declara.

El navegador registra tal fuente por cargar: *`.pcd` y *`.ply` las limas cayeron en el *ingest
la pantalla va a *`POST /projects/{id}/sources/point-clouds` con el marco la persona escogió, y el
corrido aquello sigue es esto un - ver [En el *browser](#in-the-browser).

## Pidiendo una carrera y haciendo  es dos llamadas

```python
job = ingest.enqueue(source.id, batch_name="monday")  # refuses now, reads nothing
result = ingest.resume(job.id)  # does the work
```

*`ingest(...)` Es aquellos dos compuso, y aquello es todo   es. La ruptura existe porque una visita
que no puede esperar - el [RESTO *API](api.md), y un día un *queue - necesidades la **fila antes de la
obra**: el *id  entrega atrás tiene que nombrar algo la petición próxima puede encontrar. Cada negativa
*`enqueue` puede hacer  hace antes del insertar, así que un lanzador aquello falla deja ningún trabajo en absoluto y
un lanzador aquello tiene éxito deja uno aquello es ya *pollable.

*`resume` Es qué elige un *`pending` trabajo arriba, el cual es por qué *`pending → running` era en la
mesa de transición del inicio. *`resumable(job_id)` Es el mismo amistoso *pre-control sin la
obra, para una visita que carreras el segundo medios en otro lugar y necesita la negativa en su hilo propio -
un lanzador aquello contestó "aceptado" y sólo descubierto en un trabajador que el trabajo era ya
*`completed` daría nadie una manera de decir un rehacer de un no-*op.

Nada aquí decide *cuándo* las segundas carreras medias. Aquello es intencionadamente no el *kernel
negocio: el *API *queues la obra en el *embedded ejecutor (*`docs/content/background-jobs.md`), las #CLI
llamadas justas *`ingest`, y tampoco el arreglo es visible en este módulo.

**Un *ingest por tanto tiene dos filas**: el *`ingest_job` este documento es aproximadamente, el cual es el
récord de ámbito  y lo que unas urnas de cliente, y un genéricos *`job` que récords la *ejecución*. La
duplicación es *transitional y que colapsa sabido les es una migración con su cable
propio-discusión de contrato, y hasta entonces progreso para un *ingest estancias aquí.

## La carrera tiene un *lifecycle, y  es una mesa

*`INGEST_TRANSITIONS` En *`domain/ingest.py` es la totalidad de qué es legal. *`IngestService`
Consulta él a través de *`require_move`; nada lo reafirma.

```
pending ──▶ running ──▶ completed
   │           │
   └────────▶ failed ──▶ running        (resume)
```

Un trabajo está creado *`pending` y movido a *`running` por quienquiera elige la obra arriba. A través de
*`ingest(...)` aquellos son la misma llamada  y el estado es encima en microsegundos; a través de
*`enqueue` + *`resume` no son, y un *`pending` la fila es un corrido alguien pidió aquello no ha
empezado. Aquello es por qué el estado estuvo deletreado fuera antes de que cualquier cosa dejó uno que añade detrás lo más tarde
habría significado cambiando lo que una fila almacenada significa.

***`failed → running` Es el único *backward borde en este *kernel**, y la riña en contra
reabriendo un [*batch](batches.md) no lleva encima. Un lote clava un *schema versión en la aprobación
y sus trabajos son ya cortado contra aquel alfiler, tan *un-helado uno invalidaría la obra ya
hecha. Nada está clavado contra un *ingest carrera.  Es un récord  de obra, no un artefacto con
*dependents - tan *resuming es la misma unidad de obra continuar, en la misma fila. Una segunda fila por
intento se bifurcaría *`batch_id` y girar *`IngestService.list` a una lista de *retries.

***`running → running` Intencionadamente está perdiendo**, así que una carrera enganchada en *`running` no puede ser *resumed.
Aquel estado es un proceso  que muerto sin informar cualquier cosa (un matar, un corte de poder), no un fallo
cualquiera puede leer. El remedio ya existe - *ingest la fuente otra vez, el cual crea nada - y
 deja la fila enganchada como la evidencia única el accidente dejó.

Una **interrupción el proceso sobrevive** es el otro caso: *Ctrl-C (*`KeyboardInterrupt`) o un
*`SystemExit` *unwinding a través de una carrera. La carrera se graba *`failed` antes de las hojas de excepción,
contadores donde  paró, tan *`resume` lo toma. Los #CLI controles más allá *Ctrl-*Cs fuera hasta que aquello escribe
está hecho, el cual es qué mantiene un repetido interrumpe de dejar una fila en *`running`.

## Progreso una visita puede encuestar

*`processed` Y *`total` está escrito a la fila **como la carrera va**, tan
*`IngestService.get(job_id)` las respuestas "dónde es ahora" más que "donde   acaba". Aquello es
lo que  *`GET /ingest-jobs/{id}` regresos y lo que el [Añade imágenes *dialog](#in-the-browser) urnas; nada
aproximadamente  es concreto a ser en el mismo proceso.

| | Qué  significa |
| --- | --- |
| *`processed` | los elementos tratados - descodificados y almacenados, o informados como ilegibles |
| *`total` | elementos el directorio ofreció |

Un directorio puede ser listado, tan *`total` está declarado antes de la primera lima - un vacío uno graba
*`0 of 0` más que nada.  Es brevemente *`NULL` en el momento una carrera (o un *resume) inicios,
antes del listado ha pasado; nada fuera de este servicio observa que instante. El progreso de una importación
de vídeo es un par diferente en una fila diferente - *`expected_frame_count` y
*`received_frame_count` en el *`VideoImport` él, desde entonces  hay ningún listado para tomar una cuenta
de - ver ["Una importación de vídeo es una sesión , no una carrera"*](#a-video-import-is-a-session-not-a-run).

El contador está escrito **una vez por elemento**, no en una cadencia. Un intervalo que trajes cinco limas
y uno aquello adapta cincuenta mil es números diferentes, y este servicio no puede saber cuál
 está mirando en; el coste de no escogiendo es uno pequeño cometer junto a un descodificar y un *hash aquello
cuesta un orden de magnitud más.

## *Resuming Una carrera fallada

*`IngestService.resume(job_id)` *re-Carreras un trabajo fallado en su fila propia, al lote el primer
intento estuvo encabezado para. Qué capacita es cualquier cosa la mesa dice puede lograr *`running` - *`failed`,
y también *`pending`, el cual una carrera síncrona nunca deja detrás pero un *queued uno . Un
*`completed` o *`running` el trabajo está rechazado con un normal *`InvalidTransition` más que un error
de su propio.

 Es un **rehacer, no un *skip**.  hay no por-récord de lima de qué el intento anterior dirigió,
y allí no necesita para ser: *blobs es contenido-dirigido y las ventajas son *deduplicated por
contenido, tan *re-leyendo la fuente entera crea nada  creó antes de que. El coste es
*re-*hashing qué es ya almacenó; qué  compra es que *resume tiene ninguna segunda ruta de código para coger
incorrecto.

Los contadores, el por-informe de lima y el fatal *`error` es reinicialización cuándo los inicios de intento, así que
 describen el corridos alguien está mirando más que el aquello falló. Un corrido que *fallado*
les mantiene exactamente dónde  pararon, el cual es la primera cosa  cualquiera leyendo un fallo quiere.

*`batch_name` Es una columna por esta razón sólo: un corrido que muerto durante el descodificar logrado ningún
lote, tan sin él un *resumed la carrera caería atrás a nombrar el lote después de la carpeta de fuente
y tranquilamente perder el nombre la visita pidió.

## Cuatro transacciones, y el medio de la carrera es en ninguno de ellos

1. Resolver la fuente, decidir el lote de objetivo, e insertar el *`IngestJob` como *`running`.
2. **Ninguna transacción.** Descodifica, *hash y *`BlobStore.put` cada elemento.
3. Escribir las filas de ventaja, *reusing cualquier cosa contenta el proyecto ya controles.
4. Puesto les en el lote (a través de *`BatchService`), entonces marcar el trabajo *`completed`.

Entonces, y sólo después del último bloque ha salido, *`IngestCompleted` continúa en el autobús - la regla cada
*emitter en este *kernel sigue.

Paso 2 es fuera de una transacción porque descodificando es un pase de Almohada sobre miles de limas, y
aguantando un escribir la transacción abre a través de  es cómo un solo-escritor *SQLite la tienda empieza hacer
cada otra espera de escritor fuera de su *`busy_timeout` y fallar con *`WorkspaceBusy`. El *blob escribe es
allí también, antes de cualquier
fila existe: *`BlobStore.put` no es transaccional y un *rollback puede no *unwrite él - pero un *blob
nada señala en es *harmless (contenido-dirigido, compartido, nunca eliminado), mientras una fila que nombra bytes
que nunca fue almacenado no es.

El progreso escribe aquello pasa *entre* los elementos no son una contradicción. Cada cual es uno  *`UPDATE`
aquello abre y comete mientras nada está siendo descodificó; qué el avisodeescritor solo es aproximadamente
es una transacción aguantada **a través de** el descodificar, no la existencia de escribe durante aquella fase.

La consecuencia sincera, declarado más que escondido: un proceso matado entre las transacciones pueden dejar
ventajas en el proyecto sin lote y un trabajo enganchado en *`running` (un interrumpir el proceso puede
ver, como *Ctrl-C, resuelve la fila *`failed` en cambio). Encontrando  es lo que  el récord
de trabajo es para, y *ingesting la fuente otra vez es qué fija él - ver el *lifecycle encima para por qué
aquello es el remedio  más que un *resume.

Dentro de una carrera, cada lima es ***probed antes de que  está almacenado**, así que una lima que va a ser rechazado
nunca deja un *blob detrás.

### Qué un corrido aquello falla *partway hojas

Un por-negativa de lima nunca falla la carrera: el trabajo acaba *`completed`, sus controles de lote exactamente las
limas que descodificados, y cada lima rechazada es una  tacha en *`failures` con su clase. Sólo un
fallo que no es aproximadamente uno archiva - la máquina, la tienda, el directorio de fuente - falla el
trabajo, y qué  deja depende en el paso  interrumpe. Los contadores y el por-estancia de
informe de la lima donde la carrera parada en cada caso.

| Interrumpido en | Rezagado | Lo que un *resume o un *re-corrido  |
| --- | --- | --- |
| paso 2, el descodificar | *blobs para las limas leídas tan lejos, el cual #ninguno nombres de fila; ninguna fila de ventaja, ningún lote | lee la fuente entera otra vez, escribe cada ventaja una vez y lotes les; aquellos *blobs es entonces nombrado |
| entre pasos 3 y 4 | filas de ventaja en ningún lote | les pone en un lote, porque una ventaja en ningún lote hace una carrera crea uno |
| da un paso 4, después del lote está escrito | las ventajas  en su lote, y un *`failed` trabajo cuyo *`batch_id` es *NULL | completa el trabajo sin señalar él en aquel lote; una carrera dada un *`batch_name` crea un segundo lote de borrador de aquel nombre sobre las mismas ventajas |

Ninguna fila nunca nombra bytes que no fue almacenado, y ninguna carrera fallada deja una ventaja que un *resume
o un *re-corrido de la misma fuente  no puesta en un lote.

## Rupturas de fallo por remedio, no por severidad

Una lima que no es una imagen, o uno cuyos bytes no descodificarán, está *informado*: uno
*`IngestFailure` llevando el nombre del elemento, la razón, y cuál del dos  era. La carrera lleva
encima, porque un operador con cinco mil limas necesita el otro cuatro mil novecientos. El
nombre y la razón están mantenidos aparte así que un informe *renders como mesa más que como lista de
frases, y *`IngestFailureKind` existe tan  puede ser **agrupado** - pérdida de dato real no tiene que ser
enterrada bajo ruido de operador normal.

El informe es en la fila así como en el valor de regreso, escrito como la carrera va más que al final
 : un informe que sólo parecido una vez la carrera acabó sería invisible para exactamente mientras
   está interesando.

Allí utilizado para ser un tercer fallo - *`partial`, para un clip cuya cola corrió fuera de *mid-extracción, mantenido
junto a *`frames_produced` y *`frames_expected_estimate` - y  está estado de acuerdo el
servidor -descodificador de lado que lo produjo. *`IngestFailureKind` Tiene dos miembros ahora, tanto una pérdida total
para el archiva  nombran, porque ningún descodificar carreras dentro de este servicio. Un clip que parones
**partway* es un vídeo-sesión de importación que está abortado, no un fallo de esta mesa: ver la sección
próxima.

## Una importación de vídeo que las parones hasta la mitad deja una sesión, no un lote parcial

El *`#452` problema esta página utilizó para describir - qué para informar cuándo un clip es sólo medio-descodificado -
no logra *`IngestService` más, porque nada aquí descodifica un clip.  Emerge en cambio
como un incompleto *`VideoImportService` sesión: un cliente que cierra su tabulador, un navegador que
accidentes *mid-materialización, un descodificar que un *`VideoRefusal` parado temprano. (Un servidor-lado *ingest
aborta su sesión propia en cualquier fallo, así que nunca deja uno.) Ninguno de él pone una
ventaja *anywhere. *`commit` Residuos con *`VIDEO_IMPORT_INCOMPLETE` hasta cada ordinal esperado ha
llegado, así que el estado sincero de una importación interrumpida es una sesión sentando en *`open`, aguantando
aun así muchos lo enmarca dirigidos y exactamente cero ventajas - no ocho imágenes en un lote y uno
informan línea explicando el otro doce. Ve ["Una importación de vídeo es una sesión , no una
carrera"*](#a-video-import-is-a-session-not-a-run).

## Un preestreno por ventaja, y  está dejado para fallar

Cada elemento también coge un *thumbnail, contenido almacenado-dirigido junto a su contenido y nombrado por
*`asset.thumbnail_hash`. El *M5 la galería es la razón : dibujando una verja de centenares de azulejos por
descodificar imágenesderesolución llena en tiempos de petición es la forma incorrecta, y el coste es naturalmente
amortizado aquí, donde los bytes son ya abiertos y ya descodificados una vez.

**Un *thumbnail *hash es un *cache tono, no una identidad.**  Es ausente de cada emisión manifiesta,
*`ReleaseService.verify` nunca *recomputes lo, y dos máquinas legítimamente pueden aguantar bytes
de preestreno diferente para una imagen - [medios de comunicación.*md](media.md) Tiene la riña de determinismo. Perdiendo cada
*thumbnail *blob pierde sólo el tiempo a *render les otra vez.

Todo más sigue de aquella frase.

**Un preestreno que  no *render no es un *`IngestFailure`.** Aquel error significa "esta lima no acaeció
 una ventaja, así que fija la lima"; aquí la ventaja existe, sus bytes están almacenados y nada estuvo
perdido. Así que el *hash estancias *NULL y la carrera lleva encima sin entrada en el informe. Poniéndolo allí
diría un operador que el dato estuvo perdido cuándo él no fue, y enterraría pérdida real debajo lo. El
*NULL *es* el récord, el cual es por qué nada es *logged: es exactamente lo que el *backfill busca.

**Los marcos cogen preestrenos también, sólo no de ahí.** *`VideoImportService` *renders Su propio *thumbnail
para cada marco como  lo escenifica, a través del mismo *`ImageProcessor.thumbnail` y al mismo
*`asset.thumbnail_hash` esta sección describe - ver su propio *docstring.  Es un segundo sitio de llamada
para la regla idéntica más que una rama dentro de este un: una galería con azulejos para *stills y
los espacios para marcos serían el resultado peor, *whichever el servicio puesto la ventaja allí.

**Un borde, uno *cache.** *`DEFAULT_THUMBNAIL_MAX_EDGE` Está clavado en el portuario y no es un
parámetro en *ingest o en el *backfill. Un por-borde de llamada se bifurcaría el *cache a variantes
nada puede decir aparte de un *hash, y la columna aguanta un puntero.

**Un *deduplicated la ventaja tiene su *NULL llenado, y un valor nunca es reemplazó.** Campos de origen graban
el primer avistamiento y nunca es reescrito; un preestreno no es *provenance, así que llenando un vacío uno
de quienquiera primero aguantó los bytes no es un reescribir. Aquello es lo que  marcas *re-*ingesting una fuente
bastante para dar las ventajas escritas antes del *cache existidos sus preestrenos.

### El *backfill

*`IngestService.backfill_thumbnails(project_id)` *renders Un preestreno para cada ventaja en un proyecto
que tiene ninguno - el remedio para todo tres cosas un *NULL puede significar, e idempotente, así que un segundo pase
sobre un proyecto sano examina nada.  Lee ventajas por proyecto, no por fuente, así que un marco una
importación de vídeo comprometida está cogido arriba encima exactamente el mismo pase como quieto un *ingest traído en.

 Lee el ***blob**, nunca *`asset.uri`: aquella ruta puede ser ida, rebautizado, o en otra máquina,
mientras *`blob_store.get(asset.content_hash)` es lo que el *workspace de hecho controles.

Tres fases, y el *rendering es en ninguno de ellos - la misma regla como corrido. La primera
transacción recoge *ids y *hashes, el *rendering pasa fuera de cualquier transacción, y el último
*re-lee cada ventaja antes de escribir así que un *ingest aquello llenó un preestreno entretanto no es *clobbered.

 Informa más que cria, en *`ReleaseService.verify`  plazos: alguien reparando un averiado
*workspace necesidades la lista, y una ventaja nadie puede *render no tiene que abandonar el otro cinco mil
. *`ThumbnailBackfill` Mantiene *`missing` (el contenido *blob está ido - averiar un pase de preestreno
no puede reparar) aparte de *`unreadable` (los bytes son allí y no descodificará). Las segundas
reutilizaciones *`IngestFailure` porque el *`UNSUPPORTED`/*`CORRUPT` la ruptura dice exactamente la cosa derecha
aproximadamente almacenó bytes; el primero  no, porque *`IngestFailureKind` respuestas "qué es mal con
esta lima" y un *blob aquello no es  no hay una lima.

Un *backfill tiene no *`IngestJob` fila. El *SDK, CLI y *MCP las llamadas corren el pase *inline y regresar el
informe cuándo  acaba. Encima RESTO, *`POST /projects/{id}/thumbnail-backfill-jobs` *queues lo como un
*`assets.backfill_thumbnails` [de fondo *job](background-jobs.md) cuyo estado puede ser encuestado y
cuyo resultado es el mismo informe . El trabajo cuenta nada mientras  corre, así que no asoma ningún progreso
a través de las ventajas.

En un terminal esto es *`visionset backfill-thumbnails --project P`; su informe es el
*`ThumbnailBackfill` encima, imprimido como cuentas en *stderr con las limas ilegibles en una mesa.

## El lote de objetivo

Sin *`batch_id`, la carrera crea un borrador nombró *`batch_name` o, fallando que, después de la carpeta propia de la
fuente. Con uno, aquel lote todavía tiene que ser un borrador - comprobado **antes de que** cualquier cosa está
descodificada, porque descubriendo después  significaría descubrir después de la obra.

La afiliación es todo  la carrera *ingested, *deduplicated las ventajas incluidas: un duplicado no es dato
nuevo, pero  es parte  de qué la carrera estuvo pedida para reunir. El orden es *ingest orden, el cual para un
directorio es *filename orden. El lote de una importación de vídeo es una historia separada - construyó una vez, en
*`commit`, en marco-orden ordinal - y  es *`VideoImportService.commit` aquello crea o reutilizaciones
él, nunca este servicio; ve abajo.  Toma el mismo par, *`batch_id` o *`batch_name`, bajo la misma
 regla, y les comprueba en *`start` para la misma razón este servicio les comprueba en *`enqueue`.

*`group_label` Declara la carrera un grupo de captura y está escrito en cada ventaja la carrera crea;
una ventaja el proyecto ya aguantado mantiene su propio.  Está rechazado en *`enqueue` cuándo no es un nombre
válido, y almacenado en el trabajo junto a *`batch_name`, así que un *resumed la carrera escribe la misma #sello. Ve
[fuentes.*md](sources.md#declaring-a-capture-group).

## En una terminal

```bash
BATCH=$(visionset ingest ./incoming --project road-signs --batch-name day-one)
```

*`visionset ingest` Toma un directorio de *stills, o de punto-escáners de nube con *`--point-clouds`, o
uno lima de vídeo regular, el cual  descodifica con *FFmpeg; ve
[Servidor-vídeo de lado *ingest](#server-side-video-ingest). Señalado en cualquier cosa más - una ruta desaparecida,
un *URL, un *FIFO -  rechaza más que adivinar. Un vídeo encontrado *dentro de* un directorio no es
descodificado allí;  está informado como *`unsupported`, y la razón dice a *ingest el clip por él.

Aquellas negativas son errores de uso  (salida 2) y fuego antes de que cualquier cosa está registrada.

*`--point-clouds FRAME` Lee el directorio como punto-escáners de nube en cambio, registrando él con
*`register_point_clouds` y declarando el marco - *`lidar_flu`, *`camera_rdf` o *`lidar_rfu`:

```bash
BATCH=$(visionset ingest ./sweeps --project road-signs --point-clouds lidar_flu)
```

 Es la orden única  en el CLI aquello es dos *SDK llamadas (*`register_images` entonces *`ingest`), y su
módulo dice tan. Ambos son seguros de repetir: *`register_images` es idempotente en el directorio, y
el contenido que dirige significa una segunda carrera crea nada el primer ya hizo.

El lote *id va a *stdout sólo, tan *`BATCH=$(visionset ingest …)` es el modismo entero. El por-informe
de lima va a *stderr, una línea por lima rechazada, así que un redirigido *stdout estancias un solos *id.

**La carrera es síncrona, y el CLI nunca llama *`enqueue`.** Un *queued el trabajo necesita un trabajador para elegirlo
 arriba, y un CLI proceso tiene ninguno - un *detached trabajo  sencillamente nunca corrido. Encuestando es lo que el
servidor es para: *`visionset server`, entonces *`GET /ingest-jobs/{id}`.

**Interrumpiendo una carpeta corrida con *Ctrl-#C récords el trabajo *`failed`, y  hay no *`--resume`.** El
primer *Ctrl-C *unwinds el leído y el *kernel resuelve la fila; más allá unos están aguantados fuera hasta que
 tiene, y la orden sale 1. El remedio necesita no vocabulario nuevo: corrido la misma línea otra vez.
La inscripción encuentra la misma fuente, *`enqueue` no consulta otros trabajos, y el contenido que dirige
significa la carrera nueva crea nada el viejo uno ya creó. El *`failed` estancias de fila, y
*`POST /ingest-jobs/{id}/resume` en un servidor lo toma demasiado. Sólo un proceso asesinado deja una fila en
*`running`, el cual nada *resumes.

## Encima HTTP

La mitad de directorio del [*API](api.md) es *`enqueue` y *`resume` con un trabajador entre
ellos:

```
POST /projects/{id}/sources/images        multipart: the files + an optional name → 201 SourceOut
POST /projects/{id}/sources/point-clouds  the same + a required frame             → 201 SourceOut
POST /sources/{id}/ingest-jobs                                                    → 202 IngestJobOut
GET  /ingest-jobs/{id}                                                            → 200 IngestJobOut
GET  /batches/{id}/assets                                                         → 200 the assets
```

Las llamadas lanzadoras *`enqueue` en el hilo de petición y entrega el *`pending` trabajo a un **trabajador
de fondo solo** - un, de modo que carreras *serialize contra una tiendadeescritor solo más que
correr cada otro. Qué aquello compra el *lector* es qué [#80  *concurrency *posture](workspaces.md)
era para: un cliente que encuesta mientras el trabajador aguanta un escribir la transacción lee a través de *WAL en vez de
 esperar encima lo.

**Dónde una negativa parece depende encima cuándo  puede ser sabido.** Una fuente desconocida o un nombre de
lote del espacio está rechazado *synchronously, con un 404 o un 422 - el lanzador nunca regresa 202 señalando en un
trabajo rema nadie escribió. Todo después de que aquello es en el trabajo: *`state` acaece *`failed` y *`error`
lleva la causa, mientras los elementos ilegibles individuales sientan en *`failures` y no falla el corrido
en absoluto. Aquella ruptura es igual una este servicio ya marcas; HTTP cambios justos donde  lo
leíste.

Inscripción encima HTTP es **cargar-único**, y los bytes están escenificados contenido -dirigidos - ver
[fuentes.*md](sources.md).  Hay ninguna ruta de vídeo aquí - *`POST
/projects/{id}/sources/video` está ido, y un *`VIDEO` la fuente está abierta por un enteramente diferente
*router, *`video-imports`, o por *`POST /projects/{id}/video-ingests` para un clip el servidor descodifica
- ver [Servidor-vídeo de lado *ingest](#server-side-video-ingest), la sección próxima y [*api.*md](api.md).

*`batch_id` En el ente lanzador es cómo una segunda fuente une el el lote de primer un, y  esperó
para lotes para tener *endpoints. La objeción nunca fue la característica:  era que una negativa no
tiene que dejar una visita que aguanta un 202 que señala en un trabajo rema nadie escribió. Él  no - *`enqueue`
resuelve el lote en la misma transacción que inserta el trabajo, así que un lote desconocido es un **404 **
y uno pasado *`draft` es un **409 *`BATCH_NOT_EDITABLE`**, ambos contestado en la petición que les
 pidió. Ve [lotes.*md](batches.md).

## Qué es intencionadamente no aquí todavía

- **No *scheduler.** *`enqueue` Y *`resume` es dos llamadas; nada en el *kernel decide cuándo las
  segundas una carreras. El *API suministra uno trabajador de fondo, los #CLI suministros el hilo de llamar,
  y un *queue sería un tercer arreglo tampoco de ellos notarían.
- **Ninguna cruz-historia de intento.** El informe y los contadores describen el intento actual. Un
  *resumed carrera *overwrites les, y un registro de cada intento sería su mesa propia.

## Servidor-vídeo de lado *ingest

Un clip puede ser descodificado en la máquina que carreras *VisionSet, del CLI, *MCP, RESTO o el *SDK. El
descodificador es el sistema   propio *FFmpeg, corrido como programa separado; la regla y sus razones son en
[un descodificador de servidor es un sistema opcional  *program](architecture/decisions/a-server-decoder-is-an-optional-system-program.md).

**Navegador o servidor.** La importación de navegador por encima de estancias un completos, apoyados *workflow y necesita no
*FFmpeg: el clip nunca deja la máquina de la persona. Uso el servidor *ingest cuándo ningún navegador es en
el bucle (un guión, un agente, un *headless máquina) o cuándo el clip ya sienta en el servidor.

***FFmpeg 6.1 o más nuevo está requerido, y opcional.** *VisionSet Nunca fardos o lo instala.  Está
encontrado en *`PATH`, o en las rutas en *`VISIONSET_FFMPEG` y *`VISIONSET_FFPROBE`. Cuándo  falta
o demasiado viejo el *ingest está rechazado con *`VIDEO_DECODER_UNAVAILABLE` (HTTP 500) antes de que cualquier cosa está
escrita, y el mensaje nombra qué falta, cómo para  instalarlo y las dos variables. Una lima *FFmpeg
puede no leído como el clip es *`VIDEO_NOT_DECODABLE` (422). Un descodificar aquello falla *partway, o corre pasado
su tiempo ató, es *`VIDEO_DECODE_FAILED` (422) y la importación está abortada.

**La misma sesión como el navegador.** Cada superficie empieza un [vídeo-importar
*session](#a-video-import-is-a-session-not-a-run), anexa los marcos y comete, bajo los mismos
límites y la misma verja: marco *`k` es el último marco presentado en o antes de *`k / fps` segundos
después del primer marco. Cualquier fallo o la anulación aborta la sesión, así que nada logra el
proyecto. La serie de complexión del descodificador está grabada como la fuente  *`materializer`, por ejemplo
*`ffmpeg/<version>;select=fps-up;scale=bicubic;qscale=2;threads=1;pix=yuvj420p;bitexact`.

### Compartió marcos con fuentes más tempranas

Importando un clip otra vez, o en otra tasa, crea una fuente nueva cada vez; bytes de marco idéntico
son todavía almacenados una vez por proyecto, así que el punto de ocurrencias del marco de la fuente nueva en algunas ventajas una
fuente más temprana ya controles. Después de un exitoso cometer el resultado dice tan en *`overlap`:

| Significado | de campo |
| --- | --- |
| *`occurrences` | #Puesto estos controles de fuente. |
| *`distinct_assets` | Las imágenes distintas aquellas #puesto descodificaron a. Un estático disparó aquello descodifica a una imagen diez tiempo es una ventaja , tan *`occurrences - distinct_assets` (*`repeated_within_source`) es repetición dentro de la fuente, no *overlap. |
| *`already_in_project` | Ventajas distintas una fuente más temprana de cualquier clase almacenó primero, las imágenes quietas incluidas. |
| *`shared_assets` | Ventajas distintas que al menos uno **otra fuente de secuencia** del mismo proyecto también aguanta una #puesto de. |
| *`shared_fraction` | *`shared_assets / distinct_assets`. |
| *`source_count`, *`sources`, *`omitted_sources` | El *overlapping fuentes: como máximo cinco está nombrado (*`source_id`, *`name`, *`shared_assets`), más compartido primero, y el resto es sólo contó. |

Esto es un leído de las ocurrencias el cometer sólo escribió, así que el clip está descodificado una vez y un repetido
comete contesta el mismo informe.  Es *symmetric: cuándo una importación más tardía *overlaps una fuente más temprana,
el más temprano uno informa el mismo compartiendo de entonces encima.  Mira sólo dentro del proyecto, así que los bytes idénticos de otro
proyecto son ventajas diferentes y ningún nombre de otro proyecto parece.

Un marco compartido no es una reclamación que dos clips son el mismo vídeo . Dos extracciones de un clip pueden
compartir unos cuantos marcos o ninguno, y dos clips diferentes pueden compartir unos cuantos. Nada está fusionado, *reused,
*renumbered o sacado, y los lotes más tempranos se quedan tan  son; las extracciones diferentes de un
vídeo son un legítimos *workflow, así que el informe es información , no una negativa. La razón  vale
leer es la ruptura de emisión: los bytes idénticos que abarcan dos secuencia bloquea puesta aquellos bloques en uno
pliegan, los cuales pueden mover los pliegues fuera del pidió fracciones. Ve [Manteniendo los vecinos de
una secuencia *apart](releases.md#keeping-a-sequences-neighbours-apart) y preestreno el resultado con
[*`release split-preview`](releases.md#previewing-a-split) antes de editorial.

Una importación anulada o fallada comete nada y lleva ningún informe (*`overlap` es *`null` cuándo
*`cancelled`). El vídeo del navegador-pantalla de importación comete a través de *`POST
/video-imports/{import_id}/commit`, el cual contesta el lote tan antes y tiene no *`overlap` campo;
el informe para su fuente es disponible a través del *SDK como *`SourceService.overlap(source_id)`.

### Opciones

El significado es el mismo en todas partes; la ortografía no es.

| | #Cli | *MCP *`ingest` | RESTO | *SDK |
| --- | --- | --- | --- | --- |
| Clip | una ruta de lima regular | una lima de vídeo ruta | *`file` parte de un *multipart cargar | unos Marcos |
| de ruta por segundo (*default 1.0) | *`--fps` | *`fps` | *`fps` | *`extraction_fps` |
| inicio de Ventana, secunda | *`--start-seconds` | *`start_seconds` | *`start_seconds` | *`start_seconds` |
| fin de Ventana, segundos (*default: el fin del clip) | *`--end-seconds` | *`end_seconds` | *`end_seconds` | *`end_seconds` |
| Gamas, segundos (muchos; en vez de una ventana) | *`--range START:END`, *repeatable | *`ranges` | *`ranges` | *`ranges` |
| cuenta Exacta en una gama | *`--range START:END@N` | *`ranges[].count` | *`ranges[].count` | *`CountedRange` |
| cuenta Exacta sobre el clip entero | *`--count N` | *`sample_count` | *`sample_count` | *`sample_count` |
| Escala, porcentaje 1-100 (*default 100) | *`--scale` | *`scale` | *`scale` | *`scale_percent` |
| nombre de Lote y #sello de grupo | *`--batch-name`, *`--group-label` | *`batch_name`, *`group_label` | *`batch_name`, *`group_label` | *`batch_name`, *`group_label` |

*`--start` En el CLI es la bandera más vieja  que aprueba y empieza el lote, el cual es por qué la ventana
es *`--start-seconds` y *`--end-seconds`. Cada respuestas de superficie con *`import_id`, *`source_id`,
*`batch_id`, *`frame_count`, *`materializer`, *`cancelled` y *`overlap`.

```bash
visionset ingest ./drive.mp4 -p road-signs --fps 2 --start-seconds 10 --end-seconds 70 --scale 50
```

### Varias gamas, o cuentas exactas

Ambas selecciones viven en uno importa sesión y un lote.

**Gamas en una tasa.** *`--fps 1 --range 0:20 --range 30:40` Muestras 0-19 *s y 30-39 *s encima el
*`k / fps` verja, y nada entre. Las gamas son en segundos y medios-abiertos (el inicio es *sampled, el
fin no es). Un fin desaparecido (*`30:`) carreras al fin del clip y un inicio desaparecido (*`:20`) empieza en 0.
 Son *canonicalized como el navegador es es: *clamped al clip, ordenado, y *overlapping o
las gamas adyacentes fusionaron, así que un punto de verja nunca es dibujado dos veces. Una gama que es vacío, revocado,
no finito o enteramente fuera del clip está rechazado. Una ventana (*`--start-seconds`, *`--end-seconds`)
y *`--range` no puede ser combinado. Uno *ingest nombres como máximo 1000 gamas, en cualquier modo.

**Cuentas exactas.** *`--range 0:20@20 --range 30:40@5` Sorteos 20 muestras de *`[0, 20)` y 5 de
*`[30, 40)`: 25 ocurrencias de marco. *`--count N` Hace igual sobre el clip entero. Muestra *`i` de *`n` en
*`[a, b)` está pedido en *`a + i * (b - a) / n`, computó exactamente, y *`b` nunca es pidió. Las
reglas, cada rechazados con un error de validación más que ajustó:

- Cada gama lleva *`@N` o ninguno , y *`--fps` no es dado con cuentas;
- *`--count` no es combinado con *`--range` o *`--fps`;
- contó las gamas son disjuntas (adyacentes está dejado), mentira dentro del clip, y no es *clamped o
  fusionado, porque aquello cambiaría la cuenta pidió;
- una cuenta es un número entero  de al menos 1, y los totales respetan los mismos límites de marco como cualquier
  sesión, comprobado antes de descodificar.

Como en el *fps verja, los sorteos descodificadores el último marco presentado en o antes de cada tiempo pedido.
Cada marco mantiene ambos tiempo: *`requested_timestamp` es el pedido-para tiempo y *`source_timestamp` el
tiempo de presentación del marco dibujado, los cuales difieren en un variables-marco-clip de tasa. Dos peticiones que
tierra en el mismo marco, o una cuenta el clip no puede suministrar con marcos distintos, fallar el *ingest con
*`VIDEO_DECODE_FAILED` y abortar la sesión; ningún marco está repetido para lograr una cuenta. Los
píxeles idénticos en marcos diferentes son una ventaja con una ocurrencia por petición, tan las cuentas son ocurrencias
de marco , no ventajas únicas. Las #puesto nunca son compactó: un vacío entre hojas de gamas
coloca *unused, y orden de #puesto es orden de tiempo . Una fuente de cuenta ha *`extraction_fps` de *`null`
y *`sample_counts` en su *provenance; la versión de póliza del muestreo es sin cambios. La misma identidad
descodificadora y la petición dan los mismos marcos; nada está prometido a través de descodificadores o versiones.

Con *`group_by: "sequence"`, *`block_size` en una fuente de cuenta es un número  de #puesto en aquella
gama  propio espaciando, no de segundos. Los bloques mantienen cada bloque en uno pliega pero no saca *temporal
escape: los marcos adyacentes todavía pueden caer cualquier lado de una frontera de bloque. Ve
[*releases](releases.md#keeping-a-sequences-neighbours-apart).

El navegador  *timeline ofertas varias gamas en una tasa común y no cuentas exactas; las cuentas exactas son
un servidor -*ingest capacidad y el navegador *UI para ellos no es proporcionados.

Las #CLI huellas la cuenta de marco, el lote y la complexión descodificadora en *stderr y el lote *id sólo en
*stdout. El *SDK la llamada es
*`VideoIngestService(workspace, decoder).ingest(project_id, path, extraction_fps=..., ...)` (gamas y cuentas a través de *`ranges=` y *`counts=`) con
*`decoder = visionset.video.default_decoder()`; *`check(path, ...)` carreras el *pre-controles sin
escritura cualquier cosa.

El resto es *`POST /projects/{project_id}/video-ingests`, carga sólo:  hay ninguna ruta de servidor y no *URL
parámetro. Las negativas hicieron antes de un trabajo existe es 404 *`PROJECT_NOT_FOUND`, 500
*`VIDEO_DECODER_UNAVAILABLE`, 422 *`VIDEO_NOT_DECODABLE`, 422 *`VALIDATION_ERROR` (una ventana mala, gama, cuenta, tasa
o escala) y 413 *`UPLOAD_TOO_LARGE` (una parte encima 4 *GiB o un ente encima 16 *GiB). *Otherwise La
respuesta es 202 con un trabajo de fondo de escribir *`video.ingest` y *`Location: /background-jobs/{id}`;
lo encuesta hasta que *`succeeded`, y *`result` controles los seis campos. *`processed` Y *`total` marcos de cuenta.
Un nombre de lote del espacio, un corte sobre los límites de importación o demasiadas importaciones abiertas falla el trabajo con el
emparejando *`error_code`. El clip cargado está escenificado bajo el *workspace  *`uploads/.video-<id>/` y
eliminó aun así la petición o fines de trabajo. Uno cuyo trabajo nunca corrió - anulado mientras *queued, o
fallado después de un accidente - está sacado en el vídeo próximo-*ingest cargar o inicio de servidor, una vez ningún *queued
o corriendo el trabajo lo nombra y  ha sido *idle para diez minutos. Sólo los marcos están mantenidos.

### Autorización

- **#Cli:** la ruta la persona escribió. Un *URL u ortografía de protocolo (*`http:`, *`pipe:`, *`concat:`,
  *`file:`) o un *FIFO o el aparato es un error de uso  (salida 2).
- ***MCP:** Una riña de ruta explícita que resuelve, *symlinks incluido, a una lima regular legible.
  *URLs, ortografías de protocolo, *FIFOs y los aparatos están rechazados con *`VALIDATION_ERROR` antes de que cualquier cosa
  corre; un directorio es la carpeta  *ingest, tan antes.
- **Resto:** carga sólo, así que un *token el titular no puede hacer el servidor leído una lima arbitraria.

### Límites

Los límites propios de la sesión (marcos por importación, píxeles por marco, importaciones abiertas por proyecto) está
comprobado antes de descodificar. Los marcos son *streamed en *chunks de 16. La descodificación es acotada a 2 plus de minutos
10 segundos por segundo del clip descodificó; pasado que *FFmpeg es asesinado y el *ingest falla con
*`VIDEO_DECODE_FAILED`.

### Anulando

- **#Cli:** *Ctrl-#C parones el descodificar en el marco próximo, aborta la importación y sale 1 con
  *`Cancelled: ...`. Un segundo *Ctrl-C interrumpe inmediatamente; la importación es todavía abortó.
- ***MCP:** Anulando la llamada de la clienta hace igual, y un *`progressToken` recibe progreso
  de marco. El tiempo del adaptador ató clientes de portadas que no puede anular.
- **Resto:** *`POST /background-jobs/{id}/cancel` parones en el marco próximo y aborta la importación. Un
  anular aquello llega después del último marco, mientras la importación comete, puede encontrar el lote ya
  hizo: el trabajo lee *`cancelled`, pero su *`result` ha *`cancelled: false` y el *`batch_id`.

### Determinismo

La misma identidad descodificadora (complexión y encuadres fijos) y las mismas opciones dan los mismos marcos y
*hashes. Los bytes no **son** prometidos idénticos a través de *FFmpeg complexiones o versiones, ni contra el descodificador del
navegador; el *`materializer` en el *provenance dice cuál les produjo.

### Si *FFmpeg falta

Instala él de la #gerente de envase del sistema operativo (*`sudo apt install ffmpeg`,
*`brew install ffmpeg`, *`winget install ffmpeg`) y control que *`ffmpeg -version` informes 6.1 o
más nuevos. Para una copia fuera de *`PATH`, puesto *`VISIONSET_FFMPEG` y *`VISIONSET_FFPROBE` a las rutas llenas
de los dos programas. O importar el clip en el navegador, el cual necesita ninguno de este.

## Una importación de vídeo es una sesión , no una carrera

*`IngestService.ingest` Es uno llama porque un directorio puede ser listado y leído a la conclusión en
una procesa, uno pase bloqueador. Un vídeo no puede ser, para una razón que tiene nada para hacer con
actuación: **en un navegador importa el servidor nunca recibe el clip.** El navegador *demuxes y
lo descodifica localmente, uno *JPEG marco a la vez, y postes cada marco a través de aun así muchos pide aquello toma - cuál
significa la obra ahora tiene un *medio*, un tramo arbitrario de tiempo entre "aquí es qué I estoy a punto de
 enviar" y "aquello era todo  de él", y una llamada síncrona sola ha en ninguna parte para poner aquello. Tan
*`VideoImportService` es un servicio de su propio más que una segunda rama en *`IngestService`, con
su propio *lifecycle:

```
POST   /projects/{project_id}/video-imports    declare the clip, open the session   → VideoImportOut
POST   /video-imports/{import_id}/frames       stage a bounded chunk of frames      → VideoImportOut
POST   /video-imports/{import_id}/commit       every expected frame has arrived     → BatchOut
DELETE /video-imports/{import_id}              throw the session away               → 204
```

*`start` Es un ***declaration**: *`metadata` es lo que el descodificador propio del cliente leído del envase,
tomado tan *provenance más que *probed, porque  hay nada aquí a sonda él en contra. Su
*`fps` es la tasa el clip estuvo *disparado* en y es *`null` para un variable-valorar uno, el cual tiene no
tasa sola; la tasa  está siendo cortado en es *`extraction_fps`, y nunca es puesto en el otro es
sitio. Qué no
**es** la confianza apechugada con es *`expected_frame_count` - las gamas y valorar la visita declaró es
*canonicalized y servidor contado-lado, el mismo *`expected_frames` aritmética
[fuentes.*md](sources.md) Describe, así que "cada marco llegado" en cometer es un hecho esto procesa
computado más que la reclamación de un cliente.

*`append_frames` Descodifica qué  está entregado, a través del mismo *`ImageProcessor` una imagen-directorio
*ingest usos - ver [medios de comunicación.*md](media.md) - Así que un marco que no es un *JPEG está rechazado en la #algo
más que almacenado y descubrió más tarde. Qué  está comprobado *en contra* es la sesión  propio
*declaration: un marco tiene que descodificar al ancho y la cota del clip después de *`scale_percent`, el mismo
*`scaled_dimension` aritmética el *materializer carreras. Comparando un marco sólo con su descriptor
propio sería circular, ambas mitades siendo la clienta  es, y dejaría una sesión declara una
geometría y ventajas de control de otro. Aquellos son dimensiones de exposición , así que un clip el envase *rotates
necesidades nada de particular, y una parte está rechazada de su **peso** antes de que cualquiera de aquel: el techo es
que geometría  propio *raster, el cual ningún sincero codificando de  supera, y  está leído del mango
más que después de que un descodificar. Las partes son *streamed, nunca leídos enteros - *`FRAMES_PER_REQUEST` *bounds cuántos
 llegar y nunca qué grande uno es, y el *multipart *parser lo aplica, así que el pasado de parte el
tapón está rechazado antes de que  es *spooled. Es también idempotente ** por contenido**: el mismo ordinal llevando los mismos
bytes es un normales *retry y escribe nada; el mismo ordinal llevando los bytes diferentes es
*`FRAME_CONTENT_CONFLICT`, el cual una sesión no puede resolver en su propio y tiene que ser abortado y
retomado - y que controles de adjudicación debajo dos sinceramente concurrentes anexa en uno ordinal,
donde el índice único rechaza el perdedor es insertar y el *re-leído lo resuelve.

**Un marco  *timestamps está derivado de su ordinal, no leído de su descriptor.** Un ordinal es
un índice de verja , así que el momento  nombra es *`ordinal / extraction_fps` - una #reparto el servidor hace
fuera de la sesión  propio *provenance - y un *`requested_timestamp` aquello no es que el número
contradice el ordinal  llegó junto a. *`source_timestamp`, cuándo el cliente informa uno, es el
tiempo de presentación de la muestra de hecho dibujada para aquel punto de verja, el cual es la última muestra  en o
antes de que lo, así que uno *después de* el punto de verja no podría haber provenido que muestreo en absoluto. Cualquier
contradicción es *`FRAME_TIMESTAMP_OFF_GRID` - rechazado más que silenciosamente corregido, porque
escribiendo el número derivado sobre el enviado uno grabaría un *provenance nadie produjo.

**El invariable la sesión entera existe para proteger: nada escenificó es un proyecto *`Asset` antes de
*`commit`.** Entre *`start` y *`commit`, los marcos sientan en el *blob tienda y en *`video_import_frame`
filas que ningún listado, lote o *dataset control de afiliación puede ver. Un tabulador cerrado, un descodificador chocado,
una sesión abortada - cada uno de ellos añade ninguna ventaja y ningún lote al proyecto, el cual es la
hacienda  un *`IngestJob` nunca tuvo que prometer, porque un normal *ingest la carrera es un
proceso   un pase y cualquiera completa o deja un trabajo enganchado en *`running` con cualquier lo ya
había escrito. *`commit` Es el momento solo que cambios:  rechaza con
*`VIDEO_IMPORT_INCOMPLETE` mientras cualquier ordinal esperado todavía está perdiendo, y *otherwise turnos cada
marco escenificado a una ventaja, escribe uno enmarca ocurrencia por marco escenificado (incluyendo un marco cuyos
bytes *deduplicated a una ventaja de existir), adosa las ventajas a un lote, y marca la sesión
*`committed` - todo en una transacción, e idempotente, así que un *retried comete contesta el lote el primer un hecho más que
 hacer un segundo. El lote es el borrador  *`start` estuvo dado como *`batch_id`, o uno creó aquí
nombrado por *`batch_name` y fallando que después de que el clip; un objetivo que estuvo aprobado o eliminado mientras
el clip descodificó está rechazado - *`BATCH_NOT_EDITABLE`, *`BATCH_NOT_FOUND` - más que reemplazado con
un lote nadie escogió. El escenificó las filas van en cometer, exactamente como  van en abortar:  son ventajas
ahora, y los marcos de una sesión terminal son rema nada leerá otra vez.

*`abort` Echa una sesión fuera: sus filas de marco van con él, su *blobs  no (contenido-dirigido, y
un huérfano uno es *unreachable más que incorrecto, la misma póliza un *ingest que residuos una lima después de
almacenar parte de él ya vidas con), y el *`VIDEO` fuente  declaró estancias de momento,
porque abortando  no *un-declarar que alguien ofreció este clip.

**Una sesión es una fila  alguien puede pedir, así que dos *bounds sentar en *`start`.** Un proyecto puede aguantar sólo
tantas sesiones *`open` inmediatamente - *`TOO_MANY_OPEN_VIDEO_IMPORTS` pasado que, resuelto por cometer
o abortando un - y un *declaration de quién *corte seleccionado* aguanta más los marcos que una sesión pueden
escenificar es *`VIDEO_IMPORT_TOO_LARGE`, el cual es cómo una duración y una tasa que es cada cual individualmente
en *bounds está cogido.  Es la cuenta  sobre las gamas canónicas y nunca la verja propia del clip, así que
un registro largo con selección a escasa es una importación normal y estrechamiento uno sinceramente impulsos
la negativa. Una geometría de marco declarada ningún descodificador aquí podría abrir está rechazado también, el cual es también
qué mantiene el por-techo de peso de la parte un número más que cualquier una visita declaró. La misma llamada barre qué era sinceramente abandonado: una sesión tampoco
cometida ni tocado para un día está eliminado *a través de su fuente*, el cual *cascades la sesión y
cada marco escenificaron debajo él fuera junto. Eliminando la sesión sólo dejaría uno *`VIDEO`
fuente por intento abandonado detrás para siempre, el cual es el mismo *unbounded crecimiento uno somete encima. Una
sesión comprometida nunca es barrida - su fuente es el *provenance de ventajas alguien está anotando.

## En el navegador

Abierto **Añadir imágenes** del proyecto para cargar *stills, punto-escáners de nube, o un clip de vídeo.
El directorio carga uso *`useIngestRun`. Importaciones de vídeo utilizan *`useClipImport` para inspeccionar el clip,
puesto sus gamas, tasa, y escala, entonces descodificar y cargar sus marcos. El navegador utiliza
*`@visionset/media` para inspeccionar el clip antes de enviar cualesquier marcos.

Punto-escáners de nube toman la ruta de directorio también. Las rutas de diálogo un pasar por prórroga de lima,
caso-*insensitively: cuándo cada lima es *`.pcd` o *`.ply`  es un escáner  carga, y una gota que escáners
de mezclas con otras limas está rechazado en el diálogo, pidiendo los escáners para ser añadidos por separado,
porque una fuente aguanta uno amable. Un escáner carga necesita un **marco** - *`lidar_flu`, *`camera_rdf` o
*`lidar_rfu` - y ninguno es *preselected: no puede ser leído de las limas, así que **Carga *N los escáners**
se queda inutilizados hasta que uno está escogido. Si cada lima realmente es un escáner no es
juzgado aquí; su encabezamiento está leído en *ingest, y una lima que no es uno está informado en el corrido como
cualquier otro elemento ilegible es. Registrando y el lanzamiento es las mismas dos imágenes de llamadas  marca, y
la carrera está asomada la misma manera . Una inscripción los residuos de servidor todavía deja
el cargados archiva escenificado bajo *`<workspace>/uploads/` - aquello es la postura de escenificar  cada cargar
tiene, no una filtración; ve [*api.*md](api.md#conventions) Y [fuentes.*md](sources.md#over-http-a-directory-is-an-upload-a-clip-is-never-one).

Un clip *`@visionset/media` puede abrir coge un jugador de preestreno y un *timeline: arrastrando encima  selecciona
uno o más **gamas de clip**, tramosa mediasabiertos la importación leerá. La selección está almacenada
canónicamente — *clamped al clip, ordenado, *overlapping y tocando las gamas fusionaron, una portada llena
que colapsa a la selección vacía — encima exactamente la aritmética *`sources.md` describe, *ported así que una
cuenta de marco computó aquí empareja lo que el servidor derivaría de las mismas gamas. Un clip los residuos descodificadores del
navegador - ninguna pista de vídeo, un envase  puede no *parse, un *codec *`VideoDecoder`
no tocará, o un navegador que pierde *WebCodecs enteramente - superficies un de *`VideoRefusal` está
cerrado conjunto de razones más que un fallo genérico, y empieza ninguna importación en absoluto.

Directorio *ingest espectáculos la cuenta de progreso y asuntos de grupos por *`IngestFailureKind`.  Ofrece
***Resume** cuándo una carrera ha fallado. Ve [el Añadir imágenes *dialog](ui.md#the-add-images-dialog-and-the-order-the-domain-forces).

Importación de vídeo asoma cuántos marcos la sesión ha recibido y comete automáticamente después del
último marco está cargado. El uso **Anula importación** para parar un en-importación de progreso antes del cometer.
A *retry una importación parada, anularlo y empezar una sesión nueva. Después de una importación exitosa, el
diálogo te puede tomar a aprobación de lote o abrir el lote resultante.
