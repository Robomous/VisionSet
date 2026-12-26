# La imagen *embedding estancias en el trabajador

Estado: **aceptado** ([#872*](https://github.com/Robomous/VisionSet/issues/872)). Implementado y en vigor.

El tensor *EfficientSAM-*Ti  *encoder productos para unas vidas de imagen preparadas en
*`@visionset/browser-inference`  trabajador y en ninguna parte más. Nunca es regresado a la visita,
nunca aceptado de uno, y por *default el trabajador aguanta uno a la vez; un anfitrión lo puede dar un presupuesto
de byte para más (ve [Enmendado para *multi-enmarcar *work](#amended-for-multi-frame-work)).

## Qué el dos *graphs de hecho costado

*EfficientSAM-*Ti Es dos *ONNX *graphs de intencionadamente coste desigual, y los números, no el
esquema de arquitectura, es la riña para todo abajo. El *timings es una medidadeun tiempos
tomada mientras la decisión estuvo hecha, encima una máquina de desarrollo; ningún guión comprometido o la prueba les
reproduce, así que leído les como un orden de magnitud, no un *benchmark. La medida de tensor es aritmética
(1 *x 256 *x 64 *x 64 *float32 elementos en 4 bytes), y el límitedeseis puntos está afirmado por
*`frontend/browser-inference/browser/efficientSam.spec.ts`. En un *headless el cromo que corre
*`onnxruntime-web` en *WASM, solo-roscado: el primer *`prepareImage` - carga de modelo y codificar,
fusionado - toma 6,546.8 *ms; el primero descodificar toma 135.7 *ms; cinco refinamientos más lejanos cada descodificar
en aproximadamente 110-112 *ms, piso. Carga de modelo y codificar contra un tibio descodifica es una proporción de aproximadamente 60*x.
Pitón *ORT en *CPU, corriendo el mismo dos *graphs fuera de un navegador enteramente, asoma la misma forma:
*encoder 620-648 *ms, descodificador 14-22 *ms. Dos *runtimes, dos órdenes de magnitud aparte en tiempo
absoluto, y la misma proporción - cuál es qué lo hace una hacienda del modelo más que un artefacto
de *WASM siendo lento.

El tensor que la proporción compra es *`1x256x64x64` *float32: 4,194,304 bytes. *`prepare()` Productos él
una vez; cada *`suggest()` después de aquellas reutilizaciones él y toca el *encoder en absoluto. La razón entera
un trabajador persistente existe - ver
[el trabajador de inferencia es *persistent](the-inference-worker-is-persistent.md) - es que este
tensor, y la sesión que lo produjo, vale mantener entre clics. Esta página es sobre
qué manteniendo  cuesta cuándo una visita está tentada para lograr en y tocarlo en todo caso.

## Cruzando la frontera compra nada

Un clon estructurado de un 4 *MiB *`Float32Array` no es gratis, y enviando el *embedding al hilo
principal sólo para  entregarlo atrás en el próximo *`suggest()` movería 8 MB por refinamiento - fuera una vez, en
otra vez - para un *`suggest()` llamada que todavía tendría que correr el descodificador en contra lo trabajador-lado
a toda costa. no hay ninguna versión de "exponer el *embedding" que *skips la parte cara;  hay
sólo una versión que también paga un clon para él. Nada sobre el *API necesidades el tensor fuera del
trabajador: una visita que quiere una máscara llama *`suggest()`, y el valor por otro lado de
*`prepareImage()`  la promesa es un *`PreparedImage` - ancho, cota, un mango opaco - nunca el
tensor él.

## Una #hueco, no un *cache

Los controles de trabajador exactamente uno imagen preparada. Llamando *`prepareImage()` otra vez lo reemplaza, y el
mango viejo contesta nada después - un *`suggest()` en contra  falla con *`image-superseded`
más que tranquilamente corriendo contra cualquier está preparado ahora. Aquel modo de fallo es el  estos
residuos de decisión para dejar pasar la otra manera: un *superseded el mango nunca tiene que ser silenciosamente
satisfecho con la máscara de la *imagen* actual, porque una visita que lee que la respuesta atribuiría
alguien más  segmentación a la imagen  pidieron aproximadamente.

Un *cache de varios *embeddings, *keyed por imagen, es un paso próximo quesuenarazonable y exactamente
el estas disminuciones de página para tomar *pre-*emptively. Cada #hueco es otra  4 *MiB retenido para la
vida del *runtime, arriba de dos sesiones cargadas, para un *workflow - preparando varias imágenes y
*flipping entre ellos - que nada en este *codebase hace todavía. Una #hueco es la totalidad  de qué el
actual *workflow necesidades; un segundo es un costado esta decisión es poco dispuesta de llevar hasta un real
*workflow, medido, dice  paga para él.

## Un rechazado puntual, no un más pequeño un

*EfficientSAM-*Ti  descodificador *graph toma como máximo seis puntos. Un puntual sobre aquel límite está rechazado,
no truncado al primer seis - una visita quién envió nueve puntos pidieron una cuestión aproximadamente nueve
puntos, y contestando como si  habían enviado seis sería una respuesta incorrecta que lleva la forma de un
derecho un, con nada en la respuesta para decir tan.

La misma negativa, para una razón más aguda, aplica a cualquier punto negativo. *`PointPrompt` Lleva un
*`negative` campo porque un *promptable-modelo de segmentación en general puede tener una clase de fondo,
pero *EfficientSAM-*Ti no define uno: su puntual *encoder da un tipo aprendido *embedding a
#sello *`-1`, *`1`, *`2` y *`3`, y ninguno a *`0`. Un punto enviado como negativo llega llevar ninguna
polaridad en absoluto, y el *graph tiene ninguna manera de representar exclusión. Qué   en cambio estuvo
medido más que asumido - la máscara creció en vez de retroceso - cuál dice el comportamiento no
es exclusión sin hacer *`0` malo positivo; el modelo lo asigna ningún significado para leer. Envío
uno en todo caso, en las tierras que el campo existe en el tipo, contestaría una cuestión la visita
no pidió mientras mirando exactamente como una respuesta al  hicieron. El modelo rechaza el
puntual en vez de adivinar en una #sello no puede representar.

## Qué esto prohíbe

- Regresando una imagen *embedding al hilo principal, o aceptando un de él;
- *re-corriendo el *encoder para un puntual contra una imagen ya preparó;
- aguantando más *embeddings que el anfitrión está declarado presupuesto de byte , o más de uno sin un presupuesto;
- contestando un puntual contra un *superseded mango con la máscara de la imagen actual;
- *trimming un puntual a cabido el límite de punto del modelo en vez de rechazarlo;
- enviando un punto negativo a un modelo que define no #sello negativa, en las tierras que el
  campo existe;
- presentando *EfficientSAM-*Ti como sustitución completa para el servidor  *`point_suggest`
  interacción mientras  contesta sólo la mitad positiva de él.

## Enmendado para *multi-obra de marco

[#1743*](https://github.com/Robomous/VisionSet/issues/1743), parte de inferencia de secuencia del navegador,
suministró el *workflow la sección encima era esperando a: dando un paso atrás y adelante a través de los marcos
de una secuencia, donde cada regreso a un marco  *otherwise paga el *encoder otra vez. El trabajador ahora
mantiene un acotado, menos-recientemente-utilizó *cache de *embeddings, *keyed por la ventaja digiere y *preprocessing
y *scoped al cargado *graph par. Sus reglas son en
[el envase *page](../frontend/browser-inference.md#a-bounded-embedding-cache).

La preocupación por encima de controles quietos, así que el *cache es optar-en. Unos estados anfitriones el presupuesto de byte  es dispuesto
de retener cuándo  crea el *runtime; sin uno el trabajador mantiene uno *embedding, exactamente tan
antes. Ninguna medida nueva de memoria retenida estuvo tomada para este cambio: el 4 *MiB por *embedding
es aritmética, y el presupuesto, no esta página, es lo que límites él. Un mango contra un *evicted
*embedding falla con *`image-superseded` para la misma razón un *superseded uno hace.

## Qué tendría que cambiar a *revisit lo

Un *workflow que sinceramente necesidades más de uno la imagen preparada vive inmediatamente, con una medida de
qué que costes en memoria retenida contra qué  salva en *re-codificando - no la existencia del
 *workflow sólo, desde entonces el-póliza de #hueco ya tolera preparar una imagen nueva siempre que una
visita quiere uno, sólo no dos inmediatamente. Nada aquí es aproximadamente si un segundo modelo nunca podría
tener un real de fondo *embedding; un modelo que hace coge un *`negative` campo que significa algo,
sin esta página necesitando ser reabierto.
