# Producto *UI principios

Uso estas reglas cuándo diseñando *VisionSet pantallas para explorar dato, *authoring #sello, y
controlando obra. [Diseño.*md](../../../DESIGN.md) Define la fundación visual, incluyendo
tipo, color, espaciando, moción, y accesibilidad.

Ve [*Navigation](navigation.md), [La anotación *workspace](annotator.md), y
[El navegador *client](../ui.md) para pantalla-detalles concretos.

## Principios

***Desktop Primero.** *VisionSet Es una herramienta profesional utilizada en *desktop y pantallas de portátil, así que
 una pantalla está diseñada para un ancho, ventana de paisaje primero y hecho para degradar de allí. Una
 superficie aquello ha *panes - controles junto a un preestreno, una lista junto a su detalle - usos el
 ancho  está dado:  ensancha hasta la medida útil de su contenido en vez de parar en un
 cómodo-para-un-columna de teléfono, y  pasa la cota en el ser de cosa obró encima
 más que en margen vacío. Las pastillas en paisaje mantienen cada función, en menos columnas;
 el diseño *stacks por el ancho propio de la superficie (una consulta de envase) más que por adivinar un
 aparato. Un teléfono no es un objetivo: nada puede romper encima uno, pero no *desktop el diseño da
 arriba de espacial, densidad o una segunda columna para  adaptarlo.

1. **Dato primero.** *VisionSet Es un *dataset herramienta, y cada proyecto-pantalla de nivel emerge cuentas
   de — dato real, distribuciones, muestras — antes de que configuración. La prueba: si una pantalla
   *render *identically para un proyecto vacío y un 100*k-imagen un,  es mal. Un *schema
   el editor es el mismo documento  cualquier manera, el cual es por qué él no puede ser la cara de un proyecto.
2. **Densidad sobre *whitespace, en superficies de datos.** Nuestros usuarios son #ML ingenieros  y
   profesionales *annotators obrando con ontologías grandes — una ontologíadecincuenta clases es
   normal. Prefiere listas compactas, mesas y diseñosdedos #panel a *spacious formasdecolumna
   sola. Esto no autoriza llenando:  autoriza asomar más de la cosa el usuario
   vino para.
3. **Acción-adelante.** Cada pantalla importante contesta "qué  yo  luego?" Con uno acción
   primaria clara. En una página de proyecto que la acción está anotando, nunca configuración.
4. **Nunca inutilizar sin explicación.** Un control tampoco se queda habilitado y respuestas con un
   mensaje, o  lleva una explicación adyacente de qué lo habilitaría, o no es
   *rendered en absoluto. Un *bare el botón gris discapacitado está prohibido — él  es una cuestión los
   residuos de interfaz para contestar. El corolario corre la otra manera también: un control que existe
   sólo porque un *callback podría llegar *renders nada cuando el *callback es ausente, más que
    un botón muerto.
5. **Las acciones destructivas declaran su radio de explosión.** Un diálogo de confirmación nombra qué será
    destruido, contó: *"Elimina la clase y 4,372 anotaciones a través de 3 versiones."* Un
   diálogo que pide "eres seguro?" Sin decir qué sí los costes es un golpe de velocidad , no una
   confirmación. Dónde la cuenta no puede ser obtenida con exactitud, la acción no embarca
   con un diálogo que suposiciones.
6. **Los estados vacíos invitan.** Un estado vacío nombra el espacio, explica él en uno tacha, y
   ofrece la acción útil próxima con un verbo-primera #sello — "Añade vuestras primeras imágenes para ver
   *stats aquí", nunca un *bare "Ningún elemento". Una sección con nada en él es *otherwise no
   *rendered en absoluto: no un *placeholder, no una disculpa.

## Estado *semantics

La fundación visual define las familias de estado y prohíbe color-estado único
([*`DESIGN.md`](../../../DESIGN.md)); esto es el producto   mapeo autoritario. Un estado
elige un *intent, nunca un color, y  hay **un producto de mapeo-ancho**:

| Estados | familiares |
| --- | --- |
| *`success` | Hechos, resueltos, tuvo éxito — *`annotated`, *`accepted`, lote *`completed`, *ingest *`completed`, exportación *`succeeded` |
| *`warning` | Esperando en una persona — *`review_pending` |
| *`error` | Fallado — *ingest *`failed`, exportación *`failed`, una lima corrupta, una negativa |
| neutra | Nada ha pasado, o una decisión estuvo tomada y nada es mal — *`unannotated`, *`skipped`, lote *`draft`, exportación *`queued`/*`cancelled` |
| *`info` | la obra es en lote — de vuelo *`in_annotation`, *ingest *`running`, exportación *`running` |

Tres reglas siguen, y cada cual era un defecto real  antes de que  era una regla :

1. ***`error` *styling Es para errores sólo.** Un *`skipped` marco y un *`cancelled` la exportación es
   *decisiones *; pintándoles rojo dice alguien quién escogió un resultado que lo fue mal.
2. ***`warning` Medio una cosa: algo está esperando en una persona.** No es "en
   obra" — de progreso en vuelo es el estado de mayoría sano, y pintando la mayoría
   el ámbar estatal hace una lista de la obra normal leída como lista de problemas.
3. **"Acabado" tiene uno pinta.** Un lote completado y un completado *ingest la carrera es el mismo
   hecho  aproximadamente dos sustantivos y leídos igual.

**La palabra siempre paseos con el color.** La placa lleva su #sello, el punto lleva la
palabra junto a él, y donde un punto no tiene ninguna sala el nombre accesible y el *tooltip llevarlo
(*`● annotated · Saved`). El por-punto de ventaja también lleva un segundo no-canal de color —
*`filled` / *`ring` / *`hollow` / *`muted` dice qué lejos a lo largo de un marco es — tan el vocabulario
sobrevive una pantalla monocroma.

La ortografía sola para el por-estados de ventaja es
*`frontend/ui-core/src/screens/batchState.ts` (*`PROGRESS_TONE`, *`progressDotClass`,
*`progressCellClass`). Cada otra familia escribe su mapa pequeño propio junto a sus #sello propias,
escritos contra el compartidos *`BadgeTone` unión — así que un tono nuevo es un compilar error más que un
*diff nadie nota.

## Números

- *Stat Los valores utilizan **cifras tabulares**, así que un número que las actualizaciones no mueve los
  junto a él.
- Cuentas ≥ 1000 lleva *locale-miles conscientes *separators, a través de uno compartió *helper —
  *`6431` y *`6,431` en la misma pantalla es cómo una llamada-decisión de sitio va mal.
- Tiempo relativo debajo 7 días (*`2d ago`), absolutos más allá (*`Jan 14, 2026`).
- Un porcentaje derivado de un denominador de cero es *`0`, nunca *`NaN` y nunca escondido.

## Cargando y *async obra

La retroalimentación general *baseline (umbrales, visibilidad mínima, prosa para esperas largas) es en
[*`DESIGN.md`](../../../DESIGN.md). Dos reglas de producto sientan arriba de él:

- **Progreso indeterminado *renders tan prosa, nunca como barra.** Una pista vacía lee como
  *0%* — una mentira en el caso donde la verdad es "esto  está yendo, y nadie puede decir qué
  lejos". Una carrera cuyo total es desconocido coge una frase; la barra parece cuándo  hay una
  fracción para dibujar.
- **Un umbral que escondrijos una evidencia de necesidades estatal que el estado ocurre**, medido en una
  máquina real más que discutido de percepción. Un retraso que suprime nada compra un
  segundo estado para mantener.

## Listas y filtrando

Cualquier lista que puede superar ~20 filas lleva una entrada de filtro. Filtrando es cliente-lado e
instante, empareja un caso de subcadena del nombre-*insensitively, y nunca esconde la cuenta de qué
 filtró fuera.

### Una lista filtrada por qué sus elementos habilitan

Dónde los elementos de una lista son cosas una persona configura de modo que *algo más* acaece
posible, cada elemento dice qué capacidades  habilita, en las palabras de un usuario, y la lista está
filtrada más que *sectioned — una elección por dimensión los elementos varían encima, cada cual en
**Todo** hasta que alguien escoge, combinado así que un elemento está asomado sólo mientras  contesta cada
elección. Un elemento que habilita dos capacidades es un elemento , no dos copias. La página de Modelos es el
espécimen . Cuatro reglas lohacen sinceras:

- **Los valores provienen el vocabulario propio del dato**, nunca de un cliente-lectura de lado de
  qué un elemento es. En Modelos que es *`capabilities`, el cual el servidor deriva de los pesos del
  modelo, y *`origin`, el cual los récords de servidor.
- **Unas ofertas de filtro sólo qué es en la página, y no es ofrecido en absoluto hasta que  hay una
  elección para hacer.** Las opciones son los valores distintos  los elementos llevan; una dimensión en qué
  cada elemento acuerda es *withheld, porque un *dropdown cuya cada elección asoma los mismos elementos
  es principio  4  el control muerto que lleva una #sello más amistosa. El conjunto de filtros encima la pantalla es
  por tanto un hecho sobre el dato, derivado en cada *render.
- **Nada declaró es invisible.** Un valor la complexión no tiene ninguna copia para está ofrecido crudo y
  asomado crudo en el elemento, y un elemento que declara ninguna capacidad en absoluto todavía parece debajo **Todo**.
  Un elemento ningún filtro logra es un elemento nadie puede obrar encima.
- **Un *emptied el resultado declara el hecho e invita nada.** Cada elección encima la oferta es una  algunas
  respuestas de elemento, así que qué dejados nada es la combinación ; la página dice *nada aquí
  partidos*, mantiene la cuenta de qué  escondió, y ofrece **Claro**. Las estancias
  de acción dominante de la vista en el encabezamiento.

Un filtro de texto que cruza tal lista angosta lo que el espectáculo de filtros, y está aguantado al mismo
*emptied-regla de resultado.

## Tabuladores

Una forma de tabulador, producto-ancho (el *`Tabs` primitivo de *`@robomous/ui-core`): una fila en un
lleno-ancho *hairline; el tabulador activo lleva un 2*px regla de acento que sienta en aquel *hairline más
*foreground texto; un *inactive el tabulador no lleva ningún borde, ningún llenar y ninguna sombra, y coge un
sutil llena encima cercar o foco. El *inactive el tabulador mantiene el mismo 2*px borde en *`transparent`,
así que seleccionando un no mueve la fila.  hay intencionadamente **ningún golpe de peso extra** en
el color de — tabulador activo y la regla ya lollevan, y una segunda señal *reflows la
fila  *metrics para nada.

**El espacio entre una barra de tabulador y su contenido pertenece al primitivo  #hueco de contenido, y
a nada más** — uno *declaration, y un consumidor no tiene que añadir un vacío de su propio. El
primitivo lo posee porque aquello es la dirección  nadie puede olvidar.  Sabe dos valores: el
*segmented el cambio mantiene *Nova  8*px, y un *`line` navegación — de barra sobre el contenido de una página, como en
la #tira del proyecto bajo *`lg` — toma la unidad de diseño, 16*px.
Afirmado por medida más que por una serie de clase.

Ninguna #panel repite el nombre de su tabulador propio como encabezar: el tabulador ya etiqueta la #panel, así que un
encabezando diciendo la misma palabra es un tartamudeo  para un lector y para un lector de pantalla ambos. El
 la excepción es una barra de tabulador  que es el estrecho-*viewport forma de la sección *toolbar — las secciones de un
proyecto bajo *`lg` — donde cada sección es una página  con su propio *`h1`, y la
#tira es cómo el *toolbar angosta más que un conjunto de #panel.

## Reglas de pantalla

### Casa

**No montado por el *standalone aplicación.** La ruta de Casa estuvo sacada: *`/` redirige a la lista de proyecto, y el raíl lleva ninguna entrada de Casa. *`HomeScreen` Y *`GET /home` todavía existir (un reutilizable *`ui-core` pantalla y su *API leído), y lo que sigue les describe para un anfitrión aquello lo monta.

La casa es el *workspace  página de frente y contesta una cuestión diferente de una lista: una lista
contesta *qué existe*; la casa contesta **qué está esperando encima me, y donde   llevo en** —
qué proyecto no solo puede contestar.  Lleva nada proyecta-*scoped; cada fila es un
puntero , y pulsando  va a la pantalla que posee la cosa.

- **Dos estados.** Un *workspace sin proyectos *renders una invitación y nada más — un
  titular, una línea de ente, el dominante **Crea acción** de Proyecto, y tres cartas tranquilas
  que nombran el ciclo (*ingest, anota, emisión) sin controles encima les. Una vez un proyecto
  existe este estatal nunca regresos, y el salpicadero *renders con ceros reales *wherever los
  números son sinceramente cero.
- **Una sección con nada en no es *rendered** — ausente, no un *placeholder. El *stat
  las cartas son la excepción deliberada : una cuenta de cero es una medida, y cartas que vino
  y fue haría el aparte salto en cada visita.
- **El *resume la carta** nombra un proyecto, un lote, una cuenta en cifras tabulares, y un cuadro del
   marco  abriría.  Aguanta la acción dominante de la vista.  Es *ranked por cuándo
  alguien último obrado el lote; lotes sin fila de obra grabada detrás de cada lote
  que tiene algunos, ordenados entre ellos por progreso.
- **La #sello es queaguantacarga, y el cable lo elige.** La carta *renders uno de tres
  promesas: **Continúa Anotar** (un marco nadie ha juzgado), **Anotaciones de Reseña**
  (el marcaje hecho, enmarca esperar en un *reviewer), **Lote Abierto** (nada para abrir en el
  editor). El primeros dos van al editor, el tercio a la #panel del lote en la visión general del proyecto — un botón que alega un
  marco que no existe aterrizaría a algún lugar vacío. Cuál aplica está decidido por el
  *kernel y llevado en la respuesta, porque un juicio deletreó una vez en el *kernel y
  otra vez en el navegador es uno  aquellos drifts.
- **Filas de atención** son una  tacha cada cual: un holding de lote enmarca aguardar reseña, un holding
  de lote enmarca un modelo *labeled y nadie ha leído, un trabajo de fondo fallado, un corriendo
  trabajo de fondo. Las dos filas de lote no tienen que leer el mismo — las primeras esperas en un
  **reviewer*, el segundo en un **annotator* — y un holding de lote tanto coge ambas filas, desde entonces
  uno tacha no puede pedir dos personas. Cualquier fila de lote abre la #panel del lote en la visión general del
   proyecto, donde sus trabajos son y cada cual abre en el editor. Unos enlaces de fila del trabajo en ninguna parte y dice tan por no
  siendo un enlace — ninguna pantalla asoma un trabajo de fondo, e inventando un destino sería
  principio  4  botón muerto con una #sello más amistosa.
- **La actividad** es una proyección  sobre *timestamps que ya existir, nunca un registro de caso,
*capped Sobre ocho y más nuevo primero. La copia tiene que no *overstate lo que un *timestamp
  récords: un *ingest la fila informa *el último dato que llegado*, no un acabado de carrera, y un
  *schema la fila informa un ser de versión creó, porque qué versión es activa está derivado.
- **La acción dominante sigue el estado.** Primeras ofertas de carrera Crean Proyecto. Un *workspace
  con a algún lugar para llevar en ofertas *whichever acción el *resume la carta resolvió a, y pasos de Proyecto Nuevos propios del
  encabezamiento atrás a un tratamiento secundario detrás lo. Sólo un *workspace
  con nada abre en absoluto — cada lote acabó, nada esperando en un *reviewer — ofertas
  Proyecto Nuevo como la acción dominante. El primer-correr *CTA abre el mismo diálogo el botón de la lista
  de proyecto abre, más que *navigating a la pantalla que lo lleva: un botón
  etiquetó *Crear Proyecto* que sólo movido a algún lugar más prometería una acción no actúa
  .

### Superficies de proyecto

La vista de proyecto es la cara  de un proyecto, y principio 1 es la regla  existe para mantener.

**La identidad del proyecto es el tabuladordeproyecto abierto** ([navegación.*md](navigation.md),
*Dentro de un proyecto*): el tabulador nombra el proyecto, así que una sección abre directamente en su título propio
sin línea de ceja encima lo. **Un chip sin datos está omitido, nunca *rendered como
*placeholder** — inventando un campo para llenar un chip, o *rendering *`Unknown`, es la "Ninguna
descripción." Equivocación con un borde alrededor lo; el *schema versión, para uno, lee en la* carta de Anotaciones de *la
Visión general como *`schema v4` y como *`no schema yet` cuándo  hay ninguno. Los
espectáculos de descripción encima Visión general sólo, bajo su *meta línea, **si  hay un** — si no, *render *nada*, porque "Ninguna
descripción." Pasa una línea que dice alguien sobre un campo más que sobre su
proyecto. El encabezamiento de cada sección lleva uno frase sencilla bajo su título; cuánto dato
los controles de proyecto es la Visión general   *número* de Ventajas y el total propio de la sección de Ventajas, no
un chip.

La navegación lleva lo que la sección abierta es aproximadamente, y la carta de desbordamiento (*`⋯`) para el
resto; el encabezamiento propio de cada sección lleva que las acciones de la sección como *`secondary`,
bien-alineó. La Visión general es el  coloca las acciones sientan en la página en cambio: los lotes
no tienen ninguna sección de su propio, tan lo que leyes encima les sienta sobre la mesa de Lotes, junto a los
lotes  obra en — el proyecto-Coche ancho-#sello, como tachar mientras las imágenes están esperando y como un
icono en su fila de herramienta una vez que la línea está puesta fuera, y en el fin de la banda **Añade imágenes** y
**Anotar** ([navegación.*md](navigation.md), *Dos salpicaderos*). En la Visión general la acción
dominante es **Anota**, porque principio 3 pide lo que el usuario vino para hacer y la respuesta nunca
es "rebautizar esto".

**Anota tiene tres formas, y el coste de la elección sigue la ambigüedad.** Sin
el lote abre para la anotación allí es en ninguna parte para enviar cualquiera, así que el botón es principio —
ausente  4, más que un control discapacitado que nunca dice qué lo habilitaría. Añade las imágenes
se queda *reachable junto a él como tranquilo *`ghost` botón de icono, antes de que él en el fin de la banda — una
manera a él por sección: la banda en la Visión general (la primera entrada del desbordamiento mientras la banda
no puede ser dibujada, y el enlace de su primer paso mientras el proyecto no tiene ninguna imagen), la barra
en Imágenes, el desbordamiento en Clases y *Dataset. Con exactamente uno,  salta directamente allí — al un trabajo de aquel lote donde lo
ha exactamente uno, y a su #panel para elegir un trabajo *otherwise, desde un lote cortado a varios es
una segunda elección nadie ha hecho todavía. Con dos o más
 lee *`Annotate ▾` y abre una carta de aquellos lotes, cada fila que lleva el nombre de lote, su
cuenta restante, y el *schema versión  está clavado a. El galón no es decoración: un
botón que abre una elección no tiene que ser *shaped gusta uno aquellos saltos. La versión clavada gana
su sitio porque qué lote  eliges decide qué *schema  anotas debajo. Nunca un
silencioso *default, y nunca uno recordado de último tiempo: el destino de un control no puede ser
una función de historia de sesión.

**La primera carrera *renders exactamente una invitación, conducido por el proyecto  estatal.** Ninguna clase
y ninguna imagen invita añadir imágenes (nombrando el otro orden debajo lo tan prosa, porque ambos
son ventaja — de imágenes legítimas  porque  son lo que  la Visión general tiene algo para asomar
para); las clases y ninguna imagen invita añadir imágenes otra vez; las imágenes y ninguna clase invita las
clases. Un proyecto con ambos coge ninguna invitación y es la consola. ** Guía
y nunca las puertas** — Añaden las imágenes y Las Clases se quedan independientemente *reachable por todas partes, y donde
la invitación aguanta la acción dominante de la página la navegación da un paso su propio Añadir imágenes atrás
a un tratamiento secundario.

### *Versioning Es encima demanda, no modal

Editando las clases viene primero; *versioning parece cuándo  hay algo a versión. Mientras
el borrador empareja la versión en vigor allí es nada para salvar, así que nada en las ofertas
de página a: la sección de Clases es su mesa , y la versión en vigor está nombrada en la
barra de proyecto (*Versión 1 en vigor*) y en el** botón de Historia de **la banda (*Historia *· *v1*). El primero editar cria
un **cometer barra** en el pie de la sección — cuántos cambios, una **Reseña** de ellos,
***Discard** y **Salvar versión *N+1** — nunca un diálogo, un *tooltip
o un discapacitado salva botón: qué ahorro haría es en la barra antes de que  está pulsado. Su
cota está reservada si o no  es arriba, así que nada mueve cuándo  asciende, y mientras es abajo
él es inerte. Un estado tacha aquello es siempre allí (*Versión 1 activo *· *unsaved los cambios
crean *v2*) dice un lector de pantalla lo que la barra dice el ojo. Mientras la barra es arriba, su
Salvar es la página está llenada control  y los** pasos Nuevos de **la banda atrás a
*`outline`, así que uno controles de control llenado; Salva nunca es inutilizado para "nada para salvar" — un
salvar de nada contesta con una tostada y emite ninguna petición.

## Contratos de componente

*Presentational Contratos, todo en *`ui-core`, todos los  datos-únicos — no *fetching, ningún *router:

| Contrato | de componente |
| --- | --- |
| *`StatCard` | *Muted *meta-#sello de medida por encima de un valor grande, *tinted superficie, ningún borde. Utilizado en verjas de 3–4. Línea de contexto opcional bajo el valor. |
| *`DistributionBar` | Una fila de un mapa de barra: *swatch *· #sellodeancho fijo *· barra proporcional en el color de clase *· derecho-cuenta alineada. Todas las  barras en un mapa comparten un solos *max-escala de valor. |
| *`ClassListRow` | *Swatch + Nombre + un *`geometry · count` línea secundaria. Seleccionado = *tinted fondo + 2*px regla de acento izquierdo que cubre la cota llena de la fila. La fila entera es el objetivo de clic  y un real *`<button>` — exceptuar cuándo  lleva chips de forma, los cuales son objetivos de prensa  y puede no nido dentro de un botón: aquella fila es un *`role="group"` con un botón de nombre interior, dirigido por el mismo *`-name` mango en ambos *markups. Una fila que lleva una negativa nunca toma la forma de grupo, porque sólo el botón puede ser inutilizado. |
| *`EmptyState` | Un dibujando + un titular que nombra el espacio + una línea de ente + un verbo-primer *CTA. Nunca un *bare "Ningún elemento". No una carta: ningún borde y ningún llenar alrededor del estado. El dibujo es una ventana tranquila  — tres puntos, una regla, líneas de esqueleto — con una carta criada delante de él y más ancho que lo, aguantando la cosa el espacio es para, un elemento de él en *Robomous coral (verde sólo para éxito, rojo sólo para un error). Un motivo por espacial (proyectos, imágenes, clases, modelos, *dataset, versiones, lotes, búsqueda, éxito, error); un espacio sin su propio coge el motivo sencillo, cuya carta de frente aguanta un icono. *`compact` Sorteos él en cuatro *fifths, para un *pane, una capa o una forma; *`inline`, donde una mesa o una lista tiene ninguna fila (o ninguno emparejando), dibuja la carta de frente sólo y lee el titular y su línea como uno sentencia. El estado vacío propio de una vista (*`place="top"`) — las ventajas y Las Clases de un proyecto vacío, unos Proyectos vacíos o página de Modelos, una búsqueda o filtrar aquello empareja nada, el cual toma los — estands de sitio de la verja encima una #algo de la pantalla, siempre en el *default medida: la misma caja en los mismos píxeles *whichever vista  es, en medio de la pantalla — un estado típico (dibujo, titular, una línea, un botón) centró encima lo, así que un más largo uno crece abajo sin emotivo su dibujo — y, en una pantalla demasiado corto para aquel, sólo bajo el *chrome, con cada vista  extra *chrome restó; en cada ancho, desde entonces bajo *`lg`, donde la navegación de un proyecto acaece una #tira de tabulador, una página de lista deja la sala de la #tira (*`.vs-empty-top`, aguantado por *`frontend/app/e2e/empty-states.spec.ts`). La visión general de un proyecto vacío dibuja sus pasos en la misma #algo en vez de un dibujo (*`docs/content/ui.md`, Visión general). El dibujo resuelve en pieza por pieza, una vez: la ventana como la fase, la carta de frente que asciende a él, la pieza de coral que aterriza primero, y cada otra pieza que revienta a sitio por su distancia de él, en muelles (*`patterns/empty/settle.ts`); las palabras siguen en leer orden. Una fila de mesa  estatal llega en uno da un paso. Los impulsos de carta del frente 2*px mientras el puntero es sobre la invitación; moción reducida debajo el dibujo y las palabras sólo se apagan. El dibujo es decoración  y escondido de *assistive tecnología. |
| *`ErrorPage` | Una página que no puede ser qué estuvo pedido — una alocución  nada vive en ("Ninguna tal página"), un récord aquello está ido ("Ningún tal proyecto", "No tal trabajo": un 404, el cual es una respuesta , tan nunca Probar otra vez), una pantalla que paró laborable (la red de accidente, *`ErrorBoundary`) — como uno bloquea en medio de la pantalla: la tela, un titular, una línea, y **una** manera encima. La lista de proyecto para el primer dos, como enlazar dibujado como enlace (*`WayLink`, su flecha que señala atrás), nunca un botón llenado, desde entonces yendo a algún lugar no es una acción, y uno aquello abre en un tabulador nuevo como cualquier otro; Prueba otra vez para el tercio, y sólo una vez probando otra vez no ayudó, *Reload la página en su sitio. El navegador  propio Atrás es ya allí, así que nunca es un segundo botón, y un anfitrión con en ninguna parte para enviar cualquiera dibuja ninguno. La página del proyecto reemplaza su marco entero — ningún tabulador sobre un proyecto desaparecido, ninguna sección que rechaza debajo — y el *annotator es llena la ventana. La tela (*`patterns/error/ViewfinderArt.tsx`) es una calle en *greys con un *inset esbozo y un grano de película, así que  lee como foto, bajo un *bounding caja en los estados vacíos' coral (rojo para una pantalla fallada): en una página desaparecida los carices de caja alrededor una vez — el coche, el signo, el edificio, cada *tagged para qué  es — y vuelve al cielo que pide el último segmento de la alocución; entonces  es el puntero  es, chasqueando a una cosa como etiquetar la herramienta hace y siguiendo a través del cielo con *crosshairs, y unos carices de clic allí y lo dice encontrado ninguna página. Un récord ido es el coche   *dashed esbozo con la caja que cierra a él; unos resbalones de pantalla fallados fuera de registro en tres bandas con un rojos *seam en cada corte. Moción reducida debajo nada viaja en su propio. Decorativo y escondido de *assistive tecnología; aguantado por *`frontend/app/e2e/error-pages.spec.ts`. |
| *`ThumbnailGrid` | Azulejos cuadrados, 6*px vacío, radio pequeño. El último azulejo acaece un *`+N` el desbordamiento que enlaza *onward. Desaparecido *thumbnails espectáculo un icono de foto en un sutil llena — nunca un roto-imagen *glyph. |
| Chip | El *`Badge` primitivo de *`@robomous/ui-core`, el cual ya es uno.  Obtiene variantes; no es *reimplemented. |

**Color de clase es dato , no *chrome.**  Aparece como pequeño *swatch o una barra delgada y nunca
inunda una carta o una fila — el contenido-encima-*chrome la regla aplicó a un color el **kernel*
escogió. El solo *derivation vidas en *`frontend/ui-core/src/palette.ts` (*`classColor`,
*schema color primero, más un nombre *hash); un segundo *derivation la ruta es un defecto .

**Una geometría *picker grupos sus opciones por categoría, y la categoría es presentación
sólo** — el *kernel toma ningún concepto de categoría, porque un segmento de lonja no es un concepto
de ámbito. El mapa solo es *`frontend/ui-core/src/data/geometryCategory.ts`, total declarado
sobre el generado *`GeometryType` unión así que un *uncategorised la geometría falla la complexión más que
 en descenso tranquilamente fuera de una lista; *headings es #sellonoseleccionables y una categoría con
nada debajo él *renders ninguno.

**Una opción que es un identificador más los hechos aproximadamente  toma dos líneas** — el
identificador en la función de #sello, los hechos debajo él en el *meta función.  Es *`SelectItem`
*`meta` *prop, así que el gatillo cerrado asoma las mismas dos líneas la lista abierta hace; el gatillo
crece a apto, dejando cada un-tachar seleccionar en la cota de control del contrato. **Nada
trunca**: un identificador corta fuera en el medio no es un identificador, así que un largo uno envuelve.

## Diseño *specifics (implementación actual)

La fundación visual define principios *de diseño* ([*`DESIGN.md`](../../../DESIGN.md)); los
valores exactos abajo son pantalla-decisiones de nivel de la implementación actual y está poseído
aquí.

- **Anchos de página**: salpicaderos/de listas/detallan *`max-w-page` — *`--container-page: 96rem`, una prórroga
  de diseño en *`@theme inline`, consumido por *`ui-core`
  *`PaddedContent`, el *declaration el acolchado *pane y la acción de concha del proyecto; encuadres/de formas
  *`max-w-3xl`; centrado, *`px-4 md:px-6 py-6`. Dentro de un proyecto el contenido mantiene que
  columna bajo un 40*px sección *toolbar aquello abarca el *pane en *`lg` y encima — navegación
  y el control llenado sólo, desde la identidad no es en él.
- **Anchos de diálogo**: el primitivo  *default *`max-w-lg` para una confirmación o una forma de
  *stacked campos solos; *`max-w-2xl` para una forma cuyos campos sientan lado por lado (sus rupturas
  de verja en un **viewport* *breakpoint, así que la caja tiene que ser bastante ancha para un partido lo no puede
  impedir); *`max-w-3xl` para un diálogo cuyo contenido es una verja  más que una forma. Tres
  medidas; unas cuartas necesidades una razón escrita más que un ojo-valor elegido - el editor de receta
  es el : un *workspace de controles junto a un preestreno, *`min(96rem, 100vw - 2rem)` ancho y
  *`min(64rem, 100dvh - 2rem)` alto, porque su dos *panes y la lista de operación es la
  obra  más que una forma aproximadamente lo. **Cualquier diálogo
  cuyo contenido crece con el dato lleva *`max-h-[85vh] overflow-y-auto`** — un diálogo
  centrado más alto que el *viewport desbordamientos de ambos bordes y toma su propio *footer con
  él, el cual no es un estatal una persona puede recuperar de.
- **Encabezamiento de página**: título + *subtitle a la izquierda, acciones bien, *hairline abajo, sección-margen
  de escala debajo.
- **Verjas**: cartas en *`gap-6`, 2/3 columnas por *breakpoint; 16*px es el *default unidad de diseño,
  24*px separa secciones de página. Detalle dos-columna: *`1fr / 320px`, *stacking bajo *`lg`.
  *Breakpoints 640 / 768 / 1024 / 1280.
- **Anchos de raíl** viven con el raíl es otras reglas  en [navegación.*md](navigation.md).
