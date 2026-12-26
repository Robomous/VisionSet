# @*visionset/Navegador-inferencia

[*`frontend/browser-inference/`](../../../../frontend/browser-inference/) Modelo de carreras *graphs en
el navegador.  Posee un trabajador persistente, *ONNX *Runtime Web, y una capa de modelo que puede ejecutar una
visita-suministró *graph para cada modelo  tiene una definición para - *EfficientSAM-*Ti, *MobileSAM y
*EfficientViT-SAM-*L0, listado con el registro es otros modelos  en
[la inferencia *page](../../inference.md#browser-models-and-their-status). Ningún barco de pesos con el envase,  ofrece
no *UI, y no tiene ningún conocimiento que *VisionSet existe.

El envase depende en *ONNX *Runtime Web. Su raíz *entrypoint puede ser importado
independientemente del *VisionSet *workspace y cualquier *UI marco.

 Es *`private` y no publicado a *npm. Los fardos de aplicación él, y el fardo, con el *ONNX *Runtime
*WebAssembly limas y sus avisos, barcos en la rueda; su *API lleva ninguna promesa de compatibilidad
fuera de este repositorio.

## Qué no es

No implementa *`VisionSetBrowserInferenceRuntime`, el puerto opcional
[*`ui-core` *declares](ui-core.md) para un anfitrión que puede sugerir en este aparato. Aquella interfaz
pertenece a *`ui-core`, así que implementándolo aquí significaría este envase según el envase
que está supuesto para ser *inyectado con* *runtimes - la flecha de dependencia que señala atrás
a través del *seam  existe para servir. Un anfitrión que controles tanto adapta uno al otro, el cual es
qué [anfitrión *composition](../decisions/browser-inference-is-host-injected.md) es para.

El *OSS la aplicación compone que adaptador en su frontera anfitriona. **Un envase que existe es todavía no el
producto que ofrece un objetivo de navegador:** los suministros de aplicación verificaron *graph bytes de un modelo su catalogar listas (un veredicto de admisión de pendiente está asomado, no escondido) y adapta
el resultante *runtime a *`ui-core`; este envase tampoco descubre modelos ni decide cuál
unos *VisionSet confianzas. Otro anfitrión puede omitir inferencia de navegador o proporcionar una implementación
diferente del mismo puerto opcional.

## El núcleo y el adaptador son dos *entrypoints, para la misma razón como medios de comunicación

```mermaid
flowchart TB
    subgraph Core[". — core, framework- and browser-free"]
        Caps["capabilities\ncapabilitiesOf · executionProvidersFor"]
        Errors["InferenceRuntimeError\na closed code union"]
        Client["the pending-operation table\nids · cancellation · disposal"]
    end

    subgraph Adapter["./browser — a separate subpath export"]
        Create["createInferenceRuntime\nreadEnvironment · browserSupports"]
        Worker["worker.js\nthe only file that imports ONNX Runtime"]
        Assets["ort/\nthe WASM artifacts, copied at build time"]
    end

    Create --> Core
    Create --> Worker
    Worker --> Assets
```

*`package.json` Declara *`"."` → *`dist/index.js` y *`"./browser"` → *`dist/browser/index.js`.
La ruptura es la misma una  [*`media`](media.md) las marcas y él compra la misma hacienda: importando
la raíz *entrypoint es seguro de evaluar *anywhere, el nodo sencillo incluido.  Está aplicado tres
maneras  más que pretendido - *`tsconfig.json` da núcleo *`lib: ["ES2022"]` sin *`"DOM"`, el
envase  *ESLint *config prohibiciones el anfitrión de navegador *globals bajo *`src/` fuera de *`src/browser/`, y
[*`scripts/verify_npm_packages.sh`](../../../../scripts/verify_npm_packages.sh) importaciones el
empaquetados *tarball  entrada de núcleo en Nodo real, donde tocando un navegador global echa más que
meramente quecompruebatipo.

Incluso en el adaptador, ningún navegador global está leído en alcance de módulo. *`readEnvironment()` Les lee
cuándo llamado; el *`Worker` está construido dentro de *`createInferenceRuntime()`.

## Una capa de modelo sienta en la misma ruptura

*`PromptableSegmentationRuntime` - *`ready`, *`prepareImage`, *`suggest`, *`dispose` - es un segundo tipo
de núcleo junto a *`BrowserInferenceRuntime`, exportado de la raíz *entrypoint luego a *`EFFICIENT_SAM_TI` está
congelado constantes. Su implementación, *`createEfficientSamRuntime()`, vive sólo en *`./browser`
y comparte *`startWorker()` con *`createInferenceRuntime()`: la misma capacidad leída, la misma
construcción de trabajador, las mismas negativas síncronas. Sólo la fachada difiere - un habla *graph
*ids y tensores, el otro habla puntos y máscaras.

 Hay dos llamadas porque el modelo es dos *graphs de coste muy diferente. *`prepareImage` Carreras
el *encoder una vez por imagen y mantiene su salida - el *embedding - dentro del trabajador; nunca es regresado
 a la visita y nunca cruza la frontera otra vez. *`suggest` Carreras sólo el descodificador,
contra aquel mantenido *embedding, para cada punto después del primero. Manteniendo el *embedding trabajador-el lado
es lo que  marcas un refinamiento barato en vez de una segunda carrera llena del caro *graph, y lo que
aquellos costes y prohíbe consta en
[la imagen *embedding estancias en el *worker](../decisions/the-image-embedding-stays-in-the-worker.md).
*Embeddings Es los tensores únicos el trabajador mantiene: qué las respuestas descodificadoras con - las máscaras
de candidato y sus marcadores - pertenece al *`suggest` aquello lo pidió y está liberado antes de
aquellos regresos de llamada, así que una sesión larga de refinamientos retiene su *embeddings más que un conjunto de
planosdemáscara de medida llena por clic. *`dispose()` Fines el *runtime la misma manera
*`BrowserInferenceRuntime` es hace.

### Un acotado *embedding *cache

Por *default el trabajador aguanta uno imagen preparada a la vez. Preparando un segundo *supersedes el primero:
el mango una visita los controles quietos para la imagen vieja para contestar, y un *`suggest` en contra
 falla con *`image-superseded` más que silenciosamente describiendo la imagen nueva.

Un anfitrión que los pasos a través de varios marcos pueden dar el *runtime un presupuesto de byte,
*`embeddingCacheBytes`, cuándo  lo crea. El trabajador entonces mantiene *embeddings hasta aquel presupuesto,
para los marcos unos movimientos de visita atrás y adelante entre:

| Gobernar | Qué  significa |
| --- | --- |
| Clave | *`prepareImage(image, { key: { assetDigest, preprocessing } })`. *`assetDigest` Nombres el contenido de la ventaja; *`preprocessing` nombres cómo la visita derivó los píxeles de él (descodifica, *resize, orientación). Cada cual es una serie  de 1 a 512 caracteres, o la llamada falla con *`prompt-rejected` antes de que cualquier cosa es *posted. |
| Revisión de modelo | No una serie de visita. El *cache pertenece al *graph par que está cargado, y es *emptied cuándo aquel par está cargado otra vez o liberado, así que un *embedding nunca *outlives el modelo que lo produjo. |
| Pegado | Un *keyed preparar de quién tono es *cached no corre el *encoder y nombres igual *embedding tan antes. Un golpe cuya imagen tiene un ancho diferente o la cota falla con *`prompt-rejected` y cambia nada; el tono es la visita   reclamación, y la medida es el  separa de él los controles de trabajador. Un *unkeyed prepara nunca golpes. |
| Atado | El total del retenido *embeddings' estancias de #periodo del byte dentro del presupuesto, exceptúa que el más nuevo *embedding es siempre mantuvo. Un presupuesto de *`0`, el *default, es el-comportamiento de #hueco encima. Un presupuesto que no es un no-el entero seguro negativo echa *`RangeError` antes de cualesquier inicios de trabajador. |
| Desahucio | Menos recientemente utilizado primero. Un preparar, un golpe y un *`suggest` cada cuenta como uso, así que la misma secuencia de llamadas siempre *evicts el mismo *embeddings. Un *evicted *embedding está colocado enseguida, y cada mango que nombró  falla con *`image-superseded`. |
| Ocurrencias | Nunca parte del tono, y nunca enviado al trabajador. Cada *`prepareImage` la llamada regresa su mango propio, así que dos ocurrencias de una ventaja (dos marcos, dos lotes) es dos mangos que acción un *embedding. La visita mantiene la ocurrencia un mango pertenece a. |
| Anulación | Un preparar anulado después de que  codificó gotas el *embedding lo hizo. Un anulado prepara aquello era un golpe  cae nada, porque otros mangos todavía nombran que *embedding. |

Escogiendo el presupuesto es el anfitrión   decisión. Un *EfficientSAM-*Ti *embedding es 4 *MiB, así que 32 *MiB mantiene
ocho marcos. El presupuesto *bounds el *embeddings sólo: las sesiones cargadas, *WebAssembly memoria y
*GPU *buffers es exterior lo.

*EfficientSAM-*Ti Toma como máximo seis puntos porque su descodificadores *graph hace. Un puntual sobre aquel límite
está rechazado francamente más que *trimmed al primer seis: *trimming contestaría un puntual la
visita nunca enviada, con nada para  decirles sus puntos más tardíos estuvieron caídos.

Un puntual con incluso uno el punto negativo está rechazado para una razón más aguda que la cuenta.
*EfficientSAM-*Ti Define no punto negativo en absoluto: su puntual *encoder asigna un tipo aprendido
*embedding a #sello *`-1`, *`1`, *`2` y *`3`, y nada a *`0`, los usos de SAM de original de #sello para un
clic de fondo. Un punto enviado como negativo por tanto lleva ninguna información de polaridad al
*graph, y el modelo tiene ninguna manera de expresar exclusión. Medido en el exportado *graph, tal
punto *expandió* la máscara más que talla un agujero en él, aterrizando dentro 0.24% de qué el mismo
punto  etiquetó positivo (una medidadeun tiempos encima uno exportó *graph y una imagen, grabado cuándo la
regla estuvo escrita; ningún guión o la prueba reproduce la cifra, y *`efficientSam.spec.ts` afirma sólo la negativa) - cuál es evidencia  que el comportamiento no es exclusión, no
evidencia que *`0` significa positivo. El modelo No define ningún significado para él cualquier manera, así que un puntual
llevando un está rechazado más que contestado con algo aquello no es qué estuvo pedido.
*`PointPrompt.negative` Estancias en el tipo compartido a toda costa, como el *seam un modelo futuro con una
clase de fondo real lee de.

Aquella negativa es un límite real  encima lo que este modelo puede estar en para, y  vale declarar *plainly
más que dejar para ser descubierto. *VisionSet  servidor-lado *`point_suggest` la interacción está
definida en plazos de puntos *positivos* y negativos; *EfficientSAM-*Ti apoyos puntos positivos y
*multi-refinamiento positivo sólo. El objetivo de navegador por tanto apoya añadir *foreground puntos sólo. Su ejecutor
informa *unsupported apunta a través de la misma ruta de error como otro rechazó peticiones.

*`prompt-rejected` No es sólo un código puntual: *`prepareImage` lo cria la misma manera para una imagen
con un no-positivo o no-ancho de entero o cota, o un byte cuenta aquello no empareja
*`width * height * 3` — un *malformed la imagen es algo  este modelo no puede ser expresado para correr encima,
para la misma razón un encima-largo o negativamente-apuntado puntual no es.

Las respuestas descodificadoras con varias máscaras de candidato y un marcador de confianza por candidato;
*`suggest` mantiene sólo el quepuntúaalto un. Qué  regresa es una máscara binaria cruda - un byte por
píxel, *`0` o *`1` - no un polígono, un *bounding caja, o cualquiera otra geometría de aplicación. Girando una
máscara a geometría un lote *schema acepta pasa la misma manera a toda costa del cual *runtime
lo produjo, y no pasa aquí.

Tampoco *graph  los bytes viven en este envase. *`createEfficientSamRuntime()` Toma *`encoder` y
*`decoder` tan visita-suministrado *`Uint8Array`s y les transfiere al trabajador; dónde un anfitrión les
coge es el problema del anfitrión. El *graphs estas pruebas de repositorio en contra están producidas por
[*`scripts/browser_models/efficientsam/`](../../../../scripts/browser_models/efficientsam/), el cual
exporta *EfficientSAM-*Ti  *encoder y descodificador del clavado río arriba punto de asistencia y comprueba el
exportó *graph contra el ansioso *PyTorch remisión  provino.

## Sesiones de secuencia

*`createSam21SequenceRuntime()` Inicios un trabajador que lleva sembró objetos a través de un ordenó corrido de
marcos, en el cinco *graphs [*`scripts/browser_models/sam21/`](../../../../scripts/browser_models/sam21/)
exportaciones. ** Es un *runtime contrato, no una característica de producto.** Ningún *graphs barco o está publicado, la
aplicación no lo utiliza. Calidad de máscara contra el servidor era
[medido en una evaluación *script](temporal-onnx-browser-evaluation.md#mask-quality-against-the-server-driver),
y una prueba aquí aguanta este código al mismo *graph entradas como el bucle de aquel guión, encima fingir *graphs. El
real *graphs ha sido a través de este trabajador
[en un *benchmark](temporal-onnx-browser-evaluation.md#a-long-sequence-in-the-package-worker), el cual #ninguno #CI
carreras de trabajo.

```ts
const session = await runtime.openSession({ width, height, frameCount, seeds });
for await (const { frame, objects, completed, total } of session.propagate(frameAt, { signal })) { … }
await session.updateSeeds(corrected); // then propagate again
await session.close();
```

| Gobernar | Qué  significa |
| --- | --- |
| Sesión | *`openSession` respuestas con una sesión que tiene un *`id`. Un *runtime ha como máximo uno sesión abierta; abriendo otro *supersedes lo y libera su memoria. |
| Semillas | Cada objeto tiene un *id y uno marco sembrado: puntos (al menos uno positivo, *negatives dejado), una caja, o una máscara de la medida del marco. Las coordenadas son el marco   píxeles. Una semilla que no puede ser utilizado falla con *`prompt-rejected`, y deja una sesión abierta como  era. |
| Marcos | El *runtime pide *`frameAt(index)` para uno enmarca a la vez y copia sus píxeles al trabajador. El trabajador No mantiene ningún marco. |
| Delantero | de orden del marco sembrado más temprano al último marco, entonces *backward del marco sembrado más tardío al primero. Cada objeto está contestado exactamente una vez por marco. Un marco entre dos sembró unos está pedido y codificó dos veces, con objetos diferentes en cada respuesta. |
| Progreso | Un resultado por paso, con *`completed` fuera de *`total`.  hay no mensaje de progreso separado. |
| Resultado | *`sessionId`, *`revision`, *`frame`, y por objetar una máscara binaria y *`objectScore`, el modelo  crudo *logit, el cual no es una probabilidad. Un objeto que no es encontrado tiene una máscara vacía. |
| Actualizando semillas | *`updateSeeds` reemplaza todo de ellos, cria *`revision` por uno, acaba el corrido en progreso y olvida su memoria. El próximo *`propagate` inicios del primer paso y codifica cada marco otra vez. Dos negativas están encontradas sólo por el trabajador: una máscara demasiado pequeño de sobrevivir el *resize a la resolución del modelo, y siembra que necesidad más de *`maxMemoryBytes`. Cuándo *`openSession` está dado tampoco, ninguna sesión abre y el anterior uno es ya ido; cuándo *`updateSeeds` es, la sesión no tiene ninguna semilla hasta la actualización próxima. |
| *Superseded | Una carrera acabada por otra sesión, semillas nuevas, otro *`propagate` o *`close` falla con *`session-superseded`, incluso si la respuesta de un paso hubo ya logró la página. Sólo un resultado ya siendo entregado a la visita en aquel momento todavía puede llegar. |
| La anulación | que Aborta *`signal` falla el corrido con *`cancelled` inmediatamente, incluso si *`frameAt` nunca respuestas. Las parones de trabajador antes del próximos *graph, desde un *graph aquello ha empezado no puede ser interrumpido. La sesión se queda abierta, y unos inicios de carrera nuevos del primer paso. |
| Memoria | Por objeto, el trabajador mantiene sólo las memorias y punteros un paso más tardío todavía puede seleccionar, tan qué  aguanta no crece con la #periodo del clip. Cada resultado dice cuánto aquello es, como *`memoryBytes`. |
| Cargando | *`loaded()` resuelve una vez todo cinco *graphs es cargado y [tiene cada cual corre *once](#the-load-probe). Si aquello falla, cada *`openSession` falla con el mismo error. |
| Emisión | *`close` resuelve una vez el trabajador ha dejado la memoria va. Un paso que falla o está anulado mientras las carreras de trabajador  lo libera demasiado; una carrera parada entre los pasos lo mantiene hasta que la carrera próxima, *`updateSeeds`, *`close` o *`openSession`. *`dispose()` Acaba todo. |

La aplicación ofrece ningún objetivo de navegador para secuencias, porque ningún modelo de seguir para el navegador está
publicado. Las formas de seguir [espectáculo él *disabled](ui-core.md#choosing-where-a-model-runs). Por qué la memoria nunca deja el trabajador consta en

[las estancias de memoria de la secuencia en el *worker](../decisions/the-sequence-memory-stays-in-the-worker.md).

### Límites

*`createSam21SequenceRuntime({ …, limits })` Toma cualquiera de tres límites; uno dejó fuera mantiene su valor
de *`DEFAULT_SEQUENCE_LIMITS`. Cada cual es un entero seguro positivo , o la fábrica echa *`RangeError`
antes de cualesquier inicios de trabajador. Una secuencia sobre un límite falla con *`budget-exceeded`, antes de que cualquiera de sus
marcos está pedido, y el mensaje nombra el límite, qué estuvo necesitado y qué para cambiar. Nada es
*trimmed a apto.

| Límite | *Default | Comprobado |
| --- | --- | --- |
| *`maxFrames` | 300, el límite propio del servidor para una propagación | En la página. La sesión abierta queda tan  era. |
| *`maxFramePixels` | 16,777,216 (4096 por 4096) | En la página, la misma manera. Copiando un marco que la medida toma 48 *MiB, y haciendo una máscara de él toma otro 80 *MiB para un momento. |
| *`maxMemoryBytes` | 512 *MiB | En el trabajador, el cual aprende de la sonda cómo grande el *graphs' las respuestas propias son.  Anda la carrera entera con la regla que decide qué está liberado, así que la cumbre  comprueba es exacto. |

*`maxMemoryBytes` Portadas lo que el trabajador mantiene para una sesión de una da un paso al próximo. Para el
SAM 2.1 *Hiera-Minúsculo *graphs aquello es 1 *MiB por memoria, 1 *KiB por puntero y 4 *MiB por semilla de máscara; un punto
o semilla de caja es unos cuantos bytes. Un objeto sembró lejos de ambos fines de un clip mantiene hasta 12 memorias y
30 punteros, así que el *default controles 31 tales objetos sembraron por una máscara, o 42 sembrado por una caja.

No cubre el cargado *graphs, *ONNX *Runtime  *WebAssembly memoria, *GPU *buffers, o lo que un paso
destina y libera, ninguno del cual el navegador deja este envase ató. **Son lejos más grandes que el
presupuesto:** en [el *benchmark](temporal-onnx-browser-evaluation.md#a-long-sequence-in-the-package-worker) una
sesión que aguantó 12 *MiB corrió en un holding de navegador 7.4 *GiB de *GPU memoria. Corriendo fuera de aquellos aparece
tan *`graph-load-failed`, *`graph-not-runnable`, *`runtime-execution-failed` o *`device-lost`.

### La sonda de carga

[Creando una sesión no prueba que un *graph *runs](temporal-onnx-browser-evaluation.md#sam-21-hiera-tiny-fp16-diffusionstudio),
así que cargando fines por correr cada *graph una vez, en un marco de espacio y encima lo que el *graph antes de que  contestó. Un
*graph aquello echa, respuestas sin una salida  tendría que tener, o respuestas con un número que no es finito
falla la carga con *`graph-not-runnable`, y todo cargado está liberado.  Cuesta aproximadamente uno marco
seguido, el cual en *WebAssembly es segundos.  Asoma que el *graphs carrera, no que  son rápidamente
bastante o que sus máscaras son bien.

El *promptable los modelos no tienen ninguna sonda: su primer *`prepareImage` y *`suggest` es lo que espectáculos él.

## El trabajador es persistente

Un trabajador por *runtime mango, de *`createInferenceRuntime()` a *`dispose()`, llevando cada
cargado *graph para aquella totalidad giró. *`media` Rescinde su trabajador después de cada operación; esto uno
tiene que no, porque todo caro aproximadamente la inferencia es estatal que vidas *entre* operaciones
- una sesión cargada, y más tarde una imagen *embedding unas segundas reutilizaciones de clic.

Aquel *inversion, y las tres obligaciones  crea, consta en
[el trabajador de inferencia es *persistent](../decisions/the-inference-worker-is-persistent.md). El
más corto de ellos es también el más queaguantancarga: **cada petición asíncrona lleva una
operación *id, y una respuesta cuyo *id no es en la mesa pendiente está caída.** Seguridad
de anulación, tarde-seguridad de respuesta y poste-seguridad de disposición es todo  que uno gobierna visto de ángulos
diferentes.

Un *runtime operación *id no es el *annotator  serial de sugerencia. Uno protege encaminamiento, el
otro protege qué es encima pantalla, y un correctamente *routed la respuesta todavía puede ser *stale.

Porque un trabajador persistente *outlives cualquiera operación, y operación *ids nunca es *reused,
el trabajador no puede proporcionar para recordar un *`cancel` para siempre.  Sigue sólo el *ids lo todavía posee -
*queued o corriendo - y un *`cancel` para cualquier cosa más, incluyendo un aquello corrió un *`result` el
trabajador ya enviado, está ignorado más que grabó. El otro medio del mismo atado es que
cada manera fuera de unas emisiones de operación tanto récords: un corrido aquello estuvo anulado mientras *ONNX *Runtime
obraba y *entonces* fallado logra ninguno de los controles que  *otherwise aclarar el marcador,
así que la emisión pasa en el camino fuera más que en las rutas que pasa para mirar.

## Póliza de ejecución

El *runtime escoge proveedores de ejecución de una póliza y una lectura de capacidad, y entrega la
lista a *ONNX *Runtime:

| Proveedores | de póliza | Lo que una visita puede concluir |
| --- | --- | --- |
| *`prefer-webgpu` *(*default)* | *`webgpu`, *`wasm` | que  corrió. **No** donde - *ONNX *Runtime caídas atrás por operador, silenciosamente y correctamente. |
| *`require-webgpu` | *`webgpu` | Que *WebGPU corrió, o que  rechazó. Esto es la configuración única  bajo qué "*WebGPU ejecutado" es un *checkable reclamación. |
| *`wasm-only` | *`wasm` | Que  corrió en el *CPU, *deterministically. |

Detección de capacidad es una función pura  sobre un récord inyectado de hechos de entorno, no un
*cached *singleton, así que cada rama es *reachable de una prueba.  Informa qué *parece disponible*
e intencionadamente alega no más: *`hasWebGpu` significa *`navigator.gpu` existe. No significa un
adaptador puede ser adquirido, un aparato será concedido, o un modelo dado correrá. Ofreciendo un
control en la fuerza de una lectura más fuerte es exactamente el fallo
[una conexión no es un *browser](../decisions/a-connection-is-not-a-browser.md) existe para
impedir, una capa abajo.

La póliza no es la elección para hacer de la aplicación libremente. La aplicación lee los proveedores un artefacto es manifestar
récords como verificados y deriva la póliza de ellos; una petición fuera de aquel conjunto está rechazada con
*`unverified-execution-provider`. *EfficientSAM-*Ti Récords tanto *`wasm` y *`webgpu`, cada cual de su carrera
propia ([ejecución de navegador *evidence](../../inference.md#browser-execution-evidence)).

Una secuencia *runtime toma sólo *`require-webgpu`, su *default, o *`wasm-only`, y *`prefer-webgpu` echa
*`RangeError`. Cuándo un navegador no tiene ningún adaptador, *ONNX *Runtime respuestas *`prefer-webgpu` por emotivos a
*WebAssembly sin decir cualquiera, y
[allí un marco seguido toma 7 a 17 *seconds](temporal-onnx-browser-evaluation.md#latency-with-a-growing-memory-bank).

**Ningún *runtime proveedor de cambios por él, y ninguno envía cualquier cosa a un servidor.** Un fallo está informado
y el anfitrión decide: inicio otro *runtime con *`wasm-only`, o pedir un servidor a través de su cliente propio.
Un *ESLint la regla prohíbe *`fetch`, *`XMLHttpRequest`, *`WebSocket`, *`EventSource`, *`WebTransport` y
*`sendBeacon` bajo *`src/`. La cosa única las cargas de envase es *ONNX *Runtime  limas propias.

Dónde *WebGPU es el proveedor único dejó, el trabajador pide un adaptador antes de que  crea una sesión,
y falla con *`webgpu-unavailable` cuándo  hay ninguno, más que culpar el *graph.

*WASM Obras sin cruz-aislamiento de origen. Cuándo *`crossOriginIsolated` es falso el *runtime usos
un solos *WASM hilo - más lento, y correcto. Ningún GALLINERO/*COEP los encabezamientos son añadió *anywhere en
*VisionSet para este.

 hay no *WebGL ruta. *WebNN Es fuera de alcance.

Modelos de secuencia, cuyo *graphs lleva memoria de enmarcar para enmarcar, tiene
[su sesión propia *contract](#sequence-sessions).
Si SAM publicado 2.1 y *EdgeTAM el vídeo exporta corrido en este clavado *ONNX *Runtime Web, en
qué proveedor, y qué es todavía *unproven consta en
[*Temporal *ONNX *graphs en el *browser](temporal-onnx-browser-evaluation.md). El repositorio tiene su
SAM propio 2.1 *Hiera-exportación Minúscula con un control de paridad, en
[*`scripts/browser_models/sam21/`](../../../../scripts/browser_models/sam21/), y
[sus máscaras estuvieron comparadas con el servidor *](temporal-onnx-browser-evaluation.md#mask-quality-against-the-server-driver);
este envase embarca ninguno de su *graphs.

## El fallo tiene un vocabulario

*`InferenceRuntimeError` Lleva un *`code` de una unión cerrada - *`unsupported-runtime`,
*`worker-initialization-failed`, *`worker-crashed`, *`webgpu-unavailable`, *`graph-load-failed`,
*`runtime-execution-failed`, *`prompt-rejected`, *`image-superseded`, *`session-superseded`,
*`budget-exceeded`, *`graph-not-runnable`, *`device-lost`, *`cancelled`, *`disposed` - y preserva la excepción original como
*`cause`. *ONNX *Runtime  texto de mensaje propio es diagnósticos , nunca el contrato: unos cambios de visita
en *`code`, un desarrollador lee *`cause`. Los códigos cruzan la frontera de trabajador como series y está reconstruido
en el hilo principal, así que una visita no puede decir qué lado falló, el cual es el punto .

*`worker-initialization-failed` Y *`worker-crashed` es ambas terminal, y para la misma razón:
cada cual nombra un fallo este trabajador no puede volver de. Un *`configure` la operación que contesta con
una respuesta de error normal, o el navegador *`Worker` él *emitting un *`error` caso, mueve el
*runtime a un permanente fallado estatal - cada operación todavía pendiente rehusa con aquel error
mismo, el trabajador está parado, y cada más tardío *`loadGraph()`/*`run()` rehusa con él inmediatamente
y postes nada.  hay no el trabajador automático retoma; recreando un es una decisión de visita,
hecho con un fresco *`createInferenceRuntime()` llamada, no algo este envase hace silenciosamente.

*`device-lost` Es terminal en la misma manera. El trabajador mira el *GPU aparato *ONNX *Runtime usos, para
cada *runtime aquí y bajo cualquier póliza que deja *WebGPU. Cuándo el aparato va, el corrido en el progreso
falla con este código incluso si *ONNX *Runtime nunca lo habría contestado, y así que  todo pidió
más tarde; una pérdida mientras nada corre está informado por la operación próxima. Cada cargado *graph fue con el
aparato, así que un anfitrión aquello quiere ir en inicios un nuevos *runtime.

*`ready()` Es la excepción, e intencionadamente tan:  informa qué inicialización decidió, no
si el *runtime es utilizable ahora. Un *runtime aquello configuró exitosamente y chocó una hora
más tarde todavía resuelve *`ready()` con los proveedores  acordó encima, mientras *`loadGraph()` y *`run()`
rehusa. no hay ninguna salud-sonda *API, porque las operaciones ya son un - una llamada que fallaría
 rehusa inmediatamente más que colgar.

## Salida de complexión

*`tsup` *emits *`dist/index.js`, *`dist/browser/index.js` y *`dist/browser/worker.js`, y un paso
de complexión copia *ONNX *Runtime  *WebAssembly artefactos a *`dist/browser/ort/`. El trabajador está desovado
una manera  sólo:

```ts
new Worker(new URL("./worker.js", import.meta.url), { type: "module" });
```

Ningún *`blob:`, ningún *`data:`, ningún *`eval`, #ninguno series de fuente, ningún código remoto - el contenido de un anfitrión-póliza
de seguridad no tiene que ser la cosa que rompe esto. *ONNX *Runtime  Javascript es *bundled al
trabajador más que izquierdo como *bare especificador, porque un trabajador de módulo coge ningún mapa de importación  del
documento que lo empezó; el mismo razonamiento está escrito fuera para *`media` en
[*`THIRD-PARTY-NOTICES.md`](../../../../THIRD-PARTY-NOTICES.md), el cual también graba qué
redistribuyendo *ONNX *Runtime debe.

Aquello el *empaquetado *tarball* obras quietas - presente de trabajador, *WASM artefactos junto a él, entrada de núcleo
*importable en Nodo - está afirmado por *`verify_npm_packages.sh` en el empaquetó bytes, no en el
*workspace *`dist/` un *symlink resolvería.

## Cómo  está probado

Dos *suites, porque dos reclamaciones necesitan evidencia diferente. *`pnpm --filter
@visionset/browser-inference test` Paseos la mesa de correlación entera de Nodo contra un
canal controlable: fuera-de-respuestas de orden, operaciones concurrentes, anulación, una respuesta tardía
para un anulado *id, la disposición que resuelve todo. *`pnpm --filter @visionset/browser-inference
test:browser` Carreras el **trabajador** construido en un Cromo real contra un generado solo-nodo *ONNX
*graph, y afirma aritmética exacta.

El real *EfficientSAM-*Ti *graphs está cubierto por *`efficientSam.spec.ts` y por *`browserSuggestion.spec.ts`
en la aplicación, pero ambos *skip cuándo *`model-artifacts/efficientsam-ti/` es ausente. Aquel directorio es *git-ignorado
y ningún CI trabajo lo construye, así que #CI ejercicios el *runtime en el generados *graph y no el modelo. Poniendo
*`VISIONSET_REQUIRE_BROWSER_MODELS=1` turnos el *skip a un fallo para un corrido aquello tiene los artefactos.

*`efficientSamWebgpu.spec.ts` Es el *WebGPU mitad del real-*graph evidencia.  Necesita un adaptador
real, el cual *headless carencias de Cromo a no ser que *`VISIONSET_WEBGPU=1` añade las banderas lanzadoras; él *skips
sin uno y *`VISIONSET_REQUIRE_WEBGPU=1` turnos el *skip a un fallo. Debajo *`require-webgpu`
 compara las respuestas con la remisión de Pitón y con el *WebAssembly carrera, y repite anulación,
*supersession y disposición en el *GPU ruta.

El *fixture es *emitted por un pequeño *protobuf escritor más que comprometido como *`.onnx`, así que un
*reviewer puede leer lo que el modelo es.
