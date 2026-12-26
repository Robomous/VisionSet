# El trabajador de inferencia es persistente

Estado: **aceptado** ([#871*](https://github.com/Robomous/VisionSet/issues/871)). Implementado y en vigor.

[*`@visionset/browser-inference`](../frontend/browser-inference.md) Crea **un** trabajador por
*runtime mango y mantiene él de *`createInferenceRuntime()` hasta *`dispose()`. Cada cargado *graph
vidas en aquel trabajador para la totalidad de aquel giró. Esto es el opuesto de la elección
[*`@visionset/media`](../frontend/media.md) marcas, y la diferencia es deliberada más que
*inconsistent.

## Por qué los medios de comunicación rescinde e inferencia  no

Una importación de vídeo es una  mucho tiempo, *self-trabajo contenido. *Mediabunny  el adaptador desova un trabajador, descodifica,
y rescinde - y la terminación es el más barato y más completo *cleanup disponible, porque
nada sobre aquel descodificar vale mantener después.

La inferencia es la otra forma . Todo caro aproximadamente  es estatal aquello existe *entre*
operaciones:

- Un *ONNX *Runtime centenares de costes de la sesión de milisegundos para crear, y los controles compilaron *kernels
  y, en el *WebGPU ruta, recursos de aparato;
- un modelo de segmentación es dos sesiones  - un *encoder y un descodificador - y ambos se tienen que quedar
  cargados;
- refino un puntual está supuesto a *re-corrido sólo el descodificador, contra una imagen *embedding el
  *encoder ya produjo.

Un trabajador que acabado con cada operación  *discard todo tres en cada clic, y la
interacción que valor de sugerencia de navegador de marcas que tiene - un segundo aterrizaje de punto en decenas de
milisegundos más que segundos - no existiría. Así que el trabajador *outlives la operación, y
el coste es que la disposición es ahora algo el *runtime tiene que coger derecho más que algo
la terminación hace para libre.

## Qué que costes, y quién lo paga

La persistencia significa la obra pendiente existe en momentos la visita no controla, así que el *runtime
posee tres obligaciones un por-trabajador de operación nunca tiene:

- **Cada petición asíncrona lleva una operación *id**, y una respuesta es *routed por mirar que
  *id arriba en una mesa de operaciones pendientes;
- **una respuesta cuyo *id no es en aquella mesa está caída, silenciosamente.** Aquella regla sola es lo que  anulación
  de marcas, poste y respuestas tardíos-tráfico de disposición seguro -  hay ningún segundo guardia, porque
  cada cual de ellos es la misma situación visto de un ángulo diferente;
- **la disposición resuelve todo.** Las operaciones excepcionales rehusan más que colgar, y nada
  puede resolver después;
- **un fallo el trabajador no puede volver de tiene que ser terminal, no sólo informó.** Un trabajador
  que acabado con la operación podría dejar su inicio de visita encima con un fresco uno por construcción;
  un trabajador persistente que falló silenciosamente *mid-vida y mantuvo aceptar la obra nueva colgaría cada
  visita más tardía en cambio. Un canal-accidente de nivel o un *`configure` el fallo mueve el *runtime a un
  estado fallado permanente: todo pendiente rehusa con él, y cada más tardío *`loadGraph()` y
  *`run()` rehusa con el mismo error inmediatamente, sin tocar el trabajador otra vez. *`ready()`
  Es el cosa él  no *retract, porque *`ready()` respuestas qué inicialización decidida
  más que si el *runtime es utilizable ahora;
- **el trabajador está parado exactamente una vez.** Disposición, un accidente de canal y un fallo de configuración
  todos acaban en un trabajador parado, y cualesquier dos de ellos pueden pasar en cualquier orden - tan *whichever
  llega primero lo para y el resto  nada, más que cada ser confió en para saber lo que
  el otros ya hicieron;
- **anulación *bookkeeping tener que no *outlive la operación  nombra.** Operación *ids es *minted
  una vez y nunca *reused para la vida de un trabajador persistente, así que cualquier récord mantuvo pasado su
  operación está mantenida para siempre. Dos reglas lo ataron: un *`cancel` está recordado sólo mientras el trabajador
  todavía posee que *id - cuál es lo que  marcas el hilo principal  *`cancel` corriendo un *`result` lo
  ya envió un no-*op - y cada manera fuera de una operación, éxito y fallo igualmente, cae
  que *id de ambos sus récords.

## Una operación *id no es un serial de sugerencia

Ambos existen.  Miran igualmente y no son intercambiables.

| | Protege | Vidas en | Abarca |
| --- | --- | --- | --- |
| *Runtime operación *id | **encaminamiento** - que una promesa resuelve con su respuesta propia | *`@visionset/browser-inference` | una petición de trabajador |
| editor de | **serial de la Sugerencia estatal** - que un *stale la respuesta puede no *overwrite un más nuevo uno encima pantalla | *`@visionset/annotator` la sesión declara | uno editando sesión |

Un perfectamente *routed la respuesta todavía puede ser *stale encima pantalla: el usuario *clicked otra vez mientras  era en
vuelo, y el *runtime tiene ninguna manera de saber aquello. Colapsando el dos significaría cualquiera el *runtime
estado de editor de la lectura o el editor que confía en el transporte para tener opiniones aproximadamente frescura, y
ambos son mal. Ve [pidiendo no es *sending](asking-is-not-sending.md) para la frontera el serial
sienta detrás.

## El marco de estancias del envase-libre

*`@visionset/browser-inference` Depende en ningún *VisionSet envase - no
[*`ui-core`](../frontend/ui-core.md), no *`annotator`, no *`media` - y en ningún marco. No implementa
****  *`VisionSetBrowserInferenceRuntime`, el puerto
[*`ui-core` *declares](browser-inference-is-host-injected.md), y la omisión es el punto :
aquella interfaz es *`ui-core` es, así que implementándolo aquí haría el *runtime depender en el
envase que está supuesto para ser inyectado *con* *runtimes. Un anfitrión aquello tiene ambos adapta uno al
otro; aquello es lo que  un anfitrión es para.

## Qué esto prohíbe

- Rescindiendo el trabajador entre operaciones, o desovando un por operación;
- resolviendo una promesa encima cualquier cosa otro que un *id partido;
- un *`cancel` que hojas su visita esperando al trabajador para reconocerlo;
- un trabajador automático retoma después de un fallo terminal, silencioso o *otherwise;
- un trabajador-récord de anulación del lado que *outlives la operación  nombra;
- *reusing el serial de sugerencia como identificador de transporte, o el revés;
- una dependencia de este envase en *`@visionset/ui-core`, *`@visionset/annotator` o un *UI
  marco;
- construyendo el trabajador de una serie, un *`blob:` *URL o cualquier cosa más el contenido de un anfitrión-póliza
  de seguridad está titulada para rechazar.

## Qué tendría que cambiar a *revisit lo

Evidencia que las sesiones son baratas de recrear - un *runtime aquello compila en milisegundosdedígito
solo, o un modelo bastante pequeño que *reloading  es libre. Hasta entonces, la cosa cara
es el estado , y las necesidades estatales a algún lugar para vivir.
