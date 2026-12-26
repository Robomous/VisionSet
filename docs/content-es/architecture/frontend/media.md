# @*visionset/Medios de comunicación

[*`frontend/media/`](../../../../frontend/media/) Es donde un vídeo para ser una lima
y acaece *JPEG ventajas, y él  que enteramente en el navegador, sin otro
programa. Un servidorseparado, opcional-ruta de lado descodifica con el sistema *FFmpeg detrás del
*`VideoDecoder` puerto; el navegador nunca cae atrás a él y él nunca cae atrás al
navegador - ver [el *decision](../decisions/a-server-decoder-is-an-optional-system-program.md).

## El núcleo y el adaptador son dos *entrypoints a propósito

```mermaid
flowchart TB
    subgraph Core[". — core, framework- and browser-free"]
        Policy["sampling policy\ncanonicalRanges · gridBounds · expectedFrames · scaledDimension"]
        Contract["contracts\nVideoMaterializer · FrameSink · MaterializedFrame · VideoRefusal"]
    end

    subgraph Adapter["./mediabunny — a separate subpath export"]
        Materializer["MediabunnyVideoMaterializer"]
        Worker["worker.ts\nmodule worker: demux + WebCodecs decode"]
    end

    Host["a host\n(@visionset/ui-core's VisionSetMediaRuntime)"]

    Materializer --> Core
    Materializer --> Worker
    Host --> Adapter
    Host -.->|core types only| Core
```

*`package.json` Declara dos *`exports`: *`"."` → *`dist/index.js` y *`"./mediabunny"` →
*`dist/mediabunny/index.js`. Aquella ruptura, no sólo una convención de diseño de la lima, es qué
mantiene *`import("@visionset/media")` seguro de evaluar *anywhere, el nodo sencillo incluido -
tampoco *entrypoint tactos *`window`, *`document`, *`Worker` o *`VideoDecoder` en alcance
de módulo. *`mediabunny` - El tercer-fiesta *demuxer/biblioteca descodificadora, aproximadamente 800 *KB *bundled -
es un sencillo *`dependency` de este envase y sólo *reachable a través de *`/mediabunny`. Una
visita quién importa la raíz *entrypoint para la aritmética de muestreo sólo nunca lo
carga; una visita quién necesita a de hecho descodificar una lima pide el adaptador por nombre. Esto es
la misma forma  como el *kernel  puertos propios-y-ruptura de adaptadores
([*backend/*kernel.*md](../backend/kernel.md)), uno nivela abajo: *`.` es un portuario un consumidor
puede aguantar sin pagar para una implementación, *`./mediabunny` es la implementación.

## La póliza de muestreo es *ported, no reinventado

*`canonicalRanges`, *`gridBounds`, *`expectedFrames`, *`gridTimestamps` y
*`scaledDimension` es puertos directos del *kernel  aritmética propia en
*`visionset.kernel.domain.source`, no un segundo diseño para el mismo problema. Una selección
de gama tiene que *canonicalize al mismo clip en ambos lados del cable, y una
cuenta de marco computada en el navegador tiene que emparejar la cuenta el *kernel derivaría
de las mismas gamas - así que este envase lleva el *kernel  reglas a través de la
frontera de lengua más que aproximarles. *`SAMPLING_POLICY_VERSION` Está
estampado a todo los productos de aritmética; un cambio futuro a la verja, el
*clamp o la escala que redondea lo choca, así que una importación vieja  *provenance estancias *legible
bajo una póliza más nueva en vez de ser silenciosamente *reinterpreted.

## El trabajador, y por qué  es una lima real

*`MediabunnyVideoMaterializer` Hace ninguna descodificación en el hilo que lo llama.  Desova
*`dist/mediabunny/worker.js` con
*`new Worker(new URL("./worker.js", import.meta.url), { type: "module" })` - un artefacto
de módulo real embarcado en el *tarball, dirigido por *URL, nunca construido de un
*`blob:` o *`data:` *URL. Un anfitrión que conjuntos un estrictos *`worker-src` en su
contenido-póliza de seguridad puede dejar esto la misma manera  deja cualquiera otro guióndeorigen
mismo; un *blob-*URL el trabajador forzaría que anfitrión de relajar su *CSP justo de correr *VisionSet
importación de vídeo, el cual es exactamente la clase de requisito estos residuos de envase para
imponer. El trabajador posee el *`Input`, el descodificador y las telas para la lima  está
materializando, y  desgarra todo tres abajo antes de que  informa *`done` - incluyendo encima
anulación - así que un resuelto *`materialize()` la llamada es prueba  los recursos estuvieron
liberados, no sólo que una promesa resolvió.

## Atrás-la presión es acotada, y el atado es el *ack

El protocolo entre el hilo principal y el trabajador es pequeños a propósito: *`inspect`,
*`materialize`, *`ack` y *`cancel` fuera; *`inspection`, *`expected`, *`chunk`, *`done` y
*`error` atrás. El aquello lleva la arquitectura es *`ack`. El trabajador descodifica y
codifica como máximo *`FRAME_CHUNK_SIZE` (8) marcos, postes les tan uno *`chunk`, y entonces
**parones** - no descodifica el marco próximo hasta los postes de hilo principales *`ack` atrás.
El hilo principal sólo envía que *`ack` una vez el *chunk de hecho ha sido entregado al
*`FrameSink` y *`sink.append()` ha resuelto.

Aquello es el entero atrás-mecanismo de presión, y  es intencionadamente no un *queue, un
*buffer medida, o una memoria *watermark: un fregadero lento - un *throttled carga, un tabulador parado, un
anfitrión con su propio *queueing - paradas el descodificador en vez del descodificador corriendo adelante
y llenando el trabajador  *heap con codificado enmarca nadie ha aceptado todavía. *`FrameSink`
Es la misma interfaz unos suministros anfitriones a través de *`@visionset/ui-core`
*`VisionSetMediaRuntime` (ve [*ui-núcleo.*md](ui-core.md)), así que el fregadero que productos el
*ack es siempre el anfitrión es, nunca la suposición propia de este envase en un razonable *buffer.

** hay no *`progress` mensaje, y aquello sigue de la misma regla.** El trabajador
anuncia *`expected` una vez, antes del primer *chunk, y nunca informa una cuenta de correr:
 descodifica al frente de entrega por hasta uno *chunk y un *`cancel` echa que ventaja fuera,
así que un número  envió describiría marcos el fregadero nunca puede ser entregado. El progreso es
por tanto derivado en el hilo principal - *`expected` del trabajador, la cuenta entregada
del *chunks el fregadero de hecho tomó - cuál es el sitio único  tanto las mitades están sabidas.

## Los marcos son *JPEG, y la calidad es 0.95

*`VIDEO_FRAME_MEDIA_TYPE` Y *`VIDEO_FRAME_QUALITY` en el núcleo *entrypoint es la
totalidad de él: uno codificando, no una elección, y el servidor rechaza cualquier cosa más
(*`VIDEO_FRAME_FORMAT` en el *kernel).

Los píxeles que dejan un descodificador ya ha sido a través de *H.264, *HEVC, *VP9 o *AV1. Un
*lossless codificando de ellos restaura nada aquellos *codecs tomó, y  cuesta un trato
sumo para mantener: cinco horas en una enmarcan un segundo es dieciocho mil marcos , y en
cinco  es noventa mil. Calidad 95 es el mismo número
[*`preprocessing.md`](../../preprocessing.md) ya normaliza *dataset *stills en,
así que la ruta de vídeo no está inventando un segundo nivel.

**Los bytes no son prometidos para ser reproducibles.** Los navegadores no comparten un *JPEG
*encoder, así que el mismo marco no es los mismos bytes encima dos de ellos - pero aquello era
ya cierto de los descodificadores río arriba, el cual es por qué una fuente graba su
*`materializer` y *`policy_version` y por qué la identidad es el contenido  *hash de los
bytes de hecho almacenaron. La salida es también *no* byte-idéntico a la normalización de Almohada propia de
este proyecto, y nada depende en su siendo tan.

Todo más mantiene su respuesta propia: un nativo *JPEG o *PNG pases quietos a través de
*untouched, y un marco de animación descompuesto es todavía *PNG
([*`media.md`](../../media.md)).

## Narrado

[*ui-Núcleo.*md](ui-core.md) Portadas el *seam un anfitrión implementa para suministrar un *materializer y
un *`FrameSink`. [Aplicación.*md](app.md) Portadas el *OSS la implementación propia de la aplicación de aquel *seam.
[*`docs/content/media.md`](../../media.md) Portadas *ingest y comportamiento de materialización;
[*`docs/content/architecture/backend/kernel.md`](../backend/kernel.md) es donde el
servidor sacado-descodificador de lado utilizó para vivir; el descodificador de servidor que reemplazó  es el
[*`video`](../backend/README.md#the-packages) envase.
