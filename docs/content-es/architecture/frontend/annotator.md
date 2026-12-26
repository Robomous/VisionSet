# @*visionset/*annotator

[*`frontend/annotator/`](../../../../frontend/annotator/) Es el motor de anotación. Su
reclamación entera es que el separar cuál *decide* cualquier cosa - geometría, testaje de golpe, la
interacción máquina estatal, deshacer - es puro *TypeScript aquello nunca ha oído de un
navegador, y Reaccionar es uno *renderer sobre la copa de él.

## La frontera

```mermaid
flowchart TB
    subgraph Core["src/core/ — headless"]
        Geometry["geometry\npredicates · hit tests · transforms"]
        Interaction["interaction\nstates · events · effects · the table"]
        State["state\ndocument · command log · store"]
        Input["input\nkeys · chords · actions"]
        PointCloud["pointcloud\nframe · camera · rays · edit/"]
    end

    subgraph Adapters["src/adapters/ — hosts"]
        Viewport["viewport.ts\nscreen ↔ image, renderer-agnostic"]
        ReactAd["react/\nAnnotatorCanvas, layers, hooks"]
    end

    Host["a host application"]

    Interaction --> Geometry
    Interaction --> State
    Input --> Interaction
    PointCloud --> State
    ReactAd --> Core
    ReactAd --> Viewport
    Host --> ReactAd
```

*`src/core/` No puede importar Reaccionar y no puede nombrar un navegador global. Todo
aquello necesita una vidas en *`src/adapters/`. *`viewport.ts` Sienta en la raíz de adaptador
más que bajo *`react/` porque  es aritmética , y la aritmética tiene no anfitriona.

## Tres puertas, y cada cual coge algo el otros pueden no

Todo tres corrido bajo *`pnpm --filter @visionset/annotator lint`.

| La puerta | Dónde | Coge |
| --- | --- | --- |
| *`no-restricted-imports` | [*`eslint.config.js`](../../../../frontend/annotator/eslint.config.js), *scoped a *`src/core/**` | un Reaccionar importación |
| *`no-restricted-globals` | lima misma, alcance mismo | un navegador el objeto anfitrión utilizado como **valorar** |
| *`tsconfig.core.json` | [*`tsconfig.core.json`](../../../../frontend/annotator/tsconfig.core.json) | un *DOM tipo en una **firma** |

El tercio es el  el valor que entiende.  Compila el motor embarcado con
*`lib: ["ES2022"]` y *`types: []` - no *DOM biblioteca, ningún ambiental *`@types` - tan
*`function onKey(e: KeyboardEvent)` núcleo de interior falla para compilar. Un valor de
lectura *de regla de pelusa* las remisiones es *structurally ciegos a aquello, porque una anotación
de tipo no es una remisión de valor, y es exactamente la forma que filtrado a
*v1 es capapresuntamentepura.

Aquello cada puerta de hecho los fuegos lo es probó:
[*`tests/scripts/annotator_boundary.test.mjs`](../../../../tests/scripts/annotator_boundary.test.mjs)
presenta una vulneración de cada y afirma la puerta correspondiente lo rehusa.

## Cómo unas charlas anfitrionas a él

El motor toma cable-*shaped entrada y entrega cable posterior-*shaped salida, sin
capa de mapeo: *`src/core/types.ts` espejos el *API  formas propias - *`snake_case`
campos, geometría *nested bajo su tono propio, puntos como *`[x, y]` pares - y
*`src/core/wire.ts` *parses *`unknown` a ellos.

Qué viajes la otra manera es un documento , nunca HTTP. *`AnnotatorCanvas` *fetches
Nada; un anfitrión lee las anotaciones, les entrega encima, y escribe atrás lo que los
informes de tienda. Aquello es igual partido el sugerir la herramienta tiene: el motor posee la
*forma* de una sesión de sugerencia y el anfitrión posee la petición.

### El *lifetime de la herramienta, el *AI sesión y el modelo recordado

El anfitrión (*`ui-core`) mantiene *`activeClass` y *`activeTool` en trabajo-*scoped estado, por encima del
por-el marco remonta el vuelo, y reinicializaciones les cuándo los cambios de identidad del marco (la ventaja y, donde
las ocurrencias son separadas, la ocurrencia), nunca en un mismo-enmarcar *autosave, *refetch, cargando
remonta el vuelo o *schema *repin. El *default en una navegación real es Selecciona.

La preferencia de espectador *`annotator.keep-drawing-tool` (*`data/prefs.ts`, lugareño sólo, fuera a no ser que
*`"true"`) está leído en tiempo de navegación, no captado en monte, así que un cambio en Encuadres aplica al
 movimiento próximo. Cuando encima, la clase de dibujo y la forma están llevadas sólo si el destino les puede
tomar debajo la herramienta derivada autoritaria *resolver; un leído-único, destino cerrado o
incompatible resuelve Seleccionar. Nunca logra el *SDK, la base de datos o el deshacer historia.

El interactivo *AI la sesión es marco -local y muere con el marco, cualquier cosa la preferencia dice:
Sugiere nunca es armado encima llegada, las propuestas pendientes son *discarded, un en-petición de vuelo está
anulada y una respuesta tardía para el marco anterior está ignorada. Aceptado y salvó estancia
de anotaciones. El último modelo explícitamente escogido conexiones (el modelo del clic, el *Detectar todo*
detector y el *Esbozo con* modelo) está recordado por proyecto a través de la misma tienda
de preferencia; recordando no está armando. En un explícito *re-armar cada cual es *reused sólo mientras es todavía un
candidato para la clase aguantada — a punto, ofreciendo el pedir, dibujando una forma los controles de clase
(*`defaultModel`, *`usableDetectConnection`, *`outlinePipeline`). Uno aquello no es nunca es reemplazado
por otro: ningún modelo es en uso, la barra dice *`Choose a model` (el *`pick-model` bloqueador) o
inutiliza el control con la razón, y nada está enviado hasta que alguien elige de la lista.
Sólo un proyecto con nada recordó abre en el primer candidato listo. *Re-Armando Sugiere es
siempre una ley explícita.

Los tonos siguen la misma ruptura. *`core/input/bindings.ts` Resuelve un acorde a una acción;
*`runAction` lleva fuera lo que el documento posee y entrega todo más al anfitrión
a través de *`InputHost`: *`run(name)` para pasos de — marco de acciones anfitriones, la galería (*`g`), la
reseña *queue  *`next-unsettled` (*`u`) y *`next-low-score` (*`l`), zum, ayuda — y
*`admitTag(labelClass)`, pedido antes de un dígito de clase gira una etiqueta encima. Qué marcos capacitan
para *`u` y *`l`, y si una etiqueta puede ir en, es las reglas del anfitrión: en *`@visionset/ui-core`
el filtro de — galería de sesión de reseña, umbral de marcador, póliza de #sello, por-la etiqueta acepta vidas —
de marcas en la pantalla de trabajo (*`annotator/reviewQueue.ts`), por encima del por-el marco remonta el vuelo, y nunca
es persistió. El núcleo se queda *headless:  recibe un sí o ningún y nunca ve una póliza, un
umbral de marcador o Reaccionar. Un escáner tiene su mesa propia (*`SCAN_KEY_BINDINGS`), cuyo
*`next-unsettled` y *`next-low-score` *intents lograr el mismo paso anfitrión a través de
*`PointCloudStage`  *`onReviewNext`. La mesa clave llena es en
[anotaciones.*md](../../annotations.md#keys-are-bound-in-one-place-and-the-table-is-data).

### Un campo de cable nuevo no es aditivo aquí

*`parseAnnotation` Controles el conjunto clave **exactamente**: un *payload llevando un campo el espejo no
declara está *rechazado*, no ignorado. Aquello es lo que  marcas el espejo un contrato más que una
sugerencia, y la consecuencia es que añadiendo un campo a un *kernel modelo de cable es un cambio
de ruptura  a este cliente hasta cada movimientos de espejo con él, **en el mismo cometer**:

| Dónde | Qué movimientos |
| --- | --- |
| [*`src/visionset/server/models.py`](../../../../src/visionset/server/models.py) | el campo en *`AnnotationOut`, y el *`visionset/wire/`, *MCP y #CLI proyecciones |
| [*`frontend/annotator/src/core/types.ts`](../../../../frontend/annotator/src/core/types.ts) | el campo en *`Annotation` |
| [*`frontend/annotator/src/core/wire.ts`](../../../../frontend/annotator/src/core/wire.ts) | *`ANNOTATION_KEY_SET` **y** el *`parseAnnotation` ente |
| [*`frontend/ui-core/src/annotator/jobQueries.ts`](../../../../frontend/ui-core/src/annotator/jobQueries.ts) | *`WireAnnotation`, el cual es un segundo espejo  a propósito |

Entonces regenerar el *fixture — *`uv run python scripts/export_wire_fixtures.py` escribe
*`tests/fixtures/wire_annotations.json` del mismo *pydantic modelos *`openapi.json` proviene
 — y dar cualquiera en-fábrica de núcleo un valor. Nunca mano-escribir un *TypeScript copia de un *kernel
forma: extender el exportador y regenerar, el cual aguanta ambas puertas en paso.

Un campo las *estancias* de sellos del servicio de *`AnnotationCreate`/*`AnnotationUpdate`. Un campo un cliente
podría poner y nunca observar es una mentira en el *schema.

## El *rotated caja

*`obb` Es una 2D forma en la misma máquina como *`bbox`. Su aritmética es *`core/geometry/obb.ts`: la
ortografía canónica, un puerto del *kernel  *`canonical_obb` aquello es un punto fijo  en un valor
canónico, las esquinas, la prueba de golpe, los ocho agarradores en la caja está girado marco y el agarrador
de rotación allende el lado que afronta más arriba (*`Tolerances.rotateOffset`, de *`ROTATE_HANDLE_OFFSET_PX`), y el puro *resize, *rotate y
funciones de movimiento. La máquina añade *`drawing-obb` y *`rotating`, y *`resizing` toma una caja o un
*rotated caja; un arrastrar preestrenos los valores crudos y la emisión comete *`canonicalObb`, así que los controles
de documento sólo cajas canónicas. El cable *parser  no *canonicalize, así que una ronda de caja almacenada-byte
de viajes para byte.

## El editor de escáner es un *sibling, no un ensanchando

Un punto-las #sello de escáner de nube son *cuboids y *polylines en el marco su fuente declara, y  están editados
por un segundo motor bajo *`src/core/pointcloud/edit/` más que por pulsar 3D a través del
motor de imagen. *`Geometry`, *`Annotation` y la estancia de máquina de interacción de imagen 2D, así que cada
despacho encima les se queda exhaustivo sin un 3D brazo; las 3#D variantes nunca introducen
*`AnnotationDocument`.

Un *raster *`mask` anotación (*`{type: "mask", size: [height, width], counts}`, COCO comprimió *RLE)
nunca introduce la escena tampoco: él *parses como *`StoredGeometry`, *`documentFromWire` hojas él fuera,
y *`parseGeometry` residuos él explícitamente.  Está editado, como las #sello del escáner, en un *sibling
documento; ve [*Raster *masks](#raster-masks). Un anfitrión aquello no carga aquel documento lo lleva
pasado sin cambios.

Un *`keypoints` anotación (*`{type: "keypoints", points, visibility?}`, puntos de píxel en orden) nunca
introduce la escena tampoco: *`parseGeometry` residuos él explícitamente y *`documentFromWire` hojas él fuera.
*`parseLabelClass` Lee la clase  *keypoint *spec (*`LabelClass.keypoints`, *`null` cuándo *unset), y una
pose está editada en un *sibling documento, como una máscara; ve [*Poses](#poses). Un anfitrión aquello no carga
aquel documento lo lleva pasado sin cambios.

| Escáner | de motor | de Imagen de pieza editor |
| --- | --- | --- |
| Documentar | *`AnnotationDocument` (*`documentFromWire`) | *`ScanDocument` (*`scanDocumentFromWire`), *`cuboid_3d` y *`polyline_3d` |
| Historia, preestreno, selección | *`CommandLog`, *`AnnotatorStore`, *`Selection` | las mismas clases, genéricos sobre el documento |
| que Elige | *`geometry/hitTest` en píxeles de ventaja | *`pointcloud/ray` (pantalla a rayo, rayo *vs tierra y *cuboid) y *`edit/scene` (mangos, vértices, segmentos, #ente) |
| Máquina y efectúa | *`interaction/machine`, *`Effect` | *`edit/machine`, *`ScanEffect`, *`runScanEffects` |
| Salva | *`planSave` | *`planScanSave` |

Los dos salvan los planes son disjuntos encima uno escanea: *`planSave` lleva cada 3D #sello pasado, y
*`planScanSave` lleva pasado todo aquello no es un *cuboid o un 3D *polyline, así que una página puede enviar ambos a través del
 mismo trabajo-*scoped llamadas. El plan de escáner envuelve un *yaw a *`[-π, π]`, porque el *kernel
rechaza uno exterior más que envolverlo, y envía el almacenado *provenance, así que una importación
editada se queda *`import`.

En un escáner, *`yaw` los turnos sobre el marco declarado es arriba de axiales. *`pointcloud/cuboid` Posee cada caja
*derivation en aquella convención: el arriba de axial (*`upAxis`), las hachas de la caja (*`cuboidAxes`), sus esquinas
(*`cuboidCorners3D`, el cual el dibujado etiqueta y el *overlay  huella tanto leído), una caja dibujada
que está en su base (*`standingCuboid`) y el *yaw de un encabezando (*`yawOfHeading`). Un editar
por tanto escribe atrás exactamente lo que el espectador leído y ninguna coordenada es *re-expresado en otro
marco.

Un *`PointSample` controles sus #puesto relativas a su *`origin`; cada *`PointBounds` es en el marco del
 escáner. *`boundsOf` Y *`framingBounds` tanto tomar el origen, así que una caja medida de una
muestra georreferenciada no puede apuntar el cámara en el cero del marco. Una fuente que declara ningún
marco está dibujado en un *default marco mientras el *kernel residuos cada 3D escribe encima lo, tan
*`scanEditability` los informes que editan fuera allí, con la razón.

En un anfitrión, *`PointCloudCanvas` toma *`editing`: primario pulsa entonces ir a *`onScanPointer` con
el cámara y el *CSS-píxel *viewport  estuvieron hechos a través de (*`scanPointerRole` decide qué
botón edita, órbitas o cacerolas), y *`onCameraChange` informes cada movimiento de cámara. *`useScanEditor`
Turnos aquellos casos a través de la máquina contra la tienda, y *`scanHandleLayout` sitios los mangos de la
caja seleccionada con el mismo *`screenOf` las medidas de prueba del golpe en contra. Seleccionado y
cajas de borrador pasan por las una líneas de la tela *buffer, *flagged con un *`emphasis` aquello les dibuja
en *`highlightColor`. En *`ui-core`, *`useScanWorkspace` controles la tienda de escáner junto a la tienda
de imagen en la página de anotación, y *`mergePlans` une los dos salvan planes a uno estado sucio.

A diferencia de la máquina de imagen, la máquina de escáner toma *`undo` y *`redo` como casos, así que cada superficie
envía uno *`useScanEditor.undo` / *`redo`: unos pasos de borrador atrás en el estatales y deja la historia
sólo, un arrastrar *emits *`discard` antes del *`undo` o *`redo` efecto, y en descansar el efecto sólo
logra la tienda. Cada cual arrastra estatal también mantiene *`committed`, la geometría de la #sello cuándo  empezó,
y fines con un *`discard` una vez el documento comprometido ya no aguanta una geometría igual (comparado por
valor, así que un cambio a otra #sello o un *re-la copia almacenada deja el arrastrar solo), así que un anfitrión
que paseos la historia detrás de la máquina nunca tiene un arrastrar reconstruido de un *stale origen.

El superior-abajo la vista es un segundo *`PointCloudCanvas` con *`pinned`: su cámara es *`topDownCamera`,
directamente abajo el arriba de axial y ***orthographic** (*`OrbitCamera.projection`), porque un cámara
de perspectiva que sorteos cercanos una caja  superior visiblemente más grande que su huella. *`ndcRay`, *`screenOf`,
*`metresPerPixel` y *`viewProjection` cada cual toma el *orthographic caso, así que la máquina, la prueba
de golpe y *`scanHandleLayout` es sin cambios. El *orthographic plano cercano y la acción de inicio del
 rayo de elegir *`ORTHOGRAPHIC_STANDOFF`, así que qué está dibujado por encima del ojo es exactamente qué puede ser elegido.  Sigue el objetivo del cámara de perspectiva a través de
*`followTarget` y gira su órbita arrastra a una cacerola (*`scanPointerRole(…, pinned)`). Ambas vistas alimentan
el *`useScanEditor`; cada *`ScanView` nombres su *`kind`, el cual logra la máquina como
*`Scene3D.view`. Un *`top-down` ofertas de vista sólo las cuatro caras de lado (*`handleFaces`) y nunca lee
una cota, así que un sorteo puede tomar su huella allí y su cota en la vista de perspectiva.

*Polylines Uso la misma máquina, tienda y salvar plan. La máquina añade un *`drawing-polyline`
estado (los vértices colocados tan lejos y el cursor, *previewed a través de *`draftPolyline`) y un
*`moving-vertex` estado; el vértice edita es el puro *`pointcloud/polyline` funciones
(*`movePolylineVertex`, *`insertPolylineVertex`, *`removePolylineVertex`, *`isDrawablePolyline`).
Un vértice colocado, insertado o arrastrado toma su cota del escáner a través de *`snapHeight`
(*`pointcloud/snap`): el punto más cercano el puntero encima pantalla dentro de *`SNAP_TOLERANCE_PX`, el
más cercano el ojo entre aquellos dentro *`SNAP_NEAR_EQUAL_PX` del más cercano, y el vértice es entonces el
rayo de puntero  *`rayGroundHit` en aquella cota, así que  se queda bajo el puntero. Sin señalar que
cercano  cae atrás a *`rayGroundHit` en la cota de tierra, o, para un arrastrar, en el
nivel propio del vértice. La máquina lee los puntos a través del opcionales *`ScanContext.points`, el cual los conjuntos
anfitriones del cargados *`PointSample`. Unos proyectos de consulta sólo los puntos de las celdas de una verja de nivel los
pases de rayo encima, ensanchados por la tolerancia en cada profundidad; la verja está construida una vez por muestra y arriba de
axial (índice y signo), en su origen-coordenadas relativas, y mantenidos en un *`WeakMap` *keyed por la
muestra. Sus celdas giraron el 2.º–98.º *percentile de las dos hachas de nivel, un punto allende aquella gama
mantenida en la celda de borde más cercana, así que uno regreso perdido  no *coarsen cada celda; un punto con una
coordenadanofinita queda fuera. *`commit` (Introduce, o un doble-clic los
mapas de adaptador a él) añade la línea sólo cuándo  tiene dos vértices no todo iguales, el *kernel
regla, y *otherwise mantiene reclutar. *`hitTest3D` Prueba los mangos de la #sello seleccionada primero - un
*polyline  vértices o un *cuboid  caras y *yaw red - entonces cualquier *polyline  segmentos, entonces *cuboid
#ente. Una prensa en un segmento del seleccionado *polyline inserta un vértice y lo arrastra tan uno
manda; *alt en un vértice lo saca, rechazó abajo dos; *alt *anywhere más  nada; un traslado
o arrastrar que *`isDrawablePolyline` rehusa está rechazado, así que el documento nunca aguanta una línea el *kernel
rechazaría; *`delete-selected` saca #sello enteras. Un *polyline está creado con *`visibility`
omitido, el cual el *kernel lee tan desconocido; unas estancias de visibilidad declaradas alinearon con los puntos,
un vértice insertado que toma *`UNLABELED`. *`scanVertexLayout` Sitios los mangos de vértice con el mismo *`screenOf` como la prueba de golpe.

La raíz de envase exporta todo un *`pointcloud` exportaciones de módulo, así que una familia es totalidad pública
o en absoluto (*`zoom` con *`zoomAt`, *`orthographic` con *`perspective`, *`lookAt` y *`multiply`,
cada *`POINT_BUFFER_*` y *`POINT_FLAG_*` constante). Dos excepciones se quedan internas: la aritméticadetres
vectores de *`pointcloud/vector`, y el chasquear verja detrás de *`snapHeight` (*`surfaceGrid`).

## El contrato de capacidad del editor

Qué este editor puede hacer con una geometría es una mesa , *`GEOMETRY_CAPABILITIES` en
[*`core/capabilities/geometry.ts`](../../../../frontend/annotator/src/core/capabilities/geometry.ts),
no un *`switch` por superficie. *`capabilitiesForClass` Resuelve él para la clase unos controles de usuario, de aquella
clase es declaró *`geometries` sólo: **qué modelo está conectado no es una entrada *anywhere**, porque
lo que un editor puede el autor es una hacienda  del editor. Sus pruebas ligan la mesa a la lista de la escena de
dibujado escribe y a las herramientas de dibujo, así que una herramienta no puede existir sin una fila, o una fila alega una herramienta que
no existe.

```mermaid
flowchart TB
    Class["schema class\ngeometries · keypoints spec"]
    Resolve["capabilitiesForClass"]
    Table["GEOMETRY_CAPABILITIES\none row per GeometryType"]
    Tool["drawing tool\nbbox · obb · polygon · polyline"]
    Tag["tag panel\nclassification_tag"]
    Layer["mask and pose layers\nmask · keypoints"]
    Carried["carried, untouched\n3D"]

    Class --> Resolve
    Table --> Resolve
    Resolve -->|"create: tool"| Tool
    Resolve -->|"create: tag"| Tag
    Resolve -->|"residence: layer"| Layer
    Resolve -->|"residence: carried"| Carried
```

El resultado también nombra *`authorable` (qué puede ser creado aquí) y *`carriedOnly` (declarado pero no
*creatable aquí, así que  sobrevive un salvar y nunca es hecho). *`ANNOTATION_TASKS` Mapas una tarea unos nombres
de persona (detección, segmentación de caso, pose, camino...) A las geometrías  admite.  Es aconsejable:
la tarea está mantenida aparte de la forma y del gesto, y el *kernel estancias la potestad.

### Dónde unas vidas de geometría

```mermaid
flowchart LR
    Wire["stored annotations\nfrom the host"]
    Part["partitionStored"]
    Scene["AnnotationDocument\nscene: edited, undoable"]
    Over["overlay\nread-only, drawn over the scene"]
    Ledger["carried ledger\nheld by the host"]
    Save["save\nmergeCarried · deletedIds"]

    Wire --> Part
    Part -->|"drawn"| Scene
    Part -->|"carried"| Ledger
    Ledger -.->|"same objects"| Over
    Scene --> Save
    Ledger --> Save
```

Los controles de escena sólo lo que *`DRAWN_GEOMETRY_TYPES` listas. Todo más es *parsed, así que un *malformed
uno es todavía rechazado, y entonces mantenido junto al documento por el anfitrión. *`partitionStored` Marcas la
ruptura, *`mergeCarried` reconstruye la lista llena para un salvar con cada anotación llevada como el mismo
objeto  llegó tan, y *`deletedIds` es el *diff un salvar uso de mosto: una anotación llevada nunca es en el
documento, así que un *diff contra el documento sólo lo leería tan eliminado.

### Una interacción, de caso a historia

```mermaid
flowchart LR
    Event["input event"]
    Machine["interaction machine\npure transition"]
    Effect["effect"]
    Command["store command\ndocumentCommand"]
    Log["CommandLog\nbounded: maxEntries · maxCost"]

    Event --> Machine
    Machine --> Effect
    Effect --> Command
    Command --> Log
```

*`CommandLog` Mantiene ningún tapón por *default. Dado *`maxEntries` y/o *`maxCost` (la suma de *`Command.cost`,
bytes) él *evicts las entradas más viejas una vez cualquiera está superado, así que su *`before` los documentos pueden ser
recogidos. Deshace entonces parones en la entrada retenida más vieja, la entrada sólo grabada nunca es *evicted, y
una orden nueva todavía cae el rehacer cola. *`AnnotatorStore` Pases la opción a través de.

Una geometría aquello quiere ser *authored implementa *`GeometryAuthoring` en
[*`core/capabilities/authoring.ts`](../../../../frontend/annotator/src/core/capabilities/authoring.ts):
*`bounds`, *`cost` (qué alimenta *`maxCost`) y opcionalmente *`hit` y *`translate`, en píxeles nativos sin
*scaling o redondeando. *Keypoints Implementarlo *concretely (*`nearestKeypoint`, *`moveKeypoint`,
*`keypointsMatchSpec`), y una máscara sólo *`bounds` y *`cost`.

#### La prensa de una herramienta de dibujo en una anotación lo elige

Uno gobierna, *`pickOnPress` en
[*`core/interaction/pick.ts`](../../../../frontend/annotator/src/core/interaction/pick.ts), leído en dos
sitios. La máquina lee él para la caja, *rotated-cajas, polígono y herramientas de ruta: una prensa de caja en una anotación
visible introduce *`drawing-bbox`/*`drawing-obb` con *`pressedOn` conjunto y mantiene la selección hasta la
banda es una caja dibujada. Viaje de *`tolerances.click` (píxeles de ventaja, así que zum-estable) *latches *`dragged`; una
emisión que nunca viajó que lejos *emits *`select` plus *`enter-select`, y un *undrawn arrastrar fines con
tampoco. Un polígono o prensa de ruta elige inmediatamente;
pulsa dentro de una forma empezada nunca elige. El adaptador lee él a través de *`smartPick` para el lo pulsa
rutas fuera de la máquina — un fresco sugiere sesión, el inicio de un trazo de pincel, la
primera junta de una pose nueva — contra el documento de escena visible sólo, tan las máscaras y las poses mantienen su *authoring-primer
comportamiento. *`enter-select` Es tienda-neutro: *`runEffects` lo ignora, y la tela lo contesta después de que el
*`select` ha aterrizado por llamar el anfitrión  *`onEnterSelect` (*default *`onActivateClass(null)`), así que el
cambio de modo añade ningún deshacer entrada. El *override es *`modifiers.shift` o *`InteractionContext.drawOver`,
el anfitrión  persistente *toggle para un puntero sin teclado; tipo de puntero no es una entrada. Una captura
de puntero perdida *mid-arrastrar es un *`pointer-cancel`, el cual acaba la prensa sin selección y ninguna forma.

### La precisión edita

Cajas, *rotated las cajas y los polígonos tienen la precisión edita junto al puntero. La geometría pura es en
[*`core/geometry/precision.ts`](../../../../frontend/annotator/src/core/geometry/precision.ts) y
[*`core/geometry/topology.ts`](../../../../frontend/annotator/src/core/geometry/topology.ts). Las
órdenes son en
[*`core/interaction/precisionCommands.ts`](../../../../frontend/annotator/src/core/interaction/precisionCommands.ts).
 Siguen el camino manda' patrón: cada constructor regresa una orden, el cual es uno  deshace paso,
o *`null`. Un *`…Refusal` *sibling regresos la razón como *`PrecisionRefusal` código. Un editar cambios
la geometría sólo, así que clase, atributos, *provenance, *`model_ref` y estancia de confianza como  eran.

*`PRECISION_EDITS` En *`core/capabilities/geometry.ts` lista cuál edita cada ofertas de geometría, y
*`selectionTransforms` lo lee para decir un anfitrión qué para habilitar:

- **Escribió valores** para una caja y un *rotated caja. Los valores están rechazados, no *clamped, cuándo  son
  no-finitos, bajo el 3 *px mínimo o fuera del marco (para un *rotated caja, exterior significa su
  centro). Un *rotated la caja está almacenada en forma canónica y se queda un *rotated caja.
- ***Nudge** De una selección entera por *`(dx, dy)`. Cada movimientos de forma por el mismo delta, y el delta
  está reducido de modo que cada estancias de forma en el marco. Una prensa encima una forma de un *multi-la selección
  arrastra la selección entera en la misma manera, escenificado con *`stage-many` y cometido como uno da un paso.
  Una selección que controles una etiqueta arrastra sólo la forma pulsada.
- **Alinear y distribuir** de dos o más *translatable formas (distribuye necesidades tres). Cada
  forma coge su delta propio  del alcance de la selección, así que el resultado es una orden  y uno
  deshace paso. Un *rotated cuentas de caja por sus esquinas. A diferencia de un *nudge, un delta que dejaría una forma
  fuera del marco está rechazada (*`out-of-frame`), porque un delta no puede ser compartido.
- **Rotación dada un paso** de *rotated cajas. Cada cual un turnos sobre su centro propio y tierras en un
  múltiplo del paso (1°, 15° o 90°).  Está ofrecido sólo cuándo cada forma seleccionada es un *rotated
  caja.
- **Vértices de polígono**: insertar un vértice en un borde *midpoint, eliminar un vértice (rechazado en tres),
  *nudge un vértice, y chasquear un vértice al vértice o el borde de otra forma. Cuándo el contexto
  *`snapping` la bandera es encima, un vértice de polígono arrastrado chasquea en la misma manera.
- **Simplificar**: un Douglas-*Peucker preestreno con cuentas de vértice antes de que y después de que. Está rechazado cuándo el resultado
   tendría menos que tres vértices o se cruzaría.
- **Partido** a lo largo de un acorde entre dos vérticesnoadyacentes, los cuales se tienen que quedar dentro del polígono.
  La mitad nueva coge un nuevo *id y copia cada otro campo.
- **Fusionar** de dos polígonos de la misma clase que cumple a lo largo de uno carrera continua de compartió
  bordes. El resultado mantiene los campos del primer polígono. *Overlapping, disjunto y pares
  queencierranagujero está rechazado, porque el cable de polígono lleva tampoco agujeros ni partes múltiples. Un
  *overlap la unión no es intentada.

La #panel nunca edita el documento él. Un control llama un constructor, pasa la orden a
*`store.execute`, y asoma la frase del código de negativa cuándo el constructor contesta *`null`:

```mermaid
flowchart LR
    Panel["PrecisionTools panel / arrow keys"] -->|"selection + values"| Builders["precisionCommands\nbuilder or Refusal"]
    Builders -->|"Command"| Store["store.execute\none history step"]
    Builders -->|"PrecisionRefusal"| Message["precisionMessages\nsentence under the control"]
    Store --> Document["document revision"]
    Document --> Autosave["autosave\ndebounced, or first on frame change"]
    Store -.->|"undo / redo"| Document
```

### Reseña y salvar

```mermaid
sequenceDiagram
    participant Host
    participant Core as core
    participant API as REST
    participant Kernel as Python kernel

    Host->>Core: documentFromWire, partitionStored
    Core-->>Host: document + carried ledger
    Host->>Core: edits, undo, redo
    Host->>Core: diff, mergeCarried, deletedIds
    Host->>Core: planMaskSave, planPoseSave
    Host->>API: create, update, delete (one frame save plan)
    API->>Kernel: validate and store
    Kernel-->>API: accept or refuse
    Host->>API: POST proposals/accept (chosen proposals)
    API->>Kernel: validate and store as a person's acceptance
    Kernel-->>API: stored rows
    API-->>Host: written rows
    Host->>Core: adopt rows, one add command (one undo entry)
```

### Reseña de propuesta automática

*`core/interaction/proposalReview.ts` Es un *headless sesión sobre las propuestas un pide regresos.
 Es *DOM-libre, importa ningún Reaccionar, está exportado de la raíz de envase y pasa las mismas tres
puertas como el resto de *`core/`. El *ui-gancho de núcleo *`useProposalReview` lo conduce, y la tela sólo
recibe *`proposals` y *`onToggleProposal`; el pintor y la prueba de golpe son adaptadores.

```mermaid
stateDiagram-v2
    [*] --> idle
    idle --> asking: ask(serial, key)
    asking --> shown: answer with proposals
    asking --> none: answer empty
    asking --> refused: refusal
    asking --> idle: key changes, aborted
    shown --> idle: discard, key changes
    shown --> asking: propose again
    none --> asking: propose again
    refused --> asking: propose again
    shown --> shown: some accepted, or an acceptance refused (candidates kept)
    shown --> idle: the last ones accepted
    shown --> none: the last one rejected
```

Cada cual pide lleva un serial y un tono de contexto (trabajo, ventaja, clavado *schema versión, conexión y
revisión de modelo, tarea, segundo-modelo de fase y revisión: un *segmenter, o un modelo de pose debajo tarea
*`pose`). Un cambio clave aclara la sesión y aborta la
petición a través de un *`AbortController`; una respuesta para un serial más viejo u otro tono está caído, así que
una respuesta tardía no puede aterrizar en otro marco. Selección, rechazo y la clase, tarea y
filtros de confianza son estado de sesión , y los dos aceptan los alcances están derivados de él: la
selección visible, o todo el espectáculo de filtros. *Acepta y editar* es el anfitrión es: la selección,
entonces acabando la reseña. Rehusó las propuestas dejan la sesión y nunca es envió.

La sesión No aguanta ninguna geometría editando: un candidato es el servidor   propuesta, sin cambios, hasta que
aceptó. La aceptación es salvar-primer, entonces uno llama aquello lleva el mantuvo propuestas; el almacenó
las filas están adoptadas como solos deshace paso en la historia de formas, y máscaras y posa cada cual tan uno
da un paso en su propio. Los tonos provienen *`PROPOSAL_REVIEW_BINDINGS` en *`core/input/bindings.ts`, el
registro la capa de atajo lee.

### Quién es autoritario

```mermaid
flowchart LR
    subgraph Frontend["frontend core: advisory"]
        Table2["capability table"]
        Tasks["task table"]
        Match["keypointsMatchSpec"]
    end

    subgraph Kernel2["Python kernel: authoritative"]
        Schema["schema and class geometries"]
        Rules["annotation validation"]
    end

    Frontend -->|"guards the UI"| Host2["a host"]
    Host2 -->|"requests"| Kernel2
    Kernel2 -->|"refusals"| Host2
```

El núcleo nunca decide qué es legal;  decide lo que las ofertas de editor. Un guardia aquí es allí para
evitar un *pointless viaje de ronda, y el *kernel rechaza qué  tiene que a toda costa.

### Qué cada geometría puede hacer hoy

| La geometría | Crea | la exposición | Selecciona | Edita | la reseña | Persiste | Exportación |
| --- | --- | --- | --- | --- | --- | --- | --- |
| *`bbox` | escena | de herramienta | sí | llena | sí | *authored | por tarea y formato |
| *`obb` | escena | de herramienta | sí | llena | sí | *authored | por tarea y formato |
| *`polygon` | escena | de herramienta | sí | llena | sí | *authored | por tarea y formato |
| *`polyline` (camino) | escena | de herramienta | sí | llena | sí | *authored | por tarea y formato |
| *`classification_tag` | escena | de etiqueta | sí | llena | sí | *authored | por tarea y formato |
| *`mask` (*raster) | capa | de pincel | sí | *repaint | sí | *authored | por tarea y formato |
| *`keypoints` / capa | de herramienta | de junta de esqueleto | sí | junta por juntar | sí | *authored | por tarea y formato |
| *`polyline_3d`, *`cuboid_3d` | ninguno | ningún (un anfitrión les puede proyectar leído-único) | ningún | ninguno (el editor de escáner les edita) | ningún | viaje de ronda | por tarea y formato |

La exportación es un *kernel y preocupación de formato; qué formatos toman qué tarea es en
[*`support-matrix.md`](../../support-matrix.md).

Una máscara está pintada y borrado, no *reshaped:  hay ningún fusionar, ruptura o polígono-control de región en
el editor. Una pose es junta colocada y corregida  por junta, nunca *reshaped globalmente. La mesa
declara lo que una persona puede hacer en el editor hoy.

### *Raster Máscaras

El *headless vidas medias en *`core/mask/`, y cada obras de paso en los píxeles nativos de la ventaja.

```mermaid
flowchart LR
    Wire["stored masks"]
    Doc["MaskDocument\nAnnotatorStore of its own"]
    Stroke["MaskStroke\nprivate raster copy"]
    Cmd["one command\nreplaces whole annotations"]
    Log["CommandLog\nmaxCost = counts characters"]
    Overlay["maskOverlay\nRGBA bytes to blit"]

    Wire -->|"maskDocumentFromWire"| Doc
    Doc -->|"beginMaskStroke"| Stroke
    Stroke -->|"commit"| Cmd
    Cmd --> Log
    Stroke -.->|"raster, dirty extent"| Overlay
```

- ***Codec.** *`rle.ts` Descodifica y codifica byte de cuentas para byte como *`kernel/domain/rle.py` hace.
  La salida es canónica, máscaras tan iguales tienen cuentas iguales, y el *kernel  los límites aplican. Cada negativa
  es un *`MaskEncodingError`. *`tests/fixtures/wire_rle.json`, escrito por
  *`scripts/export_wire_fixtures.py`, aguanta el dos *encoders a cada cual otro.
- **Documento.** *`MaskDocument` Controles las máscaras de la imagen en orden de sorteo, el último arriba. Sus
  anotaciones y la escena es es disjunto por tipo de geometría, así que unos planes anfitriones su salva por separado,
  como  hace para escáners. *`partitionMasks` Rupturas un llevados *ledger. Para un salvar, las
  máscaras actuales del documento más qué es todavía llevado va *wherever *`mergeCarried` y *`deletedIds` tomar una lista llevada.
- **Trazos.** *`beginMaskStroke` Descodifica uno enmascara a un privado *raster. *`extend` Porras un pincel
  de ronda (diámetro en píxeles de imagen, *clamped a 1 a 1024) a lo largo de cada segmento de puntero, sin vacíos,
  *clipped en los bordes de imagen. Puntosnofinitos cambian nada. *`commit` *re-Codifica y regresa una
  orden cuyo *snapshots es series de cuentas y cuyo *`cost` es los caracteres de cuentas  añade,
  así que un *`maxCost` *bounds *raster historia. El anfitrión del editor mantiene 32 *Mi caracteres por marco, el cual unos
  controles de serie del Javascript en 64 *MiB. *`maskRegionCommand` Añade o resta un polígono u otra máscara
  en una manda.
- **Propiedad.** *`instance` Las máscaras pueden *overlap, y unos cambios de trazo sólo su máscara propia. Bajo
  *`semantic` propiedad, un píxel añadió a una máscara está tomada de cada otra máscara en la imagen en
  la misma orden, así que uno deshace restaura todo de ellos. Un borrar sólo aclara. *`panoptic` Está rechazado
  (*`panoptic-unsupported`) hasta que cosa y propiedad de material está decidido.
- **Negativas.** *`maskEditability(class, mode, asset, geometry?)` Respuestas una razón y un mensaje para
  el *UI: *`class-has-no-mask`, *`panoptic-unsupported`, *`not-an-image`, *`size-mismatch` (una máscara
  de existir cuya medida no es la imagen es), *`unreadable-mask`, o *`required-attribute` (creando una máscara
  cuya clase requiere un atributo sin *default, el cual el pincel puede no puesto; una máscara almacenada de
  aquella clase se queda *paintable). Un comete puede también residuos con
  *`too-complex`, cuándo las cuentas pasarían el *kernel  límite de #periodo, o *`unknown-annotation`.
- **Máscaras vacías.** Borrando cada píxel mantiene la anotación con una máscara vacía (*`isMaskEmpty`).  Es
Nunca eliminado implícitamente; eliminando  es un explícito *`removeMaskAnnotationsCommand`.
- **Eligiendo.** *`topmostMaskAt` Es píxel-cuidadoso y *topmost en orden de sorteo.  Prueba el *foreground
  alcance primero, entonces binario-búsquedas las carreras, sin descodificar un *raster. *`MaskCache` Mantiene aquellos
  índices y descodificó *rasters, acotado y *keyed por medida y cuentas. La escena de vector
  *`topmostAnnotationAt` es sin cambios, así que un anfitrión lo pide primero y las máscaras debajo segundo.
- **Exposición.** *`maskOverlay` Escribe una máscara como recto-alfa *RGBA bytes en un color de clase y opacidad,
  opcionalmente sólo dentro de un alcance sucio, para el adaptador a *blit.
- **Pincel.** *`beginMaskBrush` Es la prensa:  elige la máscara unas pinturas de trazo (*`maskBrushTarget`:
  la máscara seleccionada cuándo su clase es la clase  a mano, *otherwise un nuevo uno para añadir y el *topmost
  máscara bajo la prensa para borrar, nunca una máscara en *`hiddenIds`) y, para una máscara nueva, pliega su
  creación a la
  una orden del trazo, así que un solo deshace toma atrás ambos. *`stepBrushDiameter` Es los tonos de #grupo' paso.

La mesa de capacidad da *`mask` su residencia propia, *`layer`:  es *authored y aguantado como una forma
de escena, pero la escena de vector nunca lo ve. La máquina se queda *idle bajo la herramienta de máscara, y el
adaptador  *`MaskLayer` toma la prensa en cambio. Él *composites uno *cached tela por máscara bajo la
escena de vector, *repaints el alcance sucio del trazo sólo, e informa el gesto así que unos controles anfitriones su
*autosave hasta el trazo comete. Un empañar, una cacerola, *`pointercancel` o poniendo el pincel abajo comete
el trazo; un segundo dedo, *`Escape` o *unmounting lo anula; un cometer de quién documento cambió
debajo está rechazado, así que un cambio de marco *mid-acariciar *discards el trazo.

El anfitrión (*`ui-core`) mantiene el documento de máscara en la sesión de marco junto a la escena es, con su propio
*`CommandLog`, y *`planMaskSave` pliegues él al marco es uno salva plan. Un modelo corregido o
la máscara importada mantiene su *provenance: el salvar envía el almacenado *provenance sin cambios, nunca *`human`.

### Poses

El *headless vidas medias en *`core/pose/`, en los píxeles nativos de la ventaja. Una pose es un *`keypoints`
anotación cuyos puntos son las juntas  en el orden la clase  *`KeypointSpec` les nombra, así que una
junta está dirigida por su #hueco y ningún editar añade, gotas o *reorders uno.

```mermaid
flowchart LR
    Class["arm a keypoints class\nposeEditability"]
    Place["press: placeJointCommand\nnext unplaced slot, schema order"]
    Edit["drag · nudge · visibility\nskip, finish, new person"]
    Doc["PoseDocument\nAnnotatorStore of its own"]
    Log["CommandLog\none step per edit"]
    Plan["planPoseSave\ncreated · updated · deleted"]
    Review["proposal review\nkeep or discard unticked"]

    Class -->|"editable"| Place
    Place --> Doc
    Edit --> Doc
    Doc --> Log
    Doc --> Plan
    Review -->|"discard: one command"| Doc
```

- **Documento.** *`PoseDocument` Controles las poses de la imagen en orden de sorteo, el último arriba, disjunto
  de la escena es y el documento de máscara es por tipo de geometría. *`partitionPoses` Rupturas un llevados
  *ledger, y *`poseDocumentFromWire` *parses un *payload.
- **Colocando.** *`newPoseCommand` Inicios una persona con cada junta *unlabeled, almacenado en *`[0, 0]` como
  COCO lo escribe. *`placeJointCommand` Sitios la junta a mano y los movimientos anfitriones encima al próximos
  *unlabeled #hueco (*`nextUnplacedJoint`). *Skipping Hojas una junta *unlabeled; *`stepJoint` selecciona la
  #hueco anterior o próxima. *`moveJointCommand`, *`nudgeJointCommand` (un píxel, diez con Turno) y
  *`setJointVisibilityCommand` corregir una junta colocada, y *`topmostJointAt` elige uno bajo un
  puntero. Los puntos son *clamped al marco y nunca redondeó.
- **Visibilidad y confianza.** Una junta es visible (2), *occluded (1) o *unlabeled (0). La confianza de
  un modelo pertenece a la anotación entera, nunca es leído o escrito por una junta edita, y está
  asomado leído-único.
- **Negativas.** *`poseEditability(class, asset, geometry?)` Respuestas una razón y un mensaje:
  *`class-has-no-keypoints`, *`class-has-no-skeleton` (la clase declara no nombrada *keypoints, tan
   hay ningún orden de junta para colocar), *`not-an-image`, *`required-attribute` (creando una pose cuya
  clase requiere un atributo sin *default, el cual la herramienta puede no puesta) o *`slot-count-mismatch`.
  Una pose almacenada cuya cuenta de punto no es el *spec es está cerrado:  está asomado con una cerradura y mantuvo
  exactamente tan almacenado, porque corrigiéndolo  significaría adivinar qué punto es qué junta .
- **Exposición.** El adaptador  *`PoseLayer` sorteos el documento por encima de la escena con *`KeypointLayer`
  marcas, bordes más pesados para la persona seleccionada y una red más ancha y nombre para la junta seleccionada.
  No toma ningún puntero: el *pane golpe-pruebas en núcleo, y un arrastrar los espectáculos viven de la tienda.
- **Tonos.** *`POSE_BINDINGS` Y *`POSE_NUDGE_BINDINGS` es anfitrión *overrides, pasado mientras el *keypoints
  la herramienta es a mano o una pose está seleccionada, en los plazos de *`MASK_BINDINGS`; la mesa clave es en
  [*annotations](../../annotations.md#keys-are-bound-in-one-place-and-the-table-is-data).

El anfitrión (*`ui-core`) mantiene el documento de pose en la sesión de marco junto a la escena es y el
documento de máscara, con su propio *`CommandLog`, y *`planPoseSave` pliegues él al marco es uno salva
plan. Un modelo corregido o la pose importada mantiene su almacenado *provenance y confianza: el salvar nunca
envía *`human` para él. Una reseña de propuesta mantiene el *ticked poses y *discards el resto como uno manda.

### Siguiendo en el editor

Las herramientas de secuencia bajo la #panel de Pistas viven en *`ui-core` (*`TrackSequenceTools`), no en este
envase: una pista es un concepto de secuencia  el motor nunca ve. El cosa que logra el motor
es *`TRACK_BINDINGS`, seis acordesdeacción anfitriona unos pases anfitriones mientras el marco sienta en una secuencia.

```mermaid
flowchart LR
    Occ["GET /sources/{id}/occurrences"] --> Timeline["TrackTimeline\none cell per occurrence"]
    Timeline --> Panel["TrackRunPanel\nrange · detector · link settings"]
    Panel -->|"POST /jobs/{id}/track-proposals"| Bg["background job\npoll · cancel"]
    Bg -->|succeeded| Read["GET …/track-proposals/{run}"]
    Read --> Review["TrackProposalReview\nghosts on the timeline, nothing stored"]
    Review -->|reject / discard| Gone["dropped, no request"]
    Review -->|"POST …/track-proposals/accept\nkept tracks + origin"| TS["TrackService\nall-or-none write"]
    TS -->|reread frames, tracks, progress| Timeline
    Repair["TrackRepair\nsplit · merge · reset"] -->|"…/split · …/merge · DELETE observation"| TS
```

La carrera, el *reviewer  las elecciones y la gama viven en uno *`TrackRunSession` por encima del marco, así que
dando un paso les mantiene. Una vez la carrera ha tenido éxito, un cambio de trabajo, *schema, revisión de detector o
gama, o un *`PROPOSAL_STALE` / *`PROPOSAL_MISMATCH` negativa, cae las propuestas con la razón y
pide nada otra vez; otra secuencia encima la pantalla sólo les esconde. El *timeline y modelo corrido (*`trackTimelineModel.ts`, *`trackRunModel.ts`) es puro y
unidad-probó; el comportamiento en un navegador es *`frontend/app/e2e/trackTimeline.spec.ts`.

## Aceptación del 2D editor

Qué el 2D editor apoyos hoy, y la evidencia detrás de cada fila. Las pruebas nombraron es los que
 fallan cuándo las pausas de comportamiento; las rutas son bajo *`frontend/`.

| *Workflow | Manual *authoring | Asistió Evidencia | de propuestas |
| --- | --- | --- | --- |
| sorteo | de Cajas, movimiento, *resize, *nudge | sí | *`app/e2e/bbox.spec.ts` |
| sorteo de | caja Orientada, *rotate, el ángulo canónico encima salva | sí | *`app/e2e/obb.spec.ts` |
| sorteo | de Polígono, el vértice edita, ruptura, fusiona | sí | *`app/e2e/polygon.spec.ts`, *`app/e2e/precision-editing.spec.ts` |
| *Polyline, el camino | extiende, corte, une, liso, por-visibilidad de vértice | sí | *`app/e2e/lane-editing.spec.ts` |
| *Raster pincel | de máscara, borra, píxel-viaje de ronda exacta | sí | *`app/e2e/mask.spec.ts` |
| sitio | de Pose, correcto y juntas de escondrijo | sí, detrás de un detector | *`app/e2e/pose.spec.ts` |
| etiquetas de | marco de etiqueta de Clasificación, por-reseña de etiqueta | sí | *`app/e2e/tags.spec.ts`, *`ui-core/src/annotator/reviewNavigation.test.tsx` |
| 2D pista | observa, *unobserve, vacíos, ruptura, fusiona, reinicialización de ahí, asociación | de detección de las propuestas | *`app/e2e/trackTimeline.spec.ts`, *`ui-core/src/annotator/trackRepair.test.tsx` |

Asistió las propuestas son una capa separada  de manuales *authoring: un candidato está dibujado y escrito
en ninguna parte hasta que  está aceptado, entonces  es una #sello revisada  que lleva su modelo y *composite
fases. *`ui-core/src/annotator/proposalReviewFlow.test.tsx` Controles el contrato: selectivo aceptar
y rehusar, uno deshace paso por aceptación, un *stale o la respuesta anulada cayó, la geometría enviada y
almacenado en los píxeles propios de la ventaja, y ninguna propuesta corrida en un marco cuyas #sello están protegidas.
Aquello una tarea *puede* ser propuesta es una declaración sobre el editor; qué modelos están admitidos para hacer así que
está poseído por [el apoyo *matrix](../../support-matrix.md) y
[modelo *admission](../backend/model-admission.md), y no es repetido aquí.

Geometría mixta: *`app/cycle/annotation-conformance.spec.ts` salva, *reloads y exporta un marco con
una caja, un *rotated caja, un polígono, un *polyline y una etiqueta. Una máscara y una pose están llevadas en sus capas
propias y está cubierto junto por *`proposalReviewFlow.test.tsx` y *`posesPage.test.tsx`; ninguna
prueba de navegador sola salva todo de ellos encima uno enmarca.

### Evidencia que está automatizado, no la reseña de una persona

El *desktop y pastilla-resto de reclamaciones del ancho en *Playwright aserciones de diseño, desbordamiento y gestos
de tacto (*`app/e2e/touch.spec.ts`, *`lane-editing.spec.ts`, *`precision-editing.spec.ts`,
*`trackTimeline.spec.ts`, *`review-queue.spec.ts`). El único comprometido *annotator *screenshot
*baseline es *desktop, luz y oscuridad. La reseña visual de ninguna persona de una pastilla *viewport está grabado.
Máscara, caja, *OBB y el polígono no tiene ninguna pastilla-prueba concreta.

### No apoyado

- Un fusionar, ruptura o polígono-control de región en *`maskRegionCommand`.
- *Panoptic Propiedad, hasta que cosa y propiedad de material está decidido; un *panoptic la salida está rechazada.
- Reinicialización de pista de ahí tiene cobertura de unidad sólo, ninguna prueba de navegador.

## Cero *runtime dependencias

*`package.json` Tiene no *`dependencies` en absoluto. La raíz *entrypoint es *headless y nunca
importa *`react`; el Reaccionar el adaptador es el separado *`@visionset/annotator/react` *subpath, y
*`react` es un opcional *`peerDependency` necesitado sólo por aquel *subpath. *`ui-core` Y la aplicación
consume ambos. Una aplicación *embedding el motor hereda nada - cuál es también por qué el *styled vidas de #panel de la anotación en
*`ui-core` y no aquí: un sistema de diseño dentro de *`adapters/react` sería la primera
cosa un *embedder tuvo que luchar.

## Narrado

[*`docs/content/annotations.md`](../../annotations.md) Portadas el comportamiento - las herramientas,
la mesa de atajo, el techo encima zum.
