# Fuentes

Unos récords de fuente donde las ventajas de un proyecto provinieron. Registro una imagen o punto-directorio
de nube antes de que [*ingesting](ingest.md) sus limas. Una importación de vídeo graba el clip
*metadata y encuadres de extracción informaron por el cliente, entonces carga el descodificó marcos; un
servidor-vídeo de lado *ingest hace igual con *metadata lo *probed y un descodificador se corrió.
[*Labeled *dataset *imports](import.md) Puede también el récord ordenó secuencias para pistas.

## Dos puertas, uno por amable

Uso *`SourceService.register_images` para registrar un *`IMAGE_DIRECTORY` fuente.

```python
sources = SourceService(workspace)

stills = sources.register_images(project.id, Path("~/captures/2026-07").expanduser())
```

*`VideoImportService.start` Crea un *`VIDEO` fuente y abre la sesión para cargar sus
marcos. Uso *`SourceService.get`, *`.list`, y *`require_source` para leer cualquier clase de fuente. Ve
[importación de vídeo *sessions](ingest.md#a-video-import-is-a-session-not-a-run).

*`register_point_clouds(project.id, directory, frame=ScanFrame.LIDAR_FLU)` Es la puerta a un
*`POINT_CLOUD_DIRECTORY` fuente - ver
[Punto-directorios de nube y su *frame](#point-cloud-directories-and-their-frame).

Un *`IMAGE_SEQUENCE` la fuente no tiene ninguna inscripción en absoluto. Un [*import](import.md) cuyo *dataset
órdenes *stills, como un *OpenLane segmento, un *MOTChallenge secuencia o un *CVAT tarea de vídeo, escribe uno por secuencia dentro de su transacción propia
a través de *`SourceService.add_image_sequence_in`, con las ocurrencias de marco de la secuencia, tan las pistas
les pueden observar. Como una importación de vídeo, cada carrera escribe un nuevo un, bajo un fresco
*`image-sequence-import:<uuid4>` *locator que nombres ninguna ruta, y nada *ingests de él.

Un *`POINT_CLOUD_SEQUENCE` la fuente es igual para escáners: una importación cuyo *dataset órdenes sus escáners,
como un *nuScenes escena, escribe uno por secuencia a través de *`SourceService.add_point_cloud_sequence_in`,
bajo un *`point-cloud-sequence-import:<uuid4>` *locator.  Declara no *`frame` y toma ninguna
calibración (*`CALIBRATION_NOT_APPLICABLE`): cada escáner se queda una ventaja del punto-directorio de nube
en la raíz de importación, de quién declaró enmarcar sus #sello están leídas en.

*`register_images` Controles que el directorio existe y es un directorio, y parones allí. Qué es
*en*  está leído en *ingest, porque una cuenta tomada en la inscripción sería *stale por el tiempo
cualquier cosa lo utilizó.

## Qué unos récords de fuente

| Significado | de campo |
| --- | --- |
| *`kind` | *`image_directory`, *`point_cloud_directory`, *`video`, *`image_sequence` o *`point_cloud_sequence` - un *`SourceKind` |
| *`locator` | identifica el origen; sólo las dos clases de directorio prometen que es una ruta este proceso puede abrir |
| *`display_name` | qué alguien pidió esta fuente para ser *llamada*, o *`None` para nadie dijo |
| *`registered_at` | *timezone-UTC consciente, la **primera** inscripción |
| *`capture_params` | operador opaco-suministró *provenance; nada ramas encima él |
| *`video` | un *`VideoProvenance`, presente exactamente cuándo *`kind` es *`video` |
| *`calibration` | el cámara detrás de sus marcos, o *`None` - ver [Cámara *calibration](#camera-calibration). Nunca en un punto-directorio de nube o secuencia |
| *`frame` | la convención axial un punto-los escáners de directorio de nube están escritos en, presente exactamente cuándo *`kind` es *`point_cloud_directory` |

*`locator` Es el nombre del ámbito para qué utilizado para ser incondicionalmente *`path`, y el rebautizar es el
punto: un directorio  *locator es un canónico *filesystem ruta, *`canonical_path`-normalizado, y este
proceso lo puede abrir. Un *`VIDEO` fuente  *locator es *`video-import:<uuid4>` - un *token nombrando que
importación y nada más, opaco a cada lector pero *`VideoImportService` él, y único por
importar tan dos clientes que declaran "el mismo" clip es todavía dos fuentes más que uno rema correr
para ser primero. Nada río abajo está titulado para tratar él como ruta; la columna de base de datos subyacente
es todavía nombrada *`path` y sin cambios, porque el rebautizar es un ámbito-promesa de nivel, no un *schema
migración.

*`display_name` Existe porque no cada *locator tiene un último segmento legible: un HTTP carga de
*stills está escenificado bajo un contenido-directorio dirigido, así que su *basename es un 64-el carácter digiere,
y una importación de vídeo  *locator es un *bare *token sin segmento una persona reconocería en absoluto -
mientras un directorio nombrado en una terminal, o un clip alguien titulado antes de empezar la importación,
lleva algo una persona escogió. Gusta *`capture_params`  es fuera del tono de identidad —
que rebautiza no se tiene que bifurcar un origen a dos — y diferente *`registered_at` un valor declarado **
*refresh el almacenado uno, porque una #sello es *curation más que *provenance. *`Source.name` Es el
 deletreando de la resolución: el nombre declarado, más el *locator  último segmento, y  es lo que
ambas proyecciones de cable publican.

*`VideoProvenance` Es lo que un cliente  descodificador leído del envase - ancho, cota, la
*fuente* *fps, duración, *codec - más el cortado una descomposición correrá en: *`extraction_fps`, el
clip *`ranges` la extracción lee (vacío significando el clip entero), y *`scale_percent`, el porcentaje de
los marcos de medida nativos está almacenado en (100 significando *unscaled). Las gamas están almacenadas canónicamente —
*clamped al clip, ordenado, *overlaps y los tactos fusionaron, una portada llena que colapsa a la
selección vacía — así que dos ortografías de una selección no se puede bifurcar una fuente. El declarado *metadata está
mantenido totalidad más que *re-campo deletreado por campo, porque *`metadata.fps` es la tasa la lima estuvo
*disparada* en y *`extraction_fps` es la tasa  escogimos cortar ** él en, y *re-declarando el primer
junto al segundo es cómo el dos venido para ser confundido. *`metadata.fps` Es *`null` para un
variable-marco-clip de tasa, el cual tiene no tasa sola  estuvo disparado en; la tasa de extracción nunca es puesta
allí para llenar el vacío.

Un **cortedecuenta** exacta (servidor *ingest único) almacena *`extraction_fps` como *`null` y *`sample_counts`, una
cuenta por gama, en cambio. Sus gamas son mantuvo ordenado y disjunto pero nunca *clamped o fusionado, y
sus #puesto están numeradas en cada gama  propio espaciando con los vacíos dejaron en sitio; ve
[*ingest.*md](ingest.md#several-ranges-or-exact-counts).

Dos más paseo de campos junto a aquel corte, y  son sobre la descomposición más que el clip:
*`policy_version` nombres qué ortografía del muestreo gobierna — la verja, la rotación que maneja, la
escala que redondea — producido estos marcos, y *`materializer` nombres qué de hecho les descodificó (una
serie como *`"mediabunny/1.56.1"`, o *`None` para una fuente registrada antes de cualquier campo existido).
Bytes de marco no son reproducibles a través de descodificadores la manera un *JPEG  los bytes son reproducibles a través de
máquinas - dos navegadores pueden discrepar encima un envase - tan tampoco el campo promete que un clip descodificará
 la misma manera dos veces; dicen que qué póliza estuvo vigente y qué dibujó los marcos, así que un
cambio futuro a cualquiera es *legible en el dato en vez de una diferencia inexplicada entre dos
lotes.

El *`video`/*`kind` el emparejamiento es una invariante , aplicó encima construcción **y** encima tarea -
*`Source` es el modelo único en el ámbito con *`validate_assignment` encima, porque un
*`model_validator`  no *re-corrido cuándo  asignas a un campo. Leyendo  pasa por
*`source.require_video()`, el cual cria *`WorkspaceCorrupt` más que entregar atrás un *`None` que
cada visita tendría que afirmar fuera.

## Parámetros de descomposición #se mantienen la fuente, no en el trabajo

Una fuente puede ser *ingested más de una vez, y la promesa es que la misma fuente cede las mismas
ventajas. Aquella promesa sólo significa algo si los parámetros son parte  de qué "la misma fuente"
*es* - puesto les encima el *ingest trabajo y dos carreras de una fuente legítimamente podría discrepar, dejando
*idempotency con nada para ser medido en contra.

La consecuencia es deliberada: **un clip registrado en 1 *fps y otra vez en 5 *fps — o en 100%
y otra vez en 50% — es dos fuentes encima una lima**, no una fuente con una historia.

## Almacenando marcos en una medida más pequeña

Una importación de vídeo declara un opcional *`scale_percent` cuándo  empieza, y el cliente  propio
*materializer es qué lo aplica: cada marco él los postes ya sale en
*`max(1, (native * percent + 50) // 100)` por dimensión - *`scaledDimension` en *`@visionset/media`,
la misma fórmula de entero *`VideoProvenance.stored_width`/*`stored_height` computar del récord.
El servidor  no *resize cualquier cosa; sólo comprueba que un marco escenificado está declarado medida , descodificado,
empareja lo que la fuente dice cada marco de esta importación tendría que ser. Directorios de imagen siempre
almacenan *stills en su medida descodificada — unas resoluciones de mezclas de lote de imagen, y la exportación es donde una
medida uniforme está hecha.

Esto no es la exportación-cronometrar *resize: [*pre-procesando *recipes](preprocessing.md) traer cada
imagen exportada a una entrada de modelo medida en exportación. La importación-escala de tiempo existe para cortar cargar
y el almacenamiento costado para clips nadie necesita en resolución nativa, y  es permanente — las ventajas
*son* los píxeles más pequeños . Empezando otra importación del mismo clip en una escala diferente es una
segunda fuente.

## Imagen-inscripción de directorio es idempotente; una importación de vídeo nunca fusiona

*`register_images`  tono de partido es *`(kind, locator)` dentro de un proyecto: registrando el mismo
directorio dos veces regresa igual *`Source` más que un segundo un, de modo que una vez *ingest da
*`asset.source_id` un objetivo, "el cual fuente  esta ventaja provenida?" Tiene uno contesta.
*`capture_params` Es intencionadamente dejado fuera de aquel clave — *fragmenting un directorio a dos
fuentes porque un operador escribió una nota de lente diferente derrotaría el punto — y difiriendo
*params está escrito a la fuente emparejada en cambio.

Una importación de vídeo tiene no equivalente fusiona, a propósito. *`VideoImportService.start` Siempre crea una
fuente nueva, porque su *locator es un fresco *`video-import:<uuid4>` cada vez -  hay ningún
"clipyasabido" para emparejar en contra, desde una importación nunca es emparejada en los bytes del clip. **Dos
importaciones de qué una persona considera la misma lima es dos fuentes **, exactamente como dos inscripciones
de un clip en gamas o tasas diferentes ya eran antes de este cambio; ventaja-contenido de nivel
que dirige es qué de hecho *deduplicates marcos idénticos, y él  que a toda costa de cuánto
 punto de fuentes en ellos.

Aquello compartiendo está informado, no resuelto: un clip *ingested mientras otra fuente aguanta algunos de sus
marcos dice qué fuentes  son y cuántos marcos distintos están compartidos (ve [Compartido enmarca con
más temprano *sources](ingest.md#shared-frames-with-earlier-sources)). Las ocurrencias de cada estancia
de fuente como  eran, y una fuente nunca es adosada a un más temprano uno con una extracción diferente.

El índice único debajo *`register_images` todavía lleva las columnas viejas del vídeo -
*`uq_source_project_kind_path_fps_ranges_scale`, sobre *`(project_id, kind, path,
coalesce(json_extract(video, '$.extraction_fps'), 0), coalesce(json_extract(video, '$.ranges'),
''), coalesce(json_extract(video, '$.scale_percent'), 0))` - porque el almacenados rema todavía llevarles
 y cayendo una columna es una migración  nadie ha pedido. Para un *`image_directory` fila
aquellos plazos son siempre los mismos tres ceros, así que el índice  qué siempre hizo:  es el
*backstop debajo dos inscripciones concurrentes de una carpeta, el cual el módulo *docstring para
*`SourceService` llamadas peso muerto para el el escritor dejó allí. Para un *`video` fila cada *locator
es ya único, así que el mismo índice puede nunca fuego para uno - la garantía  existió para dar
fuentes de vídeo es ahora dadas *structurally, por el *locator él, más que por este constreñimiento.

### El vacío esto dejó, y cómo  estuvo cerrado

El *idempotency el control encima embarcado sin un *backstop, el cual *`docs/content/persistence.md`
llama un deseo: dos inscripciones concurrentes de una carpeta podrían ambos pasan el *pre-el control y ambos
insertan.  Era tolerable sólo porque nada *referenced una fuente, así que un duplicado era inerte - y
[*ingest](ingest.md) acabado que, por dar *`asset.source_id` un objetivo y dejando el ganador de una
raza decide una ventaja está grabada origen . El índice encima entró con él, *`coalesce`d más que
izquierdo de comparar *NULLs, porque *SQLite trata *NULLs en un índice único como **distinto** - un directorio
de imagen, cuyo *`video` es *NULL,  *otherwise nunca *collide con él, el cual es la mayoría  de
qué el índice es para.

Las dos capas hacen qué ellos  en todas partes más en esta tienda. El *pre-el control es lo que  productos una
respuesta amistosa; el índice es la garantía . Una visita que pierde la raza ve un crudo
*`ConstraintViolated`, y el remedio es para llamar el mismo método otra vez, el cual encuentra la fila del
 ganador y lo regresa. Una visita que en cambio esperas fuera de la tienda  *`busy_timeout` ve
*`WorkspaceBusy`, y el remedio es igual.

## Las rutas son *canonicalized una vez, y sólo para un directorio

*`canonical_path` Es *`str(Path.resolve(strict=True))`: absoluto, *symlinks seguido, tan *`./data`,
*`../project/data` y *`/abs/data` es una fuente.  Aplica a *`register_images` solo - una
importación de vídeo  *locator es un opaco *token el servidor *minted él, nunca una ruta cualquiera suministró,
tan  hay nada para resolver. Dos cosas *`canonical_path`  no :

- **No normaliza caso.** En un caso-insensible *filesystem - *macOS por *default, Ventanas
  siempre - *`/Data` y *`/data` es un directorio y registraría como dos fuentes. Más bajo-*casing
  sería incorrecto encima Linux, donde  son sinceramente dos.
- **No mira en el contenido.** Dos enlaces duros a uno *inode leído como dos orígenes. Qué los
  bytes *son* está pedido en *ingest, donde la respuesta es un contenido  *hash.

*`strict=True` Significa un origen que no es encima el disco es un *`FileNotFoundError`, y una lima ofrecida
dónde un directorio estuvo querido es un *`NotADirectoryError`. Ambos son sobre la máquina más que
el *workspace, así que ambas estancia fuera del *`VisionSetError` árbol.

## Encima HTTP, un directorio es un cargar; un clip nunca es uno

*`SourceService` Registros un directorio por ruta, y un cliente de HTTP tiene bytes más que una ruta.
Así que el [RESTO *API](api.md)  *`POST /projects/{id}/sources/images` toma *multipart - un *`files`
parte por imagen más un opcional *`name` - escribe las partes bajo *`<workspace>/uploads/`, y
registra qué  escribió. no **hay ninguna ruta que acepta un servidor-ruta de lado**:  entregaría
cada *token titular un arbitrario-el directorio leído, y las dos superficies que legítimamente aguantar rutas
reales, el CLI y *MCP, llamada el *SDK en-proceso y nunca pasar por HTTP.

El directorio de escenificar está nombrado por un **digerir del conjunto de parte entero** - *sha-256 sobre el ordenado
*`name:sha256` líneas - cuál es lo que  marcas *`register_images`  *idempotency sobrevivir el viaje. Las mismas
 limas bajo la misma fase de nombres a la misma ruta, así que un repetido carga regresa el *mismo*
*`Source` en vez de un segundo un sobre una segunda copia encima disco. Bytes diferentes, o los mismos bytes
bajo un diferentes *filename, es una oferta diferente y fase aparte.

Aquello carga-la elección única tiene un dividendo tranquilo: porque el servidor sólo escribió la lima, el
*`FileNotFoundError` y *`NotADirectoryError` encima es *unreachable de HTTP. Tampoco es un
*`VisionSetError`, tan tampoco tiene una entrada en el *API  mesa de error - y tampoco necesita uno.

Un cliente nunca ve *`locator`. *`SourceOut` Publica el nombre de la fuente y nada sobre la
máquina - cuál para un *`VIDEO` la fuente es doblemente cierta, desde entonces  nunca hubo una ruta de máquina para
empezar con. Una fuente de vídeo nunca es registrada a través de *`sources.py` en absoluto:  viene a ser
por *`POST /projects/{id}/video-imports`, un *JSON ente de declarado *metadata y ningún byte, o por
*`POST /projects/{id}/video-ingests`, el cual toma un clip cargado y descodifica él como trabajo
de fondo; ambos están documentados en [*ingest.*md](ingest.md).

## Declarando una fuente no está validándolo

Aquello era cierto de *`register_video`  sonda, y es todavía cierto de qué reemplazado lo. Un clip cuya
cola ha sido truncada todavía tiene un encabezamiento legible, así que la sonda propia de un cliente informa una duración
verosímil y *`VideoImportService.start` récords él sin queja - el servidor tiene ninguna manera de
saber *otherwise, desde entonces nunca ve los bytes. El daño, si  hay cualquiera, emerge más tarde y
por marco: cada cual uno está descodificado por *`ImageProcessor` como  está escenificado, y un marco que no descodificará
, o aquello descodifica a algo otro que su medida declarada propia, está rechazado allí. Cualquier cosa
aquello trata un exitoso *`start` como prueba un clip plenamente materializará es mal, en los mismos
plazos el aviso de inscripción viejo lo declaró.

## Calibración de cámara

Una 3D #sello está leída contra el cámara que tomó su imagen, así que una fuente puede llevar un
*`Calibration` y una ventaja puede *override él - la regla es
[las #sello Tridimensionales están calibradas imagen  *labels](architecture/decisions/three-dimensional-labels-are-calibrated-image-labels.md).
Un *`polyline_3d` o *`cuboid_3d` #sello (ve
[*annotations](annotations.md#a-3d-polyline-is-read-against-a-calibration)) está rechazado en una ventaja
sin calibración eficaz.

| Significado | de parte |
| --- | --- |
| *`intrinsics` | *`fx`, *`fy`, *`cx`, *`cy`, *`skew` (*default 0) en píxeles, y el *`width` *x *`height`  estuvieron medidos en |
| *`extrinsics` | requirió: una fila-importante 3*x3 *`rotation` y un *`translation` en metros, tomando el marco de sensor al aparejo es: *`p_rig = R p_sensor + t`. La rotación tiene que ser apropiada - ortonormal con determinante +1, a 1*e-4 |
| *`distortion` | opcional: *`plumb_bob`, *OpenCV  radial-tangencial *`k1`, *`k2`, *`p1`, *`p2`, *`k3` (*default 0) |

**El marco de sensor es *OpenCV es**: *x derecho, *y abajo, *z adelante a lo largo del eje óptico, en metros.

**La calibración eficaz de una ventaja es su propio *override, más su fuente es, más ninguno.** El
*override existe porque una ventaja importada tiene no *`source_id`, así que  es la manera única  una calibración
logra uno;  es *curation más que *provenance, y *replaceable hasta una 3D #sello está dibujada
en contra lo.

**La calibración no es identidad.**  Es fuera del índice de origen como *`capture_params`, y
*`register_images` toma ninguno: registrando el mismo directorio otra vez regresa la misma fuente con
su calibración *untouched, así que un *re-la inscripción puede no *re-interpretar las #sello ya dibujadas en contra
lo. *`CalibrationService` Es el escritor, y RESTO, el CLI y *MCP cada cual logra él a través de puesto,
coge y claro.

| Negativa | Cuando |
| --- | --- |
| *`CALIBRATION_RESOLUTION_MISMATCH` (422) | el *intrinsics estuvo medido en una medida otro que una ventaja  aplicarían a - para una fuente, cualquiera de sus ventajas sin *override de su propios, o un clip está almacenado medida de marco ; para aclarar una ventaja  *override, la calibración de fuente  caería atrás a. Una ventaja de medida desconocida toma cualquier |
| *`CALIBRATION_IN_USE` (409) | un cambio  *re-leer las3 #D #sello de una ventaja contra otra calibración, o dejarles con ninguno. Aclarando: una fuente es, mientras una ventaja de heredar les aguanta, o una ventaja  *override cuándo su fuente tiene ninguno para caer atrás a, o un diferente un. Reemplazando con una calibración diferente está rechazada la misma manera , porque aquellas #sello estuvieron dibujadas contra el almacenados uno: una fuente es, mientras una ventaja que lo hereda (uno sin *override de su propio) aguanta 3#D #sello, y una ventaja  *override - comparado con la calibración en efecto para él, su *override o más su fuente es - mientras aquella ventaja les aguanta, así que un primer *override otro que la calibración heredada está rechazada también. Poniendo la calibración idéntica otra vez no es una sustitución y cambia nada; una primera calibración donde ninguno aplicó, un *override igual al heredado uno, y un cambio ninguna 3D #sello depende encima está aceptado |

Una ventaja *ingested después de su fuente estuvo calibrada no es medido en contra él en *ingest. Las carreras
de control cuándo una calibración está declarada, y otra vez *wherever una 3D #sello está leída en contra un - un escribir,
una importación, un publicar - así que una ventaja que unió una fuente calibrada en otra medida rechaza su
primera 3D #sello con *`CALIBRATION_RESOLUTION_MISMATCH` más que ser leído con las #periodo
focales incorrectas.

## Punto-directorios de nube y su marco

Un punto-directorio de nube aguanta solo *PCD o escáners de CHAPA, cada *ingested como uno *`point_cloud` ventaja
(ve [medios de comunicación.*md](media.md#point-cloud-scans)). Un escáner tiene no *intrinsics, así que sus #sello están leídas
contra el **marco su fuente declara**, no una calibración - la regla es el mismo
[decisión *record](architecture/decisions/three-dimensional-labels-are-calibrated-image-labels.md).
Nada está normalizado en *ingest: una coordenada está almacenada en exactamente las hachas el sensor escribió.

| *`ScanFrame` | Hachas | Arriba |
| --- | --- | --- |
| *`lidar_flu` | *x delantero, *y a la izquierda, *z arriba de | +*z |
| *`camera_rdf` | *x derecho, *y abajo, *z delantero (el marco óptico de un cámara de profundidad) | -*y |
| *`lidar_rfu` | *x derecho, *y adelante, *z arriba (*nuScenes' *LIDAR_COPA) | +*z |

Un *`cuboid_3d` en un escáner es un centro  y una medida en las unidades propias del marco y un *`yaw` sobre su
**arriba de** axiales, contador-en el sentido de las agujas del reloj visto de arriba. El *thumbnail está dibujado de arriba a lo largo del mismo
eje, adelante arriba del cuadro.

La inscripción es idempotente en el directorio, como *`register_images`, y un punto-directorio de nube
es una fuente diferente  de un directorio de imagen en la misma ruta. Registrándolo otra vez con
otro marco reemplaza el *declaration, a no ser que uno de sus escáners aguanta una 3D #sello: entonces  está
rechazado con *`CALIBRATION_IN_USE` (409), porque la #sello sería *re-leído en otras hachas. Las
carreras de control bajo la tienda es escribe cerradura, el cada #sello escribe toma antes de que  comprueba el
marco, así que un *cuboid no puede aterrizar entre el control y el cambio. La misma transacción cae los
preestrenos de los escáners de la fuente, el cual estuvo dibujado en el marco viejo, y el próximo *thumbnail *backfill
les dibuja en el nuevo un; hasta entonces un escáner  *thumbnail es *`THUMBNAIL_NOT_CACHED`. Un escáner
*thumbnail está servido para *revalidation más que tan inmutable, así que un navegador elige arriba del *redrawn
uno en el mismo *URL.
Un [*import](import.md) de escáners, como *`kitti` o *`nuscenes`, escribe o reutilizaciones el punto-fuente de nube en su
directorio en el *dataset  marco, y nunca *re-declara uno: una fuente allí en otro marco
rechaza la importación con *`CALIBRATION_IN_USE`, incluso mientras ninguno de sus escáners aguanta una #sello - diferente
registrando el directorio otra vez, el cual reemplaza el marco en aquel caso.
Declarando una calibración de cámara para un punto-directorio de nube, o para un escáner, está rechazado con
*`CALIBRATION_NOT_APPLICABLE` (409).

Cada superficie registra uno. El *SDK y *`visionset ingest DIR --point-clouds FRAME` tomar un
directorio en esta máquina, y tan hace el *MCP *`ingest` la herramienta dada un *`frame`. El resto toma los escáners
como un cargar, *`POST /projects/{project_id}/sources/point-clouds` con un requerido *`frame` campo
de forma, y les escenifica la manera  escenifica imágenes, así que cargando las mismas limas otra vez regresa la misma
 fuente. Un desaparecido o desconocido *`frame` es *`VALIDATION_ERROR` (422). El navegador  *ingest
la pantalla utiliza la misma ruta para *`.pcd` y *`.ply` limas - ver [*ingest.*md](ingest.md#in-the-browser).

## Declarando un grupo de captura

Marcos de un clip, una escena o uno captan la sesión es correlativa: ruptura una ventaja a la vez,
la validación acaba aguantar cercana-copias de entrenar marcos. Una receta de ruptura con *`group_by` mantiene
cada ventaja que comparte un *`group_label` en uno pliega - ver
[emisiones.*md](releases.md#keeping-a-group-in-one-fold) - Y un *ingest es donde dices que qué
ventajas pertenecen juntos. **Uno *ingest la llamada es una  capta grupo**: puesto cada clip, escena o sesión
en su directorio propio y *ingest cada cual con su #sello propia.

```python
ingest.ingest(clip_a.id, group_label="drive-2026-07-01-a")
ingest.ingest(clip_b.id, group_label="drive-2026-07-01-b")
```

| Superficie | Qué |
| --- | --- |
| *SDK | *`IngestService.ingest(source_id, group_label=...)`, o *`enqueue(..., group_label=...)` |
| CLI | *`visionset ingest DIR --project P --group-label NAME` |
| *MCP | el *`ingest` herramienta  *`group_label` RESTO |
| de riña | *`group_label` en el ente de *`POST /sources/{source_id}/ingest-jobs` |
| importación de Clip (*SDK, RESTO) | *`VideoImportService.start(..., group_label=...)`, o *`group_label` en el ente de *`POST /projects/{project_id}/video-imports`; cada marco el cometer crea lo toma, con el mismo primer-#sello-gana regla. La pantalla de clip del navegador tiene ningún campo para él todavía |

La #sello está normalizada la manera  un nombre es: circundante *whitespace está desnudado, y uno aquello es
espacio , más largo que 255 caracteres o aguantando un carácter de control o pausa de línea está rechazado con
*`INVALID_NAME` (422) antes de la fila de trabajo de la carrera existe; encima RESTO, uno más largo que 255 caracteres es
*`VALIDATION_ERROR` (422).  Está almacenado en el *ingest trabajo también, así que un
*queued carrera, o un fallado uno *resumed, escribe la #sello la visita pidió. Ventajas, el *ingest el trabajo
y cada listado de ventaja llevan *`group_label`, *null para ninguno. También aplica a un punto-directorio
de nube, cuyos escáners lotoman la misma manera.

**La primera #sello gana.** Una #sello es *provenance, como *`source_id`:  está escrito en una ventaja cuándo
la carrera *lo* crea y nunca reescrito. Una ventaja el proyecto ya aguantado - los mismos bytes
*ingested antes, bajo otra #sello o debajo ninguno - mantiene qué  llegó con y todavía une
el lote de esta carrera. La carrera informa cuántas tales ventajas mantienen una #sello otro que el
 declaró, como *`kept_other_label` del CLI  *`--json`, el *MCP herramienta y *`IngestResult`; el trabajo
de RESTO no les cuenta. Una lima repetida dentro de la carrera es una ventaja  y toma la #sello de la carrera.

Qué el sistema no puede inferir para ti:

- **Marcos correlativos que nadie etiquetó.** Una ventaja *ingested sin la #sello es una unidad  de su propio
  en una ruptura agrupada, tan marcos de un clip *ingested sin *`group_label` puede aterrizar en cada pliegue.
  El informe de ruptura  *`partial_group_labels` y *`no_group_labels` los avisos dicen que
  cuántas ventajas estuvieron cortadas sólo.
- **Cercano-duplicados.** Un *resized o *re-copia codificada, o una explosión de casi marcos idénticos, tiene
  bytes diferentes y es una ventaja diferente. Los bytes exactos únicos están reconocidos como la misma ventaja.
- **Dos #sello para una escena.** Dos directorios de uno colocan es uno agrupa sólo si  llevan uno
  etiqueta.

Una #sello no puede ser cambiada después de *ingest:  hay no *relabel o *regroup operación todavía, y
*ingesting los mismos bytes otra vez bajo otra #sello no les mueve. A *regroup existiendo
ventajas, *ingest les a un proyecto fresco con las #sello  quieres. Una importación de vídeo del navegador y un
*labeled *dataset la importación no toma una #sello declarada; una importación puede llevar el sus nombres
de formato - ver [importación.*md](import.md#formats).

## Qué es intencionadamente no aquí todavía

- **Ningún eliminar.** Una fuente desaparece con su proyecto  *cascade y apenas. La cuestión *ingest
  criado ahora tiene una respuesta, aun así: una ventaja ***outlives** el recibo  provino. Eliminando
  una fuente no tiene que tomar la ventaja, sus anotaciones, su *dataset afiliación o las emisiones que lo
  nombran, así que un futuros *`SourceService.delete` aclara *`asset.source_id` más que *cascading a través de él
 - y  tiene que  que él, porque aquella columna es intencionadamente no un tono extranjero (ve
  *`adapters/_tables.py` para por qué, y qué  cuesta).
- **Ningún caso.** Registrando una fuente anuncia nada. *`IngestCompleted` Es el caso esta área
  *emits, y [el *ingest *pipeline](ingest.md) lo posee.
- **No editar un grupo de captura.** *`group_label` Está escrito una vez, en la primera llegada de una ventaja -
  ver [Declarando una captura *group](#declaring-a-capture-group).
- **No clases remotas.** *`SourceKind` Es un cerró puesto aquello crece por un deliberado *kernel cambio con
  un método de servicio detrás él - ver el *enum  propio *docstring para por qué  es un *enum donde
  *`DatasetChange.operation` es un sencillo *`str`.
