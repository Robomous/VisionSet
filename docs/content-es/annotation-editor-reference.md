# Referencia del editor de anotaciones

Continuación de la [guía principal](annotations.md).

## El adaptador React y lo que significa "integrable"

`<AnnotatorCanvas>` es el primer renderizador sobre el motor sin cabeza, y todo React
que existe en `@visionset/annotator`. Se necesita una tienda, una fotografía y una clase activa, y
devuelve devoluciones de llamada:

```tsx
const store = useAnnotatorStore({ asset, schema, annotations });   // what the API returned
<AnnotatorCanvas
  store={store}
  imageSrc={url}
  activeClass={activeClass}
  onActivateClass={setActiveClass}
  onAnnotationsChange={(document) => …}
/>
```

Sin HTTP, sin enrutamiento, sin recuperación y sin Chrome. La paleta de clases, los botones de deshacer, la etiqueta
El panel y la hoja de acceso directo en `frontend/app/src/demo/` están todos fuera del paquete. Eso es
lo que hace que el lienzo sea incrustable en lugar de una pequeña aplicación: un producto cambia su propio estilo
paleta y nunca bifurca al anotador para hacerlo.

La tienda es un accesorio, no algo que el lienzo construye, por lo que los controles de un host leen exactamente la
Indique los dibujos del lienzo. Tampoco hay deliberadamente ningún accesorio `asset` o `schema`: un
`AnnotationDocument` ya incluye ambos, y una segunda copia es una segunda ortografía libre de desviarse.
Lo que no lleva el documento son los píxeles, que es precisamente para lo que sirve `imageSrc`.

La imagen se presenta según el ancho y alto del descriptor, nunca en su propio `naturalWidth`.
Es decir, [`get_asset_image`](mcp.md) encuentra una capa: el descriptor es el marco en el que
Las coordenadas viven y una imagen cuyo tamaño natural no coincide es una vista previa. Entrega uno y
cada anotación es individualmente plausible y uniformemente errónea.

### ¿A quién pertenece la transformación?

El adaptador, íntegramente. `geometry/tolerance.ts` es el único módulo dentro de `src/core/` al que se le permite
nombre un zoom, por lo que la transformación de pantalla↔imagen vive en `adapters/viewport.ts` - aritmética pura, no
DOM, sin React y, por lo tanto, probado unitariamente sin un navegador:

```
screenToImage(v, x, y) = [ (x - v.panX) / v.zoom, (y - v.panY) / v.zoom ]
```

El `<svg>` se presenta en el tamaño nativo del activo dentro de un envoltorio que lleva
`translate(pan) scale(zoom)`, por lo que una unidad de usuario SVG es un píxel de activo y no hay nada en la pintura
La ruta convierte cualquier cosa. El corolario es la trampa: un trazo de 2 píxeles escrito como `2` son dos activos
píxeles (un cabello a 8× y una losa al 10%), por lo que pasa cada grosor, radio y tamaño de fuente.
`screenPx(px, zoom)`. El hallazgo de tolerancia del n.° 41 apunta al dibujo en lugar de a la prueba de acierto.

`mod+0` se vuelve a colocar y el adaptador lo intercepta en lugar de reenviarlo, porque el zoom está
el del adaptador: es la única fila del puerto `InputHost` que no es un paso.

### Un modelo de entrada, y la mayor parte es una rama de rueda de dos líneas de largo

Una panorámica solía tener exactamente una ortografía, un arrastre con el botón central o secundario. Un trackpad no tiene
segundo botón, un bolígrafo no tiene ninguno y un dedo tampoco, por lo que en una computadora portátil no había ningún gesto que
Movió la imagen en absoluto, mientras que el gesto que la gente realmente hace, un desplazamiento con dos dedos, hizo zoom.

Toda esa solución es en qué lado de una rama cae un evento de rueda:

| El evento | Lo que significa |
| --- | --- |
| `ctrlKey` o `metaKey` retenido | zoom, anclado en el cursor |
| desnudo y con forma de muesca de rueda | zoom, anclado en el cursor |
| desnudo, cualquier otra cosa | giro, ambos ejes |

La primera fila sirve para cuatro dispositivos, porque `ctrlKey` en un evento de rueda es la forma en que un navegador informa un
Pellizco del trackpad: tanto en macOS como en un panel táctil de precisión de Windows, sin API de gestos
involucrado, y `Ctrl`/`Cmd`+rueda es la convención para hacer zoom con el mouse. llegan los dos
de manera idéntica, por lo que se responden de manera idéntica.

Un evento simple es respondido por dispositivo, y esa es la segunda pregunta. Los dos dispositivos quieren
cosas opuestas del mismo evento: un desplazamiento con dos dedos es cómo alguien se mueve alrededor de un lienzo, y
una muesca de rueda es la forma en que cualquiera hace zoom. #576 le dio todo el evento al trackpad, que es lo que hizo
un trackpad funcional en lugar de una sutileza en la parte superior, y que eliminó el zoom del mouse. el
La prueba del dispositivo devuelve la muesca y deja el desplazamiento en paz.

`isMouseWheel` es esa prueba y es la única heurística en el modelo de navegación, porque no
El navegador dice qué dispositivo envió un evento de rueda. Lee tres señales y ninguna de ellas es
`deltaY`, que acelera el sistema operativo y que se superpone completamente entre ambos:

- un `deltaMode` que no sea píxeles es una rueda discreta y nada más informa líneas o páginas -
  este es el mouse de Firefox;
- cualquier cosa que esté de lado es una voluta, porque una rueda tiene un eje;
- en caso contrario, un número entero de muescas `wheelDelta`. Chrome cuantifica una rueda discreta en unidades de
  120 por mucho que aceleró `deltaY` y calcula un dispositivo preciso como `-3 * deltaY`,
  que aterriza en un múltiplo de 120 sólo cuando el pergamino viajó un múltiplo exacto de
  40 píxeles.

Cada caso incierto responde "trackpad". Un trackpad que hace zoom cuando se le pide que se desplace es
Se solucionó el error #576, mientras que un mouse esto disminuye (un Magic Mouse informa como un dispositivo preciso)
todavía hace zoom con el modificador, con `-`/`+` del widget y con `mod+0` para reajustar. El costo de
equivocarse es una muesca perdida dentro de un movimiento duro, nunca un dispositivo sin ningún gesto.

### La clase de dispositivo que ningún evento puede nombrar y cómo se rompe el empate

Hay una clase entera que disminuye permanentemente y no marginalmente, y el costo allí es
No es un notch perdido: es un ratón sin zoom. Una rueda de alta resolución: cada Logitech MX
Master, las ruedas de Microsoft y una proporción cada vez mayor de todo lo demás: informa una fracción de un
retén por evento en lugar de uno completo. Nunca llega un múltiplo de 120, por lo que la tercera señal tiene
ningún caso que se dispare alguna vez, y la rueda gira para siempre.

La solución tentadora es una cuarta señal del evento, y no existe tal señal. propio de linux
La especificación para el eje sobre el que estos dispositivos informan disminuye para limitar la fracción - "la API no
No especifique la fracción más pequeña que admite una rueda" - y no es necesario alinear un valor acumulado
con múltiplo de 120 tampoco. Un trackpad informa fracciones del mismo tamaño, sobre el mismo eje,
en el mismo `deltaMode`. En el nivel que los describe un evento de una sola rueda, los dos son iguales.
evento.

Entonces el modelo deja de interrogar el evento y pregunta qué dispositivo está sobre el escritorio. Se supone un
ratón y hace que el trackpad demuestre su valía, en lo único que ninguna rueda puede falsificar: viajar en ambos
ejes a la vez. `isPreciseDevice` es esa evidencia, y "de inmediato" es la regla completa. una vertical
la rueda informa `deltaX === 0` siempre; uno horizontal: una rueda de inclinación o la rueda de pulgar cada MX
El maestro lleva como `REL_HWHEEL`: informa `deltaY === 0` siempre. Cada uno es un eje a la vez, porque
cada uno es una rueda física. Dos dedos no lo son, y un gesto a la deriva pone un componente en ambos.
ejes en el mismo evento. Leer solo `deltaX` condenaría a un mouse por un empujón con su propio pulgar
rueda y quitarle el zoom para siempre.

Cuando se le pregunta sobre un evento, la evidencia es débil: el evento individual de un trackpad bien puede ser totalmente vertical.
pero sólo apunta en una dirección, por lo que verlo una vez es concluyente y nunca verlo es lo que
parece el ratón.

La carga de la prueba se sitúa de esta manera porque los dos errores no son del mismo tamaño. Adivina
"mouse" incorrectamente y un trackpad hace zoom para realizar el único gesto necesario para desviarse, después de lo cual se
correcto para siempre. Adivina mal "trackpad" y un mouse nunca hace zoom, porque una rueda no emite
evidencia que alguna vez podría revertir la suposición: ese es el defecto que se está solucionando aquí, y es
ilimitado. Un error recuperable supera a uno irrecuperable, por lo que se toma el recuperable.

El avistamiento se escribe más que se vuelve a derivar: el lienzo lo informa a través de
`onPreciseDevice` y el host lo almacena en `visionset.prefs.annotator.precise-device`; esto
navegador, no el espacio de trabajo, porque describe el hardware del escritorio. Un trackpad por lo tanto
gasta como máximo un gesto haciendo zoom, una vez, siempre.

Se pregunta `isMouseWheel` primero y supera el avistamiento, que es lo que sirve para llevar una computadora portátil
ambos: una vez que se ha visto su trackpad, un mouse externo que informa muescas completas todavía hace zoom. un
El mouse de alta resolución al lado de un trackpad es el único arreglo que nada aquí separa, porque
ese es precisamente el caso en el que los dos dispositivos envían el mismo evento.

Deliberadamente no hay configuración. Un borrador anterior de esto incluía uno: un control de tres vías en
el widget de zoom - y fue superficial para un caso que la inferencia ya cubre: existió sólo mientras
el valor predeterminado era incorrecto.

Lo que `ctrlKey` ya no puede hacer es distinguir un pellizco de la rueda del mouse, ya que ahora lo configuran ambas.
`wheelZoomFactor` los diferencia por magnitud: una muesca es un valor cuantificado grande -
120 píxeles, tres líneas, una página, y un pellizco es un flujo de pequeñas líneas continuas, por lo que un
El umbral de 40 años se sitúa en una brecha más que en una distribución. Equivocarse cuesta un gesto
que se acerca demasiado rápidamente, nunca una respuesta incorrecta. La suavidad en el lado de la rueda se deriva más bien
que elegido - `120 / ln(1.25)` es aproximadamente 538 - pero mantiene esa identidad sólo cuando hay un retén
también 120 píxeles de ancho, lo cual es cierto para una rueda de baja resolución en algunos sistemas y de nada
más. En su lugar, una rueda desnuda se cuenta en los retenes, porque `wheelDeltaY` lleva la que
unidad independiente del dispositivo hay: 120 es un retén, por convención cada conductor de rueda está construido
a, y una rueda de alta resolución informa una fracción de 120 por una fracción de retén.
`detentZoomFactor` eleva `ZOOM_STEP` a esa fracción, por lo que un retén es una pulsación de `+`
botón en cada dispositivo: una rueda de alta resolución que informa 53 píxeles por retén y macOS
acelerando `deltaY` por lo que el mismo retén vale un número diferente de píxeles dependiendo de cómo
rápido se giró. La aceleración aterriza en `deltaY` y nunca en el conteo de ticks, que es lo que
hace que el conde sea inmune a él. `ZOOM_STEP` es del anotador y el host lo importa para su `+`
y `-`, por lo que la identidad es una constante en lugar de un reclamo en un comentario. La ruta de los píxeles permanece
para un pellizco, que no tiene retenes para contar, y para un navegador que no informa `wheelDelta` para ellos
estar dentro.

La división se realiza solo cuando la pregunta es real. Existe porque se mantiene `ctrl`/`cmd`
hace un pellizco y una rueda llega idéntica, y entonces lo único que queda es el tamaño. Un evento desnudo es
nunca en esa posición - alcanza un zoom solo una vez que el dispositivo ha sido juzgado como un mouse -
entonces `wheelZoomFactor` toma `mayBePinch` y el camino desnudo pasa por `false`. Poniendo un evento desnudo
De todos modos, a través de la división había un defecto mesurado más que de orden: una rueda de alta resolución
envía fracciones de 6 a 13 píxeles de un retén, cada una cae por debajo del umbral de 40 píxeles y todo
El gesto se amplía en la curva de pellizco. Medido en un navegador con una suavidad de 103 donde era 538
previsto: 5,4 veces la tasa diseñada, que es lo que se siente.

El resto del modelo son más grafías de los mismos dos verbos.

- `Space` retenido es la mano mientras esté abajo. No puede ser una fila del registro: una
  La pulsación de tecla es presionar y esto es mantener presionado, por lo que es una sustitución del adaptador y se borra
  desenfoque y al presionar tecla, porque su lanzamiento aterriza en lo que sea que tomó el foco y nunca aquí.
- La herramienta manual, `h`, es la persistente. No es un quinto `Tool`: `tool.ts` deriva la herramienta
  de la clase activa y no almacena nada, por lo que el modo es del host y llega como `panTool`,
  cuál es el arreglo que la herramienta de sugerencia ya estableció. Mientras está puesto, el lienzo
  no ofrece nada más: `pointing` es `hover` con la mano pasada sobre él, y ambos lectores de un
  pase el cursor (las guías de posibilidades y de dibujo) a través de él, de modo que no se encienda ninguna empuñadura y no
  se dibuja la mira. Eso no es orden. `handlePointerDown` responde a la siguiente pulsación con un paneo
  antes de que la máquina o la rama sugerida lo escuche, por lo que se ofrece un agarre iluminado y una mira
  esa prensa no puede mantener. Aplicando el modo solo al cursor, que es donde comenzó,
  lo convirtió en un cursor en lugar de un modo, y dejó dos sitios de renderizado para recordarlo, que son dos
  más de lo que debería tener un modo.
- Dos punteros táctiles son un gesto independientemente de la herramienta que esté armada. `pinchBetween` responde una escala
  sobre un centroide viajero: un gesto y no dos, porque un pellizco que también se desplaza es uno
  cosa y responderla como un zoom seguido de una panorámica hace que la imagen salte entre ellos. el
  El gesto sobrevive a sus dos contactos y se borra cuando se levanta el último dedo, que es lo que
  evita que el superviviente de cada pellizco sea ascendido a un lastre que nadie pidió.

La bandeja no primaria está intacta y sigue siendo incondicional, por el motivo que se explica a continuación: a
La panorámica condicional es impredecible y en macOS Ctrl-clic es una pulsación secundaria. La mano es una
segunda rama al lado, tomada en una prensa primaria, y se encuentra antes de la selección de solo lectura -
alguien que navega por un lote que quizás no edite es quien más necesita realizar una panorámica.

Toda la aritmética está en `adapters/viewport.ts` al lado de la transformación, por lo que se prueba unitariamente.
sin navegador: `normalizedWheel` pliega `deltaMode`, `wheelZoomFactor` lleva la suavidad
dividido, `isMouseWheel` responde al dispositivo, `pinchBetween` responde al caso de dos dedos y
`zoomAbout` y `panBy` ya estaban allí. `AnnotatorCanvas` contiene solo las ramas. que ninguna unidad
prueba puede alcanzar - que un navegador realmente entrega estos eventos - es `e2e/touch.spec.ts` y la rueda
escenarios, que impulsan las propias aportaciones de Chromium en lugar de construir eventos.

Esta división es especialmente pesada para la prueba del dispositivo, ya que un paquete de navegador sólo puede
llegar a la mitad: La rueda sintética de CDP informa que `wheelDeltaY` es ±120, independientemente de lo que diga `deltaY` -
medidos, 7, 12 y 40 llegan todos como -120, por lo que Playwright puede deletrear una muesca del mouse y un lado
desplazamiento, y no tiene ninguna ortografía para el vertical de un trackpad. Las pruebas unitarias son las que cubren la
resto, y `demo.spec.ts` lo dice donde un lector buscaría de otro modo.

### Arrastrar vuelve a pintar una capa

`AnnotatorStore.stage` deja el documento confirmado intacto y mueve sólo la vista previa, que
es lo que permite que la capa de anotación comprometida permanezca quieta durante todo un gesto: está `memo` en
`(document, selection, skipId, hotId, zoom)`, y ninguno de ellos se mueve mientras el puntero lo hace.
`skipId` es un `string | null` y `hotId` es un `string` por esa razón: un recién asignado
`Set`, o el objeto objetivo `Affordance.hot`, sería un nuevo accesorio en cada movimiento del puntero y
derrotar el rescate antes de que se consultara a `memo`.

Medido en la página de demostración con doce cuadros, arrastrando uno a través de treinta movimientos de puntero: 1 DOM
mutación en la capa comprometida y 601 en la capa transitoria, más una más en la capa comprometida
capa en el lanzamiento. La capa comprometida muta dos veces por gesto: una vez cuando la forma arrastrada
lo deja, una vez cuando regresa, y nada en el medio.

React Compiler no está instalado en ninguna parte de este repositorio y el anotador se envía como salida `tsc`
que un paso del compilador en una aplicación consumidora nunca podría alcanzar, por lo que esas llamadas `memo`/`useMemo` son
soporte de carga en lugar de decoración.

### Nada dibujado es un objetivo de impacto, y eso no es una elección de estilo.

`resolveTarget` es la única prueba de acierto y no se puede detectar nada entre la superficie de entrada y los píxeles.
presionado. Sin esa regla, todo el teclado deja de funcionar silenciosamente después de que se cierra un polígono.
al hacer clic en su primer vértice: la forma es el objetivo del golpe de la prensa, React 19 arroja eventos discretos
sincrónicamente para que la confirmación lo elimine durante el evento, y la corrección del propio enfoque del navegador para
`mousedown` luego resuelve un nodo desconectado, no encuentra nada y mueve el foco a `<body>`. No
El error se informa en cualquier lugar.

v1 no podría haber tenido esta solución: sus formas llevaban los controladores de puntero, por lo que hubo que golpearlos
objetivos. Una prueba de impacto sin cabeza es lo que hace posible una capa de renderizado inerte en primer lugar.

### La superficie de entrada es el panel, no la imagen

Los controladores de puntero solían ubicarse en `<svg>`, que está dispuesto en `asset.width ×
asset.height`, por lo que `<svg>` era el rectángulo de la imagen y la región comprobable era exactamente
el activo. Todo alrededor de la imagen estaba muerto (#186): no se podía controlar el límite.
agarrado, no se pudo seleccionar una forma por la parte que sobresale, y al presionar el
el sonido envolvente no borró la selección como lo hace una prensa sobre un lienzo vacío.

Eso nunca fue un problema de geometría. `screenToImage` no tiene abrazadera, `resolveTarget` funciona en negativo
coordenadas, y la conversión ya lee el rectángulo del panel, por lo que mover los controladores hacia arriba
El elemento no cambió ninguna aritmética en absoluto. El panel también abarca toda la ventana gráfica y es un `<div>` no
commit se separa, lo que lo convierte en un host estrictamente más seguro para la regla de enfoque que `<svg>`.

La geometría del `<svg>` no se modifica deliberadamente: `e2e/_frame.ts` lee su `boundingBox()` como
el recurso recto en la pantalla, plegando el zoom, la panorámica, el panel recto y el margen del cuerpo en uno
medición, y cada escenario de la suite convierte coordenadas a través de ella.

Se midió qué declaración evita que una forma sea un objetivo de impacto, y no es lo obvio.
one. `pointer-events` se hereda, por lo que el elemento inerte superior debajo del panel decide
todo lo que aparece a continuación: el contenedor de transformación. Contra `e2e/surround.spec.ts`: eliminando el
`none` del contenedor falla en el escenario; eliminar el `<svg>` por sí solo no cambia nada; eliminando
Los cambios de `AnnotationLayer` tampoco, aunque esa misma eliminación reprodujo el error de enfoque
cuando `<svg>` era la superficie viva. Las declaraciones redundantes quedan como defensa en profundidad,
pero hoy sólo uno de ellos soporta carga.

### Ejecutando la demostración

```
pnpm --filter @visionset/annotator build && pnpm --filter @visionset/app dev
```

El anotador construye primero, deliberadamente: la aplicación resuelve `@visionset/annotator` a través de su
`dist/`, por lo que un cambio no creado es simplemente invisible en el navegador en lugar de un error de compilación.
La imagen de muestra es un URI SVG `data:` generado en código; los medios del dispositivo nunca se confirman aquí,
y sus gobernantes son los que hacen que una transformación incorrecta sea visible a simple vista.

## El contrato conductual

Dos suites, y la división no es por velocidad.

`pnpm --filter @visionset/annotator test`: más de novecientos casos vitest en todo
treinta y tantos archivos y no necesitan DOM porque el motor no puede tener uno. la suite
se ejecuta en mucho menos de un segundo, lo cual es una propiedad del límite en lugar de
del número de pruebas: no hay jsdom para construir, ni archivo de instalación, ni configuración de vitest en
todos. Las cosas que terminarían con eso son agregar un entorno de navegador, agregar jsdom o
agregar un archivo de configuración, no agregar más pruebas. Si alguna vez es necesario aumentar el presupuesto, diga cuál
de los tres lo compró.

`pnpm --filter @visionset/app e2e`: un par de cientos de escenarios de Dramaturgo en uno
chromium, sobre la página de demostración y sobre el producto contra una API cortada. existen para
la mitad de una prueba unitaria estructuralmente no puede alcanzar: si un navegador ofrece una prensa real
a un elemento que todavía mantiene el foco, y cómo se comporta un diseño cuando jsdom informa cada
elemento como 0×0. `perf.spec.ts` es el puñado que cuenta el trabajo en lugar de afirmar
comportamiento: consulte [La prueba comparativa de rendimiento ](#the-performance-benchmark).

### Lo que el puerto retuvo y lo que no pudo

v1 envió cuatro especificaciones de anotaciones, 825 líneas. No se transcriben, porque más
Más de la mitad de ellos describen cosas que esta versión no hace.

| especificaciones v1 | LOC | Disposición |
| --- | --- | --- |
| `polygon-tool.spec.ts` | 233 | Portado, los siete escenarios, uno de ellos invertido, ver más abajo |
| `annotation-redesign.spec.ts` | 129 | Uno de los seis portados. Los otros cinco son el enrutamiento v1 y Chrome: una lista por lotes, un enlace `Annotate`, una barra lateral, un selector de imágenes y un botón Atrás. La demostración no tiene enrutador ni backend; estos describen la superficie de un producto que construye M5, no un comportamiento que se mueve |
| `polyline-tool.spec.ts` | 257 | Portado por #342, como `e2e/polyline.spec.ts`. Estaba fuera de alcance en el n.° 48 porque `polyline` no tenía una variante de `Geometry`, y fuera de alcance nuevamente después del n.° 223 por una razón más específica: controla una herramienta de dibujo y no había ninguna. #342 envió la herramienta. Puerto de seis de sus siete escenarios; el séptimo afirma una barra de recuento de puntos flotantes que este producto no tiene, y el recuento de puntos se encuentra en el panel Anotaciones |
| `lane-export.spec.ts` | 206 | Reemplazado en lugar de portado. #223 obtuvo los formatos de carril como complementos `visionset.formats`, y se prueban donde están los otros exportadores: `tests/formats/test_lanes.py` porta las 53 pruebas unitarias de v1, y `test_report_agreement.py` verifica el informe de cada uno con los bytes que escribió. La especificación de v1 impulsó puntos finales de exportación HTTP por elemento que no tienen contraparte aquí |

La sexta clase de la demostración, `pose`, es ese estado que se hace visible: se declara `keypoints`,
`toolFor` responde `select` y un escenario afirma que activarlo no genera nada. El núcleo y el
Desde entonces, el anotador ha adquirido la geometría y su herramienta; la clase de demostración permanece porque el lienzo de exhibición no tiene ninguna capa de pose.
`centerline` mantuvo el rol dos veces y lo perdió dos veces: #223 lo convirtió en una geometría transportable con
sin herramienta de dibujo, y el n.° 342 le dio la herramienta. El papel pasó a una clase genuinamente todavía en
esa posición en lugar de ser eliminado junto con el caso, porque un esquema realmente puede ser
en él y la demostración existe para mostrar los estados.

### El único lugar donde el puerto afirma lo contrario de v1

v1: al hacer clic en un vértice y presionar Eliminar se elimina ese vértice, y dado que 3 − 1 = 2 es
por debajo del mínimo, todo el triángulo desaparece. #44 respondió la misma pregunta que el otro
manera - `removePolygonVertex` devuelve `null` en `MIN_POLYGON_POINTS`, `deleteVertex` lo hace
nada y el polígono sobrevive. Destruyendo una forma en la que alguien colocó tres clics
porque apuntaron a un vértice es un castigo por un error tipográfico, y `Delete` en la selección
está a una llave de distancia. Dos escenarios lo sostienen: el rechazo en un triángulo y la eliminación en un
cuadrilátero - porque una negativa sin ningún hermano que trabaje es indistinguible de una
ruta de código muerto.

### Dos comportamientos del motor no tienen ruta de adaptador y el punto 129 resolvió qué hacer

Encontrado escribiendo el puerto. `AnnotatorCanvas.handlePointerDown` responde todos
prensa no primaria con un plato y regresa antes de que se le indique a la máquina, cuál es el
adaptador que cumple con el contrato de `state.ts` de que una bandeja no reenvía nada. dos
Por lo tanto, las filas de la tabla de interacción son inaccesibles mediante ese gesto en un navegador.

El plato se queda. La alternativa: avanzar la prensa y el plato sólo cuando la máquina
no lo consumió - pierde dos veces. Una panorámica condicional es impredecible: arrastre hacia la derecha
se desplazaría sobre un lienzo vacío y no sobre un vértice, por lo que si el gesto funciona
Depende de dónde estén los vértices. Y en macOS ctrl-clic es un
presione secundaria , por lo que enrutarlo haría que un clic de Ctrl aumentara ambas grafías de
la eliminación del vértice: el error propio de la v1, que #44 cerró deliberadamente y
`machine.test.ts` todavía protege.

El número 576 no debilitó esto. La mano es una segunda rama junto a la incondicional,
tomado en una pulsación principal mientras el modo está activado, por lo que ambos no reenvían nada y
ninguno de los dos está condicionado a lo que habría hecho la máquina. Lo que cambia es sólo
que ahora se puede tragar una prensa por una razón que la persona eligió - que es la
diferencia entre un gesto que funciona en todas partes y uno que funciona donde el
los vértices no lo son.

Entonces, lo que cuesta cada capacidad es diferente:

- La eliminación del vértice no cuesta nada. El modificador de alternancia llega a la misma llamada;
  sólo el gesto de v1 desapareció.
- La recuperación del polígono no tenía ninguna otra ortografía y `mod+z` no puede publicarse.
  porque un polígono pendiente no está en el registro de comandos. Entonces obtuvo uno: `Backspace`
  ahora genera una intención `take-back-point`, que solo responde `drawing-polygon`.

Eso liberó un acorde en lugar de inventarlo: `delete` y `backspace` solían significar
lo mismo, y la división es la convencional: `Delete` elimina una cosa,
`Backspace` recupera lo último que hiciste. Cuesta sinonimo y quita
sin capacidad. `adapter-gaps.spec.ts` todavía fija la sartén; `keyboard.spec.ts` mantiene
la división y la devolución.

### Las dos capas de renderizado protegían mitades diferentes, hasta que la superficie se movió

#47 solucionó un error por el cual cerrar un polígono en su primer vértice movía el foco a `<body>` y
Eliminó silenciosamente todos los atajos y colocó `pointer-events: none` en ambas capas `<g>`.
Medido mientras escribía esta suite: no eran redundantes. Restaurando el atributo en
`TransientLayer` por sí solo reprodujo exactamente el error original y falló en un escenario:
el vértice presionado pertenece al polígono que aún se está dibujando. Restaurarlo en
`AnnotationLayer` solo dejó ese verde y falló en cinco otros, cada uno de
que presiona sobre una forma comprometida.

#186 eliminó la condición previa en lugar del hallazgo. Con la superficie de entrada movida
fuera de `<svg>` y el contenedor de transformación inerte, la herencia `pointer-events` cubre la
subárbol completo, y ninguna restauración reproduce nada - remedido contra el
conjunto completo, cada uno deja 90 de 90 verde. La conclusión anterior no está refutada; eso
describió un diseño que ya no existe. Las capas mantienen sus atributos porque
son los que aún se mantendrían si se eliminaran los envoltorios, pero el escenario que falla
cuando el guardia va es el de `surround.spec.ts`, y lo que nombra es el contenedor.

### Ningún escenario espera un reloj

Las especificaciones de v1 se basan en `waitForTimeout` entre gestos, porque no hay nada en su página.
expuso un estado asentado. Esta demostración publica `counts` y `wire`, y descargas de React 19
eventos discretos de forma sincrónica, por lo que cada aserción es web-first o `expect.poll`.
`tests/scripts/e2e_discipline.test.mjs` lo mantiene, sobre `e2e/` y `bench/`. cuando un
dormir parece necesario, la demostración ha dejado de exponer el estado que necesita el escenario y
la solución es `data-testid`.

### Ejecutándolo

```
pnpm --filter @visionset/app e2e
```

La configuración inicia su propio servidor: en 5273 en la caja principal y en CI, y en un
puerto derivado de la propia ruta del árbol de trabajo en un árbol de trabajo vinculado, por lo que dos de ellos pueden ejecutarse
esta suite a la vez (#346; `frontend/app/e2e-ports.ts` argumenta la derivación, y cada
ejecutar imprime el número que resolvió). Never vite's 5173, que es la primera ejecución de esta suite.
Lo encontré ya sostenido por una pila no relacionada y condujo por doce escenarios antes de fallar.
Primero construye el anotador, deliberadamente: la aplicación resuelve
`@visionset/annotator` a `dist/`, por lo que un motor no construido es invisible en lugar de un
error de compilación. `reuseExistingServer` omite la reconstrucción local, si la demostración se comporta bien
como en una versión anterior, elimine el servidor de desarrollo que ya tenía abierto.

## El punto de referencia de rendimiento

El criterio de salida de M4 termina "a 60 fps con más de 200 anotaciones", y hasta el n.° 49 no había nada
lo midió. La respuesta es sí, con aproximadamente diez veces más espacio libre para un arrastre - y
un gesto, el zoom, que es O(anotaciones) por construcción y es donde el techo
aparecerá primero.

### La escena

`?scene=bench` en la página de demostración. `src/demo/benchScene.ts` compila 200 bboxes y 20
polígonos de 32 vértices (220 anotaciones y 640 vértices) en un recurso de 3840x2160,
cada coordenada de un PRNG sembrado para que la escena sea idéntica en todas las máquinas. el
la imagen es un ráster generado en `<canvas>` durante la carga y entregado como una URL de blob: no
Los medios del dispositivo se comprometen aquí más que en `tests/fixtures/media.py`, y un mapa de bits
es lo que un compositor realmente tiene que volver a rasterizar cuando el escenario hace zoom, lo que un vector
la imagen subestima.

La página es `BenchmarkHost`, no `AnnotatorDemo`, y la diferencia es un panel: el
`<pre data-testid="wire">` de demostración ejecuta `JSON.stringify` sobre cada anotación en cada
cambio de instantánea, y arrastrar invalida la instantánea en cada movimiento del puntero. Ese es el
la superficie de depuración del host, no el motor, por lo que se omite y luego se le asigna un precio por fila
eso lo devuelve (`?scene=bench&chrome=wire`).

### Dos instrumentos, y ninguno reemplaza al otro

| | afirmó | corre | ve |
| --- | --- | --- | --- |
| `e2e/perf.spec.ts` | si | cada solicitud de extracción | DOM escribe por gesto - determinista, independiente del hardware |
| `bench/annotator.bench.ts` | sólo un suelo suelto | `pnpm --filter @visionset/app bench` y envío de CI manual | tiempos de fotograma: la afirmación de 60 fps y cuánto espacio libre queda |

La división es el precedente del número 48: una afirmación de un reloj de pared sobre un corredor compartido falla por
razones que nadie eligió, y la frontera entre ellas se midió en lugar de asumirse.
Se introdujeron deliberadamente tres regresiones y se comparó el escenario de arrastre con cada una de ellas:

| roto a propósito | el escenario de arrastre | atrapado |
| --- | --- | --- |
| `memo(AnnotationLayer, () => false)` | 3 registros, sin cambios | no |
| `committed={snapshot.rendered}` | 3 registros, sin cambios | no |
| `skipId={null}` | 2 registros | si |
| los dos últimos juntos | 80 registros en todos los movimientos | si |

Los dos primeros cuestan volver a renderizar 220 formas en cada movimiento del puntero y escribir nada,
porque la salida de `paintDocument` no cambia y la diferencia de React no encuentra trabajo que hacer. entonces
el mostrador no puede ver un render desperdiciado, y no pretende hacerlo: su garantía es que el
La salida de la capa comprometida es constante a través de un gesto, que es la regresión que
cuesta marcos. El precio de un render que no cambia nada es una cuestión de tiempo.
El tercero es captado por el conteo que va hacia abajo - sin nada omitido, la vista previa nunca
toma la forma, por lo que la eliminación nunca ocurre, razón por la cual se afirma el total
con igualdad y no como un techo.

### Qué se afirma en cada solicitud de extracción

| reclamo | número |
| --- | --- |
| la capa comprometida es un `<g>` por anotación | 220 grupos, 440 elementos: 200 `rect`, 20 `polygon`, no `text`: los nombres son etiquetas, en su propia capa HTML |
| los movimientos de un arrastre no le cuestan nada a la capa comprometida | 0 mutaciones entre los movimientos, a los 4 movimientos y a los 60 |
| ...y todo el gesto es una constante | 3 registros: eliminación, reinserción, relleno al pasar el mouse |
| una panorámica no toca ninguna capa de renderizado | 0 y 0; un estilo de escritura por movimiento en el escenario `<div>` |
| la muesca de una rueda no toca ninguna anotación | 0 discos y 4 en el escenario |
| dibujar un cuadro llega a la capa comprometida una vez | 1 |

Esa fila de ruedas decía 880 (cuatro atributos en cada una de las 220 formas) hasta el número 131. cada
El ancho del trazo, el tamaño de la etiqueta y la elevación de la etiqueta pasaron por `screenPx(…, zoom)`, de modo que un
El trazo de 2 píxeles son dos píxeles de pantalla en cada zoom (hallazgo de tolerancia del n.º 41, apuntado a
renderizado); Por lo tanto, `zoom` fue una entrada para cada forma, `memo` de `AnnotationLayer`.
No se pudo rescatar correctamente y todo el documento se reescribió en cada muesca.

Esos tamaños ahora son propiedades personalizadas de CSS publicadas una vez por etapa.
(`stageScreenSizes` en `Shapes.tsx`), que heredan, por lo que los atributos por forma ya no
mencione el zoom y una muesca cuesta cuatro escrituras de estilo en un elemento en lugar de `4 × n`: el
transformar, los dos anchos de trazo y `--vs-tag-scale`, que dibuja la etiqueta de cada forma en
tamaño de pantalla a partir de un ancla de activo-píxel. El diseño de las etiquetas depende del zoom, por lo que es
ejecutar con el zoom redondeado hacia abajo a un paso de √2 (`layoutZoom` en `tagLayout.ts`): una muesca
dentro de un paso no escribe nada en las etiquetas, y un paso cruzado reescribe solo las etiquetas cuyas
la ubicación cambió: 17 a 33 registros en la escena del banquillo más allá de 1 ×, 740 a 810 en la concurrida
primeros pasos para salir del ataque. Desplazar y arrastrar son O(1) en el documento.

`vector-effect="non-scaling-stroke"`, que propuso el n.° 131, no hace nada aquí, y eso
fue medido en lugar de razonado. Compensa transformaciones hasta SVG
ventana gráfica, mientras que esta etapa escala un HTML antepasado de `<svg>` con un CSS
transformar. Dos rectos idénticos, uno que lleva el atributo y otro que no, pintan lo mismo
ancho en cada zoom: 2,05 px en el zoom 1, 4,05 en 2, 8,05 en 4.

### El 880 era real, y no era lo que costaban los marcos

Esta es la parte que vale la pena leer dos veces, porque la inferencia obvia de la tabla anterior
está mal. Al eliminar las 880 escrituras no se movió ni un solo cuadro de tiempo: el zoom aún
se rompe entre 4x y 10x, al mismo p95 y el mismo recuento de pérdidas.

Tres mediciones, cada una eliminando a un candidato:

| eliminado | zoom p95 @ 10x | puestos |
| --- | --- | --- |
| nada (la compilación enviada) | 83,3 | 68 |
| el renderizado de React (`memo` dado un comparador que ignora `zoom`) | 83,3 | 74 |
| la imagen 4K (`display: none` en `<img>`) | 83,3 | 72 |
| las 220 formas (`display: none` en la capa comprometida) | 66,7 | 65 |
| - el mismo gesto en la pequeña escena de demostración | 16,8 | 1 |

Entonces, ni el DOM escribe, ni el renderizado de React de 220 componentes, ni la imagen 4K son los
costo; y al ocultar cada forma se recupera sólo aproximadamente una quinta parte de ella, sin dejar de perderse la
presupuesto cuatro veces. Lo que queda es el propio ráster del navegador y la composición de una imagen escalada.
etapa, que no funciona con este código base y no funciona con `vector-effect` o un sin escalar
La capa de agarre habría evitado cualquiera de las dos cosas.

La dependencia del tamaño del documento es real: la escena pequeña se acerca perfectamente al mismo tiempo.
acelerador, pero es un costo ráster, no uno de React. El diagnóstico del número 131 nombró las escrituras;
Las escrituras desaparecieron y el techo no se movió.

### El techo es rasterizado, por lo que es un límite más que un error (#228)

Ahí se detuvo la medición y se tomó una decisión: el zoom infinito sirve
nada, por lo que el zoom está limitado. Las tres partes están en
`adapters/viewport.ts`, y cada uno responde una mitad diferente de "¿qué encuentra una persona?"
en la parte inferior del rango".

| | | |
| --- | --- | --- |
| `MAX_ZOOM` | 8 | un píxel de activo como un bloque de ocho píxeles |
| `PIXELATED_ABOVE_ZOOM` | 4 | más allá de esto, la capa de imagen representa `image-rendering: pixelated` |
| `atZoomCeiling` / `atZoomFloor` | - | para que los controles de un host se puedan desactivar con el motivo |

8x es la profundidad más allá de la cual la imagen no tiene nada que mostrar. Un píxel de recurso es
ya hay un bloque de ocho píxeles; ampliar aún más produce bloques más grandes del mismo
datos, y ninguna arquitectura de renderizado cambia eso: es la propia cuadrícula de muestreo de la imagen. eso
el ráster del navegador también tiene problemas para entonces es una segunda razón para el mismo número,
no el primario.

Por encima de 4x la imagen se dibuja como píxeles en lugar de suavizarse, y sólo la imagen: el
SVG Chrome no se ve afectado por la regla. El suavizado bilineal está justo donde está la cuadrícula de muestreo.
no es el sujeto, y está mal una vez que alguien ha hecho zoom para mirar píxeles individuales -
inventa gradientes entre ellos, por lo que una ampliación borrosa se lee como una imagen suave donde
blocky uno lee como lo que es. `imageRenderingAt` está estrictamente por encima del umbral, por lo que 4x
Todavía se suaviza.

Ambos límites se indican en la interfaz de usuario, nunca son silenciosos. `−`/`+` de `AnnotationPage` eran simples
botones que permanecían habilitados en los extremos del rango y no hacían nada cuando se presionaban; ellos
ahora lleva `aria-disabled` y una información sobre herramientas que nombra el límite, y la lectura se detiene exactamente en
`800%`. `aria-disabled` y no el atributo nativo, por el motivo de `ToolPalette`: a
`<button>` deshabilitado no toma eventos de puntero, por lo que su información sobre herramientas nunca se abre y el motivo
no se puede leer. Los límites provienen de `@visionset/annotator` en lugar de números en
la página, porque `clampZoom` es lo único que los decide.

La representación vectorial del cromo de anotación se difiere a la órbita de la herramienta de dibujo.
`cf. #342`. Es la palanca restante sobre la nitidez en profundidad, y la precisión del dibujo es la
cosa que justificaría pagar por ello; nada en el ciclo de anotación actual lo hace.

### La línea de base registrada

```
Darwin 25.6.0 x64 · Intel Core i9-9880H @ 2.30GHz · 16 threads · 32 GB
node 24.13.0 · chromium 151.0.7922.34 · production build via vite preview
frame budget 16.67 ms (60fps); a stall is an interval over 25.0 ms

scenario                                  n         cpu   frames   p50     p95     p99     max   stalls
pan                                     220        full      118  16.7    16.7    16.8    16.8        0
zoom (wheel)                            220        full      182  16.7    16.8    33.3   133.3        6
drag one box                            220        full      120  16.7    16.8    16.8    16.8        0
draw a box                              220        full      119  16.7    16.8    16.8    16.8        0
drag one box (control)                    1        full      118  16.7    16.7    16.8    16.8        0
drag one box + wire pane                220        full      118  16.7    16.7    16.8    16.8        0
drag one box                            220   4x slower      121  16.7    16.7    16.8    16.8        0
zoom (wheel)                            220   4x slower      261  16.7    16.8    33.4   150.0       12
drag one box                            220  10x slower      214  16.7    16.8    33.3    33.4        6
zoom (wheel)                            220  10x slower      313  16.7    83.4   100.1   133.4       64
drag one box                            220  20x slower      220  16.7    50.0    50.1    66.7       61
zoom (wheel)                            220  20x slower      268  16.7   200.0   216.7   250.1       92
```

`p50` y `p95` son estables de ejecución a ejecución; la cola no lo es. `stalls` y `max` se mueven un
pocos entre ejecuciones en la misma máquina: la fila de zoom sin aceleración se ha visto en 1 y
en 6, léalos como un orden de magnitud y lea las medianas como el número.

Se cumple el criterio de aceptación 1: panorámica y arrastre manteniendo 60 fps con 220 anotaciones en 4K
activo, sin puestos en absoluto.

Las filas debajo de `full` son las razones por las que vale la pena leer la tabla. Un intervalo de cuadros sin límites
está fijado en la pantalla: informa 16,7 ms si el trabajo utiliza una décima parte del presupuesto
o todo, por lo que por sí solo no puede distinguir una constitución saludable de una que está a punto de fallar,
y una regresión que redujera el margen a la mitad dejaría todos los números idénticos. estrangulamiento
el hilo principal lo convierte en algo que el mismo instrumento puede leer:

- un arrastre todavía mantiene 60 fps a 10 veces más lento y se rompe entre 10x y 20x, por lo que tiene
  aproximadamente un orden de magnitud de espacio libre en esta máquina;
- el zoom se rompe entre 4x y 10x - el primer gesto en desaparecer. Esta línea de base fue
  grabado antes del #131 y se deja como estaba; #131 eliminó las 880 escrituras por muesca y
  estos números no se movieron, que es el hallazgo escrito anteriormente. El techo es
  el ráster del navegador de un escenario escalado, y todavía está donde estaba: el n.° 228 lo aceptó
  como límite y limitó el zoom a 8x en lugar de perseguirlo más.

Primero se creó una métrica de latencia de entrada a fotograma y se descartó: con una entrada por
marco mide en qué parte del marco aterrizó la entrada y reporta debidamente un p95
de 16,3 ms para cada gesto, incluido el control de una anotación.

### Ejecutándolo

```
pnpm --filter @visionset/app bench     # about a minute, one worker, no retries
```

Tres cosas acerca de ese comando son deliberadas y fáciles de equivocar:

- sirve una compilación de producción. `vite dev` ejecuta la compilación de desarrollo de React y
  `StrictMode` invoca dos veces cada renderizado; Los números de allí son de dos a cinco veces.
  pesimista y describe una construcción que nadie envía. `vite preview` soluciona ambos.
- pasa `--base /app/` manualmente. `vite.config.ts` establece la base desde `command`, y
  `vite preview` informa `command` como `"serve"`, por lo que sin él el servidor de vista previa
  responde en `/` mientras que la compilación tiene `/app/assets/…` integrado en su HTML, el respaldo SPA
  devuelve 200 con `index.html` para el script que falta y todos los escenarios fallan
  buscando un lienzo en una página en blanco. Nada de errores.
- nunca reutiliza un servidor existente, en un puerto propio - 5373 en el principal
  checkout, derivado de la ruta del árbol de trabajo en uno vinculado (#346). La construcción es parte de
  lo que se está midiendo.

Y una trampa dentro del arnés, ya que se querrá volver a tener la misma forma: un CDP
`detach()` de la sesión revierte silenciosamente `Emulation.setCPUThrottlingRate`.
El bucle de 8 millones de iteraciones en la página tardó 14,8 ms en reposo, 13,4 ms después de un
acelerar y luego desconectar y 292,4 ms con la sesión abierta. La primera versión de
las filas de altura se separaron y reportaron hermosos números sobre nada.

CI lleva el punto de referencia solo en `workflow_dispatch` (`annotator bench (chromium,
manual)`), que es lo que solicita el n.º 49. Comparar un envío con un envío: un envío compartido
El corredor no es la máquina de arriba.

## El escaparate

La página de demostración en `/` es el escaparate público del anotador, y el número 50 es lo que lo convirtió en uno. eso
es la misma página que impulsa el contrato de comportamiento: la forma no se movió, rediseñada en
contrato visual del producto y dadas las dos piezas del espacio de trabajo de anotación que
No cuesta nada presentarlo.

### ¿Qué hay en él?

| región | lo que prueba |
| --- | --- |
| el lienzo | las tres herramientas, la rueda y el pellizco, zoom, panorámica, deshacer/rehacer, todo el teclado |
| la tira de herramientas flotante | las herramientas que este esquema puede alcanzar y la herramienta derivada que es actualmente |
| la lectura del zoom | escala propia del escenario, reportada a través de `onViewChange` |
| Clases | la tecla de acceso rápido, el color de la clase y la geometría de cada clase declarada |
| Historia | `undoLabel` / `redoLabel` y botones que impulsan el mismo registro que los acordes |
| Etiquetas | la herramienta de clasificación, que es un panel y nunca el lienzo |
| Estado + Qué se salvaría | el documento y la carga útil exacta de `AnnotationCreate` que un host POST |

Cada uno de ellos está fuera de `@visionset/annotator`. El lienzo necesita una tienda, un
imagen y una clase activa y devuelve devoluciones de llamadas; no recupera nada, no encamina nada,
y no posee ninguna interfaz de usuario que un producto quisiera cambiar de estilo. Ese es el contrato incorporable, y el
La demostración es lo que lo mantiene honesto: un control que el paquete tuviera que poseer tendría que ser
Se construiría aquí primero y no encajaría.

### Una tira de herramientas sobre una herramienta que no existe

`core/interaction/tool.ts` es enfático: la herramienta deriva de la clase activa y
nunca almacenado. v1 almacenó ambos y utilizó dos mecanismos para evitar que estuvieran en desacuerdo. entonces
la tira no selecciona una herramienta, informa la derivada y una prensa mueve la
clase activa a una que deriva la herramienta solicitada. Dos consecuencias, ambas deliberadas:

- Una prensa cuya herramienta ya está activa no es operativa. El esquema de demostración declara dos bbox
  clases; con `pedestrian` presionado, el botón del cuadro ya está iluminado y se vuelve a señalar la clase
  en `vehicle` cambiaría silenciosamente la etiqueta de la siguiente forma.
- La tira enumera un botón por geometría dibujable distinta, creada a partir de
  `drawableGeometry`. Un `classification_tag` responde a `null` y la tira de demostración omite
  `mask` y `keypoints` porque su lienzo no tiene ninguna capa, por lo que las omisiones son
  visible más que teórica. `polyline` fue uno de estos hasta que el n.° 342 le dio una herramienta.

### `onViewChange`, y el único lugar predeterminado es una mentira

La lectura necesitaba la escala del escenario y el adaptador no tenía forma de entregársela. el nuevo
prop es de solo lectura y se llama en el montaje, a diferencia de `onAnnotationsChange` y
`onSelectionChange`, que deliberadamente no lo son.

La asimetría es el punto. Se entrega un documento en, por lo que el anfitrión ya conoce la inicial
uno. Una ventana gráfica no lo es: el ajuste se calcula en `useLayoutEffect` solo contra un panel recto
el componente puede medir, por lo que un host al que nunca se le informó tendría que mostrar `1` - y
100% es el único número que se garantiza que no será adecuado. `showcase.spec.ts` afirma la
lectura en comparación con la escala medida exactamente por esa razón; sin jsdom en esto
repositorio, un navegador es el único lugar donde se puede observar una llamada en tiempo de montaje.

Los controles de zoom (un par `−`/`+` que conduce el escenario desde afuera) necesitan un imperativo
manejar el adaptador todavía no se publica. Aterrizan en la barra superior que tiene algún lugar donde
ponlos (#56). Hasta entonces, los informes de lectura y la rueda, el pellizco y el accionamiento `mod+0`.

### La única salida deliberada del contrato visual

El lienzo está oscuro. Todo alrededor de la imagen sigue exactamente el contrato.
tarjetas blancas, bordes `#d0d7de`, naranja Robomous estrictamente como acento, escala de un tipo, pero
el entorno en el que se encuentra la imagen no. Un marco brillante alrededor de una fotografía cambia su
contraste aparente, razón por la cual cada herramienta de imagen incluye un tapete oscuro. Es una colchoneta y no una
segundo tema: lo único interactivo dibujado en él es la barra de herramientas, que es `muted`
panel de la paleta de luces.

`frontend/app/src/demo/theme.ts` contiene los tokens y registra esa excepción una vez, en lugar de
de seis componentes cada uno lo compone. #128 reemplaza ese archivo con `@visionset/ui-core`
real `tokens.css`: hoy un marcador de posición reemplazado cuyas superficies oscuras y acento azul
contradice el contrato. Los componentes encima no cambian cuando lo hace, porque
ya nombra intenciones en lugar de colores.

La página de referencia mantiene el antiguo cromo oscuro a propósito. Es un instrumento, los números del #49.
se grabaron contra él tal como está, y rediseñarlo cambiaría los tiempos de su marco
medida sin ningún motivo que nadie haya pedido.


## El panel lateral

`AnnotatorPanel` de `@visionset/ui-core` es la columna al lado del lienzo: tres
regiones apiladas, sin pestañas: clases, etiquetas, anotaciones, leídas de arriba a abajo como tres
respuestas sobre un cuadro (qué puedo dibujar, qué es cierto para el cuadro completo,
qué he dibujado). Está controlado completamente por `AnnotatorStore` la página que ya
retiene y no agrega una segunda puerta al documento: cada escritura es un comando que ya
existía, y la selección es una `Selection` vista dos veces en lugar de dos seguidas.

Una etiqueta no es un objeto. La lista de Anotaciones solo contiene formas dibujadas, filtradas por
`isTagAnnotation`. Solía contener todo el contenido del documento, por lo que cada etiqueta era un chip.
y una fila numerada: contada en `N objects` en ambos sitios de conteo y ofrecida una
botón ocultar que no oculta nada. Las etiquetas se asignan en su propia región, como
chips de selección múltiple: una etiqueta por clase y tantas clases como declare el esquema,
que es la regla del kernel (`DuplicateClassificationTag` tiene clave
`(asset, label_class)`) en lugar de uno que invente el panel.

Una región que no tiene nada que mostrar no se renderiza y su divisor va con ella, no
clase dibujable o sin clase de etiqueta. Las anotaciones son la excepción: un marco vacío es el
estado normal de uno nuevo, y lo dice con palabras.

Las formas de una fila de clase son fichas y cada una es un objetivo de presión. En una fila desarmada, una
chip arma a la clase con esa forma; en la fila armada cambia la forma y
nunca la clase. Sólo aparecen geometrías dibujables, por lo que nunca aparece una etiqueta. Una fila cuyo
nombre y chips no encajan envuelve los chips en una segunda línea en lugar de truncar una
controlar.

Ocultar es una decisión de vista. El documento principal no tiene ningún indicador `hidden` y no debe
hacer crecer uno: la ocultación es por espectador y por sesión, y un campo viajaría a la API
y cambiar un hash de lanzamiento. `AnnotatorCanvas` toma un accesorio `hiddenIds` en su lugar y
filtra tanto lo que dibuja  como  el documento con el que la máquina prueba,
porque una forma que no puedes ver no debe tragarse una prensa. `withoutHidden` devuelve el
mismo objeto cuando no hay nada oculto, que es lo que mantiene la capa comprometida
`memo` se retira durante un arrastre.

Mantenga ese conjunto en estado. Un `Set` recién asignado en cada renderizado anula la nota
antes de consultarlo: hallazgo `skipId` del n.° 49, un accesorio más.


## La página de anotaciones

`AnnotationPage` de `@visionset/ui-core` es toda la superficie de anotación del navegador,
y vale la pena conocer tres de sus decisiones antes de cambiarlo:

- El esquema es la versión fijada del lote, obtenida por número. el proyecto
  El esquema activo es una pregunta diferente que a menudo tiene una respuesta diferente.
- El navegador es la lista de activos del lote filtrada al trabajo, no
  `next_pending_assets`: esa ruta reparte activos pendientes, por lo que se reduce a medida que
  El trabajo está hecho y no se puede volver atrás.
- Las ediciones se guardan automáticamente. El cronómetro espera un fotograma inactivo y la navegación se guarda.
  ediciones pendientes antes de continuar. Utilice <kbd>Ctrl/⌘ S</kbd> para guardar inmediatamente. La barra de herramientas
  informa el estado de guardado y el navegador advierte antes de cerrar una página con ediciones no guardadas.

Los controles de zoom llegan al identificador `viewRef` de `AnnotatorCanvas`, cuyo `fit()` es el mismo
implementación `mod+0` se ejecuta: un comportamiento, dos puertas, razón por la cual el acorde es
todavía interceptado por el adaptador en lugar de reenviado.


## La paleta de herramientas

`ToolPalette` de `@visionset/ui-core` es la franja flotante a la izquierda del lienzo.
borde. Es una segunda implementación de la misma regla que la del showcase.
`demo/ToolStrip.tsx`, deliberadamente: toda la afirmación del escaparate es que el motor
se envía sin cabeza, sin Tailwind, sin fichas, sin cromo, por lo que es un escaparate de importación
La interfaz de usuario del producto demostraría lo contrario. Lo que los dos comparten es la regla.
a continuación, no un archivo.

La tira informa la herramienta; no contiene uno. `toolFor` deriva la herramienta
de la clase activa y nada lo almacena (`core/interaction/tool.ts`), por lo que un
Al presionar se mueve la clase a una que derive la herramienta solicitada. Dos consecuencias
se caen y ambos soportan carga:

- Una prensa cuya herramienta ya está activa no es operativa. Dos clases de bbox son una
  herramienta bbox, y volver a señalar la clase cambiaría silenciosamente cuál es la siguiente forma
  etiquetado sin mover la herramienta. Elegir qué clase es el trabajo de la pestaña Etiquetas.
- La tira enumera un botón por geometría dibujable distinta, desde
  `drawableGeometry`: nunca uno por clase y nunca una lista codificada. un
  `classification_tag` responde `null` y no obtiene ninguna herramienta de lienzo; `polyline` lo hizo hasta el n.° 342,
  y `keypoints` hasta la herramienta de pose.

Sin él, la página se abría en un modo en el que arrastrar no hacía nada (#198). el
la página comienza sin una clase activa, por lo que `toolFor` responde `select`; la capacidad era
accesible desde la pestaña Etiquetas y la fila de dígitos, pero ninguno es detectable desde
el lienzo, y ninguno es una herramienta. #145 registró la misma ausencia que la ergonomía,
lo cual fue demasiado generoso.

Una pulsación de paleta llega a la máquina un tic más tarde que un dígito. El clic
establece el estado de React y el efecto de `AnnotatorCanvas` distribuye `tool-changed` en el
siguiente renderizado, donde `runAction` se envía de forma sincrónica. Cualquier cosa que impulse el
La paleta en una prueba espera en el propio `data-active` del botón en lugar de en un temporizador.

Los botones rechazan el foco. `AnnotatorCanvas` lee el teclado por sí solo
raíz, por lo que una pulsación de herramienta que tomara el foco dejaría cada acorde muerto hasta que el
El usuario volvió a hacer clic en la imagen: el error silencioso número 47 se encontró con el otro.
dirección. `mousedown` es donde un navegador mueve el foco, así que ahí es donde está
se negó.

El acceso directo en cada información sobre herramientas son las respuestas de dígito `hotkeyForClass`, no las de v1.
`B`/`P`: esta compilación vincula clases a la fila de dígitos
(#46), e imprimir una clave que no hace nada sería peor que no imprimir nada.


## La ventana gráfica mínima

La página de anotaciones tiene un piso, y decirlo es la característica. Abajo
`ANNOTATOR_MIN_VIEWPORT_PX` (768, un iPad estándar en vertical y Tailwind's
`md`) muestra una explicación en lugar del editor: cuál es el mínimo, por qué
hay uno y un camino de regreso al lote (#184).

El número es 768 en lugar de algo medido con los once controles de la barra superior.
porque tiene que estar de acuerdo con el punto de interrupción en el que ya se acumulan todas las demás pantallas.
Un segundo número haría que el anotador desapareciera en un ancho donde nada más
cambiado, lo cual es un límite que nadie puede predecir desde fuera.

Sigue la ventana gráfica, nunca el dispositivo. `matchMedia`, no es un agente de usuario
leer: rotar una tableta, arrastrar una ventana del escritorio para estrecharla y abrir todas las herramientas de desarrollo
cruzar este límite sin cambiar el dispositivo, y un olfateo llamaría a 1400px
iPad Pro, un teléfono y una ventana de escritorio de 700 px, una estación de trabajo. Es una suscripción
a través de `useSyncExternalStore` en lugar de una lectura en el montaje, por lo que no hay ventana
en el que la página cree una respuesta obsoleta.

No hay nada montado ni oculto. El cheque se encuentra en el archivo exportado.
`AnnotationPage` y todo el cuerpo anterior se movió a `JobScreen`, por lo que bajo
En el piso no hay tienda, ni lona ni motor, porque `AnnotatorCanvas`
mide su panel para obtener el zoom de ajuste, y un lienzo dispuesto dentro de un
El ancestro `display: none` mide cero. Un tratamiento sólo con CSS dejaría al
editor sosteniendo un zoom, nadie eligió el momento en que alguien amplió la ventana.

La explicación ejecuta exactamente dos lecturas (trabajo → lote), por lo que puede ofrecer la forma
fuera y nada más. En un teléfono no hay ningún riel al lado de esta página y, en un
pestaña nueva, sin historia detrás, por lo que una explicación sin salida sería la muerte
El final n.° 199 se eliminó en todos los demás lugares.

Nada más en el producto gana terreno. Las listas y formularios son
utilizable en un teléfono y permanecer así; `e2e/viewport.spec.ts` los conduce a 390px
y lo afirma.
