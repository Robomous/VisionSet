# El área de trabajo de anotación

Abre una tarea de anotación para etiquetar y revisar imágenes o escaneos de nubes de puntos. Esta
página describe el diseño, los controles y el comportamiento del editor.

Consulta [El cliente de navegador](../ui.md) para su API y el flujo de guardado,
[Anotaciones](../annotations.md) para las reglas de etiquetas y seguimiento, y
[DESIGN.md](../../../DESIGN.md) para la base visual.

## El área de trabajo es autosuficiente

El editor guarda antes de regresar o de pasar de un activo a otro. Crea las clases que falten desde
la lista de clases. Usa el botón de cuadrícula del dock de fotogramas para abrir los fotogramas de
la tarea sobre el editor y volver al mismo fotograma o abrir otro.

## El diseño

**Una barra y luego tres columnas fijas: el rail, la imagen y el panel.** Una barra de 48px
recorre todo el ancho; bajo ella, la barra de herramientas lateral en el borde izquierdo, el
escenario ocupando el espacio intermedio y el panel en el borde derecho, todos a altura completa.
Mientras están abiertos, los tracks de una secuencia ocupan una cuarta columna entre el rail
y el escenario. El orden de lectura es el del trabajo: las herramientas que dibujan, la
imagen sobre la que se dibuja (con qué fotograma, el camino a los demás y el zoom flotando sobre ella
en una sola píldora) y luego el panel que contiene lo que se puede dibujar y lo que está dibujado.
Nada cambia de posición de un fotograma a otro.

| Zona | Contenido |
| --- | --- |
| Barra | regresar (encabeza la columna del rail) · el nombre del lote `›` `Job · n frames` (`Job · n scans` para una tarea de escaneos), y en el extremo opuesto el estado de guardado y el progreso de la tarea |
| Rail | cuatro tramos: Select y la mano; las formas, luego Suggest, luego las formas que aún no se pueden dibujar; los tags del fotograma (en un esquema con una clase tag) y los Tracks de la secuencia (en un fotograma de una secuencia); al pie, ocultar/mostrar todos los objetos y luego la hoja de atajos. En un escaneo, los mismos tramos contienen las herramientas del escaneo: Select y Orbit; Cuboid y 3D polyline; los tags y tracks del escaneo; el mismo pie |
| Tracks | 360px, solo mientras está abierto en un fotograma de una secuencia: sus tracks y, debajo, el track seguido y las herramientas de la secuencia |
| Escenario | la barra de la herramienta sobre la imagen (la herramienta activa y la clase que dibuja; mientras Suggest está armada, sus opciones y su estado; en el extremo opuesto, *Confirm labels*, *Review job* en el último fotograma, y luego deshacer y rehacer). En un escaneo, la misma barra nombra la herramienta del escaneo, la clase que dibuja y lo que hará la siguiente pulsación, con el mismo extremo. Sobre la imagen: la información del fotograma ⓘ arriba a la izquierda, con los chips de tags del fotograma a su lado en un esquema con una clase tag, los avisos arriba a la derecha y el dock de fotogramas abajo al centro (`‹ Frame n of m ›`, los fotogramas de la tarea, el zoom y, en una imagen con mapa de profundidad, su menú de profundidad, cuya leyenda queda entonces abajo a la izquierda); en un escaneo, el zoom del escaneo y su menú de visualización |
| Panel | 256px, o más ancho si la persona lo arrastra, después del escenario: Classes y Annotations, desde arriba |

**No hay Next ni Skip.** Recorrer una tarea es navegar: las flechas `‹` / `›` del dock y las teclas
`←` / `→` guardan primero y avanzan, el mismo camino de guardar primero que toman el panel de
fotogramas, ir a un número, `shift+←` / `shift+→` (diez fotogramas), `Home` / `End` y regresar, así
que hay un solo pipeline y un solo lugar donde se aplica la regla de no perder trabajo. El kernel
resuelve un fotograma con etiquetas a medida que se escriben (`progress_after_annotating`), así que
no hay que presionar nada para terminarlo. Lo que queda al final se decide en **la revisión de la
tarea**, donde todos los fotogramas que aún necesitan una decisión están a la vista a la vez (abajo).

**Pasar a otro fotograma aterriza en Select.** Lo que estuviera armado (una forma de dibujo y su
clase, o Suggest) se suelta al llegar, así que nada se dibuja en un fotograma con una herramienta
elegida para el anterior. El rail y el cursor muestran Select, y no hay ninguna clase
armada. Una clase recién agregada todavía se arma sola en el fotograma donde se agregó.

**La anotación continua es opcional y hay que activarla.** *Settings > Layout and tips > Keep drawing
tool between frames* (desactivada por defecto, se guarda solo en este navegador) lleva la clase y la
forma de dibujo al siguiente fotograma cuando ese fotograma puede recibirlas; un fotograma de solo
lectura o incompatible aterriza en Select. La herramienta armada es la que muestran el rail y
la barra de la herramienta. Suggest nunca se traslada, con la preferencia activada o desactivada: la
asistencia de IA se apaga entre fotogramas, las propuestas pendientes se descartan y nada se solicita
por sí solo en el nuevo fotograma. El modelo y las opciones elegidos por última vez en el proyecto se
recuerdan, así que al armar Suggest de nuevo se ofrecen, verificados contra el nuevo fotograma y la
clase; un modelo recordado que ya no sirve se declara (`Choose a model`), nunca se cambia por otro
modelo, y nada se pide hasta elegir uno de la lista.

**La barra dice dónde estás y en qué va el trabajo, y nada en ella se mueve entre fotogramas.** La
ruta de navegación se trunca antes de que ceda algo de la derecha. Con una barra de menos de 56rem (el
mínimo de viewport de 768 px), el progreso pierde su palabra y conserva `settled / total`, y el
estado de guardado conserva su punto y pierde su palabra, salvo `Not saved`; ambos permanecen
completos en el nombre accesible.

- **El progreso de la tarea se muestra aquí y en ningún otro lugar**: una píldora atenuada con un
  anillo (la proporción resuelta, que se cierra en `success`) junto a `settled / total settled` en
  cifras tabulares. Es una etiqueta con rol de imagen (`n of m frames settled`), no un control: no abre
  nada. *Settled* es la palabra propia del producto, `SETTLED_PROGRESS` (anotado, omitido, aceptado): el
  total menos `outstandingWork`, así que nunca retrocede cuando se acepta un fotograma. El número
  resuelto entra rodando desde abajo cuando cambia (220ms; un fundido con movimiento
  reducido), y el arco del anillo se suaviza hasta su nueva longitud. Lo que sigue esperando, estado
  por estado, le corresponde a la revisión de la tarea (abajo).
- **El estado de guardado dice dónde está el trabajo, sin tooltip**: `Edited`, `Saving`, `All saved` o,
  tras un rechazo, `Not saved` en el tono `warning`. Una píldora con línea fina: un punto que es el
  estado (atenuado mientras está editado, pulsando mientras guarda, `success` una vez guardado,
  `warning` tras un rechazo) y la palabra, con las cuatro palabras compartiendo una celda de cuadrícula
  para que su ancho nunca cambie. Es un `status` en vivo, y va primero, antes del progreso. **Solo
  afirma un guardado después de uno**: en un fotograma que solo se ha mirado está montado pero vacío y
  oculto (`data-state="idle"`), así que conserva su espacio y nada a su lado se mueve cuando llega la
  primera edición. *Por qué* se rechazó un guardado es una frase en la columna de avisos, nunca aquí.
  La página guarda sola (consulta [`ui.md`](../ui.md#saving)), así que no hay botón Save; `⌘S` guarda
  de inmediato.
- **No hay ninguna acción de revisión en la barra ni menú de desbordamiento.** Submit for review, Accept
  y Return to annotator son acciones en el mosaico de un fotograma en la revisión de la tarea,
  ofrecidas por la misma regla que cualquier otra acción ahí. Los atajos de teclado están en el botón de
  ayuda del rail, o `?`.

**El dock de fotogramas es qué fotograma, el camino a los demás y el zoom: una sola píldora sobre la
imagen.** En el centro inferior del escenario: `‹`, `Frame n of m` en cifras tabulares, `›`; el botón
de cuadrícula (`⊞`, o `g`) que abre los fotogramas de la tarea; luego `− 86% +`, ajustar (`mod+0`) y
pantalla completa. Está hecho como las barras del canvas, una talla más grande (botones de 32px en una
píldora de 36px sobre `popover`, elevada con `vs-float`), cada uno nombrando su acción y su tecla en un
tooltip. La posición tiene el ancho del número más largo de la tarea, así que recorrer una tarea no
desplaza las flechas bajo un cursor que no se ha movido, y presionarla la convierte en un campo:
escribes un número, Enter va ahí (por el mismo camino de guardar primero) y Escape lo restaura. En
cualquiera de los extremos, la flecha permanece, retenida con su motivo (`This is the last frame`), así
la píldora conserva su forma. Ninguno de sus botones toma el foco al presionarlo, así que el canvas
conserva el teclado; llegar a un fotograma entrega el teclado a su vista, de modo que una serie de
pulsaciones de `→` llega a todos los fotogramas. La imagen se ajusta por encima de la banda donde
está la píldora, así que en modo ajustar la píldora no cubre nada de ella; con zoom o desplazamiento,
la imagen puede pasar por debajo. Una imagen con mapa de profundidad agrega el botón de profundidad
(`Layers`) al final de la píldora, después del zoom ([La capa de profundidad](#the-depth-layer)); una
imagen sin él no lo muestra.

**En el extremo opuesto de la barra de la herramienta está lo que se hace al fotograma completo, y
luego el registro de comandos.**

- **`Confirm labels`**, mientras la respuesta HTTP declare `confirm`: las etiquetas escritas por un
  modelo en el fotograma se conservan con una sola pulsación, con su conteo. No te saca del fotograma:
  confirmar es conservar lo que está en pantalla, y el camino para seguir son las flechas.
- **`Review job`** en el último fotograma, donde termina el recorrido por la tarea, con el conteo de
  fotogramas que aún necesitan una decisión, relleno cuando ese conteo es cero. Desaparece cuando la
  tarea no declara ninguna acción (una tarea terminada) y no hay un lote que iniciar. `r` abre la
  revisión desde cualquier fotograma, y también el *Review job* del panel de fotogramas.
- **Deshacer y rehacer**, deshabilitados con el motivo (`Nothing to undo`) en lugar de ocultos, porque
  un historial vacío es un estado en el que una persona está constantemente. Conservan la vigencia de
  los verbos del fotograma: en un fotograma resuelto dentro de una tarea abierta permanecen, retenidos
  (`Viewing only`), así la barra conserva su forma al recorrer la tarea; una vez cerrada toda la tarea,
  desaparecen.
- **El guardado automático avisa cuando un gesto lo está reteniendo**: cuando la espera termina
  mientras hay un arrastre, un polígono abierto o una sugerencia pendiente en curso, el estado de
  guardado lleva `data-autosave="held"`, y el guardado sale en cuanto termina el gesto. Las etiquetas de
  un escaneo se guardan automáticamente igual: el fotograma conserva ambos documentos, la espera se
  reinicia con un cambio en cualquiera, un solo plan lleva ambos, y una caja o polilínea que se está
  dibujando o un arrastre en el editor del escaneo retienen el guardado como lo hace un arrastre sobre
  la imagen.
- **En un escaneo**, la barra contiene la herramienta del escaneo, la clase con la que dibuja una
  herramienta de dibujo (un select de las clases que admiten esa forma) y una línea atenuada sobre lo
  que hará la siguiente pulsación (o por qué no se pueden usar las herramientas de edición), donde van
  las opciones de herramienta de una imagen, con el mismo extremo. La vista de un escaneo hace zoom con
  su propia cámara, así que el final del dock de fotogramas contiene el zoom del escaneo (− y +) y su
  menú de visualización en lugar del zoom de una imagen. Cuántos de los puntos del escaneo contiene la
  vista, y su marco, es una línea atenuada abajo a la izquierda de la vista, ausente en una vista
  demasiado angosta para ella y el dock a la vez.

**La revisión de la tarea resuelve lo que queda y termina la tarea**: un diálogo sobre el editor con
todos los fotogramas de la tarea como mosaicos, primero los que aún necesitan una decisión (`Needs a
decision`, luego `In review`, `Pre-labeled`, `Not labeled`, `Excluded`, `All`). Un mosaico muestra la
imagen completa con sus etiquetas dibujadas encima en los colores del esquema fijado, y dice con
palabras lo que la imagen no puede: el número de etiquetas, la puntuación de modelo más baja
(`lowest 34%`), cuántas etiquetas de modelo no tienen puntuación y cuántas etiquetas no se dibujan
(tags de imagen completa, máscaras, etiquetas 3D, o todas las etiquetas de un fotograma sin tamaño
registrado). Las etiquetas que no se pudieron cargar lo dicen, y nunca se muestran como un fotograma
sin etiquetas. Un mosaico pide sus etiquetas solo mientras está cerca de la parte visible de la lista,
y nunca cuando no tiene ninguna. Cada mosaico ofrece las acciones que declara el `allowed_actions`
propio del fotograma: **Confirm labels** (`confirm`), **Exclude** (`skip`), **Include again**
(`restore`) y las tres propias de la pasada de revisión (**Submit for review** (`submit_for_review`, a
`review_pending`), **Accept** (`accept`) y **Return to annotator** (`return_to_annotator`, de vuelta a
`annotated`, conservando las etiquetas y haciendo editable de nuevo el fotograma)), y **Open**, que
guarda y abre el fotograma. Enviar a revisión es marcar un fotograma para una pasada de revisión, no
enrutarlo a una persona: este producto no tiene identidad de anotador. Cuando el kernel nombra un
rechazo para una acción (`withheld_actions`), la acción se dibuja deshabilitada con esa frase; en otro
caso está ausente: nada aquí lee un progreso y decide que una acción es legal. No existe *No objects*:
registrar un fotograma vacío revisado no tiene ninguna acción declarada, así que un fotograma vacío se
excluye o se etiqueta (consulta [Anotaciones](../annotations.md)). Cada acción guarda primero el
fotograma abierto y permanece en la revisión; ninguna navega; una rechazada lo dice sobre los mosaicos.
**`Finish job`** está en el encabezado de la revisión: la acción propia de la tarea, `complete`,
retenida con su motivo y su conteo (`3 frames still need a decision — label, confirm or exclude them to
finish the job`) hasta que todos los fotogramas estén resueltos.

**Un fotograma excluido lo dice, con su remedio**: el aviso sobre la imagen (`… is excluded, so it
will not reach the dataset …`) lleva **Include again** mientras la respuesta HTTP declare `restore`.

**La información del fotograma es una ⓘ, arriba a la izquierda sobre la imagen.** Cerrada, es solo el
icono (32px). Al presionarla, o con `i`, crece en su lugar hasta una tarjeta (sobre la imagen, sin mover
nada) cuya primera línea es `Frame n of m ·` y la palabra de progreso junto a su punto (**el estado
nunca es solo color**). Debajo: el inicio del hash de contenido, ya que la respuesta HTTP no tiene
nombre de archivo, con un botón que copia el hash completo; las etiquetas y, cuando un modelo escribió
alguna, `N from the model`; los datos de la imagen, o los del escaneo (tamaño y formato, conteo de
puntos, el nombre de la fuente, la posición en un video, cuándo se agregó), solo los que la respuesta
HTTP tiene; y un pie que nombra la versión del esquema que el lote tiene fijada (`v1 pinned`), con
`· v2 is active` cuando la versión activa del proyecto es más nueva. La versión fijada es el contrato
contra el que se juzga el lote y se puede mover, así que se dice aquí; el nombre de la fuente y la
versión activa se leen solo mientras la tarjeta está abierta. Abrirla no le quita el teclado al canvas;
Escape o presionar fuera la cierra. Sus palabras permanecen en la página mientras está cerrada, pero
están inertes y ocultas.

**Los tags del fotograma son chips junto a la ⓘ**, en un esquema que declara una clase tag. Un tag es
una etiqueta de toda la imagen, así que no tiene fila en la lista de objetos; la fila de chips dice
cuáles tiene el fotograma, en el sitio, sin abrir nada: cada chip es la muestra de color de la clase y
su nombre (la palabra siempre está: un estado nunca es solo color), en el orden del esquema, hasta
cuatro y luego `+n`. Un fotograma sin ninguno dice `No tags`, discretamente; un esquema sin clase tag no
muestra nada, ya que una fila que dijera *No tags* donde no puede existir ninguno afirmaría que falta
algo. Una pulsación en la fila abre debajo el popover de tags del fotograma (el mismo popover que abren
el botón de tags del rail y `t`, y donde se editan los tags, abajo), y los chips siguen a un
tag cuando se activa o desactiva ahí. La fila se superpone al escenario junto a la esquina de 32px de la
ⓘ, así que nada se mueve cuando llega o se va un tag; mientras la tarjeta ⓘ está abierta, la tarjeta
crece sobre ella y la fila se desvanece y sale del orden de tabulación. En un fotograma en el que no se
puede escribir, los chips se muestran y los del popover están deshabilitados. Una clase tag no tiene
grupo ni tag obligatorio: los chips son planos, y la fila nunca advierte.

**Una tecla se dibuja de una sola manera, como una keycap `Kbd`**: en los chips de tags, las filas de
clase y los tooltips; la tecla de atajo va en los controles fantasma y con contorno, desde
`core/input/bindings.ts`. `enter` cierra el anillo de un polígono, termina una línea y acepta una
sugerencia, y no hace nada si no hay nada en curso; `←` / `→` pasan de fotograma, `shift+←` /
`shift+→` de diez en diez y `Home` / `End` a los extremos (mientras exista una selección movible, las
flechas la empujan en su lugar; consulta *Precisión*), `g` abre los fotogramas de la tarea, `u` y `l`
van al siguiente fotograma que necesita revisión y al siguiente con una puntuación de modelo baja
(consulta *El panel de fotogramas*), `-` / `=` hacen zoom, `r` abre la revisión, `t` los tags del
fotograma e `i` la información del fotograma. Todas están en la hoja de atajos, que deriva sus filas
del registro de atajos en vivo.

## Mensajes en el editor y esperas

**Los mensajes en el editor tienen una sola superficie, arriba a la derecha del escenario**
(`EditorNotice`). Cada frase que el editor hace flotar sobre la imagen va en una columna separada
16px de los bordes superior y derecho del escenario: un guardado rechazado, un cambio de progreso
rechazado, y un lote o una tarea que no se pudo abrir. **La herramienta de sugerencia no está en esa
columna**: lo que está haciendo, por qué no puede y sus opciones son propios de la herramienta, así
que se dicen en la barra de la herramienta sobre la imagen (*La tira de herramientas*, abajo) y nunca
sobre lo que se está delineando. Arriba a la derecha es la esquina que nada más ocupa: la ⓘ de
información está arriba a la izquierda y el dock de fotogramas abajo al centro. La ⓘ es el chip de
Paper (una superficie `background` con borde fino, `rounded-[10px]`), y el dock de fotogramas está
elevado como las barras del canvas, con `vs-float`. La columna es una pila, primero lo que más
bloquea, porque más de uno de ellos puede ser cierto a la vez. Su cuerpo corta a mitad de token (una
referencia de modelo es una cadena continua y ningún ancho fijo garantiza que la siguiente quepa, así
que el ajuste de línea es la invariante y el ancho es comodidad).

**Una espera se informa en cuanto empieza, y una vez informada permanece al menos 250ms.** El
trabajo que comenzó y no muestra nada es el estado en que *funcionando* y *roto* se ven iguales, así
que el disparador es la salida de la petición. El mínimo es la asimetría: aparecer es gratis, y
desaparecer tras dos fotogramas es la falla. Cuando una espera tiene un segundo umbral que vale la
pena cruzar, lo que aparece es **prosa**, nunca un segundo indicador. El ejemplo desarrollado es la
herramienta de sugerencia: desde el momento en que se envía la petición, un barrido cruza la región
que el modelo está leyendo y un chip a su lado dice `Looking at that…`; pasados 1.5s el chip dice
`Still looking…` con una segunda línea que dice que el primer clic en un fotograma es el lento, y
aparece una ⓘ en la barra cuya tarjeta dice lo mismo.

**Una espera se muestra sobre lo que se está leyendo, y nunca en el cursor.** Un anillo o un spinner
junto al puntero se lee como si la máquina se hubiera *trabado* y no como trabajo en curso: se mueve con
la mano y se posa sobre lo que se está mirando. La espera de la herramienta de sugerencia es una
*región*, no una marca en el clic: una banda de luz blanca con un frente del color de la clase que barre
un entorno del clic de tamaño fijo en pantalla (recortado a la imagen), la caja de la propuesta retenida
en un refinamiento, o el fotograma completo para Detect all, sobre una décima del color de la clase
con un borde del color de la clase (`CanvasSuggestionWait`, una superposición del escenario junto a
las barras del canvas, inerte al puntero). Sus palabras son un chip flotante junto a la región, sobre
la superficie del popover con `vs-float`, así que se leen igual sobre un fondo claro y uno oscuro:
debajo de ella, si no arriba, a la derecha o a la izquierda (para Detect all, dentro del fotograma a
lo largo de su parte superior, y luego de la inferior), en el primer lugar que no cubra la etiqueta
de ninguna forma ni ninguna barra del canvas. Las posiciones de las etiquetas salen del diseño puro
propio de la capa de etiquetas (`shapeTagRects`), nunca del DOM, y se calculan solo mientras hay una
petición en curso. La barra conserva un spinner pequeño y el nombre del modelo que responde; la frase
sigue siendo su `status` en vivo, que lee un lector de pantalla y está oculta a la vista, y el chip
está oculto para la tecnología de asistencia, así que la espera se anuncia una sola vez. Solo
transformación y opacidad; con movimiento reducido la banda queda quieta como un velo blanco y las
palabras permanecen. No hay cursor de ocupado. **Un indicador nunca tiene color de marca**: color de
clase y blanco sobre la imagen, neutros discretos en la barra.

## La región de clases

La selección de clase es una **lista** en la región superior del panel: se elige entre toda la
ontología, y una lista la mantiene toda a un clic, así que *qué puedo dibujar aquí* está siempre en
pantalla. Las filas son tranquilas, de 28px: el dígito de atajo como texto atenuado · un punto de 8px en
el color de la clase · el nombre · cuántos objetos de la clase hay en este fotograma (un cero tenue, ya
que es el caso común y no es novedad), nada más, en el **orden de autoría del esquema y solo en
ese**: una lista persistente que se reordenara por uso reciente movería filas bajo el cursor, y los
dígitos son posiciones del esquema. `c` enfoca su filtro, Enter toma la primera coincidencia, los
dígitos 1–9 activan directamente, y la herramienta derivada sigue a la clase. Cuando nada coincide
con lo escrito, la última fila es `Create class "<text>"`, que abre el diálogo para agregar una clase
con ese nombre; un esquema vacío renderiza una invitación en lugar de una lista vacía. **Muestra la
clase de dibujo y nunca sigue la selección**: cambiar la clase de una anotación existente es el menú
de la fila de un objeto, una pregunta distinta sobre un objeto distinto. En un fotograma donde no se
puede dibujar nada, la lista igual se renderiza (qué clases existen sigue siendo cierto ahí) con cada
fila deshabilitada *y con el porqué*.

**La vigencia de la clase de dibujo es la tarea**, no el fotograma: sobrevive al pasar al siguiente
activo, porque quien etiqueta una clase a lo largo de un clip la elige una vez, y sobrevive a volver a
fijar una versión. Se detiene en el borde de la tarea, el mismo alcance que tiene el portapapeles y
por la misma razón: un pegado y una clase de dibujo pertenecen a un solo esquema fijado.

**Una fila elige la clase, y el rail elige la forma.** Una clase admite un *conjunto* de
geometrías; presionar una fila arma la clase con su primera forma dibujable, y cuál de sus formas se
dibuja le toca al rail: este lista todo el conjunto de formas del proyecto sea cual sea la
clase armada, iluminando las propias de la clase armada, y presionar una forma que la clase armada no
puede producir arma la clase que sí puede. Las filas solían llevar un chip por forma; el rail es
el único control para esa decisión, así que los chips desaparecieron. Cada fila es un botón. Una fila
que lleva un **rechazo** es ese botón con `aria-disabled`, con el motivo como tooltip: *explicada e
inerte*.

Las palabras de geometría son **etiquetas de presentación, nunca valores de la API pública**: `box`, no
`bbox`; `tag`, no `classification_tag`. Un solo mapa, `GEOMETRY_LABELS`, compartido con la tira de
herramientas.

**Una clase que declara solo `classification_tag` no está en absoluto en esta lista.** No tiene gesto
en el canvas; los tags del fotograma (que se abren desde el rail) son donde se asigna. También
se excluye del conteo que lee la regla de altura de la región.

## El panel lateral

El panel, después de la imagen en el borde derecho, a toda la altura y de 256px salvo que se
ensanche, con una línea fina a la izquierda. Alineado con la columna sobre `card`; su encabezado
permite cambiar de fotograma (arriba), y resolver un fotograma le toca a la revisión de la tarea, no
a esta columna. **Dos regiones apiladas, sin pestañas ni divisor**: Clases y Anotaciones. Una
pestaña afirma que las cosas son alternativas, y estas son dos respuestas sobre un mismo fotograma,
leídas de arriba abajo: *qué puedo dibujar* y *qué he dibujado*. Ambas se ven a la vez. Los tags del
fotograma (*qué es cierto de la imagen completa*) se declaran sobre el escenario con una fila de
chips y se abren con el botón de tags del rail (o `t`) a su lado, o desde esa fila, porque se
asignan una vez por fotograma y no se leen en cada pulsación; el panel igual los muestra como región
en un host sin rail. En un fotograma de una fuente secuencial, los tracks responden una pregunta
sobre la secuencia y no sobre el fotograma, *qué sigue a este objeto de un fotograma a otro*;
tampoco están en el panel, sino en un popover que se abre desde el rail (abajo).

**La persona define su ancho.** Su borde izquierdo es el divisor que usan los paneles de detalle:
arrástralo, o enfócalo y usa las flechas; Enter o una doble pulsación restauran 256px. Va de 256px a
640px, y menos en ventanas pequeñas, así que la imagen nunca es más angosta que en el viewport
mínimo del editor. El ancho se recuerda en este navegador y vuelve cuando una ventana angostada se
ensancha de nuevo. Una imagen ajustada se reajusta mientras el panel se mueve; una con zoom o
desplazada se queda donde está.

Los toasts se apartan del panel con cualquier ancho, y quedan sobre el dock de fotogramas.

**Una región sin nada que mostrar no se renderiza**, y su separador se va con ella: ninguna clase
con la que se pueda dibujar, o ninguna clase que declare un tag. Un título sobre una caja vacía
afirma que falta algo. Anotaciones es la excepción y siempre se renderiza: un fotograma vacío es el
estado normal de uno nuevo, y lo dice con palabras.

**Clases (arriba).** Encabezado (el texto `Classes`, el conteo de clases en meta atenuado y un `+`
que abre el diálogo para agregar una clase); luego un campo `Filter classes…`; luego las filas
descritas arriba. Su altura **depende del contenido y se expresa en filas**: un mínimo de una fila
de 28px, una fila por clase después y un máximo de 6 (168px), tras el cual la región queda fija y la
lista se desplaza dentro (ocho filas de 32px dejaban a una ventana de 700px unos tres objetos
debajo). El conteo del que se calcula es el de **clases listadas del esquema** (las dibujables),
nunca el de las filtradas: una altura que siguiera al filtro reacomodaría la región de abajo con
cada tecla. El encabezado y el filtro no son filas y quedan siempre a la vista. Una clase de puntos
clave es dibujable como cualquier otra y tiene su dígito; una sin puntos clave con nombre se arma de
todos modos, y la barra de la herramienta dice por qué no puede colocar (abajo).

**Tags (desde el rail o el escenario).** En el editor se abren junto al botón de tags del rail
(`t`), también en un escaneo, o bajo la fila de chips de tags del escenario, como un popover que
Escape o un clic fuera cierran; un host sin rail los renderiza como la región central del panel. Se
ofrecen solo cuando el esquema fijado declara una clase `classification_tag`. Encabezado (el texto
`Tags` y el conteo asignado), luego una línea de texto meta, `Tags apply to the whole image.`, toda
la diferencia entre esta región y las dos que la rodean. Luego los chips: totalmente redondeados,
con muestra de color, nombre y el dígito del atajo o una marca de verificación; teñidos con borde de
acento cuando están asignados y atenuados con contorno cuando no. **Selección múltiple y sin
límite**: una imagen lleva un tag por cada clase que admite tags y tantas clases como declare el
esquema, que es la regla del kernel, así que los chips no imponen nada que el kernel contradiga. La
única restricción es la elección *Labels per image* de la revisión (consulta *Revisar etiquetas de
modelos*), que solo oculta; nunca quita un tag. La región tiene su propio scroll con tope, así que
treinta clases de tag no pueden sacar la región de objetos del panel. **Sin filtro**: la regla de
las listas trata de filas, y estos son chips en una nube que se ajusta, leídos de un vistazo; un
tercer campo de filtro en un panel que ya tiene dos costaría más atención de la que ahorra.
Reconsidéralo si llega un esquema real con suficientes clases de tag para refutarlo.

**Anotaciones (abajo).** Ocupa toda la altura restante, se desplaza por separado y contiene **solo
formas dibujadas**: un tag no tiene coordenadas, no se renderiza en ninguna capa del canvas y se
asigna en la región de arriba; contarlo aquí daría a un fotograma con tag pero sin dibujos
`1 object` y un botón de ocultar que no oculta nada. De arriba abajo: el encabezado (`Annotations` y
el conteo, `k of N` mientras un filtro reduce la lista; ocultar todos los objetos es el botón de
ocultar/mostrar todo al pie del rail, que escribe el mismo conjunto oculto que los ojos de las
filas, así que hay un solo control así y nada que mantener sincronizado); el filtro, *siempre*
renderizado, porque un control que aparece cuando la lista ya es larga es un control que nadie
encuentra; y luego las filas, **filas tranquilas**, una línea discreta de 28px cada una, con el
detalle a pedido.

| | Una fila muestra |
| --- | --- |
| En reposo | `#N` · un punto de 8px con el color de la clase · la clase · sus valores en **una línea atenuada** (truncada; el título de la fila lo dice todo) · **un glifo de estado** |
| Cursor encima o foco de teclado en la fila | lo mismo, con editar atributos, ocultar y `⋯` apareciendo (150ms) sobre el final de la línea sobre un fondo que aparece gradualmente desde la izquierda: superpuestos a la línea, nunca maquetados en ella, así que nada se mueve |
| Seleccionada | un tinte (`foreground` al 5%), las acciones se mantienen y se abre una segunda línea (≤200ms, interrumpible) con los valores como chips discretos y cada valor requerido faltante como chip con contorno y el punto de advertencia (solo visualización) |

El glifo de estado es el más urgente entre: un valor requerido sin valor (el punto de advertencia),
oculto, trabajo de un modelo (el destello), un track; y su tooltip y nombre accesible los declaran
todos, con un punto en la esquina cuando hay más de lo que muestra el glifo. Una forma completa,
visible, sin track y hecha por una persona no lleva ninguno: la ausencia es el caso humano. La línea
de valores dice, en orden declarado, el valor de un select, el nombre de un booleano verdadero, el
nombre de un número o cadena y luego su valor (primero el nombre de la forma cuando la clase acepta
más de una geometría), y un booleano falso o ausente no dice nada. **El color es el punto de la
clase y nada más**: sin texto del color de la clase, chips sobre una superficie atenuada
(`muted-foreground` al 8%) en tinta atenuada, y el color de advertencia solo en el punto de valor
faltante.

El `⋯` (y un clic derecho en la fila, que la selecciona) abre el menú de la fila: *Edit attributes*,
**Class ▸** (las mismas filas de `reassignChoices` que dibujan el clic derecho del canvas y la barra
de objeto, dígitos incluidos, con la clase rechazada deshabilitada y su motivo), *Show track* cuando
un track sigue al objeto, *Model details* en la etiqueta de un modelo, *Hide* y, al final, *Delete*.
Una escritura que el fotograma no permite no aparece en él. Una pose no es una fila aquí: el panel
la lista en su propia región Poses (abajo), y el ojo la oculta del canvas como a cualquier otro
objeto. Un cuboide o una polilínea 3D de un escaneo se lee `3D box` o `3D polyline` y sus atributos
verdaderos en la línea de valores (`3D box · parked`) y, seleccionado, sus dimensiones y orientación
en una segunda línea (`4.60 × 1.90 × 1.55 m · yaw 0°`; el número de vértices de una polilínea); se
selecciona desde su fila, su ojo lo oculta de la vista del escaneo, y su track y su eliminación
están en su menú. Oculto = el texto de la fila al 45%. Toda la fila es el área de selección (un
botón invisible la llena), y los controles propios de la fila quedan encima como hermanos, nunca
dentro. Seleccionar desde una fila no toma el foco del teclado: la pulsación deja el foco donde
estaba y, si estaba fuera del canvas, pasa al canvas, que lee sus atajos desde su propia raíz, así
que Delete y las demás teclas actúan sobre la selección. ↑/↓ se mueven entre filas para un teclado
que ya está en la lista, y Enter en la fila seleccionada abre sus atributos. Las acciones siempre se
muestran donde no hay hover. Cada fila, título y punto del panel empieza en la misma sangría.

**Los atributos de un objeto se abren en un formulario junto al panel.** Una fila cuya clase declara
atributos tiene un botón de edición (`Edit attributes of object N`), con el cursor encima, con foco
de teclado dentro de la fila y en la fila seleccionada, como ocultar y `⋯`; Enter en la fila
seleccionada y *Attributes* en la barra del canvas abren el mismo formulario. Abre un diálogo no
modal anclado a esa fila, a la **izquierda** del panel y sobre el escenario: 344px de ancho, con una
columna de etiquetas de 6.5rem y un control por atributo en el orden declarado por la clase, y un
encabezado que nombra la clase y el número, cuántos valores se necesitan y una `×`. Nunca cubre el
panel, y nada en la lista se mueve al abrirse. Sigue la selección (seleccionar otro objeto lo mueve
a esa fila; a uno cuya clase no tiene nada que editar, o a ningún objeto, lo cierra) y una pulsación
en otro lugar no lo descarta, porque elegir un valor y dibujar son una misma sesión de trabajo.
Escape o la `×` lo cierran. El foco sigue el patrón WAI-ARIA para un diálogo no modal: el botón de
edición mueve el foco al primer control, y cerrar desde dentro lo devuelve al botón; un formulario
que solo siguió la selección no toma el teclado. Escape en un campo con borrador primero revierte el
campo.

Un select es un menú desplegable de ancho completo que dice *Choose*, o segmentos cuando tiene como
máximo tres opciones de no más de ocho caracteres cada una, así cada opción se lee entera; pulsar de
nuevo el segmento elegido lo limpia, y una `×` de limpiar acompaña a cualquier select, número o
cadena con valor. Un booleano es un interruptor que dice **Yes**, **No** o **Not set**: apagado
escribe `false` (el kernel entiende *requerido* como que la clave esté presente, así que un booleano
que alguien apagó ya fue respondido), y *Not set* es solo lo que dice una clave ausente. Un número
es un campo que confirma al perder el foco o con Enter y revierte con Escape; uno que no se puede
interpretar se muestra como no válido y nunca se escribe. Una cadena es un área de texto que crece
para mostrarse completa y confirma igual; Enter la confirma y nunca agrega una línea. Un campo
vaciado limpia el atributo, y limpiar quita la clave. Cada cambio es un `replaceAnnotationCommand`
con los atributos nuevos (un cambio, un paso de deshacer, exactamente igual que una reasignación), y
el borrador de un campo se confirma aun cuando una pulsación en el canvas mueva el formulario antes
de que el campo pierda el foco. En solo lectura se renderizan los mismos controles, deshabilitados,
con una línea que dice por qué y sin botones de limpiar.

**La transcripción de una región de texto (#1713).** Cuando la clase designa texto ([Regiones de
texto](../schemas.md#text-regions)), el formulario comienza con la transcripción designada, luego un
interruptor **unreadable**, y después los demás atributos según se declararon; el orden de lectura,
cuando está designado, es el campo numérico normal. La transcripción es un campo de cadena en el que
una línea debajo distingue tres estados: *Not read yet* (sin clave), *Read as empty* (el valor `""`)
y, para una región ilegible, *Unreadable: no reading needed*. Escribir y luego vaciar el campo
escribe `""`, una lectura vacía, mientras que la `×` de limpiar quita la clave, que es el único caso
donde una cadena vaciada no es un atributo limpiado. El interruptor opera sobre un atributo
**booleano** de legibilidad y es su inverso: encendido escribe `false`, apagado escribe `true`
(*Legible*), y una clave ausente se lee *Not judged*. Nunca escribe ni limpia la transcripción. Una
fila dice `empty` o `unreadable` en su línea de valores, y una región sin leer y no ilegible lleva
la marca *Needs a transcription* en su estado y *Not read yet* en el encabezado del formulario, así
una región propuesta por un modelo sin lectura espera a una persona: corregirla es el mismo campo,
con el mismo paso de deshacer. La marca es solo información, como un valor requerido. El navegador
ingresa y corrige el atributo designado; no puede designar uno ni quitar una designación, cosa que
un archivo de esquema hace por REST, la CLI, MCP o el SDK.

**Requerido es información.** El punto en el estado de una fila y junto al nombre de un atributo
(*Needs a value* con el cursor, que en la fila nombra los atributos, y como su nombre
accesible) dice que un atributo requerido está vacío. Nada se deshabilita ni se rechaza por eso, y
un valor requerido se puede limpiar como cualquier otro: la regla es del kernel
(`MissingRequiredAttribute`, al guardar), y un cliente que la impusiera sería una segunda
formulación de ella.

**Vértices, bajo las filas de objetos, con exactamente una polilínea seleccionada.** Un vértice no
tiene selección propia y cada gesto del canvas sobre uno ya está ocupado, así que aquí es donde se
marca un vértice como ocluido. El encabezado lleva `Vertices` y el conteo de ocluidos, con
`, N unlabeled` añadido solo si un vértice está registrado como `unlabeled`, o `Not recorded` si el
carril no tiene visibilidad; luego un conmutador por vértice, numerados en orden de puntos, en una
cuadrícula de cinco columnas de celdas iguales para alinear los números de tres dígitos, dentro de
un scroll con tope de unas ocho filas. Un conmutador está presionado (`aria-pressed`) cuando está
ocluido y sigue siendo binario; un vértice `unlabeled` está sin presionar como uno visible, pero
lleva un glifo de signo de interrogación, tinta atenuada y `(unlabeled)` en su nombre accesible, así
que nunca se leen igual. Cada pulsación es una edición reversible, y la pista de una línea sobre la
cuadrícula lo dice.

Los conmutadores son **un solo `toolbar` con foco itinerante**: Tab entra por el último conmutador
usado y sale en una pulsación por largo que sea el carril; Left y Right avanzan un vértice, Up y
Down una fila, Home y End saltan a los extremos; Space o Enter conmutan. Pasar el cursor o enfocar
un conmutador **rodea ese vértice en el canvas y escribe su número al lado** (el `highlightedVertex`
del store, junto a la selección y fuera del historial), así se encuentra el "vértice 23" en un
carril. Solo se numera el vértice señalado: cuarenta números sobre la imagen ocultarían el carril
que etiquetan. Ctrl/⌘+Z y Shift+Ctrl/⌘+Z en un conmutador enfocado deshacen y rehacen; consulta la
nota sobre teclado en la versión fijada.

**Correcciones de carril, bajo los conmutadores cuando hay un carril seleccionado y la página admite
escritura.** El vértice en mano es la parada de tabulación de la barra de herramientas, numerado
como `3 / 6` entre los botones anterior y siguiente; Page Up y Page Down saltan diez vértices en un
carril largo. Cada control es una edición reversible, y un control que no puede actuar sigue en su
lugar, `aria-disabled`, con el motivo en su nombre.

| Control | Efecto |
| --- | --- |
| Add (Insert) | Un vértice en el medio del segmento posterior al vértice en mano; toma la visibilidad de ese vértice |
| Delete (Delete) | Elimina el vértice en mano y su visibilidad; se rechaza con dos vértices |
| Nudge (Alt+flechas, Shift para diez) | Mueve el vértice un píxel de imagen, limitado a la imagen; se conservan las coordenadas fraccionarias |
| Extend start / end | Un vértice que continúa la dirección y la longitud del último segmento, registrado `visible` si el carril registra visibilidad; se rechaza cuando el borde de la imagen lo haría quedar sobre el extremo |
| Reverse | Recorre el carril desde su otro extremo, con la visibilidad invertida junto con sus puntos. Nunca se hace implícitamente; `tusimple` rechaza un carril cuya Y no asciende, y esta es la forma explícita de corregir su dirección |
| Split | Corta en un vértice interior en dos carriles de la misma clase, atributos y procedencia; ambos conservan el vértice de corte, así que no se pierde nada |
| Join | Une un carril elegido a este por sus extremos más cercanos. Se rechaza salvo que coincidan clase, procedencia, modelo y atributos. Un vértice coincidente se conserva una sola vez; un carril que no registraba visibilidad se une como `unlabeled`, nunca como una suposición |
| Smooth (Preview, Apply, Cancel) | Acerca cada vértice interior al punto medio de sus vecinos. Los extremos, la cantidad, el orden y la visibilidad de los vértices se mantienen; la vista previa se dibuja, pero no entra al historial hasta Apply |

Un carril nunca se cierra y ninguna de ellas cambia el orden de los vértices. Corregir el carril de
un modelo edita solo la geometría: su procedencia, modelo, confianza y clase se mantienen, así que
sigue en revisión como propuesta.

**Las mismas correcciones en el canvas, con la herramienta de selección.** Una línea bajo los
botones de extensión nombra los dos gestos del canvas.

| Gesto | Efecto | Sin el gesto |
| --- | --- | --- |
| Arrastrar un vértice del carril seleccionado | Mueve solo ese vértice, limitado a la imagen; su visibilidad se mantiene | Nudge (Alt+flechas) |
| Doble clic en un segmento (doble toque en pantalla táctil) | Un vértice en el punto del segmento más cercano al clic, tras el primer vértice del segmento; toma la visibilidad de ese vértice, y un carril que no registra ninguna sigue sin registrarla. Se rechaza sobre un vértice y a más de 15 píxeles de pantalla de la línea | Add (Insert), en el medio del segmento |
| Alt+clic más allá de un extremo, con un carril seleccionado | Un vértice en el puntero, limitado a la imagen, agregado al extremo más cercano; registrado `visible` si el carril registra visibilidad | Extend start / end |

Cada uno es una edición reversible. Alt+clic sobre la línea del carril seleccionado, antes de un
extremo, no hace nada; sobre uno de sus vértices es un arrastre normal; sin carril o con varias
formas seleccionadas, Alt no cambia nada. Una pantalla táctil no tiene Alt, así que allí la
extensión se hace con los botones del panel. El doble clic es el gesto simple porque una sola
pulsación con la herramienta de selección ya es una selección o un arrastre, y Alt porque es el
único modificador que la herramienta de selección no usaba: Ctrl/⌘ y Shift cambian la selección. Una
página de solo lectura no hace ninguno de los dos: allí una pulsación solo selecciona.

En el modo de solo lectura los conmutadores permanecen, **deshabilitados en vez de ocultos**
(`aria-disabled`, así que conservan la parada de tabulación, las flechas y el resaltado en el
canvas), y la pista desaparece, porque no se puede pulsar nada: lo registrado sigue valiendo la pena
leerlo allí.

**Lo desconocido sigue desconocido hasta que alguien lo diga.** Una polilínea cargada sin
`visibility` la mantiene como desconocida, y guardarla sin tocar no envía ninguna clave
`visibility`, así que no se escribe nada que nadie haya juzgado. El primer conmutador es un juicio
sobre todo el carril y registra la lista completa: el vértice presionado `occluded` y los demás
`visible`. Quien lo presiona está mirando el carril dibujado sobre la imagen, y dejar un vértice sin
presionar es decir que se ve: la misma lectura que recibe una polilínea recién dibujada. Quitar una
marca también registra `visible`. Así, el editor nunca escribe `unlabeled`; un estado que llegó de
otro lugar (una importación, un agente) se conserva como está hasta que alguien presione ese
vértice. Una polilínea recién dibujada registra cada vértice como `visible`. Las ediciones mantienen
la lista alineada con los puntos: un carril o vértice movido la conserva, un vértice insertado toma
el estado del vértice anterior (así que uno añadido dentro de un tramo ocluido sigue ocluido) y un
vértice eliminado se lleva su propio estado.

**Precisión, bajo las filas de objetos si la selección contiene una caja, una caja rotada, un
polígono o una línea.** Un encabezado `Precision` indica cuántas formas están seleccionadas. Lo que
aplica se lee de `selectionTransforms`; un control que no aplica a esta selección sigue en su lugar,
`aria-disabled`, con el motivo en su nombre y tooltip. Cada edición es un paso reversible y cambia
solo la geometría, así que la propuesta de un modelo conserva su procedencia, modelo y confianza.

| Control | Se muestra para | Efecto |
| --- | --- | --- |
| X, Y, W, H | Una caja | Se escriben en píxeles de imagen. Enter o salir del campo confirma, Escape restaura el valor. Un valor que no es un número, menor de 3 px o fuera del borde de la imagen se rechaza, no se recorta, con el motivo bajo los campos |
| Centre X, Centre Y, W, H, Angle | Una caja rotada | Igual, con el ángulo en grados. La caja se guarda en forma canónica (el ancho es el lado más largo, el ángulo de −90° a 90°), así que escribir una altura mayor que el ancho los intercambia y gira el ángulo 90°. Solo el centro debe estar en la imagen |
| Move (flechas) | Cualquier selección | Mueve todas las formas seleccionadas un píxel de imagen, diez con Shift, por igual, acortada para que cada una quede en el encuadre. En el canvas las flechas hacen esto mientras exista tal selección, en vez de cambiar de fotograma; Escape suelta la selección y las flechas vuelven a cambiar de fotograma. Una articulación seleccionada conserva las flechas. Se rechaza si hay un tag seleccionado |
| Rotate − / + con un paso de 1°, 15° o 90° | Una selección con una caja rotada | Gira cada caja rotada sobre su propio centro hasta el siguiente múltiplo del paso. Se rechaza salvo que todas las formas seleccionadas sean cajas rotadas |
| Align left / centre / right / top / middle / bottom | Dos o más formas | Mueve cada forma en un eje para que su extensión se alinee con el borde o el centro de la selección; una caja rotada cuenta por sus esquinas. Se rechaza, no se recorta, cuando una forma saldría de la imagen |
| Space horizontally / vertically | Tres o más formas | Mantiene las dos formas más externas y mueve las demás para que los espacios entre vecinas sean iguales. Se rechaza si hay un tag seleccionado o cuando las formas ya están espaciadas por igual |
| Merge | Dos polígonos | Une en el primero dos polígonos de una misma clase que comparten una serie de aristas; el segundo se elimina. Se rechazan los polígonos superpuestos, y un par que quedaría disjunto o encerraría un hueco se rechaza remitiendo al pincel de máscara, que admite ambos casos |

**Un polígono seleccionado** agrega debajo su lista de vértices y herramientas. La lista de vértices
es la barra de herramientas del carril (las flechas y las teclas Home, End y Page cambian de
vértice; Alt+flechas empujan, Shift para diez; Insert agrega; Delete elimina), donde una pulsación
elige el vértice en mano en vez de marcarlo como ocluido; el vértice en mano se rodea en el canvas.
Anterior y siguiente dan la vuelta al anillo. Delete se rechaza con tres vértices. *Cut from vertex
n to…* lista solo los vértices a los que un corte puede llegar (no un vecino, ni uno cuya cuerda
salga del polígono o corra por su borde), y *Split* crea dos polígonos que comparten la cuerda, el
nuevo copiando los demás campos. *Snap dragged vertices to other shapes* hace que un vértice de
polígono arrastrado caiga sobre el vértice de otra forma, o si no sobre su borde, dentro de la
tolerancia de agarre. *Simplify* toma una tolerancia en píxeles (control deslizante o número) y
declara `7 → 4 vertices`; *Preview* dibuja el resultado en el canvas sin entrar al historial ni
dejar que se dispare el autoguardado, *Apply* lo conserva como un paso, *Cancel* lo descarta y deja
el historial como estaba. Una tolerancia que no quitaría nada, que dejaría menos de tres vértices o
que haría que el polígono se cruzara consigo mismo se rechaza con ese motivo.

En el modo de solo lectura los valores siguen legibles, los campos son de solo lectura y toda
edición está deshabilitada con *Viewing only*. Allí las flechas cambian de fotograma.

**Tracks (una columna junto al rail), en un fotograma de una fuente secuencial.** Un
[track](../annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks) sigue
un objeto a través de las apariciones en fotogramas de una fuente de video, secuencia de imágenes o
secuencia de nubes de puntos. El botón Tracks del rail (`tool-tracks`, el glifo de tracks) abre y
cierra una columna de altura completa entre el rail y la imagen, que contiene la región, tanto en un
escaneo como en una imagen. **Nunca cubre la imagen**: una imagen ajustada se reajusta al espacio
restante, y una vista con zoom o desplazada conserva su zoom, igual que una forma que se está
dibujando. El resto de la página sigue funcionando a su lado, así que se puede seleccionar, dibujar
o corregir un objeto con los tracks a la vista. El glifo de track de una fila de objeto (cuando el
track es lo que muestra su estado) y el *Show track* de su menú también la abren, en ese track. El
botón del rail la cierra, y también Escape pulsado dentro de ella, que devuelve el teclado al
canvas; Escape en el canvas sigue siendo del canvas. Si se abre con una pulsación, el canvas
conserva el teclado; si se abre desde el teclado, la columna toma el foco. Solo uno de Tags y Tracks
está abierto a la vez, y pasar a otro fotograma lo mantiene abierto. La columna mide 360px de ancho
y nunca se desplaza en horizontal. El panel lateral sigue a su lado desde una ventana de 1128px; en
una más angosta, los tracks ocupan el lugar del panel lateral hasta que se cierran, con un ancho que
baja hasta 256px en el mínimo de 768px, y un control que necesita el panel lateral (`C`, *Edit
attributes*) los cierra primero. La lista tiene su propio scroll, tan alto como lo permitan las
herramientas de abajo y nunca menor que una docena de filas, menos el título de una fuente; la
columna se desplaza cuando no caben ambos, y una fila enfocada bajo la barra de acciones fija de la
revisión de propagación se desplaza hasta quedar libre de ella. El botón está cuando el fotograma
pertenece a una secuencia cuyos tracks se leyeron, y también cuando esa lectura falló, para declarar
ahí el fallo. La región lee las apariciones del fotograma en cada fuente
(`GET /projects/{id}/assets/{id}/occurrences`) y se renderiza solo cuando hay alguna; el fotograma
de una carpeta y una carga sin secuencia no tienen ninguna. Un escaneo de una secuencia de nubes de
puntos tiene la misma región, las mismas escrituras y los mismos rechazos que una imagen, con sus
cuboides donde una imagen tiene sus formas. Bytes idénticos importados en dos secuencias son un solo
activo en ambas, y cada fuente conserva sus propios tracks, así que la región lee y lista los tracks
de cada fuente a la que pertenece el fotograma; con más de una, los tracks de cada fuente van bajo
su nombre (cada uno leído de `GET /sources/{id}`, solo cuando hay más de una), y el nombre de un
track, una insignia y el resultado de una escritura nombran también la fuente (`car 7 in drive-b`).
Las fuentes del mismo nombre también dicen cuándo se importó cada una
(`drive.mp4 (imported Dec 1, 2026, 9:30 AM)`), con su posición entre las del mismo minuto
(`…, no. 2`). El título permanece a la vista mientras sus filas se desplazan. Un nombre aún no leído
encabeza sus tracks con `Reading the name…`, uno que no se puede leer con `Name not read`, con el
fallo declarado bajo la región, y entonces un resultado no nombra ninguna fuente en vez de un
sustituto. Una lectura que falla lo dice en el lugar de la región, con *Try again*, si no hay otra
cosa que mostrar; una fuente cuyos tracks no se pueden leer lo dice bajo su propio título, junto a
las fuentes que respondieron; una relectura posterior que falla lo dice bajo los tracks que aún
muestra. El encabezado lleva `Tracks`, el conteo de todas las fuentes y un `+` que inicia un track
desde el objeto seleccionado; luego una fila por track de la fuente en orden de creación: muestra de
color, el nombre del track (su clase y su ID importado; si no, `#n` en orden de creación, pues un
track no tiene nombre propio), `here` cuando observa este fotograma y cuántos fotogramas observa.
Pulsar una fila sigue ese track: una regla de acento a la izquierda y un tinte, como en una fila de
clase, porque ambas son una elección de con qué trabajar y no algo en la imagen. El seguimiento se
mantiene por encima del fotograma, así que sobrevive al cambio de fotograma, y la fila seguida se
trae a la vista.

El track seguido se abre bajo la lista: su situación en este lote en una línea
(`3 of 4 settled in this batch · 2 outside it`, desde `GET /tracks/{id}/status`, derivada en cada
lectura), `‹` y `›` a cada lado de su posición en este fotograma (`On this frame at source 12`), y
luego las escrituras. **Un fotograma tiene dos números, y el panel dice ambos.** El editor cuenta
los fotogramas de una tarea desde 1 (`Frame 2 of 40`); una fuente numera sus posiciones, y un clip
no tiene por qué empezar en 0. Dondequiera que el panel nombre un fotograma (una fila de propuesta,
una semilla, un chip de fotograma clave, una celda de la línea de tiempo, el resultado de una
escritura, una reparación, los fotogramas clave de una repropagación, un deshacer rechazado), dice
ambos, de una sola forma (`Frame 2 · source 41`, `frameName` en `trackTimelineModel.ts`), y
`Source frame 41` para un fotograma que la tarea no tiene. Un rango o una lista de fotogramas (los
campos de fotograma, el tramo de una ejecución, una vista previa de aceptación, los fotogramas que
invalidó una corrección, lo que elimina un deshacer) va en posiciones de la fuente y lo dice
(`source frames 41–48`), salvo que una lista de uno nombra su fotograma de ambas formas.

**Un paso abre el activo de la observación anterior o siguiente del track, por la misma ruta de
guardar primero que el stepper**, y solo un activo que esta tarea contiene: las
observaciones sobre activos que pertenecen a otra tarea (el resto de una secuencia que un lote de
corrección no tomó) se pasan por alto, y el fotograma al que se llega dice
`Passed over 2 frames outside this job.` Cuando nada en la tarea está en esa dirección, la flecha
permanece, deshabilitada y con su motivo (`No later frame on this track`, o
`Every later frame of this track is outside this job (3)`). Los huecos no requieren nada: un track
termina donde terminan sus observaciones y reaparece en la siguiente. Un fotograma cuyos bytes se
repiten en dos posiciones es un activo en dos apariciones, así que la última posición a la que se
llegó es lo que distingue a las dos. En un escaneo, un paso, o una pulsación sobre la insignia de
track de un cuboide, también selecciona allí el cuboide que sigue el track, una sola vez, con el
resaltado de selección del escenario, así que avanzar te mantiene en el mismo objeto. Una selección
hecha antes en ese escaneo se conserva, y llegar a un escaneo por navegación normal no selecciona
nada; en una imagen la selección no se toca.

**Dos escrituras, ambas de una tarea, ambas juzgadas por el kernel.** *Add selected object* observa
aquí el único objeto dibujado seleccionado, y *Remove from track* quita aquí la observación del
track; el objeto permanece, como el kernel lo conserva. El `+` inicia un track de la clase del
objeto que observa el objeto, en una escritura: un rechazo no deja ningún track y dice por qué.
Agregar e iniciar guardan primero, así que un objeto recién dibujado se almacena antes de que un
track lo nombre, y un guardado rechazado se detiene ahí con su propio aviso; quitar solo nombra la
aparición y no necesita guardar. El resultado de una escritura queda por encima del fotograma, así
que uno que llega tras un paso se sigue mostrando. Cuando este fotograma ocupa varias posiciones de
su fuente, una escritura pregunta cuál (`At frame 1 · source 4`); iniciar un track en un fotograma
de varias fuentes pregunta qué posición de qué fuente (`At frame 1 · source 0 in drive-b`), y
agregar nombra una posición solo de la fuente del track seguido, pues un track nunca abarca dos.
Quitar depende de que el fotograma declare `annotate`; agregar e iniciar, de que declare `observe`,
cosa que un fotograma con etiquetas de un modelo que nadie ha juzgado aún no hace. Si no, cada uno
se retiene con su motivo: `Viewing only`, el código `withheld_actions` del fotograma como texto del
vocabulario único (`ASSET_NOT_JUDGED`: primero confirma o edita las etiquetas del modelo),
`Select one drawn object to add it`, `That object is already on car 7`,
`The track already follows an object on this frame`. Un objeto de otra clase se lista y se rechaza,
como el menú de reasignación rechaza una geometría: `This track follows “car”`. Una forma de un tipo
distinto del que el track declara en `geometry_kind` (una caja rotada cuenta como caja) se rechaza
igual, con la redacción `TRACK_GEOMETRY_MISMATCH` del kernel. En un escaneo un track solo sigue
cuboides, así que una polilínea seleccionada se retiene en ambas escrituras con
`A track follows a scan's cuboids only — a polyline cannot be on one.`, y una escritura de track que
el kernel rechaza con `INVALID_ANNOTATION` se dice como esa regla, para una imagen o un escaneo. Lo
que solo el kernel puede saber (un activo que pertenece a otra tarea, una declaración
desactualizada) es su rechazo, renderizado como texto bajo la región; lo aplicado también se dice
allí (`Added at frame 1 · source 4`). Por qué se retiene el `+` también se escribe bajo el
encabezado de Tracks (`New track: Select an object to start a track from it`) y es la descripción
del botón, así que se encuentra sin pasar el cursor; una escritura de track en curso no se anuncia
allí, y así la línea no parpadea. Cambiar la clase de un track y eliminar un track no se ofrecen en
el editor; dividir y unir sí, abajo.

**La línea de tiempo de la secuencia** está bajo los tracks: una celda por aparición de la fuente
(`GET /sources/{id}/occurrences`), nunca por activo, así que un fotograma con bytes repetidos son
dos celdas. Las observaciones del track seguido rellenan la celda, un fotograma que no está en él es
una celda atenuada, y un fotograma que pertenece a otra tarea es un contorno discontinuo que no se
puede abrir (`Another job holds this frame`). Una franja fina sobre cada celda lleva el progreso del
fotograma en los tintes del punto de progreso, sin su forma, y un fotograma que no declara
`annotate` dice por qué en su nombre. La celda de la aparición en pantalla se rodea. Una fila de
marcas bajo las celdas indica, con un icono de lucide y en el nombre de la celda, nunca solo con
color: un **fotograma clave revisado** (`Diamond`: un fotograma con etiquetas en un progreso que una
persona juzgó, `annotated`, `review_pending` o `accepted`, la regla de fotograma clave del kernel;
no es un concepto nuevo) y, una vez que una propagación respondió, la propuesta de cada aparición
como **pendiente** (`CircleDashed`), **aceptada** (`Check`), **obsoleta** (`TriangleAlert`) o
**rechazada** (`X`), y un **hueco** (`Minus`) donde la ejecución llegó a un fotograma y no propuso
nada; la leyenda nombra cada marca mostrada. Una celda comparte el ancho de la fila con no menos de
20px y lleva una marca de 16px; una secuencia larga salta a más filas, se desplaza internamente
desde unas cinco con el fotograma visible a la vista, y nunca en horizontal. Las dos apariciones de
un fotograma repetido llevan sus propias marcas. La franja es una sola parada de tabulación: las
flechas, Home y End se mueven entre celdas, y una pulsación, o Enter, abre esa aparición por la
misma ruta de guardar primero que un paso. Al lado, `‹ gap ›` va al fotograma anterior o siguiente
que le falta al track seguido (solo entre su primera y última observación, pasando por alto los
fotogramas fuera de la tarea), y las flechas arriba y abajo siguen el track anterior o siguiente.
Las teclas son `b` / `f` a lo largo del track seguido, `shift+b` / `shift+f` hacia sus huecos, y `m`
/ `shift+m` al track siguiente o anterior, listadas en la hoja de atajos mientras el fotograma
pertenece a una secuencia; cada una no hace nada donde no hay adónde ir. Una puntuación se muestra
solo donde la respuesta HTTP la trae: una observación almacenada no tiene, una caja propuesta tiene
la de su detector, nombrada en la celda como puntuación de modelo sobre 1 y no como probabilidad.
Una celda cuyas propuestas propagadas puntúan todas bajo para su ejecución lleva un `ChevronsDown`
junto a su marca y *score low for this run* en su nombre, con su propia entrada en la leyenda; los
fotogramas de un track en vista previa nunca se marcan como bajos.

Un botón de ayuda (`CircleHelp`, *What the marks mean*) cierra la fila de la leyenda y abre un
popover que explica cada signo que una celda puede dibujar, cada uno junto al mismo icono o muestra
y las palabras que usa la leyenda; el nombre de la celda dice las mismas palabras, nombrando el
progreso del fotograma, la puntuación de la propuesta o el motivo del bloqueo donde la leyenda tiene
una palabra general. Lista la franja de progreso con una muestra por tinte (*annotated* y *accepted*
comparten uno, y la franja omite la forma del punto de progreso); en la celda, *on the track*, *not
on the track*, *outside this job*, *on the track, outside this job*, *dimmed* (no se puede escribir
aquí; el nombre de la celda dice por qué), *this frame* (rodeada), *frames missing* (una línea fina
antes de una celda donde la fuente no tiene fotogramas en medio) y *run stopped: frame already has
work* (una muesca de advertencia); la barra discontinua de la propuesta en vista previa; cada marca;
*score low for this run*; y la línea de *run range* bajo las celdas, que es el rango del formulario
de seguimiento, dibujada en cuanto el formulario tiene uno válido, también antes de cualquier
ejecución. Bajo la lista dice las reglas de puntuación: una puntuación cruda del modelo de 0 a 1,
nunca un porcentaje ni una probabilidad; bajo es relativo a su ejecución, necesita al menos cuatro
propuestas cuyas puntuaciones estén separadas por al menos 0.05, y nunca divide un empate en el
corte (0.1, 0.1, 0.5 y 0.9 no marcan nada); bajo y obsoleto son signos distintos. Enter o Space lo
abre, el foco entra en él, y Escape cierra solo el popover (los tracks alrededor quedan abiertos) y
devuelve el foco al botón.

**Corregir el track seguido desde este fotograma**: *Split here* lo corta en esta aparición
(`POST /jobs/{id}/tracks/{id}/split`), *Merge…* incorpora otro track de la misma fuente (`…/merge`),
y *Reset from here* quita del track, en una solicitud, sus observaciones aquí y posteriores
(`…/unobserve`), dejando los objetos; un fotograma que no declara `annotate`, o que pertenece a otra
tarea, se queda y se nombra. Cada uno pregunta primero, en línea, y dice que el cambio se guarda al
instante y fuera del historial de deshacer. *Track again from here* rellena el rango de la ejecución
de seguimiento desde este fotograma, y se retiene mientras una ejecución siga trabajando. Un rechazo
es del kernel, en el vocabulario único (`TRACK_SPLIT_EMPTY`, `TRACK_CLASS_MISMATCH`, …); un reinicio
rechazado dice que no se quitó nada.

**Seguimiento con un detector** (*Track with a detector*) ejecuta [detección y
asociación](../inference.md#tracking-through-a-sequence) sobre un rango de la secuencia: un primer y
un último fotograma (rellenados desde el fotograma visible con *From this frame* / *To this frame*,
a lo sumo 300 apariciones, y posiciones que la fuente tiene), un detector cuya oferta `detect`
responde en cajas, cómo se le pregunta cuando responde tanto a palabras como a su propia lista de
clases, y los ajustes de enlace con los límites del kernel. *Propagate a mask* se muestra y se
retiene: `Prompted temporal mask propagation is not supported`. El progreso de la ejecución, una
cancelación solicitada, una ejecución cancelada o fallida y un rechazo se explican en texto; no se
escribe nada hasta un Accept. Lo que propuso se lista con el modelo, la revisión, el runtime, el
prompt, `greedy_iou_v1` y los parámetros, cada track con su tramo y confianza media; el ojo
previsualiza uno en la línea de tiempo como una fila discontinua bajo las celdas, separada de todo
lo almacenado; una ejecución que se detuvo en un fotograma que ya tenía trabajo marca esa celda y
dice por qué. Rechazar o descartar no envía nada; *Accept selected* guarda primero, luego envía sin
cambios los tracks elegidos con su origen, todos o ninguno, y vuelve a leer cada fotograma que pueda
tocar; mientras está en curso, la selección y los rechazos quedan retenidos. Un cambio de tarea, de
versión fijada del esquema, de revisión del detector o de rango, o un rechazo `PROPOSAL_STALE` /
`PROPOSAL_MISMATCH`, descarta las propuestas con el motivo; nada se vuelve a pedir por sí solo. Una
ejecución que sigue trabajando nunca se descarta (su respuesta se juzga cuando la tiene), y otra
secuencia en pantalla solo oculta la revisión hasta que vuelve la secuencia de la ejecución. La
ejecución y la revisión viven por encima del fotograma, así que avanzar las conserva.

**Propagación desde fotogramas clave** (*Propagate from keyframes*) lleva un objeto desde sus
fotogramas clave revisados a través de un rango de la secuencia con la [sesión de secuencia de un
modelo](../annotations.md#propagating-from-keyframes), por las [rutas
REST](../surfaces.md#sequence-auto-labeling-over-rest). Las semillas se ofrecen desde las
observaciones del track seguido y del objeto seleccionado aquí una vez guardado; una en un fotograma
que nadie juzgó aquí, en el fotograma de otra tarea, o que no sea una caja o una máscara, se lista
deshabilitada con el motivo. Las semillas se listan por posición, así que elegir una o seleccionar
un objeto nunca mueve una fila. El formulario se abre ya completado. El fotograma clave es el del
fotograma abierto cuando puede sembrar una ejecución (primero el del objeto seleccionado); si no, el
único que puede; si hay varios para elegir, ninguno se marca. La dirección (*Backward*, *Both ways*,
*Forward*) empieza en *Forward*, o en *Backward* cuando ningún fotograma sigue al fotograma clave.
El rango llega hasta el siguiente fotograma clave listado del objeto, que deja fuera, o tan lejos
como cubre una ejecución. Estos valores por defecto son del panel: una solicitud igual nombra cada
uno. Un fotograma clave marcado o desmarcado, una dirección o un rango definido a mano nunca se
reemplaza, y un rango que nadie editó sigue a los fotogramas clave y la dirección. El rango es un
primer y un último fotograma (*Fit to the keyframes* rellena a lo sumo 300 apariciones del lado que
nombra la dirección, o *From this frame* / *To this frame*), y el panel cuenta los fotogramas que
alcanzan las semillas (un recorrido se detiene antes de otro fotograma clave o de la imagen propia
de una semilla), los que el servidor omitirá y, como cada fotograma clave responde por sí mismo,
cuántas propuestas como máximo cuando un fotograma entre dos fotogramas clave recibe una de cada
uno. Los fotogramas clave y el modelo comparten la primera fila del panel, y la dirección, el rango
y *Propagate* la segunda, así que el lanzamiento queda al alcance en una pantalla baja. Un objeto
seleccionado elegido sigue elegido al pasar a otro fotograma; un fotograma clave de track elegido
que ya no se ofrece sigue listado y bloquea el lanzamiento hasta desmarcarlo. *Propagate* se
retiene, indicando lo primero que hay que corregir, cuando no hay fotograma clave, los fotogramas
clave son de dos clases, el rango no contiene todos los fotogramas clave, se sale de la secuencia o
abarca más de 300 fotogramas, cuando las semillas no alcanzan nada en el rango, y cuando ningún
fotograma alcanzado admite una propuesta, contando esos fotogramas según lo que bloquea a cada uno:
etiquetas de modelo sin revisar, en revisión, aceptado, omitido o fuera de esta tarea. Cuando la
tarea cuenta más fotogramas que los cargados por la página, un fotograma que falta en la lista no se
juzga: el lanzamiento sigue disponible, el rango dice cuántos debe comprobar el servidor, y el rango
por defecto igual se detiene antes de un fotograma clave situado en uno de ellos. Lo que está mal se
dice con discreción bajo el rango en cuanto se marca un fotograma clave, se edita el rango o se
pulsa lanzar. La propagación no escribe el fotograma visible, así que depende de la tarea, no del
fotograma: se retiene mientras la tarea no declare `pre_label` (la declaración de la tarea para una
ejecución de modelo desatendida en ella, un lote abierto y una tarea sin terminar, pues ninguna
acción declara la propagación en sí), y el servidor juzga de nuevo si cada fotograma admite una
propuesta. *Propagate* guarda primero, así que una semilla dibujada o editada aquí se lee tal como
quedó guardada. La lista de modelos pone primero los checkpoints SAM 2.1; ninguna capacidad de
modelo declara una sesión de secuencia, así que otro modelo sigue ofreciéndose con una nota y su
ejecución falla como `SEQUENCE_SESSION_UNSUPPORTED`, explicado en texto. El sustituto incorporado en
la revisión `sequence` funciona, así que no lleva nota. El progreso de la ejecución es una barra y
`done` de `total` fotogramas; *Cancel the run* pide a la cola que la detenga, y una ejecución
cancelada conserva para revisión las propuestas de los fotogramas que respondió y dice cuántos nunca
se consultaron. Una ejecución que no propuso nada lo dice y solo ofrece *Dismiss*, sin nada que
aceptar ni rechazar. La revisión cuenta `N proposals on M frames` (cuando ambos difieren dice que un
fotograma entre dos fotogramas clave recibe una propuesta de cada uno) y sus conteos de estado son
de propuestas. Lista cada propuesta con su fotograma, su fotograma clave, su puntuación y el estado
del kernel (`POST .../sequence-proposals/review`, releído tras cada escritura en la tarea); un
rechazo se envía solo con la revisión, nunca se almacena y se puede revertir; la lista muestra un
rechazo o su reversión al instante, mientras que solo los estados aceptado y obsoleto del kernel
prevalecen sobre él. La fila de una propuesta obsoleta dice cada causa que la revisión nombra en
`reasons`, cada una con palabras de una tabla (`STALE_REASON_WORDS` en `propagationModel.ts`): un
fotograma clave editado, eliminado o ya no juzgado, otra versión del esquema, el modelo de la
conexión, el rango, la imagen o el progreso del fotograma, una etiqueta confirmada desde entonces, o
una ya propagada sobre el fotograma; una causa que esta compilación no conoce se lee *something the
run relied on changed*, y una revisión que no nombra ninguna recurre a la lectura propia del
cliente.

**Tras una corrección** (un fotograma clave editado, eliminado o agregado, o cualquier otra cosa que
deje propuestas obsoletas), la revisión encabeza su lista con *N suggestions invalidated — source
frames …* (una sola por nombre, *frame 2 · source 41*) y las distintas causas. *Repropagate affected
frames* es la única forma de recalcular, y nunca se ejecuta sola: guarda primero, luego envía sin
cambios el origen y las propuestas de la ejecución con los fotogramas clave de la ejecución (por la
etiqueta que cada uno nombró, que el servidor lee tal como está ahora), más cualquier fotograma
clave marcado en el formulario que sea una observación del track de la ejecución (el track seguido,
cuando contiene uno de los fotogramas clave de la ejecución), a
`POST .../sequence-proposals/refresh`, que no escribe nada. Desmarcar un fotograma clave en el
formulario nunca quita uno de los de la ejecución, y un fotograma clave de otro objeto de la misma
clase nunca se envía; la nota del grupo nombra lo que se envía (*From the run's keyframe on frame 2
· source 41 and keyframe on frame 5 · source 44 added from its track as they are now, plus any label
accepted from it that you edited since*). El servidor agrega cada una de esas etiquetas editadas
como fotograma clave del mismo objeto, así que los fotogramas clave de la ejecución actualizada la
incluyen. Se retiene, con el motivo, según la misma declaración de la tarea que *Propagate*, con una
ejecución o aceptación en curso, mientras se deshaga o rehaga una aceptación y mientras trabaje otra
repropagación; cuando una causa de obsolescencia es otra versión del esquema o el modelo de la
ejecución, que una repropagación no puede resolver, se retiene y dice que hay que proponer de nuevo.
Mientras trabaja, el grupo dice hasta dónde llegó y ofrece *Cancel repropagation* (la cancelación de
la cola), que toma el foco, y *Accept selected* se retiene. Cuando tiene éxito, sus propuestas
reemplazan la lista: la selección, los rechazos y el último rechazo masivo siguen a cada propuesta
trasladada hasta su nuevo ID, y una propuesta reemplazada o recalculada sale de ellos y de la
imagen; el resultado dice qué fotogramas de la fuente se recalcularon, cuántas sugerencias son
nuevas, conservadas o reemplazadas, y el foco pasa a él. Las etiquetas aceptadas y todos los
fotogramas que no afectó quedan intactos. Una ejecución cancelada, una fallida, una en la que algo
de lo que dependía cambió mientras corría (`PROPOSAL_STALE`, que la ejecución reporta igual para un
fotograma clave, la versión fijada del esquema y el modelo, así que el texto no adivina cuál), o una
que no se puede leer mantiene la lista mostrada y lo dice. Descartar la ejecución, o lanzar otra,
olvida una repropagación que siga trabajando, y una cuya respuesta llega para una ejecución que ya
no se muestra lo dice y no reemplaza nada.

**Propagation jobs** lista, bajo la revisión, las tareas en segundo plano
`annotation.sequence_proposal` y `annotation.sequence_refresh` de la secuencia
(`GET /background-jobs`), las que esta página inició para la fuente y las resueltas cuya respuesta
nombra esta tarea y esta fuente, de la más nueva a la más antigua, cada una con su estado (*queued*,
*running* con los fotogramas respondidos, *done*, *failed*, *cancelled*) y un *Cancel* para la que
siga en cola o en ejecución; cancelar una mueve el foco a su fila. Se lee una vez mientras el
formulario está abierto o la página ha iniciado una ejecución para la fuente, y solo se sondea
mientras una ejecución iniciada por esta página para la fuente esté en cola o en ejecución: la
ejecución de otra persona o de otra secuencia nunca la mantiene sondeando. Cada respuesta se recorta
a las ejecuciones de secuencia, y sus resultados, que llevan cada propuesta, no se conservan. No
aparece si no hay ninguna; una lista que no se puede leer lo dice.

**Una propuesta se dibuja en su fotograma mientras se evalúa.** Una propuesta pendiente marcada en
el fotograma visible, y la fila señalada o enfocada, se dibujan sobre la imagen con el contorno
discontinuo que lleva toda forma aún no almacenada, en el color de la clase sobre un relleno claro,
la señalada con halo, así ninguna se toma por una etiqueta almacenada; nunca se almacenan ni se
pueden pulsar. Solo se dibujan cajas o máscaras, y solo las del fotograma visible. Una propuesta
sale de la imagen cuando se desmarca, acepta, rechaza o descarta; la fila bajo el cursor se dibuja
sobre la enfocada, que vuelve a dibujarse cuando el cursor se va; ambas se sueltan cuando se cierra
el popover, así que las marcadas quedan para juzgarse con el popover cerrado. El enlace de fotograma
de una fila conserva ambas cosas: el fotograma que abre dibuja las propuestas marcadas y la fila
seguida ahí, que recupera el foco en la lista, así que se suelta como cualquier fila enfocada. Con
el popover cerrado el dibujo proviene de lo último leído: un guardado no relee ningún estado y una
ejecución no se sondea hasta que el popover vuelve a abrirse.

**La puntuación de una propuesta no es una probabilidad.** La respuesta HTTP lleva un `confidence`
por propuesta, una puntuación cruda del modelo en [0, 1] que nada declara calibrada, así que la fila
dice *Score 0.87* junto a un medidor corto cuya longitud es la puntuación (nunca un porcentaje), y
su nombre, su tooltip y la descripción de la casilla de la fila dicen *Model score 0.87 of 1 — a raw
model score, not a probability; it is not calibrated.* La celda de la línea de tiempo dice lo mismo
en breve. **Low for this run** (`ChevronsDown`, con palabras) marca las propuestas en el cuarto más
bajo de las puntuaciones de la ejecución; es relativo a esa ejecución y no es un umbral. Una
ejecución de menos de cuatro propuestas, o una cuyas puntuaciones están a menos de 0.05 entre sí, no
marca ninguna, y las puntuaciones empatadas se tratan igual: un empate que excedería el cuarto no se
marca. Bajo y obsoleto son señales distintas con su propio icono y palabras, así que una propuesta
obsoleta con puntuación baja muestra ambas. La redacción vive en un solo lugar (`scoreWords`,
`LOW_FOR_RUN_NOTE` en `trackTimelineModel.ts`; la regla es `lowForRun` en `propagationModel.ts`).

**De dónde vienen** es un desplegable al inicio de la revisión (un botón que se abre y cierra con
Enter o Space) que nombra el ID del modelo, su revisión, la referencia del modelo, el runtime (o
*not recorded*), el algoritmo, la dirección, el rango de fotogramas y los fotogramas clave. Cada
fila conserva junto al fotograma su fotograma clave y si un fotograma clave más cercano también
respondió (su orden de cercanía), también en la descripción de la casilla. La respuesta HTTP no
lleva para una propuesta tipo de puntuación, calibración, oclusión ni señal de incertidumbre de
asociación, así que la revisión no muestra ninguno; solo se muestran la puntuación, el orden de
cercanía, el fotograma clave y el origen de la ejecución.

**La revisión masiva** elige propuestas de a una con sus casillas, o varias a la vez: *All pending*
toma cada propuesta pendiente, una por imagen (la del fotograma clave más cercano cuando una imagen
tiene dos); *Invert selection* (su tooltip: intercambia cuáles propuestas pendientes están
seleccionadas y no rechaza nada; se retiene, con el motivo bajo la fila, cuando no hay nada
pendiente) funciona imagen por imagen (una imagen con una propuesta pendiente seleccionada queda sin
ninguna, y cada otra imagen toma su propuesta pendiente del fotograma clave más cercano), así que
nunca elige dos en una imagen; *Clear* vacía la selección; *Source frames from … to …* con *Add
these frames* agrega las propuestas pendientes de ese rango, y el rango se vacía cuando se completa
una aceptación; y, cuando una ejecución tiene más de un fotograma clave, *Add from keyframe* agrega
las propuestas pendientes que respondió un fotograma clave, y cada botón las cuenta. Agregar
conserva una propuesta por imagen: una imagen que ya tiene una propuesta pendiente seleccionada la
conserva, mientras que una propuesta seleccionada que desde entonces quedó obsoleta o fue aceptada
no ocupa ninguna imagen. Solo se puede marcar la casilla de una propuesta pendiente; una propuesta
seleccionada cuyo estado la revisión luego lee como aceptada u obsoleta permanece en la selección,
desmarcada, para que la vista previa diga qué fue de ella, y nunca se envía. Una ejecución lleva un
objeto, así que seleccionar por objeto es seleccionar la ejecución completa; la revisión no ofrece
agrupación entre ejecuciones.

*If you accept* previsualiza la aceptación; su primera línea, un resumen corto (qué almacena, en qué
fotogramas, todo o nada), es la única parte que se anuncia al cambiar. En qué se basa cada línea:
los estados (qué se envía, qué ya está aceptado y no se envía de nuevo, qué se lee como obsoleto y
no se envía) son la respuesta de revisión del servidor; hasta que esa respuesta se lea para la
solicitud actual (una respuesta anterior mostrada mientras se pide la siguiente no cuenta), la vista
previa dice que los estados aún no se leyeron y el servidor juzga de nuevo cada propuesta. Cuáles de
los fotogramas enviados ya tienen etiquetas sale del listado de activos de la tarea (su conteo de
etiquetas), y cada propuesta se agrega junto a ellas; no se cambia nada almacenado. Dos propuestas
en una imagen es algo que el cliente calcula a partir de la regla de una por imagen que impone el
servidor (que las rechazaría como `PROPOSAL_MISMATCH`), así que *Accept selected* se retiene con ese
motivo en vez de enviarse, y la vista previa entonces dice *Accept is withheld:* y el motivo, con un
icono de advertencia, y no dice nada de lo que haría almacenar. Solo una fila pendiente tiene botón
de rechazo; una fila aceptada u obsoleta no tiene ninguno. *Reject selected* rechaza de una vez
todas las propuestas pendientes seleccionadas y *Undo reject* revierte exactamente ese rechazo,
volviendo a dejar esas propuestas pendientes y seleccionándolas de nuevo una por imagen. Ambos se
muestran en pantalla y se anuncian en un mensaje cortés y breve que dice la verdad: cuántas se
seleccionaron de nuevo y cuántas quedaron pendientes porque su imagen ya tenía una propuesta
elegida; la siguiente acción borra ese mensaje y el resultado de la última aceptación. *Undo reject*
se muestra solo mientras haya un rechazo que deshacer; pulsarlo mueve el foco a *Reject selected*.
*Clear* sigue en su lugar, retenido con un motivo, sin selección. Un control retenido aquí (*Accept
selected* incluido) se dibuja atenuado, con el cursor de no permitido y sin fondo al pasar el cursor
ni efecto de pulsación, pero sigue siendo enfocable con su motivo como tooltip. *Accept selected*,
*Reject selected* y *Discard all* están en una barra que permanece al pie del popover mientras la
lista se desplaza. Un rechazo (el de una fila o el de la selección) es del revisor: vive en esta
pantalla, viaja solo con la solicitud de revisión (`rejected`), nunca se almacena y se olvida cuando
la ejecución se descarta o se lanza otra.

*Accept selected* guarda primero y luego envía solo las propuestas pendientes seleccionadas, sin
cambios y con su origen (`POST .../sequence-proposals/accept`); el servidor las almacena todas o
ninguna. Una aceptación parcial deja como estaba cada propuesta que no envió: las no seleccionadas
siguen pendientes y sin seleccionar, y los rechazos siguen rechazados. Desde la pulsación hasta que
la solicitud se resuelve, o hasta que se rechaza el guardado de la página, *Accept selected* se
retiene como *Accepting…*, y *Propagate*, *Reject selected*, *Discard all* y las casillas también
quedan retenidos, así que no cabe una segunda pulsación. Cuando termina el guardado, la aceptación
se envía solo si la misma ejecución sigue mostrada y cada propuesta elegida sigue seleccionada y sin
rechazar; si no, no se envía nada y el panel lo dice. La aceptación es idempotente en el servidor:
una propuesta ya almacenada se cuenta, no se escribe de nuevo, y la respuesta lo dice (*Nothing new
was stored — all N were already accepted*), mientras que una selección toda aceptada retiene
*Accept* por no haber nada que hacer. Una aceptación rechazada no almacena nada y explica por qué
(`PROPOSAL_STALE`: cambió un fotograma clave, el esquema o el modelo; `STALE_WRITE`: un fotograma
cambió mientras se almacenaba); la selección se conserva, la revisión vuelve a leer y la vista
previa entonces nombra los fotogramas seleccionados que quedaron obsoletos, así que aceptar de nuevo
envía el resto. Los fotogramas clave y las demás etiquetas almacenadas nunca cambian.

**Una aceptación es un paso del editor.** *Undo accept*, junto al resultado de la aceptación,
elimina exactamente las etiquetas que esa aceptación almacenó (nombradas en su descripción: *Removes
the 3 labels on source frames 42–44 the last accept stored*): guarda primero, vuelve a leer cada
etiqueta (a lo sumo cuatro fotogramas a la vez) y las elimina en una solicitud por la ruta de
eliminación de la página (`DELETE /jobs/{id}/annotations`) solo cuando cada una sigue como se
almacenó. Una editada o eliminada desde entonces rechaza todo el deshacer, nombrando el fotograma
(*The label on frame 3 · source 42 was edited since the accept*), sin eliminar nada, así que una
corrección nunca se borra. Desde la pulsación hasta que el deshacer o rehacer termina, el fotograma
visible (y cualquier fotograma al que se pase mientras tanto) no admite ediciones: el canvas, las
herramientas, las acciones de track y el deshacer propio del fotograma son de solo lectura, y un
banner dice por qué (*Undoing the accept — this frame takes no edits until it is done.*), así que no
se puede escribir nada entre la relectura y la eliminación. Un fotograma que se abandona antes de
que se envíe la eliminación rechaza el deshacer sin quitar nada; una vez enviada la eliminación, se
completa. Un rechazo del servidor (un lote que ya no está abierto, una tarea terminada) se explica
en texto. Las etiquetas salen del fotograma visible cuando se completa la eliminación, y se conserva
cualquier otro trabajo sin guardar. La comprobación y la eliminación son dos solicitudes, así que
una edición hecha por otro cliente entre ellas no se ve. *Redo accept* envía las mismas propuestas
por la misma aceptación atómica, que puede rechazarlas como obsoletas y lo dice. Las propuestas de
un rehacer salen de la selección, así que ninguna queda dibujada sobre su etiqueta almacenada. Cada
uno se retiene mientras la tarea no declare `pre_label` y mientras el otro está en curso; el foco
pasa a la contraparte que la pulsación trae. `mod+z` y `mod+shift+z` (y el deshacer y rehacer de la
tira de herramientas, que entonces dicen *Undo accept — …*) lo alcanzan solo mientras sea el último
paso dado: la primera edición posterior del documento de un fotograma (un comando, o el deshacer o
rehacer del fotograma) devuelve las teclas al historial del fotograma y olvida una aceptación
deshecha, mientras que las etiquetas aceptadas que llegan al fotograma en pantalla no cuentan como
edición. Las acciones fuera de los documentos del fotograma (observar, dividir o eliminar un track,
fijar el progreso del fotograma) tampoco cuentan: dejan la aceptación como el último paso, y un
deshacer posterior a una sigue releyendo cada etiqueta aceptada, así que una acción así que haya
cambiado o quitado una etiqueta lo rechaza. Mientras un deshacer o rehacer está en curso, ambas
teclas permanecen con él y no hacen nada más, la tira de herramientas lo dice y *Accept selected*
espera. Cada paso pertenece a la tarea y la secuencia en que se hizo su ejecución: las teclas, la
tira de herramientas y los botones lo ofrecen solo en un fotograma de esa secuencia, y nunca citan
los de otra. Las teclas responden en los avisos del editor, que un paso a otro fotograma borra como
borra todo aviso del editor; los botones responden en la revisión, y *Redo accept* muestra su tecla
como lo hace *Undo accept*.

**La fila de un objeto observado lleva una insignia de track** (`Route`), tras la marca del modelo
(también la fila de cuboide de un escaneo, antes de su botón de eliminar): su nombre y posición al
pasar el cursor (`On track car 7 at frame 3 · source 12`), y una pulsación abre los tracks en ese
track. La insignia usa como clave la anotación que almacenó el kernel, así que **una copia pegada no
está en ningún track** (pegar genera un ID nuevo, que ninguna observación nombra) y, por lo demás,
el seguimiento no afecta copiar y pegar. **El menú de reasignación ofrece a un objeto observado solo
la clase de su track**: desde la fila y desde el canvas lista las demás clases deshabilitadas con el
track nombrado (`on track car 7`), y sus atajos no hacen nada. Las lecturas de tracks de cada fuente
a la que pertenece el fotograma son la autoridad sobre sí mismas, así que un objeto que un Remove
from track aquí acaba de liberar queda libre al instante, sea de la fuente que sea el track. La
declaración del fotograma (`observed` en el activo del lote, que nombra cada anotación que un track
observa desde **cualquier** fuente) cubre lo que ellas no pueden: cualquier track mientras la
lectura de su fuente está pendiente o ha fallado (nombrado `on a track of “car”`, pues la página no
puede nombrarlo). **Deshacer y rehacer también mantienen el bloqueo**: un paso que movería un objeto
bloqueado de la clase que tiene a cualquier otra que no sea la de su track se rechaza, y el control
se lee deshabilitado con el motivo (`Undo would move an object off its track's class`). El historial
es una sola línea, así que un paso rechazado también retiene todos los pasos detrás de él hasta que
cambie el track del objeto. El kernel igual rechaza ese cambio al guardar (`TRACK_CLASS_MISMATCH`),
como texto en el aviso de guardado, para una declaración que quedó desactualizada. Cambiar la clase
de un track entero es una operación de track. Eliminar un objeto observado elimina su observación, y
la región vuelve a leer.

La separación entre las regiones es una **línea fina, no un tirador**: un divisor arrastrable
agregaría estado por usuario a una interfaz cuyo valor entero es ser igual en cada fotograma. Los
tratamientos de selección de las dos regiones son deliberadamente distintos (una fila de clase es
una regla de acento a la izquierda más un tinte, una fila de objeto es un borde completo), porque
son selecciones de cosas de distinto tipo y una persona lee ambas a la vez. **El número de objeto es
el orden de dibujo y filtrar no lo renumera**: es la identidad del objeto en el canvas, y un panel
que renumerara mientras alguien escribe discreparía de la imagen sobre qué forma es la "3".

El **nombre de la clase** en la fila es el control de reasignación (el nombre y un pequeño chevrón,
nunca un icono al lado, porque lo que el menú cambia es lo que dice el nombre). Pulsarlo abre el
menú sin seleccionar la fila. El menú lista cada clase que declara el esquema, con las que tienen
una geometría que no coincide con esta anotación deshabilitadas y **con el motivo**
(`needs a polygon`) y, para un objeto que un track observa, todas las clases menos la del track
(`on track car 7`). Se listan y rechazan en vez de filtrarse: una lista corta sin explicación se lee
como un esquema al que le faltan clases, y la regla (el kernel juzga la geometría por clase) es
invisible justo cuando alguien busca la clase que no está. Se aplica al seleccionar, no tras un
Apply, así que no hay estado por pulsación que mantener fuera del historial de deshacer. Cada
elemento que *sí* se puede elegir muestra el atajo de su clase, y pulsar ese dígito con el menú
abierto reasigna; un elemento deshabilitado usa ese mismo espacio para el motivo, porque un chip de
tecla en una fila que rechaza la tecla es una mentira.

Una reasignación también concilia los atributos del objeto, en ambos anclajes, en el mismo paso de
deshacer (`reassignedAnnotation` en el core del editor, junto a la inicialización que recibe un
objeto dibujado): el valor de un atributo que la nueva clase también declara se conserva cuando aún
encaja (su tipo y, para un select, una de las nuevas opciones), todo otro atributo declarado toma el
valor por defecto de la nueva clase, y las claves que la nueva clase no declara se descartan, porque
el kernel las rechaza al guardar (`UnknownAttribute`).

**La barra de objeto: las acciones de la forma seleccionada, sobre la forma.** Con exactamente una
forma seleccionada, una pequeña barra de herramientas (`role="toolbar"`, `CanvasObjectBar`) va
encima de ella, centrada y libre del chip que flota sobre su esquina (34px sobre la forma: la guía,
el chip y 6px de aire; más arriba cuando su chip tuvo que subir), y libre de **todo otro chip y guía
dibujados** (`placeObjectBar`, a partir de la colocación de la capa de tags): cuando un chip estorba
arriba, va bajo la forma, luego a su derecha, luego a su izquierda, y solo sin ningún lugar libre
toma el lugar que cubre menos nombres. Se mantiene dentro del escenario por todos los lados y nunca
sube a la fila que ocupa la barra de cola de una detección. Solo botones de icono, de 28px en una
barra de 32px, cada uno con nombre y con un tooltip que nombra su tecla: **Class** (la muestra de la
clase y un chevrón, que abre de nuevo las filas del selector de clases, `reassignChoices`, así que
la lista de clases, la representación deshabilitada con motivo, los atajos y la aplicación tienen
una sola formulación en los tres anclajes), **Attributes** (el mismo formulario que abre el botón de
edición de la fila, junto al panel; ausente para una clase que no declara ninguno), luego
**Hide/Show** (el ojo de la fila) y **Delete** (`Delete`, la ✕ de la fila). Cada uno pasa por la
ruta que toma su otro acceso. En un fotograma de solo lectura, Class y Delete están **ausentes**, no
deshabilitados, y un candado lo dice; Attributes (ahí de solo lectura) y Hide permanecen. La barra
no aparece sin selección o con más de una cosa, para un tag de clasificación (no se dibuja en ningún
lado) y mientras hay un gesto en curso. Aparece con un salto una vez por forma seleccionada (140ms,
de 0.97 a 1 y un desvanecimiento desde el lado del que cuelga; solo desvanecimiento con movimiento
reducido) y nunca se repite al desplazar, hacer zoom o mover; una pulsación reduce su botón a 0.96.
Ninguno de sus botones toma el foco al pulsarse, así que el canvas conserva el teclado. Lleva la
elevación del chrome del escenario (`vs-float`), la única sombra sobre la imagen; nada dibujado en
ella tiene una.

**Un clic derecho en una forma** la selecciona y abre su menú en el puntero
([`DESIGN.md`](../../../DESIGN.md#context-menus)): **Class ▸** (de nuevo las filas del selector de
clases, dígitos incluidos), **Copy** (`⌘C`, el portapapeles del editor), **Hide** (el ojo de la fila
del panel) y **Delete**. Nada en él es nuevo: cada entrada pasa por la ruta que usa su otro acceso,
así que deshacer la revierte. En un fotograma de solo lectura, Class y Delete están ausentes y Copy
y Hide permanecen, pues ninguno escribe. No hay Show: una forma oculta queda fuera de la prueba de
impacto, así que no se puede hacer clic derecho en ella, y el ojo del panel la trae de vuelta. Un
clic derecho en la imagen vacía no abre nada; el menú del navegador sigue suprimido ahí, porque una
pulsación secundaria es un desplazamiento ([`annotations.md`](../annotations.md)). El menú se cierra
devolviendo el foco al escenario, así que las teclas siguen funcionando.

### Revisar propuestas de modelos

**Model proposals** está encima de las clases. Lo abre **Propose…**; las conexiones se consultan
solo entonces. El selector de modelo lista los modelos utilizables que responden al consultarlos con
el esquema fijado (pregunta de texto, de lista de clases o sin prompt, que produzca una forma
admitida por alguna clase fijada). Un modelo que respondería pero no puede ejecutarse ahora (sin
configurar, sin pesos, rechazado por el runtime) aparece deshabilitado con su motivo; uno que nunca
responde sin un clic, como el sugeridor de puntos, no aparece. **Sin respaldo silencioso**: una
consulta rechazada se muestra como texto y no se intenta nada más. Aparece un selector **Task**
cuando el modelo responde más de una tarea del esquema; **Outline each find with** nombra un
segmentador opcional de polígonos guiado por cajas cuando el modelo detecta cajas a partir de
palabras (un pipeline compuesto); **Find each person's joints with** nombra un modelo opcional de
pose (`pose` de `box_suggest`, como RTMPose) cuando el esquema tiene puntos clave y el modelo
encuentra cajas a partir de un esquema, y la consulta envía entonces el detector junto con el modelo
de pose y pide puntos clave para cada clase de puntos clave. Los dos segundos pasos se excluyen
entre sí, un modelo nunca se empareja consigo mismo y solo se listan modelos configurados; un
detector aparece para un esquema solo de puntos clave únicamente mientras haya configurado un modelo
de pose de ese tipo, y con modelo de pose pero sin detector el panel indica que hace falta uno. El
par se ejecuta en el servidor. **Minimum confidence** (de 0 a 1) queda vacío para el valor
predeterminado del modelo. A cada clase se le piden solo las formas que admite y que el modelo
escribe.

**Propose on this asset** no escribe nada. La respuesta se abre con su procedencia: una insignia
(*Automatic*, *Composite pipeline* o *Interactive prompt*), el modelo, su revisión exacta, el
runtime y la tarea, y en un pipeline cada etapa en orden de ejecución, con la última marcada como
autora. Una respuesta de pose también nombra cada clase de puntos clave que omitió porque la clase
nombra articulaciones distintas de las del modelo de pose; un esquema sin ninguna que coincida se
rechaza, y el rechazo lista las articulaciones del modelo. Debajo, chips filtran por clase y por
tarea, un deslizador fija una confianza mínima y **All / None / Invert** seleccionan (All e Invert
nunca seleccionan una propuesta ya etiquetada); las filas se ordenan por confianza y cada una lleva
una casilla, el icono de la forma (los tags de imagen completa se muestran como chips), clase,
tarea, confianza y un rechazo (✕). Una línea cuenta *shown · selected · rejected*. Una propuesta que
[repite una etiqueta que ya está en el fotograma](../batches.md#proposing-before-writing) dice
*Already labeled*, y el panel indica cuántas lo hacen. **Propose on this asset** guarda primero las
ediciones locales, así la comparación es con lo visible en pantalla; un guardado rechazado se
muestra y no se consulta al modelo.

Los candidatos se dibujan sobre la imagen como formas discontinuas que no escriben: cajas, cajas
rotadas, polígonos, máscaras (su contorno trazado), polilíneas y puntos clave unidos por el
esqueleto de la clase. Un candidato seleccionado tiene borde continuo y relleno más intenso, el
enfocado un halo blanco, y uno de confianza baja se atenúa como una sugerencia. Con la herramienta
de selección, un clic sobre un candidato alterna su selección; las demás herramientas conservan sus
propias pulsaciones.

- **Accept selected (n)** y **Accept all shown (n)** (todos los candidatos que los filtros dejan
  visibles, salvo los ya etiquetados, que solo acepta una selección manual) guardan primero las
  ediciones locales y luego envían las propuestas conservadas sin cambios, con su origen, para
  aceptarlas como revisadas, todas o ninguna. Las etiquetas almacenadas se unen al fotograma como
  **un solo paso de deshacer** (máscaras y poses cada una en su propio historial) y conservan el
  modelo, la revisión y las etapas que las crearon.
- **Accept and edit** acepta la selección, termina la revisión y deja las formas aceptadas
  seleccionadas para las herramientas habituales: pincel, editor de pose, herramientas de carril y
  las ediciones de precisión de caja, caja rotada y polígono.
- **Discard** descarta todo lo mostrado. Las propuestas rechazadas y descartadas nunca se envían ni
  se persisten.

**Las eliminaciones deshechas conservan su registro.** Una etiqueta de modelo que esta página aceptó
(una sugerencia, una detección, una propuesta revisada o un pipeline de detectar y contornear)
recuerda la conexión que respondió y, en un pipeline, cada etapa tal como las nombró el origen de la
propuesta. Cuando un deshacer o rehacer recupera esa etiqueta después de guardar su eliminación, el
guardado la vuelve a crear con esa declaración en `suggested_by`, y el servidor registra el mismo
modelo, revisión, driver y etapas, o rechaza el guardado si la conexión de una etapa desapareció o
ejecuta ya otro modelo
([annotations.md](../annotations.md#provenance-is-the-models-own-rule-not-the-services)). Una
etiqueta de modelo cargada desde el servidor tiene registro pero no ID de conexión (el registro es
un valor, nunca una referencia), así que, tras una recarga, esta página no puede declararla:
recuperada por un deshacer, se guarda sin registro, y la página lo avisa en lugar de descartarlo en
silencio. Vuelve a sugerirla o proponerla para registrarlo.

Un candidato no puede editarse antes de aceptarlo: acéptalo, corrígelo después, y Undo revierte la
aceptación. En un fotograma que estaba preetiquetado, deshacer hasta las etiquetas que tenía, una
vez guardado, además [devuelve el fotograma a
revisión](../annotations.md#undoing-an-acceptance-returns-the-frame-to-review), y Redo lo vuelve a
resolver. Una aceptación rechazada (propuesta obsoleta o que ya no coincide, lote que no está en
anotación, tarea terminada, fotograma que no admite escritura, escritura obsoleta) conserva los
candidatos, explica por qué con las palabras del producto y ofrece **Propose again**. El servidor
sigue protegiendo una etiqueta que una persona ya revisó. Cambiar de tarea, fotograma, versión
fijada, modelo, tarea del modelo, segmentador o modelo de pose borra lo mostrado y cancela la
solicitud en curso; una respuesta que llega tarde se descarta, y salir del fotograma con candidatos
pendientes no escribe nada.

| Dónde | Tecla | Qué hace |
| --- | --- | --- |
| Canvas | `J` / `K` | Enfocar el candidato siguiente / anterior |
| Canvas | `X` | Rechazar el candidato enfocado |
| Canvas | `A` / `Shift+A` | Aceptar los seleccionados / todos los mostrados |
| Lista de propuestas | `J` `K` o flechas | Mover el foco |
| Lista de propuestas | `Space` | Alternar el candidato enfocado |
| Lista de propuestas | `X`, `A`, `Shift+A` | Rechazar, aceptar seleccionados, aceptar todos los mostrados |
| Lista de propuestas | `Escape` | Descartar |

Con candidatos a la vista, `Space` en el canvas sigue siendo la mano y `Escape` la cancelación del
canvas. La hoja de atajos lista las combinaciones del canvas y una sección *In the
proposal list*. La sugerencia por puntos y sus botones **Detect** son independientes y no cambian,
como tampoco la cola de revisión de clasificación más abajo. La revisión de candidatos sirve para
toda propuesta de estos tipos válida según el contrato. El editor está pensado primero para
escritorio; la sección funciona en anchos de tableta, con controles que crecen al tamaño táctil en
punteros gruesos.

## La versión fijada y añadir una clase

**La versión fijada está en la ficha de información del fotograma.** Su pie, `v{n} pinned`, nombra
la versión *contra la que se juzga este lote* (no la activa del proyecto, ya que la fijación puede
moverse) y avisa cuando el proyecto ha avanzado (`· v{m} is active`). No se lee nada sobre la
versión activa hasta abrir la ficha: el editor se juzga contra la versión fijada, y una página que
leyera la activa al llegar estaría a una refactorización de ofrecer clases que la API luego rechaza.
Es un desplegable hecho a mano en lugar de un popover, porque el editor de anotaciones lee el
teclado desde su propia raíz y el foco debe volver al canvas. La única excepción de reenvío es la
barra de herramientas Vertices: quien marca vértices con el teclado está trabajando el documento
desde ahí, así que sus conmutadores responden ellos mismos a deshacer y rehacer, con las mismas
combinaciones y el mismo rechazo de solo lectura. Nada más en el panel lo hace: una combinación en
el campo de filtro es del campo.

**Diálogo para añadir clases: una sesión es una versión de esquema publicada.**
`Create and add another` (⌘↵) acumula la clase y limpia el formulario; el botón principal publica
todo lo acumulado y lo que quede en el formulario. Las clases acumuladas se muestran como chips
removibles, la descripción autogenerada las nombra todas y el botón principal dice cuántas publicará
(`Add 3 classes`). Abierto desde la fila de creación de la lista de clases, empieza con el nombre
escrito; abierto desde un `+`, empieza vacío, porque esa pulsación significa «quiero una clase», no
una en particular. **Un nombre que la versión publicada ya declara es una oferta, no un error**: el
diálogo dice qué admite hoy esa clase y qué añadiría publicar, y el botón principal dice
`Add polygon to "sign"`; conserva el color y los atributos de la clase existente, así que un
formulario abierto para crear una clase nueva no puede sobrescribir sin aviso lo que declaraba la
anterior. Un nombre escrito dos veces en una sesión sigue siendo un rechazo, porque ambos se están
escribiendo ahora y combinarlos sería adivinar. Al aplicarse, la **última** clase escrita pasa a ser
la clase de dibujo y un toast lo dice: una sesión publica una versión y activa una clase, y nadie
vio ocurrir ninguna de las dos cosas. Cancelar con clases acumuladas **pregunta**, también con
Escape y con el overlay: todo lo que contiene una sesión vive en el navegador, así que cerrar pierde
justo lo escrito y nada más. El orden guardar, publicar y volver a fijar, la comprobación previa
`canRepin` que avisa *antes* de la pulsación cuándo un lote completado conservará su versión, y el
rechazo que nombra la sección Classes se describen en [`docs/content/ui.md`](../ui.md).

**Agrupación del historial de versiones.** El panel deslizante History de la sección Classes del
proyecto lista todas las versiones, de la más nueva a la más antigua, y el editor de anotaciones
también las publica, así que las versiones consecutivas cuya `provenance` es `annotation` se dibujan
en un carril propio que sale del principal y vuelve a él (un desvío por sesión, con su color),
mientras las versiones `curated` (y las anteriores a que existiera el campo) quedan en el principal.
Una racha de una no es una racha. Cada versión conserva su propia línea, así que nada queda oculto
tras un desplegable; una versión abierta desde una racha nombra la sesión de la que salió.

## La tira de herramientas

El rail: una columna fija de 48px sobre `card` junto al escenario, bajo la flecha de volver.
**Cuatro grupos, separados por espacio, con una línea fina solo entre grupos**:

1. **Moverse**: Select (`V`) y la mano (`H`).
2. **Dibujar**: las formas del esquema, luego Suggest (`S`), luego *Draw over* mientras una forma o
   Suggest estén activos (abajo) y luego las formas que esta compilación aún no puede dibujar,
   atenuadas. Separadas dentro del grupo, nunca intercaladas.
3. **El fotograma completo**: Frame tags (`T`) y Tracks, cada uno abriéndose junto al rail: los tags
   en un popover y los tracks en una columna.
4. **Mirar**, al pie: ocultar/mostrar todos los objetos y luego la hoja de atajos (`?`).

Los botones miden 36px dentro de un área de 40px con un glifo de 18px. **La herramienta en la mano
se ilumina dos veces**: un cambio de superficie (`muted` con un anillo fino), nunca un relleno,
porque un control relleno en la página es una decisión y dibujar no lo es, y una barra de tinta de
3px en el borde inicial del rail, para que la herramienta activa se distinga por forma, no solo por
tinte. La barra marca lo que hará la siguiente pulsación sobre la imagen, así que
exactamente un botón la lleva: el botón de un popover y el ojo se encienden solo con el cambio de
superficie, y con Suggest activo la barra es de Suggest y la forma que pide conserva el tinte. El
cursor encima responde al instante; una pulsación escala a 0.96 en 100ms, sin escala con movimiento
reducido. El escaparate aún muestra la misma tira flotando sobre su canvas
(`layout="floating"`).

Los tooltips se abren a la derecha, nunca sobre la imagen: el primero tras 400ms y luego al instante
mientras el puntero recorre el rail. Cada uno nombra el control y su tecla: `V` para
Select y, en una forma, el dígito de la clase que llega a ella, ya que la herramienta se deriva de
la clase y las letras `B` y `P` no están asignadas; el tooltip de una forma añade la clase con la
que dibuja la pulsación (*Draws person*). El tooltip de un control deshabilitado es su motivo en
lugar de su nombre.

**Los glifos son las formas que te entrega el canvas** (`GeometryIcon`): una caja con sus tiradores
de esquina, la misma caja girada para la caja rotada, una trayectoria cerrada y una abierta con sus
vértices, el esqueleto de una figura para los puntos clave y una región pintada para la máscara;
Tracks es una caja con sus fotogramas anteriores apilados detrás, y la hoja de atajos es
un teclado. Se dibujan sobre la cuadrícula de 24 unidades de lucide con una línea de 1.5px en todos
los tamaños, y toda interfaz que nombra formas con iconos (el rail, la barra de herramientas, la
elección de forma de la barra de sugerencias, el selector de modelos y el rail y la barra de un
escaneo) lo toma de ahí.

El rail muestra todas las herramientas del proyecto, sea cual sea la clase activa: activar una caja
nunca oculta el polígono que dibuja otra clase, y pulsar una forma que la clase actual no puede
producir activa la primera clase que sí puede. Una clase `mask` obtiene el **pincel** (abajo),
accesible con su dígito como toda forma. Una clase `keypoints` obtiene la **herramienta Keypoints**
(abajo), que se activa igual. Un punto clave visible es un punto relleno del color de la clase, uno
ocluido es un punto hueco cuyo contorno son seis guiones iguales, y uno sin etiquetar no se dibuja;
las aristas del esqueleto de la clase unen los puntos dibujados con opacidad total, discontinuas
donde un extremo está ocluido, y ninguna llega a un punto sin etiquetar. Un punto visible lleva un
anillo blanco, así que se lee sobre una imagen oscura o recargada sin ningún borde oscuro. Las
aristas de la persona seleccionada son más gruesas, y su articulación seleccionada lleva un anillo
más ancho y su nombre. Las poses se listan en el panel y se ocultan allí o en el rail como todo
objeto. Cambiar a una clase que prohíbe la herramienta activa nunca la deja varada (la herramienta
derivada se resuelve a la primera forma que permite la clase), y elegir *cuál* de varias clases que
dibujan la misma forma corresponde a la lista de clases. **El rail elige cómo dibujar; no añade
clases**: estas se añaden desde la región de clases del panel (su `+`, o la fila de creación que
ofrece un filtro sin coincidencias).

**Junto a Select, la mano** (`H`): el único botón que el esquema no controla, pues responde a una
pregunta sobre el *dispositivo*, no sobre el proyecto: un trackpad, una tableta y un lápiz no tienen
un segundo botón que ofrecer para desplazar la vista. Cursor `grab`, y `grabbing` durante un
arrastre. **La mano y la herramienta derivada son un solo botón encendido, no dos**: con la mano
activa, ninguna fila de herramienta se ve activa, pues el canvas responde a una pulsación primaria
desplazando la vista; y pulsar cualquier herramienta, o recurrir a una clase, suelta la mano.
**Suggest no está en ese grupo**: es un modo sobre la clase que toma prestada, así que puede verse
encendido junto a una herramienta y conserva su estado. Con la mano activa no hay mira ni tirador
resaltado, pues ambos serían ofertas que el canvas no puede cumplir.

**Un clic sobre una anotación la selecciona, sea cual sea la herramienta activa.** Con una
herramienta de forma o Suggest en la mano, una pulsación que empieza sobre una anotación visible y
termina sin convertirse en arrastre la selecciona (Ctrl/⌘ la alterna en la selección), suelta la
clase y desactiva Suggest: el rail enciende Select y así queda (editar la forma y soltarla no
recupera la clase). No se dibuja nada, no se consulta ningún modelo y cambiar de modo no añade un
paso de deshacer. Un arrastre sigue siendo dibujar: con la herramienta de caja o de caja rotada, un
arrastre que empieza dentro de una anotación dibuja una forma nueva encima y deja intacta la de
abajo. Pulsar sobre imagen vacía funciona como antes. Una anotación oculta nunca se
selecciona, y sí la que está más arriba bajo la pulsación.

- **Polígono y trayectoria**: el primer clic selecciona si cae sobre una anotación; una vez empezada
  la forma, cada clic añade un vértice dondequiera que caiga, así que se puede trazar un polígono a
  través de otras formas.
- **Suggest**: el primer clic selecciona; un clic cuando la sesión ya tiene puntos o una propuesta
  en pantalla la refina como antes, y un clic con Alt sigue siendo un punto negativo. Seleccionar
  descarta la sesión recién abierta, y se ignora la respuesta tardía de una consulta retirada con
  `Esc`.
- **Brush y Keypoints**: el inicio de un trazo, o la primera articulación de una persona nueva,
  selecciona una caja, un polígono o una trayectoria que tenga debajo; un trazo en curso y una
  persona con articulaciones colocadas siempre continúan. Una pulsación sobre una *máscara* o una
  *pose* no la selecciona: las máscaras y las poses viven en sus propios documentos y conservan su
  comportamiento de crear primero (pintar encima, o empezar una persona sobre otra).

**Para dibujar o consultar encima de una anotación, mantén Shift**, o activa ***Draw over*** en el
rail (un glifo de capas, pulsado mientras está activo; su tooltip nombra `Shift`), la variante
persistente para lápiz o dedo, sin tecla que mantener. En ambos casos la pulsación hace lo mismo
que antes de esta regla: dibuja o consulta sobre lo que haya debajo.
*Draw over* solo se muestra mientras hay una forma o Suggest activos, falta en un fotograma de
solo lectura y se conserva entre fotogramas, como la mano.

**Mientras Suggest está activo, la barra de la herramienta lleva sus opciones y su estado**, en una
fila:

- **Dónde se ejecuta el clic**: un icono que abre una lista corta (Backend o Browser, cada opción
  con una línea que explica qué significa), visible solo cuando hay un runtime de navegador
  conectado. Browser está deshabilitado, con el motivo en su línea, cuando este navegador no puede
  ejecutar ningún modelo. Si el último modelo de navegador usado por el proyecto no está disponible
  aquí, la barra lo dice y los clics no consultan nada hasta elegir una de las dos; el servidor
  nunca toma el relevo solo. Esta lista y la de formas (`BarSelect`) se abren
  sobre la superficie propia de la página, clara u oscura, como la lista de modelos: un listbox
  abierto en la opción elegida, ↑/↓ y Enter para elegir, Escape para cerrar.
- **El modelo que responde.** El último elegido en el proyecto mientras sea utilizable aquí; sin
  elección previa, el primero listo. Un modelo recordado que ya no existe, no está descargado o no
  dibuja nada que admita la clase actual nunca se sustituye: la barra dice `Choose a model`, la
  lista de modelos se abre sin nada marcado (incluso con un solo modelo utilizable) y los clics no
  consultan nada hasta elegir uno. Un detector o un modelo de contorno recordado se presenta igual
  en su propio control (`Choose a detector`, *Outline with* `Choose`). Un único modelo utilizable
  aparece como su nombre en texto plano. Dos o más, contando los detectores a los que puede apuntar
  *Detect all*, forman la **lista de modelos** (`SuggestModelPicker`): una lista con búsqueda sobre
  la superficie propia de la página, clara u oscura, agrupada por lo que se le pide a cada modelo
  (*Click to outline*, *Detect all*), cada opción con la marca de su origen, su nombre, el
  dispositivo donde se ejecuta y la consulta como glifo, con la elegida de cada grupo marcada (**una
  elección por consulta**, así que elegir un detector nunca cambia por dónde pasa un clic). La ficha
  de la opción resaltada va junto a la lista y sigue a ↑/↓ y al puntero: nombre, qué se le pide y la
  línea del catálogo al respecto, familia, qué dibuja, dónde se ejecuta (precisión · dispositivo ·
  tamaño cuando la última descarga lo conoce, o HTTP y el host), los pesos y su revisión, y su
  origen. Un modelo es una opción habilitada solo cuando está listo y una de sus **ofertas**
  declaradas responde la consulta (un prompt de punto para un clic, un prompt de texto para Detect
  all) con una forma que admite la clase actual, comparada por completo, así que a un checkpoint que
  sirve cajas para palabras y máscaras para un punto no se le ofrece un prompt de punto para cajas.
  Los demás modelos siguen en la lista bajo *Not available*, deshabilitados, cada uno con el motivo
  que da la respuesta HTTP (sin configurar y cómo resolverlo, rechazado por el runtime de esta
  máquina en palabras del servidor, o qué responde en su lugar); *Manage models*, en el pie, lleva a
  la página Models. La anotación manual nunca depende de esto: el editor es igual sin modelos. La
  familia de un modelo se nombra como la escribe la gente (`SAM 2`, `Grounding DINO`; `familyLabel`,
  junto al resto de los textos de la página Models), nunca como el ID crudo del catálogo. Escribir
  filtra, Enter elige, Escape cierra y las flechas nunca llegan a los atajos de fotograma. El modelo
  de navegador es su nombre con Download y su tamaño, `Downloading…`, `Loading…` o `Ready`, y Remove
  en un menú pequeño sobre su nombre.
- **El estado en pocas palabras**: `Click the thing you want`, `Proposed shape`,
  `Nothing to suggest there`, `Suggestion refused`, `No model connection`,
  `“lane” cannot hold a suggestion`, `Already labeled · accept to add it anyway` y, en una detección, `Nothing detected` o `N of M chosen` (un
  botón que abre la lista de candidatos). Al consultar un modelo, la barra muestra solo un pequeño
  spinner junto al nombre del modelo que responde, y la frase (`Looking at that…`,
  `Detecting…`) permanece en el `status` vivo para el lector de pantalla; la imagen muestra la
  espera (arriba). Una ⓘ cuya ficha contiene la explicación completa palabra por palabra (un rechazo
  del servidor citado textualmente, porque lleva la solución) es además la descripción del botón; le
  sigue la salida cuando la hay (`Set up`, `Put the tool away`).
- **Antes de que las imágenes salgan por primera vez por una conexión HTTP**, un diálogo nombra la
  conexión y el host que las recibe. *Send* envía la consulta retenida y queda recordado en este
  navegador para esa dirección; *Don't send* o Escape no envían nada. Cubre clics, *Detect all*,
  *Detect and outline*, propuestas automáticas, seguimiento y propagación.
- ***Detect all*** en Backend mientras no hay nada pendiente, con el detector elegido en la lista de
  modelos. Se deshabilita cuando ninguna conexión de detección por texto lista dibuja una
  forma que admita la clase, con el motivo en pocas palabras al lado (`No detector for this shape`)
  y completo como descripción; no existe en el navegador. Un candidato que repite una etiqueta que ya
  está en el fotograma muestra *Already labeled* y empieza fuera de la selección, como se explica
  abajo.
- ***Detect and outline*** a su lado, solo cuando hay un par listo: una conexión que ofrece
  (`detect`, `text_detect`, `bbox`) y otra distinta que ofrece (`segment`, `box_suggest`,
  `polygon`), y la clase actual admite un polígono. Con más de un modelo de contorno se añade una
  lista *Outline with*, recordada por proyecto. Envía
  `POST /jobs/{job_id}/assets/{asset_id}/proposals` con `segmenter_connection_id`; cada contorno es
  un candidato mostrado con la confianza del detector, con la puntuación del segmentador en la lista
  de candidatos. Las ediciones locales se guardan antes de consultar, y un contorno que [repite una
  etiqueta que ya está en el fotograma](../batches.md#proposing-before-writing) dice *Already
  labeled* y empieza excluido; solo elegirlo lo almacena. Aceptar envía las propuestas elegidas y el
  origen devuelto a `.../proposals/accept` como `reviewed`, y la etiqueta almacenada conserva ambas
  etapas. La página guarda las ediciones locales y luego incorpora las filas almacenadas al
  documento como un comando: un paso de deshacer, y deshacerlo las elimina mediante el guardado
  habitual. Rehacerlo las vuelve a crear con ese guardado, declarando la conexión del origen y ambas
  etapas en `suggested_by`, así que el registro conserva el pipeline; consulta *Las eliminaciones
  deshechas conservan su registro* en [Revisar propuestas de modelos](#reviewing-model-proposals).
  Una aceptación obsoleta o rechazada se presenta como el rechazo de la barra y no almacena nada.
- **Detail**, cuando la respuesta lo declara: un chip, `Detail · N pts`, que abre una ficha;
  consulta *Detail* en [`ui.md`](../ui.md).
- **La clase** y luego **la forma**: una lista Box / Polygon a continuación, para una clase que
  admite ambas.

Con algo pendiente sin nada que decidir en el canvas (aún consultando, sin
resultados, rechazado), *Clear* `Esc` queda en el extremo de la barra (por debajo de 48rem conserva
solo su `X`).

**Un resultado que repite una etiqueta que ya está en la imagen lo indica.** Lo decide el servidor
con [una sola regla](../batches.md#proposing-before-writing); el editor no compara nada. Un candidato
detectado empieza fuera de la selección. Una forma obtenida con un clic también se marca, pero sigue
elegida y `↵` la agrega: una persona señaló ese objeto. Antes de que un clic, *Detect all* o
*Detect and outline* llegue al servidor, se guardan los cambios pendientes para que la comparación
los tenga en cuenta; si no hay ninguno, no se envía ningún guardado. Si el guardado se rechaza, la
barra muestra el rechazo y no se consulta al modelo. Escape, otro clic, un cambio de clase o salir de
la imagen descartan una solicitud que todavía espera su guardado.

La marca se refiere a una forma, una clase y las etiquetas del momento de la solicitud, así que
desaparece cuando cambia cualquiera de ellas: un paso de *Detail* que cambia la forma, o editar,
eliminar o agregar una etiqueta de esa clase. Deshacer ese cambio la recupera; después de un paso de
*Detail* hace falta otro clic. Lo que quedó fuera de la selección sigue fuera. Cambiar de clase
descarta la propuesta junto con su marca. **Un modelo que se ejecuta en el navegador nunca llega al
servidor, así que sus sugerencias nunca se marcan**: comprueba si ya existe una etiqueta antes de
aceptar una.

**Las decisiones sobre una propuesta viajan con ella** (`CanvasSuggestionBars`) y no
en la barra. Corresponden a lo que la sesión puede hacer y nada más (elegir o soltar un
candidato, aceptar el conjunto elegido como un comando y un paso de deshacer, descartar la sesión):

| barra | contiene |
| --- | --- |
| **Barra de revisión**, en una propuesta única | su confianza, *Already labeled* cuando corresponde, luego Accept (`↵`) y Discard (`Esc`) |
| **Barra de revisión**, en el candidato enfocado entre varios | su confianza, *Already labeled* cuando corresponde, Include / Leave out (solo candidatos de una detección) y Next |
| **Barra de cola**, en la parte superior del escenario mientras esperan varios | ✦ y `chosen/total` (la frase `N of M candidates chosen` es su nombre y tooltip), aceptar los elegidos (`↵`), Discard all (`Esc`) |

Solo iconos, como en la barra de objetos; la confianza (porcentaje entero, coloreada por nivel: 80%
o más `success`, 50% o más `warning`, por debajo `destructive`) y *Already labeled* son el único
texto, y ambos son estados. El candidato enfocado es vista de la página, no parte de la sesión:
empieza en el primero, Next lo mueve, y un clic sobre un candidato lo suelta o lo recupera y lleva
allí el foco; al aceptar se escribe el conjunto elegido, sea cual sea el enfocado. La barra de
revisión no anima su entrada (se mueve con cada `↵` y cada clic). Mientras un refinamiento está en
curso, la propuesta retenida y sus barras permanecen, y Accept rechaza la pulsación con *Waiting for
the model…*, pues `↵` no escribe nada entonces; sin elección dice *Nothing chosen to accept*, o que
todas las propuestas coinciden con una etiqueta que ya está en el fotograma. El teclado no cambia:
`↵` acepta y `Esc` descarta desde cualquier punto del canvas, y Next no tiene combinación. Dónde se
ejecuta el clic, el modelo y la forma se dibujan solo mientras no hay nada pendiente. La barra es un
contenedor de tamaño: por debajo de 48rem de barra desaparecen sus palabras y quedan los iconos
(cada control conserva su nombre), y lo que aún no cabe se desplaza en la fila sin barra de scroll;
nunca salta de línea ni ensancha la página. Ninguno de sus botones toma el foco al pulsarlo, así que
el canvas conserva el teclado; un panel que abra (dónde se ejecuta, la lista de modelos, la forma,
Detail) devuelve el teclado al canvas al cerrarse si se abrió con el puntero, y devuelve el foco a
su disparador si se abrió con el teclado.

**Con el pincel en la mano, la barra de la herramienta lleva el pincel** (`MaskOptions`), en una
fila: Paint y Erase (`E` los alterna), el tamaño como deslizador y número en píxeles de imagen (`[`
y `]` lo ajustan, salvo que haya una sugerencia abierta que se quede con los corchetes), qué máscara
pinta el siguiente trazo (*A stroke starts a new mask* o *Painting mask N*), *New mask* (`N`) y un
botón de ajustes para la opacidad de la superposición y *One mask per pixel*. Por debajo de 48rem de
barra desaparecen las palabras, el deslizador y la pista de los corchetes; el número permanece. Una
clase que no admite máscara, o un fotograma que no es una imagen, sustituye los controles por el
motivo; también una clase con un atributo obligatorio sin valor predeterminado, mientras el
siguiente trazo vaya a empezar una máscara nueva, pues el pincel no asigna atributos y el kernel la
rechazaría. Sus máscaras almacenadas aún pueden seleccionarse, pintarse y borrarse. El cursor es un
círculo del tamaño del pincel.

Un trazo pinta la máscara seleccionada si su clase es la activa; si no, un trazo de pintar
empieza una máscara nueva y uno de borrar limpia la máscara visible más alta bajo la pulsación (una
máscara oculta con su ojo nunca se pinta ni se borra). Las máscaras pueden solaparse por defecto;
con *One mask per pixel* activo, pintar un píxel se lo quita a todas las demás máscaras en el mismo
paso de deshacer. Ese ajuste es por navegador y solo él decide la propiedad, no la tarea de
anotación del proyecto. Las máscaras se dibujan bajo las formas vectoriales en el color de
su clase, y la seleccionada más brillante. Con Select, un clic toma la máscara más alta bajo él
cuando ninguna forma responde ahí.

Un trazo que no puede aplicarse (una máscara almacenada cuyo tamaño no es el de la imagen, una cuyos
recuentos no se decodifican, una que el límite de longitud del kernel rechazaría) no cambia nada y
explica por qué en un aviso arriba a la derecha del escenario. Esa máscara se muestra con un candado
y se conserva tal como está almacenada. Borrar cada píxel deja una máscara vacía; solo
*Delete mask* (o `Delete` si está seleccionada) la elimina.

**Las máscaras tienen su propio historial de deshacer.** Con el pincel en la mano o una máscara
seleccionada, `Mod+Z`, `Mod+Shift+Z` y `Delete` actúan sobre máscaras, y también deshacer y rehacer
de la barra. Un trazo es un paso, y deshacer el trazo que empieza una máscara la deshace también. Un
guardado, con `Mod+S` o el autoguardado, envía las máscaras del fotograma junto con sus
formas, y el autoguardado espera a que termine el trazo. Cambiar de herramienta, mover la vista
o que la ventana pierda el foco a mitad de un trazo aplica lo pintado; cambiar de fotograma a mitad
de un trazo lo descarta, igual que `Escape` o un segundo dedo.

**El panel lista las máscaras del fotograma** (`MaskSection`), debajo de las anotaciones, en orden
de dibujo: clase, área y un ojo cada una. Al seleccionar una se abren su clase, su estado y quién la
hizo, con un botón para ver cómo la hizo un modelo. Las máscaras de un modelo o una importación
llevan una casilla: desmarca las que quieras desechar y pulsa *Keep N, discard M*. Eso elimina las
desmarcadas en un paso de deshacer y conserva el resto tal cual, procedencia incluida; nada se
escribe hasta guardar el fotograma. La máscara de un modelo que el pincel corrige sigue siendo del
modelo.

**Con la herramienta Keypoints en la mano, la barra de la herramienta la lleva** (`PoseOptions`):
qué articulación coloca la siguiente pulsación (*Person 2 · next · left knee · 14/17*, o *A press
starts a new person*), *Skip* (`U`), *Finish* (`Enter`) y *New person* (`N`). Pulsar coloca la
articulación en la mano y pasa a la siguiente sin etiquetar, en el orden en que las nombra el
esquema de la clase; una omitida queda sin etiquetar. Una clase sin puntos clave con nombre, un
fotograma que no es una imagen o una clase con un atributo obligatorio sin valor predeterminado
(solo para una persona nueva) sustituye los controles por el motivo y no coloca nada. Con la
herramienta en la mano o una persona seleccionada, una articulación se toma pulsándola y se
arrastra; `.` y `,` seleccionan la siguiente y la anterior, `O` la alterna entre visible y ocluida,
`U` la marca sin etiquetar y las flechas la mueven un píxel, diez con `Shift`. `Delete` elimina la
persona seleccionada, `Escape` deja de colocar o suelta la persona, y una articulación que no puede
colocarse se explica en un aviso arriba a la derecha del escenario.

**Las poses tienen su propio historial de deshacer.** Con la herramienta en la mano o una persona
seleccionada, `Mod+Z`, `Mod+Shift+Z` y `Delete` actúan sobre poses, y también deshacer y rehacer de
la barra. Cada colocación, arrastre, paso con flechas y cambio de visibilidad es un paso. Un
guardado, con `Mod+S` o el autoguardado, envía las poses del fotograma junto con sus formas,
posición por posición.

**El panel lista las poses del fotograma** (`PoseSection`), debajo de las anotaciones: una fila por
persona, con la clase, las articulaciones colocadas (*14/17 joints*) y un ojo. Al seleccionar una se
abren sus articulaciones por nombre, cada una con un control *Place* para que la siguiente pulsación
coloque esa articulación y una elección Visible, Occluded o Unlabeled, y quién la hizo, con la
confianza del modelo para la persona completa en solo lectura; la confianza y la visibilidad de una
articulación son datos distintos y nunca comparten control. Las personas de un modelo o una
importación llevan una casilla: desmarca las que quieras desechar y pulsa *Keep N, discard M*, un
paso de deshacer; las conservadas quedan como estaban, procedencia incluida, y la persona de un
modelo que el editor de anotaciones corrige sigue siendo del modelo. Una persona cuyo número de
puntos no es el del esqueleto de la clase se muestra con candado y se conserva tal como está
almacenada, pues se desconoce qué punto es qué articulación. Izquierda y derecha son los nombres del
esquema; el editor nunca los intercambia ni los refleja.

**Al pie del rail, los dos controles para mirar y no para dibujar**: ocultar/mostrar todos los
objetos (`Eye` / `EyeOff`, pulsado con todo oculto), que escribe el mismo conjunto de ocultos que
los ojos por fila del panel (todos ocultos ↔ ninguno oculto, puntos clave incluidos) y se
deshabilita con su motivo en un fotograma sin objetos; luego la hoja de atajos (un glifo
de teclado, `?`). Ocultar/mostrar no tiene tecla.

**Deshacer y rehacer** están en el extremo de la barra de herramientas, tras las acciones
de fotograma completo; ver *El diseño*.

Las geometrías sin herramienta detrás, `aria-disabled` en lugar de `disabled`, y el flujo completo
de la herramienta Suggest están en [`docs/content/ui.md`](../ui.md).

## El panel de fotogramas

El botón de cuadrícula del dock de fotogramas (`⊞`, o `g`) despliega los fotogramas de la tarea
desde el botón, sobre la imagen (0.96 → 1 en 200ms con ease-out marcado; solo un fundido con
movimiento reducido), y se cierra al instante. Cada fotograma es su imagen con el contorno de
imagen, y debajo (no encima) su número y su estado como **un punto suave y la palabra** (*A frame's
progress is a soft dot* en [DESIGN.md](../../../DESIGN.md)). El fotograma en pantalla tiene un
anillo suave y una celda teñida, y recibe el foco al abrir, lo que desplaza una tarea larga hasta
él; las flechas se mueven entre celdas y nunca llegan a las teclas de fotograma. Sobre la
cuadrícula, el recuento de resueltos de la tarea y un filtro segmentado atenuado
(`All / To do / Model-labeled / In review / Done`, contado sobre los fotogramas de *esta tarea*); el
segmento elegido es una superficie elevada y un peso tipográfico mayor, nunca un relleno invertido.
**Una pulsación abre un fotograma** (sin seleccionar y luego abrir), por la vía de guardar primero
de `‹` y `›`, así que un guardado rechazado conserva el trabajo y el fotograma. Escape o una
pulsación fuera devuelve exactamente el fotograma, zoom, desplazamiento y clase activa que había. Su
encabezado lleva **Review job**, que cierra el panel y abre la revisión de la tarea. **Ninguna
acción de lote**: ni aprobar, ni promover, ni selección, ni barra masiva. Es un conmutador; el panel
del lote en Overview es donde viven las operaciones de lote. Solo se monta mientras está abierto,
así que recorrer una tarea nunca descarga sus miniaturas.

### Revisar etiquetas de modelos

El panel es también la cola de revisión de clasificación. Junto a los segmentos filtra por
**clase**, por **origen de las etiquetas** (escritas por modelo, por persona o importadas, mixtas,
ninguna, o *bulk-confirmed — not individually reviewed*, con su recuento) y por **puntuación del
modelo**: bajo un umbral (0.50 por defecto, en pasos de 0.05) o *unscored*. Una puntuación es una
similitud cruda, no una probabilidad calibrada, y el panel lo dice. Un fotograma con alguna etiqueta
de modelo sin puntuación es *unscored* (`unscored_model_count`), por alta que sea la de sus otras
etiquetas, así que puede ser a la vez de puntuación baja y sin puntuación; una puntuación ausente
nunca se lee como baja o alta. El encabezado cuenta lo que necesita revisión, lo que puntúa bajo, lo
que no tiene puntuación, lo confirmado en bloque y cuántos fotogramas se muestran; cada acotación es
un chip que se quita por separado. Una celda que aún pide una mirada dice por qué bajo su estado:
*Model-labeled, not yet reviewed*, *Score 0.31 below 0.50*, *No score* (o *Some model labels have no
score*), *Bulk-confirmed — not individually reviewed*, *Model predicted nothing — not reviewed*.

**Next to review** (`u`) y **Next low score** (`l`) abren el siguiente fotograma así en el orden de
la tarea, volviendo al inicio al llegar al final, dentro de los filtros activos y por el mismo
camino que guarda primero; si no queda ninguno, el escenario lo dice y nada se mueve ni se guarda.
Un fotograma espera a una persona mientras su progreso no esté resuelto; uno en el que una ejecución
de preetiquetado terminada no dejó nada sigue sin resolver: una predicción vacía no es una revisión.
La confirmación en bloque resuelve fotogramas para la tarea, así que `u` nunca los alcanza: solo
recorre los no resueltos. Siguen visibles como confirmados en bloque, siguen contando por
puntuación baja y se alcanzan con el filtro correspondiente y con **Next bulk-confirmed**, un botón
sin tecla que aparece mientras haya alguno. `u` y `l` responden también en un escaneo, y con una
pose seleccionada `u` omite la articulación solo mientras haya una que omitir; si no, avanza en la
cola.

Los filtros, el umbral, la política de etiquetas y las marcas de aceptación de abajo pertenecen a la
sesión de la tarea: sobreviven al cambiar de fotograma y se olvidan al salir de la tarea. Nada se
persiste.

**Revisión por tag.** El popover de tags del fotograma lista cada tag con su origen y, en el de un
modelo, su puntuación cruda y **Accept** / **Reject**. Reject elimina esa anotación de modelo y nada
más (se puede deshacer y se autoguarda), así que el tag de una persona, de la misma clase o de otra,
permanece. Accept es una marca que la sesión conserva: no cambia la procedencia ni mueve el
progreso; cuando todo tag de modelo está decidido, *Confirm labels*, declarado en la respuesta HTTP
del fotograma, es el paso siguiente, nunca pulsado por ti. La política de preetiquetado no se guarda
con las etiquetas, así que la revisión tiene su propio control **Labels per image**, que siempre
empieza en *Several* (multietiqueta): la elección de la ejecución no puede recuperarse. Con *One*,
Accept y activar un tag se retienen mientras haya en el fotograma otro tag de persona o aceptado, y
*Confirm labels* se rechaza mientras el fotograma tenga más de un tag, nombrándolos
(*Single-label: this frame has 2 tags (cat, indoor) — reject all but one before confirming*) sin
enviar ninguna solicitud. Nada se elimina por ti. La regla vale para toda forma de poner un tag: los
chips del popover y el dígito de una clase por igual. La frase aparece al intentar una pulsación
retenida, no en un fotograma que ya cumple; un chip retenido lleva el motivo como tooltip.
Desactivar un tag nunca se rechaza. Esta política es la de la revisión, elegida mientras se revisa;
no es el `label_policy` de la ejecución de preetiquetado, que es un argumento de ejecución y no se
registra.

## Zoom, desplazamiento y el modelo de dispositivo

**El zoom** es el extremo del dock de fotogramas (`− / readout / + / fit / fullscreen`), con `-` y
`=` (o `+`) para los pasos y `mod+0` para ajustar. El zoom cambia cómo se mira el trabajo, no el
trabajo, por eso no está en la barra sino sobre la imagen con el stepper. La pantalla completa se
pide sobre el elemento **stage** y no sobre el documento, así que la imagen y el dock van con ella,
y está **ausente, no deshabilitada**, donde el navegador no tiene Fullscreen API: no hay estado que
una persona pueda cambiar para obtenerla. **5%–800%**: un fotograma 8K no cabe en el panel de un
portátil por encima de un 18%, así que un mínimo más alto haría inalcanzable «alejar hasta verlo
entero»; el máximo es donde un píxel del activo es un bloque de ocho píxeles y la imagen no tiene
más que mostrar: por encima de 4x se renderiza con `image-rendering: pixelated`, así que la
profundidad muestra bloques de píxeles reales y no desenfoque interpolado. Ambos límites se
**deshabilitan con el motivo** (`aria-disabled` y un tooltip que nombra el límite), nunca una
pulsación que no hace nada en silencio.

**Navegar por la imagen es un único modelo en todos los dispositivos.** Desplazar: scroll de dos
dedos en trackpad, arrastre con botón central o derecho, `Space` mantenido con cualquier arrastre, o
la herramienta mano. Zoom: rueda del ratón, pellizco en trackpad, `Ctrl`/`Cmd` con scroll, el
`−`/`+` del widget y `mod+0` para ajustar. En pantalla táctil un dedo dibuja (o desplaza con la mano
activa) y dos dedos pellizcan y arrastran a la vez. **Un evento de rueda sin más se responde según
el dispositivo**: el scroll de dos dedos desplaza, una muesca de rueda hace zoom.

**Donde un solo evento no puede nombrar el dispositivo, se supone que es un ratón y el trackpad debe
demostrarlo.** Una rueda de alta resolución reporta una fracción de muesca, la misma forma que
reporta un trackpad en el mismo eje y las mismas unidades, así que ninguna aritmética sobre un solo
evento los separa. La prueba que sí lo hace es el **recorrido en ambos ejes a la vez**, que los
dedos a la deriva producen constantemente y ninguna rueda puede producir; leer *solo* el eje
horizontal condenaría a un ratón por un roce de su rueda lateral. La carga de la prueba cae así
porque los errores son de distinto tamaño: suponer mal un ratón le cuesta al trackpad un gesto antes
de corregirse, mientras que suponer mal un trackpad le quita al ratón su zoom **permanentemente**,
ya que una rueda no emite nada que pueda revertir la suposición. La detección se persiste por
navegador, así que un trackpad paga ese gesto una vez. **No hay ajuste para esto**: una inferencia
que acierta sin preguntar no necesita un control. La sección Navigate de la hoja de atajos
es el único lugar donde esto se escribe para el usuario, a mano y no derivado, porque un gesto no
tiene combinación de la que leerse.

## El modo de solo lectura

El área de trabajo se abre como **visor** siempre que la respuesta HTTP retenga `annotate` en el
fotograma: un lote `approved` que nadie ha iniciado, un lote completado, una tarea terminada o un
fotograma resuelto dentro de una abierta. Abrir nunca inicia el lote: mientras este declare `start`,
el banner lleva `Start annotating`, y pulsarlo es lo que convierte la página en el editor, sin salir
de ella. El modo es la declaración del propio fotograma (`allowed_actions`), nunca un cálculo de
esta página.

**También es una transición, no solo un estado de entrada.** Pulsar `Finish job` convierte el área
de trabajo en visor **en el mismo lugar** (misma ventana, sin navegación ni recarga) en todos los
fotogramas de la tarea: la mutación invalida las declaraciones de los fotogramas y la página las
vuelve a derivar. La pulsación lo anuncia con un toast, porque todo lo demás que hace es una resta,
y una pantalla con menos cosas no es una explicación.

Qué es un visor:

- **Una sola superficie de explicación.** El banner sobre el escenario dice `Viewing only.` con la
  causa y, cuando la respuesta declara `create_correction`, la vía para seguir:
  `Correct this batch`. Aparece en todos los fotogramas de un lote cerrado o una tarea terminada,
  incluidos los excluidos, donde el aviso de exclusión prometería un Include again que la respuesta
  retiene. Tres causas, tres frases, por orden de prioridad: un lote cerrado lleva la vía de
  corrección; una tarea terminada se nombra y no ofrece nada, porque el modelo de tareas no permite
  volver atrás y el lote sigue abierto; un fotograma resuelto en un lote abierto apunta a la celda
  de la revisión, desde donde puede devolverse.
- **Sin región de clases.** El panel es solo la región Annotations, a altura completa: la región de
  clases, su filtro, su creación rápida y sus insignias de teclas están ausentes, no
  deshabilitados, y `C` y los dígitos no hacen nada. *Qué puedo dibujar* no es una pregunta que un
  visor pueda hacer.
- **La selección resalta; no anuncia.** Una forma seleccionada se renderiza con el tratamiento de
  selección (trazo 2.5 sobre su subtrazo blanco), sin tiradores ni puntos de vértice, y el cursor es
  la flecha por defecto en todas partes: sin cursores de redimensionar, porque no existe tal gesto.
  La polilínea es la excepción en los puntos: sus vértices llevan visibilidad registrada, así que un
  carril seleccionado los dibuja, incluido el marcador hueco de ocluido, como algo que leer y no
  arrastrar.
- **El rail se muestra, con navegación y nada más.** La mano no es una herramienta de dibujo (es a
  lo que se recurre cuando la imagen está en el lugar equivocado) y navegar un lote que nadie puede
  editar es casi todo lo que hace un visor, así que el rail conserva la mano, ocultar/mostrar todos
  los objetos, los tags del fotograma (para leerlos) y la hoja de atajos, y pierde los
  demás botones. La barra de herramientas retiene deshacer y rehacer en un fotograma resuelto y los
  quita cuando la tarea está cerrada.
- **La selección es un único estado, reflejado en todas partes.** Pulsar una forma la selecciona, y
  la fila del panel de objetos se resalta y se desplaza a la vista. El foco del DOM sigue en el
  canvas, que lee sus combinaciones desde su propia raíz.
- **Cerrada la tarea, los verbos propios del fotograma se van con ella, y el de la tarea no.**
  Deshacer y rehacer, *Confirm labels* y el *Include again* del aviso de exclusión dejan de
  mostrarse en todos los fotogramas de un lote completado o una tarea terminada. **El control
  depende de la tarea, nunca del fotograma**: uno meramente *resuelto* dentro de una tarea en curso
  conserva deshacer y rehacer, en gris, mientras que una tarea cerrada retiene toda acción en todos
  los fotogramas por igual, así que recorrerla no cambia nada en la barra. La revisión sigue
  accesible: `complete` es la declaración de la *tarea*, y una vez terminada su botón dice
  `Finished`, la constancia permanente de que el trabajo acabó.
- **La navegación queda completa.** `‹`, `›`, las flechas, la galería de fotogramas y los pasos de
  un track funcionan, y no interviene ningún control de guardar primero: no hay nada que guardar y
  nada se autoguarda. Los tracks permanecen, con toda escritura retenida como `Viewing only`.
- **Las lecturas siguen activas.** Zoom, desplazamiento, pantalla completa, conmutadores de
  visibilidad, el filtro de objetos y copiar (el camino de una caja a un lote de corrección)
  funcionan; pegar y toda otra escritura se rechazan en el motor (`readOnly` en el canvas,
  `READ_ONLY_KINDS` para el teclado).

## Editar cuboides y polilíneas en un escaneo

Los cuboides y polilíneas de un escaneo se editan con las herramientas del rail, así que orbitar
nunca compite con dibujar. **Orbit** (`h`) es el modo de vista en que abre un escaneo: el arrastre
izquierdo orbita, el derecho o con Shift desplaza. **Select** (`v`), **Cuboid** y **3D polyline**
editan: el arrastre izquierdo edita, el derecho orbita y el central (o Shift + arrastre derecho, en
trackpad) desplaza; la rueda sigue haciendo zoom. Una herramienta de dibujo se activa con su botón
del rail o por su clase: la lista Classes o la fila de dígitos (el dígito N activa la clase número N
que el escaneo puede dibujar, las que declaran `cuboid_3d` o `polyline_3d`), con o sin Shift, como
en una imagen.

- **Dibujar.** Con la herramienta de cuboide y una clase elegida, arrastra un borde de la huella
  sobre el suelo (la altura baja robusta del escaneo a lo largo del eje vertical declarado): el
  arrastre es el largo de la caja y su dirección es su rumbo, así que una caja nueva empieza con el
  yaw del arrastre, leído en los ejes frontal e izquierdo del marco declarado como cualquier otro
  yaw. Un arrastre más corto que la dimensión mínima (5 cm) no tiene dirección y no dibuja nada.
  Luego mueve el puntero a cualquier lado de ese borde para fijar el ancho, perpendicular al rumbo,
  y haz clic o pulsa Enter; después muévelo para subir la altura y haz clic o pulsa Enter para
  terminar. Mientras se fija el ancho o la altura, la pista de la barra de herramientas lo dice, y
  cómo seguir, y si el arrastre de la huella termina con el foco fuera de la vista, el foco pasa a
  ella, así que Enter continúa desde el teclado. El selector de clase lista solo clases que declaran
  `cuboid_3d`; sin ninguna, la herramienta se deshabilita con ese motivo. Una vista frontal o
  lateral mira a lo largo del suelo, donde no puede dibujarse una huella: allí la pulsación de una
  herramienta de dibujo no hace nada y la pista indica cambiar de vista.
- **Dibujar una polilínea.** Con la herramienta de polilínea y una clase elegida, haz clic a lo
  largo de la línea; cada clic coloca un vértice bajo el puntero y el último segmento sigue al
  puntero. Un vértice toma la altura del punto del escaneo bajo el puntero: el más cercano en
  pantalla dentro de 10 px, y entre puntos casi igual de cercanos (a 3 px del más cercano), el más
  próximo al ojo, así el vértice cae en la superficie visible y no en una oculta detrás; en la vista
  cenital es el punto más alto. Solo se toma la altura: el vértice queda exactamente bajo el puntero
  y nunca salta de lado hacia el punto. Si no hay ningún punto a menos de 10 px, el vértice recurre
  al plano del suelo, a la misma altura que usa la huella de un cuboide. La huella de un cuboide
  nunca se ajusta a un punto. Enter o doble clic termina la línea y Escape la cancela. Una línea
  necesita al menos dos vértices que no estén todos en el mismo sitio; terminar una con menos se
  rechaza y el dibujo continúa. El selector de clase lista solo clases que declaran `polyline_3d`;
  sin ninguna, la herramienta se deshabilita con ese motivo. Con la herramienta activa, la pista
  dice cómo terminar.
- **Ajustar.** Con la herramienta de selección, pulsar una caja la selecciona y la arrastra por el
  suelo; la caja seleccionada muestra un tirador en cada cara vuelta hacia la cámara, que empuja esa
  cara, y un anillo discontinuo en su base, que gira su yaw en torno al eje vertical declarado. Una
  cara del lado opuesto no muestra tirador ni puede tomarse a través de la caja; orbita para llegar
  a ella. La cara inferior solo está vuelta hacia la cámara desde debajo de la caja. La prueba son
  las propias caras de la caja contra el ojo: un tirador delante de la caja pero detrás de otros
  puntos u otra caja igual se dibuja y se toma, pues nada comprueba la profundidad contra la nube u
  otras etiquetas. Tiradores y anillo son una superposición colocada con la misma proyección con que
  el editor selecciona, y la superposición y la prueba de impacto comparten una prueba de qué caras
  se ofrecen. La caja seleccionada lleva la barra flotante de objeto de la imagen: su clase (las que
  admiten un cuboide, un paso de deshacer), *Frame it* (`f`, la cámara se acerca a ella) y *Delete*.
- **Ajustar una polilínea.** Un clic en un segmento la selecciona, y la polilínea seleccionada
  muestra un tirador en cada vértice. Arrastrar un tirador mueve ese vértice bajo el puntero, a la
  altura del punto del escaneo allí con la misma regla que al dibujar, y a la altura propia del
  vértice donde no haya punto cerca. Pulsar un segmento de la polilínea seleccionada inserta un
  vértice allí, a la altura del escaneo bajo el puntero o si no sobre el segmento, y lo arrastra,
  como un paso de deshacer. Alt-clic en un vértice lo elimina, nunca por debajo de dos vértices;
  Alt-clic en cualquier otro sitio no hace nada. Se rechaza una eliminación o arrastre que dejaría
  todos los vértices en un mismo sitio. Delete elimina la etiqueta entera. La visibilidad por
  vértice no se edita en un escaneo: una polilínea nueva la omite, así que queda desconocida, y una
  polilínea importada conserva la declarada, con un vértice insertado registrado como sin etiquetar
  (`0`).
- **La vista.** El menú de visualización, junto al extremo del dock de fotogramas, contiene el
  preset de vista (Perspective, Top (ortográfica, en vertical hacia abajo, con el frente hacia
  arriba en pantalla), Front y Side (ortográficas, a lo largo del suelo)), cada uno centrado en la
  caja seleccionada y girado con su rumbo cuando hay una; con qué se colorean los puntos, un select
  donde un modo que el escaneo no registra está deshabilitado con su motivo; el tamaño de punto;
  *Reset view* (`0`); y dos regiones que añade el escenario, cada una activable en cualquier momento
  y recordada para el usuario: los primeros planos de la caja y la banda de cámaras. Una vista en el
  preset Top lee las pulsaciones como la vista cenital: solo se ofrecen las cuatro caras laterales y
  no se lee ninguna altura.
- **Primeros planos de la caja.** Una columna a la derecha del escenario con tres vistas
  ortográficas de la caja seleccionada (desde arriba, desde detrás y desde su izquierda), cada una
  lo bastante cerca para encuadrarla y conservando solo los puntos a su alrededor, bajo sus
  dimensiones y rumbo como cuatro campos editables (Enter o salir de un campo lo confirma como un
  paso de deshacer, Escape lo restaura; la altura crece desde el suelo). Sin caja seleccionada la
  columna dice *Select a box to see it up close*. La vista desde arriba es la propia vista cenital
  del editor: con Select activo mueve la caja, empuja sus caras laterales y gira su tirador de yaw
  con la misma máquina y store. Desde detrás o de lado las caras laterales se ven de canto, donde la
  máquina no ofrece tirador, así que esas dos vistas empujan una cara o deslizan la caja con su
  propio arrastre, preparado en el mismo store y confirmado al soltar como un paso de deshacer. Cada
  primer plano sigue la caja tal como está confirmada, nunca un arrastre en curso.
- **Cámaras.** La banda de cámaras, cuando está activa, ocupa la fila superior del escenario. En
  esta versión ningún escaneo tiene cámaras vinculadas (los datos multisensor sincronizados quedan
  fuera: *Scope freezes and deferrals* en [la matriz de soporte](../support-matrix.md)), así que la
  banda dice *No cameras linked to this scan*, con el motivo tras su ⓘ.
- **Teclas.** Con la vista enfocada: Delete elimina la selección, Escape cancela un gesto o suelta
  la selección, Enter termina una altura o una polilínea, `mod+z` / `mod+shift+z` deshacen y
  rehacen, `mod+s` guarda, `v` activa Select, `h` Orbit, `f` encuadra la selección, `i` abre la
  información del escaneo, `g` muestra u oculta los escaneos de la tarea y `?` abre o cierra la
  lista de atajos del escaneo. Las teclas son una sola tabla, `SCAN_KEY_BINDINGS`: el manejador
  resuelve una pulsación contra ella y la lista (Keyboard shortcuts en el botón de ayuda del rail
  cuando lo hay, o `?`) renderiza sus filas, así que no pueden divergir; el panel deslizante 2D
  nunca se muestra en un escaneo. Enter no avanza en un escaneo, ni las flechas: Enter es la
  confirmación del editor, y una tecla que pasara al siguiente escaneo a mitad de una edición sería
  un gesto perdido, así que pasar de escaneo es cosa solo del dock de fotogramas, y sus `‹` y `›` no
  nombran ninguna tecla en un escaneo. Deshacer y rehacer son los de la barra de herramientas: un
  único par, que las teclas también disparan. Mientras se dibuja una etiqueta, deshacer retrocede el
  borrador (el último vértice de una polilínea, de la altura de una caja a su ancho, de su ancho a
  nada) sin tocar el historial, y rehacer no hace nada; durante un arrastre ambos primero lo
  descartan y luego deshacen o rehacen. El ancho y la altura de una caja se leen donde cae el clic
  que los fija, así que un toque sin pasar el cursor antes dibuja lo que señala. Como en el editor
  2D, un clic en el rail, la barra, los controles de la vista o una fila del panel deja el foco en
  la vista: pulsar una fila no toma el foco, y si no estaba en la vista pasa a ella, así que Delete
  actúa sobre la fila recién seleccionada.

La etiqueta seleccionada y la que se dibuja van en el color de su clase sobre un subtrazo blanco,
por encima de los puntos y las demás etiquetas, que los puntos dibujan más finas en el suyo; las
aristas que oculta el propio cuerpo de una caja son discontinuas. Nada en el escaneo se dibuja en
negro. Cada cuboide y polilínea 3D visible lleva el tag de la imagen (el chip neutro con el punto de
la clase, su nombre y el número del panel, sobre una guía), colocado con la regla de la imagen, así
que los chips apiñados se compactan a su número, suben por su guía o van bajo la etiqueta. La guía
de una caja llega a la esquina superior izquierda de su extensión en pantalla, que se mueve con
suavidad al orbitar la vista (una de sus propias esquinas saltaría), y la de una polilínea a su
vértice más cercano a la esquina superior izquierda. No tienen tag una etiqueta detrás del ojo o
fuera de la vista, una oculta, la que se arrastra (su tag espera a soltar) ni la que se dibuja; la
caja seleccionada conserva el suyo, y su barra evita todo chip y guía de la vista según la regla de
la imagen (arriba, abajo, derecha, izquierda; el lugar que menos cubra cuando ninguno está libre).
Los primeros planos no llevan tags: el chip de cada panel nombra lo que muestra. Los tags siguen la
cámara en el fotograma en que dibuja, con sus posiciones escritas directamente en ellos; la página
vuelve a renderizar un tag solo cuando cambia lo que dice, de qué lado cuelga o a qué altura de su
guía está. **Un chip selecciona su etiqueta**, como en una imagen: una pulsación primaria la
selecciona siempre que el editor esté inactivo (con cualquier herramienta, incluida Orbit, donde la
pulsación selecciona en vez de orbitar, y en un escaneo de solo lectura); Shift la añade y la
combinación de alternar la alterna. La pulsación termina ahí: ningún orbitado, desplazamiento,
dibujo, movimiento ni empuje de cara empieza en un chip, la herramienta en la mano sigue activa y la
vista conserva el teclado. Pasar el cursor por un chip lo dibuja entero y vuelve el cursor de
puntero (las etiquetas de un escaneo no tienen estado hover propio); el doble clic en un chip no
termina nada; el clic derecho desplaza, como en cualquier punto de la vista, pues las etiquetas de
un escaneo no tienen menú. La disposición mantiene libres de chips los tiradores de la etiqueta
seleccionada (tiradores de cara, el de rumbo, los vértices de una polilínea), y pulsar un tirador lo
edita, flote lo que flote cerca. A mitad de dibujo o de arrastre, toda pulsación es de la vista. Los
chips siguen dibujándose inertes: el escenario pregunta a la capa de tags qué chip dejó su última
colocación bajo la pulsación (`ScanTagsHandle.chipAt`, los rectángulos que escribió ese fotograma,
nunca el DOM) antes de que la vista se entere, así que el canvas de la vista sigue siendo el destino
de la pulsación. Los primeros planos no tienen chips. El panel Annotations lista cada cuboide y
polilínea; su fila selecciona la etiqueta, la oculta de la vista y la elimina con el mismo historial
que el teclado. La región Classes del panel en un escaneo lista las clases que un escaneo puede
dibujar, dígito por dígito, y una pulsación activa la herramienta de dibujo de la clase; ocultar
todo en el rail oculta todas las etiquetas 3D a la vez.

Las ediciones de un escaneo comparten el plan de guardado y el estado sin guardar de la página con
el documento de imagen: el autoguardado, cada paso entre escaneos, `mod+s` y la protección de
cambios sin guardar los cubren a todos, un cuboide creado en la página y ya almacenado se vuelve a
guardar con el ID del servidor, y una importación editada conserva su procedencia. En un escaneo,
deshacer y rehacer de la barra recorren el historial de etiquetas del escaneo, según la regla de
*Teclas*. Toda frase de la página de un escaneo nombra un escaneo (el encabezado del panel, el
progreso de la tarea, la revisión, sus acciones y Finish job, los banners y el aviso de exclusión),
y el único «marco» que queda es el marco de coordenadas. Select y las herramientas de dibujo se
deshabilitan, con el motivo en cada una y en la pista de la barra, mientras se lee la fuente del
escaneo, cuando su fuente no declara un marco (el servidor rechaza allí toda escritura 3D), cuando
falla la solicitud de la fuente o cuando el escaneo se abre solo para ver. Una solicitud de fuente
fallida se dice como tal: el escenario muestra el rechazo con un reintento y el resumen dice
`frame unknown`, nunca que la fuente no declara ninguno; un escaneo que pasa a solo lectura a mitad
de una edición recurre a Orbit en el mismo renderizado. El rail de un visor contiene solo Orbit y
las formas de mirar.

## El escenario

El área alrededor del activo es el token **`stage`**, nunca `muted`, y **el escenario sigue el tema
de la página**: gris claro en la página clara, gris oscuro en la oscura. Nunca cambia por su cuenta.
Es un rol propio por dos razones: el entorno altera el contraste y el color percibidos de la
fotografía que contiene, un coste real en una herramienta cuyo trabajo es mirar de cerca los
píxeles, así que es un neutro discreto y no cualquier superficie cercana; y un escenario más oscuro
o más claro que la página haría que la pantalla ante la que alguien pasa una hora pareciera otra
aplicación. Un escaneo se asienta en el mismo escenario, y sus puntos y leyenda siguen el mismo tema
(*The scan view* en [`DESIGN.md`](../../../DESIGN.md)).

Debe distinguirse del fondo de la página y también de la imagen: un activo con bordes blancos tiene
que mostrar dónde termina. La suite e2e verifica la brecha de contraste en la página clara y no el
hex; la página oscura la cubren las referencias visuales. `stage` es un token semántico específico
de VisionSet y así consta en [`DESIGN.md`](../../../DESIGN.md).

## La capa de profundidad

**Un mapa de profundidad es una capa para mirar a través de ella la imagen, nunca una herramienta.**
Se mide, no se dibuja a mano ([la
decisión](../architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md)), así
que el editor no tiene herramienta de profundidad y nada en la capa es un objetivo: el panel del
canvas sigue siendo la única superficie de entrada.

- **El botón de profundidad del dock abre su menú**: un interruptor *Depth* (*Show the depth map*) y
  un deslizador *Opacity*, 10–100% en pasos de 5, 70% al principio. Ambos son de la tarea, así que
  se mantienen de un fotograma al siguiente. Las muestras se leen solo al activar la capa.
- **La capa se asienta en la cuadrícula de píxeles del activo**: un canvas al tamaño propio del mapa
  dentro de la transformación del escenario, sobre la imagen y bajo toda etiqueta, con vecino más
  cercano en cada zoom para que un píxel medido nunca se mezcle con uno sin medir. No añade ninguna
  variable CSS al escenario, y la opacidad es un estilo que no repinta nada. Un mapa cuyo tamaño no
  es el del activo no se dibuja, y lo dice.
- **La profundidad válida es viridis**, perceptualmente uniforme y legible con las deficiencias
  comunes de visión del color, de oscuro cerca a claro lejos, lineal entre el mínimo y el máximo del
  descriptor sobre los píxeles válidos; el rango es el del servidor, nunca se recalcula aquí y nada
  se recorta.
- **Sin medición es un rayado gris**, un color que viridis nunca toma, transparente entre sus
  líneas; un píxel no finito nunca entra en la rampa.
- **La leyenda, abajo a la izquierda del escenario mientras se muestra la capa**, es la rampa
  dibujada con la misma tabla que la capa, con sus dos extremos en metros (*1.50 m*, *12.3 m*), el
  mapeo (*Linear · full range of valid pixels*), la muestra de rayado llamada *No measurement*, la
  fuente cuando el mapa la nombra, *Estimated by a model, not measured.* cuando el origen del mapa
  es `estimated`, y un glifo de información que dice la unidad y el eje: metros a lo largo del eje
  frontal (z) de la cámara, no a lo largo del rayo de cada píxel; ni relativa, ni inversa, ni una
  imagen en color. Un mapa sin píxeles válidos dice *No pixel in this map carries a measurement.* en
  el lugar de la rampa y dibuja solo el rayado.
- **La lectura** es la última línea de la leyenda: el píxel del activo bajo el puntero y su
  profundidad (*x 64, y 200 · 2.00 m*, o *· no measurement*), leída de las muestras decodificadas en
  el píxel que contiene el puntero, a cualquier zoom. Fuera de la imagen pide que se la señale.
  Mientras cargan las muestras lo dice, y una lectura rechazada es una frase en su lugar.

## La caja rotada

Una clase que declara `obb` obtiene la herramienta **caja rotada** (el glifo de caja, girado),
derivada de la clase como toda herramienta. Un arrastre dibuja un rectángulo alineado a los ejes,
almacenado en ángulo 0 en su forma canónica (un arrastre alto se almacena como la caja ancha girada
un cuarto, `width >= height` a `-pi/2`; consulta
[anotaciones](../annotations.md#a-rotated-box-is-a-centre-a-size-and-an-angle)); un clic demasiado
corto para ser arrastre no dibuja nada. Seleccionada, ofrece:

- **ocho tiradores en su propio marco girado**, las cuatro esquinas y los cuatro puntos medios de
  los lados. Un tirador mantiene quieta la esquina o el lado opuesto, voltea la caja al arrastrarlo
  más allá y nunca deja que un lado baje del mínimo de la herramienta de caja; los cursores de
  redimensionar giran con la caja;
- **un tirador redondo de rotación** en un tallo 24 píxeles de pantalla más allá del lado que más
  mira hacia arriba en pantalla, así que queda sobre la caja como sea que esté escrita; la gira en
  torno a su centro según el ángulo que barre el puntero (`grab`, `grabbing` al girar);
- **su cuerpo**, que la mueve; el centro se mantiene sobre el activo, así que la caja siempre lo
  toca.

Durante un arrastre la caja conserva sus valores crudos, así que un tirador nunca salta de lado a
mitad del gesto; al soltar se confirma la forma canónica, Escape restaura la caja como estaba, cada
gesto es un paso de deshacer y copiar y pegar la llevan como a una caja. Se renderiza como sus
cuatro aristas, un contorno cerrado en el color de la clase.

## Renderizado de formas

Una regla de color de clase compartida por el canvas, las muestras del panel lateral y las insignias
de clase del resto de la aplicación: `classColor` en
`frontend/annotator/src/adapters/react/paint.ts`. `ui-core` **la importa**; nada la reescribe.

- Una clase **con color en el esquema** lo usa. El relleno es el mismo color con una opacidad que
  aplica la forma; el alfa nunca va incorporado, porque el kernel acepta cualquier notación de color
  CSS.
- Una clase **sin él** recurre a un hash FNV-1a determinista del nombre → `hsl(hash % 360 72% 58%)`,
  estable por clase, sesión y máquina, sin prop de paleta que propagar.
- Un control que solo admite `#rrggbb` (`<input type="color">` en el editor de esquemas) muestra la
  misma respuesta **convertida**, nunca un sustituto. `hexColor` en
  `frontend/ui-core/src/palette.ts` cambia la notación y nada más; devuelve `null` para una notación
  CSS que no puede convertir, y solo en ese caso quien llama muestra un neutro.
- Métricas de forma, todas en píxeles de pantalla: trazo 1.5, 2 bajo el puntero (su forma o su
  chip), 3 seleccionada (la selección es un peso, nunca un segundo matiz), uniones redondas; el
  interior es el color de clase al 14%, 20% bajo el puntero, 22% seleccionada; la línea de una
  trayectoria es el color de clase al 85%, pleno cuando está bajo el puntero o seleccionada. Una
  forma seleccionada se apoya en un fino subtrazo blanco (1.5 a cada lado, 90%). **Nada dibujado
  sobre la imagen es negro**: ningún subtrazo oscuro, halo, contorno ni sombra en una forma,
  tirador, tag o punto de prompt. Los tiradores son redondos: puntos blancos de 9 con anillo de 1.75
  del color de clase, exactamente en las ocho posiciones que mide la prueba de impacto, más el de
  rotación en su tallo en una caja rotada; los vértices se renderizan mientras está seleccionada o
  es una vista previa de sugerencia, radio 3.5, el mismo punto blanco y anillo. El tirador o vértice
  bajo el puntero crece, con anillo del color de la forma.
- **Cada objeto dibujado lleva un tag con su nombre** (`ShapeTags`, una etiqueta en el canvas, no
  los tags de clasificación del fotograma): un chip neutro que flota sobre la forma, unido a su
  esquina superior izquierda (el vértice más cercano a ella, en lo que tiene vértices) por una guía.
  El chip usa la superficie y tinta del popover, así que se lee igual sobre una foto oscura o clara
  en ambos temas: 20px de alto, totalmente redondo, 11px / 500, un punto del color de clase (8px),
  la clase y el número del objeto en cifras tabulares atenuadas, el número propio del panel, según
  el orden de dibujo de todo el fotograma, así que ocultar una forma no renumera nada. Su borde de
  1px es el color de clase al 55%, pleno mientras el objeto tiene el cursor o la selección. La guía
  es de 1px del color de clase al 80% (pleno con cursor o selección), de al menos 8px de largo, sube
  recta hasta el punto y termina en la esquina en un punto de 7px del color de clase con anillo
  blanco. Sin sombra ni borde oscuro, y nada en el tag se mueve: hover y selección cambian un color
  al instante. Donde los chips chocarían, el posterior colapsa a su número en el mismo sitio, luego
  sube por su guía una fila de chips cada vez (hasta tres filas; una guía pasa por detrás de todo
  chip que cruza, pues todas se dibujan bajo todos los chips), y solo entonces cuelga bajo la forma
  desde su esquina inferior izquierda, y solo donde ese sitio no cubre **ninguna otra forma**: un
  chip sobre la caja vecina se lee como su nombre. Sin sitio libre, toma su esquina colapsado, sobre
  otro chip, antes que dejar una forma sin nombre. Cerca del borde superior del fotograma va bajo la
  forma; se mantiene dentro del borde derecho mientras su guía aún llegue a la esquina. La forma
  seleccionada y la propuesta enfocada reclaman primero sus sitios. El chip de una etiqueta 3D
  proyectada dice `3D` y lleva un candado, sin número (el panel no lista ninguno).
- **Un chip selecciona su objeto** (`chipAt`). Pulsarlo es pulsar el nombre de su forma: selecciona
  el objeto (Shift lo añade y la combinación de alternar lo alterna, como en el cuerpo) y no pasa de
  ahí, así que ningún dibujo, movimiento o redimensionado empieza en un chip, sea cual sea la
  herramienta, y un fotograma de solo lectura también selecciona. Pasar el cursor por un chip es
  pasarlo por su forma (la forma se ilumina, el chip se dibuja entero, el cursor es el puntero), el
  clic derecho abre el menú de la forma y el doble clic en un chip no inserta un vértice en la
  arista de abajo. Los chips son traspasables con la mano activa, a mitad de dibujo (el siguiente
  vértice de un polígono puede caer donde flota un chip, y gana el vértice) y con una sesión de
  sugerencia abierta (la pulsación es un punto de prompt); los chips de una propuesta y de una
  etiqueta 3D proyectada no seleccionan nada. **El chip sigue dibujándose inerte**
  (`pointer-events: none`, `aria-hidden`, sin control): el panel del canvas comprueba los impactos
  en los chips a partir del mismo plan puro que dibuja la capa de tags (`tagPlan`), así que el
  destino de la pulsación es ese panel, que ningún commit elimina, y la regla de foco para la que
  existen las capas inertes se mantiene intacta. El teclado nunca cae en un chip; las filas del
  panel lateral dicen lo mismo con sus controles.
- **Lo que cuesta un tag.** Los tags son HTML colocado en coordenadas del activo dentro de la
  transformación del escenario y dibujado a tamaño de pantalla con `--vs-tag-scale` (el zoom inverso
  que el escenario publica con sus trazos), así que las props de un tag nunca mencionan el zoom; la
  disposición se calcula con el zoom redondeado hacia abajo a un paso de √2 (`layoutZoom`), así que
  una muesca de rueda dentro de un paso no cuesta nada a los tags y cruzar un paso los recoloca una
  vez, reescribiendo solo los tags cuya decisión cambió. El canvas hace ese plan una vez y de él
  dibuja y comprueba impactos, así que mover el puntero no recalcula la disposición; el hover
  reescribe solo los dos chips entre los que se mueve. El tag de una forma arrastrada espera a
  soltar.
- **Una caja 3D proyectada** dibuja discontinuas, con el patrón de tramo ocluido, las aristas que su
  propio cuerpo oculta a la cámara, y el resto continuas.

**La vista previa de una sugerencia es un tercer estado visual, no una forma marcada como
seleccionada.** La selección conlleva la fila del panel, la tecla de borrar y las reglas de teclado
que una propuesta no debe tener. Sus vértices están visibles todo el tiempo que está en pantalla,
sin decimar en cada cambio de tolerancia, porque *de eso* trata el control de tolerancia: dónde se
ganó o perdió precisión. Su contorno es discontinuo (5 sí, 3 no) sobre un relleno tenue (6%, 14%
para el candidato enfocado) y el de una anotación aceptada es continuo, lo que distingue de un
vistazo lo propuesto de lo confirmado; su chip es el chip de un objeto con ✦ como punto, la clase y
la confianza coloreada por nivel, con borde y guía discontinuos (continuos para el candidato
enfocado). Una propuesta débil (menos del 50%) se ve más débil antes de leer su número: guion más
corto con trazo más ligero y tag más tenue. Un candidato de detección excluido de la aceptación se
dibuja como excluido y no meramente más tenue (cuatro señales, porque la opacidad sola se veía casi
sólida sobre una fotografía): contorno punteado, un rayado de franjas blancas y del color de clase
en lugar del relleno (se lee sobre una foto oscura o clara, sin negro), la forma entera a media
intensidad con sus vértices más atenuados, y `left out` en su tag.

**Un tramo ocluido de una polilínea es discontinuo, con un patrón propio.** Un segmento está ocluido
cuando cualquiera de sus vértices está registrado como ocluido, así que la línea se lee oculta desde
el vértice oculto en adelante; los segmentos ocluidos consecutivos se dibujan como un tramo, y los
tramos continuos y discontinuos comparten el vértice de unión. El guion es corto y espaciado (un
trazo sí, tres no: 1.5 y 4.5, en píxeles de pantalla), así que se distingue del `6 4` de la vista
previa de dibujo y del `5 3` de una sugerencia. Un vértice `unlabeled` se dibuja como uno visible.
Con el carril seleccionado, un vértice ocluido es hueco, con contorno discontinuo. Una polilínea sin
nada ocluido es una línea continua, exactamente como antes.

**El cursor promete el resultado común, no el raro.** En modo Select, pasar sobre una forma (su
cuerpo, su franja de borde o un vértice) muestra la flecha simple: pulsar ahí *selecciona*, y solo
pasa a mover si el puntero luego se desplaza. Quien indica qué forma tomaría una pulsación es el
**resaltado** de hover, no el cursor. El `move` de cuatro flechas aparece solo mientras hay un
arrastre en curso, y los cursores direccionales solo en los tiradores de una caja seleccionada,
donde nombran un eje que la flecha no puede.

**El tag nombra; no oculta la imagen.** Cada objeto lleva uno para que un fotograma se lea sin el
panel, y la disposición es lo que evita que cuarenta oculten el activo: un chip apretado cede a su
número, luego sube por su guía, y va bajo su forma solo donde no cubre otra, antes que tapar el
sujeto del vecino.

**El trabajo de un modelo se marca; el de una persona no.** `provenance: "model"` gana el glifo de
destellos en el estado de la fila del panel lateral (se muestra ahí salvo que una marca más urgente,
un valor faltante o el estar oculta, ocupe el único hueco), y el nombre accesible y el tooltip del
estado llevan siempre la afirmación en palabras con el `model_ref` completo. Ese glifo es la *única*
marca de procedencia de la fila, y es un botón: abre un popover de 300px (`ModelDetails`) junto al
panel, sobre el escenario, que dice cómo hizo el modelo la etiqueta, según el registro almacenado
(modelo, revisión, tarea, tipo de prompt y runtime, con cada campo que el registro dejó vacío como
**Not recorded**) o, para una etiqueta sin registro, el `model_ref` y **Not recorded**; nada se
infiere del nombre del modelo. El nombre del modelo se ajusta en líneas, una revisión de 40
caracteres muestra sus primeros siete, y ambos se copian completos. El menú `⋯` de la fila abre el
mismo popover (*Model details*), que es la vía cuando una marca más urgente ocupa el hueco; la línea
*Made by* de una máscara y de una pose tiene el mismo botón. Seleccionar una etiqueta nunca lo abre.
Abrirlo lleva el teclado al popover; Escape o una pulsación fuera cierran solo el popover, y el
teclado vuelve a donde estaba. Una sugerencia aceptada de una conexión almacenada se guarda con esa
conexión y el tipo de prompt (`point_suggest` para un clic, `text_detect` para Detect all), así que
el servidor la registra; un modelo de navegador no tiene conexión almacenada y sus etiquetas no
registran ninguna. Nunca solo color: el color de clase ya es dato del usuario y no puede significar
además procedencia. **La ausencia es el caso humano**: sin insignia "manual", sin marca en el camino
común, porque la fila que un revisor ve mil veces es la que debe permanecer callada. La procedencia
`import` no se marca hasta que haya un importador cuya marca signifique algo.

**La confianza se muestra en la vista previa viva de una sugerencia (su tag y su barra de revisión)
y en ningún otro lugar del editor.** El número dice a alguien si aceptar una propuesta; una vez
aceptada, la forma es una etiqueta como cualquier otra y la puntuación es adorno en cada lectura
posterior. No se descarta (`confidence` y `model_ref` se almacenan sin cambios) y su sitio es la
revisión de etiquetas de modelo, donde una interfaz que la muestre debe además nombrar *qué mide*:
la puntuación de una máscara pedida por punto y la afinidad de prompt de una detección son
magnitudes distintas en escalas distintas, y no pueden agruparse, umbralizarse ni ordenarse juntas.
**Donde se muestra, tiene una sola forma, el porcentaje entero**: `confidencePercent` en
`frontend/annotator/src/adapters/react/paint.ts`; quien muestre el número la importa, porque dos
notaciones para una magnitud son un número que se contradice. Una confianza `null` se lee como
ausente, nunca como `0` ni como puntuación baja.
