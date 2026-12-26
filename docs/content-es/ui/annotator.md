# La anotación *workspace

Abierto un trabajo de anotación para etiquetar e imágenes de reseña o punto-escáners de nube. Esta página describe el
diseño, controles, y comportamiento del editor.

Ve [El navegador *client](../ui.md) para su *API y salvar flujo,
[*Annotations](../annotations.md) para #sello y siguiendo reglas, y
[DISEÑO.*md](../../../DESIGN.md) Para la fundación visual.

## El *workspace es *self-suficiente

El editor salva antes de *navigating espalda o moviendo entre ventajas. Crea perder clases de
la lista de clase. Uso el botón de verja del muelle de marco para abrir los marcos del trabajo sobre el editor y
regreso al mismo marco o abrir otro.

## El diseño

**Una barra, entonces tres columnas fijas: el raíl, el cuadro y la #panel.** Un 48*px la barra corre el
ancho lleno; debajo lo, el raíl de herramienta en el borde izquierdo, la fase que toma la sala entre, y la
#panel en el borde derecho, todo cota llena. Mientras  son abiertos, las pistas de una secuencia toman una cuarta
columna entre el raíl y la fase. El orden de lectura es la obra  es: las herramientas que sorteo,
el cuadro dibujado encima — con qué marco, la manera al otros y el zum que flota encima él en una
píldora — entonces la #panel que aguanta qué puede ser dibujado y qué está dibujado. Nada cambia #puesto
de enmarcar para enmarcar.

| Contenidos | de zona |
| --- | --- |
| espalda | de Barra (encabezando la columna del raíl) *· el nombre del lote *`›` *`Job · n frames` (*`Job · n scans` para un trabajo de escáners) — entonces, en el fin lejano, el salvar estatal y el |
| raíl de progreso del trabajo | cuatro carreras: Selecciona y la mano; las formas, entonces Sugerir, entonces las formas no *drawable todavía; las etiquetas del marco (en un *schema con una clase de etiqueta) y las pistas de la secuencia (en un marco de una secuencia); en el pie, el escondrijo/asoma todos los  objetos, entonces la capa de atajo. En un escáner las mismas carreras aguantan las herramientas del escáner: Selecciona y Órbita; *Cuboid y 3D *polyline; las etiquetas y las pistas del escáner; el mismo pie |
| Sigue | 360*px, sólo mientras abierto en un marco de una secuencia: sus pistas y, debajo les, la pista seguida y las herramientas de la secuencia |
| Escenifican | la barra de la herramienta sobre el cuadro (la herramienta activa y la clase  dibuja; mientras Sugiere está armado, sus opciones y su estado; en su fin lejano, *Confirmar #sello*, *trabajo de Reseña* en el último marco, entonces deshacer y rehacer). En un escáner la misma barra nombra la herramienta del escáner, la clase  dibuja y lo que la prensa próxima , con el mismo fin lejano. En el cuadro: la información del marco ⓘ superior-izquierdo, con los chips de etiqueta del marco junto a él encima un *schema con una clase de etiqueta, nota superior-derecho, y el muelle de marco centro inferior — *`‹ Frame n of m ›`, los marcos del trabajo, el zum, y en una imagen con un mapa de profundidad su carta de profundidad, cuya leyenda entonces sienta inferior-izquierdo; en un escáner, el zum del escáner y su #Panel de |
| carta de la exposición | 256*px, o más ancho si la persona lo arrastra, después de la fase: Clases y Anotaciones, de su copa |

** hay no Próximo y no *Skip.** Andando un trabajo es navegación : el muelle  *`‹` / *`›` y los
tonos de flecha *`←` / *`→` salva primero y el movimiento — igual salva-primera ruta la #panel de marcos, yendo a
un número, *`shift+←` / *`shift+→` (diez marcos), *`Home` / *`End` y atrás tomar,
tan  hay una tubería y uno coloca el no-regladeobra perdida está aplicada. Un marco con #sello
está resuelto por el *kernel como las #sello están escritas (*`progress_after_annotating`), así que nada tiene que
 ser pulsado para  acabarlo. Qué queda al final está decidido en **la reseña del trabajo**, donde
cada marco que todavía necesita una decisión es en ver inmediatamente — abajo.

**Emotivo a otras tierras de marco en Seleccionar.** Cualquier cosa estuvo armada — una forma de dibujo  y su clase,
o Sugerir — está puesto abajo encima llegada, así que nada está dibujado en un marco por una herramienta escogida para el
anterior un. El raíl y el espectáculo de cursor Seleccionan, y ninguna clase está armada. Una clase nuevamente añadida
todavía se arma en el marco  estuvo añadido encima.

**La anotación continua es optar-en.** *Diseño > de encuadres y las puntas > Mantienen dibujar herramienta entre
marcos* (fuera por *default, mantenidos en este navegador único) lleva la clase de dibujo y forma al
marco próximo cuándo aquel marco les puede tomar; un leído-marco único o incompatible tierras en Seleccionar. La
herramienta armada es el  el raíl y el espectáculo de barra de la herramienta. Sugiere nunca es llevado, con la
preferencia encima o fuera: *AI la asistencia está cambiada fuera entre marcos, las propuestas pendientes están caídas
y nada está pedido en el marco nuevo por él. El modelo y opciones último escogidos en el
proyecto está recordado, así que armando Sugiere otra vez les ofrece, comprobado contra el marco nuevo y
clase; un modelo recordado que ya no las #acceso está dicha (*`Choose a model`), nunca *swapped para
otro modelo, y nada está pedido hasta que uno está elegido de la lista.

**La barra dice donde  eres y donde los estands de obra, y nada encima  mueve entre
marcos.** El *breadcrumb trunca antes de que cualquier cosa en el derecho da manera. Bajo un 56*rem barra
(el 768 *px *viewport piso) el progreso cae su palabra y mantiene *`settled / total`, y el
salvar estatal mantiene su punto y cae su palabra, excepto *`Not saved`; ambas estancia llena en el
nombre accesible.

- **El progreso del trabajo está asomado aquí y en ninguna parte más**: un *muted píldora con una red — la acción
  resuelta, cerrando en *`success` — junto a *`settled / total settled` en cifras tabulares.  Es una
  imagen -#sello de función (*`n of m frames settled`), no un control:  abre nada. *Resuelto* es
  la palabra propia del producto, *`SETTLED_PROGRESS` (anotado, *skipped, aceptado): el total menos
  *`outstandingWork`, así que nunca va atrás cuándo un marco está aceptado. Los corros de
  número resueltos en desde abajo cuándo  cambia (220*ms; un apagarse moción reducida debajo), y la red  *arc
  facilidades a su #periodo nueva. Qué todavía está esperando, estado por estatal, es la reseña del trabajo es — abajo.
- **El salvar estatal dice donde la obra es, sin un *tooltip** — *`Edited`, *`Saving`,
  *`All saved`, o, después de una negativa, *`Not saved` en el *`warning` tono. Una píldora con un *hairline: un
  punto que es el estado (*muted mientras editado, *pulsing mientras salvando, *`success` una vez salvado,
  *`warning` después de una negativa) y la palabra, las cuatro palabras que comparten una celda de verja así que su ancho
  nunca cambios.  Es un vivo *`status`, y  viene primero, antes del progreso. ** Alega un
  salvar sólo después de que uno**: en un marco aquello sólo ha sido mirado en  está montado pero vacío y
  escondido (*`data-state="idle"`), así que su sala está mantenida y nada junto a él mueve cuándo el primero
  editar llega. *Por qué* un salvar estuvo rechazado es una frase en la columna de aviso, nunca aquí. La página
  salva en su propio — ver [*`ui.md`](../ui.md#saving) — tan  hay ningún Salvar botón; *`⌘S` salva inmediatamente.
- ** Hay ningún movimiento de reseña en la barra y ninguna carta de desbordamiento.** Entrega para reseña, Acepta y
  Regreso a *annotator es movimientos en el azulejo de un marco en la reseña del trabajo, ofrecido por la misma regla
  como cada otro movimiento allí. Los atajos de teclado son el raíl   botón de ayuda, o *`?`.

**El muelle de marco es qué marco , la manera al otros, y el zum — una píldora en el
cuadro.** En el centro inferior de la fase: *`‹`, *`Frame n of m` en cifras tabulares, *`›`; el botón
de verja (*`⊞`, o *`g`) aquello abre los marcos del trabajo; entonces *`− 86% +`, cabido (*`mod+0`) y *fullscreen.
 Está construido como las barras de tela son, una medida arriba — 32*px botones en un 36*px píldora en *`popover`,
*lifted con *`vs-float`, cada nombrando su acción y su tono en un *tooltip. La #puesto es tan ancha
como el número más ancho del trabajo, así que andando un trabajo  no *shuffle las flechas bajo un cursor aquello no
ha movido, y una prensa encima  gira él a un campo: tipo un número, Introduce va allí (a través del mismo
 salvar-primera ruta), la evasión lo pone atrás. En cualquier fin unas estancias de flecha, *withheld con su razón
(*`This is the last frame`), así que la píldora mantiene su forma. Ninguno de sus botones toma el foco en
prensas, así que la tela mantiene el teclado; llegando en un marco entrega el teclado a su vista, así que un
paseo de *`→` pulsa logra cada marco. El cuadro está cabido por encima de la banda los estands de píldora
en, tan en aptos la píldora cubre ninguno de él; *zoomed o *panned, el cuadro puede pasar debajo lo. Una imagen
que lleva un mapa de profundidad añade el botón de profundidad (*`Layers`) en el fin de la píldora, después del zum
([La profundidad *layer](#the-depth-layer)); una imagen sin uno no lo asoma.

**El fin lejano de la barra de herramienta es qué está hecho al marco globalmente, entonces el registro de orden.**

- ***`Confirm labels`**, mientras el cable declara *`confirm` — el modelo del marco-escrito etiqueta
  mantenido en uno pulsa, con su cuenta. No mueve del marco: confirmando está manteniendo
  qué es encima pantalla, y la manera encima es el *stepper.
- ***`Review job`** En el último marco, donde el paseo a través de los fines de trabajo — con la cuenta de
  marcos todavía necesitando una decisión, llenó una vez que la cuenta es cero. Está ido una vez el trabajo
  declara ninguna acción (un trabajo acabado) y  hay ningún lote para empezar. *`r` Abre la reseña de
  cualquier marco, y tan hace el trabajo de Reseña de *la #panel de marcos*.
- **Deshacer y rehacer**, inutilizado con la razón (*`Nothing to undo`) más que escondido, porque una
  historia vacía es un estatal una persona es en constantemente.  Mantienen los verbos de marco' *lifetime: en un
  marco resuelto dentro de un trabajo abierto  se quedan, *withheld (*`Viewing only`), así que la barra mantiene su
  forma como el trabajo está andada; una vez el trabajo entero está cerrado ellos  deja.
- ***Autosave Dice cuándo un gesto está aguantándolo**: una vez la espera es arriba mientras un arrastrar, un polígono
  abierto o una sugerencia pendiente es en progreso, el salvar estatal lleva
  *`data-autosave="held"`, y el salvar va el momento los fines de gesto. Las #sello de un escáner son
  *autosaved la misma manera: el marco mantiene ambos documentos, la espera retoma en un cambio a
  tampoco, un plan lleva ambos, y una caja o *polyline el ser dibujado o un arrastrar en el editor del
   escáner aguanta el salvar como arrastrar en el cuadro hace.
- **En un escáner** la barra aguanta la herramienta del escáner, la clase unos sorteos de herramienta del dibujo como (un seleccionar de
  las clases que control que forma) y uno *muted línea encima lo que la prensa próxima hace — o por qué las
  herramientas de editar no pueden ser utilizadas — dónde las opciones de herramienta de un cuadro son, con el mismo fin lejano. Los zums de vista de un
  escáner su cámara propio, así que el fin del muelle de marco aguanta el zum del escáner (− y +) y
  su carta de exposición en vez del zum de un cuadro. Cuántos de los puntos del escáner los controles de vista,
  y su marco, es un *muted línea en la izquierda inferior de la vista, ido en una vista demasiado estrecho para él y
  el muelle ambos.

**La reseña del trabajo resuelve qué queda y acaba el trabajo** — un diálogo sobre el editor con
cada marco del trabajo como azulejo, los todavía necesitando una decisión primero (*`Needs a decision`,
entonces *`In review`, *`Pre-labeled`, *`Not labeled`, *`Excluded`, *`All`). Un azulejo asoma el cuadro
entero con sus #sello dibujadas encima él en el clavado *schema  colores, y dice en palabras lo que
el cuadro puede no: el número de #sello, el marcador de modelo más bajo (*`lowest 34%`), cuántas #sello
de modelo son *unscored, y cuántas #sello no son dibujadas — etiquetasdeimagen entera, máscaras, 3#D #sello, o
cada #sello de un marco sin medida grabada. #Sello que no podría ser cargado dice tan, y nunca
es asomado como marco sin #sello. Un azulejo pide sus #sello sólo mientras  es cercano la
parte visible de la lista, y nunca cuándo  tiene ninguno. Cada azulejo ofrece los movimientos el marco
propio *`allowed_actions` declara: **Confirma #sello** (*`confirm`), **Excluye** (*`skip`),
**Incluye otra vez** (*`restore`) y el pase de reseña  propio tres — **Entrega para reseña**
(*`submit_for_review`, a *`review_pending`), **Acepta** (*`accept`) y **Regreso a *annotator**
(*`return_to_annotator`, atrás a *`annotated`, manteniendo las #sello y haciendo el marco editable
otra vez) — y **Abierto**, el cual salva y abre el marco. Entregando está marcando un marco para un pase
de reseña, no encaminamiento lo a una persona: este producto tiene no *annotator identidad. Dónde el *kernel nombres
una negativa para un movimiento (*`withheld_actions`), el movimiento está dibujado discapacitado con aquella frase;
*otherwise  es ausente — nada aquí lee un progreso y decide un movimiento es legal.  hay no
*Ningún objeto*: grabando un marco vacío revisado no ha declarado acción, así que un marco vacío está
excluido o etiquetado (ve [*Annotations](../annotations.md)). Cada movimiento salva el marco abierto
primero y estancias en la reseña — ninguno de ellos *navigates; un rechazado uno dice tan por encima de los azulejos. ***`Finish job`** Es en la jefa de la
reseña: la acción propia del trabajo, *`complete`, *withheld con su razón y su cuenta — *`3
frames still need a decision — label, confirm or exclude them to finish the job` — hasta cada
marco está resuelto.

**Un marco excluido dice tan, con su remedio**: el aviso sobre el cuadro (*`… is excluded,
so it will not reach the dataset …`) lleva **Incluye otra vez** mientras el cable declara
*`restore`.

**La información del marco es un ⓘ, superior-izquierdo en el cuadro.** Cerrado, es sólo el icono (32*px).
Pulsado, o en *`i`,  crece en sitio a una carta — sobre el cuadro, emotivo nada — de quién
primera línea es *`Frame n of m ·` y la palabra de progreso junto a su punto (**el estado nunca es pintar
solo**). Debajo lo: el contenido-*hash jefa, allí siendo ningún *filename en el cable, con un botón
que copias el llenos *hash; las #sello, y, cuándo un modelo escribió cualquiera de ellos, *`N from the model`;
los hechos del cuadro, o el escáner es (medida y formato, cuenta de punto, el nombre de la fuente, la #puesto
en un vídeo, cuándo  estuvo añadido) — sólo aquellos el cable tiene; y un *footer nombrando el *schema versión
el lote está clavado a (*`v1 pinned`), con *`· v2 is active` cuándo la versión activa del proyecto es
más nueva. El alfiler es el contrato  el lote está juzgado en contra y  es movible, así que  está dicho
aquí; el nombre de la fuente y la versión activa está leída sólo mientras la carta es abierta. Abriendo
no toma el teclado de la tela; Evasión o una prensa exterior lo cierra. Su estancia de palabras
en la página mientras  está cerrado pero es inerte y escondido.

**Las etiquetas del marco son chips junto al ⓘ**, en un *schema aquello declara una clase de etiqueta. Una etiqueta es una
#sello  del cuadro entero, así que no tiene ninguna fila en la lista de objetos; la fila de chips dice cuál
unos el marco tiene, en sitio, sin inaugural cualquier cosa: cada chip es la clase   *swatch y su
nombre (la palabra es siempre allí — un estado nunca es pintar solo), en el *schema  orden, como muchos
como cuatro y entonces *`+n`. Un marco con ninguno dice *`No tags`, tranquilamente; un *schema sin clase de etiqueta
asoma nada en absoluto, desde una fila que dice *Ninguna etiqueta* donde ninguno puede existir alegaría algo
falta. Uno pulsa en la fila abre las etiquetas del marco *popover debajo él — igual *popover el botón de etiqueta del
raíl y *`t` abierto, y donde las etiquetas están editadas (abajo) — y los chips siguen una
etiqueta como  es *toggled allí. La fila está puesta sobre la fase junto al ⓘ es 32*px esquina, así que
nada mueve cuándo una etiqueta llega o va; mientras la ⓘ carta es abrir la carta crece encima lo y
la fila se apaga fuera y deja el orden de tabulador. En un marco que no puede ser escrito los chips están
asomados y el *popover  propios está inutilizado. Una clase de etiqueta No tiene ningún grupo y ninguna etiqueta requerida: los
chips son planos, y la fila nunca advierte.

**Un tono está dibujado una manera , como *`Kbd` *keycap** — en los chips de etiqueta, las filas de clase y en
*tooltips; el *hotkey continúa en fantasma y controles de esbozo, de *`core/input/bindings.ts`. *`enter`
Cierra una red de polígono, acaba una línea y acepta una sugerencia, y  nada con nada en
progreso; *`←` / *`→` paso entre marcos, *`shift+←` / *`shift+→` diez a la vez y *`Home` / *`End`
a los fines (mientras una selección movible existe las flechas *nudge lo en cambio; ve *Precisión*), *`g` abre los marcos del trabajo, *`u` y *`l` va al marco próximo
que necesita reseña y el próximo con un marcador de modelo bajo (ve *La #panel de marcos*), *`-` / *`=` zum, *`r` abre la reseña, *`t` las etiquetas del
 marco y *`i` la información del marco. Todos son en
la capa de atajo, el cual deriva sus filas del registro obligatorio vivo.

## En-mensajes de editor, y esperas

**En-mensajes de editor tienen uno emerge, superior-derecho de la fase** (*`EditorNotice`). Cada
frase los flotadores de editor sobre el cuadro va a una columna *inset 16*px de bordes superiores y derechos de la
fase: un rechazado salva, un movimiento de progreso rechazado, y un lote o trabajo
que no podría ser abierto. **El sugerir la herramienta no es en aquella columna**: qué  está haciendo,
por qué  puede no, y sus opciones son la herramienta   propios, así que  están dichos en la barra de la herramienta
por encima del cuadro (*La #tira de herramienta*, abajo) y nunca sobre el ser de cosa perfiló. Superior-derecho es la esquina nada más ocupa:
la información ⓘ es superior-izquierdo y el muelle de marco centro inferior. El ⓘ es el chip del papel — un
*`background` superficie con un *hairline borde, *`rounded-[10px]` — y el muelle de marco es *lifted
como las barras de tela son, con *`vs-float`.
La columna es un *stack, más-bloqueador primero, porque más de uno de aquellos puede ser cierto inmediatamente
. Su ente envuelve *mid-*token — una remisión de modelo es una  *unbroken serie y no el
ancho fijo garantiza el próximo una #acceso, así que envolviendo es el invariable y el ancho es consuelo .

**Una espera está informada apenas  empieza, y una vez informó  se queda para al menos 250*ms.**
Obra aquello ha empezado y asoma nada es el estado  en qué *cariz* laborable *y* roto
igualmente, así que el gatillo es la petición  dejando. El piso es la asimetría : pareciendo es
gratis, y desapareciendo después de que dos marcos es el *glitch. Dónde una espera tiene un segundo valor
de umbral cruce, qué parece es **prosa**, nunca un segundo indicador. El ejemplo obrado es
el sugerir herramienta: del momento la petición es *dispatched una porra cruza la región el
modelo está leyendo y un chip junto a él dice *`Looking at that…`; pasado 1.5*s el chip dice
*`Still looking…` con una segunda línea que dice que el primer clic en un marco es el lento un,
y un ⓘ parece en la barra cuya carta dice igual.

**Una espera está asomada sobre qué está siendo leído, y nunca en el cursor.** Una red o un *spinner
junto al puntero lee como la máquina habiendo *cogido* más que tan obra en progresa —
 mueve con la mano y sienta en la cosa que es mirado en. El sugerir la espera de la herramienta es una
*región*, no una marca en el clic: una banda de luz blanca con una clase-frente de color que barre una
pantalla-*sized barrio del clic (*clipped al cuadro), la caja de la propuesta aguantada en un
*refine, o el marco entero para Detectar todo, sobre un décimo del color de clase con una clase-borde
de color (*`CanvasSuggestionWait`, una fase *overlay junto a las barras de tela, inertes al puntero).
Sus palabras son un chip flotante  junto a la región en el *popover  superficie con *`vs-float`, así que
 leyeron sobre un piso brillante y un oscuro uno igualmente — abajo lo, más encima, derecho o dejado (para
Detectar todo, dentro del marco a lo largo de su copa, entonces su inferior), en la primera #algo que portadas la etiqueta de ninguna
forma y ninguna barra de tela. Las etiquetas' los sitios provienen la capa de etiqueta' diseño puro propio
(*`shapeTagRects`), nunca del *DOM, y está salido sólo mientras una petición es fuera. La
barra mantiene un pequeño *spinner y el nombre del modelo de contestar; la frase es todavía su vivo
*`status`, leído por un lector de pantalla y escondido del ojo, y el chip está escondido de
*assistive tecnología, así que la espera está anunciada una vez. Transforma y opacidad sólo; moción reducida
debajo los controles de banda todavía como lavado blanco y la estancia de palabras.  hay no cursor ocupado.
**Un indicador nunca es marca-pintó**: color de clase y blanco en el cuadro, tranquilo
*neutrals en la barra.

## La región de clases

Selección de clase es una **lista ** en la región superior de la #panel — qué está siendo escogido
entre es la ontología, y una lista mantiene todo de él uno clic fuera, tan *qué puede  dibujo
aquí* es siempre encima pantalla. Las filas son tranquilas, 28*px: el *hotkey dígito como *muted texto *· un 8*px punto en
el color de la clase *· el nombre *· cuántos de la clase es en este marco (un cero *faint, desde entonces
 es el caso común  y no noticioso), nada más, en el
***schema  *authored orden y sólo aquello**: una lista persistente que *reordered él por
*recency movería filas bajo el cursor, y los dígitos son *schema #puesto. *`c` Foco
su filtro, Introduce toma el primer partido, dígitos 1–9 activa directamente, y la herramienta derivada
sigue la clase. Cuándo nada empareja qué estuvo escrito la última fila es
*`Create class "<text>"`, el cual abre el añadir-un-diálogo de clase en aquel nombre; un vacío *schema
*renders una invitación en vez de una lista vacía. ** Asoma la clase de dibujo y nunca
sigue la selección** — *re-*classing una anotación de existir es una fila de objeto   carta, una
cuestión diferente sobre un objeto diferente. En un marco nada puede ser dibujado encima, la lista
todavía *renders — qué clases existen las estancias ciertas allí — con cada fila discapacitada *y
llevando por qué*.

**La clase de dibujo  *lifetime es el trabajo**, no el marco:  sobrevive mover a la ventaja
próxima, porque alguien etiquetando una clase a través de un clip lo elige una vez, y  sobrevive un
*re-alfiler.  Para en el borde del trabajo, el mismo alcance el portapapeles tiene y para la misma
razón — un paté y una clase de dibujo tanto pertenecer a uno clavó *schema.

**Una fila elige la clase, y el raíl elige la forma.** Una clase acepta un *conjunto* de
geometrías; pulsando una fila arma la clase con su primer *drawable forma, y cuál de sus
formas está dibujado es el raíl es — el raíl  lista el conjunto entero del proyecto de formas cualquier clase
está armada, encendiendo la clase armada  propio, y pulsando una forma la clase armada no puede producir armas
la clase que puede. Las filas utilizaron para llevar un chip por forma; el raíl es el  controla para
aquella decisión, así que los chips fueron. Cada fila es un botón . Una fila que lleva una
**negativa** es que botón *`aria-disabled`, con la razón como su *tooltip — *explicado e
inerte*.

Palabras de geometría son **#sello de exposición , nunca el cable valora** — *`box`, no *`bbox`; *`tag`, no
*`classification_tag`. Un mapa, *`GEOMETRY_LABELS`, compartido con la #tira de herramienta.

**Una clase que declara sólo *`classification_tag` no es en esta lista en absoluto.**  Tiene ningún
gesto de tela; las etiquetas del marco — abrieron del raíl — es donde  está asignado. Es también excluido de la cuenta
la regla de cota de la región lee.

## La #panel de lado

La #panel, después del cuadro en el borde derecho, cota llena y 256*px a no ser que ensanchado, con un *hairline en su
izquierdo. *Flush Con la columna en *`card`; sus movimientos de jefa entre marcos (encima), y resolviendo un
marco es la reseña de trabajo  es, no esta columna es. **Dos *stacked regiones, ningún tabulador y no *splitter** — Clases, Anotaciones. Un tabulador
es una reclamación  que las cosas son alternativas , y estos son dos respuestas  aproximadamente un marco, leído superior a
fondo: *qué puede  dibujo*, *qué tiene I dibujado*. Ambos son encima pantalla inmediatamente. Las etiquetas del marco —
*qué es cierto del cuadro entero* — está dicho en la fase por una fila de chips y abrir del botón de etiqueta del
raíl (o *`t`) junto a él, o de aquella fila, porque  están puestos una vez por marco más que
 leído en cada prensa; la #panel todavía *renders les como región para un anfitrión aquello no tiene ningún raíl. En un marco de una fuente de secuencia, las pistas contesta una cuestión
sobre la secuencia más que el marco, *lo que sigue este objeto de enmarcar para enmarcar*; no es
 en la #panel tampoco, pero en un *popover abierto del raíl (abajo).

**La persona pone su ancho.** Su borde izquierdo es el *splitter el uso de #panel del detalle: lo arrastra, o
enfocarlo y pulsar las flechas; Introduce o una prensa doble pone 256*px atrás.  Va de 256*px a 640*px,
y menos en una ventana pequeña, así que el cuadro nunca es más estrecho que en el editor  mínimo *viewport.
El ancho está recordado en este navegador y regresos cuándo una ventana angostada ensancha otra vez. Un cuadro
cabido está cabido otra vez como los movimientos de #panel; uno aquello era *zoomed o *panned las estancias pusieron.

Estand de tostadas de la #panel en cualquier ancho  tiene, y por encima del muelle de marco.

**Una región con nada al espectáculo no es *rendered**, y su *divider va con él: ninguna clase
cualquier cosa puede ser dibujada con, o ninguna clase que declara una etiqueta. Un encabezando sobre una caja vacía es una
reclamación  que algo falta. Las anotaciones es la excepción  y siempre *renders — un marco
vacío es el estado normal  de un fresco un, y  dice tan en palabras.

**Clases (superiores).** Encabezamiento — la palabra *`Classes`, la cuenta de clase en *muted *meta, y un *`+`
abriendo el añadir-un-diálogo de clase; entonces un *`Filter classes…` entrada; entonces las filas describieron
encima. Su cota es **contenido -conducido y declarado en filas**: un piso de uno 28*px fila, una
fila por clase después de que aquello, un techo de 6 (168*px), después de qué la región es fija y el interior
de rollos de la lista él — ocho 32*px las filas dejaron un 700*px ventana aproximadamente tres objetos abajo. La cuenta  está computado de es el ***schema es listó clases** — el
*drawable unos — nunca el filtrados unos — una cota que siguió el filtro  *reflow la región abajo él
en cada *keystroke. El encabezamiento y el filtro no son filas y  no rollo fuera. Un
*keypoints la clase es un *drawable clase como cualquier otro y tiene su dígito; uno sin nombrado *keypoints
está armado todo igual, y la barra de la herramienta dice por qué no puede colocar (abajo).

**Etiquetas (del raíl o la fase).** En el editor  abren junto al botón de etiqueta del raíl (*`t`) — en un
escáner también — o bajo la fila de la fase de chips de etiqueta — como *popover que la evasión o una prensa exterior cierra; un anfitrión sin raíl *renders les como la región media de
la #panel. Ofrecido sólo cuándo el clavado *schema declara un *`classification_tag`
clase. Encabezamiento — la palabra *`Tags` y la cuenta asignada — entonces uno tacha de *meta prosa,
*`Tags apply to the whole image.`, el cual es la diferencia entera  entre esta región y el
dos alrededor lo. Entonces los chips: redondeado-lleno, *swatch, nombre, y cualquiera el *hotkey dígito o un
control; *tinted con un borde de acento cuándo asignado y perfiló *muted cuando no.
***Multi-Seleccionar y *unbounded**: una imagen lleva una etiqueta por etiqueta-clase capaz y como muchas
clases como el *schema declara, el cual es el *kernel  regla propia, así que los chips aplican
nada el *kernel contradiría. El angostando es las *#sello propias de la reseña por elección*
de imagen (ve *Revisar #sello de modelo*), el cual sólo *withholds; nunca saca una etiqueta. La región tiene su propio *capped *scroller, así que treinta clases
de etiqueta no pueden pulsar la región de objetos de la #panel. **Ningún filtro** — la regla de listas es
sobre filas, y estos son chips  en una nube de envoltorio, leído en una mirada; una tercera entrada de filtro
dentro de una #panel que ya tiene dos costaría más la atención que él salva. *Revisit
Si un real *schema llega con bastantes clases de etiqueta a *disprove lo.

**Anotaciones (más bajos).** Toma toda cota restante y rollos independientemente, y aguanta
**formas dibujadas sólo** — una etiqueta no tiene ninguna coordenada, *renders en tampoco capa de tela, y está
asignado en la región encima; contándolo aquí daría un *tagged-pero-*undrawn marco
*`1 object` y un botón de escondrijo que esconde nada. Superior a fondo: encabezamiento (la palabra
*`Annotations` y la cuenta, *`k of N` mientras un filtro angosta la lista — que esconde cada objeto es el raíl   espectáculo/de escondrijo-todo botón en
su pie, el cual escribe igual escondido pone las filas' ojos , tan  hay uno tal control
y nada para mantener en paso); el filtro — *siempre*
*rendered, porque un control que parece una vez una lista es mucho tiempo bastante es un control nadie
encuentra; entonces las filas — **filas tranquilas**, uno tranquilo 28*px línea cada cual, el detalle encima demanda.

| | Unos espectáculos de fila |
| --- | --- |
| En descansar | *`#N` *· un 8*px punto en el color de la clase *· la clase *· sus valores como **uno *muted línea** (truncado; el título de la fila dice todo de él) *· **un estado *glyph** |
| Cerca, foco de teclado en la fila | igual, con editar atributos, escondrijo y *`⋯` apagado en (150*ms) sobre el fin de la línea en una tierra que se apaga en del izquierdo — puesto sobre la línea, nunca puesto fuera en él, así que nada mueve |
| Seleccionado | un *tint (*`foreground` en 5%), las acciones mantuvieron, y una segunda #inicio de línea (≤200*ms, *interruptible) con los valores como chips tranquilos y cada cual perdiendo valor requerido como un chip perfilado con la exposición de — punto del aviso sólo |

El estado *glyph es el más urgente de: un valor requerido con ninguno (el punto de aviso), escondido,
la obra de un modelo (el @sparkle), una pista — y su *tooltip y el nombre accesible dice cada uno de
ellos, con un punto de esquina pequeño cuándo allí es más del *glyph espectáculos. Una persona  completo,
visible, *untracked la forma lleva ninguno: la ausencia es el caso humano . La línea de valores dice, en
orden declarado, un seleccionar es valor, un cierto booleano  nombre, un número es o el nombre de una serie entonces su
valor — el nombre de la forma primero dónde la clase acepta más de una geometría — y un booleano
aquello es falso, o ausente, dice nada. **El color es la clase   punto y nada más**: ninguna
clase-texto pintado, chips en un *muted superficie (*`muted-foreground` en 8%) en *muted tinta, el
color de aviso en el punto desaparecido sólo.

El *`⋯` — y un derecho-clic en la fila, el cual selecciona  —  abre la carta de la fila: *Edita
atributos*, **Clase ▸** (el mismo *`reassignChoices` filas la tela  derecho-clic y barra de objeto
sorteo, los dígitos incluidos, una clase rechazada inutilizada con su razón), *pista de Espectáculo* cuándo una pista
sigue el objeto, *detalles de Modelo* en la #sello de un modelo, *Escondrijo*, y *Eliminar* último. Un escribir el marco no permite es ausente de
él. Una pose no es una fila aquí: las listas de #panel él en su región de Poses propia (abajo), y los escondrijos
de ojo él de la tela como cualquier otro objeto. Un escáner  *cuboid
o 3D *polyline lee *`3D box` o *`3D polyline` y sus atributos ciertos en la línea de valores
(*`3D box · parked`), y, seleccionado, sus alcances y encabezando en una segunda línea (*`4.60 × 1.90 ×
1.55 m · yaw 0°`; un *polyline  cuenta de vértice);  selecciona de su fila, sus escondrijos de ojo él de
la vista de escáner, y su pista y su eliminar es en su carta. Escondido = las palabras de la fila en 45%. La fila entera es el seleccionar apuntar —
un botón invisible que lo llena — y los controles propios de la fila sientan encima lo tan *siblings, nunca
interior él. Seleccionando de una fila no toma foco de teclado: el foco de hojas de la prensa donde
 era, y si  era fuera de la tela  mueve a la tela, el cual lee sus acordes de su
raíz propia, así que Elimina y la otra ley de tonos en la selección. ↑/↓ Movimiento entre filas para un
teclado ya en la lista, e introducir en la fila seleccionada abre sus atributos. Las acciones
siempre asoman donde  hay ningún cercar. Cada fila, encabezando y punto en los inicios de #panel encima uno
*inset.

**Los atributos de un objeto abren en una forma junto a la #panel.** Una fila cuya clase declara
los atributos lleva un editar botón (*`Edit attributes of object N`) — encima cercar, encima foco de teclado
dentro de la fila y en la fila seleccionada, gusta escondrijo y *`⋯` — e introducir en la fila seleccionada y los atributos de *la
barra de tela* abren la misma forma.  Abre un diálogonomodal
ancló a aquella fila, al **dejado** de la #panel y sobre la fase: 344*px ancho, con un 6.5*rem
columna de #sello y un control por el atributo en la clase está declarado orden, y una jefa que nombra la
clase y el número, cuántos valora está necesitado, y un *`×`. Nunca cubre la #panel, y
nada en los movimientos de lista cuándo  abre.  Sigue la selección — que selecciona otro objeto
lo mueve a aquella fila (a uno cuya clase tiene nada para editar, o a ningún objeto, cierra él) — y
no es rechazado por una prensa en otro lugar, desde entonces escogiendo un valor y el dibujo son uno sesión
laborable. Evasión o el *`×` lo cierra. El foco sigue el *WAI-ARIA patrón para un diálogonomodal
: el editar foco de movimientos del botón al primer control, y cerrando del interior lo regresa al
 botón; una forma que sólo siguió la selección no toma el teclado. Evasión en un
campo con un borrador *reverts el campo primero.

Un seleccionar es un lleno-ancho *dropdown la lectura *Escoge*, o segmentos cuándo  ha como máximo tres opciones
que es cada cual como máximo ocho caracteres, así que cada opción lee entera; pulsando el segmento
escogido otra vez lo aclara, y un claro *`×` sienta junto a cualquier seleccionar, número o serie que tiene un
valor. Un booleano es un cambio que dice **Sí**, **Ningún** o **No puesto**: fuera escribe *`false` — el
*kernel lee *requerido* como presente de ser clave, así que un booleano alguien cambió fuera ha sido
contestado — y *No puesto* es sólo lo que un tono ausente dice. Un número es una entrada  que comete encima
empañar o Introducir y *reverts encima Evasión; uno aquello  no *parse está asomado nulo y nunca
escrito. Una serie es un *textarea aquello crece para asomar todo de él y comete la misma manera;
Introduce lo comete y nunca añade una línea. Un *emptied el campo aclara el atributo, y aclarando
saca el tono. Cada cambio es *`replaceAnnotationCommand` con los atributos nuevos — un
cambio, uno deshace paso, exactamente como un *reassignment — y el borrador de un campo está cometido incluso
cuándo una prensa en la tela mueve la forma antes del campo podría empañar. Leído-único *renders los mismos
 controles, inutilizados, con un refrán de línea por qué y no botones claros.

**La transcripción de una región de texto (#1713).** Cuándo la clase designa texto
([Texto *regions](../schemas.md#text-regions)), las ventajas de forma con la transcripción
designada, entonces un **cambio** ilegible, entonces los otros atributos como declaró; el orden
de lectura, cuándo designado, es la entrada de número normal. La transcripción es un campo de serie  donde
tres estados están dichos aparte por una línea debajo lo: *No leer todavía* (ningún clave), *Leído como vacío* (el
valor *`""`) y, para una región ilegible, *Ilegible: ninguna lectura necesitó*. Escribiendo y entonces
*emptying el campo escribe *`""`, una lectura vacía, mientras el claro *`×` saca el tono, el cual es
el  coloca un *emptied la serie no es un atributo aclarado. El cambio sienta sobre un **booleano**
*legibility atributo y es su *inverse: encima escribe *`false`, fuera escribe *`true` (**Legible*), y un
tono ausente lee *No juzgado*. Nunca escribe o aclara la transcripción. Una fila dice *`empty` o *`unreadable` en su línea de valores, y una región que es
*unread y no ilegible lleva unas *Necesidades una marca* de transcripción en su estado y *No leer
todavía* en la jefa de la forma, el cual es cómo una región propuesto por un modelo sin unas esperas de lectura para una
persona: corrigiendo  es el mismo campo , con el mismo deshacer paso. La marca es información  sólo,
como un valor requerido. El navegador introduce y corrige el atributo designado; no puede designar uno o sacar
un señalamiento, el cual un *schema la lima hace a través de RESTO, el CLI, *MCP o el *SDK.

**Requerido es información.** El punto en el estado de una fila y junto al nombre de un atributo (*Necesita un
valor* encima cerca — en la fila  nombra los atributos — y como su nombre accesible) dice un atributo requerido es vacío. Nada es
discapacitado o rechazado debido a él, y un valor requerido puede ser aclarado como cualquier otra — la
regla es el *kernel es (*`MissingRequiredAttribute`, encima salvar), y un cliente que lo aplicó sería
 una segunda ortografía de él.

**Vértices, bajo las filas de objeto, mientras exactamente uno *polyline está seleccionado.** Un vértice No tiene ninguna
selección de su propio y cada gesto de tela encima uno es ya tomado, así que esto es donde un
vértice es marcado *occluded. Encabezamiento — la palabra *`Vertices` y el *occluded cuenta, con
*`, N unlabeled` anexado sólo cuándo un vértice está grabado *`unlabeled`, o *`Not recorded` mientras
el camino no lleva ninguna visibilidad — entonces uno *toggle por vértice, numerado en orden de punto, en una
verjadecinco columnas de celdas iguales así que númerosdetres dígitos tachan arriba, dentro de un *scroller *capped sobre
 ocho filas. Un *toggle está pulsado (*`aria-pressed`) cuándo *occluded y se queda binario; un
*`unlabeled` el vértice es *unpressed como un visible uno pero lleva una cuestión-marcar *glyph, *muted
tinta, y *`(unlabeled)` en su nombre accesible, así que el dos nunca leído igual. Cada prensa es
una  *undoable edita, y el-pista de línea por encima de la verja dice tan.

El *toggles es **uno *`toolbar` con una parón de tabulador ambulante**: el tabulador introduce en el último *toggle utilizado
y las hojas en una pulsan aun así mucho tiempo el camino es; paso Izquierdo y Derecho un vértice, Arriba y abajo
 una fila, Casa y salto de Fin a los fines; Espacial o Introducir *toggles. Cercando o enfocando un
*toggle **redes que vértice en la tela y escribe su número junto a él** — la tienda
*`highlightedVertex`, junto a la selección y fuera de la historia — qué es qué "vértice 23"
está encontrado en un camino. Sólo el apuntado-en el vértice está numerado: cuarenta números sobre el cuadro
esconderían el camino  etiquetan. *Ctrl/⌘+*Z Y Mover+*Ctrl/⌘+*Z en un enfocado *toggle deshacer y
rehacer; ver la nota de teclado bajo la versión clavada.

**Correcciones de camino, bajo el *toggles mientras un camino está seleccionado y la página es *writable.** El
vértice a mano es el *toolbar  parón de tabulador, numerado tan *`3 / 6` entre botones anteriores y
próximos; Página Arriba y Página Abajo *skip diez vértices en un camino largo. Cada control es uno  *undoable
edita, y un control que no puede obrar estancias en sitio, *`aria-disabled`, con la razón en su
nombre.

| Efecto | de control |
| --- | --- |
| Añadir (Inserta) | Un vértice en el medio del segmento después del vértice a mano;  toma que la visibilidad del vértice |
| Elimina (Elimina) | Saca el vértice a mano y su visibilidad; rechazado en dos vértices |
| *Nudge (*Alt+flechas, Turno para diez) | Mueve el vértice un píxel de imagen, *clamped a la imagen; las coordenadas fraccionarias están mantenidas |
| Extiende fin / de inicio | Un vértice que continúa la dirección y la #periodo del último segmento, grabó *`visible` cuándo la visibilidad de récords del camino; rechazado cuándo el borde de imagen  *clamp él al Revés |
| de fin | Anda el camino de su otro fin, la visibilidad girada con sus puntos. Nunca hecho implícitamente; *`tusimple` residuos un camino cuyo *Y no asciende, y esto es la manera explícita de fijar  sus Cortes |
| de | Ruptura de la dirección en un vértice de interior a dos caminos de la misma clase, atributos y *provenance; ambos mantienen el vértice de corte, así que nada está perdido |
| Une | Fusiona un camino escogido a este uno en sus fines más cercanos. Rechazado a no ser que clase, *provenance, modelo y partido de atributos. Un vértice de coincidir está mantenido una vez; un camino que grabó ninguna visibilidad une tan *`unlabeled`, nunca como adivinar |
| Liso (Preestreno, Aplica, Anular) | Estira cada vértice de interior hacia sus vecinos' *midpoint. Fines, cuenta de vértice, orden y estancia de visibilidad; el preestreno está dibujado pero no en la historia hasta que Aplica |

Un camino nunca es cerrado y orden de vértice nunca es cambiado por cualquier de ellos. Corrigiendo el camino de
un modelo edita geometría sólo: su *provenance, modelo, confianza y estancia de clase, así que es todavía revisado
 como propuesta.

**Las mismas correcciones en la tela, bajo el seleccionar herramienta.** Una línea bajo el extender
los botones nombra los dos gestos de tela.

| Efecto | de gesto | Sin el gesto |
| --- | --- | --- |
| Arrastrar un vértice del camino seleccionado | Mueve que vértice sólo, *clamped a la imagen; su visibilidad se queda | *Nudge (*Alt+flechas) |
| Dobles-clic un segmento (un grifo doble en un *touchscreen) | Un vértice en el punto del segmento más cercano el clic, después del primer vértice del segmento;  toma que la visibilidad del vértice, y un camino que graba ninguno todavía graba ninguno. Rechazado en un vértice y más de 15 píxeles de pantalla de la línea | Añaden (Inserta), en el medio del segmento |
| *Alt+pasado de clic un fin, un camino seleccionó | Un vértice en el puntero, *clamped a la imagen, añadido al fin más cercano; grabó *`visible` cuándo la visibilidad de récords del camino | Extiende fin / de inicio |

Cada cual es uno  *undoable edita. *Alt+Clic en la línea propia del camino seleccionado, corto de un fin,
nada; encima uno de sus vértices  es un normal arrastra; sin el camino o varias formas
seleccionaron *Alt cambia nada. Un *touchscreen tiene no *Alt, así que la prórroga allí es los botones de
la #panel. Doble-el clic es el gesto sencillo  porque una prensa sola bajo el seleccionar la herramienta es
ya una selección o un arrastrar, y *Alt porque  es el  *modifier el seleccionar la herramienta no utilizó
: *Ctrl/⌘ y el turno cambia la selección. Un leído-la página única hace tampoco: una prensa allí sólo
selecciona.

En el leído-modo único el *toggles estancia, **inutilizado más que escondido** — *`aria-disabled`,
así que  mantienen la parón de tabulador, las flechas y el punto destacado de tela — y la pista va, porque
nada puede ser pulsado: qué está grabado es el valor quieto que lee allí.

**Las estancias desconocidas desconocidas hasta que alguien dice.** Un *polyline cargado sin *`visibility` lo aguanta
tan desconocido, y salvándolo *untouched envía no *`visibility` tono — tan nada está escrito que
nadie juzgó. El primer *toggle es un juicio del camino entero, y graba la lista entera:
el vértice pulsado *`occluded`, cada otro vértice *`visible`. El prensado de persona  está mirando
en el camino dibujado sobre la imagen, y dejando un vértice *unpressed está diciendo  está visto — el mismo
 leyendo un nuevamente dibujado *polyline coge. Aclarando una marca graba *`visible` también. El *annotator
por tanto nunca escribe *`unlabeled`; un estatal aquello llegado de en otro lugar (una importación, un agente)
está mantenido como  es hasta que alguien pulsa que vértice.
Un nuevamente dibujado *polyline récords cada vértice *`visible`. Edita mantener la lista alineada con los
puntos: un camino movido o el vértice lo mantiene, un vértice insertado toma el estado del vértice
antes de que lo — tan un vértice añadido dentro de un *occluded la carrera se queda *occluded — y un vértice eliminado
toma su estado propio con él.

**Precisión, bajo las filas de objeto mientras la selección aguanta una caja, un *rotated caja, un polígono o una
línea.** Un *`Precision` el encabezamiento nombra cuántas formas están seleccionadas. Qué aplica está leído de
*`selectionTransforms`; un control que no aplica a estas estancias de selección en sitio,
*`aria-disabled`, con la razón en su nombre y *tooltip. Cada editar es uno *undoable paso y
geometría de cambios sólo, así que la propuesta de un modelo mantiene su *provenance, modelo y confianza.

| El control | Asomado para | Efecto |
| --- | --- | --- |
| X, *Y, *W, *H | Uno boxea | Escrito en píxeles de imagen. Introduce o dejando el campo comete, la evasión pone el valor atrás. Un valor que no es un número, debajo 3 *px, o pasado el borde de imagen está rechazado, no *clamped, con la razón bajo el Centro |
| de campos X, Centro *Y, *W, *H, Ángulo | Un *rotated caja | Igual, el ángulo en grados. La caja está almacenada canónica — el ancho es el lado más largo , el ángulo de −90° a 90° — así que escribiendo una cota por encima de los intercambios de ancho el dos y gira el ángulo 90°. Sólo la mentira de mosto del centro en el Movimiento |
| de imagen (flechas) | Cualquier selección | Mueve cada forma seleccionada un píxel de imagen, diez con Turno, por la misma cantidad, cortado corto así que cada estancias en marco. En la tela las flechas  esto mientras tal selección existe, en vez de dar un paso marcos; la evasión deja la selección va y las flechas dan un paso otra vez. Una junta seleccionada mantiene las flechas. Rechazado mientras una etiqueta es seleccionó |
| *Rotate − / + con un 1°, 15° o 90° paso | Una selección con un *rotated la caja | Gira cada *rotated caja sobre su centro propio al múltiplo próximo del paso. Rechazado a no ser que cada forma seleccionada es un *rotated la caja |
| Alinea el / centro izquierdo / derecho / fondo / medio / superior | Dos o más las formas | Mueve cada forma encima uno axial así que sus líneas de alcance arriba en el borde o el medio de la selección; un *rotated cuentas de caja por sus esquinas. Rechazado, no *clamped, cuándo una forma dejaría el Espacio |
| de imagen horizontalmente / verticalmente | Tres o más las formas | Mantiene el dos *outermost formas y mueve el resto así que los vacíos entre vecinos son iguales. Rechazado mientras una etiqueta está seleccionada o cuándo las formas son ya equitativamente espaciados |
| Fusiona | Dos polígonos | Une dos polígonos de una clase que acción un corrido de bordes al primero; el segundo está sacado. *Overlapping Los polígonos están rechazados, y un par que sería disjunto o encerrar un agujero está rechazado con un puntero al pincel de máscara, el cual aguanta ambos |

**Un polígono seleccionó** añade su lista de vértice y herramientas abajo. La lista de vértice es el camino
*toolbar (flechas, Casa, Fin y tonos de Página movimiento; *Alt+flechas *nudge, Turno para diez; Inserta añade;
Elimina saca), con una prensa que elige el vértice a mano en vez de marcarlo *occluded; el
vértice a mano es *ringed en la tela. Anterior y luego envolver alrededor de la red. Elimina está rechazado
en tres vértices. *Cortado de vértice *n a…* listas sólo los vértices un corte puede lograr — no un
vecino, y no uno cuyo acorde deja el polígono o carreras a lo largo de su borde — y *la ruptura* hace
dos polígonos que acción el acorde, el nuevo uno copiando cada otro campo. *Chasquea arrastró los vértices
a otras formas* hace una tierra de vértice de polígono arrastrada en el vértice de otra forma, más su borde,
dentro del *grab tolerancia. *Simplifica* toma una tolerancia en píxeles (*slider o número) y declara
*`7 → 4 vertices`; *el preestreno* dibuja el resultado en la tela sin introducir la historia o
dejando el *autosave fuego, *Aplica* lo mantiene tan uno da un paso, *Anula* lo cae y deja la historia
como  era. Una tolerancia que sacaría nada, deja menos que tres vértices o hacer el
polígono se cruza está rechazado con aquella razón.

En el leído-modo único los valores se quedan legibles, los campos están leídos-únicos, y cada editar está
inutilizado con *Ver sólo*. Los marcos de paso de las flechas allí.

**Pistas (una columna junto al raíl), en un marco de una fuente de secuencia.** Un [*track](../annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks)
sigue uno objeta a través de las ocurrencias de marco de un vídeo, imagen-secuencia o punto-nube-fuente de secuencia. El botón de Pistas del
raíl (*`tool-tracks`, las pistas *glyph) abre y cierra una columnadecota llena entre el
raíl y el cuadro, aguantando la región, en un escáner como en un cuadro. **Nunca cubre el cuadro**: un
cuadro cabido está cabido otra vez en la sala dejó, y una vista alguien *zoomed o *panned mantiene su zum, tan
hace una forma que es dibujado. El resto de la página mantiene obrar junto a él, así que un objeto puede ser seleccionado,
dibujado o corregido con las pistas en vista. La pista de una fila de objeto
*glyph (cuándo la pista es lo que  sus espectáculos de estado) y la pista de Espectáculo de *su carta* lo abre demasiado, en aquella pista.
El botón del raíl lo cierra, y tan Huye interior pulsado él, el cual da la tela el teclado atrás;
la evasión en la tela se queda la tela  propio. Abierto con una prensa, la tela mantiene el
teclado; abierto del teclado, la columna toma el foco. Sólo uno de Etiquetas y Pistas es abierto a la vez
, y dando un paso a otro marco lo mantiene abierto. La columna es 360*px ancho y nunca rollos de lado.
Las estancias de #panel del lado junto a él de un 1128*px ventana; en un más estrecho uno el estand de pistas en el sitio de la #panel
de lado hasta que  están cerrados, abajo a 256*px anchos en el 768*px piso, y un control que necesidades la #panel
de lado (*`C`, *Editar atributos*) les cierra primero. La
lista tiene su propio *scroller, tan alto como las herramientas debajo  lo deja y nunca más corto que unas filas
de docena, menos una fuente está encabezando; los rollos de columna donde ambos  no cabidos, y una fila enfocada bajo los rollos de barra de acción pegajosos de la
reseña de propagación aclaran de él. El botón es allí cuándo el marco sienta en una
secuencia cuyas pistas estuvieron leídas, y también cuándo aquello lee fallado, así que el fallo ha a algún lugar para ser dicho. La
región lee las ocurrencias del marco en cada fuente (*`GET
/projects/{id}/assets/{id}/occurrences`) y *renders sólo cuándo  ha un poco; el marco de una carpeta y un
cargar en ninguna secuencia tiene ninguno. Un escáner de un punto-secuencia de nube tiene la misma región, igual
escribe y las mismas negativas como una imagen, con su *cuboids donde una imagen tiene sus formas. Los bytes idénticos importaron a dos
Las secuencias son una ventaja  en ambos, y cada fuente mantiene sus pistas propias, así que la región lee y
lista las pistas de cada fuente el marco sienta en; con más de uno, las pistas de cada fuente sientan
bajo su nombre (cada leído de *`GET /sources/{id}`, sólo cuándo  hay más de un), y el nombre de una
pista, una placa y un escribir es el resultado nombra la fuente también (*`car 7 in drive-b`). Fuentes del mismo
 nombre también dice cuándo cada cual estuvo importado (*`drive.mp4 (imported Dec 1, 2026, 9:30 AM)`), con su
sitio entre aquellos del mismo minuto (*`…, no. 2`). Las estancias de encabezar en ver mientras su rollo de filas. Un nombre no
lee todavía encabeza sus pistas *`Reading the name…`, uno aquello no puede ser leído *`Name not read` con el
fallo dicho bajo la región, y un resultado entonces nombra ninguna fuente más que un estand-en. Un leído
aquello falla dice tan en el sitio de la región, con *Probar otra vez*, cuándo nada más puede ser asomado; una
fuente cuyas pistas no pueden ser leídas dice tan bajo su propio encabezando, junto a las fuentes que
contestó; un más tarde releído aquello falla dice tan bajo las pistas él todavía espectáculos. Encabezamiento — la palabra *`Tracks`, la cuenta a través de cada
fuente, y un *`+` que inicios una pista del objeto seleccionado; entonces uno rema por pista de la
fuente en orden de creación: *swatch, el nombre de la pista (su clase y su
importado *id, más *`#n` en la creación ordena — una pista no tiene ningún nombre de su propio), *`here` cuándo  observa
este marco, y cuántos marcos  observa. Pulsando una fila sigue que pista: una regla de acento izquierda
y un *tint, como fila de clase, porque ambos son una elección  de qué para obrar con más que una cosa en
el cuadro. Siguiente está aguantado por encima del marco, así que  sobrevive mover entre marcos, y la fila
seguida está traída a vista.

La pista seguida abre debajo la lista: su estando en este lote en una línea
(*`3 of 4 settled in this batch · 2 outside it`, de *`GET /tracks/{id}/status`, derivado en cada
leído), *`‹` y *`›` cualquier lado de donde  es en este marco (*`On this frame at source 12`), entonces el escribe.
**Un marco tiene dos números, y la #panel dice ambos.** El editor cuenta los marcos de un trabajo de 1
(*`Frame 2 of 40`); una fuente numera sus #puesto, y un clip necesita no empezar en 0. *Wherever La
#panel nombra un marco — una fila de propuesta, una semilla, un *keyframe chip, un *timeline celda, un escribir es resultado, una
reparación, un *repropagation  *keyframes, un rechazado deshace —  dice ambos, en uno forma (*`Frame 2 · source 41`, *`frameName` en *`trackTimelineModel.ts`),
y *`Source frame 41` para un marco el trabajo no aguanta. Una gama o una lista de marcos — los campos de marco, una carrera es giró, un preestreno de aceptación, los marcos una
corrección invalidó, lo que un deshacer saca — es en #puesto de fuente y dice así que (*`source frames 41–48`), exceptúa
que una lista de una nombra su marco tanto maneras.

**Un paso abre la ventaja de observación anterior o próxima de la pista, a través del mismo salvar-primera
ruta como el *stepper**, y sólo una ventaja este trabajo lleva: observaciones en ventajas otro trabajo aguanta — el
resto de una secuencia un lote de corrección no tomó — está pasado encima, y el marco  aterriza encima dice
*`Passed over 2 frames outside this job.` Donde nada en las mentiras de trabajo que manera las estancias de flecha,
inutilizados con su razón (*`No later frame on this track`, o *`Every later frame of this track is
outside this job (3)`). Los vacíos necesitan nada: unos fines de pista donde su fin de observaciones y reaparece en
el próximo un. Un marco cuyos bytes repiten en dos #puesto es una ventaja  en dos ocurrencias, así que la
#puesto último dado un paso a es qué dice el dos aparte. En un escáner un paso, o una prensa de un *cuboid
placa de pista, también selecciona el *cuboid la pista sigue allí, una vez, en el punto destacado
seleccionado propio de la fase, así que dando un paso te mantienes encima el mismo objeto. Una selección hecha en aquel escáner primero está mantenido,
y logrando un escáner por navegación sencilla selecciona nada; en una imagen la selección queda sólo.

**Dos escribe, tanto un trabajo es, tanto el *kernel es para juzgar.** *Añade el objeto seleccionado* observa el
seleccionó objeto dibujado en este marco, y *Sacar de la pista* toma la observación de la pista aquí fuera
— las estancias de objeto, como el *kernel lo mantiene. El *`+` inicios una pista de la clase del objeto
observando el objeto, en uno escribe: una negativa no deja ninguna pista detrás, y dice por qué.
Añadiendo y empezando salva primero, así que un objeto dibujado un momento hace está almacenado antes de una pista lo nombra,
y un rechazado salvar parones allí con su aviso propio; sacando nombres sólo la ocurrencia y necesita ningún
salvar. Qué un escribir vino a está aguantado por encima del marco, así que uno aquellas tierras después de un paso es todavía dijo. Dónde este marco es varias #puesto  de su fuente, un escribir
pide qué (*`At frame 1 · source 4`); empezando una pista en un marco en varias fuentes pide qué #puesto del cual
 fuente (*`At frame 1 · source 0 in drive-b`), y añadiendo nombres una #puesto de la
fuente propia de la pista seguida sólo, desde una pista nunca abarca dos. Sacando es *gated en el marco que declara *`annotate`; añadiendo y empezando
en su declarando *`observe`, el cual un marco de un modelo es etiqueta nadie ha juzgado todavía  no. Cada cual
es *otherwise *withheld con su razón: *`Viewing only`, el marco  propio *`withheld_actions` código como
prosa del vocabulario (*`ASSET_NOT_JUDGED`: confirma o editar las #sello del modelo primero),
*`Select one drawn object to add it`, *`That object is already on car 7`, *`The track already follows
an object on this frame`. Un objeto de otra clase está listado-y-rechazado, como el *reassignment
la carta rechaza una geometría: *`This track follows “car”`. Una forma de otro amable que el la
pista lee tan *`geometry_kind` (un *rotated la caja que cuenta como cajas) está rechazado la misma manera, con el
*kernel  propio *`TRACK_GEOMETRY_MISMATCH` *wording. En un escáner una pista sigue *cuboids sólo, así que un
seleccionado *polyline es *withheld de ambos escribe con *`A track follows a scan's cuboids only — a
polyline cannot be on one.`, y una pista escribe el *kernel residuos *`INVALID_ANNOTATION` está dicho como
aquella regla, para una imagen o un escáner. Qué sólo el *kernel puede saber — una ventaja
otro trabajo lleva, un *declaration ido *stale — es su negativa, *rendered bajo la región como prosa;
qué aterrizado está dicho allí también (*`Added at frame 1 · source 4`). Por qué el *`+` es *withheld es también dicho
en palabras bajo la jefa de Pistas (*`New track: Select an object to start a track from it`) y es el
La descripción del botón, así que  está encontrado sin cercar; una pista escribe en el vuelo no es dicho allí, así que
la línea  no *flicker. Cambiando la clase de una pista y eliminando una pista
no es ofrecida en el editor; partiendo y fusionando es, abajo.

**La secuencia  *timeline** sienta bajo las pistas: una celda por ocurrencia de la fuente (*`GET
/sources/{id}/occurrences`), nunca por ventaja, así que un marco cuyos bytes repiten es dos celdas. Las observaciones de la
pista seguida llenan la celda, un marco no encima  es un *muted celda, y un marco otros
controles de trabajo es un *dashed esbozo que no puede ser abierto (*`Another job holds this frame`). Una #tira delgada
por encima de cada celda lleva el progreso del marco en el punto de progreso  *tints, sin su forma, y un
marco que no declara *`annotate` dice por qué en su nombre. La celda de la ocurrencia encima la pantalla es *ringed. Una fila de
las marcas bajo las celdas dice, por un *lucide icono y en el nombre de la celda, nunca por pintar sólo: un
**revisado *keyframe** (*`Diamond`: un marco que lleva #sello en un progreso una persona juzgó —
*`annotated`, *`review_pending` o *`accepted`, el *kernel  *keyframe regla; ningún concepto nuevo), y, una vez una
propagación contestó, la propuesta de cada ocurrencia como **pendiente** (*`CircleDashed`), **aceptado**
(*`Check`), ***stale** (*`TriangleAlert`) o **rehusado** (*`X`), y un **vacío** (*`Minus`) dónde la carrera
logró un marco y propuso nada; la leyenda nombra cada marca asomada. Una celda comparte el ancho de la fila
en ningún menos de 20*px y lleva un 16*px marca; una secuencia larga envuelve a más filas, interior
de rollos él pasado aproximadamente cinco de ellos con el marco encima pantalla en vista, y nunca rollos de lado. Las
dos ocurrencias de un marco repetido llevan sus marcas propias. La #tira es una parón de tabulador : los tonos de flecha, Casa y movimiento de Fin
entre celdas, y una prensa, o Introducir, abre que ocurrencia a través del mismo salvar-primera ruta como
paso. Junto a él, *`‹ gap ›` pasos a marco anterior o próximo de la pista seguida  pierde (sólo
entre su primera y última observación, pasando sobre marcos fuera del trabajo), y el arriba y abajo
los galones siguen la pista anterior o próxima. Los tonos son *`b` / *`f` a lo largo de la pista seguida, *`shift+b` / *`shift+f` a
sus vacíos, y *`m` / *`shift+m` a la pista próxima o anterior, listado en la capa de atajo mientras el
marco sienta en una secuencia; cada cual contesta nada donde  hay en ninguna parte para ir. Un marcador está dicho sólo
dónde el cable lo lleva: una observación almacenada tiene ninguno, una caja propuesta tiene su detector es, nombrado en
la celda como marcador de modelo de 1 y no una probabilidad. Una celda de quién propagó propuestas todo marcador abajo
Para su carrera lleva un *`ChevronsDown` junto a su marca y *marcador abajo para este corrido* en su nombre, con su entrada
de leyenda propia; un *previewed los marcos de la pista nunca son marcado abajo.

Un botón de ayuda (*`CircleHelp`, *Lo que las marcas malas*) acaba la fila de leyenda y abre un *popover aquello
explica cada signo una celda puede dibujar, cada cual junto al mismo icono o *swatch y las palabras los usos
de leyenda; el nombre de una celda dice las mismas palabras, nombrando el progreso del marco, el marcador de la propuesta o la
razón de cerradura donde la leyenda tiene una palabra general.  Lista la #tira de progreso con uno *swatch por
*tint (*acción* anotada *y* aceptada un, y la #tira cae la forma del punto de progreso); en la
celda, *en la pista*, *no en la pista*, *fuera de este trabajo*, *en la pista, fuera de este trabajo*,
**dimmed* (no *writable aquí; el nombre de la celda dice por qué), *este marco* (*ringed), *enmarca perder* (un
*hairline antes de una celda donde la fuente no aguanta ningún marco en entre) y *correr parado: el marco ya
tiene obra* (una muesca de aviso); el *previewed propuesta  *dashed barra; cada marca; *marcador abajo para esta
carrera*; y la *línea de* gama de la carrera bajo las celdas, el cual es la forma de seguir   gama, dibujado una vez la
forma aguanta un válido un, antes de cualquier corrido también. Bajo la lista  dice las reglas de marcador: un marcador de
modelo crudo de 0 a 1, nunca un porcentaje o una probabilidad; abajo es relativo a su carrera, necesita al menos cuatro
propuestas cuyos marcadores son al menos 0.05 aparte, y nunca parte un lazo en el corte-fuera (0.1, 0.1,
0.5 y 0.9 marca nada); bajo y *stale es signos separados. Introduce o Espacial lo abre, movimientos de foco
a él, y la evasión cierra sólo el *popover — las pistas alrededor  se queda abierto — y foco
de regresos al botón.

**Corrigiendo la pista seguida de este marco**: *Partido aquí* corta él en esta ocurrencia (*`POST
/jobs/{id}/tracks/{id}/split`), *Fusiona…* toma otra pista de la misma fuente a él (*`…/merge`),
y *la reinicialización de ahí* toma sus observaciones en este marco y después de que de la pista en una pide
(*`…/unobserve`), dejando los objetos; un marco que no declara *`annotate`, u otros controles de trabajo, estancias
y está nombrado. Cada cual pide primero, *inline, y dice que el cambio está almacenado inmediatamente y fuera del
deshacer historia. *La pista otra vez de ahí* llena la gama de la carrera de seguir de este marco, y es *withheld
mientras una carrera sigue funcionando. Una negativa es
el *kernel es, en el vocabulario (*`TRACK_SPLIT_EMPTY`, *`TRACK_CLASS_MISMATCH`, …); una reinicialización
rechazada dice que nada estuvo sacado.

**Siguiendo con un detector** (*Pista con un detector*) carreras [detección y
*association](../inference.md#tracking-through-a-sequence) sobre una gama de la secuencia: un primera y última
 marco (llenado del marco encima pantalla con *De este marco* / *A este marco*, como máximo 300
ocurrencias, y coloca los controles de fuente), un detector cuyo *`detect` respuestas de oferta en cajas, cómo
está pedido cuándo él contesta ambas palabras y su lista de clase propia, y los encuadres de enlace con el
*kernel  *bounds. *Propagar una máscara* está asomada y *withheld: *`Prompted temporal mask propagation is not
supported`. El progreso de la carrera, un anular pedido, un anulado o falló corrido y una negativa está dicha en
palabras; nada está escrito hasta un Aceptar. Qué  propuso está listado con el modelo, revisión,
*runtime, puntual, *`greedy_iou_v1` y los parámetros, cada pista con su giró y confianza mala; los
preestrenos de ojo un en el *timeline como *dashed fila bajo las celdas, aparte de cualquier cosa almacenó; un corrido
que parado en un marco ya llevando la obra marca que celda y dice por qué. Rehusando o *discarding
envía nada; *Acepta seleccionado* salva primero, entonces envía el escogido sigue sin cambios con su origen,
todo o ninguno, y relee cada marco  puede tocar; mientras  es en vuelo la selección y el
rehusa está aguantado. Un cambio de trabajo, clavó *schema, la revisión del detector o la gama, o un
*`PROPOSAL_STALE` / *`PROPOSAL_MISMATCH` negativa, cae las propuestas con la razón; nada está pedido
otra vez en su propio. Un corrido todavía obrando nunca es cayó — su respuesta está juzgada una vez él tiene uno — y
otra secuencia encima la pantalla sólo esconde la reseña hasta la secuencia de la carrera está de vuelta. La carrera y la
reseña están aguantadas por encima del marco, así que dando un paso les mantiene.

**Propagando de *keyframes** (*Propaga de *keyframes*) lleva uno objeta de su revisó
*keyframes a través de una gama de la secuencia con un modelo es [secuencia
*session](../annotations.md#propagating-from-keyframes), sobre el [RESTO
*routes](../surfaces.md#sequence-auto-labeling-over-rest). Las semillas están ofrecidas de las observaciones de la pista
seguida y el objeto seleccionado en este marco una vez  está salvado; uno en un marco nadie
juzgó aquí, en el marco de otro trabajo, o aquello no es una caja o una máscara es listó inutilizado con por qué. Las
semillas están listadas por #puesto, así que escogiendo un o seleccionando un objeto nunca mueve una fila.
La forma abre llenada en. El *keyframe es el marco abierto es cuándo él puede sembrar una carrera (el objeto seleccionado es
primero), más el único uno aquello puede; con varios para escoger de, ninguno es *ticked. La dirección —
**Backward*, *Ambas maneras*, *inicios* — de Delantero en *Adelante*, o en **Backward* donde ningún marco sigue el
*keyframe. Las carreras de gama hasta el objeto  próximo listó *keyframe, el cual  deja fuera, o según lo que uno
corre portadas. Estos *defaults es la #panel es: una petición todavía nombra cada cual uno. Un *keyframe *ticked o
*unticked, una dirección o una gama ponen a mano nunca es reemplazado, y una gama nadie editó sigue el
*keyframes y la dirección. La gama es un primera y última marco (*Cabido al *keyframes* llena como máximo 300 ocurrencias en el lado
los nombres de dirección, o *De este marco* / *A este marco*), y la #panel cuenta los marcos las
semillas logran — unas parones de paseo antes de otro *keyframe o el cuadro propio de una semilla — aquellos el servidor
*skip, y, desde cada *keyframe respuestas para él, cuántos propuestas como máximo cuándo un marco entre
dos *keyframes coge uno de cada. El *keyframes y el modelo comparte la primera fila de la #panel, y la
dirección, la gama y *Propagar* su segundo, así que las estancias lanzadoras en lograr en pantalla a escasa. Un objeto seleccionado escogido se queda escogido después de dar un paso a otro
marco; una pista escogida *keyframe aquello es ya no ofreció las estancias listadas y bloquea el lanzador hasta que
 es *unchecked. *Propaga* es *withheld, con la primera cosa para fijar, para ningún *keyframe, *keyframes de dos
clases, una gama que no aguanta cada *keyframe, carreras de la secuencia o abarca más de
 300 marcos, una gama en qué las semillas logra nada, y uno en qué ningún marco logró toma un
Propuesta, contando aquellos marcos por qué bloquea cada cual: *unreviewed #sello de modelo, en reseña, aceptado,
*skipped o fuera de este trabajo. Dónde el trabajo cuenta más marcos que la página cargada, un marco que pierde
de la lista no es juzgada: las estancias lanzadoras abiertas, la gama dice que cuánto el servidor es para comprobar, y
el *default gama parones quietas antes de un *keyframe encima uno. Qué es mal está dicho cortésmente bajo la gama apenas un *keyframe es
*ticked, la gama estuvo editada o una lancha pulsó. La propagación no escribe el marco encima pantalla, así que  es
*gated en el trabajo, no el marco:  es *withheld mientras el trabajo no declara *`pre_label` — el
trabajo  *declaration para un *unattended el modelo corrido a él, un lote abierto y un trabajo inacabado, como ninguna
acción declara propagación él — y los jueces de servidor otra vez si cada marco toma una propuesta.
*Propaga* salva primero, así que una semilla dibujada o editado en este marco está leído como almacenó. La lista de modelo pone el SAM 2.1
puntos de asistencia primero; ninguna capacidad de modelo declara una sesión de secuencia, así que otras estancias de modelo ofrecieron
con una nota y su carrera falla tan *`SEQUENCE_SESSION_UNSUPPORTED`, dicho en palabras. El construido-en
estand-en en revisión *`sequence` carreras, así que no lleva ninguna nota. El progreso de la carrera
es una barra y *`done` de *`total` marcos; *Anular la carrera* pide el *queue para  pararlo, y una carrera
anulada mantiene las propuestas de los marcos  contestó para reseña y dice cuántos nunca fue pidió.
Un corrido aquello propuso nada dice tan y las ofertas sólo *Rechazan*, con nada para aceptar o rehusar.
La reseña cuenta *`N proposals on M frames` — donde los dos difieren  dice que un marco entre dos
*keyframes coge una propuesta de cada — y sus cuentas de estado son de propuestas.  Lista cada propuesta con su marco, su *keyframe, su marcador y el *kernel  estado
(*`POST .../sequence-proposals/review`, releído después de cada escribir al trabajo); un rechazo está enviado
sólo con la reseña, nunca almacenado, y puede ser tomado atrás; la lista asoma un rechazo o su deshacer inmediatamente
, mientras sólo el *kernel está aceptado y *stale estand encima lo. Un *stale la fila de la propuesta dice cada
causa los nombres de reseña en *`reasons`, cada cual en las palabras de una someten (*`STALE_REASON_WORDS` en
*`propagationModel.ts`): un *keyframe editado, eliminado o ya no juzgado, otro *schema versión, el modelo de la
conexión, la gama, el cuadro o el progreso del marco, una #sello confirmó desde entonces, o uno
Ya propagado al marco; una causa esta complexión no sabe lee *algo la carrera confió
encima cambiada*, y una reseña que nombra ninguno cae atrás a la lectura propia del cliente.

**Después de una corrección** — un *keyframe editado, eliminado o añadido, o cualquier cosa más que propuestas de marcas
*stale — la reseña encabeza su lista con **N sugerencias marcos — de fuente invalidada …* (un solos uno por nombre, *marco 2 *· fuente 41*) y las causas
distintas. **Repropagate Afectó los marcos* es el  manera a *recompute, y nunca carreras en su propios:
 salva primero, entonces envía el origen y las propuestas de la carrera sin cambios con la carrera  propio *keyframes — por
la #sello cada cual nombró, el cual el servidor lee tan  es ahora — más cualquier *keyframe comprobado en la forma
que es una observación de la pista propia de la carrera (la pista seguida, cuándo  aguanta uno de la carrera
*keyframes), a *`POST .../sequence-proposals/refresh`, el cual escribe nada. *Unchecking Un *keyframe en
la forma nunca cae uno de la carrera es, y un *keyframe de otro objeto de la misma clase nunca es
envió; la nota del grupo nombra qué está enviado (*De la carrera  *keyframe encima marco 2 *· fuente 41 y
*keyframe encima marco 5 *· fuente 44 añadido de su pista como  son ahora, más cualquier #sello aceptada de
él que  editaste desde entonces*). El servidor
añade cada cual tal #sello editada como *keyframe del mismo objeto, así que el *refreshed carrera  propio *keyframes
incluirlo.  Es *withheld, con la razón, en el mismo trabajo *declaration como
*Propaga*, mientras una carrera o una aceptación es en progreso, mientras un aceptar está siendo deshecho o rehecho,
y mientras otro *repropagation obras; cuándo un *stale la causa es otro *schema versión o el modelo de
la carrera, el cual un *repropagation no puede contestar,  es *withheld y dice para proponer otra vez. Mientras  obra el grupo dice
qué lejos lo cogido y las ofertas *Anulan *repropagation* (el *queue es anular), el cual toma el foco, y
*Aceptar seleccionado* es *withheld. Cuándo  tiene éxito sus propuestas reemplazan la lista: la selección, los
rechazos y el último *bulk el rechazo sigue cada cual propuesta llevada a su nuevo *id, y un *superseded
o reestrenar la propuesta les deja y el cuadro; el resultado dice que qué marcos de fuente estuvieron reestrenados, cuántos las sugerencias son
nuevas, mantenidos o reemplazados, y los movimientos de foco a él. Aceptó #sello y cada marco no afectó
es *untouched. Una carrera anulada, un fallado uno, uno algo confió encima cambiado debajo mientras  corrió
(*`PROPOSAL_STALE`, el cual los informes de carrera para un *keyframe, el *schema alfiler y el modelo igualmente, así que las
palabras no adivinan qué), o uno aquello no puede ser leído mantiene la lista asomada y dice tan. *Discarding
La carrera, o lanzamiento otro, olvida un *repropagation quieto laborable, y uno cuya respuesta llega
para un corrido ya no asomado dice tan y reemplaza nada.

**Listas de** trabajos de la propagación, bajo la reseña, la secuencia  *`annotation.sequence_proposal` y
*`annotation.sequence_refresh` trabajos de fondo (*`GET /background-jobs`) — aquellos esta página empezada para
la fuente, y resolvió unos cuya respuesta nombra este trabajo y la fuente — más nueva primero, cada cual con su
estado (**queued*, *corriendo* con los marcos contestaron, *hechos*, *fallados*, *anulados*) y un *Anular* para
uno quieto *queued o corriendo; anulando un movimientos el foco a su fila.  Está leído una vez mientras la
forma es abierta o la página ha empezado un estado en cartelera la fuente, y encuestó sólo mientras un corrido esta página
empezada para la fuente es *queued o corriendo — otra persona es o la carrera de otra secuencia nunca
lo mantiene encuestando. Cada respuesta está cortada a las carreras de secuencia y sus resultados, los cuales llevan cada
propuesta, no es mantenido.  Es ausente cuándo  hay ninguno; una lista que no puede ser leído dice tan.

**Una propuesta está dibujada en su marco mientras  está pesado.** Un *ticked propuesta pendiente en el marco encima
pantalla, y la fila señalada en o enfocado, está dibujado sobre el cuadro en el *dashed
esbozo cada forma no almacenada aún así desgastes, en el color de clase sobre una luz llena, el apuntado-en uno
*haloed, así que ninguno está tomado para una #sello almacenada; nunca almacenado y nunca pulsó.
Sólo una caja o una máscara está dibujada, y sólo el marco encima la pantalla es. Una propuesta deja el cuadro cuándo
 es *unticked, aceptado, rehusado o *discarded; la fila bajo el
puntero está dibujada sobre el enfocado uno, el cual está dibujado otra vez una vez las hojas de puntero; ambos están dejados ir
cuándo el *popover cierra, así que el *ticked unos se quedan para ser juzgados con el *popover cerrados. El
enlace de marco de una fila mantiene ambos: el marco  abre dibuja el *ticked las propuestas y la fila siguieron allí, el cual toma
el foco atrás en la lista, así que  está dejado va como cualquier fila enfocada es. Con el
*popover cerrado el dibujo proviene qué era último leído: un salvar relee ningún estado y una carrera no es
encuestados hasta el *popover abre otra vez.

**El marcador de una propuesta no es una probabilidad.** El cable lleva uno *`confidence` por propuesta, un marcador
de modelo crudo en [0, 1] que nada declara calibrado, así que la fila dice *Marcador 0.87* junto a metro
a escaso cuya #periodo es la marcadora  — nunca un porcentaje — y su nombre, su *tooltip y la fila
*checkbox  la descripción dice *marcador de Modelo 0.87 de 1 — un marcador de modelo crudo, no una probabilidad; no es calibrado
.* El *timeline la celda dice igual en corto. **Abajo para esta carrera** (*`ChevronsDown`, en
palabras) marca las propuestas en el barrio más bajo de los marcadores propios de la carrera;  es relativo a aquella carrera
y es ningún umbral. Un corrido de menos que cuatro propuestas, o uno cuya mentira de marcadores dentro 0.05 de cada
otro, marca ninguno, y ligó los marcadores están tratados igualmente: un lazo que  *overfill el barrio no es
marcado. Bajo y *stale es señales separadas con su icono propio y palabras, así que un *stale la propuesta con
una marcadora baja asoma ambos. El *wording las vidas en una colocan (*`scoreWords`, *`LOW_FOR_RUN_NOTE` en
*`trackTimelineModel.ts`; la regla es *`lowForRun` en *`propagationModel.ts`).

**Dónde estos provinieron** es una revelación en la copa de la reseña — un botón, abierto y cerrado
con Introducir o Espacial — nombrando el modelo *id, su revisión, la remisión de modelo, el *runtime (o *no
grabado*), el algoritmo, la dirección, la gama de marco y el *keyframes. Cada fila mantiene su
*keyframe y si un más cercano *keyframe también contestado (su fila) junto al marco, en el *checkbox
descripción también. El cable lleva no amable de marcador, ninguna calibración, ninguna oclusión y ninguna
asociación-señal de incertidumbre para una propuesta, así que la reseña asoma ninguno de estos; sólo el marcador,
la fila, el *keyframe y el origen de la carrera está asomado.

**Revisando al por mayor** escoge propuestas un a la vez por su *checkboxes, o muchos inmediatamente:
*Todo pendiente* toma cada propuesta pendiente, uno por cuadro — el más cercano *keyframe es donde un cuadro
tiene dos; **Invert selección* (su *tooltip: él intercambios qué propuestas pendientes están seleccionadas y rehusa
nada; *withheld con la razón dicha bajo la fila cuándo nada es pendiente) obra cuadro por cuadro — un cuadro que aguanta una propuesta pendiente seleccionada queda
con ninguno, y cada otro cuadro toma su más cercano-*keyframe propuesta pendiente — así que nunca escoge
dos encima un cuadro; *Claro* *empties la selección; *marcos de Fuente de … a …* con *Añadir estos marcos* añade
que las propuestas pendientes de la gama, y la gama *empties una vez unas tierras de aceptación; y, cuándo una carrera tiene más de uno *keyframe, *Añade de *keyframe* añade
las propuestas pendientes un *keyframe contestados, cada botón que les cuenta. Añadiendo mantiene una propuesta por
cuadro: un cuadro ya aguantando una propuesta pendiente seleccionada lo mantiene, mientras una propuesta seleccionada
aquello desde entonces ha ido *stale o sido aceptado aguanta ningún cuadro. Sólo una propuesta pendiente  *checkbox puede ser
*ticked; una propuesta seleccionada cuyo estado la reseña más tarde lee tan aceptada o *stale estancias en la
selección, *unticked, así que el preestreno puede decir que qué acaecía de él, y nunca es envió. Uno corrido lleva un
objeto, así que seleccionando por el objeto está seleccionando la carrera entera; la reseña no ofrece ninguna agrupación a través de carreras.

*Si  aceptas* preestrenos la aceptación; su primera línea, resumen a escaso — qué  almacena, en qué
marcos, todo o ninguno — es la parte única anunciada como  cambia. Qué cada restos de línea encima: los estados — qué está enviado, qué es ya aceptado y no
enviado otra vez, qué lee *stale y no es enviado — es la respuesta de reseña del servidor; hasta aquella respuesta está
leída para la petición actual (una respuesta más temprana asomada mientras el próximo está pedido no cuenta), el
preestreno dice los estados no son leer todavía y el servidor juzga cada propuesta otra vez. Cuál del
enviado enmarca ya #sello de control proviene el listado de ventaja del trabajo (su cuenta de #sello), y cada
propuesta está añadida junto a ellos; nada almacenó está cambiado. Dos propuestas encima un cuadro está computado por
el cliente del-por-el cuadro gobierna el servidor lo — aplica les rechazaría tan
*`PROPOSAL_MISMATCH` — así que *Acepta seleccionado* es *withheld con aquella razón más que enviado, y el
preestreno entonces lee *Acepta es *withheld:* y la razón, con un icono de aviso, y dice nada de
qué almacenando haría. Sólo una fila pendiente lleva un rehusar botón; un aceptado o *stale la fila tiene ninguno.
*Rehusa seleccionado* rehusa cada propuesta pendiente seleccionada inmediatamente y *Deshacer rehusar* toma exactamente
que rechazo atrás, haciendo aquellas propuestas pendientes y seleccionándoles otra vez uno por cuadro. Ambos
están dichos encima pantalla y anunciados en mensaje educado a escaso que dice la verdad de él — cuántos estuvieron seleccionados otra vez,
y cuántos quedaron pendientes porque su cuadro ya tuvo una propuesta escogida — y la acción
próxima aclara que mensaje y el resultado de la última aceptación. *Deshace rehusa* está asomado sólo mientras
 hay un rechazo para deshacer; pulsando  mueve foco para *Rehusar seleccionado*. *Estancias* claras en sitio,
*withheld con una razón, cuándo nada está seleccionado. Un *withheld el control aquí — *Acepta seleccionado* incluido — está dibujado
*dimmed, con el cursornodejado y ningún cercar tierra o prensa, todavía se queda *focusable con su razón
como su *tooltip. *Acepta seleccionado*, *Rehusa seleccionado* y **Discard todos* sientan en una barra que estancias en el fondo del
   *popover mientras los rollos de lista. Un rechazo — una fila es o la
selección es — es el *reviewer es:  se mantiene a base de esta pantalla, viaja sólo con la petición de reseña
(*`rejected`), nunca es almacenado, y está olvidado cuándo la carrera es *discarded u otro está lanzado.

*Acepta seleccionado* salva primero, entonces envía sólo las propuestas pendientes seleccionadas, sin cambios con su
origen (*`POST .../sequence-proposals/accept`); el servidor les almacena todo o ninguno. Una aceptación
parcial deja cada propuesta no envió tan  era: *unselected las propuestas se quedan pendientes y
*unselected, y estancia de rechazos rehusó. De la prensa hasta la petición resuelve, o hasta la
página es salva está rechazado, *Acepta seleccionado* es *withheld como *Aceptando…*, y *Propagar*, *Rehusa
seleccionado*, **Discard todo* y el *checkboxes está aguantado también, así que una segunda prensa no es posible. Cuándo el
salvar llegadas, la aceptación está enviada sólo si la misma carrera es todavía asomada y cada propuesta escogida
es todavía seleccionada y no rehusado; *otherwise nada está enviado y la #panel dice tan. La aceptación es
idempotente en el servidor: una propuesta ya almacenada está contado, no escrito otra vez, y la respuesta dice
tan — *Nada nuevo estuvo almacenado — todo *N era ya aceptado* — mientras una selección que es todo aceptó
*withholds *Acepta* tan nada para hacer. Una aceptación rechazada almacena nada y dice por qué en palabras
(*`PROPOSAL_STALE`: un *keyframe, el *schema o el modelo cambió; *`STALE_WRITE`: un marco cambiado mientras
almacenando); la selección está mantenida, la reseña relee, y el preestreno entonces nombra el seleccionado enmarca
aquello fue *stale, así que aceptando otra vez envía el resto. El *keyframes y cada otra #sello almacenada nunca
es cambió.

**Una aceptación es un paso de editor .** *Deshace acepta*, junto al resultado de la aceptación, saca
exactamente las #sello que la aceptación almacenada (nombrado en su descripción: *Saca las 3 #sello encima
la fuente enmarca 42–44 el último aceptar almacenado*):  salva primero, lee cada espalda de #sello (como máximo cuatro marcos a la vez
 ), y les elimina en uno pide a través de la página  propio elimina ruta (*`DELETE
/jobs/{id}/annotations`) sólo cuándo cada uno es todavía como almacenó. Uno editado o sacado desde residuos
la totalidad deshace, nombrando el marco (*La #sello encima marco 3 *· fuente 42 estuvo editado desde el aceptar*),
con nada sacó, así que una corrección nunca es eliminó. De la prensa
hasta el deshacer o rehacer tierras el marco encima la pantalla — y cualquier marco dieron un paso a entretanto — toma ningún
edita: la tela, las herramientas, las acciones de pista y el marco  propio deshace está leído-único, y una pancarta
dice por qué (*Deshaciendo el aceptar — este marco toma ningún edita hasta que  está hecho.*), así que nada puede ser
escrito entre el leído-posterior y el eliminar. Un marco dejó antes del eliminar está enviado rechaza el
deshacer con nada sacó; una vez el eliminar está enviado  completa. Una negativa del servidor — un
lote ya no abierto, un trabajo acabado — está dicho en palabras. Las #sello dejan el marco encima pantalla una vez
el eliminar tierras, cualquiera otro *unsaved la obra mantuvo. El control y el eliminar es dos peticiones, así que un editar
hecho a través de otro cliente entre ellos no es vistos. *Rehace acepta* envía las mismas propuestas a través de la misma aceptación
atómica, los cuales les pueden rechazar tan *stale y dice tan. Un rehacer es las propuestas dejan la selección, así que ninguno se queda dibujado sobre su #sello almacenada. Cada cual es *withheld mientras el trabajo no declara
 *`pre_label` y mientras el otro es en vuelo; los movimientos de foco al *counterpart una prensa
trae en. *`mod+z` Y *`mod+shift+z` — y la #tira de herramienta es deshacer y rehacer, el cual entonces lee *Deshacer
aceptar — …* — lograrlo sólo mientras  es el último paso  tomado: el primero editar del documento de un marco
después de que él (una orden, o el marco  propio deshacer o rehacer) entrega los tonos atrás a la historia del marco y
olvida una aceptación deshecha, mientras el aceptado etiqueta llegar en el marco encima la pantalla no cuenta
como un editar. Acciones fuera de los documentos del marco — observando, partiendo o eliminando una pista,
poniendo el progreso del marco — no cuenta tampoco:  dejan la aceptación el último paso, y un
Deshacer después de que uno todavía lee cada #sello aceptada atrás, así que uno tal acción que cambiado o sacó una
#sello lo rechaza. Mientras un deshacer o rehacer es fuera de ambas estancia de tonos con él y  nada más, la #tira
de herramienta dice tan, y *Aceptar seleccionó* esperas. Cada paso pertenece al trabajo y secuencia su carrera estuvo
hecha encima: los tonos, la #tira de herramienta y los botones loofrecen sólo en un marco de aquella secuencia, y
nunca citar los marcos de otra secuencia. La respuesta de tonos en los avisos del editor, el cual un paso a
otro marco aclara tan  aclara cada aviso de editor; la respuesta de botones en la reseña, *Rehace
acepta* asomar su clave como *Deshace acepta* hace.

**La fila de un objeto observado lleva una placa de pista** (*`Route`), después del modelo marca — un escáner
*cuboid fila también, antes de su eliminar: su nombre y
la #puesto encima cercan (*`On track car 7 at frame 3 · source 12`), y una prensa abre las pistas en aquella pista. La placa es *keyed
por la anotación el *kernel almacenado, así que **un *pasted la copia es en #ninguno mentas** — de paté de la pista un frescos *id,
el cual #ninguno nombres de observación — y la copia y el paté son *otherwise *untouched por seguir. **El
*reassignment la carta ofrece un objeto observado sólo la clase de su pista**: de la fila y de la
tela  lista cada otra clase inutilizada con la pista nombrada (*`on track car 7`), y su
*hotkeys  nada. Las pistas leídas de cada fuente el marco sienta en es la palabra encima ellos,
así que un objeto un Sacar de seguir aquí acaba de liberar es libre inmediatamente, *whichever la pista de la fuente
 era. El marco  propio *declaration — *`observed` en la ventaja de lote, nombrando cada anotación una pista
observa de **cualquier** fuente — cubre qué  pueden no: cualquier pista mientras su fuente está leída es
pendiente o ha fallado (nombrado *`on a track of “car”`, como la página no puede nombrar él).
**Deshace y rehacer mantener la cerradura también**: un paso que movería un objeto cerrado de la clase  aguanta
a cualquiera pero su pista es está rechazado, y el control lee inutilizado con la razón (*`Undo would move
an object off its track's class`). La historia es una línea , así que un paso rechazado también aguanta atrás cada
paso detrás lo hasta que los cambios de pista del objeto. El *kernel residuos quietos tal cambio en salvar
(*`TRACK_CLASS_MISMATCH`), como prosa en el salvar aviso, para un *declaration aquello ha ido *stale.
Cambiando la clase de una pista entera es una operación de pista. Eliminando un objeto observado elimina su
observación, y la región relee.

La ruptura entre las regiones es un ***hairline, no un mango** — un *draggable *splitter añadiría
 por-estado de usuario a una superficie cuyo valor entero está siendo igual en cada marco. Las dos
regiones' seleccionó los tratamientos son intencionadamente diferentes — una fila de clase es una regla de acento izquierda
más un *tint, una fila de objeto es un borde lleno  — porque  son selecciones  de clases
diferentes de la cosa y una persona lee ambos inmediatamente. **El número de objeto es orden de sorteo  y
filtrando  no *renumber lo** —  es el objeto   identidad en la tela, y una #panel
que *renumbered como alguien escribió discreparía con el cuadro sobre qué forma es "3".

El nombre de clase de **la fila** es el *reassignment control — el nombre y un galón pequeño, nunca un
icono junto a él, porque lo que los cambios de carta es lo que  el nombre dice. Pulsando  abre la
carta sin seleccionar la fila. La carta lista cada clase el *schema declara, con
los cuya geometría no empareja esta anotación discapacitada y **llevando la razón**
(*`needs a polygon`), y, para un objeto una pista observa, cada clase pero la pista es
(*`on track car 7`). Listado-y-rechazado más que filtró fuera: la lista a escasa sin
explicación lee como *schema perdiendo sus clases, y la regla — el *kernel geometría
de jueces por clase — es invisible exactamente cuándo alguien está cazando para la clase que no
es allí. Aplicado encima selección, no detrás de un Aplicar, tan  hay no por-*keystroke estado para
mantener fuera del deshacer historia. Cada elemento que *puede* ser elegido asoma su clase *hotkey, y
pulsando que dígito mientras la carta es abierta reasigna; un elemento discapacitado pasa la misma #hueco
en la razón en cambio, porque un chip clave en una fila que residuos el tono es una mentira .

Un *reassignment también reconcilia los atributos del objeto, en ambas anclas, en el mismo deshacer
paso (*`reassignedAnnotation` en el *annotator núcleo, luego al sembrando un objeto dibujado coge):
un valor para un atributo la clase nueva también declara está mantenido cuándo todavía cabe — su clase,
y para un seleccionar uno de las opciones nuevas — cada otro atributo declarado toma la clase
nueva  *default, y tonos la clase nueva no declara está caído, porque el *kernel
les rechaza encima salvar (*`UnknownAttribute`).

**La barra de objeto: las acciones de la forma seleccionada, en la forma.** Con exactamente una forma
seleccionó un pequeño *toolbar (*`role="toolbar"`, *`CanvasObjectBar`) monta encima lo, centrado y aclarar
del chip que flota sobre su esquina (34*px por encima de la forma: el dirigente, el chip y 6*px de
aire; más alto cuándo su chip tuvo que subir) — y aclarar de **cada otro chip dibujado y dirigente**
(*`placeObjectBar`, de la capa de etiqueta  propio *placement): dónde un chip es en la manera encima,
 va bajo la forma, entonces a su derecho, entonces a su izquierdo, y sólo con en ninguna parte gratis
 toma la #algo que cubre el *fewest nombres.  Está mantenido dentro de la fase en cada lado y nunca
remonta a la fila una detección  *queue controles de barra. Botones de icono sólo, 28*px en un 32*px barra,
cada nombrado y con un *tooltip nombrando su tono: **Clase** (la clase *swatch y un galón, abriendo
la clase *picker  filas otra vez — *`reassignChoices`, así que la lista de clase, el discapacitado-con-razonar
*rendering, el *hotkeys y el aplicar es uno deletreando a través de las tres anclas), **Atributos**
(la misma forma la fila es edita el botón abre, junto a la #panel; ausente para una clase que declara
ninguno), entonces **Espectáculo/de Escondrijo** (el ojo de la fila) y **Eliminar** (*`Delete`, la fila es ✕). Cada tierras
a través de la ruta su otra puerta toma. En un leído-Clase de marco único y Eliminar es **ausente**,
no inutilizado, y una cerradura dice tan; Atributos (leídos-únicos allí) y estancia de Escondrijo. La barra es ausente
cuándo nada o más de una cosa está seleccionada, para una etiqueta de clasificación (dibujado en ninguna parte),
y mientras un gesto es en vuelo.  Revienta en una vez por forma seleccionada (140*ms, 0.97 → 1 y un
apagarse del lado  cuelga encima; un apagarse sólo moción reducida debajo) y nunca *replays en una cacerola,
un zum o un movimiento; una balanza de prensa su botón a 0.96. Ninguno de sus botones toma el foco en
prensas, así que la tela mantiene el teclado.  Lleva la fase *chrome  elevación (*`vs-float`)
— la sombra única sobre el cuadro; nada dibujado encima  tiene uno.

**Un derecho-el clic en una forma** lo selecciona y abre su carta en el puntero
([*`DESIGN.md`](../../../DESIGN.md#context-menus)): **Clase ▸** (la clase *picker  filas otra vez,
los dígitos incluidos), **Copia** (*`⌘C`, el *annotator  portapapeles), **Escondrijo** (el ojo de la fila de #panel) y
**Eliminar**. Nada encima  es nuevo — cada tierras de entrada a través de la ruta sus otros usos de puerta, así que
deshace lo toma atrás. En un leído-Clase de marco único y Eliminar es ausente y Copia y estancia de Escondrijo,
desde entonces tampoco escribe. no hay ningún Espectáculo: una forma escondida es fuera de la prueba de golpe, así que no puede ser derecho
-*clicked, y el ojo de la #panel lo trae atrás. Un derecho-el clic en el cuadro vacío abre
nada; las estancias de carta del navegador suprimieron allí, porque una prensa secundaria es una cacerola
([*`annotations.md`](../annotations.md)). La carta cierra atrás a la fase, así que los tonos mantienen
obrar.

### Revisando propuestas de modelo

**Propuestas de modelo** sienta por encima de las clases. **Propone…** lo abre; las conexiones son *fetched sólo entonces
. El modelo selecciona lista los modelos utilizables que la respuesta cuándo pedida con el clavado *schema (un
texto, clase-lista o *unprompted cuestión, produciendo una forma algunos controles de clase clavados). Un modelo que
contestaría pero no puede correr ahora (no poner arriba, los pesos que pierden, un *runtime negativa) es listó
inutilizado con su razón; un modelo que nunca respuestas sin un clic, como el punto
*suggester, no es listado. **Ningún silencioso *fallback**: un rechazado pide está asomado tan la prosa y nada
más está probado. Una **Tarea** selecciona parece cuándo las respuestas de modelo más de una tarea el *schema
controles; **Esbozo cada cual encuentra con** nombres una caja opcional-polígono apuntado *segmenter cuándo el modelo
detecta cajas de palabras (un *composite tubería); **Encontrar las juntas de cada persona con** nombres un
modelo de pose opcional (*`pose` de *`box_suggest`, como *RTMPose) cuándo el *schema controles *keypoints y
el modelo encuentra cajas de un *schema, y el pedir entonces envía el detector junto al modelo de pose y
pide cada *keypoints clase para *keypoints. El dos segundos pasos excluyen cada cual otro, un modelo nunca es
*paired con él, y conjunto único-arriba de los modelos están listados; un detector parece para un *keypoints-único
*schema sólo mientras tal modelo de pose está puesto arriba, y con un modelo de pose pero ningún detector la #panel
dice que uno está necesitado. Las carreras de par en el servidor. **Confianza mínima** (0 a 1) es vacío para el
modelo  *default. Cada clase está pedida sólo para las formas  aguanta y el modelo escribe.

**Propone en esta ventaja** escribe nada. La respuesta abre con su *provenance: una placa
(*Automático*, **Composite tubería* o *Interactivo puntual*), el modelo, su revisión exacta, el
*runtime y la tarea, y para una tubería cada fase en orden corrido con el último marcado como el
autor. Una respuesta de pose también nombra cada *keypoints clase  dejó fuera porque la clase nombra otras
juntas que el modelo de pose es; un *schema con ninguno aquellos partidos está rechazado, y la negativa lista
las juntas del modelo. Abajo lo, filtro de chips por clase y por tarea, un *slider conjuntos una confianza mínima, y
**Todo / Ninguno / *Invert** seleccionar (Todo y *Invert nunca seleccionar una propuesta ya *labeled); las filas están ordenadas por la confianza y cada cual lleva un *checkbox, el icono de la
forma (espectáculodeetiquetas de imagen entera como chips), clase, tarea, confianza y un rehusar (✕). Una línea
cuenta *asomada *· seleccionado *· rehusó*. Una propuesta que
[reafirma una #sello ya en el *frame](../batches.md#proposing-before-writing) lee *Ya
*labeled*, y la #panel dice cuántos . **Propone en esta ventaja** salva local edita primero, así que
la comparación es con qué es encima pantalla; un rechazado salva está asomado y el modelo no es pedido.

Los candidatos están dibujados en el cuadro como *dashed, formasdeno escribir: cajas, *rotated cajas,
polígonos, máscaras (su frontera localizada), *polylines y *keypoints unido por el esqueleto de clase. Un
candidato seleccionado tiene un borde sólido y un más fuerte llena, el enfocado uno un blanco *halo, y una confianza
baja *recedes como una sugerencia. Bajo el seleccionar herramienta, un clic en un candidato *toggles su
selección; cada otra herramienta mantiene su propio pulsa.

- **Aceptar seleccionado (*n)** y **Aceptar todo asomado (*n)** (cada candidato los filtros dejan
  visibles, excepto aquellos ya *labeled, el cual sólo una selección a mano acepta) salva local edita primero, entonces enviar el mantuvo las propuestas sin cambios, con su origen, para
  aceptación como revisado, todo o ninguno. El almacenó las #sello unen el marco como **uno deshace paso**
  (máscaras y posa cada cual en su historia propia), y mantener el modelo, revisión y escenifica aquello les
  hizo.
- **Aceptar y editar** acepta la selección, acaba la reseña y deja el aceptó las formas
  seleccionaron para las herramientas habituales: pincel, editor de pose, herramientas de camino y la caja, *rotated caja y
  precisión de polígono edita.
- ***Discard** Cae todo asomado. Rehusado y *discarded las propuestas nunca son enviadas y nunca
  persistir.

**Deshecho elimina mantener su récord.** Un modelo etiqueta esta página aceptada - una sugerencia, una
detección, una propuesta revisada o un detectar-y-tubería de esbozo - recuerda la conexión que
contestado y, para una tubería, cada fase como el origen de la propuesta les nombró. Cuándo un deshacer o
rehacer trae tal #sello atrás después de su eliminar estuvo salvado, el salvar lo crea otra vez con aquella
reclamación en *`suggested_by`, y el servidor graba el mismo modelo, revisión, #motor y fases, o
rechaza el salvar si la conexión de una fase está ida o ahora corre otro modelo
([anotaciones.*md](../annotations.md#provenance-is-the-models-own-rule-not-the-services)). Una #sello
de modelo cargada del servidor tiene un récord pero ninguna conexión *id - el récord es un valor , nunca una
remisión - tan después de un *reload esta página no lo puede alegar: traído atrás por un deshacer,  está salvado
sin un récord, y la página dice tan en un aviso más que caerlo tranquilamente. Sugiere o
proponerlo otra vez para  grabarlo.

Un candidato no puede ser editado antes de que  está aceptado: lo acepta, entonces corregirlo, y Deshacer toma
la aceptación atrás. En un marco que era *pre-*labeled, deshaciéndolo a las #sello  tuvo, una vez salvado,
también [regresa el marco a *review](../annotations.md#undoing-an-acceptance-returns-the-frame-to-review),
y Rehacer lo resuelve otra vez. Una aceptación rechazada (la propuesta fue *stale o ya no partidos, el
lote no es en anotación, el trabajo está acabado, el marco no es *writable, un *stale escribir) mantiene
los candidatos, dice por qué en las ofertas y palabras propias del producto **Proponen otra vez**. Una #sello una persona
ya revisada es todavía protegido por el servidor. Cambiando el trabajo, marco, versión clavada,
modelo, tarea, *segmenter o modelo de pose aclara qué está asomado y anula la petición en vuelo; una respuesta que
llega tarde está caído, y dejando el marco con los candidatos pendientes escribe nada.

| Dónde | Tono |  |
| --- | --- | --- |
| Tela | *`J` / *`K` | Foco la Tela / de candidato |
| anterior próxima | *`X` | Rehusar la Tela de |
| candidato enfocada | *`A` / *`Shift+A` | Aceptar seleccionado / acepta todo lista |
| de Propuesta asomada | *`J` *`K` o las flechas | Mueven la lista |
| de Propuesta del foco | *`Space` | *Toggle la lista de |
| Propuesta de candidato enfocada | *`X`, *`A`, *`Shift+A` | Rehusa, acepta seleccionado, acepta todo lista |
| de Propuesta asomada | *`Escape` | *Discard |

Mientras los candidatos están asomados, *`Space` en la tela se queda la mano y *`Escape` la tela anula.
La capa de atajo lista los acordes de tela y un *En la sección de* lista de la propuesta. Sugerencia
de punto y su **Detectar** los botones son separados y sin cambios, como es la reseña de clasificación
*queue abajo. Obras de reseña del candidato para cualquier contrato-propuesta válida de estas clases. El editor
es *desktop-primer; las obras de sección en anchos de pastilla, con los controles que crecen para tocar medida en
punteros toscos.

## La versión clavada, y añadiendo una clase

**La versión clavada es en la carta de información del marco.** Su *footer, *`v{n} pinned`, nombra la
versión *este lote está juzgado en contra* — no el proyecto  activo un, desde el alfiler es movible —
y dice cuándo el proyecto ha movido encima (*`· v{m} is active`). Nada sobre la versión activa
está leído hasta la carta está abierta: el editor está juzgado contra el alfiler, y una página que leído
la versión activa encima la llegada sería una  *refactor de ofrecer clases el *API entonces
residuos. Una mano-revelación construida más que un *popover, porque el *annotator lee el
teclado de su raíz propia y el foco tiene que vueltos a la tela. El enviando
la excepción es los Vértices  *toolbar: una persona que marca los vértices del teclado está obrando
el documento de allí, así que su *toggles respuesta el deshacer y rehacer acordes ellos, con las mismas
 encuadernaciones y el mismo leídos-negativa única. Nada más en la #panel  — un acorde en
el campo de filtro se queda el campo es.

**Añade-un-diálogo de clase: uno sentando es uno publicó *schema versión.** *`Create and add
another` (⌘↵) Amontona la clase y aclara la forma; el primario publica todo amontonado
más cualquier sigue en la forma. El amontonó espectáculo de clases como chips que puede ser tomado atrás
fuera, el coche-la descripción escrita les nombra todo, y el primario dice cuántos  publicará
 (*`Add 3 classes`). Abierto de la lista de clase es crea fila  empieza en el nombre
que estuvo escrito; abierto de un *`+`  empieza vacío, porque aquella prensa significa " quiero una
clase", no un particular un. **Un nombre la versión publicada ya declara es una oferta,
no un error**: el diálogo dice lo que aquella clase acepta hoy y qué publicando añadiría
, y el primario lee *`Add polygon to "sign"`;  lleva el
color y los atributos de la clase de existir, así que una forma abrió para hacer una clase nueva puede no tranquilamente *overwrite lo que el viejo
uno declaró. Un nombre escribió dos veces en uno sentando estancias una negativa, porque ambos están siendo
escritos ahora y fusionándoles  sería adivinar. Cuándo  aterriza, la **última** clase escrita
acaece la clase de dibujo y una tostada dice tan — una sesión publica una versión y arma
una clase, tampoco del cual cualquiera miró pasar. Anulando con las clases amontonaron
**pide**, encima Evasión y el *overlay también: todo unas vidas de controles de la sesión en el navegador,
así que cerrando pierde exactamente qué estuvo escrito y nada más. El salvar-entonces-publicar-entonces-*repin
orden, el *`canRepin` *preflight aquello dice *antes de* la prensa cuándo un lote completado mantendrá
 su versión, y la negativa que nombres la sección de Clases es todo  descrito en
[*`docs/content/ui.md`](../ui.md).

**Agrupación de historia de la versión.** La capa de Historia de la sección de Clases del proyecto lista cada
versión, más nuevo primero, y el *annotator publica versiones también, versiones tan consecutivas cuyo
*`provenance` es *`annotation` está dibujado en un camino de su propio que ramas del principales uno y
*rejoins lo — uno rodeo por sentar, en su color propio — mientras *`curated` versiones (y aquellos de
antes de que el campo existido) estancia en el camino principal. Un corrido de uno no es una carrera. Cada versión mantiene
su línea propia, así que nada está escondido detrás de una revelación; una versión abierta de una carrera nombra el
sentándolo provino.

## La #tira de herramienta

El raíl — un fijo 48*px columna en *`card` junto a la fase, bajo la flecha posterior. **Cuatro carreras,
dijo aparte por espacial, con un *hairline sólo entre carreras**:

1. **Emotivo aproximadamente** — Seleccionar (*`V`) y la mano (*`H`).
2. **Dibujando** — el *schema  formas, entonces Sugerir (*`S`), entonces *Dibuja encima* mientras una forma o
   Sugerir está armado (abajo), entonces las formas esta complexión no puede dibujar todavía, *dimmed. Espaciado aparte
   dentro de la carrera, nunca *interleaved.
3. **Las etiquetas de** — Marco de marco enteras (*`T`) y Pistas, cada abriendo junto al raíl: las etiquetas en un *popover, las pistas en una columna.
4. **Mirando**, en el escondrijo — de pie/asoma todos los  objetos, entonces la capa de atajo (*`?`).

Los botones son 36*px dentro de un 40*px área de golpe con un 18*px *glyph. **La herramienta a mano está encendida dos veces**: un
paso de superficie (*`muted` con un *hairline red) — nunca un llenar, porque un control llenado en la página
es una decisión y el dibujo no es uno — y un 3*px barra de tinta en el borde principal del raíl, así que qué herramienta
es encima es una forma y no sólo un *tint. La barra marca lo que la prensa próxima en el cuadro , tan
exactamente un botón lo lleva: un *popover  botón y la luz de ojo con el paso de superficie sólo,
y mientras Sugiere está armado la barra es Sugiere es y la forma  pide mantiene el *tint. Cerca es instante; una balanza de prensa a
0.96 en 100*ms, ninguno moción reducida debajo. El escaparate todavía flota la misma #tira sobre su tela
(*`layout="floating"`).

*Tooltips Abierto a la derecha — nunca sobre el cuadro — después de que 400*ms para el primer un, entonces inmediatamente
 mientras el puntero lee abajo el raíl. Cada cual nombra el control y su tono: *`V` para Seleccionar y,
para una forma, el dígito de la clase que lo logra, desde la herramienta está derivada de la clase y
las letras *`B` y *`P` no es atado; una forma  *tooltip añade la clase unos sorteos de prensa con
(*persona de Sorteos*). Un control discapacitado  *tooltip es su razón en vez de su nombre.

**El *glyphs es las formas la tela te entregas** (*`GeometryIcon`): una caja con sus agarradores de esquina,
la misma caja girada para un *rotated caja, una ruta cerrada y una ruta abierta con sus vértices, el esqueleto de una
cifra para *keypoints, una región pintada para una máscara; las pistas es una caja  con sus marcos
más tempranos *stacked detrás lo, y la capa de atajo es un teclado .  Están dibujados en *lucide  verjade24
unidades en uno 1.5*px línea en cada medida, y cada superficie que nombres una forma por un icono — el raíl,
la barra de herramienta, el sugerir la elección de forma de la barra, el modelo *picker y los raíl y barra de herramienta de un escáner — sorteos
él de allí.

El raíl lista el conjunto entero del proyecto de herramientas cualquier clase está aguantada: armando una caja nunca esconde
el polígono otros sorteos de clase, y pulsando una forma la clase aguantada no puede producir armas la primera
clase que puede. Un *`mask` la clase coge el **pincel ** (abajo), logrado por su dígito como cualquier forma. Un
*`keypoints` la clase coge el ***Keypoints herramienta** (abajo), logrado por su dígito como cualquier forma. Un
visible *keypoint es
un punto llenado en el color de clase, un *occluded uno un punto vacío cuyo esbozo es seis incluso *dashes,
y un *unlabeled uno no es dibujado; los bordes de esqueleto de la clase unen dibujados señala en opacidad llena,
*dashed dónde un fin es *occluded, y ningún borde logra un *unlabeled punto. Un punto visible es *ringed
en blanco, así que  lee en un oscuro o un cuadro ocupado sin borde oscuro *anywhere. Los bordes de la persona
seleccionada son más pesados, y la junta seleccionada lleva una red más ancha y su nombre. Las poses están
listadas en la #panel y escondido allí o por el raíl como cualquier objeto. Cambiando a una clase que prohíbe la herramienta activa nunca
hebras lo — la herramienta derivada resuelve a primera forma dejada de la clase — y escogiendo
*qué* clase entre varios aquello dibuja la misma forma es la lista de clase  es.
**El raíl elige cómo para dibujar; no añade clases** — una clase está añadida de la región de clase de
la #panel (su *`+`, o el crear remar un filtro sin ofertas de partido).

**Junto a Seleccionar, la mano** (*`H`) — el botón el *schema  no puerta, porque
 contesta una cuestión sobre el *aparato* más que el proyecto: un *trackpad, una pastilla y un
bolígrafo tienen ningún segundo botón para ofrecer para *panning. Cursor *`grab`, *`grabbing` mientras un arrastrar es
en marcha. **La mano y la herramienta derivada son uno botón encendido, no dos**: mientras la mano es
encima, ninguna fila de herramienta lee tan activa, porque la tela contesta una prensa primaria con una cacerola — y
pulsando cualquier herramienta, o cogiendo una clase, pone la mano abajo. **Sugiere no es en aquel
grupo**:  es un modo  sobre la clase  toma prestado, así que es legítimamente encendido junto a una herramienta y
mantiene su estado propio. Mientras la mano es encima  hay no *crosshair y ningún agarrador destacado,
porque ambos serían ofertas  la tela no puede mantener.

**Un clic en una anotación lo selecciona, cualquier cosa está armada.** Con una herramienta de forma o Sugerir a mano
, una prensa que inicios en una anotación visible y fines sin acaecer un arrastrar selecciona que
anotación (*Ctrl/⌘ *toggles él a la selección), pone la clase abajo y desarma Sugiere:
las luces de raíl Seleccionan y estancias allí — editando la forma y dejando  va no trae la
clase atrás. Nada está dibujado, ningún modelo está pedido, y cambiando el modo añade ningún deshacer paso. Un arrastrar
es dibujo quieto: con la caja o *rotated-herramienta de cajas un arrastrar que los inicios dentro de una anotación dibuja
una forma nueva encima lo y deja el debajo sólo. Una prensa en cuadro vacío *behaves tan
antes. Una anotación escondida nunca es elegida, y el *topmost uno bajo la prensa es.

- **Polígono y ruta** — el primer clic elige cuándo  aterriza en una anotación; una vez la forma
  está empezada, cada clic añade un vértice *wherever  aterriza, así que un polígono puede ser localizado a través de
  otras formas.
- **Sugerir** — el primer clic elige; un clic una vez la sesión tiene puntos o una propuesta encima
  pantalla *refines lo tan antes, y un *Alt el clic es todavía un punto negativo. Eligiendo *discards la
  sesión fresca, y una respuesta tardía a un pedir tomado atrás con *`Esc` está ignorado.
- **Pincel y *Keypoints** — el inicio de un trazo, o la primera junta de una persona nueva, elige una caja,
  polígono o ruta debajo lo; un trazo en vuelo y una persona con las juntas colocadas siempre continuar.
  Una prensa sobre una *máscara* o una *pose* no es elegidas: las máscaras y las poses viven en sus documentos propios
  y mantener su *authoring-primer comportamiento (pintando encima, o empezando una persona encima, un).

**Para dibujar o pedir sobre una anotación, Turno de control**, o el turno encima ***Dibuja encima*** en el raíl (unas
capas *glyph, pulsados mientras encima; su *tooltip nombres *`Shift`), la ortografía persistente para un bolígrafo o
un dedo sin clave de aguantar. Cualquier manera una prensa hace exactamente qué  hizo antes de esta regla:
 dibuja o pide sobre cualquier es debajo lo. *El sorteo encima* está asomado sólo mientras una forma o Sugerir está
armado, ausente en un leído-marco único, y mantenido a través de marcos como la mano.

**Mientras Sugiere está armado, la barra de la herramienta lleva sus opciones y su estado**, en uno rema:

- **Donde El clic corre** — un icono que abre lista a escasa (*Backend o Navegador, cada
  refrán de opción en un tachar qué  significa), asomado sólo una vez un navegador *runtime está alambrado. El navegador está
  inutilizado, con la razón en su línea, cuándo este navegador no puede correr ningún modelo. Cuándo el modelo de navegador
  el proyecto último utilizado no es disponible aquí, la barra dice tan y los clics piden nada hasta que uno del
   dos está escogido; el servidor nunca toma encima por él. Él y
  la lista de la forma (*`BarSelect`) abre en la superficie propia de la página, luz u oscuridad, como el modelo
  lista — un *listbox abierto en la opción escogida, ↑/↓ e introducir para escoger, Evasión para cerrar.
- **El modelo que contesta.** El modelo último elegido en el proyecto mientras es todavía utilizable aquí,
  más — con nada eligió — el primer listo un. Un modelo recordado que está ido, no
  descargado o dibuja nada los controles de clase aguantados nunca es reemplazó: la barra lee
  *`Choose a model`, la lista de modelo abre con nada comprobado (incluso encima uno modelo utilizable), y
  los clics piden nada hasta que uno está escogido. Un detector recordado o modelo de esbozo lee la misma
  manera en su control propio (*`Choose a detector`, *Esbozo con* *`Choose`). Uno el modelo utilizable es su
  nombre  como texto sencillo. Dos o más — contando
  los detectores *Detectan todos* pueden ser señalados en — es la **lista de modelo** (*`SuggestModelPicker`):
  un *searchable lista en la superficie propia de la página, luz u oscuridad, agrupados por qué cada modelo está
  pedido (*Clic para perfilar*, *Detecta todo*), cada opción la marca de su origen, su nombre, el aparato
   corre encima y el pedir como *glyph, el escogido uno en cada grupo comprobó — **uno elige por
  pedir**, así que escogiendo un detector nunca cambia lo que un clic pasa por. La carta de la opción
  destacada sienta junto a la lista y sigue ↑/↓ y el puntero igualmente: nombre, qué  está
  pedido y el catalogar es línea aproximadamente lo, familia, qué  dibuja, donde  corre (precisión *·
  aparato *· medida donde la última descarga lo conoce, o HTTP y el anfitrión), los pesos y su
  revisión, y donde  provienen. Un modelo es una opción habilitada  sólo cuándo  está a punto y uno
  de su declaró **las ofertas** contesta el pedir (un punto apunta para un clic, un texto apunta para Detectar
  todo) en una forma los controles de clase aguantados - totalidad emparejada, así que un punto de asistencia que sirve cajas para palabras y
  máscaras para un punto no es ofrecido un punto apunta para cajas. Cada otras estancias de modelo en la lista
Debajo *No disponible*, inutilizado, cada cual con la razón el cable da (no poner arriba y qué para hacer
  aproximadamente lo, rechazado por esta máquina  *runtime en las palabras del servidor, o qué  contesta
  en cambio); el *footer es *Dirigir los modelos* va a la página de Modelos. La anotación manual nunca depende
  encima cualquiera de este: el editor es igual sin modelo en absoluto. La familia de un modelo está nombrada como las personas
  loescriben (*`SAM 2`, *`Grounding DINO`; *`familyLabel`, junto a la página de Modelos es otra copia ),
  nunca como el catalogar es crudo *id. Escribiendo filtros, Introduce escoge,
  la evasión cierra, y tonos de flecha nunca logran los atajos de marco. El modelo de navegador es su nombre
  con Descarga y su medida, *`Downloading…`, *`Loading…` o *`Ready`, y Sacar en una carta pequeña
  en su nombre.
- **El estado en unas cuantas palabras** — *`Click the thing you want`, *`Proposed shape`, *`Nothing to
  suggest there`, *`Suggestion refused`, *`No model connection`, *`“lane” cannot hold a
  suggestion`, y para una detección *`Nothing detected` o *`N of M chosen` (un botón que abre
  la lista de candidatos). Mientras un modelo está pedido los espectáculos de barra  sólo un pequeño *spinner junto al nombre del
  modelo de contestar, y la frase (*`Looking at that…`, *`Detecting…`) estancias en el vivos
  *`status` para un lector de pantalla; el cuadro lleva la espera (encima). Una ⓘ de quién carta aguanta la
  explicación llena palabra por palabra (una negativa de servidor citada exactamente, porque  lleva el
  remedio) es también la descripción del botón; la manera fuera sigue donde  hay un (*`Set up`,
  *`Put the tool away`).
- **Antes de que las imágenes primero dejan a través de una conexión de HTTP**, un diálogo nombra la conexión y el
  anfitrión aquello les recibe. *Envía* envía el aguantado pide y está recordado en este navegador para aquella
  alocución; *no envía* o la evasión envía nada.  Cubre clics, *Detecta todo*, *Detecta y
  esbozo*, propuestas automáticas, siguiendo y propagación.
- ***Detectar todo*** en *Backend mientras nada es pendiente, pidiendo el detector elegido en la lista
  de modelo. Discapacitado donde ningún texto listo-conexión de detección dibuja una forma los controles de clase, con
  la razón en unas cuantas palabras junto a él (*`No detector for this shape`) y en lleno como su
  descripción; ausente en el navegador.
- ***Detectar y esbozo*** junto a él, sólo dónde un par listo existe: una ofrenda de conexión
  (*`detect`, *`text_detect`, *`bbox`) y un diferente una ofrenda (*`segment`, *`box_suggest`,
*`polygon`), y la clase aguantada admite un polígono. Más de uno perfila el modelo añade un
  *Esbozo con* lista, recordado por proyecto.  Pide *`POST /jobs/{job_id}/assets/{asset_id}/proposals`
  con *`segmenter_connection_id`; cada esbozo es un candidato  asomado en la confianza del
   detector, con el *segmenter  marcador en la lista de candidato. Local edita está salvado antes del
  pedir, y un esbozo que [reafirma una #sello ya en el *frame](../batches.md#proposing-before-writing)
  lee *Ya *labeled* y los inicios dejaron fuera; sólo escogiendo  lo almacena. Aceptando envía las propuestas
  escogidas y el origen regresado a *`.../proposals/accept` como *`reviewed`, así que la #sello almacenada
  mantiene ambas fases. La página salva local edita primero, entonces adopta el almacenó filas al
  documento como uno manda: uno deshace paso, y deshaciendo  les elimina a través del normal salva.
  Rehaciendo  les crea otra vez a través del normal salva, alegando la conexión del origen y
  ambas fases en *`suggested_by`, así que el récord mantiene la tubería; ve *Deshecho elimina mantener su
  récord* debajo [Revisando modelo *proposals](#reviewing-model-proposals).
  Un *stale o aceptación rechazada *renders como la negativa de la barra y almacena nada.
- **Detalle**, una vez la respuesta lo declara: un chip, *`Detail · N pts`, abriendo una carta — ve
  *Detalle* en [*`ui.md`](../ui.md).
- **La clase**, entonces **la forma** — una lista / de Polígono de la Caja después de que lo, para una clase que admite
  ambos.

Mientras algo es pendiente con nada en la tela para decidir aproximadamente (quieto pidiendo, encontrado
nada, rechazado), *Claro* *`Esc` sienta en el fin lejano de la barra (abajo 48*rem  mantiene sólo su
*`X`).

**Las decisiones sobre una propuesta montan la propuesta** (*`CanvasSuggestionBars`), y no es
repetido en la barra. Ellos el mapa a qué la sesión puede hacer y nada más — escoge o dejar
ir un candidato, aceptar el conjunto escogido (una orden, uno deshace paso), *discard la sesión:

| Controles | de barra |
| --- | --- |
| **barra de Reseña**, en una propuesta solitaria | su confianza, *Ya *labeled* dónde  es, entonces Aceptar (*`↵`) y *Discard (*`Esc`) |
| **barra de Reseña**, en el candidato en foco de varias | su confianza, *Ya *labeled* dónde  es, Incluye / Deja fuera (los candidatos de una detección sólo), y Próximos |
| ***Queue barra**, en la fase  superior mientras varias espera | ✦ y *`chosen/total` (la frase *`N of M candidates chosen` es su nombre y *tooltip), Aceptar el escogido (*`↵`), *Discard todo (*`Esc`) |

Botones de icono sólo, como en la barra de objeto; la confianza — porcentaje entero, pintado por *tier
(80% y sobre *`success`, 50% y sobre *`warning`, bajo *`destructive`) — y *Ya *labeled*
es el texto único, y ambos son estados . Qué candidato es en el foco es la página   vista, no separar de la sesión:
 empieza en el primero, Luego lo mueve, y un clic en un candidato deja  va o lo toma atrás
y mueve el foco allí; aceptando escribe el conjunto escogido *whichever uno es en foco. La
barra de reseña tiene ninguna animación de entrada ( mueve con cada *`↵` y cada clic). Mientras un
*refine es fuera de la propuesta aguantada y su estancia de barras, y Aceptar residuos su prensa con
*Esperando al modelo…*, tan *`↵` escribe nada entonces; con ninguno escogido  dice *Nada escogido
para aceptar*, o que cada propuesta empareja una #sello ya en el marco. El teclado es sin cambios: *`↵` acepta y *`Esc` *discards de *anywhere en la
tela, y Luego tiene ningún acorde.
Dónde las carreras de clic, el modelo y la forma están dibujados sólo mientras nada es pendiente. La
barra es un envase de medida : abajo 48*rem de barra su gota de palabras y su estancia de iconos (cada control
mantiene su nombre), y qué todavía  no rollos aptos dentro de la fila sin *scrollbar — lo
nunca envuelve y nunca ensancha la página. Ninguno de sus botones toma el foco en prensas, así que la
tela mantiene el teclado; una #panel  abre (dónde  corre, la lista de modelo, la forma,
Detalle) da la tela el teclado atrás cuándo  cierra después de un puntero lo abrió, y
foco de regresos a su gatillo cuándo el teclado hizo.

**Mientras el pincel es a mano, la barra de la herramienta lleva el pincel** (*`MaskOptions`), en uno rema:
Pintura y Borrar (*`E` *toggles les), la medida como *slider y un número en píxeles de imagen (*`[` y
*`]` lo da un paso, a no ser que una sugerencia es abierta y posee las #grupo), los cuales enmascaran las pinturas de trazo próximas
(*Un trazo empieza una máscara nueva* o *Pintando máscara *N*), *máscara Nueva* (*`N`), y un botón de encuadres para
el *overlay  la opacidad y *Uno enmascaran por píxel*. Abajo 48*rem de barra las palabras, el *slider y la
gota de pista de la #grupo; las estancias de número. Una clase que toma ninguna máscara, o un marco que no es una imagen,
reemplaza los controles con la razón; tan hace una clase con un atributo requerido que tiene no
*default, mientras el trazo próximo empezaría una máscara nueva, porque el pincel no puede poner atributos y
el *kernel rechazaría la máscara nueva. Su almacenó las máscaras todavía pueden ser seleccionadas y pintados, y
borró. El cursor es un círculo  la medida del pincel.

Un trazo pinta la máscara seleccionada cuándo su clase es la clase  a mano; *otherwise un añadir el trazo
empieza una máscara nueva, y un borrar el trazo aclara el *topmost máscara visible bajo la prensa (una máscara escondida con su ojo nunca es pintado o borrado). Las máscaras pueden *overlap
por *default; con *Uno enmascara por píxel* encima, pintando un píxel toma él de cada otra máscara en el mismo
 deshacer paso. Aquel encuadre es por navegador y es la cosa única que decide propiedad: la tarea de anotación del
proyecto  no. Sorteo de máscaras bajo las formas de vector en su color de clase,
el seleccionado uno más brillante. Con Seleccionar, un clic elige el *topmost máscara debajo él una vez #ninguno respuestas
de forma allí.

Un trazo que no puede aterrizar (una máscara almacenada cuya medida no es la imagen es, una máscara cuyas cuentas no descodifican
, una máscara el *kernel  límite de #periodo rechazaría) cambia nada y dice por qué en un aviso en
el derecho superior de la fase. Tal máscara está asomada con una cerradura y mantuvo exactamente como almacenó. Borrando cada
píxel mantiene una máscara vacía; sólo *Eliminar máscara* (o *`Delete` mientras  está seleccionado) lo saca.

**Las máscaras tienen su propios deshace historia.** Mientras el pincel es a mano o una máscara está seleccionada, *`Mod+Z`,
*`Mod+Shift+Z` y *`Delete` ley en máscaras, y la barra es deshacer y rehace hacer demasiado. Un trazo es un paso ,
y un trazo que inicios una máscara deshace la máscara con él. Un salvar, por *`Mod+S` o el *autosave, envía
las máscaras del marco con sus formas, y el *autosave esperas para un trazo para acabar. Cambiando herramienta,
una cacerola, o la ventana que pierde foco *mid-el trazo aterriza qué estuvo pintado; cambiando marco *mid-acariciar
*discards el trazo, tan *`Escape` o un segundo dedo hace.

**La #panel lista las máscaras del marco** (*`MaskSection`), bajo las anotaciones, en orden de sorteo: clase,
área y un ojo cada cual. Seleccionando un abre su clase, el estado y quién lo hicieron, con un botón
para cómo un modelo lo hizo. Máscaras un modelo o una importación hicieron llevar un *tick caja: *untick los para echar fuera
y la prensa *Mantiene *N, *discard M*. Aquello elimina el *unticked unos tan uno deshace paso y mantiene el resto
exactamente como  eran, *provenance incluidos; nada está escrito hasta el marco salva. La máscara de un modelo
el pincel corrige se queda el modelo es.

**Mientras el *Keypoints la herramienta es a mano, la barra de la herramienta lo lleva** (*`PoseOptions`): qué junta los
sitios de prensa próximos (*Persona 2 *· próximo *· rodilla izquierda *· 14/17*, o *Una prensa empieza una persona nueva*), **Skip*
(*`U`), *Llegada* (*`Enter`) y *persona Nueva* (*`N`). Una prensa coloca la junta a mano y movimientos encima al
 próximos *unlabeled un, en el orden la clase  *schema les nombra; un *skipped la junta se queda
*unlabeled. Una clase sin nombró *keypoints, un marco que no es una imagen, o una clase con un
atributo requerido que tiene no *default (una persona nueva única) reemplaza los controles con la razón
y coloca nada. Con la herramienta a mano o una persona seleccionó, una junta está elegida por pulsarlo
y arrastró; *`.` y *`,` seleccionar la junta próxima y anterior, *`O` cambios él entre visible y
*occluded, *`U` lo marca *unlabeled, y las flechas *nudge lo uno píxel, diez con *`Shift`. *`Delete`
Saca la persona seleccionada, *`Escape` las parones que colocan o deja ir de la persona, y una junta que
no puede aterrizar dice por qué en un aviso en el derecho superior de la fase.

**Las poses tienen su propios deshace historia.** Mientras la herramienta es a mano o una persona está seleccionada, *`Mod+Z`,
*`Mod+Shift+Z` y *`Delete` ley en poses, y la barra es deshacer y rehace hacer demasiado. Cada *placement,
arrastra, *nudge y cambio de visibilidad es uno  da un paso. Un salvar, por *`Mod+S` o el *autosave, envía las poses del
marco con sus formas, #hueco para #hueco.

**La #panel lista las poses del marco** (*`PoseSection`), bajo las anotaciones: uno rema por persona,
con la clase, las juntas colocadas (*14/17 juntas*) y un ojo. Seleccionando un abre sus juntas por
nombre, cada cual con un *control* de Sitio que marcas el sitio de prensa próximo que junta y un Visible,
*Occluded o *Unlabeled elección, y quién lo hizo, con la confianza del modelo para la persona entera
leída-único; confianza y la visibilidad de una junta es hechos diferentes y nunca compartir un control.
Personas un modelo o una importación hicieron llevar un *tick caja: *untick los para echar fuera y la prensa *Mantiene
*N, *discard M*, uno deshace paso; el mantenido unos se quedan tan  eran, *provenance incluidos, y la persona de
un modelo el editor corrige se queda el modelo es. Una persona cuya cuenta de punto no es el esqueleto de
la clase está asomado con una cerradura y mantuvo exactamente tan almacenado, porque qué punto es qué junta  es
desconocido. Izquierdo y derecho es el *schema  nombres; el editor nunca intercambios o espejos les.

**En el pie del raíl, los dos controles aproximadamente mirando más que dibujar**: el escondrijo/asoma todos
los  objetos (*`Eye` / *`EyeOff`, pulsados mientras todo está escondido), el cual escribe conjunto escondido
igual como la #panel es por-ojos de fila — todo escondido ↔ ninguno escondido, *keypoints incluido — y está
inutilizado con su razón en un marco sin objetos; entonces la capa de atajo (un teclado
*glyph, *`?`). El escondrijo/asoma todo tiene no clave.

**Deshace y rehacer** es en el fin lejano de la barra de herramienta, después del marco-los movimientos anchos — ven *El
diseño*.

Las geometrías sin herramienta detrás les, *`aria-disabled` más que *`disabled`, y el
sugerir el flujo entero de la herramienta es en [*`docs/content/ui.md`](../ui.md).

## La #panel de marcos

El botón de verja del muelle de marco (*`⊞`, o *`g`) cria los marcos del trabajo del botón él, sobre
el cuadro (0.96 → 1 en 200*ms en la facilidad fuerte-fuera; un apagarse sólo moción reducida debajo), y
 deja inmediatamente. Cada marco es su cuadro  con el esbozo de imagen, y debajo él — no encima lo —
su número y su estado como **punto blando y la palabra** (*el progreso de Un marco es un punto blando* en
[DISEÑO.*md](../../../DESIGN.md)). El marco encima la pantalla es una red blanda  y un *tinted azulejo, y toma
el foco en abierto, el cual es también lo que rollos un trabajo largo a él; el movimiento de tonos de la flecha entre
azulejos y nunca lograr los tonos de marco. Por encima de la verja, el trabajo está resuelto cuenta  y un *muted
*segmented filtro — *`All / To do / Model-labeled / In review / Done`, contado sobre *los marcos de*
este trabajo; el segmento escogido es una superficie criada  y un peso más pesado, nunca un *inverted llena.
**Uno pulsa abre un marco** — ningún seleccionar-entonces-abierto — a través del mismo salvar-primera ruta *`‹` y
*`›` uso, así que un rechazado salva mantiene la obra y el marco. Evasión o una prensa fuera de regresos a
exactamente el marco, zum, cacerola y clase armada que era allí. Su jefa lleva **trabajo de Reseña**,
el cual cierra la #panel y abre la reseña del trabajo. **#Ninguno acciones de lote de cualquier clase**: ningún
aprobar, ningún promover, ninguna selección, ningún *bulk barra.  Es un *switcher; la #panel del lote en la
Visión general es la casa  de operaciones de lote.  Está montado sólo mientras abierto, así que dando un paso a través de un
trabajo nunca *fetches su *thumbnails.

### Revisando #sello de modelo

La #panel es también la reseña de clasificación *queue. Junto a los segmentos  filtra por
**clase**, por **donde las #sello provinieron** (modelo-escrito, persona o importado, mezclado, ninguno, o
**bulk-confirmó — no individualmente revisado*, con su cuenta) y por **marcador de modelo** — bajo un
umbral (0.50 por *default, en pasos de 0.05) o **unscored*. Un marcador es una semejanza cruda , no una
probabilidad calibrada, y la #panel dice tan. Un marco que aguanta cualquier #sello de modelo sin marcadora es
**unscored* (*`unscored_model_count`), aun así alto sus otras #sello puntuadas, así que un marco puede ser ambos
bajo y *unscored; un marcador desaparecido nunca es leído tan abajo o alto. La jefa cuenta lo que
reseña de necesidades, qué puntúa abajo, qué es *unscored, qué era *bulk-confirmado y cuántos marcos están
asomados; cada estrechamiento es un chip  que aclara en su propio. Un azulejo que todavía quiere un cariz dice por qué
debajo su Modelo — *estatal-*labeled, no todavía revisado*, *Marcador 0.31 abajo 0.50*, *Ningún marcador* (o
*Algunas #sello de modelo no tienen ningún marcador*), **Bulk-confirmó — no individualmente revisado*, *el modelo pronosticó
nada — no revisado*.

**Luego para revisar** (*`u`) y **marcador bajo Próximo** (*`l`) abre el luego tal marco en orden de trabajo,
envolviendo al final, dentro de los filtros activos y a través del mismo salvar-primera ruta; con ninguno
dejó la fase dice tan y nada mueve o salva. Un marco está esperando en una persona mientras su
progreso no es resuelto; un marco donde un acabado *pre-etiquetar corrido a la izquierda nada se queda *unsettled — una
predicción vacía no es una reseña. *Bulk La confirmación resuelve marcos para el trabajo, tan *`u` nunca
les logra —  es *unsettled-único.  se quedan visibles como *bulk-cuenta confirmada , quieta para un marcador
bajo, y está logrado por el *bulk-filtro confirmado y **Próximo *bulk-confirmado**, un botón sin
clave aquello parece mientras  hay cualquiera. *`u` Y *`l` respuesta en un escáner también, y con una pose seleccionó
*`u` es la junta *skip sólo mientras  hay una junta a *skip; *otherwise  da un paso el *queue.

Los filtros, el umbral, la póliza de #sello y el aceptar las marcas abajo pertenecen a la sesión del
 trabajo:  sobreviven mover entre marcos y está olvidado encima dejando el trabajo. Nada está
persistido.

**Por-reseña de etiqueta.** Las etiquetas del marco *popover listas cada etiqueta con donde  provino y, para la etiqueta de un
modelo, su marcador crudo y **Aceptar** / **Rehusar**. Rehusa elimina que anotación de modelo y
nada más — *undoable y *autosaved — así que la etiqueta de una persona, de la misma clase u otro, estancias.
Acepta es una marca
la sesión mantiene:  cambia no *provenance y mueve ningún progreso; una vez cada etiqueta de modelo está
decidida, el cable del marco-declaró *Confirmar las #sello* es el paso próximo , nunca pulsados para ti. El
*pre-póliza de #sello no es almacenada con las #sello, así que la reseña tiene sus #Sello **propias por control**
de imagen, y él siempre inicios en *Varios* (*multi-#sello): la elección de la carrera no puede ser recuperado.
Debajo *Uno*, Acepta y girando una etiqueta encima es *withheld mientras otra persona es o la etiqueta aceptada es en
el marco, y *Confirmar las #sello* está rechazada mientras los controles de marco más de una etiqueta, nombrándoles —
*Solo-#sello: este marco tiene 2 etiquetas (gato, interior) — rehusa todo pero un antes de confirmar* — sin
 la petición envió. Nada está sacado para ti. Los controles de regla para cada manera una etiqueta continúa en: el
*popover  chips y el dígito de una clase igualmente. La frase parece cuándo un *withheld la prensa está probada,
no en un marco que ya *complies; un *withheld el chip lleva la razón como su *tooltip. Girando
una etiqueta fuera nunca es rechazó. Esta póliza es la reseña  es, escogido mientras revisando — no es el *pre-etiquetar corrido
*`label_policy`, el cual es una riña de carrera  y no es grabado.

## Zum, cacerola, y el modelo de aparato

**El zum** es el muelle de marco   fin — *`− / readout / + / fit / fullscreen`, con *`-` y *`=` (o
*`+`) para los pasos y *`mod+0` a aptos. Cambios de zum cómo la obra está mirada en, no la obra,
el cual es por qué él no es en la barra pero en el cuadro con el *stepper. *Fullscreen Está pedido
en el **elemento** de fase más que el documento, así que el cuadro y el muelle van con él,
y  es **ausente más que discapacitado** donde el navegador tiene no *Fullscreen *API —
 hay no estatal una persona podría cambiar para  cogerlo. **5%–800%**: un 8*K el marco  no cabido un portátil
*pane encima aproximadamente 18%, así que un zum de marcas "de piso más alto fuera hasta que  puedes ver la cosa entera"
*unreachable; el techo es donde un píxel de ventaja es un bloquedeocho píxeles  y el cuadro
tiene nada más allá para asomar — encima 4*x la imagen *renders *`image-rendering: pixelated`, así que
la profundidad asoma bloques de píxel real más que *interpolated empaña. Ambos *bounds está **inutilizado
con la razón** — *`aria-disabled` y un *tooltip nombrando el límite, nunca una prensa que
silenciosamente  nada.

***Navigating El cuadro es un modelo  a través de cada aparato.** Cacerola: un dos-dedo *trackpad
rollo, un medio- o derecho-el botón arrastra, *`Space` aguantado con cualquier arrastrar, o la herramienta de mano. Zum:
una rueda de ratón, un *trackpad pizca, *`Ctrl`/*`Cmd` con un rollo, el *widget  *`−`/*`+`, y
*`mod+0` a apto. En un *touchscreen un sorteos de dedo — o cacerolas mientras la mano es encima — y dos
pizca de dedos y arrastrar junto. **Un *bare caso de rueda está contestado por aparato**: un rollodedos
dedos cacerolas, unos zums de muesca de la rueda.

**Dónde un caso no puede nombrar el aparato, asumir el ratón y hacer el *trackpad lo
probar.** Una ruedaderesolución alta informa una fracción de un *detent, el cual es la forma  un
*trackpad informes en el mismo eje en las mismas unidades, así que ninguna aritmética en un caso solo
les separa. La evidencia que hace es **viaje en ambas hachas inmediatamente**, el cual yendo a la deriva
los dedos producen constantemente y ninguna rueda puede producir en absoluto — leyendo el eje horizontal
*sólo* condenaría un ratón para un *nudge de su rueda de pulgar propia. La carga de prueba sienta
de este modo ronda porque las equivocaciones son medidas diferentes : un ratónerróneamenteasumido cuesta un
*trackpad un gesto antes de que se corrige, mientras un erróneamente-asumido *trackpad costes un
ratón su zum **permanentemente**, desde una rueda *emits nada aquello podría *overturn la suposición.
El avistamiento está persistido por navegador, así que un *trackpad pagas que gesto una vez. **no hay ningún
encuadre para esta** — una inferencia que es bien sin ser pedido no necesita un
control. La capa de atajo  *Navigate la sección es el  coloca esto está escrito para un usuario,
mano-escrito más que derivado, porque un gesto tiene ningún acorde para ser leído fuera.

## El leído-modo único

El *workspace abre como **espectador** siempre que el cable *withholds *`annotate` en el marco — un
*`approved` lote nadie ha empezado, un lote completado, un trabajo acabado, o un marco resuelto
dentro de un abierto un. Abriendo nunca empieza el lote: mientras  declara *`start`, la pancarta
lleva *`Start annotating`, y pulsando  es lo que  turnos la página al editor, en sitio. El modo es el
marco   propio *declaration (*`allowed_actions`), nunca la aritmética de esta página.

**Es también una transición, no sólo un estado de entrada.** Pulsando *`Finish job` turnos el
*workspace a un espectador **en colocar** — ventana misma, ninguna navegación, ningún *reload — a través de cada
marco del trabajo: la mutación invalida los marcos' *declarations y la página
*re-deriva. La prensa dice tan fuera de fuerte con una tostada, porque todo más    es una
sustracción , y una pantalla con menos encima no es una explicación.

Qué un espectador es:

- **Una superficie de explicación.** La pancarta sobre la fase dice *`Viewing only.` con la
  causa, y — cuándo el cable declara *`create_correction` — la ruta *onward:
  *`Correct this batch`. Él *renders en cada marco de un lote cerrado o un trabajo acabado,
  incluyendo excluido unos, donde el aviso excluido  *otherwise promesa un Incluir otra vez el
  cable *withholds. Tres causas, tres frases, *ranked: un lote cerrado lleva la
  ruta de corrección; un trabajo acabado se nombra y ofrece nada, porque el modelo de trabajo
  no tiene ninguna manera atrás y el lote es todavía abierto; un marco resuelto en unos puntos de lote abiertos en
  el azulejo de la reseña, donde lo puede ser regresado.
- **Ninguna región de clases.** La #panel es la región de Anotaciones  sólo, en cota llena — la
  región, su filtro, su rápido-crear y su *hotkey las placas son ausentes, no inutilizados, y
  *`C` y los dígitos  nada. *Qué puede  dibujo* no es una cuestión un espectador puede pedir.
- **Puntos destacados de selección; no anuncia.** Una forma seleccionada *renders el trazo
  de — tratamiento seleccionado 2.5 en su blanco debajo-trazo — sin agarradores y #ninguno puntos de vértice, y el cursor es el
  *default flecha en todas partes: ningún *resize palabras clave, porque no tal gesto existe. Un *polyline
  es la excepción para puntos: sus vértices llevan visibilidad grabada, así que un camino seleccionado
  les dibuja, el vacío *occluded el marcador incluido, como algo para leer más que arrastrar.
- **El raíl *renders, llevando navegación y nada más.** La mano no es una
  herramienta de dibujo —  es lo que  una persona coge cuándo el cuadro es en el lugar equivocado —
  y *navigating un lote nadie puede editar es la mayoría de qué un espectador , así que el raíl mantiene
  la mano, el escondrijo/asoma todos los  objetos, las etiquetas del marco (para  leerles) y la capa de atajo y
  pierde cada otro botón. La barra de herramienta *withholds deshacer y rehacer en un marco resuelto y les
  cae una vez el trabajo está cerrado.
- **La selección es una  estatal, reflejó en todas partes.** Una prensa en una forma lo selecciona, y los puntos destacados de fila de la
  #panel de objetos y rollos a vista. *DOM Estancias de foco con la tela,
  el cual lee sus acordes de su raíz propia.
- **Una vez el trabajo está cerrado, los verbos propios del marco van con él — y el trabajo es  no.**
  Deshace y rehacer, *Confirmar las #sello* y el aviso excluido es *Incluye otra vez* parar *rendering en
  cada marco de un lote completado o un trabajo acabado. **La puerta es el trabajo , nunca el marco**:
Un marco *meramente* resuelto dentro de un trabajo laborable mantiene deshacer y rehacer, *greyed, mientras un trabajo cerrado
  *withholds cada movimiento en cada marco igualmente, así que andando  cambia nada en la barra. La
  reseña se queda *reachable: *`complete` es el *trabajo * *declaration, y una vez acabó su botón
  lee *`Finished`, la declaración de estar que la obra es encima.
- **Totalidad de estancias de la navegación.** *`‹`, *`›`, las flechas, la galería de marco y los pasos de una pista toda
  obra, y ningún salvar-primer guardia compromete —  hay nada para salvar, y nada nunca *autosaves.
  La estancia de pistas, con cada escribir *withheld como *`Viewing only`.
- **Lee la estancia viva.** Zum, cacerola, *fullscreen, visibilidad *toggles, el filtro de objeto, y
  copiar — la carretera una caja toma a un lote de corrección — todos obran; paté y cada otro
  escribir está rechazado en el motor (*`readOnly` en la tela, *`READ_ONLY_KINDS` para el
  teclado).

## Editando *cuboids y *polylines en un escáner

Un escáner  *cuboids y *polylines está editado con las herramientas del raíl, así que orbitando nunca compite con
dibujar. **Órbita** (*`h`) es el modo de vista un escáner abre en: un a la izquierda arrastrar órbitas, un derechos o el turno arrastra cacerolas.
**Selecciona** (*`v`), ***Cuboid** y **3D *polyline** edita: un izquierdo arrastra edita, un derecho arrastrar órbitas, y un
medios arrastrar - o el turno + bien arrastra, para un *trackpad - cacerolas; la rueda zums quietos. Una herramienta de dibujo está
armada por su botón de raíl o por su clase: la lista de Clases, o el dígito de — fila del dígito *N armas el
*Nth clase el escáner puede dibujar (los que declaran *`cuboid_3d` o *`polyline_3d`), con o sin
turno, como en un cuadro.

- **Sorteo.** Con el *cuboid la herramienta y una clase eligieron, arrastra un borde de la huella en la
  tierra (la cota robusta baja del escáner a lo largo del declarado arriba): el arrastrar es la #periodo de la caja,
  y su dirección es la caja  está encabezando, así que unos inicios de caja nuevos en el *yaw del arrastrar, leído en
  el delantero del marco declarado y hachas izquierdas como cada otro *yaw. Un arrastrar más corto que el
  alcance más pequeño (5 cm) tiene ninguna dirección y dibuja nada. Entonces mover el puntero a cualquier
  lado de aquel borde para poner el ancho, a través del encabezando, y el clic o la prensa Introducen; entonces mover
  el puntero para criar la cota, y el clic o la prensa Introducen para acabar. Mientras el ancho o la
  cota está siendo puestos la pista de la barra de herramienta dice tan, y cómo para ir en, y cuándo la huella arrastra
  fines con foco fuera de la vista, movimientos de foco a él, así que Introduce continúa en del teclado. La
  clase elige lista clases únicas que declara *`cuboid_3d`; con ninguno, la herramienta está inutilizada con
  aquella razón. Un frente o carices de vista del lado a lo largo de la tierra, donde ninguna huella puede ser dibujada:
  allí la prensa de una herramienta de dibujo  nada y la pista dice para cambiar la vista.
- **Dibujar un *polyline.** Con el *polyline la herramienta y una clase eligieron, clic a lo largo de la línea; cada
  clic coloca un vértice bajo el puntero, y el último segmento sigue el puntero. Un vértice
  toma la cota del punto de escáner bajo el puntero: el punto más cercano el puntero encima
  pantalla dentro 10 *px, y entre puntos aproximadamente tan cercanos (dentro 3 *px del más cercanos), el
  más cercano el ojo, así que las tierras de vértice en la superficie en vista más que uno escondido detrás
  lo; en el superior-abajo ver aquello es el *topmost punto. Sólo la cota está tomada: las estancias
  de vértice exactamente bajo el puntero y nunca salta de lado al punto. Dónde ningún punto es
  dentro 10 *px, las caídas de vértice atrás completamente plano, en la misma cota un *cuboid
  usos de huella. Un *cuboid  la huella nunca chasquea. Introduce o un doble-el clic acaba la línea, y la evasión
  lo anula. Unas necesidades de línea al menos dos vértices que no es todos en uno colocan; acabado uno
  aquello tiene menos está rechazado y el dibujo lleva encima. La clase elige lista clases únicas que
  declara *`polyline_3d`; con ninguno, la herramienta está inutilizada con aquella razón. Mientras la herramienta está
  armada la pista  dice cómo para acabar.
- **Ajustar.** Con el seleccionar herramienta, una prensa en una caja lo selecciona y arrastra él a lo largo de la tierra;
La caja seleccionada asoma un mango en cada cara girada hacia el cámara, el cual pulsa que
  cara, y un *dashed red en su base, el cual gira su *yaw sobre el declarado arriba. Una cara en el
  lado lejano de la caja asoma ningún mango y no puede ser *grabbed a través de la caja; ronda de órbita para
   lograrlo. La cara inferior está girada hacia el cámara sólo desde abajo la caja. La
  prueba es la caja   caras propias contra el ojo: un mango delante de la caja pero detrás de otros
  puntos u otra caja es todavía dibujados y *grabbed, como nada prueba profundidad contra la nube u
  otras #sello. Los mangos y la red son un *overlay colocados por la misma proyección el editor elige
  con, y el *overlay y la acción de prueba del golpe una prueba para qué caras está ofrecida. La
  caja seleccionada lleva la barra de objeto flotante del cuadro: su clase (las clases que control un
  *cuboid, uno deshace paso), *Marco él* (*`f`, el cámara traído a él), y *Eliminar*.
- **Ajustar un *polyline.** Un clic en un *polyline  el segmento lo selecciona, y el seleccionado *polyline
  espectáculos un mango en cada vértice. Arrastrando un mango mueve que vértice bajo el puntero, en la
  cota del punto de escáner allí por la misma regla como dibujando, y en la cota propia del vértice
  donde ningún punto es cercano. Una prensa en un segmento del seleccionado *polyline inserta un vértice allí,
  en la cota del escáner bajo el puntero o más en el segmento, y lo arrastra, como uno deshace
  paso. *Alt-El clic en un vértice lo saca, nunca abajo dos vértices; *alt-clic
  *anywhere más  nada. Un traslado o arrastrar aquello dejaría cada vértice en uno coloca está
  rechazado. Elimina saca la #sello entera. Por-visibilidad de vértice no es editable en un escáner: un
  nuevo *polyline hojas él fuera, así que  se queda desconocido, y un importado *polyline mantiene su visibilidad
  declarada, con un vértice insertado grabó tan *unlabeled (*`0`).
- **La vista.** La carta de exposición, del fin del muelle de marco, aguanta la vista *preset —
  Perspectiva, Copa (*orthographic, directamente abajo, adelante arriba de la pantalla), Frente y Lado
  (*orthographic, a lo largo de la tierra) — cada cual centrado en la caja seleccionada y girado con su encabezando
  cuándo uno está seleccionado; qué los puntos están pintados por, un seleccionar donde un modo el escáner  no
  récord está inutilizado con su razón; la medida de punto; *vista de Reinicialización* (*`0`); y dos regiones la
  fase añade, cada cual cambió encima o fuera en cualquier tiempo y recordado para el espectador: la caja
Cercano-*ups y la banda de cámara. Una vista en el Superior *preset lee pulsa como el superior-abajo ve
  hace — sólo las cuatro caras de lado están ofrecidas y ninguna cota está leída.
- **Las cajas cercanas-*ups.** Una columna en la fase  derecho de tres *orthographic vistas en la caja
  seleccionada — de arriba, de detrás lo y de su dejado — cada bastante cercano a cabido lo y manteniendo
  sólo los puntos loredondean, bajo sus alcances y encabezando como cuatro escribió campos (Introduce o dejando
  un campo lo comete tan uno deshace paso, la evasión lo pone atrás; la cota crece de la tierra).
  Sin las cajas seleccionaron la columna dice *Seleccionar una caja para verlo arriba cercana*. La vista de arriba es
  el editor  propio superior-abajo vista: con Seleccionar armado  mueve la caja, pulsa sus caras de lado y
  gira su *yaw mango en la misma máquina y tienda. Visto de detrás o del lado las
  caras de lado son borde -encima, donde la máquina no ofrece ningún mango, así que aquellos dos vistas pulsan una cara o
  deslizamiento la caja con su propio arrastra, escenificado en la misma tienda y cometido encima liberar tan uno
  deshace paso. Cada cercano-arriba sigue la caja como comprometido, nunca un arrastrar en marcha.
- **Cámaras.** La banda de cámara, cuándo encima, toma la fila superior de la fase. Ningún escáner tiene enlazó los cámaras
  en esta emisión — sincronizaron *multisensor el dato es exterior él (*congelaciones de Alcance y
  *deferrals* en [el apoyo *matrix](../support-matrix.md)) — así que la banda dice *que
  Ningún cámara enlazó a este escáner*, con la razón detrás de su ⓘ.
- **Tonos.** Con la vista enfocó: Elimina saca la selección, la evasión anula un gesto o
  deja ir de la selección, Introduce acaba una cota o un *polyline, *`mod+z` / *`mod+shift+z` deshacer y rehacer,
  *`mod+s` salva, *`v` las armas Seleccionan, *`h` Órbita, *`f` marcos la selección, *`i` abre la información del
  escáner, *`g` espectáculos o esconde los escáners del trabajo, y *`?` abre o cierra la lista de atajo del escáner. Los tonos son una mesa ,
  *`SCAN_KEY_BINDINGS`: el *handler resuelve una prensa en contra lo y la lista (atajos de Teclado en el botón de ayuda del
  raíl donde  hay uno, o *`?`) *renders sus filas, así que los dos no pueden ir a la deriva; la 2D capa nunca es asomada en un escáner.
  Introduce no adelanta en un escáner, y tampoco hacer las flechas: Introduce es el editor es comete, y un
  clave aquello movió al escáner próximo *mid-edita sería un gesto perdido, así que dando un paso entre los escáners es
El muelle de marco  solo, y su *`‹` y *`›` nombre ningún tono en un escáner. Deshace y rehacer es la barra de herramienta es: un par, el cual los tonos envían demasiado.
  Mientras una #sello está siendo dibujada, deshace da un paso el borrador recula — el último vértice de un *polyline,
  la cota de una caja atrás a su ancho, su ancho a nada — y deja la historia sólo, y
  rehace  nada; durante un arrastrar ambas gota el arrastrar primero y entonces deshacer o rehacer. El ancho y la cota de
  una caja están leídos de donde el clic que les pone tierras, así que un grifo sin
  cercar antes de que  dibuja qué  señala en. Como en el 2D editor, un clic en el
  raíl, la barra de herramienta, los controles de la vista o un foco de hojas de fila de #panel en la vista: la prensa de una fila
  no toma foco, y si el foco no fue en la vista  va allí, así que Elimina leyes en
  la fila sólo seleccionó.

La #sello seleccionada y el siendo dibujado está dibujado en su color de clase en un blanco
debajo-trazo, sobre los puntos y las otras #sello, el cual los puntos dibujan más delgados en el suyo; los
bordes los escondrijos de ente propio de una caja son *dashed. Nada en el escáner está dibujado negro. Cada visible
*cuboid y 3D *polyline desgastes la etiqueta del cuadro — el chip neutro con el punto de la clase, su nombre
y el número de la #panel, en un dirigente — puso fuera por la regla propia del cuadro, así que llenó los chips
compactan a su número, subir su dirigente o ir bajo la #sello. El dirigente de una caja cumple el
superior-esquina izquierda de su alcance encima pantalla, el cual mueve *smoothly como las órbitas de vista (uno de sus esquinas propias saltaría), y un
*polyline es en su vértice más cercano el superior-izquierdo. Una #sello detrás del ojo o de la vista, un escondido
uno, uno siendo arrastrado (sus esperas de etiqueta para la gota) y el siendo dibujado tiene ninguno; la
caja seleccionada mantiene su etiqueta, y su barra mantiene clara de cada chip y dirigente en la vista por la regla del
cuadro (encima, abajo, bien, dejó; la #algo quecubremenos cuándo ninguno es libre). El cercano-*ups llevar ninguna etiqueta: cada *pane  el chip
nombra qué  asoma. Las etiquetas siguen el cámara en el marco  dibuja en, sus #puesto escritas
directamente a ellos; la página *re-*renders una etiqueta sólo cuándo qué  dice, el cual lado  cuelga encima o
qué lejos arriba de su dirigente  sienta cambios. **Un chip selecciona su #sello**, como en un cuadro: una prensa
primaria encima  selecciona la #sello siempre que el editor es *idle — con cualquier herramienta, la órbita incluida (la
prensa selecciona más que órbitas), y en un leídos-Turno de — escáner único que lo añade y el *toggle acorde
*toggling lo. Los fines de prensa allí: ninguna órbita, cacerola, sorteo, movimiento o empujón de cara inicios de un chip, la
herramienta a mano se queda armada, y la vista mantiene el teclado. Cercando un chip lo dibuja entero y
gira el cursor al puntero (las #sello de un escáner tienen ningún cercar estatal de su propio); un doble-el clic
en un chip acaba nada; unas cacerolasdeclic derecho, como *anywhere en la vista, desde las #sello de un escáner tienen
ninguna carta. Los — mangos de cara de los agarradores de la #sello seleccionada, el agarrador de encabezar, un *polyline  los vértices — están
mantenidos claros de cada chip por el diseño, y una prensa en un agarrador edita cualquier cosa flota cercana lo. *Mid-Sorteo
o *mid-arrastrar cada prensa es la vista  es. Los chips son todavía dibujados inertes: la fase pide la capa
de etiqueta qué chip su último *placement puesto bajo la prensa (*`ScanTagsHandle.chipAt`, los rectángulos
 Escribió que marco, nunca el *DOM) antes de la vista lo oye, así que la tela de la vista se queda el objetivo de la
prensa. El cercano-*ups tener ningún chip. La #panel de Anotaciones
lista cada *cuboid y *polyline; su fila selecciona la #sello, escondrijos él de la vista y elimina él
a través de la misma historia como el teclado. La región de Clases de la #panel en un escáner lista las clases un
escáner puede dibujar, dígito por dígito, y una prensa arma la herramienta de dibujo de la clase; el escondrijo del raíl-todo esconde
cada 3D #sello inmediatamente.

Un escáner es edita acción la página es una  salva plan y estado sucio con el documento de imagen: el
*autosave, cada paso entre escáners, *`mod+s` y el *unsaved-guardia de cambios todos les cubren, un *cuboid creados en la
página y ya almacenado está salvado otra vez bajo el servidor  *id, y una importación editada mantiene
su *provenance. En un escáner la barra de herramienta es deshacer y rehacer andar el escáner etiqueta' historia, por la
regla bajo *Tonos*. Cada frase en la página de un escáner nombra un escáner —
la jefa de #panel, el progreso del trabajo, la reseña y sus movimientos y trabajo de Llegada, las pancartas y
el aviso excluido — y el marco "único" a la izquierda es el marco de coordenada. Selecciona y las herramientas
de dibujo están inutilizadas, con la razón en cada y en la pista de la barra de herramienta, mientras la fuente del escáner está siendo leída, cuándo su fuente no declara ningún
marco (el servidor rechaza cada 3D escribe allí), cuándo la petición para la fuente falla, o
cuándo el escáner es abierto para ver sólo. Una petición de fuente fallada está dicha como uno: la fase
asoma la negativa con un *retry y el resumen lee *`frame unknown`, nunca que la fuente
declara ninguno; un escáner que los turnos leídos-únicos *mid-editar caídas atrás para Orbitar en el mismo *render. La órbita de controles del raíl de un
espectador y las maneras de mirar sólo.

## La fase

EL área alrededor de la ventaja es el ***`stage`** *token, nunca *`muted`, y **la fase sigue
el tema de página**: un ligero gris en la página ligera, un oscuro gris en la oscuridad un. Él nunca
cambios en su propios.  Es una función  de su propio para dos razones: el rodear turnos el
contraste percibido y color del interior de fotografía él, el cual es un coste real  en una herramienta
cuyo trabajo entero está mirando estrechamente en píxeles, así que  es un tranquilo neutro más que cualquier
superficie que pasa para ser cercano — y una fase más oscura o más ligero que la página alrededor
 haría el pantalla alguien sienta delante de para una hora leída como aplicación
diferente. Un escáner sienta en la misma fase, y sus puntos y la leyenda siguen el mismo
tema (*La vista de escáner* en [*`DESIGN.md`](../../../DESIGN.md)).

 se tiene que quedar *distinguishable del fondo de página así como de la imagen: una ventaja
con bordes blancos tiene que asomar donde  acaba. El *e2e *suite afirma el vacío de contraste en la
página ligera más que el *hex; la página oscura está aguantada por el visual *baselines. *`stage` Es un
*VisionSet-concreto semántico *token y está grabado como tal en [*`DESIGN.md`](../../../DESIGN.md).

## La capa de profundidad

**Un mapa de profundidad es una capa para mirar  en el cuadro a través de, nunca una herramienta.**  Está medido, no dibujado
a mano ([el *decision](../architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md)),
así que el editor tiene ninguna herramienta de profundidad y nada en la capa es un objetivo: el *pane se queda el superficie
de entrada.

- **El botón de profundidad del muelle abre su carta**: un *cambio* de Profundidad (*Espectáculo el mapa de profundidad*) y una
  *Opacidad* *slider, 10–100% en pasos de 5, 70% para empezar con. Ambos son el trabajo  es, así que  aguantan
  de uno enmarca al próximo. Las muestras están leídas sólo una vez la capa está cambiado encima.
- **La capa sienta en la verja de píxel de la ventaja**: una tela en la medida propia del mapa dentro de la fase es
  transforma, sobre el cuadro y bajo cada #sello, más cercano-vecino en cada zum así que un
  píxel medido nunca es *blended con un *unmeasured un. No añade ninguna fase *CSS variable, y
  la opacidad es una moda  que *repaints nada. Un mapa cuya medida no es la ventaja es no es dibujado,
  y dice tan.
- **La profundidad válida es *viridis**, *perceptually uniforme y legible con el color común-deficiencias
  de visión, oscuridad cercana a luz lejana, lineal entre el descriptor  mínimo y máximo sobre
  píxeles válidos — la gama es el servidor  es, nunca *recomputed aquí, y nada es *clipped.
- **Ninguna medida es una escotilla gris **, un color *viridis nunca toma, claro entre sus líneas; un
  píxelnofinito nunca introduce la rampa.
- **La leyenda, en la fase  inferior-izquierdo mientras la capa está asomada**, es la rampa dibujada de la misma
   mesa como la capa con sus dos fines en metros (*1.50 *m*, *12.3 *m*), el mapeo
  (*Lineal *· gama llena de píxeles válidos*), la escotilla *swatch nombrado *Ninguna medida*, la fuente
  cuándo el mapa nombra uno, *Estimado por un modelo, no medido.* Cuándo el origen del mapa es
  *`estimated`, y un *info *glyph aquello dice la unidad y el eje: metros a lo largo del delantero del
  cámara (*z) eje, no a lo largo del rayo de cada píxel; no relativo, no
  *inverse, no una imagen de color. Un mapa sin píxel válido dice *Ningún píxel en este mapa lleva una
  medida.* En el sitio y los sorteos de la rampa sólo la escotilla.
- **El *readout** es la última línea de la leyenda: el píxel de ventaja bajo el puntero y su profundidad —
  **x 64, *y 200 *· 2.00 *m*, o **· ninguna medida* — leída del descodificó muestras en el píxel que
  contiene el puntero, en cualquier zum. Del cuadro  pide para ser señalado en él. Mientras las
  muestras cargan  dice tan, y un rechazó leído es una frase en su sitio.

## El *rotated caja

Una clase que declara *`obb` coge el ***rotated herramienta** de caja (la caja *glyph, girado), derivado de la
clase como cada otra herramienta. Un arrastrar sorteos un axiales-rectángulo alineado, almacenado en ángulo 0 en su
ortografía canónica - un alto arrastra está almacenado como la caja ancha giró un barrio, *`width >= height` en
*`-pi/2` (ve [*annotations](../annotations.md#a-rotated-box-is-a-centre-a-size-and-an-angle)); un
clic demasiado corto de ser un arrastrar dibuja nada. Seleccionado,  ofrece:

- **Ocho agarradores en su marco girado propio**, las cuatro esquinas y el cuatro lado *midpoints. Un agarrador
  aguanta la esquina opuesta o lado todavía, dedos la caja cuándo arrastrada pasado lo, y nunca deja una
  caída de lado bajo el mínimo de la herramienta de caja; el *resize turno de cursores con la caja;
- **un agarrador de rotación de la ronda** en una raíz 24 píxeles de pantalla allende *whichever el lado afronta más arriba encima
  pantalla, así que  se queda por encima de la caja aun así  está deletreado;  gira la caja sobre su centro por
  el ángulo las porras de puntero (*`grab`, *`grabbing` mientras torneado);
- **su ente**, el cual lo mueve; el centro está continuado la ventaja , así que la caja siempre lo cumple.

Mientras un arrastrar es en marcha la caja mantiene sus valores crudos, así que un agarrador nunca salta lados *mid-gesto;
la emisión comete la ortografía canónica, la evasión restaura la caja como  era, cada gesto es uno
deshace paso, y la copia y el paté llevan le gusta una caja. Él *renders como sus cuatro bordes, un esbozo cerrado
en el color de clase.

## Forma *rendering

Una clase-regla de color compartida por la tela, la #panel de lado *swatches, y las placas
de clase en otro lugar en la aplicación: *`classColor` en *`frontend/annotator/src/adapters/react/paint.ts`. *`ui-core`
**Lo importa**; nada *respells lo.

- Una clase **con un *schema el color** lo utiliza. Llena es el mismo color en una opacidad la forma
  aplica — la alfa nunca es cocida en, porque el *kernel acepta cualquier *CSS ortografía de color.
- Una clase **sin una** cae atrás a un determinista *FNV-1un *hash del nombre →
  *`hsl(hash % 360 72% 58%)` — establo por clase, por sesión, por máquina, sin paleta
  *prop a hilo abajo.
- Un control que sólo puede tomar *`#rrggbb` — *`<input type="color">` en el *schema el editor —
  asoma la misma respuesta **convertida**, nunca un sustituto. *`hexColor` En
  *`frontend/ui-core/src/palette.ts` cambios la notación y nada más;  regresa
  *`null` para un *CSS deletreándolo no puede convertir, y la visita asoma un neutro para aquel caso
  sólo.
- Forma *metrics, todo en píxeles de pantalla: trazo 1.5, 2 bajo el puntero (su forma o su
  chip), 3 selección — seleccionada es un peso , nunca un segundo *hue — la ronda une; el interior es
  el color de clase  en 14%, 20% bajo el puntero, 22% seleccionó; la línea de una ruta es el color
  de clase en 85%, la totalidad cuándo caliente o seleccionó. Unos estands de forma seleccionados en un blanco delgado debajo-trazo
  (1.5 cualquier lado, 90%). **Nada dibujado en el cuadro es negro** — no oscuro debajo-trazo,
  *halo, esbozo o sombra en una forma, un agarrador, una etiqueta o un punto puntual. Los agarradores son ronda : puntos
  blancos de 9 *ringed 1.75 en el color de clase, en exactamente las ocho #puesto las medidas de
  prueba del golpe, más el agarrador de rotación en su raíz para un *rotated caja; vértices *render mientras
  seleccionados o mientras la forma es un preestreno de sugerencia , radio 3.5, el mismo punto blanco y
  red. El agarrador o el vértice bajo el puntero crece, *ringed en el color propio de la forma.
- **Cada objeto dibujado lleva una etiqueta de nombre** (*`ShapeTags` — una #sello en la tela, no las etiquetas de clasificación de
  un marco): un chip neutro que flotadores por encima de la forma, ligado a su superior-esquina
  izquierda (el vértice más cercano lo, para cualquier cosa con vértices) por un dirigente. El chip es el
  *popover  superficie y tinta, así que  lee igual en una fotografía oscura y un brillante uno en
  cualquier tema: 20*px alto, plenamente ronda, 11*px / 500, una clase-punto de color (8*px), la clase, y
  el número del objeto en *muted cifras tabulares — el número propio de la #panel, orden de sorteo sobre el
  marco entero, así que escondiendo una forma *renumbers nada. Su 1*px el borde es el color de clase  en
  55%, totalidad mientras el objeto está cercado o seleccionó. El dirigente es 1*px del color de clase
En 80% (la totalidad cuándo cercada o seleccionado), al menos 8*px mucho tiempo, ascendiendo directamente al punto,
  y fines en la esquina en un 7*px clase-punto de color *ringed en blanco. Ninguna sombra, ningún borde oscuro,
  y nada encima  mueve: cerca y la selección cambia un color inmediatamente. Dónde chips
  *collide el más tardíos un derrumbamientos a su número en la misma #algo, entonces sube su dirigente un
  chip-remar a la vez (hasta tres filas; unas carreras de dirigente detrás de cualquier chip  pasa, desde cada
  dirigente está dibujado bajo cada chip), y sólo entonces cuelga bajo la forma de su
  inferior-esquina izquierda — y sólo dónde aquella #algo cubre **no otra forma**: un chip en la caja de un
  vecino lee como el nombre del vecino. Con en ninguna parte gratis  toma su esquina
  colapsó, sobre otro chip, más que dejar una forma *unnamed. Cercano el borde superior del marco
   va bajo la forma;  está mantenido dentro del borde derecho del marco mientras su dirigente todavía
  cumple la esquina. La forma seleccionada y la propuesta enfocada alegan sus #algo primero. Un
  proyectado el chip de 3D #sello dice *`3D` y lleva una cerradura, sin número (la #panel lista
  ninguno para él).
- **Un chip selecciona su objeto** (*`chipAt`). Una prensa encima  es una prensa  en el nombre de su forma:
   selecciona el turno — de objeto lo añade, el *toggle acorde *toggles lo, como en el ente — y va
  no más lejano, así que ningún sorteo, movimiento o *resize nunca inicios de un chip, cualquier herramienta está armada, y
  un leído-el marco único selecciona también. Cercando un chip está cercando su forma (las luces de forma, la
  totalidad de sorteos del chip, el cursor es el puntero ), un derecho-el clic abre la carta de la forma, y un
  doble-el clic en un chip inserta ningún vértice a un borde debajo lo. Los chips son ver-a través de mientras
  la mano es arriba, *mid-sorteo (el vértice próximo de un polígono puede aterrizar donde unos flotadores de chip, y el
  vértice gana) y mientras un sugerir la sesión es abierta (una prensa es un punto puntual ); una propuesta es
  y un proyectado los chips de 3D #sello seleccionan nada. **El chip es todavía dibujado inerte** —
  *`pointer-events: none`, *`aria-hidden`, ningún control: el *pane golpe-pruebas los chips del mismo
  plan puro los sorteos de capa de la etiqueta (*`tagPlan`), así que el objetivo de la prensa es el *pane, el cual ningún cometer
  saca, y los focos gobiernan las capas inertes existen para los controles sin cambios. El teclado nunca
  tierras en un chip; las filas de la #panel dicen las mismas cosas con sus controles.
- **Lo que unos costes de etiqueta.** Las etiquetas son HTML  colocados en coordenadas de ventaja dentro de la fase es
Transforma y dibujado en medida de pantalla por *`--vs-tag-scale` (el *inverse zum la fase
  publica con sus trazos), así que una etiqueta  *props nunca mencionar el zum; el diseño está corrido en
  el zum redondeó abajo a un paso de √2 (*`layoutZoom`), así que una muesca de rueda dentro de un paso cuesta
  las etiquetas nada y un paso cruzaron *re-les pone fuera una vez, reescribiendo sólo las etiquetas cuya
  decisión cambió. La tela hace que plan una vez y ambos sorteos y golpe-pruebas de él, así que
  un puntero-el movimiento no hace ningún diseño; cerca reescribe sólo los dos chips  mueve entre. Las esperas de etiqueta de una
  forma arrastrada para la gota.
- **Un proyectado 3D caja** dibuja los bordes sus escondrijos de ente propios del cámara *dashed, el
  *occluded-patrón corrido, y el sólido de resto.

**El preestreno de sugerencia es un tercer estado visual , no una forma marcada seleccionó.** La selección
lleva la fila de #panel, el eliminar clave y el teclado gobierna una propuesta no tiene que tener. Sus
vértices son arriba del tiempo entero es encima pantalla, *undecimated en cada cambio de tolerancia, porque
dónde la precisión estuvo obtenida o perdido *es* lo que el control de tolerancia es aproximadamente. Su esbozo es
*dashed (5 encima, 3 fuera) sobre un *faint llenar (6%, 14% para el candidato en foco) y una anotación
aceptada es es sólido, el cual es qué dice propuesto de comprometido en una mirada; su chip es
un objeto   chip con ✦ para el punto, la clase y la confianza pintada por *tier, su
borde y dirigente *dashed — sólido para el candidato en foco. Una propuesta débil (abajo 50%) lee más débil antes de su número está leído: pizca más a escasa
en un trazo más ligero, y un *fainter etiqueta. Un candidato de detección dejó fuera del aceptar está dibujado
tan excluido más que meramente *fainter — cuatro señales, porque la opacidad sólo leída casi tan
sólido sobre una fotografía: un esbozo salpicado, una escotilla de blanco y clase-rayas de color en
sitio de su llenar (así que  lee sobre un oscuro o una fotografía brillante, sin negro), la forma
entera en fuerza media con sus vértices *muted más allá, y *`left out` en su etiqueta.

**Un *occluded tramo de un *polyline es *dashed, con un patrón de su propio.** Un segmento es
*occluded cuándo cualquiera de sus vértices está grabado *occluded, así que la línea lee escondida del
vértice escondido *onward; consecutivo *occluded los segmentos dibujan tan uno corrido, y el sólido y *dashed
las carreras comparten su vértice de unir. La pizca es corta y ampliamente espació — uno acaricia encima, tres
fuera (1.5 y 4.5, en píxeles de pantalla) — así que  está dicho aparte del preestreno de dibujo  *`6 4` y una sugerencia  *`5 3`. Un
*`unlabeled` sorteos de vértice como un visibles un. Mientras el camino está seleccionado un *occluded el vértice es
vacío, su esbozo *dashed. Un *polyline con nada *occluded es uno línea sólida, exactamente tan
antes.

**El cursor promete el resultado común, no el raro un.** En Seleccionar modo, cercando una
forma — su ente, su banda de borde, o un vértice — es la flecha sencilla : una prensa allí *selecciona*,
y sólo acaece un movimiento si el puntero entonces viajes. Qué informes qué forma una prensa tomaría
 es el cercar **punto destacado**, no el cursor. El cuatro-flecha *`move` parece sólo mientras un
arrastrar es de hecho en vuelo, y el direccional *resize palabras clave sólo en los agarradores de
una caja seleccionada, donde  nombran un axiales la flecha puede no.

**Los nombres de etiqueta; no esconde el cuadro.** Cada objeto lleva un así que un marco puede ser
leído sin la #panel, y el diseño es qué mantiene cuarenta de ellos de esconder la ventaja:
un chip llenado da manera a su número, entonces sube su dirigente, y va bajo su forma
única donde aquello cubre no otra forma, más que cubrir un vecino  @subject.

**La obra de un modelo está marcada; una persona es no es.** *`provenance: "model"` Gana los @sparkle
*glyph en el lado-el estado de fila de #panel — asomado allí a no ser que una marca más urgente (un valor desaparecido,
escondido) toma el #hueco — y el nombre accesible del estado y *tooltip siempre llevar la reclamación
en palabras con el llenos *`model_ref`. Aquel *glyph es el *único* *provenance marca en la fila, y  es un
botón :  abre un 300*px *popover (*`ModelDetails`) junto a la #panel, sobre la fase, aquello dice cómo
el modelo hizo la #sello, como el récord almacenado tiene él - modelo, revisión, tarea, clase puntual y
*runtime, cada campo la lectura vacía izquierda récord **No grabado** - o, para una #sello sin
récord en absoluto, el *`model_ref` y **No grabado**; nada está inferido del nombre del modelo.
El nombre del modelo envuelve, una revisiónde40 caracteres lee como su primer siete, y ambas copia en lleno.
La fila  *`⋯` la carta abre el mismo *popover (*detalles de Modelo*), el cual es la manera  en cuándo una marca
más urgente tiene la #hueco; una máscara es y una pose está *Hecha por* la línea tiene el mismo botón. Seleccionando una
#sello nunca lo abre. Movimientos inaugurales el teclado al *popover; Evasión o una prensa exterior
cierra sólo lo, y el teclado vuelve a qué lo tuvo. Una sugerencia aceptada de una conexión almacenada está salvada con
aquella conexión y la clase puntual (*`point_suggest` para un clic, *`text_detect` para Detectar todo),
así que el servidor lo graba; un modelo de navegador no ha almacenado la conexión y sus #sello graban ninguno. Nunca pintar color — de clase sola es ya dato de usuario y puede no también significar
*provenance. **La ausencia es el caso humano **: ninguna "placa" manual, ninguna marca en la ruta común,
porque la fila un *reviewer ve mil tiempo es el  aquello se tiene que quedar tranquilo. *`import`
*provenance Es *unmarked hasta que  hay un *importer cuya marca significaría algo.

**Confianza *renders en el preestreno de sugerencia vivo — su etiqueta y su barra de reseña — y en ninguna parte más en el editor.** El
número dice alguien si para aceptar una propuesta; una vez aceptado, la forma es una #sello
como cualquier otro y el marcador es decoración  en cada lectura subsiguiente de él. No es
*discarded — *`confidence` y *`model_ref` está almacenado sin cambios — y su casa es la reseña  de #sello
de modelo, donde una superficie que lo asoma también tiene que nombrar *qué  mide*: un punto-marcador
de máscara apuntada y la afinidad puntual de una detección es cantidades diferentes en balanza diferente
y no puede ser *pooled, *thresholded u ordenado junto. **Dónde  está asomado,  tiene uno
deletreando, y aquello es porcentaje entero **: *`confidencePercent` en
*`frontend/annotator/src/adapters/react/paint.ts` — quienquiera asoma el número lo importa,
porque dos notaciones para una cantidad es un número que discrepa con él. Un *`null`
la confianza lee tan ausente — nunca tan *`0`, nunca como marcador bajo.
