# El cliente de navegador

La aplicación de navegador utiliza *`@visionset/ui-core` para pantallas, *API acceso, y compartió controles.
*`@visionset/app` Encaminamiento de suministros, diseño, y navegador-configuración concreta. Esta página explica
cómo  aplican al *workspace, de firmar en a través de descargar una emisión.

Ve [*Navigation](ui/navigation.md) para el *sitemap y [DISEÑO.*md](../../DESIGN.md) Para el
contrato visual.

## Qué *M5 embarcado
el fin del navegador-a-prueba de fin construye el fardo y lo corre en contra un *VisionSet servidor. Carrera
*`pnpm --filter @visionset/app cycle` para ejercitar signo-en, proyecto y *schema *setup, ingestión,
anotación, ascenso, publicación, verificación, y exportación.

## Rutas

*`@visionset/app` Es concha sólo, y *`src/routes.tsx` es la totalidad de él.

| Ruta | qué | detrás del *token puerta |
| --- | --- | --- |
| *`/` | redirige a *`/projects`;  hay ninguna página de Casa | sí |
| *`/projects`, *`/projects/:id/overview\|images\|schema\|dataset` | Proyectos, Visión general, Ventajas, Clases, y *Dataset | sí |
| *`/projects/:id/batches`, *`/projects/:id/batches/:batchId`, *`/projects/:id/ingest` | Redirige a Visión general, abriendo la #panel de lote o Añadir diálogo de imágenes donde aplicable | sí |
| *`/models` | conexiones de modelo, *workspace-*scoped; *`/inference` redirige aquí | sí |
| *`/settings/appearance\|browser\|integrations\|server\|about`; *`/settings` redirige a la primera sección | el *workspace  página de Encuadres, una página con cada sección un sitio encima lo; una sección desconocida es una 404  | sí |
| *`/settings/projects/:id` | redirige a la visión general del proyecto: el nombre y la descripción de un proyecto están editados de su carta propia (*Edita detalles…*) | sí |
| *`/jobs/:jobId` (*`?asset=<id>`) | la página de anotación, fuera de la concha: el entero *viewport, ningún raíl principal | sí |
| *`/demo` | el *annotator escaparate (*`?scene=bench` para #49  *benchmark) | **ningún** |
| *`/styleguide` | el *rendered sistema de diseño | **ningún** |

La última dos necesidad ningún servidor y no *credential - el cuadro del escaparate es un *`data:`
*URI y el *styleguide es puro *CSS - tan poniéndoles detrás la puerta pediría un
*token para mirar en una página que no puede utilizar uno. Son también qué deja el navegador
*suite carrera sin *backend.

Dos alocuciones en aquella región son redirige mantenido como promesas. *`/projects/:id` Tierras en
el proyecto  *default sección, Visión general; y *`/projects/:id?tab=X` - la forma las
secciones tuvieron antes de que  eran segmentos de ruta  - tierras en *`/projects/:id/X` con cada otro
parámetro de consulta mantuvo, *`versions` yendo a *Schema porque el interior de vidas de la historia él y
un valor desconocido que va a Visión general, porque un *URL alguien *bookmarked es una promesa. Un
segmento *desconocido* es un 404 : nada nunca enlazado a un.
[*`docs/content/ui/navigation.md`](ui/navigation.md) Es el canónico *sitemap.

El segmento de sección y el *annotator  *`?asset=` (#353) es ambos mantuvieron ciertos más que
únicos leídos, y  es la misma regla  dos veces: cada cual está **reescrito** como los movimientos de página, con
*`replace` más que *`push`. Un *URL que ya no describe qué es encima la pantalla no es un
sitio  puedes enviar alguien, y *`replace` es lo que parones Atrás de andar atrás a través de
secciones - o, en el *annotator, un cuadro a la vez a través de una sesión de anotación.
*`ui-core` Importa no *router, tan en ambos casos los informes de pantalla y *`routes.tsx`
olas: *`resolveProjectTab` (qué un *stale *`?tab=` acaecía) y *`assetParamFor` es aquellos
dos decisiones, puros y verificables sin un navegador; *`projectRedirectTarget` en
*`routes.tsx` turnos el primer a una alocución y *`src/routes.test.tsx` controles cada fila.

El *router  *basename es *`import.meta.env.BASE_URL`, el cual es lo que  *vite sustitutos
para su *`base` opción - así que el *router y el fardo no puede discrepar sobre el *`/app`
prefijo la rueda sirve debajo. Un ***reload** en una ruta de cliente es una petición real  para una
ruta #ninguno espaldas de lima; [*`api.md`](api.md#where-the-ui-lives) describe el servidor-lado
*fallback aquello lo contesta.

La concha es el banco de trabajo : un raíl plegable (el logotipo, Proyectos, Modelos, el derrumbamiento
*toggle, las secciones del proyecto abierto mientras uno es abierto, Encuadres — 56*px colapsados por *default, 240*px expandidos), los tabuladoresdeproyecto abierto a través de la copa, la barra de estado a lo largo del inferior — las reglas
son en [*`ui/navigation.md`](ui/navigation.md#the-workbench-frame). Cualquier cosa más rico creciendo en el raíl es lo que  la auditoríadeaplicación delgada existe para coger - una
capacidad en *`app/` es uno la empresa futura *UI puede no reutilización. *`Models` Unido por
la decisión grabó encima #421 (2026-08-08), como *la inferencia* hasta la página estuvo rebautizada para
el sustantivo  lista: qué gana una entrada es un *workspace-destino de nivel aquello ha en ninguna parte
más para vivir, nunca frecuencia de uso. Los encuadres unieron encima #1287 bajo la misma regla, enmendado
para decir tan: no es un objeto, pero nada encima  pertenece a un proyecto.

### *Panes, y cuál una ruta coge

*`AppShell` *renders El raíl y un *bare *`<Outlet/>`; el *pane junto a  es un ***nested
ruta de diseño**, así que escogiendo un es una decisión de encaminamiento y la composición de
estancias de la concha-único. *`ListPane`, *`PaddedPane` y *`ProjectPane` sentar dentro de la concha y su
banco de trabajo enmarcan — los tabuladoresdeproyecto abierto encima, la barra de estado abajo. *`FullBleedPane` Es un
***sibling** de *`AppShell` bajo el mismo *token puerta, no un niño: el *annotator estands
fuera de la concha, así que no tiene ningún raíl tampoco.  Queda por su control posterior propio.

| *pane | Tratamiento | de rutas |
| --- | --- | --- |
| *`ListPane` | *`/projects`, *`/models` | tabuladores y barra de estado; el ancho entero junto al raíl, *unpadded y *uncapped: la página es un lleno-*bleed mesa (*`ui-core`  *`ListPage`) que conjuntos su propios *inset |
| *`PaddedPane` | todo más | tabuladores y barra de estado; *`ui-core`  *`PaddedContent`: *`px-4 py-6 md:px-6`, contenido *capped en *`max-w-page` (*`--container-page: 96rem`) |
| *`ProjectPane` | *`/projects/:id/<section>`, y las dos alocuciones viejas que redirige a uno: *`/projects/:id/ingest`, *`/projects/:id/batches/:id` | tabuladores y barra de estado; el ancho entero junto al raíl, no acolchar de su propio: *`ProjectFrame` pone fuera de la sección del proyecto *toolbar a través del *pane y el mismo acolchado, *capped columna de contenido debajo lo |
| *`FullBleedPane` (fuera de *`AppShell`) | *`/jobs/:jobId` | el entero *viewport, *`h-screen`, *`overflow-hidden` — ningún raíl principal, ningún tabulador, ninguna barra de estado |

Un acolchado, *capped la columna es bien para una forma e incorrecto para el pantalla
alguien sienta delante de para una hora. Boxeando el *annotator coste más de carices
(#183): *`fitToViewport` deriva el zum de *`getBoundingClientRect` en el *pane, así que
un *shrunken *pane abierto cada ventaja más pequeña que  necesitó a y aplicó las
constantes de tolerancia - todo en *píxeles* de pantalla, divididos por zum - en un zum nadie
escogió. *`h-screen` *Plus* *`py-6` también hizo el documento 948*px alto en un 900*px ventana,
así que la placa propia de la tela estuvo cortada fuera y la página entera *scrolled.

*`FullBleedPane` Es *`h-screen` más que *`min-h-screen` o *`flex-1`: clavando la cota
es lo que  marcas "la tela *pane es la cosa única con *`overflow`" estructural más que
incidental. El raíl  ⌘*B el acorde pertenece a la concha, así que él  nada en el
*annotator.

La concha  *panes es *nested debajo **uno** *`AppShell` más que debajo dos *sibling conchas,
tan  hay una copia sola para mantener correcto. Los tabuladoresdeproyecto abierto' vidas estatales en aquella
concha (*`OpenProjectsProvider`) más que en la #tira, porque la #tira está dibujada
dentro de cada *pane y el *panes es *siblings: cruce de un proyecto a la lista
remonta el vuelo la #tira, y el estado aguantó allí olvidó dónde cada tabulador era. Aquello el *annotator
tiene ningún raíl y ningún banco de trabajo *chrome, y que sus regresos de control posteriores a una concha que
tiene ambos, está afirmado en *`e2e/annotate.spec.ts`.

Los rollos de documento más que un interiores *pane, así que un de lado el desbordamiento se queda un hecho
sobre el documento — lo que el *responsive-medida de controles del piso. La cota de la barra de estado
está publicada como *`--page-inset-bottom`, el cual las secciones que aptos la ventana resta
de su cota, y las Clases cometen la barra añade a su offset propio, así que cada parones por encima de
la barra más que correr debajo lo.

## Pantallas

Una pantalla es una componente  en *`@visionset/ui-core` y una ruta en *`@visionset/app`.
 Toma **navegación como *callback**, nunca un *router: una pantalla que llamó
*`useNavigate`  sólo obra dentro de un *`react-router` árbol, el cual es una dependencia
la empresa futura *UI tiene ninguna razón para compartir.

Tonos de consulta son jerárquicos - *`["projects"]` → *`["projects", id]` →
*`["projects", id, "schema"]` - porque *TanStack la consulta empareja un **prefijo**. Así que
invalidando *`["projects", id]` después de un rebautizar *refreshes el proyecto, su *schema y
su lista de versión, y la mutación nunca tiene que enumerar qué  afectó.

### Casa, y el pantalla el servidor compone

**No montado por el *standalone aplicación.** La ruta de Casa estuvo sacada: *`/` redirige a la lista de proyecto, y el raíl lleva ninguna entrada de Casa. *`HomeScreen` Y *`GET /home` todavía existir (un reutilizable *`ui-core` pantalla y su *API leído), y lo que sigue les describe para un anfitrión aquello lo monta.

*`/` Era el *workspace salpicadero.  Era un redirigir a la lista de proyecto hasta que
 había valor de números asomando, y qué lo hace una página más que una segunda lista es
que  contesta una cuestión diferente: una lista dice qué existe, esto dice qué está
esperando y dónde para llevar encima - cuál abarca cada proyecto, así que ningún proyecto-*scoped
la pantalla lo puede contestar.

**Una consulta, *`useHome`, encima uno *endpoint.** *`GET /home` Regresos la página entera en
una respuesta: totales, el lote a *resume, qué necesita atención, lista a escasa de
los proyectos recientes y una actividad derivada alimentan. Compuesto en el servidor porque la
alternativa es una petición  por proyecto por cuestión con el navegador que hace el
uniendo, el cual es más lento y *renders en piezas como  aterrizan.

El resumen es un **leído-proyección única**.  Declara no *`allowed_actions` y ninguna
mutación lo toma tan entrada; cada fila profunda-enlaces a un recurso cuya forma de cable propia
dice que qué puede ser hecho a él. Una segunda copia de aquellos *declarations aquí sería la
mano-*mirrored mesa el contrato de capacidades prohíbe, una capa arriba.

**El *resume el objetivo declara su clase propia, y la pantalla *renders él más que
laborable lo fuera.** *`annotate` Significa *`next_asset_id` es un marco nadie ha juzgado -
*unlabeled o llevando sólo un modelo  *unreviewed suposición, cualquier manera un marco el
*annotator puede escribir a - *`review` significa  es uno  a la espera de un *reviewer, y *`open`
significa el lote está resuelto por todas partes y no hay ningún marco en absoluto. La #sello de
la carta sigue - *Continuar anotando*, *anotaciones de Reseña*, *lote Abierto* - y tan
hace su destino: el primeros dos abren el editor, el la #panel de tercer el lote en la
Visión general. Los dos
casos de editor son la misma ruta  porque un *`review_pending` el marco abre leído-único
con las acciones de reseña encima lo, el cual es la #puesto
[el *annotator sección *below](#review-is-a-flow-not-an-api-only-edge) ya
toma.

El orden entre el tres está resuelto en el servidor.  Es un juicio  sobre qué
alguien tendría que hacer luego más que un hecho el resto de la respuesta reafirma, así que un
cliente que lo deriva otra vez  sería mantener una segunda copia de una regla que puede ir a la deriva -
la forma de desertar el contrato de capacidades existe para impedir. Los lotes son *ranked
por cuándo alguien último obrado les, con unos nadie ha obrado desde aquel acaecía
*recordable *ranked último y ordenado entre ellos por progreso. Aquel segundo grupo
es cada lote  en un *workspace creado antes del sello existió, desde entonces  estuvo añadido
sin un *backfill.

**La lista de atención nombra quién está siendo esperado encima.** Un holding de lote enmarca aguardar
la reseña está esperando en un *reviewer; un holding de lote enmarca un modelo *labeled y nadie ha
leído está esperando en un *annotator, y su fila dice tan más que leer como el primer -
*48 modelo-*labeled los marcos que esperan en un *annotator*. Ambas filas abren la #panel del lote
en la Visión general, donde sus trabajos son y cada cual abre en el editor
([*below](#reviewing-a-pre-labeled-batch)); un lote que aguanta ambas clases coge ambas filas .

Una cosa sobre la página es todavía una consecuencia del formato de almacenamiento más que una
elección, y  está declarado en el *endpoint así como aquí: la actividad alimenta es
*`ingest` la entrada es el más nuevo *`Asset.ingested_at` en un proyecto más que un acabado
de carrera, porque un *ingest el trabajo no graba ningún tiempo en absoluto.

Un *workspace sin los proyectos lee ceros, *nulls y listas vacías. Aquello es el
primer-estado corrido, y *`totals.projects` es cómo la pantalla reconoce él - no una bandera,
el cual sería una segunda ortografía  de un hecho la respuesta ya lleva.

### El *workspace listas: lleno-*bleed mesas

La lista de proyecto y la acción de página de los Modelos una composición (*`patterns/ListPage.tsx`), puso fuera
en un *pane sin acolchar y ningún tapón de ancho (*`ListPane`), así que la mesa es la página :

1. **Una banda de encabezamiento**, 48*px: el icono y el nombre de la página, nada más.
2. **Un *toolbar banda** bajo un *hairline: cómo la lista está siendo mirada en - búsqueda, filtros, el
   orden  es en, iconos tan tranquilos en su derecho (*`DESIGN.md`, *herramientas de Banda*) - y, en su pasado de fin un
   *hairline, la página es una  acción llenada, **Nuevo** con un plus (proyecto
   *Nuevo nombrado*, *modelo Nuevo*).  Es allí incluso antes de que  hay cualquier cosa para filtrar, desde entonces  es
   cómo el primero uno está hecho.
3. **La verja**, borde a borde, sin carta alrededor lo: *hairlines entre columnas así como filas,
   cada columna nombrada en su encabezamiento con un icono y una palabra, 36*px celdas de encabezamiento en un *faint llenar
   y 44*px filas.

Una lista es ***paged**, 25 filas a una página (*`DESIGN.md`, **Paging una mesa*): bajo la verja un *footer
dice qué filas son encima pantalla - *26-50 de 312 proyectos*, *1-2 de 2 modelos *· filtrados de 4* mientras
una búsqueda o el filtro les angosta - y lleva filas por página y los pasos. Los rollos de área de la verja;
el *footer estancias debajo lo. Una búsqueda, un filtro o unos inicios de orden nuevos encima en la primera página.

Nada está dicho dos veces. Cuántas filas allí son, y de cuántos, es el *footer es. Qué las filas añaden
hasta - sus imágenes, cuántos están a punto, cuánta espera en una reseña, sobre cada fila las hojas
de búsqueda y no sólo la página encima pantalla - está dicho en la barra de estado queda media (*`PageStatus`). Ninguna
cuenta junto al encabezando, ninguna línea de totales en el pie. El botón del encabezamiento es la una manera de la página para
crear: ningún segundo "Nuevo ..." Fila bajo el último un, y el mensaje de una lista vacía nombra que botón
más que repetirlo.

El texto del encabezamiento, el *toolbar  primer control y la primera columna todos empiezan en el *pane
*inset, la barra de estado es, así que la página tiene uno borde izquierdo.

### La lista de proyecto, un *ledger

*`/projects` Es que mesa, uno 44*px fila por proyecto: el proyecto (portada *thumbnail, su nombre
con un enlace  *hairline debajo lo y una flecha que parece cuándo la fila está señalada en, y uno
línea truncada de descripción junto a él), **Ventajas**, **Anotados**, **Clases**, **Estado**,
**Emisión** (la etiqueta de la emisión más tardía, su cuenta de ventaja y cita en el *tooltip; una pizca sin uno
- la columna de Estado ya dice *No liberado*) y **Actividad**.

**Anotado dice la obra dejó, no la obra hecha** - *248 para anotar* junto a un 14*px red para la
mirada, *Todo anotado* con un control una vez nada es, y una pizca para un proyecto sin imágenes (su
Estado ya dice así que). A la izquierda significa dejado para una persona: el más grande de las imágenes sin anotación
y los marcos en lotes activos un *annotator todavía tiene que hacer, así que un proyecto de modelo *pre-#sello
nadie ha leído nunca lee *Todo anotado* junto a un Estado de *Anotar*. La red es las
imágenes ' acción, aguantado abierto mientras cualquier cosa queda y visible una vez cualquier cosa está hecha; la cuenta es en
cifras tabulares y la red una medida fija, así que nada en los movimientos de fila cuándo unos cambios de número. La
columna de Estado dice no "dejada" de su propio: la columna junto a él hace.

**Las columnas entran dos anchos.** Una columna que aguanta cifra a escasa - Imágenes, Clases, Emisión,
Actividad - es 112*px; uno aguantando unas cuantas palabras - Anotados, Estado - es 176*px; la columna del proyecto
toma el resto. Las columnas iguales leídas como ritmo, y uno unos cuantos píxeles de su vecino lee como
equivocación. Imágenes, Anotados, Clases, Actividad y la
clase de nombre, de sus encabezamientos o del *toolbar  **icono** de Clase, cuyo *tooltip dice el orden
la lista es en y cuyos cambios de carta él - un tono, entonces ascendiendo o descendiendo; Actividad, más nuevo
primero, es el *default, el icono lleva un punto mientras el orden es otro , y un proyecto el
*workspace nunca datado va último en ambas direcciones. El *toolbar  búsqueda - un icono que desdobla
a un campo en una prensa o ⌘*K / *Ctrl *K - filtros por nombre o descripción como  escribes; cuándo  empareja nada la verja da manera a un
vacío estatal aquello dice tan y ofrece **búsqueda Clara**, en la #algo donde *Ningún proyecto aún así* estands -
la acción de estados vacíos de una vista un sitio, 4*rem bajo su *toolbar. La barra de estado cuenta los proyectos (*1 de 2 proyectos* mientras una
búsqueda les angosta), sus imágenes y cuánto de ellos queda para anotar - igual contar las
filas dicen, *summed - y cuántos son en reseña
- el escenifica esperar en una persona. La fila
entera abre el proyecto; el nombre es la fila   un control real para un teclado; Rebautiza y Eliminar
sentar detrás de la fila  *`⋯`, tan tampoco puede ser un accidental abierto. Un derecho-clic *anywhere en la fila
abre la misma carta (*Abierto*, *Rebautiza…*, *Elimina…*; [*`DESIGN.md`](../../DESIGN.md#context-menus)).

Cada número es en la **petición misma** como la lista: cada elemento de *`GET /projects` lleva un
*`digest` el *kernel computa para el entero *workspace en uno pasa
(*`ProjectService.digests`). La **columna** de Estado dice el digerir es *`stage` en palabras con
el producto-familias de estado ancho — *`In review` (aviso, con los marcos que esperan),
*`Annotating` (*info; qué queda es la columna Anotada es), *`Ready to add` y *`Up to date` (éxito),
*`Not released`, *`Not started` y *`No assets` (neutro). La fase es el *kernel
descripción de donde un proyecto es, nunca una capacidad: nada en la página es *gated encima lo,
y la pantalla deriva ninguno de él de estados de lote.

### Proyecto nuevo, y por qué el navegador nunca hace un vacío un

*Proyecto nuevo* (el encabezamiento de la lista, y Casa  primer-invitación corrida) abre un diálogo que pide
cinco requirió los pasos listaron abajo su lado, cada cual un 24*px marcador en el *muted superficie — un control una vez
hecho, un *dashed red en el paso actual, el número en un paso adelante — unido por un *hairline,
con el nombre del paso y qué  pide (su respuesta, una vez hecho) junto a él: **Detalles** (el nombre, único ignorando caso, y una
descripción opcional), **Clases** (al menos uno; el color, *Dibujado como* y los atributos son la
página de Clases   campos propios, el paso abre encima uno fila vacía así que cada columna es encima pantalla del
 inicio, y lo que cada columna significa es en su encabezamiento  *info carta), **Ventajas** (Añade imágenes' cargar paso: imágenes, una carpeta, escáners con
su marco, o un clip este navegador puede cortar), **Lote** (el nombre del lote nuevo, y para un clip
los marcos para mantener — Añaden imágenes' paso de encuadres), y **Reseña**. Continúa estancias fuera hasta el
paso tiene qué  necesita, con la razón junto a él, así que nadie logra una Visión general con nada
encima lo. Un paso logrado es uno  pulsar fuera de su marcador.

Nada está escrito hasta que **Crea proyecto**. Entonces el escribe corrido en el *lifecycle  orden:
*`POST /projects`, las clases como *schema versión 1 (*`provenance: curated`), el cargar (o la importación del
clip, cortado en este navegador), y el *ingest aquello llena un **lote** de borrador — qué esperas
para una persona para revisar y aprobarlo; nada aquí lo aprueba. Un escribir aquello falla está dicho en
su fila con Probar otra vez de aquel escribir, nunca un segundo proyecto; una vez el proyecto lo existe puede
ser abierto como  está. El escribe está dibujado como una carta de actividad: el escribir en marcha, *Paso *n
de *m* y el tiempo tan lejos, entonces una Actividad *plegable* lista — un control llenado y su tiempo por
escribir hecho, un *spinner encima el corriendo, un *dashed círculo encima aquellos para venir, cada cual con una línea de
qué  aguanta. Cuándo las tierras de lote, el diálogo dice tan y *Abierto* es el pulsa dejado. El *API, CLI y *MCP todavía crear un proyecto vacío; sólo el navegador pide todo cinco.

### La vista de proyecto, y el pantalla cuya sección es en el *URL

Un proyecto tiene cuatro secciones - Visión general, Ventajas, Clases, *Dataset - y  son
**navegación **, no cinco cosas *stacked en una columna (#171): en *`lg` y por encima de un
*toolbar a través del *pane, abajo *`lg` una #tira de tabulador por encima del contenido, un
componente (*`ProjectNav`) dibujando *whichever diseño *`ProjectShell`  *`matchMedia`
la respuesta lo entrega. La barra es la sección   encabezamiento: los tabuladores con sus cuentas, una línea sobre
la sección abierta, y las acciones que la sección es aproximadamente — Publicar en *Dataset (las clases dibuja su
**Nuevos** en su banda propia; la Visión general es Añadir imágenes y Anotar acabar su banda de lotes, y la
sección de Ventajas es Añadir las imágenes acaba su banda) — entonces el desbordamiento, dónde Añadir las imágenes sienta en Clases
y *Dataset. La identidad del proyecto es el
tabuladordeproyecto abierto por encima de la barra, así que ninguna línea de ceja sienta sobre el contenido, y el contenido
abre directamente en la sección. La visión general es el *default, porque un *schema
el editor es configuración  y *renders igual para un proyecto vacío y un lleno un;
las reglas son en [navegación.*md](ui/navigation.md), *Dentro de un proyecto*.

Los viajes de sección como el *URL  **último segmento de ruta**, así que  sobrevive un *reload y puede
ser enlazado a. Aquello no pone un *router dentro de *`ui-core`: *`ProjectScreen` toma *`tab`
como serie cruda y entrega un normalizado uno atrás a través de *`onTabChange`, y toma
*`hrefFor` así que sus elementos son enlaces reales , exactamente como cada otra pantalla toma navegación.
Normalizando es el trabajo de la pantalla, así que un valor desconocido abre en el *default más que
encima nada. Con *`onTabChange` ausente la pantalla aguanta la sección él y la
navegación obras quietas, el cual es qué deja una prueba de componente - o un anfitrión sin *router -
*render la pantalla sin cambios.

**Las #sello no son los segmentos.** Las clases es *`/projects/:id/schema`: los segmentos se quedan los sustantivos del
producto, porque un *bookmarked *URL es una promesa, y sólo las palabras una persona lee estuvo
cambiado. Imágenes, *`/projects/:id/images`, es el segmento nuevo. **Los lotes No tienen ninguna sección.**
 Están listados en la Visión general, y *`/projects/:id/batches`, el cual era una sección , redirige a
*`/projects/:id/overview`, reemplazando la entrada de historia. La alocución propia de un lote,
*`/projects/:id/batches/:batchId`, era una página de su propio (la galería de lote) y ahora redirige,
reemplazando la entrada de historia, a *`/projects/:id/overview?batch=:batchId`: un lote abre en la #panel de la
Visión general, y el lote abierto es que parámetro de consulta, escrito con *`replace` y sacado
cuándo la #panel cierra, así que un *reload o un *pasted el enlace abre el mismo un. *`PARENT.batch` En
*`routes.tsx` lo deletrea, el cual es por qué Añadir imágenes' *Abrir el lote*, el *annotator' flecha posterior y
*Corregir este lote*, el *pre-los enlaces de diálogo de #sello y el apellido de una corrección todos aterrizan allí.
**Añade las imágenes es un diálogo , no una página**, y si  es abierto es el *URL es también: *`?add=images` en
*whichever sección  estuvo abierto encima, escrito y sacado con *`replace` como *`?batch=`, así que un *reload
o un *pasted el enlace lo abre y Atrás deja la página más que reabrirlo. *`/projects/:id/ingest`,
su página vieja, redirige a *`/projects/:id/overview?add=images`, reemplazando la entrada de historia
(ve [El Añadir imágenes *dialog](#the-add-images-dialog-and-the-order-the-domain-forces)).

**Cada sección posee su consulta.** Sólo la sección abierta está montada, así que una consulta que vive en
la sección que *renders  sigue la sección: la lista de versión está leída cuándo *Schema
está abierto más que en cada visita a un proyecto, y la mesa de lote de la Visión general para encuestar
mientras otra sección está asomando. Qué carreras en la copa es lo que la barra de proyecto siempre dibuja - el proyecto, su activo *schema,
su *stats, su *dataset  cuentas y sus lotes - compartidos por claves con las secciones que también
quererles.

Una sección No tiene ningún encabezamiento de su propio: su tabulador lo nombra, y la línea de la barra dice lo que las
cuentas pueden no - la descripción del proyecto encima Visión general (o qué lejos etiquetando ha venido, sin
un), *Versión 3 en vigor* en Clases, *emisión más Tardía *v1 *· *Sep 29* en *Dataset, nada en
Imágenes, cuya banda describe sus fuentes. Cada sección mantiene un *`sr-only` *`h1` con la palabra del
 tabulador.

**Las imágenes es cada imagen  los controles de proyecto, agrupados por donde  provino, y cambia ninguno.**
La sección está puesta fuera como *pane más que una página: en *`lg` y encima  toma el proyecto *pane
borde a borde (*`ProjectShell`  *`bleed`) y exactamente la cota entre el anfitrión está clavada *chrome
(*`--page-inset-top`, *`--page-inset-bottom`) y la barra de proyecto, tan sólo sus rollos de verja; abajo
*`lg` el mismo *pane sienta en la columna acolchada como #panel enmarcada. La barra de proyecto lo nombra; su
*`h1` es para quienquiera *navigates por *headings, y nada por encima de la verja dice la misma cosa dos veces.
Sacando una imagen o cambiando sus #sello pertenece al lote que lo aguanta. Un proyecto con ninguno
es una invitación para *Añadir imágenes*, el cual reemplaza el *pane más que repetir el control de
la banda, y abre el mismo diálogo.

*Fuentes, una página a la vez.* Cada fuente con imágenes es una sección, fuente más nueva primero, leído
de *`GET /projects/{id}/assets?source_id=…` sesenta a la vez (*`useAssetPages`); el resto de una
fuente está pedido como el fin de qué tiene llegado viene dentro lograr, con *placeholder los azulejos
que aguantan su sitio. Un proyecto sin fuente registrada lee el *unfiltered listado como uno corrido.
Cada cuenta es un *`total` del cable, nunca una cuenta de azulejos — la barra de estado dice que el
proyecto es (*61 imágenes *· 3 fuentes*, o *13 de 61 imágenes* mientras angostados) — y una imagen los
controles de listado pero #ninguno reclamaciones de fuente (dato único de antes de que las fuentes estuvieron grabadas) está contado en una
línea bajo la verja más que escondido.

*Las imágenes de un lote.* *`/projects/:id/images?batch=:batchId` Angosta la sección a las imágenes que
controles de lote, el cual los enlaces de #panel del lote de la Visión general a de la cuenta en su hacienda de Imágenes.  Están leídos de
*`GET /batches/{id}/assets` (cien a la vez, en el orden propio del lote, la página próxima como el fin
viene dentro lograr) — el listado del proyecto tiene ningún filtro de lote, así que nada lo angosta a mano. La línea de fuente de la
banda y el filtro da manera a un chip, *Lote: paseo-01 ×*, cuyos × impulsos el estrechamiento (escrito
con *`replace`) y regresa el proyecto entero con la medida de azulejo mantuvo. Las imágenes del lote son uno
corrido más que una sección por fuente: el listado de lote lleva no por-cuenta de fuente, y un encabezando
alegando la totalidad de una fuente sobre un parcial leído sería incorrecto. Ningún filtro de fuente o *headings, entonces; la fuente de la
imagen es todavía nombrado en su detalle. La barra de estado dice *4 de 61 imágenes* una vez el lote está
leído ha contestado, y nada antes de que; el *unsourced
la nota es el proyecto entero  es y no es asomado; densidad, la selección, los tonos y el foco obran tan
en general proyecto. Un lote sin imágenes dice tan, y uno aquello no puede ser leído asoma la
negativa, con el chip todavía allí para sacar. Sólo un lote el control de lotes propios del proyecto está leído:
un *id no aguantan - eliminados, u otro proyecto es - es *lote Desconocido*, dice no es oficialmente
, y *fetches nada.

*La banda.* Uno rema sobre la verja dice qué  aguanta - *Todas las  fuentes* y cuántas imágenes de
cuántas fuentes, o el nombre de la fuente escogida y descripcióndeuna líneas - y en su derecho lleva
sus herramientas como iconos tranquilos (*`DESIGN.md`, *herramientas de Banda*). Con varias fuentes el primero es **Filtro por
fuente**: la fuente es su una hacienda , así que  abre directamente en las fuentes, cada cual con su primera
imagen como portada, su nombre, línea a escasa de qué  es y su cuenta, agrupado bajo *Vídeos*,
*Secuencias* y *Carpetas* cuándo un proyecto tiene más de uno amable, y *searchable una vez  hay
más de seis. Una *secuencia* es un *`image_sequence` fuente una importación escribió, como uno *OpenLane
segmento:  lleva su icono propio y lee *Secuencia *· 40 imágenes *· …*, y sus azulejos son *captioned
*Imagen *N* como una carpeta es, porque una ventaja no lleva su #puesto en una secuencia. Con una fuente
la banda es que el nombre y la descripción de la fuente y  hay nada para filtrar. **Opciones de vista**
aguanta la medida de azulejo (tres densidades) y lleva un punto mientras no es el *default. Después de un
*hairline, **Añadir imágenes**, un *`ghost` botón de icono nombrado por su *tooltip — el mismo control tranquilo que
fines la banda de lotes de la Visión general.

*Fuente *headings.* Con más de una fuente en la página cada sección es al mando de su icono y
nombre, entonces lo que la fuente es, dijo una vez — *Vídeo *· 48 marcos *· 854 × 480 *· *JPEG *· uno cada segundo
 *· añadido *Sep 29*. El icono y el nombre son uno controla aquello angosta la página a la fuente,
el mismo tan escogiendo él en la carta. Unos alfileres de encabezar mientras su rollo de imágenes: clavado, él impulsos —
un *hairline y una sombra blanda — y comercia su descripción para donde  eres en la fuente
(*Asomando 21–48 de 4,812*), la dos cruz-apagándose en una celda; la fuente próxima está encabezando empujones él
fuera. La #puesto no es una región viva, porque  cambia en cada rollo.

*Azulejos.* Un azulejo es el *thumbnail y nada encima lo hasta que el puntero llega: entonces, o mientras
 está seleccionado, un *caption en un oscuro *scrim nombres él (*Marco 12* para un marco de vídeo, *Imagen 3* — su
sitio en su fuente — *otherwise) con su tiempo en el vídeo, o su medida cuándo las imágenes de una carpeta
difieren en medida. Una carpeta de formas mixtas asoma su *thumbnails totalidad más que *cropped. Los azulejos de cada
fuente son un *`listbox` cuyas opciones son las imágenes ; la imagen seleccionada es el único uno
en el orden de Tabulador, así que la verja es una parón de Tabulador  y movimientos de Tabulador encima a la fuente próxima está encabezando. La
selección es una 2 *px red de tinta con un vacío de color de página; foco de teclado añade un 3*px banda en el color
de red exterior lo. Un derecho-el clic en un azulejo lo selecciona y abre su carta: *Foco encima imagen* (no
mientras ya enfocado), *Espectáculo sólo* su fuente (dónde la página asoma muchos), y *contenido de Copia
*hash*, el cual dice tan en una tostada porque la carta que pedido ha cerrado. Nada encima  escribe:
la sección está leída-único, pero para el traslado de un mapa de profundidad abajo.

*La imagen seleccionada* sienta junto a la verja: la imagen cabida en el color de fase, sus hechos debajo
lo — Fuente, Marco (índice y tiempo, para un marco), Medida, Formato, Añadido y a escaso, *copyable
Contenido *hash — y un encabezamiento con su #puesto (**n de total*), anterior y luego, y el foco
*toggle en su fin derecho. *Foco* (Introduce, el bien, una segunda prensa en el azulejo seleccionado, o el
*toggle) ensancha la imagen al *pane y pliega la verja a un raíldedos columnas junto a él, donde
cada imagen pero el seleccionado uno da un paso atrás; el mismo *toggle, Introduce o *`Esc` lo pliega atrás. Las
dos columnas nunca sitios de intercambio, así que el *toggle aquello expandió es bajo el puntero para colapsar.

*Una imagen con un mapa de profundidad* lleva una **lista de** mapa de la Profundidad bajo sus hechos
(*`screens/images/DepthFacts.tsx`, un *`DescriptionList`): la acción de píxeles válidos con su cuenta
(*83.3% *· 5 de 6*), la gama en metros sobre píxeles válidos (*Ningún píxel lleva una medida* cuándo
ninguno es válido), el origen (*Medido*, *Importado, no declaró medido* o *Estimado por un
modelo*), la fuente (*No grabado* cuándo *unnamed) y la medida, encabezó *metros, a lo largo del
cámara  *z eje*. Las cifras son el servidor   descriptor (*`GET
/projects/{id}/assets/{asset_id}/depth`), pidió sólo cuándo la ventaja  *`has_depth` es cierto; una
imagen sin un mapa asoma nada y pide nada, y un rechazó leído es una frase en su
sitio. **Saca mapa de profundidad** bajo la lista pide primero, en una carta del
botón — *Saca el mapa de profundidad?*, que la imagen y su estancia de #sello y que una emisión que aguanta el
mapa mantiene su copia propia, entonces Anular (enfocado) y el destructivo *Saca mapa de profundidad*.  Está
ofrecido siempre que  hay un mapa, porque la capa viva no es *gated por lote, trabajo o estado
de progreso ([el *decision](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md));
el éxito es una tostada  y las hojas de lista sin pedir el descriptor otra vez, los listados
de ventaja *refetch así que su *`has_depth` sigue, y una negativa es una tostada  llevando su prosa.

*Un punto-escáner de nube* toma el sitio del cuadro como su *cached superior-abajo *thumbnail (*`ScanPreview`),
y *fetches ningún punto hasta **Abierto en 3D** les pide; la vista viva entonces se apaga en encima lo, en
sitio, y **Atrás a regresos** de cuadro. Las estancias abiertas abren a través de foco y cierra con la imagen
próxima. Sus hechos leen Puntos y el formato del escáner donde una imagen lee Medida y Formato. Cada
control sienta en la vista, y cada cual es el *readout de qué  controla: el ángulo — 3D, Copa, o
Ambos lado por lado (*stacked en el detalle estrecho) — en su copa; en su pie una píldora de leyenda, la
rampa de color con los valores en sus fines (el 2.º–98.º *percentiles la tela lo extiende encima,
en metros para cota), el cual escoge Cota, Intensidad o *RGB; y una píldora de puntos, *27,400 *pts*,
el cual lista las densidades el escáner puede ser leído en — 1/16, 1/8, 1/4, 1/2 y todo de él, en dos
cifras significativas dentro de la ruta  1,000–2,000,000 — cada cual con su acción del escáner y
qué  cuesta para cargar. Una densidad nueva mantiene los puntos actuales y cámara hasta su propio llega.
El bien aguanta estos controles, así que un escáner es bien no se es el botón de foco. Un *dataset
las3 #D #sello del miembro están dibujadas en la vista y seguir el cambio de #sello del miembro. Sin *WebGL2
la vista es el *thumbnail.

*Tonos.* Las leyes de verja en un claves sólo mientras uno de sus controles de imágenes enfoca — un encabezando, un botón o
la carta mantiene su propio — y, con nada enfocó, las flechas paseo quieto y traer foco en.
Selección de movimiento de las flechas y enfocar junto a través de fuentes (arriba y abajo mantener la columna); excursionismo
de la última imagen aquello ha llegado para una fuente pide su página próxima y tierras allí. La
sección lee y cambia nada; una imagen no sabe su lote, así que no ofrece ninguna manera a uno.

**La visión general es el proyecto   consola, compuesto de componentes de proyecto**
(*`patterns/project/`), y  cambia nada pero para los lotes' controles, describió abajo.  Está dibujado
la manera  los Proyectos y listas de Modelos son: ancho lleno bajo la barra de proyecto, ninguna carta, una capa
de celdas con un *hairline entre ellos, y cada texto que empieza en el *pane  un *inset. De
*`xl` la página es exactamente la ventana entre la barra de proyecto y la barra de estado - el documento
nunca rollos; la mesa de lote y el rollo de imágenes dentro de sus celdas propias - con un piso bajo
qué los rollos de página más que aplastantes la mesa.

**Un proyecto con nada en él tiene ninguna consola todavía: su Visión general es la manera  en, como tres pasos**
(*`screens/firstRun/FirstRunSteps.tsx`), en el orden la obra toma. Abajo un raíl, *Definir
las clases* viene primero y es el paso  eres encima, o, una vez el proyecto tiene clases, está hecho, les
nombra y ofertas para editarles; *Añade las imágenes* viene segundo, abiertos del inicio y diciendo ambas obra
de órdenes, y acaece el paso  eres encima una vez las clases son en; *#Sello el primer lote* viene último,
dice  abre una vez un lote de imágenes está aprobado y ofrece nada. La manera de cada paso encima es un **enlace** bajo su
frase - *Añadir imágenes* al Añadir la alocución de diálogo de imágenes (*`?add=images`), *Definir clases* y
*Editar clases* a la sección de Clases - tan  abre en un tabulador nuevo como cualquier enlace, y un clic sencillo
es *routed en sitio; la vista no llena ningún botón. Los pasos están sólo en una columna, con sala
entre ellos (40*px, en contra 4 y 12*px dentro de un paso), y los estands de bloque en los estados vacíos'
#algo, su primera línea en la línea cada vista vacía dibuja su dibujo encima. Una vez las imágenes son en y las clases no son, la consola *renders con una invitación encima
lo, *Definir vuestras clases*.

**Cuatro celdas** a través del superiores - Ventajas, Hechos, En *dataset, Clases - cada cual con su icono y
nombre, su cifra, y una línea de contexto, con metro a escaso al frente de él dónde la cifra es una
acción  de algo; la celda de Clases, último, abre un donut de sus clases encima cercan (abajo). Tres es una puerta a la sección que les posee: la celda entera es el
objetivo  (Ventajas a Imágenes, Clases a Clases, En *dataset a *Dataset), con una flecha encima cerca.
*Hecho* es una cifra sencilla, porque los lotes que respuesta  es la mesa  bien abajo.
**Hecho cuenta las imágenes una persona ha decidido**, leído de progreso de lote: a través de cada lote
aquello ha sido cortado a trabajos (un borrador tiene ninguno), las imágenes que es tampoco *unannotated ni
meramente *pre-*labeled por un modelo (un *skipped imagen y uno aguardando cuenta de reseña como hecho). Su línea de contexto dice
cuántos queda y en cuántos lotes abiertos, así que el dos siempre añade arriba; tampoco utiliza la
estadística de proyecto' *`annotated_pct`, el cual cuenta el modelo recluta nadie ha revisado. El En
*dataset la línea de contexto de la celda dice cuántas imágenes han llegado desde la emisión más tardía (*120 desde
*v2*), o *todo en *v2*. **Qué necesita alguien es una placa  en la fila de #sello de una celda**, nunca una fila de su
propio, así que las celdas se quedan compactas y nivel: **N para revisar* en Imágenes cuándo los lotes declaran *`approve`,
**N para empezar* encima Hecho cuándo  declaran *`start`, **N para promover* encima En *dataset cuando acabó
los lotes declaran *`promote` (o **Unreleased* cuándo las imágenes de controles del tronco ninguna emisión tiene). La placa
abre sus pasos en un *popover - encima cercar después de retraso a escaso, encima clic, y encima Introducir - un por
lote, cada cual un puntero etiquetado de qué el lote declara (*Reseña y aprobar*, *Reseña e
inicio*, *Reseña y añadir a *dataset*) a la #panel de aquel lote, el plus *Publica una emisión* al
*Dataset  emisiones donde  aplica.

Bajo las celdas, en las mismas cuatro columnas así que cada verticales *hairline continúa uno encima, la
**mesa de Lotes** toma tres y un raíl toma el cuarto. Los lotes No tienen ninguna sección de su propio,
así que esta mesa es donde  están listados y abrió. Su banda lleva el nombre y cuenta, entonces
sus herramientas como iconos tranquilos (*`DESIGN.md`, *herramientas de Banda*) - una búsqueda por nombre, el cual *`/` abre de
*anywhere en la página; el **filtro** de Espectáculo, el cual abre directamente encima *Todo / Abierto / En *dataset*; y
el *Coche-icono* de #sello cuándo  aplica ([*below](#auto-labeling-from-the-overview)); entre la banda y la mesa sienta el coche-línea de #sello mientras
las imágenes son esperando a #sello. La mesa tiene las páginas de lista' icono-y-encabezamientos de columna de la palabra, los cuales
se quedan arriba mientras él rollos. Cada fila es el lote   nombre
con su medida y *schema alfiler - la medida contada en qué los controles de lote, leídos de
*`BatchOut.modalities` con el lote él (*12 imágenes*, *12 escáners*, o *12 ventajas* para un lote
que aguanta ambos) - su estado, uno metro sencillo de cuánto está hecho (o *Reclutando
*n/*m* mientras un modelo *pre-#sello él, o *No empezado* para un borrador), y las iniciales de quienquiera aguanta
sus trabajos (un *dashed círculo para un *unassigned un). Bajo la última fila la columna *hairlines corrido encima
al pie de la celda, lista tan a escasa mesa de hojas más que página de espacio. La mesa está conducida del
 teclado: *J/*K o el movimiento de tonos de la flecha entre filas, Introduce abre uno, y *`/` enfoca el
filtro. **Abriendo una fila abre la #panel de detalle del lote** - excepto la fila de un borrador, el cual abre su
aprobación directamente, y la #panel una vez  está aprobado (la #panel de un borrador es todavía logrado de la carta de la
fila, *Trabajos y detalles*, o su *`?batch=` alocución) - como **capa sobre la página**, la excepción propia de la
#panel de lote a [*`DESIGN.md`](../../DESIGN.md#detail-panels):  proviene el
derecho sobre la página  *scrim, como diálogo , una prensa *anywhere exterior  lo pone fuera, y su
borde izquierdo *resizes él (el ancho es la persona  es, recordado). La #panel es el lote   casa única:
un lote no tiene ninguna página, y el viejo *`/projects/:id/batches/:batchId` la alocución redirige aquí. **Una
barra a través de los controles** superiores, en su inicio, el cercano (*`≫`), anterior y luego (*J/*K anda los lotes
sin cerrar él) y **n de *N*; en su fin, cada acción en el lote. Debajo lo el lote lee
Como página: su nombre como título grande, y sus **haciendas** un por fila, un icono y una #sello junto al valor (leído, no
editado, así que no encienden encima cercar, excepto Estatal  Imágenes y paso próximos, los cuales son también controles), y *Vacíos* donde una hacienda no tiene ningún valor todavía. El estado es uno  de ellos - un chip estatal cuyo *glyph dice la fase
(el *dashed red, la red, el pastel de marcaje, la flecha al *dataset, el control) y cuya
carta dice qué  significa, no una placa junto al nombre. Señalando en la fila Estatal o enfocando  trae en, junto al chip,
el paso próximo del lote: el control de delantero propio de la barra por su nombre propio (*Aprueba*, *el inicio que anota*, *Anota*,
*lote Completo*, *Añade a *dataset*), el cual  pulsa, y nada mientras la barra *withholds lo; *Abierto el *dataset ↗* una vez
el lote es en él (*`patterns/project/useForwardStep.ts`). Hecho es la mesa de lote  propio *readout (*`LabeledReadout`): *18 de 48 *· 38%*, la
manera cada superficie dice progreso hecho - la mesa está Hecha columna  y el trabajo rema demasiado - con su red, y,
señalado en, la misma carta que rupturas las imágenes por estado de anotación. Imágenes (Escáners o Ventajas, por la regla de la fila) dice *48 imágenes* y es la manera a ellos: *Abierto en
las imágenes ↗* llega junto a él encima cerca o foco y abre la sección de Ventajas angostó al lote, *`?batch=`. Qué
llega encima cercar esperas 4*px a la izquierda, entra en 200*ms y hojas en 120*ms, y es sencillamente allí sin un puntero
(*`patterns/project/SheetFacts.tsx`).
Asignado dice quién aguanta los trabajos, y cuántos nadie hace. El resto - Reseña (aceptado, esperando, *skipped), el *schema
versión, Clase (una corrección o no) y cuántos de sus imágenes son En *dataset - es siempre el mismo
 cuatro, y espera detrás *4 más haciendas* (*Escondrijo 4 haciendas* una vez abiertas), el cual abre en
sitio, no puede ser *tabbed a mientras plegado, y las estancias abren tan *J/*K anda los lotes. Un *hairline,
entonces sus **trabajos**, uno 44*px fila cada cual sin marco y ninguna regla entre ellos: el número del
 trabajo, su estado como *glyph (una red no empezada, un empaste de pastel por el barrio, el control una vez
hecho), quién lo aguanta, qué lejos lo ha venido (*`done/images`, leído por trabajo; señalado en,  abre la ruptura del
trabajo por estado de anotación), cualesquier borradores *para revisar*, y donde las ventajas de fila - *Abiertos* al editor en aquel trabajo,
o *Vista* una vez  está hecho, leído-único. La fila entera es la manera  en, y ↑/↓ andar las filas; un anfitrión
Sin editor para enviar un trabajo a dice su estado en palabras en cambio. La #panel abre con foco en
el paso de delantero del lote, y la evasión lo cierra.  hay no *footer.

**El fin de la barra superior lleva cada acción en el lote, cada cual un botón de icono del fantasma nombrado por su
*tooltip** (*`patterns/IconAction.tsx`) - exceptuar *Anotar*, el cual dice su nombre porque  es
donde la mayoría de visitas a un lote de marcaje están yendo, y *Correctos* (abajo). *Coche-la #sello* viene primero, cuándo el lote declara
*`pre_label`; entonces el *lifecycle controles, cada ofrecidos del lote  *`allowed_actions` - nunca
de su estatal leído aquí - y cada cual con su propio *gating, negativas y resultado. Un *withheld estancias
de control, inutilizados, y su *tooltip dice por qué. **La #panel tiene no *footer: qué un control dice es una
tostada** (*`SheetLine`, la casa *`Toaster` en el inferior derecho). El resultado de una prensa y una
negativa están criadas una vez por lote - *keyed por su *id y nombrado para él, desde la #panel puede haber
movido encima por el tiempo  está leído - con sus palabras y la manera encima (*Abierto el *dataset ↗*), y sus palabras
siguen el informe del control si  resuelve después de la prensa; unas estancias de negativa arriba dos veces tan mucho tiempo. Un
estado duradero (*Todo 48 imágenes en el *dataset*) dice nada en la #panel, porque Estado, su *Abierto
el *dataset ↗* y el En *dataset la hacienda ya lodice. Tan palabras nunca apretón bajo un 32*px
plaza, la barra superior se queda uno 48*px fila *whichever el lote es abierto, y la página nunca movimientos para un
mensaje (un dedo de #sello no es retroalimentación). Fuera de una #panel unas estancias de línea en sitio, como fila. En el primer o último lote, la flecha que va manos discapacitadas su
foco al otro, así que un teclado que anda los lotes mantiene su sitio. La interfaz dice *añade a *dataset* para el
*kernel  *`promote`.

**Primero, lo que fines o ramas el lote:** *Elimina lote*, tranquilo como el resto y en el
color destructivo sólo bajo el puntero o el foco, e inutilizado con su razón *wherever el
lote no declara *`delete`, su confirmación que entrega el foco atrás a él cuándo rechazado
con Evasión o *Anular*; y en un lote completado *Correcto*, un botón de fantasma que dice su nombre (su *tooltip: *Crea lote
de corrección*), cuya corrección nueva entonces abre en la #panel. Un *hairline les separa de lo que sigue,
y está dibujado sólo dónde  separa algo. **Entonces
uno envía paso por estatal**, como
el lote les declara: *Aprueba* ( abre el aprobar diálogo, porque la aprobación clava el
*schema, corta los trabajos y tiene ninguna ruta atrás - y, cambio encima, empieza el lote también), *el inicio que anota*, *Anota* (sólo cuándo
el lote ha exactamente un trabajo, directamente a él), *Completo* y, en un lote completado con
imágenes todavía fuera del *dataset, *Añade a *dataset*. Todos son tranquilos - ningún control en la barra está
llenado - y el paso de delantero es el  la #panel abre encima: *Anotar* mientras  hay obra dejó,
*Completa* una vez nada es excepcional. El lote declara *`complete` sólo una vez cada marco está
resuelto, así que mientras los marcos son todavía para hacer *Completo* es *withheld y su *tooltip les cuenta.

**Completo pide primero, y la respuesta aguanta la elección.** Una prensa abre una confirmación pequeña -
*Completo este lote?*, que cualquier trabajo abierto cierra con él y que un lote completado no puede ser
reabierto - con uno cambia, *Añadir el *labeled imágenes al *dataset*, encima por *default y manteniendo
la última respuesta de la persona; su botón dice *Completo* cualquier cosa el cambio dice. Encima,  completa
y añade en uno va; fuera,  completa y dice *Nada es en el *dataset todavía*, y *Añadir a
*dataset* parece junto a él. Un lote completado completamente en el *dataset tiene ningún paso de delantero: su
Estado dice *En *dataset*, con *Abierto el *dataset ↗* junto a él, en vez de ofrecer una prensa que
sólo podría informar que nada movido - un *curator tomando un de sus imágenes fuera pone *Añade a
*dataset* atrás, y que la prensa es cómo él está restaurado. Qué la #panel  no  es marcos de sorteo:
 hay ninguna verja de marco, ningún *bulk moviendo de marcos entre estados, ningún marco de sacar de un borrador
y no *thumbnail densidad aquí o *anywhere en la aplicación - por-obra de marco pasa en el *annotator.

Nada en una fila parece encima cercar. Una carta - la columna única de controles - lleva todo
la fila puede hacer: *Trabajos y detalles*, el paso de delantero, y *Coche-#sello*. La mesa es *paged del
 *footer cada mesa llena lleva (*`DESIGN.md`, **Paging una mesa*): *1–8 de 8 lotes*, filas por
página de 10, y los cuatro pasos, siempre allí porque es también la mesa  cuenta. El paso de delantero es un puntero  etiquetado del lote  *`allowed_actions` -
*Reseña y aprobar*, *Reseña e inicio*, *Reseña y añadir a *dataset*, *Anotar* - y abre la #panel del
 lote (o, para *Anotar* en un lote de un trabajo, aquel trabajo), porque Aprueba, Inicio y Promover
estancia en la #panel con su *gating y negativas.

La excepción de la página a cambiar nada es lotes , los cuales tienen ninguna sección para obrar en.
**Coche-#sello** - un modelo que recluta #sello en imágenes nadie ha *labeled todavía - está ofrecido para el
proyecto globalmente sobre la mesa, como la línea o el icono de la banda descrito
[*below](#auto-labeling-from-the-overview), y único donde algún lote declara *`pre_label`. Un lote
que lo declara también ofrece **Coche-#sello** en su carta de fila y su #panel, el cual abre el mismo
diálogo sobre aquel un lote, titulado para él. **Añade imágenes** y **Anotar** acabar la banda de lotes,
después de las herramientas de la banda y un *hairline (*`patterns/project/BatchesActions.tsx`), en su 28*px:
Añade las imágenes es un *`ghost` botón de icono nombrado por su *tooltip, siempre encima oferta y nunca la cosa urgente; Anota
es la página es una  control llenado, dibujado sólo mientras un lote es abierto para anotación. Un proyecto sin
 imágenes tiene ninguna banda, así que su invitación es *Añadir las imágenes* es el llenados uno.

**La carta de Clases es el último del cuatro, una cifra como el otros, y su distribución es
su cercar carta**: la cuenta de clase, y en la línea debajo lo la acción de la clase más grande y las
anotaciones  añaden hasta (*98% automovilísticos *· 436 anotaciones*, o *Ninguna anotación todavía*). Ningún mapa sienta
en la celda. Señalando en sus cifras — después de a escasos *intent retraso — o logrando su puerta del
teclado abre un cercar carta con la distribución entera (*`patterns/project/ClassDonut.tsx`): un
donut de las cinco clases más grandes en sus colores propios y cada clase pasada les plegado a uno
gris *arc (*+35 más*), así que  se queda legible de tres clases a cuarenta; una leyenda que nombra cada
parte con su acción; la cuenta de clase en el agujero, o la acción y nombre de la parte señalada en;
y debajo lo cómo concentrado la obra es — *4 clases  de 10 marca 80% de anotaciones* — o las cifras de la
parte apuntada. El *arcs sorteo de donde cada inicios, 260 *ms en la facilidad fuerte-fuera; abierto
del teclado la carta llega inmediatamente, y moción reducida debajo sólo se apaga. Un clic en las
cifras todavía pasa por la puerta. Las acciones son de
anotaciones sólo: una ventaja puede asomar varias clases, tan por-acciones de ventaja *overlap y  no
suma a una totalidad. Cuándo unas caídas de clase bajo el *imbalance umbral, la carta lleva un aviso
*glyph cuya carta es el proyecto   *imbalance nota ([*`DESIGN.md`](../../DESIGN.md#warnings)); la puerta de la
carta abre la sección de Clases, donde las vidas de leyenda llenas. El raíl debajo  aguanta la
**#panel** de Imágenes sólo. Él preestrenos las primeras imágenes del
proyecto en una verja que llena lo que las clases dejan y los rollos pasados lo, el
desvanecimiento de borde del corte; el marco y la medida de cada imagen son encima cercar, y cada cual, como la banda es *Explora*,
abre la sección de Ventajas.  Hay ninguna #panel de emisiones: el En *dataset los puntos de placa de la celda en el
*Dataset  emisiones. Los
componentes son dato -modelos de vista única en, *callbacks fuera - y *`screens/overviewView.ts` es donde
el cable acaece aquellos modelos de vista .
 Hay ninguna carta de actividad: no por-el proyecto alimenta existe en el cable.

### El *dataset, sus emisiones, y cogiendo el dato fuera

Una emisión es el único verdaderamente artefacto inmutable, y la pantalla refleja aquello: una
emisión ofrece ningún editar y ningún eliminar, porque  hay no *`ReleaseService.delete`
 - único un proyecto  propio *cascade saca uno, y el manifestar *blob sobrevive incluso
aquello.

**La sección es una línea  de versiones, en dos columnas.** La columna izquierda aguanta los hechos de la versión
abierta en su región superior y, *docked en su pie, *Emisiones*: la *copia laborable* — el
tronco como  está — y debajo lo cada emisión, más nuevo primero. La #muro de cuadros toma el
resto, y la imagen seleccionada abre junto a él.  hay ningún tercer *pane: los hechos de una versión sientan por encima de
la lista que lo elige, así que la #muro mantiene el ancho. **Las emisiones son *docked de modo que inaugurales uno
nunca mueve la lista:** los hechos difieren en cota de una versión al próximo, así que el rollo
de hechos en su región propia y las emisiones mantienen una región de su propio — *capped, interior de desplazamiento
él, su sitio puesto por su cota propia — y la entrada sólo pulsaron estancias bajo el puntero
(*`screens/dataset/VersionNav.tsx`). Plegando el muelle entrega su cota a los hechos. La sección es llena-*bleed y cabido a la ventana en *`lg` y arriba, cada interior
de desplazamiento de la columna él; abajo que ellos *stack.

**Una versión lee como cuatro números sobre la página y un raíl de #panel debajo les** — la capa de la
Visión general, así que el *Dataset lee como cada otra pantalla de proyecto: celdas en *hairlines, ninguna
carta, un *inset (*`screens/dataset/VersionKpis.tsx`, *`VersionFacts.tsx`; el patrón es
[*`DESIGN.md`](../../DESIGN.md#fact-sections-and-the-action-a-thing-is-opened-for)). Los números de la copia
laborable son lo que la emisión próxima congelaría: sus *Ventajas* contra la emisión más nueva
(*Mismo como *v0.4*, *+12 desde *v0.4*), cuánto es **Labeled* con un metro, sus *Clases* con las
anotaciones y cuántos por ventaja, y las *Emisiones* tan lejos. Su raíl es sus clases  — la #panel propia de la
Visión general, leído del tronco: una barra de la acción de cada clase y una leyenda en qué una
clase declarada nadie etiquetó está dibujado también, porque aquello es el vacío  una formación de persona en estas
necesidades de ver. Bajo las clases una #panel *de* Calidad plegada y entonces un plegado *Cambia* #panel; *los cambios* aguanta el registro de afiliación del tronco, leído-único,
más nuevo primero, en las emisiones' raíl: cada cambio es un punto pequeño  con dos líneas — el lote
 promovió, o cuántas ventajas salieron (*3 ventajas sacadas*) — y, más tranquilos, cuántos ventajas (*+39
ventajas*) o cuál, la superficie que lo escribió y cuando. Cada emisión publicada en entre es su
etiqueta como píldora en el mismo raíl (**v1.5 *· Publicado *· 2*d hace*), así que el registro lee qué cambios fueron
a qué emisión, y la píldora lo abre. Traslados uno tras otro por la misma superficie en el mismo
 pliegue de día a una entrada, una cita está dicha una vez por corrido de filas que acción él (el tiempo exacto
encima cerca), y nada está pintado: una ventaja tomada fuera es una decisión, no un error. La banda dice cuántas entradas allí son. El registro es el *kernel  propio y nunca editó;
el actor es la superficie  que lo escribió (*`rest`, *`cli`, *`mcp`), no una persona, y una operación
esta complexión no sabe está asomado tan escrito. Sólo el más nuevo diez espectáculo de filas hasta que *Espectáculo todo*. Los números de una emisión son qué  congeló: *Ventajas* contra la emisión antes,
*Anotaciones*, su *Ruptura* (las acciones y la semilla) y su **Schema* con el *VisionSet aquello
lo construyó. Su Prueba de *controles del raíl* — el control de integridad de esta sesión, *No verificado*, *Verificando*,
*Intacto*, *los problemas encontrados*, con **Verificar** junto a él, y el manifestar *hash con dos botones
de icono, copia y descarga — entonces *Calidad*, y *Exportación*, abierto por *default desde entonces  es lo que  una emisión está abierta
Para, aguantando el modelo, la receta y el botón con el estado del trabajo como su respuesta abierta o
plegó. Cada pliegues de #panel, y plegados, su banda dice su respuesta; una #panel que abre abajo en la
 columna a escasa es *scrolled a ver una vez lo ha crecido.

**Ambos raíles llevan una #panel *de* Calidad plegada: el [calidad *report](quality.md), leído-único**
(*`screens/dataset/Quality.tsx`). Plegado, su banda dice la respuesta del informe como chip — *2
bloqueando*, *3 avisos*, *Ningún problema encontró*. Abierto,  lista los hallazgos bajo *Bloqueadores*,
*Avisos* y **Info*: el mensaje de cada hallazgo, su remedio, cuántos cosas  es aproximadamente, y si
unos residuos de guardia encima  — * Rechazó hasta que  está tratado*, *Rechazado a no ser que alguien consiente*, o
*Informó sólo*. Un hallazgo aproximadamente obra de lote o las #sello enlaza a la Visión general, donde los lotes están
listados; uno sobre el *schema o sus clases enlaza a Clases — un borrador  único, desde una
emisión está congelada y nada allí puede ser fijado. Una ventaja No tiene ninguna alocución de su propio en
la aplicación, así que #ninguno enlaces de hallazgo a un. El informe de la copia laborable está leído con el resto de la
copia laborable, porque  es *metadata sólo; una emisión  *re-lee cada *blob, como verifica hace, así que
 espera para **Control** y dice *No comprobado* hasta entonces. Alcance de emisión sólo: el formato de qué un modelo
perdería es los consentimiento y aviso propios de la #panel de Exportación. La #panel No concede ningún consentimiento y cambia
nada; editorial y exportador mantener sus guardias propios y diálogos. El informe de una copia laborable que no
podría ser leído está dicho con *Probar otra vez*; una emisión es, en rojo junto a **Control**, el cual pide otra vez.

**Qué vale saber y aguanta nada atrás es un aviso *glyph junto a qué  es aproximadamente**
([*`DESIGN.md`](../../DESIGN.md#warnings)): ventajas sin #sello y una clase nadie etiquetado en
sus números, un *schema un publica movería a en *Emisiones*, un formato que no puede llevar cada
forma junto a *Modelo*, recetas que no podría ser leído junto a *Receta*, ventajas que ha dejado el
*dataset desde una emisión junto al título de su #muro. Qué bloques — una negativa, un consentimiento, una descarga
fallada — se queda una frase bajo su fila.

**Editorial pide consentimiento cuándo la obra abierta no ha sido revisada.** *Publica* en la barra
de proyecto abre un diálogo para la etiqueta y una ruptura opcional. Si un lote abierto aguanta obra salvada nadie ha
acabado en ventajas el *dataset controles, la negativa (*`RELEASE_HAS_UNREVIEWED_WORK`) está contestado en
el mismo diálogo:  dice cuántas ventajas en cuántos lotes abiertos, lista los lotes los nombres
de negativa, y ofrece uno *tick, *Publica en todo caso, congelando que obra como  está*. El botón lee
*Publica en todo caso* y se queda inutilizado hasta el *tick está hecho; sólo entonces es la petición envió otra vez
con *`allow_unreviewed: true`. El consentimiento está pasado por aquella petición y nunca recordado, y no
otra negativa ofrece uno. *`RELEASE_HAS_DELETED_LABELS`, un miembro cuyas #sello un lote abierto
eliminó, ofrece no *tick:  lee como una frase de negativa normal en el diálogo.

**Los estados son chips ** (*`patterns/StateChip.tsx`, [*`DESIGN.md`](../../DESIGN.md#states)): un
*tinted tierra, un *glyph aquello llena como la cosa se acerca hecha — *lucide  *dashed red, un pastel en
barrios, un control, una marca — y la palabra; qué  significa allende la palabra es una carta  encima cercar o foco.

La historia es un raíl  de versiones, más nuevos en la copa: la etiqueta de cada versión sienta en el raíl como
píldora (**v1.2*; la copia laborable es es un *dashed *Ahora*), el raíl que corre detrás lo, y la píldora de la versión
abierta llena con la tinta. Junto a él, uno tacha cada cual: un chip estatal
único donde uno es pertinente — la copia laborable es (*Cambiado desde *v0.4*, *Mismo como *v0.4*, *Nunca
publicado*) y una emisión que falló su control (*control Fallado*) — el cambio que asuntos la mayoría de
con cuántos más (**Schema *v3 → *v4 +2 más*), la ruptura de la emisión como barra pequeña de sus tres
acciones (un *dashed pista para ninguno), y su día; mientras  es abierto, la línea dice la medida de la versión
en cambio. Un *schema o movimiento partido *outranks una cuenta, porque
 cambia lo que unos trenes de modelo encima; una emisión que cambió nada no *dice Ningún cambio*. El segmento
a la copia laborable es *dashed: nada por encima de la emisión más nueva está congelado.

La versión abierta es una superficie blanda  detrás de sus palabras sólo — nunca sobre el raíl, el cual mantiene su
columna propia así que las carreras de conector *unbroken — y desdobla en sitio bajo su línea: las cuentas  obtuvo o perdido, el *schema
 movió, su control cuándo uno corrió esta sesión (*Intacto*, o *Algunos archiva ya no partido*), y su
ruptura en tres incluso columnas (*Tren 60% *· 35*) con
qué  era cuándo lo movido (*Era 80/10/10*) y su semilla. El informe de ruptura de la emisión abierta da acciones y cuentas; una acción pedida está añadida dónde él difiere (*70% pedido*), y estands sólo, marcados *pedidos*, sin uno. Cada cual
lleva un *info *glyph cuya carta dice él en una línea (*cambio Neto desde *v1.2*: *Añadido *minus
sacó.*). Los detalles sientan fuera del botón de la línea, así que su *glyphs es parones de su propios,
y una entrada plegada es es inerte. La historia nunca empieza una verificación:  lee el mismo
encima-la demanda comprueba los hechos de la emisión corridos.

El color es el mapeo de estado  y nada más. El raíl, los nodos y cada cambio son neutros
— una cuenta que remontó no es un éxito y uno aquello bajó no es un error — y los pliegues de
una ruptura son uno neutro en tres fuerzas, porque un pliegue es una clase , no un estado. Las diferencias
son **netas** — una emisión lleva cuentas, no una afiliación un cliente puede comparar — tan *+28 ventajas*
es cuánto más grandes la versión es que el antes, nunca una lista del cual ventajas o los
lotes  provinieron. La copia laborable nota no *schema o ruptura, porque  ha clavado tampoco
todavía; su ruptura está escogida cuándo él está publicado.

La #muro de una emisión es sus imágenes **que sigue en el *dataset** — el listado es el
tronco  es, angostado por *`release_id` — y la jefa dice que cuántos han dejado desde entonces cuándo las
cuentas difieren. En la copia laborable un punto marca una imagen la emisión más nueva no tiene.

**Publica es en la barra de proyecto; la exportación es en la columna.** La acción de delantero de la copia laborable es
**Publicar** (con su icono, nombrado *Publica emisión* para *assistive tecnología), la barra es una  control llenado. Una emisión es es su *sección* de Exportación, con el
resto de sus hechos, así que la barra dibuja nada para una emisión. La forma de la exportación (*`ExportForm`, un
*render *prop) envuelve los hechos de la emisión sólo: una Exportación plegada mantiene su ente — y su trabajo —
montaron, y abriendo otra versión nunca *re-montes la columna o la #muro. *`DatasetScreen` Todavía toma
*`tab`/*`onTabChange` como cada otra pantalla, así que ningún anfitrión tiene que cambio; cada nombre abre la
copia laborable, y *`analytics` gira su #muro al *Analytics vista.

***Analytics Mide la versión abierta junto a las ocurrencias detrás de cada número**
(*`screens/dataset/analytics/`). El cambio es [navegación.*md](ui/navigation.md#inside-a-project) Es;
la vista está descrita en [*Dataset *analytics](analytics.md#the-browser-view).

**Una receta está escogida, escrito y editado dónde  está utilizado: en la exportación de una emisión.** Una receta
es un recurso de proyecto nombrado  — ningún estado, ningún *`allowed_actions`, cada escribir incondicional
(*`docs/content/preprocessing.md`) — y  existe para una exportación, así que no es dejado de lado junto a
las versiones. La receta de *la sección de Exportación* es un seleccionar: *Ninguna receta* primero, entonces las recetas del
 proyecto por nombrar — qué uno , el modelo sus pistas provinieron y la exportación que último corrió
 es su carta  junto a la opción destacada. El "+" junto a la #sello del campo escribe un nuevo un.
Una vez una receta está escogida, qué    es una línea  bajo el seleccionar, con *Editar receta* y
*Eliminar* detrás del "⋯" en su fin (*`screens/dataset/RecipeChoice.tsx`).
Escritura y editando abre la receta en un modal sobre la página
(*`screens/dataset/recipe/RecipeDialog.tsx`); una receta salvó  hay el las carreras de exportación,
y un eliminados uno cae atrás a *Ninguna receta*. Evasión, el botón cercano o una prensa exterior lo
cierra, y el encierro pide el modal si su borrador aguanta *unsaved
obra (*`RecipeEditorHandle`, pedido en aquel momento, nunca *mirrored a la página) y, cuándo él
, pide **Discard cambios a *yolo-640?* Primero — *Mantiene editar* deja todo tan  era.

**El editor de receta utiliza una página.** El encabezamiento lee *receta Nueva* o *Editar receta*, con
*Nombre* y *Modelo* abajo lo. Los encuadres editables y el preestreno sientan lado por lado. Bajo un ancho
modal de 40 *rem, los movimientos de preestreno bajo los encuadres y ambos rollo junto. En el diseño
más ancho los encuadres *pane rollos independientemente, manteniendo la barra inferior visible. El modal nunca
es más ancho que la ventana menos 2 *rem; nada en él acaba pasado su borde derecho, ninguna opción de un
*toggle el grupo es más estrecho que su #sello, y el *augmentation los cambios acaban encima un borde. *jsdom
No puede medir que, tan *`frontend/app/e2e/dataset.spec.ts` hace, en Cromo en 1440 y 390 *px.

Las ofertas de barra inferiores *Anulan* y cualesquiera *Crean receta* o *Salvar cambios*. El salvar la acción
acaece disponible cuándo los cambios de borrador y cumple validación. Introduce en un campo entrega el
borrador. Evasión, el botón cercano, *Anula*, y una prensa fuera del uso modal el mismo flujo
cercano y pedir antes de *discarding *unsaved edita.

**El primer problema abajo la página aguanta el salvar.**  Está dicho una vez, junto a los botones — dos
líneas como máximo, en los botones' cota, así que un problema nunca mueve la barra — en el color
destructivo (*el ancho es un número entero  de 32 a 8192.*); El campo  es aproximadamente es *`aria-invalid`
y puntos en él (*`aria-describedby`). El nombre viene primero, entonces la medida, entonces el
*augmentation  *bounds. Qué el último salvar estuvo rechazado para está dicho en el mismo sitio, hasta los
cambios de borrador. Para una receta una exportación corrió, la #tira tiene un *Utilizado por* tachar — *El *v0.5 *YOLO11
exportación y 2 más temprano* — leído de su *`used_by`, con el objetivo es cataloga #sello o, para una
exportación que nombró un formato, el formato. La forma de exportación lee las recetas otra vez cuándo una exportación
a través de una tiene éxito, así que la línea es corriente  por el tiempo la receta está reabierta. El partido es
por nombre, así que la línea sigue el *caveats
[*preprocessing.*md](preprocessing.md#which-exports-ran-a-recipe) Estados.

**Cada control que no aplica estancias donde  es**, *dimmed e inutilizado en el control
él — la medida bajo *Original*, las variantes con nada cambiaron encima — así que ningún navegador toma
un *keystroke a él.

*El nombre* es un *mono campo que dice *Sugerido* dentro lo mientras el nombre está sugerido de las
elecciones (*`yolo11-640-aug2`), hasta que alguien escribe. *El modelo* es la sección de Exportación  está agrupado *picker
(*`patterns/ExportTargetSelect.tsx`) en su *`compact` forma — una línea, el nombre del modelo sólo —
opcional, con *Cualquier modelo* como la primera opción de la lista, el cual lo aclara. En aquella forma las opciones de
la lista son los nombres sólo demasiado: qué un modelo toma, y el formato  escribe, es una carta junto a
la opción el puntero o los puntos destacados de teclado. La primera carta espera 400 *ms y el próximo
unos siguen el punto destacado inmediatamente y sin moción, la manera *tooltips , así que escaneando la lista
no es un *flicker de cartas; un lector de pantalla oye las tareas con la opción, y uno Huye
cierra la lista, carta y todo. Qué el modelo escogido toma y cómo  entrena — *clasifica *·
detectar *· segmento*, entonces **Letterboxes a 640 en su propio.* Cuándo *`trainer_resizes` está puesto, más
*Trenes con *letterbox en 640.*, o el formato  escribe — es detrás de un *info *glyph junto a la
*#sello* de Modelo; el título de la carta es las tareas, no el nombre, porque el seleccionar ya asoma
el nombre. Unos inicios de receta nuevos del modelo el proyecto último exportado una receta con, cuándo
 hay uno. Escogiendo un modelo *preselects la medida de sus pistas — *`recommended_strategy` como el aptos
y *`recommended_size` en el ancho y cota. Las pistas están leídas del cable; nada en el
navegador computa una medida. **Cambiando el modelo reescribe la sugerencia sólo para campos nadie ha
escrito en**, así que una medida escogida a propósito sobrevive un cambio de modelo (*`recipeDraft.ts`,
*`touched`).

**Los controles.** **Resize* (Cada imagen, cada pliegue) es el apto como cinco cartas que dibujar qué
ellos  (*`FitArt`, *`art.tsx`) — una fotografía ancha que cumple el marco de la medida abajo, encogido
con el resto empolló tan acolchando para *Letterbox, doblado para llenar él para Tramo, pasado crecido el marco
para Llenar, dibujado bien pasado él en cada lado en su medida propia para Cosecha, *unframed para Original.
 Son un *toggle radios — de grupo, tonos de flecha entre ellos — cinco a una fila, o tres dónde la
columna es estrecha. Qué la #acceso escogida  es detrás del *info *glyph junto a *Apto* y es la descripción del
grupo para un lector de pantalla; el dos *cropping cabe' las líneas dicen que las #sello cortadas
mayoritariamente fuera está caído. Debajo lo, el ancho y cota como campos numéricos en píxeles y las
medidas comunes (320 a 1280) como segundo *toggle grupo. El tampón no es pedido: un *letterbox o una cosecha
mantiene el gris la receta tiene (114 para un nuevo un). *Aumenta* (entrenando imágenes sólo) es **uno rema
por operación el servidor es catalogar listas** (*`GET /augmentation-operations`, leídos una vez una sesión),
en su orden — hoy *Dedo*, *Brillo* (brillo y contraste) y **Rotate* (turnos de barrio) —
cada cual su *lucide icono, su nombre, un *info *glyph y **su cambio en el fin de la fila**, así que qué es encima
lee abajo un borde. El cliente mantiene palabras únicas por *op (*`recipe/words.ts`); qué el *op hace a
las #sello y su familia son el catalogar es, y un *op el cliente no tiene ninguna palabra para quieto coge una
fila, bajo su propio *id, con un icono por su familiar y un *info carta sin un dibujo. Qué un paso
 está dicho una vez, en su *info carta (*`ArtTip`):  lo dibuja — resultado → original, brillo como
uno más oscuro y uno resultado más ligero tan lejos aparte como sus títulos — de cantidad él con la respuesta
(*los espejos dejaron a derechos*), dice el resto en una línea y, debajo lo, el familiar y la versión
registrada; un lector de pantalla oye las mismas palabras como la descripción del cambio. Los parámetros de un paso
están dibujados de qué su versión registrada declara y abrir dentro de su fila mientras el cambio es
encima (por cota, 220 *ms, facilidad fuerte-fuera, y cerrado atrás): un *slider para un número acotado en ambos
lados, su abiertos más bajos atados uno da un paso en, con su valor en un chip en el fin de la fila (la cantidad del
 brillo lee ±5 a ±50 %); un campo numérico para un número que no es; un cambio para una bandera. Un
parámetro la operación nunca lee (*`inert`, como el dedo es y *Rotate  la cantidad es) no es dibujado.
Un paso mantiene la versión y *params  estuvo almacenado con, así que una receta abierta y salvado sin un
editar envía atrás qué  era. **Con una emisión y un modelo, una operación el *resolver residuos
allí estancias en la página, *dimmed, con el *resolver  razón debajo él** — uno frase sencilla por
código de razón, nombrando la geometría y las clases  es aproximadamente (tres, entonces *+*N más*), y el
*resolver  frase propia para un código el cliente no tiene ninguna palabra para — y su cambio inutilizado
mientras fuera (uno ya encima todavía puede ser cambiado fuera); una afección el *resolver adosa es un
aviso *glyph junto al nombre. El estado nunca es pinta sólo: la razón es texto  en la fila,
y la descripción del cambio lo lleva (o la afección), así que un lector de pantalla oye por qué con
el cambio. Un cambio discapacitado deja el orden de tabulador, así que los pases de teclado encima lo. Los veredictos son el servidor  es
(*`POST /releases/{id}/recipe-assessment`, uno pide con cada operación encima para las filas que es fuera,
y el borrador  propio para las filas que es encima), pidió otra vez cuándo los cambios de modelo; el cliente
juzga ninguno. El modelo es la receta   propio, más el la exportación ha escogido. Último, las variantes por entrenar
imagen, una elección de uno a ocho, con un *info *glyph cuya carta dibuja las tres rupturas, la
formación un  *stack creciendo por una carta por variante, y dice las variantes están escritas para la
formación parte sólo. Cambiando el primer *augmentation en conjuntos una variante y cambiando el
último fuera lo aclara, los cuales son el *spec  propios dos cruz-reglas de campo; cada otro atado del
ente de petición está dicho junto al salvar y lo aguanta. Aquellos son el ente   forma, no un *kernel regla
el cliente es *mirroring: el servidor todavía contesta 422 a un ente la forma no construyó.

**Un *preset y un saldo.** Por encima de la #acceso, *Inicio de un *preset* es un seleccionar sobre el servidor
*preset catalogar (*`GET /recipe-presets`, leído una vez una sesión; ausente hasta que  carga, y un falló
leído cuesta nada más): cada opción es el *preset  título, qué  hace y las tareas  adapta.
Nada aplica hasta que uno está escogido; escogiendo un reemplaza el borrador  *augmentations y variantes
con el *preset es y mantiene el nombre, el modelo, el *resize y el saldo, y la línea bajo
el seleccionar entonces dice el borrador empezado de él y es la persona es para editar y salvar. Bajo el
*augmentations, *Saldo* (entrenando imágenes sólo) es un *toggle grupo, *Fuera* por *default - equilibrando nunca
es automático - entonces *Uniforme* y *objetivos de Clase*. *Objetivos de clase* lista las clases de la
emisión  *schema versión (más el proyecto  más nuevo), cada cual con un objetivo numérico donde un campo
de espacio no nombra ningún objetivo, y cualquier póliza toma un Max *opcional variantes*. Una regla el ente
de petición rompería - equilibrando sin un *augmentation, ningún objetivo de clase, un número abajo 1 - está dicho
junto al salvar y lo aguanta (*`recipeDraft.ts`), y una receta almacenada con un saldo lee atrás
a los mismos campos.

**Qué  hacen.** El derecho *pane es un preestreno y, cuándo el diálogo estuvo abierto de la exportación de
una emisión, las cuentas para aquella emisión. El preestreno es el servidor   propio *render
(*`POST /projects/{id}/preprocessing-preview`) de primera imagen de formación de la emisión a través del
borrador, pidió una vez el borrador ha sido todavía para 300 *ms, con *Original* y *Variante 1…*n* para
escoger entre mientras las variantes son encima, y *Imagen 1…4* cuándo la emisión tiene más de uno entrenando
imagen. Cada imagen y la variante es uno de las semillas propias de la exportación: *Como exportó* variante de espectáculos *`k` de
aquella imagen exactamente como la exportación lo dibuja, con su *sampled valores por paso, las #sello un paso corta
fuera, cortado abajo o escondido, y un *muted tono (*`recipe … · image … · variant k`) que partidos el plan
los récords de informe de la exportación. *La fuerza llena* asoma cada paso en su fuerza declarada y dice
 es una ilustración  ninguna exportación escribe. Un cuadro encogió al tapónde512 píxeles dice la medida  está
asomado en y la medida la exportación escribe, y un borrador la exportación del modelo escogido rechazaría dice
tan junto al cuadro.  Es opcional: sin emisión, una emisión sin una
ruptura, un borrador que no puede ser enviado todavía, o un *render el servidor rechazó, el *pane dibuja el apto
en cambio — la opción bajo el puntero o foco antes de que  está escogido — en una fase cuyo *caption
es lo que la #acceso dibujada , dice una negativa tranquilamente en *muted prosa, y el salvar nunca es aguantado por
él. El cuadro es una ventaja  del proyecto a través de la receta sólo; las cuentas son la exportación ,
después de su formato angosta qué  lleva. Las cuentas — *Para *v1.0 *· *YOLO11* — es la evaluación de receta del
 servidor del borrador resuelto para aquel modelo (*`POST /releases/{id}/recipe-assessment`):
entrenando imágenes, las variantes añadieron, validación y probar dicho para ser sin cambios, las imágenes
escritas, y las #sello un *cropping *resize gotas o clips cuándo  hace. Una emisión sin una ruptura
da una cuenta, dicho como tal; un borrador una exportación rechazaría dice que negativa en prosa en vez de
 cuentas. Sin modelo, aquí o en la exportación, el *pane pide uno más que adivinar lo que un
formato escribe. Para un borrador de equilibrar las cuentas están seguidas por qué los planes de saldo - **N variantes
para #M imágenes de tren* y una mesa de las #sello de formación de cada clase antes de que y después de que, con su
objetivo - si o no la exportación rechazaría; una clase con un objetivo y ninguna #sello de formación dice
*Ninguna #sello de tren para copiar*, y uno el plan deja corto dice *abajo objetivo*. Una clase puede ascender
sin un objetivo, porque una variante copia cada #sello en su imagen. Abierto sin una emisión, el *pane espectáculos sólo el dibujo. La receta se queda el
proyecto es cualquier manera .

El ahorro es un crear para una receta nueva y un entero-reemplazar *`PUT` en el nombre almacenado para uno aquello
existe; *`PREPROCESSING_RECIPE_NAME_TAKEN` y cada otra negativa *render a través del
vocabulario junto al salvar. El éxito es una vista  de su propio — **yolo-640 está a punto*, o *Cambios a *yolo-640 está salvado*,
con qué la receta hace — con *Hecho* y *Mantener editando*. Elimina pide primero — la receta
sólo va, y una exportación ya corrida mantiene su copia propia; una negativa como
*`PREPROCESSING_RECIPE_NOT_FOUND` es prosa en el diálogo. La exportación envía el nombre escogido como
*`recipe=`, y nada para *Ninguna receta*; unas recetas leyeron que fallados está dicho, y las carreras
de exportación sin uno. El dos 409*s una exportación puede contestar —
*`AUGMENTATION_REQUIRES_SPLIT`, *`PREPROCESSING_STEP_UNSUPPORTED_GEOMETRY` — es negativas, nunca
consentimientos: prosa con el remedio, y ningún *checkbox.

**El tronco es una verja  de cuadros, mirados en uno a la vez.** Cada ventaja promovida es un
azulejo  — el cuadro, con cuántas #sello  lleva y su número de marco sobre su pie, ambos
leído del listado él — cuarenta y ocho a una página, en orden de ascenso. La verja es un *listbox,
como la capa de Imágenes es: una prensa selecciona un azulejo, las flechas mueven la selección por azulejo y por
fila (girando la página en su borde), Introduce pone la imagen en foco y pasos de Evasión atrás. En un
botón en el detalle, Introduce pulsa que botón. La
imagen seleccionada abre junto a la #muro **en el detalle propio de la sección de Ventajas**
(*`screens/images/ImageDetail.tsx`) — igual bien, encabezamiento, flechas y modo de foco, así que un
cuadro lee igual *wherever  está abierto — con qué sólo un miembro tiene entrar a través de
sus dos #inicio (*`screens/dataset/Member.tsx`): sus #sello dibujadas sobre el cuadro en el
*annotator  colores y formas propios, exactamente en el marco del cuadro, con *Escondrijo* y *Espectáculo*;
y bajo los hechos propios del cuadro, qué es encima él contó por clase, su *provenance — quién hizo
las #sello y qué modelos — y las emisiones que lo aguanta. Las #sello están leídas a través del
*dataset (*`GET /datasets/{id}/assets/{asset_id}/annotations`) y no a través de un trabajo, porque un
miembro de tronco no lleva ningún trabajo *id y una #sello *outlives la obra que lo produjo.  Es un espectador :
el escribe  ofrece es el traslado — en la copia laborable sólo, desde una emisión aguanta qué
 congeló — a través de una confirmación, porque corrigiendo una #sello es un lote de corrección   trabajo.

**La verificación es encima demanda.** *`verify` *re-Lee y *re-*hashes cada *blob el
manifestar nombres - *`BlobStore.exists` es *`is_file()` en una ruta *nombrada por* el *hash y
prueba nada - tan no es algo para correr porque una lista *rendered. Un roto
manifiesta está informado en su propio: las parones de servicio con *`checked: 0`, así que cada otro
número sería sobre un documento que no es el su *hash nombres.

**Una emisión el activo *schema ya no describe está rechazado con sus clases.** Editorial
revalida cada anotación de tronco contra el activo *schema, y el 409
*`RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA` lleva el por-cuentas de clase en *`detail.blockers` — el mismo
 *`ClassCount` forma el *schema el diálogo huérfano del editor lee. El publicar diálogo *renders
les debajo la frase, una línea por clase, y dice qué para hacer: correcto aquellos etiqueta en un
lote nuevo, sacar los marcos, o publicar una versión que describe las clases otra vez.

**Las fracciones de la ruptura están comparadas el *kernel  manera.** *`0.7 + 0.15 + 0.15` No es
*`1.0` en punto flotante binario, y el *kernel usos *`math.isclose(abs_tol=1e-9)`; un
control más estricto en el navegador rechazaría una receta el *API acepta.

***`allow_lossy` Es la tercera palabra de puerta**, y esto es donde  vive. *`confirm=`
Los guardias que destruyen dato, *`allow_destructive=` los guardias que angostan un contrato, y esto
un guardias *emitting una **copia incompleta de algo aquello se queda intacto**. El
*kernel nunca coge el tres junto y tampoco hace el *UI: tres diálogos,
tres cuestiones.

**Una exportación está dirigida a un modelo de objetivo, nunca a un formato.** El primer control de la sección
es *Modelo*: el catalogar *`GET /export-targets` respuestas, agrupados bajo **Ultralytics *YOLO*,
*Comunitarios *YOLO* y *Otros formatos*, las opciones nombra sólo en la medida de control de la aplicación, y
lo que cada modelo toma — las tareas  acepta o, para un formato sin vocabulario de tarea, las
geometrías  lleva — una carta junto al destacó. La elección está enviada como *`target=`; el formato  resuelve a es el servidor es para
salir, y el retirado *`yolo` el alias nunca es ofreció. Un familiar la complexión tiene no encabezar
para tierras bajo *Otros formatos* más que fuera de la lista.

*`GET /releases/{id}/export-compatibility` Contestaría la cuestión disipada antes de que cualquier cosa
está intentada; el diálogo no lo llama. El consentimiento aquí es intento-*shaped: el intento → leído
*`LOSSY_EXPORT_NOT_CONSENTED` de los 409 → piden → *retry con la bandera. El 409 lleva el
informe de compatibilidad como *`detail.compatibility`, juzgado para el objetivo escogido, y la
pancarta de consentimiento lo lee dos veces encima: uno sentencia nombrar el objetivo, qué  acepta y
cuánto de esta emisión  caería o degradar — **YOLOv10 acepta cajas sólo — 1,204
polígonos serían caídos.* — Seguido por las ventajas dejaron fuera de enteros, el cual #ninguno cuentas de
fila de la clase: uno sentencia por modalidad el formato no puede escribir (*`dropped_modalities`) y uno
para el *untagged (*`untagged_assets`) — *12 ventajas no llevan ninguna etiqueta y quedaría fuera.*
La cuestión toma foco y rollos a vista. Las clases perdieron seguir el
botón, pasado plegado tres filas o con *augmentations. *`FormatOut.lossy`, leído a través del formato del objetivo, hace
la cuestión previsible por adelantado, porque *lossiness está declarado por el **formato** — un
*bbox-el formato único pierde un polígono si o no hoy  *dataset controles un.

### Descargas, y el cuarto caso de uno encontrando

*`<a href download>` Envía no *`Authorization` encabezamiento, exactamente tan *`<img src>`  no.
Así que un archivo de exportación y un manifestar es *fetched a través del cliente escrito y salvado
con *`saveBlob`: un objeto *URL, una ancla, *`a.click()`, y un revocar en el próximo
*tick. *`a.click()` Más que un *synthesised caso - un *`MouseEvent` construyó en el guión no
es activación de usuario, y un navegador puede rechazar la descarga francamente.

### La página de anotación

Dónde *M4  el motor cumple *M3  *API. Tres hallazgos *shaped lo.

***`next_pending_assets` Es una obra *queue, no un explorador.** La manera obvia de
construir *`‹ filename n/m ›` es *`GET /jobs/{id}/next?n=<count>`;  es mal, porque
aquellas manos de ruta fuera de **ventajas** pendientes, así que la lista encoge como las obras de usuario,
*`n/m` cuenta abajo debajo les, y una ventaja ya anotada no puede ser *navigated
atrás a. La lista estable es el lote   la ventaja que lista filtrado a este trabajo -
*`BatchAssetOut` lleva *`job_id` y *`progress`, exactamente el par unas necesidades
de explorador.

**El *schema es el lote está clavado versión , nunca el proyecto  activo un.**
La aprobación clava la versión activa, y  mueve sólo a través de un explícito *`repin`. Un
*annotator juzgó contra un más nuevo *schema ofrecería clases el *API entonces residuos, y
la negativa sería correcta mientras la pantalla miró rota. El lote de trabajo → de paseos de página
→ *que versión*.

**El ahorro es un *diff en contra lo que los controles de servidor, y la respuesta está mantenida.** El
*annotator cliente de mentas-lado *ids y el *kernel mentas su propios (#40 declinó un
*`rebaseAnnotationId` por esta razón). Un salvar computa creado / actualizó / eliminado
contra el récord de la página del servidor y envía hasta tres todo-o-nada llama -
**elimina primero**, así que un fallo deja el documento más pequeño un *retry puede ser construido de.
El *kernel contesta cada cual con las filas  almacenó, en el orden  estuvieron enviados, y que
la respuesta acaece la página   récord (*`settledSave`): el almacenó filas, y qué locales *id el
servidor sabe por qué de su propio. **El documento él nunca es reescrito por un salvar** -
el plan próximo lee una forma creó aquí a través de aquel mapa, así que  dirige el servidor
*id mientras la forma, su deshacer la historia y su selección mantienen su propio.

#### Ahorro

**La página salva en su propio.** Una vez el documento ha sido todavía para 1.2*s, cualquier cosa
difiere del servidor está enviado. *Navigating Salva primero e inmediatamente - *`‹`, Luego, la
galería, atrás y los movimientos de la reseña toda espera para él - y *`⌘S` salva ahora.  hay ningún
Salvar botón: la barra es salva estatal dice donde la obra es (*`Edited`, *`Saving`, *`All saved`, o
*`Not saved` después de una negativa), y la negativa él es una frase en la
columna de aviso de la fase. Un leído-el marco único nunca salva; ningún estado sucio es posible allí.

Esto reemplaza un documentado *ningún *autosave* póliza, de quién tres razona cada cual tiene una respuesta
ahora más que ser agitado fuera:

1. **Un salvar utilizado a seguir por un reconstruir.** La página *refetched después de cada salvar para
   aprender el *kernel  *ids y reconstruyó el documento de la respuesta - así que un cronometrado salva lo
   habría reconstruido debajo el cursor, cayó un arrastrar, tomado atrás cualquier cosa dibujado mientras el
   salvar era fuera, y *emptied el deshacer historia cada pocos segundos. Ahora un *`FrameSession`
   por marco abierto (*`frameSession.ts`) construye el documento **una vez**, del primer leído,
   y mantiene el *kernel  la respuesta propia a cada cual salva como su récord del servidor. Un más tarde
   leído está tomado en único cuándo  llega mientras  hay nada para tomar atrás - no *unsaved
   obra, ningún salvar fuera, nada en progreso en la tela - cuál es también cómo un *stale *cached
   leído está corregido cuándo un marco está reabierto. Un leído aquello llega mientras alguien está
   obrando queda: qué la página escribe es un *diff contra qué  sabe los controles de servidor,
   así que una fila alguien más añadido nunca es eliminado de ahí.
2. **Cada llamada es todo -o-nada, y una negativa nombra un índice.** Así que un *autosave nunca
   dispara *mid-gesto - no durante un arrastrar, no mientras los puntos de un polígono están siendo colocados
   (la tela informa un gesto en vuelo, *`onGestureChange`), no mientras unas esperas
   de sugerencia para ser aceptados - y salva ir uno a la vez, cada previsto contra qué el
   antes de que  dejó. Un rechazado *autosave no **es *retried en un temporizador**:  espera para el
   documento para cambiar, así que la negativa encima la pantalla es sobre la obra sólo hecha, una vez.
3. **" Olvidé" y " cerré el tabulador"** es todavía cubierto como  eran: *navigating salva
   primero, y el *`beforeunload` el guardia aguanta el tabulador mientras cualquier cosa es *unsaved *o un salvar
   es todavía fuera*.

#### La reseña es un flujo , no un *API-borde único

*`annotated → review_pending → accepted | annotated` Es tres bordes legales de
*`ASSET_PROGRESS_TRANSITIONS`, y hasta que ahora el navegador ofreció **ninguno** de ellos.
El "En estado" de reseña sólo podría ser poblado a través del *API o *MCP,
y *`accepted` - el estatal que récords que un humano comprobó la obra - era
*unreachable por cualquier secuencia de clics.

El *annotator  reseña de trabajo lleva todo tres, como movimientos en el azulejo de un marco, cada dibujado del
marco  propio *`allowed_actions` (la barra y el encabezamiento del editor llevan ninguno):

- **Entregar para reseña** en un *`annotated` marco (*`submit_for_review`);
- **Regresar a *annotator** encima uno en reseña (*`return_to_annotator`) - nombrado para la
  ley más que para el borde  monta, la misma llamada *`capabilities.py` marcas:
  "atrás a anotado" describe la mesa, "regreso a *annotator" describe qué está
  siendo hecho;
- **Aceptar** encima uno en reseña (*`accept`), el cual es el origen único  que el borde tiene.
  La ofrenda Acepta en un *`annotated` marco - cuál la barra del editor utilizó para hacer -
  ofrecía una negativa, y un silencioso un.

** Hay una pantalla, no dos.** Qué controles parecen es el marco  estatal, así que
el *annotator y el *reviewer es la misma página que lleva qué  está mirando en.
Aquello es deliberado: el producto tiene no *annotator identidad para asignar obra a, tan
"*reviewer" es algo alguien está *haciendo* más que alguien  * son*.

Un marco fuera para la reseña no **es *writable** - *`review_pending` es fuera de
*`WRITABLE_PROGRESS` - así que la página está leída-único y su pancarta nombra el control
que deshace que, el cual es en el mismo *toolbar. *`accepted` Tiene ninguna salida en absoluto,
el cual es por qué corrigiendo la obra aceptada necesita un lote de corrección más que un
movimiento de progreso, y la pancarta dice que en cambio.

**El progreso del trabajo lee *resolvió* marcos, no el *`annotated` cuenta** - el total
menos *`outstandingWork`, el cual es *`SETTLED_PROGRESS` es complementa. Un *readout aquello contó
sólo *`annotated` va *atrás* cuándo un marco está aceptado, el cual es el  cosa un
progreso *readout nunca tiene que hacer.  Tuvo que
bug, y nunca mordió porque nada podría producir *`accepted`; la carreradeciclo
de servidor real lo cogió el momento los movimientos de reseña aterrizaron, en 3 de 3 acaeciendo 2 de 3.
Un modelo  *unreviewed la suposición está excluida de la cuenta la misma manera *`unannotated`
es, para la misma razón: nadie ha hecho una decisión sobre el marco todavía - y así que es un
marco que espera en una reseña, el cual es todavía obrar alguien lo debe.

#### Leído-único es un modo, no un accidente

El *annotator abre como **espectador** siempre que el marco  está asomando no declara
 *`annotate` - cuál el *kernel deriva de todo tres dimensiones inmediatamente:
el lote tiene que ser *`in_annotation`, el trabajo tiene que ser en *`OPEN_JOB_STATES`, *y*
el progreso del marco tiene que ser en *`WRITABLE_PROGRESS`. Uno cuestiona, tres causas.

**Y  es una transición , no sólo una manera de abrir** (#439). Prensado *`Finish job`
cierra el trabajo bajo una ventana que es ya abierto, así que el *workspace dedos al
espectador *en sitio* - página misma, ninguna navegación, ningún *reload, en cada marco del
trabajo más que el último un. Nada en la página computa aquello: la mutación
invalida los marcos' *declarations y el cable' la respuesta ha movido, porque
*`asset_actions` lee el trabajo  estatal. Antes de que #439 no movió, y la página
se quedó un editor vivo encima loobra acabó de ser dicho era encima.

Antes de que esto  tuvo no tal idea. *`batchState` Logró la página y estuvo consumido
sólo por el dos coche-efectos de inicio, así que un *`completed` el lote abrió un editor plenamente
vivo: la tela dibujó, la paleta herramientas armadas, la #panel eliminó objetos, y
el primero Salvar *rendered *`BATCH_NOT_IN_ANNOTATION` como placa cruda - con la navegación
bloqueada mientras cochinamente, porque moviendo entre los marcos comete primero. La manera única fuera
era para deshacer vuestra obra propia.

Qué un espectador parece:

- Una pancarta en el refrán superior  está viendo sólo, y **por qué**. Un lote cerrado y un
  marco resuelto son causas diferentes con remedios diferentes, así que  cogen frases
  diferentes ; el cerrado-lote uno nombra el lote de corrección, porque correcciónadelanteúnica
   es la respuesta  a "entonces cómo   fijo esto".
- *`readOnly` En *`AnnotatorCanvas` él, el cual es donde la garantía tiene que viva:
  entrada de puntero va directamente a la máquina de interacción, así que un *greyed-fuera de *toolbar
   todavía dejado un arrastrar dibujar una caja. Una **prensa primaria  nada en absoluto** y un
  *keystroke carreras sólo si  resuelve a una *acción* anfitriona. *Panning, el zum de rueda,
  *`mod+0`, cerca y el cursor todos se quedan vivos - un leídos-modo único no puedes mover
  alrededor en es un *screenshot.
- La paleta de herramienta escondida francamente (cada control encima  elige una herramienta de dibujo), y
  la #panel de lado es escribe ido: ningún eliminar, ninguna clase *reassignment, ninguna etiqueta *toggle.
  **Visibilidad *toggles estancia**, porque escondiendo es una decisión de vista el documento no tiene ningún
  campo para.
- Salvar, *Skip y Aceptar inutilizado, cada cual de su propio *declaration más que del
  modo.

La #panel del lote dice la misma cosa una pantalla más temprana: un trabajo que está acabado lee
*Hecho* más que ofrecer *Abierto* al editor.

**Viendo nunca empieza un lote.** Un azulejo de un *`approved` el lote abre el marco o escanear
leído-único - nada en aquel lote declara *`annotate` - y la página no envía ninguna transición encima
monte. La pancarta lleva **Inicio anotando** mientras el lote declara *`start`:  envía
*`POST /batches/{id}/start`, y una vez el *re-el trabajo leído declara *`start` la página toma el trabajo
(*`POST /jobs/{id}/start`) y acaece el editor en sitio, sin *reload. Un inicio rechazado está
dicho en la columna de aviso del editor y la página se queda un espectador. Si el lote estuvo empezado
en otro lugar primero, el *`INVALID_TRANSITION` no es dicho: la página *re-lee ambos el lote y el
trabajo, así que el trabajo está tomado tan  habría sido. Dentro de un lote que es
ya *`in_annotation`, abriendo un *`pending` el trabajo todavía lo toma, tan antes.

#### Añadiendo una clase donde el alfiler no puede mover

El añadir-cadena de clase utilizó para ser salvar → publicar → *re-alfiler, corriendo el tercer paso
incondicionalmente. *`REPINNABLE_STATES` Excluye *`completed`, tan en un lote resuelto la
versión publicada y el alfiler entonces rechazó: una versión nueva en el proyecto, un lote
todavía juzgado contra el viejo un, y un error sobre un paso nadie pidió.

Publicando una versión aditiva ahora mueve el alfiler de cada lote abierto dentro del *kernel
transacción propia, así que un lote completado sencillamente no es uno de ellos -  hay ninguna
segunda petición dejó para rechazar. Qué restos está **diciendo tan antes de la prensa**: la
página lee el lote  *`repin` *declaration antes de que cualquier cosa está publicada; cuándo  es
ausente el diálogo dice que el lote mantendrá su versión actual - y que la
versión es todavía publicada, y que un lote de corrección aprobó de ahora en adelante clavará
 a él - y el botón lee **Publicar sin *re-clavando**. Dos leyes, dos
palabras, y el usuario lee cuál  están a punto de actuar en vez de aprender
él de una negativa.

#### Revocando un *skip es una acción, nunca un efecto de lado de dibujar

*`progress_after_annotating` Nunca mueve una ventaja a o de *`skipped`, porque
aquello es una persona   decisión y dibujando una caja no contradice una decisión.
Aquella regla es bien, y hasta que #187 el navegador sencillamente nunca ofreció el sale
*`ASSET_PROGRESS_TRANSITIONS` deja - así que un usuario podría etiquetar un *skipped ventaja, reloj
el salvar tener éxito, y perder la obra en ascenso, desde *`PROMOTABLE_PROGRESS`
excluye *`skipped`.

**El *kernel ahora rechaza aquello escribe francamente**, así que la pérdida silenciosa es *unreachable
más que meramente *un-ofreció: *`WRITABLE_PROGRESS` puertas todo tres anotación
escribe y un *skipped respuestas de ventaja *`AssetNotWritable` (409 *`ASSET_NOT_WRITABLE`)
 - ver [trabajos.*md](jobs.md). Todo bajo estands quietos y es ahora la *ruta*
buena más que el guardia único: Incluye otra vez primero, entonces #sello. La ventaja de lote
*`allowed_actions` declara *`annotate` exactamente cuándo el escribe será aceptado, así que
la página lee que más que derivarlo.

La página cierra que con el **movimiento** explícito más que un implícito un. El progreso propio de la
ventaja es la primera línea de su carta de información, y un excluido (*skipped) el aviso de la ventaja
lleva **Incluye otra vez**, el cual envía *`unannotated` y estancias en el que revocan ventaja no
adelanta, porque  acabas de volver a él. Excluyendo pasa en la reseña del trabajo,
donde no adelanta tampoco: un marco está excluido mientras sus vecinos son en vista. Automático-encima-salvar estuvo rehusado: él  *overwrite una decisión grabada sin
pedir, y una decisión es alguien  es acción aquí la misma manera *`confirm=`,
*`allow_destructive=` y *`allow_lossy` es una capa abajo. Un puntual estuvo rehusado demasiado
 - un modal en medio del bucle de anotación interrumpe el gesto la página
existe para, y  deja un usuario quién sólo quiere incluir el marco otra vez con nada para pulsar.
Qué la lectura automática era bien aproximadamente es que *`Save` nunca tiene que mirar inerte; él
 no, porque un aviso junto a la tela dice por qué el contador se quedó puesto.

#### *`?` Abre una capa construida de la mesa obligatoria, no de una copia de él

La página utilizó para pasar *`onHostAction={(name) => name === TOGGLE_HELP}`. Regresando *`true`
significa *el anfitrión manejó esta acción*, así que pulsando *`?` - un real atando en
*`core/input/bindings.ts` - estuvo consumido y entonces *discarded: el usuario cogía nada , y
el motor había sido dicho la petición estuvo servida, así que nada más lo podría elegir arriba
(#189). Un *unhandled la acción anfitriona ahora regresa *`false`, el cual es lo que  aquel valor es para.

*`ShortcutSheet` Toma un *`Registry` y *renders cualquier cosa es en él.  Es el mismo mapa
la tela resuelve *keystrokes en contra, porque ambas llamada ***`defaultRegistry(schema,
overrides)`** - un exportó deletrear del pliegue, añadido así que las dos visitas no pueden
ir a la deriva. Eliminar un obligatorio y una fila desaparece; añadir una clase al *schema y un dígito
parece. Ambos son mutación -probados, el cual es el control  *v1  mano-escrito
*`HelpModal.tsx` nunca tuvo.

El inglés no es derivado: una acción  *`kind` es un *discriminant, así que un
*`Record<ActionKind, …>` gira uno a una frase, y una undécima clase de acción falla para
compilar más que *rendering una fila de espacio. Las acciones anfitrionas se quedan abiertas - el núcleo no enumera ninguna
capacidad - así que un nombre desconocido *renders como él. *`mod+c` / *`mod+v` Estuvo listado tan
**intencionadamente *unbound** hasta que #123 les alegó;  son filas normales  ahora, y la
#hueco que aguantó la nota lleva el hecho que acaecía el sorprendente un - dentro de un campo
de texto los dos acordes son todavía el navegador es.

**Acepta** llama el progreso de existir *endpoint con *`accepted`, y está habilitado sólo
dónde *`ASSET_PROGRESS_TRANSITIONS` deja el que ofrece movimiento lo encima un *untouched
la ventaja  sería ofrecer una negativa . No es **** *loosened para cubrir un *skipped ventaja:
la manera de lograr *`annotated` de *`skipped` es para incluir el marco otra vez y anotar, el cual es
lo que  la máquina dice. El zum *`−`/*`%`/*`+` y paseo apto
*`AnnotatorCanvas`  nuevo *`viewRef` mango, cuyo *`fit` es la misma implementación
*`mod+0` logra, el cual es por qué aquellas estancias de acorde interceptó más que envió.
La versión *dropdown y Fusionar que los sorteos de diseño de remisión originales no **son en la barra**. La
rama-y-fusionar modelo detrás les estuvo resuelto encima 2026-08-10 como *superseded por el
lote, reseña y modelo de emisión el producto ya tiene (cf. #127), y hasta que
2026-08-05 ellos *rendered inutilizados para mantener la barra la forma los espectáculos de diseño. Aquello
es el  el caso discapacitado-con-la razón no puede servir - la razón sería "esta
característica  no existe", el cual dice nada aproximadamente qué habilitaría el control -
tan  estuvieron sacados.

#### La #tira de herramienta, y las geometrías sin herramienta detrás les

La #tira lista *`select` plus un botón por distinto ***drawable** geometría el
*schema declara, construido de *`drawableGeometry`. Un *`classification_tag` coge ningún
botón y nunca :  hay nada para dibujar, porque la #sello es sobre la
imagen entera, y el tabulador de #Sello es donde  es *toggled.

**Seis herramientas**: caja, *rotated caja (#1160), polígono, *polyline, el pincel de máscara y el *keypoints herramienta. *`polyline` Pasó uno libera
como esta sección está obrada ejemplo  de declarado-pero-no-*drawable - #223 embarcó el
fin de geometría para acabar y parado corto de la herramienta - y  es un botón vivo  ahora.

La regla que el ejemplo demostró está mantenido como mecanismo, y *`PENDING_TOOLS` lo aguanta
(vacío ahora, desde *`mask` y *`keypoints` tanto tener una herramienta): **una geometría listó allí que un *schema
declara coge un botón discapacitado que lleva la razón**, colocado después de cada herramienta utilizable, nunca un vacío. Un control
desaparecido diría "este *schema tiene ningún camino", el cual es falso, y es exactamente la
ambigüedad *`ui-capabilities` prohíbe: ausente y no-cariztodavíadisponible idéntico y
sólo uno de ellos es cierto. Una clase que declara *`polyline_3d` o *`cuboid_3d` coge **ningún** botón en
una imagen - aquellos dos está dibujado en un escáner, en su propio
[*editor](ui/annotator.md#editing-cuboids-and-polylines-on-a-scan), y dibujado leído-único
en una imagen (ve [*below](#3d-labels-are-drawn-not-edited)).

Cuándo un botón está inutilizado él  utiliza ***`aria-disabled`, nunca el nativo *`disabled`
atributo**. Un discapacitado *`<button>` recibe #ninguno casos de puntero, así que el *tooltip
nunca abiertos - y un discapacitados-con-control de razón cuya razón no puede ser leída es un
*bare control discapacitado. La prensa está rechazada en el *handler en cambio, porque
activando una clase cuya herramienta no existe dejaría *`toolFor` contestando
*`select` con aquella clase aguantó: una tela cuyo gesto primario es inerte, el cual es el
bug  #198 fijo.

Dos cosas siguen aquello vale declarar tan no son fijados "": un camino no **es
seleccionable de la tela** (*`geometryContains` rechaza una ruta abierta - pegando un
es distancia-a-segmento con un zum-tolerancia independiente, y  es valor único
solucionando junto a la herramienta que edita el resultado), y no es ** *draggable**. La
lista de objeto es cómo un camino está seleccionado, el cual es un real *affordance más que un vacío.

#### Sugiriendo una forma de un clic

El botón de @sparkle - *hotkey *`S` - armas el **sugerir herramienta**: clic la cosa
 quieres y un modelo de segmentación propone su forma, el cual te entonces puede ajustar
antes de aceptar.  Contesta de uno de dos sitios - una conexión de modelo en el
servidor, o un modelo que corre en este navegador - y la barra de la herramienta, la fila por encima del
cuadro, lleva que elección junto con todo más la herramienta dice.
A través de una conexión  es *`POST /inference/suggest`
(*`docs/content/inference.md`).

** Corre a través de una conexión que puede contestar un clic**, el cual es un conjunto más estrecho
que "los que están a punto": sólo aquellos declarando *`point_suggest`. Un *workspace
cuyas respuestas de modelo descargadas únicas el texto apunta coge una barra que dice tan, y ninguna
petición está enviada - el servidor rechazaría cada un *truthfully, el cual es una respuesta
correcta  a una cuestión el editor no tendría que haber pedido. La barra dice que caso
aparte de habiendo nada configurado y de habiendo nada descargó, porque
cada cual es una cosa diferente para ir  y hacer.

Dónde más de un modelo puede contestar, la barra lleva la **lista de modelo**: un
*searchable la lista agrupada por qué cada modelo está pedido - *Clic para perfilar* para las
conexiones un clic puede pasar por, *Detecta todo* para los detectores - con la carta del
modelo destacado junto a él (qué  es, qué  dibuja, donde  corre, el cual
pesos, donde  provienen), siguiendo ↑/↓. Un elegir es aquello pide es sólo: escogiendo
un detector cambia qué *Detectar todo* pide, nunca lo que un clic pasa por. Modelos
únicos que está a punto, respuesta uno del dos pide y dibujar una forma los controles de
clase aguantados están listados; el resto está contado - **N no listado* - con un ⓘ refrán por qué y
*Dirigir modelos* junto a él. Ambas elecciones están recordadas **por proyecto** - una
preferencia sobre este navegador, así que  sobrevive dejar el editor y no acaece
 un *workspace poniendo que todo el mundo anotando acciones; uno aquello está ido o ya no
 cabe caídas atrás al primero que hace. Con un modelo allí es ningún control
en absoluto, sólo el nombre de qué está contestando. La lista - gustar donde  corre y la
forma - está dibujado sólo mientras nada es pendiente: cambiando qué respuestas de modelo mientras
una propuesta es encima pantalla dejaría una forma nada en la barra explica. Mientras una
petición es fuera, las estancias de nombre del modelo en la barra como texto sencillo.

***Backend, o Navegador.** El primer control de la barra, un icono que abre lista a escasa, es donde un
clic va. ***Backend** Es la conexión describió encima. **El navegador** corre un modelo de segmentación más pequeño
en este navegador, el cual contesta sin el cuadro o el clic que deja la máquina
y sin un ser de conexión configuró en absoluto - útil donde el *workspace tiene ningún
modelo que puede contestar un clic, o donde el servidor es lento de lograr.

 Tiene que ser descargado primero, y la barra dice tan: *`Download` con su medida, aproximadamente
41 MB, en una prensa explícita, nunca en su propio. Antes de que aquello pulsa la barra nombra la medida de descarga del
modelo en el botón, y su licencia y río arriba fuente detrás del ⓘ
y en la carta pequeña en el nombre del modelo. Verificó los pesos están almacenados en este navegador y normalmente
sobrevivir un *reload; el navegador puede todavía *evict su almacenamiento, y un sacado o *evicted
el modelo puede ser descargado otra vez. Si el almacenamiento es inutilizable, una descarga verificada puede estar a punto
 para la sesión actual sin ser descrito como instalado.

Abriendo la aplicación, armando Sugiere, o escogiendo **el navegador** nunca descarga perder
pesos. Una elección almacenada para un modelo sabido queda seleccionada y asoma la acción
de Descarga cuándo aquel modelo no es instalado. Un modelo instalado está cargado sólo cuándo la
superficie de sugerencia lo necesita, y cargando de almacenamiento de navegador  no *fetch el modelo
otra vez. **Saca de este navegador**, en la carta del modelo, libera el modelo de correr y saca su almacenó
pesos. La fuente de modelo recibe peticiones de artefacto durante una descarga explícita, pero
la imagen y señala ser anotado queda lugareño durante inferencia de navegador. *Self-*hosted
Los despliegues pueden reemplazar la fuente de modelo pública con *`VITE_MODEL_CDN_BASE_URL`.

***Alt-El clic necesita *Backend.** El modelo que corre aquí toma sólo señala aquello es *en*
el objeto; un punto que marca algo aquello no es separar de  está rechazado más que
contestado con algo aquello no es una exclusión. Cambio a *Backend a *refine que
manera. Todo más - el primer clic, refino con más puntos, la tolerancia,
*`↵` y *`Esc` - obras igual en ambos.

El gesto:

| Pulsar | Qué él  |
| --- | --- |
| izquierdo-el clic | añade un punto en el objeto, y pide otra vez |
| *alt-el clic | añade un punto que no **es** en el objeto, y pide otra vez |
| *`↵` | acepta la propuesta como una anotación |
| *`[` / *`]` | más tosco o más fino - pliega o mitades la tolerancia, sin inaugural cualquier cosa |
| *`Esc` | aclara los puntos; entonces pone la herramienta fuera |

Cada clic envía **todos** los puntos colocados tan lejos - la ruta es *stateless - y
la respuesta reemplaza el preestreno. El primer clic en un marco es el lento un,
porque el modelo lee la imagen entera una vez; refino después de que  es rápidamente.

**Una espera está asomada encima lo que el modelo está leyendo.** En el mismo marco las hojas
de petición, una banda de porras ligeras una región del cuadro - un barrio del
clic, la forma ya propuesta cuándo refino, el marco entero para *Detectar todo* -
y un chip junto a él - colocado donde no cubre ninguna forma  etiqueta de nombre y ninguna barra en el
cuadro - dice *`Looking at that…` (*`Detecting every “car”…` para una
detección). Pasado un segundo y un medio - bastante largo que esto es *plausibly el primer
clic en el marco - el chip dice *`Still looking…` y por qué aquello uno es despacio, y un
ⓘ en la barra dice igual. La barra mantiene un pequeño *spinner y el nombre del
 modelo de contestar; la frase es todavía su estado vivo, así que un lector de pantalla lo oye una vez. Moción
reducida debajo los controles de región todavía y la estancia de palabras.

Nada parece en el cursor. Una red en el punto de clic y un cursor ocupado utilizaron a,
y ambos estuvieron tomados fuera: sentando junto al puntero,  leyeron como la máquina
habiendo cogido más que tan obra en progreso. La porra cubre la región que es
leído más que marcar la mano, y no toma ningún clic.

Refino mientras una respuesta es todavía fuera es bien y es la manera normal de obrar: la
forma ya encima la pantalla se queda dibujada, así que  mantienes la respuesta mejor tan lejos mientras el
próximo uno es *fetched. La porra lee que la caja de la forma para la duración,
y la propuesta  propio Acepta rechaza su prensa (*Esperando al modelo…*) hasta
la forma más nueva llega. *`Esc` Toma la
cosa entera recula inmediatamente. Una negativa reemplaza él con *`Suggestion refused`, y las palabras propias del
servidor - cuáles llevan el remedio - es el ⓘ es carta, *verbatim, y la descripción del
botón para un lector de pantalla; así que nada es nunca dejó decir una petición es
fuera cuándo  es encima.

**La propuesta no es una anotación hasta que  está aceptado.**  Está dibujado *faintly
con un *dashed esbozo - sólido es lo que una anotación aceptada coge - lleva una etiqueta
con ✦, su clase y la confianza del modelo en su esquina, y es en tampoco el
documento ni el deshacer historia. Sus decisiones lomontan: una barra pequeña encima  aguanta la
confianza, **Acepta** (*`↵`) y ***Discard** (*`Esc`), como botones de icono. *`Esc` Es su deshacer. Cambiando clase, cambiando marcos o dejando la
página *discards lo, y nada está escrito.

**Sus vértices están dibujados los tiempos enteros   es arriba**, el cual es lo que  marcas el encuadre
de tolerancia algo  puedes ver más que un número que cambios. Una forma comprometida
asoma sus vértices sólo mientras  está seleccionado; una propuesta no es seleccionada y les
asoma en todo caso, porque escogiendo qué lejos el polígono puede ir a la deriva de la máscara es
exactamente una cuestión aproximadamente dónde los puntos son.

**La forma puede ser ajustada antes de que  está aceptado**, de **Detalle** en la misma
barra - un chip, *`Detail · 23 pts`, diciendo lo que los costes de esbozo, aquello abre una carta
pequeña debajo él más que una #panel sobre el cuadro.

Uno poniendo, y si  aparece es la respuesta del servidor más que la suposición del
editor (*`docs/content/inference.md`). La carta nombra la cuenta y la
tolerancia (*`23 points · 2.0 px`), preestrenos los puntos del esbozo, y aguanta un
dio un paso *slider de *Tosco* de *Multar* con un *tick en cada parón. Las parones son la
editora   propios plegando *ladder sobre la tolerancia - *`16` *px abajo a *`0.25` *px,
*defaulting a *`1.0` - las mismas parones *`[` (pliega él) y *`]` (mitades él) paseo
del teclado sin inaugural cualquier cosa, así que el chip y el pulgar siguen cada
prensa de #grupo. Cualquier manera no cuesta ninguna petición en absoluto: la respuesta llevó el
esbozo  estuvo reducido de, y el editor *re-lo simplifica aquí, así que la forma,
sus vértices, la cuenta del chip y el movimiento de preestreno junto. En un objeto pequeño una
tolerancia tosca puede dejar nada para asomar; el paso más fino y la forma vuelve.

Cerrando la carta da la tela su teclado atrás cuándo el puntero lo abrió, y
ninguno de los botones de la barra toma el foco en prensas, tan *`[`, *`]`, *`Esc` y *`↵` mantiene
obrar. Abierto del teclado, el foco de regresos de la carta al chip.

En una clase que tiendas un Detalle de caja no parece en absoluto, porque la
tolerancia cambia un esbozo y una caja tiene ninguno. El editor no sabe aquello;
la respuesta dice tan, por nombrar ningún encuadre.

**Dos encuadres eran aquí y no es.** Cerrando los vacíos en la máscara y proponiendo
cada pieza separada es todavía hecha, en fijo *defaults. Como controles ellos
nada a una máscara limpia normal - cada #puesto dio la misma forma - y cada
tacto de uno *re-corrió el modelo para producirlo.

**Ajustando a nada dice tan y deja los controles arriba.** Un encuadre puede
vacío la propuesta - cada pieza demasiado pequeño, o un esbozo redujo pasado siendo una
forma - y cuándo él , la barra dice qué pasado y cada estancias de control
donde  era, así que la manera atrás es la manera  viniste. El preestreno nunca sencillamente
desaparece.

**Un clic propone una forma.** Una máscara que vuelve en varias piezas es una
objeta visto alrededor de una oclusión, no varios objetos, así que una respuesta de punto nunca
rupturas a varias propuestas.

**Detecta todo propone cada caso, y  escoges cuál para mantener.** Junto al
estado, *Detecta todo* pide un texto-conexión de modelo de la detección - un declarando
*`text_detect` - para cada caso de la clase aguantada en esta imagen, por el nombre de la
clase (*`POST /inference/detect`, *`docs/content/inference.md`).  Corre en
*Backend sólo: no hay ningún detector en el navegador, tan en el navegador el botón no
es allí, y nada pidió  hay nunca enviado al servidor en cambio. Dónde
varios detectores cabidos,  pide el elegido en la lista de modelo. Sin una conexión
de detección lista que sorteos una forma los controles de clase, el botón está inutilizado,
dice por qué en unas cuantas palabras junto a él, y su descripción dice que cuál falta. Una
caja-cajas de respuestas de modelo únicas, incluso para una clase que también toma polígonos.

Cada candidato empieza escogido, cada cual con su confianza propia, y la barra  estatal
lee tan uno cuenta, *`N of M chosen`, un botón que abre la lista de candidatos.
Mientras muchos son arriba, un pequeños *queue barra en la copa de los espectáculos de cuadro ✦ y la
cuenta escogida de encontrado, con **Aceptar el escogido** (*`↵`) y ***Discard todo** (*`Esc`);
una barra de reseña monta el candidato en foco con su confianza, **Incluye / Deja
fuera** y **Luego**. Clic un candidato en el cuadro, uso su barra de reseña, o *untick
él en la lista, para  dejarlo fuera;  se queda encima pantalla así que  puede ser tomado atrás, dibujado
tan excluido - un esbozo salpicado, un blanco y clase-escotilla de color en vez de su llenar,
la forma entera en fuerza media con *muted vértices, y *`left out` en su etiqueta. En
una detección un clic sólo escoge (y mueve la barra de reseña allí): un clic en ningún
candidato coloca ningún punto. El *queue es Acepta nombra cuántos  escribirá; con
ninguno escogido  rechaza su prensa y dice por qué, el sitio de la cuenta en la barra lo
dice también (*`Choose a candidate to accept`, o *`None chosen` donde la barra es estrecha),
y *`↵` escribe nada y no mueve al marco próximo - ni  *`↵` mientras una
respuesta es todavía fuera. *`Esc` *discards Cada candidato. Una
detección lleva ningún esbozo para reducir, así que el detalle no parece para él.

**Aceptando es una acción y uno deshacen.** *`Accept` Escribe las formas escogidas y un
solos *`mod+z` toma todo de ellos atrás; *`mod+shift+z` trae todo de ellos atrás. Los
 dejaron fuera ir con la propuesta y nunca es escrito. Cambiando clase o marco
mientras los candidatos son arriba, o mientras la respuesta es fuera, *discards les y escribe
nada.

**La herramienta se queda armada mientras  cambias clase.** Armando  es una decisión  aproximadamente cómo
para obrar, y eligiendo la clase para obrar encima es la cosa próxima tú  - así que un cambio
de clase acaba la propuesta encima pantalla y no la herramienta. El clic próximo pide bajo la
clase nueva, en su geometría y su color. Sólo pulsando el botón otra vez, o
moviendo a otro marco, pone la herramienta fuera.

Tierra en una clase que puede aguantar ninguna propuesta - una etiqueta, un camino - y los parques **de herramienta**
más que lo cambiar fuera: el botón *dims y dice por qué, la barra dice qué
para elegir, y la tela vuelve a dibujar que clase normalmente. Escoger una caja o una
clase de polígono otra vez y la herramienta lleva encima, con nada para pulsar.

Aceptando crea anotaciones normales, en uno deshace paso, llevando
*`provenance: model`, el *`model_ref` la respuesta nombrada y su *`confidence` - igual
 escribir ruta una mano-la forma dibujada toma, así que el mismo *schema las reglas aplican y el
marco resuelve la misma manera.

**La herramienta está ofrecida sólo para una clase que puede aguantar la respuesta.** La propuesta
vuelve como polígono para una clase de polígono y como la forma  *bounding caja para una
clase de caja; para una clase que controles tanto, una lista / de Polígono de la Caja después de la clase en
la barra dice cuál un clic pide - la misma preferencia la #tira de herramienta y los chips de forma de la
fila de clase escriben. Un *schema cuyas clases son etiqueta -únicos o camino-único coge ningún botón en absoluto,
porque  hay no amable la respuesta podría ser expresada en. Aquello es el *proyecto *
contestó; el aparcado estatal encima es la misma cuestión pedida de la clase  estás
aguantando, y él *dims el botón más que sacarlo porque los cambios de respuesta
otra vez el momento  eliges otra clase.

Armando él sin espectáculos de conexión utilizable, en la barra de la herramienta, qué falta -
ninguno configuró, o configurado con sus pesos no todavía descargados - con la explicación
llena detrás de su ⓘ y una acción para  fijarlo. Nada *navigates fuera, y ninguna
salida pierde obra. Una negativa del servidor está dicha en la misma barra, con las palabras propias del
servidor detrás del ⓘ, el cual es qué lleva el *reinstall orden cuándo
el *runtime es ausente, o la razón cuándo la #programa tiene ninguno.

#### 3#D #sello están dibujadas, no editados

Un marco que lleva un *`polyline_3d` o un *`cuboid_3d` pide su calibración
(*`GET /projects/{id}/assets/{asset_id}/calibration`); un 2D-el marco único nunca hace. Cada cual 3D #sello
está proyectada a través de la **calibración** eficaz por el *annotator  *headless
*`projectLabels3D` y dibujado debajo las 2#D anotaciones exactamente como un *unselected 2D *polyline es,
*occluded carreras *dashed. Sólo el *intrinsics y el aplomar-*bob la distorsión media: los puntos
son ya en el marco de sensor del cámara, y el *extrinsics mapa que marco al aparejo. Un
segmento es *clipped en un plano cercano 1 cm delante del cámara, y, debajo distorsión, en el
radio donde los inicios de modelo de la lente para plegar atrás, *radially o *tangentially; una #sello completamente detrás del
 cámara dibuja nada.
Debajo distorsión un segmento recto es *sampled tan  dobla como la lente lo dobla.

Un *raster *`mask` la anotación no es separar de este *overlay: en una imagen las pinturas de pincel, borra y
reseñas él en una capa de su propio (ve la #tira de herramienta en [el *annotator](ui/annotator.md#the-tool-strip)),
y una máscara el editor no cambió está enviado byte posterior para byte.

Un *`cuboid_3d` está dibujado como sus doce bordes, cada proyectados y *clipped exactamente como segmentodedos
puntos de una ruta es: un borde que cruces el plano cercano está cortado en él más que caído, un
borde completamente detrás del cámara está caído, y los bordes delante sorteo quieto. Sus esquinas son el
centro  más medios la medida a lo largo del encabezando *`(cos yaw, 0, -sin yaw)`, el ancho axial
*`(sin yaw, 0, cos yaw)` y el sensor  *y eje (*`cuboidCorners`). Una caja No graba ninguna visibilidad,
así que cada borde está dibujado sólido .

El *overlay no es en el documento: no es contado, listado, golpe-probado, seleccionado, deshecho o
salvó.  Dibuja **nada** cuando el marco no tiene ninguna calibración, o cuándo la calibración estuvo
medida en otra medida que la ventaja (nunca es *rescaled). Cada cual de aquellos dice tan en un aviso
de editor tranquilo, *3#D #sello no son dibujadas en esta imagen*, con la razón. Una calibración que
no puede ser leído en absoluto dibuja nada bajo el mismo aviso, llevando la negativa: un modelo de lente
esta complexión no sabe está rechazado por el control de respuesta antes de cualquier proyección, así que  asoma
el genérico *El servidor contestado con algo esta aplicación no reconoce.* Bajo
*`MALFORMED_RESPONSE`. Un *refetch aquello falla mientras una calibración es ya dibujada mantiene dibujar lo
y cria ningún aviso.

#### Un mapa de profundidad es una capa para mirar  a través de, no una herramienta

Una imagen cuyo listado dice *`has_depth` tiene su descriptor leído
(*`GET /projects/{id}/assets/{asset_id}/depth`; uno sin nunca es pedido, y un
*`DEPTH_NOT_FOUND` de una bandera ida *stale es ningún mapa, no un error) y ofrece su mapa de profundidad como
leído-capa única del muelle de marco;  hay ninguna herramienta de profundidad, porque un mapa de profundidad está medido, nunca dibujado a mano. Las
muestras (*`…/depth/data`, *`VSDEPTH1`) está leído sólo una vez la capa está cambiada encima, y dibujado en una
tela en la medida propia de la ventaja dentro de la fase es una  transforma, así que  mueve con el zum y
cacerola, más cercano-vecino en cada zum. Los fines de la rampa son el descriptor  mínimo y máximo sobre
píxeles válidos, nunca *recomputed en el navegador; un píxel sin medida es una escotilla gris y
nunca un color de rampa. La capa no es en el documento: no es contado, golpe-probado, deshecho o
salvó. Cómo  lee es en [el *annotator](ui/annotator.md#the-depth-layer).

#### Punto-escáners de nube están vistos en 3D, y sus #sello editaron allí

Un *`point_cloud` la ventaja parece en galerías y listas con su superiores-abajo *thumbnail, y su azulejo,
*timeline celda y marco-nombre de entrada de la galería él como escáner más que como marco (el *timeline la celda
lee *`Scan 2, annotated`; un escáner tiene ningún número de marco). En la
página de anotación su fase es un *WebGL2 vista en vez de la tela de imagen: la página *fetches
*`GET /projects/{id}/assets/{asset_id}/points` (como máximo 500,000 puntos, adelgazados por el servidor;
la esquina de la vista dice cuántos de los puntos del escáner están asomados) y les dibuja con el
*annotator  *`PointCloudCanvas`. Nada es *re-expresó: las órbitas de vista sobre el **arriba de axiales del
 marco la fuente del escáner declara** (*`+z` para *`lidar_flu` y *`lidar_rfu`, *`-y` para *`camera_rdf`), y una
fuente que declara ningún marco está asomado con *`z` arriba y tiene ninguna #sello para dibujar.

El trabajo abierto  *`cuboid_3d` las #sello en el escáner están dibujadas como sus doce bordes, y un
*`polyline_3d` como sus segmentos, en el color de clase, en el marco propio del escáner - ninguna calibración está
pedida o utilizó. Un *cuboid  las esquinas son su centro  más medios su medida a lo largo del encabezando
*`cos(yaw)·forward + sin(yaw)·left`, a través de él, y a lo largo de arriba (*`cuboidCorners3D`). Los bordes están dibujados
sobre los puntos más que escondidos dentro les. Ambas clases viven en el documento de escáner de la página, tan
en **Editar** modo, el cual añade un *orthographic superior-abajo vista junto a la perspectiva un, *cuboids
puede ser seleccionado, dibujado, movido, *resized, girado, eliminado y salvado, y *polylines dibujado en el
plano de tierra (Introduce o unas llegadasdeclic doble, la evasión anula), sus vértices arrastraron, insertados
por un clic en el seleccionado *polyline  segmento y sacado por *alt-clic (nunca abajo dos), y la
#sello entera eliminada con Eliminar (ve
[el escáner *editor](ui/annotator.md#editing-cuboids-and-polylines-on-a-scan)). Un escáner *polyline
visibilidad de vértice no es editable: un nuevo *polyline hojas él fuera, así que  se queda desconocido, y un
importado *polyline mantiene su visibilidad declarada, con un vértice insertado grabó tan *unlabeled.
La #panel de Anotaciones y la cuenta de placa del objeto tanto clases.

Exterior Edita, arrastrar órbitas, un derechos o medios arrastrar (o turno-arrastrar) cacerolas, y los zums de rueda; con la vista
enfocó, la órbita de tonos de la flecha, *`+`/*`-` zum y *`0` reinicializaciones. El tono de la órbita está aguantado entre
nivel con el objetivo y justo corto de recto abajo de arriba, medido sobre el declarado
arriba, así que el escáner nunca es visto de debajo. Los controles en la esquina pintan
los puntos por cota a lo largo de arriba, por intensidad, o por el color propio del escáner - un modo el escáner
 no récord está inutilizado con la razón - girar las #sello fuera y encima, y reinicialización la vista.
La vista inaugural enmarca el ente del escáner, ignorando el más lejano 2% de regresos en cada eje.
La #tira de herramienta de la fase de imagen, grupo de zum y atajos de tela no son asomados en un escáner.

Un navegador sin *WebGL2 coge un aviso en cambio, con la cuenta de punto del escáner, formato, marco y
*bounds y su superior-abajo *thumbnail. Unos puntos piden aquello falla, o un *buffer esta complexión puede no
leída, dice los puntos del escáner no podrían ser cargado. Un contexto de gráfico perdido dice tan y la vista
vuelve cuándo el navegador lo restaura.

### La #panel de lado de la anotación

*`AnnotatorPanel` - Clases, Etiquetas y Anotaciones, tres *stacked regiones sin
tabuladores - vidas en ***`ui-core`**, no en el *annotator  adaptadores. El *annotator  la reclamación entera es que  *" posee no *UI un producto
querría *restyle"*:  embarca *headless, sin *Tailwind y ningún diseño *tokens,
así que un *styled #panel dentro de *`adapters/react` sería la primera cosa un *embedder tuvo que
 luchar. *`ui-core` Ya depende en el *annotator, así que la dependencia corre la
manera derecha.

La *capacidad* fue la otra manera y tuvo que. Escondiendo un objeto tiene que sacar él
de la **prueba de golpe** así como el dibujo - *`resolveTarget` lee el documento
la máquina está dada, así que filtrando sólo el *render la capa deja una forma invisible
que coge cada clic encima lo, el cual es peor que no escondiéndolo en absoluto. Sólo la
tela posee que documento, tan *`AnnotatorCanvas` creció un *`hiddenIds` *prop y la
#panel lo conduce. **El *annotator obtenido una capacidad; *`ui-core` obtenido el *UI.**

Tres reglas la #panel hereda:

- **Un *`Selection`, dos vistas de él.** La #panel lee y escribe la misma tienda
  la tela , así que el viaje de ronda es una hacienda  más que una sincronización.
- **Cada escribir es una orden.** Elimina pasa por *`removeAnnotationsCommand`, la
  ruta el teclado toma, así que una entrada de historia lee el mismo aun así  estuvo
  pedido.
- **Clase *reassignment ofertas geometría única-clases compatibles**, porque el
  *kernel geometría de jueces por clase (*`DisallowedGeometry`) - ofreciendo el resto
  sería ofrecer una negativa .  Aplica detrás de un botón, así que un teclado-conducido *picker
  no llena el deshacer historia con estados nadie escogió.
- **La lista de objeto está dibujada formas  sólo.** Una etiqueta de clasificación No tiene ninguna coordenada
  y *renders en tampoco capa, así que  está asignado en la región de Etiquetas y contó
  allí; listándolo aquí lo dio un botón de escondrijo que esconde nada e hizo un
  *tagged-pero-*undrawn el marco lee *`1 object` sobre una tela vacía.

La visibilidad es estado de vista  y regresa el **objeto de documento mismo** cuándo nada está
escondido, el cual es qué mantiene *`AnnotationLayer`  *`memo` *bailing fuera - #49  hallazgo
sobre *`skipId`, del otro lado.

### *Thumbnails, y el *`<img>` que no puede obrar

**Cada ruta pero *`/health` y *`/openapi.json` necesidades un *credential, y un
*`<img src>` envía ningún encabezamiento.** El navegador emite que petición él, con galletas
y nada más, así que señalando un *`<img>` en
*`GET /projects/{p}/assets/{a}/thumbnail` productos un 401 y un iconodeimagen rota en
cada azulejo siempre que el *credential es un *token - y el *API toma no *token en la
serie de consulta. Una sesión *de navegador* de hecho llevaría, desde una galleta es exactamente
lo que un *`<img>` envía; las estancias de mecanismo porque  tiene que obrar para ambos, y una
verja de preestrenos que *rendered sólo para localmente-firmados-en los usuarios serían la clase  de bug
nadie reproduce. Tan *`AssetThumbnail` *fetches los bytes con el *credentialed
cliente y
entrega el resultado encima como un objeto *URL - que lo entonces **revoca**, porque un
desplazamiento de verja mil ventajas  *otherwise control mil *JPEGs vivo
con nada *referencing les.

El coste es más pequeño que  mira: para una imagen la ruta lleva
*`Cache-Control: public, max-age=31536000, immutable` con el *thumbnail *hash como su
*`ETag`, y un *`fetch` coge HTTP del navegador *cache tanto como un *`<img>` hace. El preestreno de
un escáner es *`private, no-cache` y revalidado contra su *`ETag` (un 304 cuando sin cambios),
porque declarando otro marco para su fuente *redraws lo.

Un ***NULL *`thumbnail_hash` es un estado, no un fallo** - un preestreno que  no
*render es intencionadamente no un *`IngestFailure`, porque la ventaja existe y nada
estuvo perdido.  Dibuja un *placeholder, y ofrece ningún botón: el remedio,
*`backfill_thumbnails`, es *reachable sólo del CLI y *MCP.

***Paging *bounds La respuesta, y una cuenta que no mueve es cómo "tiene I visto
todo" está contestado.** *`limit`/*`offset` Atado la *respuesta*, y un cliente que lee las páginas de marcos de un
lote él con *`useInfiniteQuery` (*`useBatchAssets`, exportado para anfitriones):
"tiene I visto todo" es *`seen < total`, porque *`total` es la medida de qué la petición
emparejada - el lote entero, o los marcos de un trabajo donde *`job=` angosta él - y no mueve
mientras te página él. El *standalone las visión general y secciones de Ventajas de la aplicación leídos el
listado propio del proyecto en cambio (*`useProjectAssets`), una ventana a la vez; ninguna pantalla de él dibuja los marcos de
un lote, el cual es el *annotator es para asomar.

#### Los trabajos de un lote, en su #panel

**Una vez un lote tiene trabajos, la #panel les lista, y nada dibuja sus marcos.** Un lote es
*partitioned, y una persona obra uno separa de él, así que el trabajo es la unidad  los espectáculos de #panel: quién
lo aguanta (o **Unassigned*), *`done/images` leído del progreso propio de aquel trabajo
(*`GET /jobs/{id}/progress`, nunca el lote es), un metro, y *Abrir* al editor en aquel trabajo
o, cuándo  está acabado, *Hecho*. no hay ningún acordeón y no por-verja de marco del trabajo: un lote-verja
ancha debajo un por-control de trabajo pondría dos alcances para los mismos marcos encima una pantalla, y los
marcos son el *annotator es para asomar, en su galería de marco *overlay. El *assignee está asomado, no
editado - el navegador no reasigna un trabajo; *`PUT /jobs/{id}/assignee` hace. Los trabajos están listados
sólo una vez ellos existe, el mismo *`hasJobs` puerta el progreso lee uso, así que un borrador no *lee Ningún trabajo
todavía. Aprobando los cortes de lote él a trabajos.* Un falló leído asoma su negativa, con *Probar otra vez*,
en vez de los trabajos silenciosamente desapareciendo - una lista vacía y un fallado uno mira idéntico al
*naive *`undefined`-o-controldecero elementos, y sólo uno de ellos el medio allí es nada para abrir.

**Los marcos no son comisariados al por mayor en el navegador.** Un lote tiene ninguna verja de marco, ningún *bulk movimientos
de progreso y ningún borrador-la afiliación que edita; por-obra de marco - marcaje, excluyendo, incluyendo otra vez,
entregando para reseña, aceptando, confirmando las #sello de un modelo - pasa en el *annotator, uno
enmarca a la vez, y la afiliación de un borrador está editada a través del *API y *MCP único
([lotes.*md](batches.md#membership-is-editable-in-draft-and-nowhere-else)).

#### La manera en

***`Start annotating` Es en la barra superior de la #panel sólo para un *`approved` lote, y allí  es la
transición  más que una puerta.** Aquella prensa es *`POST /batches/{id}/start`, el paso
próximo propio del lote declaró tan *`start` en su *`allowed_actions` - y él *navigates en ninguna parte: la #panel *re-lee
el lote como *`in_annotation`, y la puerta propia del trabajo es entonces qué lo abre. no hay ningún icono encima
lo;  es un cambio estatal , no un enlace.

**Una vez el lote es abierto, la manera al *annotator es la puerta propia del trabajo, porque sólo un trabajo
contesta qué marcos.** Un lote es *partitioned, así que un control de barra tendría que elegir un trabajo
silenciosamente; la #panel lista los trabajos, y cada inacabados uno lleva *Abierto*, directamente al
editor en aquel trabajo. El la excepción no esconde ninguna elección: un lote con exactamente un trabajo tiene *Anotar*
en su barra superior, el cual abre que trabajo, y la #panel abre encima lo mientras  hay obra dejó. Tampoco toma el trabajo: inaugural uno sólo *navigates, y el editor él toma un
*`pending` trabajo a *`in_progress` cuándo  lo abre.

**La banda de lotes  *`Annotate` sigue la misma regla uno nivela arriba.**  Dice su nombre, con el
bolígrafo antes de que lo, y su *tooltip dice donde  va.  Abre el lote que es abierto
para anotación - recto al un trabajo de aquel lote donde lo ha exactamente uno, y a la #panel para elegir del
lote un trabajo *otherwise. Con dos o más los lotes abren  es un **botón de ruptura **: la
#sello abre el lote abierto más nuevo que todavía tiene obra (su *tooltip lo nombra y qué queda), y
el galón *welded a él lista cada lote abierto, porque el lote decide qué *schema versión
la obra está juzgada en contra; eligiendo un entonces aplica la misma regla, su trabajo solo o su #panel.
El lote de la #sello está leído del orden de la lista, nunca una elección recordada.

### Lotes, y una máquina que sólo va delanteros

*`draft → approved → in_annotation → completed`, con **ninguna ruta atrás a *`draft`** -
los trabajos son ya cortados contra el clavados *schema. Así que la #panel ofrece uno
envía acción por estatal y nunca un *revert: una acción que sería rechazado es una acción
que no tendría que ser dibujado.

La aprobación es cuándo el proyecto  activo *schema alfileres **de versión al lote y para
mover**, el cual es por qué un lote  la fila y la #panel en la Visión general asoman no *schema alfiler hasta entonces. *`complete` Está
*derivado* más que automático - el servicio lee los trabajos y residuos mientras cualquiera
es excepcional - de modo que el botón está ofrecido y su negativa es real.

**El aprobar el diálogo** pide *Aprueba {nombre}?* Y dice qué  cuesta en uno sentencia: su congelación
de imágenes, el proyecto  *schema alfileres de versión (nombrados cuándo sabidos - nunca leídos a *pre-*empt la negativa del
servidor, de quién *Define vuestras estancias* de remedio de las #sello), y un borrador no puede volver. Su un
cambio, **el inicio que anota ahora**, es encima por *default: aprobando entonces envía *`start`, las mismas dos
peticiones *Aprueban y el inicio* envía, y un inicio rechazado deja el lote aprobado y dice tan en
el diálogo. Fuera, las parones de lote en *`approved`, la ventana para asignar sus trabajos, y empezando
estancias la ley explícita  es. El botón siempre lee *Aprueba*. **Los trabajos** están plegados detrás de su
respuesta (*Un trabajo*, *3 trabajos de hasta 25*), porque el lote común es un trabajo ; abierto,  es *Un trabajo *
o *Ruptura*, y una ruptura es imágenes  por trabajo en un *stepper (por *fives en un lote encima 20 imágenes, por unos abajo, o escribió;  empieza en 25, o en medio un lote más pequeño) con los trabajos  hace junto a
él - **trabajo solo** y **por medida *N** en el cable. Cada inicios inaugurales de aquellos *defaults. *`BySegments` Es
intencionadamente ausente, la misma llamada el CLI hizo: la visita única que aguanta una partición
exacta es un programa ,  es el  estrategia que puede ser *mal*, y expresando
 significa escribir *tuples de *UUIDs. Su *`kind` es siempre enviado explícitamente - la etiqueta de una
unión discriminada *emitted por *default lee tan opcional en el *schema mientras
*pydantic necesidades él en el *dict para elegir una variante.

#### Dos pasos como uno

Dos pares de *lifecycle los pasos están ofrecidos como uno controla, en las pantallas donde una persona
les toma junta. **Aprueba** con su *Inicio que anota ahora* cambia encima, su *default, toma un
borrador a través de *`approved` a *`in_annotation` - en el lote es aprueba diálogo, y en sitio como el
Añadir el último paso de diálogo de imágenes, el cual dibuja la misma forma. **Completo**, con su *Añadir el *labeled imágenes al *dataset* cambio encima, cierra
el lote y mueve su obra al tronco;  es la #panel   una manera para acabar un lote,
*withheld hasta el lote lo declara, y dice lo que la prensa movida en la misma frase *Añade a
*dataset* usos. Su prensa es una petición , *`POST /batches/{id}/finish`, el cual cierra los trabajos
abiertos y el lote en uno *kernel transacción; una negativa está dicha en palabras y cierra ningún trabajo, incluso
cuándo una ventaja estuvo reabierta después de la #panel último leído el lote.

Tampoco es una transición nueva. Cada control envía las dos peticiones una persona podría enviar uno
a la vez, en orden, y parones donde el *kernel lo para: una negativa en el segundo paso
deja el lote donde el primer paso lo puso, y el control dice tan - el resultado del
 primer paso como línea (*Aprobado contra *v3*, *Completado, encierro 1 trabajo abierto*), la negativa del segundo
paso debajo él en el vocabulario compartido, nunca en su sitio. Las estancias de línea
una vez el lote  propio *declaration ha movido encima, porque  es la cosa única  en la
pantalla que explica el estatal el lote es ahora en.

*Aprueba y el inicio* está ofrecido sólo mientras el proyecto tiene un activo *schema. La aprobación clava
uno, y *`allowed_actions` no puede decir si  hay uno para clavar: aquello es un hecho  sobre
el proyecto más que un estado del lote, así que la superficie lee el *schema él.
Sin uno, el lote mantiene sus controles de existir y la carta de carrera dice en palabras
qué necesidades de aprobar, con la manera al *schema sección junto a él, y mantiene *el
lote Abierto* llenó. Sólo un *schema aquello no existe cuentas como ninguno - cualquiera otro fallo de
aquel leído dice nada sobre el proyecto, y la carta ofrece qué siempre hizo.

#### Eliminando un lote

El controla en la barra superior de la #panel que fines un lote más que emotivo él
a lo largo de, y el único irreversible un - tan  sienta primero entre las acciones del lote, separados por un
*hairline del paso de delantero en su fin, tranquilo hasta que señalado en o enfocado, cuándo  toma el
color destructivo, y pide antes de que  obra.  Es
un componente solo  (*`screens/DeleteBatch.tsx`) de modo que  hay uno deletreando del cual
los estados pueden ser eliminados, del radio de explosión, y de la confirmación, más que una
mano-espejo de la regla una capa arriba del *`capabilities.ts` saca.

La disponibilidad es *`delete` en el lote  propio *`allowed_actions`. Dónde no es declarado, el
botón está **inutilizado con la razón** en su *tooltip (la frase
es *`withheldBecause` es, compartido con cada otro *withheld control en estas pantallas). Aquello incluye
un *`completed` lote: las estancias de botón, inutilizados, y su *tooltip puntos en un lote de corrección -
el *onward ruta, *Correcto*, junto a él. El *declaration decide, nunca la palabra estatal: un lote
completado cuyo *declaration incluye *`delete` (un servidor más nuevo) coge un botón vivo.

Qué el diálogo dice es el **radio** de explosión verificado. El lote, sus trabajos y el
por-progreso de marco va; los marcos y su estancia de anotaciones, porque
*`annotation.asset_id` es el padre único de una #sello y un lote  *cascade no puede lograr
uno. Ambos números  cita salido *`BatchOut`, el cual la #panel ha ya cargada - una cuenta
de *trabajos* necesitaría una segunda petición. Después del *deletion la #panel cierra, cayendo *`?batch=`
de la alocución: su tema entero ha parado existiendo, y la mesa junto a él es todavía
la Visión general.

#### *Pre-Marcaje: la superficie *`text_detect` estuvo declarado para

**El control es en la #panel del lote, *gated en *`pre_label` en el lote  propio *`allowed_actions`** -
nunca en el lote  estatal leído localmente, la misma regla cada control en estas pantallas sigue.
Los marcos de un lote son *partitioned a los trabajos y una carrera logra las ventajas de cada trabajo abierto, así que la
lancha es una  corrido por trabajo abierto, y el diálogo abierto de la #panel es sobre el lote
([*below](#auto-labeling-from-the-overview)). El diálogo primero construido para este - encima
un trabajo, titulado para ambos, **Pre-LOTE de #sello *· trabajo *N*, *gated en *`pre_label` en aquel trabajo  propio
*`allowed_actions` - sigue en *`ui-core` como *`PreLabelDialog`, y  aguanta las piezas las reutilizaciones
de diálogo del lote (los encuadres, el listado puntual, el reemplazar *tick), así que todo abajo sobre
aquellos es cierto de ambos; ninguna pantalla del *standalone la aplicación monta el por-lancha de trabajo.  Es la razón  la capacidad paró ser un huérfano: una conexión podría
declarar *`text_detect` del día la página de Modelos (Inferencia nombrada entonces) describió la capacidad,
y nada en la aplicación nunca pidió uno hasta este control existió a.

El modelo selecciona está angostado a conexiones cuyo *`capabilities` incluir *`text_detect`, leído
del cable más que adivinado de un nombre o un modelo *id, en *`inferenceQueries.ts` está estando
regla. El campo de confianza *defaults a *`0.35` y está etiquetado **afinidad puntual**, intencionadamente
nunca "confianza" o "exactitud": un texto-el modelo puntual puntúa qué bien una región empareja las palabras
 estuvo pedido, un punto-el modelo puntual es sugiere calidad de máscara de marcadores de herramienta contra un clic, y
el dos corrido en balanza diferente - 37-78% observado para el primero, 68-98% para el segundo - así que un
*bare porcentaje luego a una forma no diría cuál  era encima. El por-diálogo de trabajo declara cuántos
de **las ventajas de** el trabajo son *untouched, leídos de *`GET /jobs/{id}/progress` y nunca de las cuentas del
lote, porque aquello es lo que  la carrera de hecho considerará y un lote-el número ancho aquí
ofrecería a la #sello enmarca alguien más es holding - una
ventaja ya *pre-*labeled, anotado, *skipped, aguardando reseña o aceptado está pasado encima, y una
#sello que las tierras introduce en *`pre_labeled`, nunca *`annotated`, así que un *annotator corrige la suposición de
una máquina más que heredarlo silenciosamente como propios obra.

**El puntual está nombrado, y así que es todo dejó fuera de él.** Una cuenta de ventajas dice nada sobre
qué clases una carrera buscará, así que un *schema cuyo *`vehicle` requiere un atributo completa una
carrera, etiqueta ningún vehículo, y lee exactamente como un corrido que tener que haber *labeled algo. El
diálogo lee *`GET /batches/{id}/pre-label?connection_id=` para el modelo escogido - y otra vez cuándo
los cambios de modelo, porque un *schema de clases de polígono es un puntuales para un *segmenter y una negativa
para un detector - y asoma tres cosas: las clases  pide; junto a ellos cada clase él
no, con la razón - ninguna forma estos productos de modelo, o un atributo una predicción no puede suministrar;
y lo que la carrera escribe (*Escribe cajas.*). Las listas salen el cable más que ser derivado
del clavó *schema en el navegador, porque el mismo estrechamiento decide lo que el corrido realmente
apunta con.
 Están asomados otra vez bajo el resumen de una carrera resuelta, el cual es donde un corrido que *labeled nada es
de hecho leído. Un *schema sin *askable la clase en absoluto rechaza esto leído, y el diálogo *renders
que negativa y deja *`Start` muerto más que esperando a la prensa para producirlo.

**Un modelo que etiquetas las imágenes enteras corre una clase diferente de corrido.** El diálogo lee el modelo
*`offers`: cuándo cada oferta que respuestas el clavados *schema es *`classify` (*SigLIP 2  único un), la
carrera es un clasificar corrido, y el diálogo dice tan por qué  pide. El campodeafinidad puntual da manera
a **#Sello por imagen**, un *segmented elección de *Varios* (*`multi_label`, el *default, el servidor
propio) o *Un* (*`single_label`: la #sello superior sólo, y nada en una imagen que ya tiene una etiqueta),
y **marcador Mínimo**, vacío por *default. Vacío omite *`minimum_confidence`, así que el servidor aplica
su clasificar piso de *`0.001` más que el detector *`0.35`; un valor escrito de 0 a 1 está enviado.
La copia dice que los marcadores son semejanza cruda , no probabilidades, que unos regresos de piso más altos menos
#sello, y que una clase una imagen ya tiene y cualquier imagen alguien ha revisado nunca es
*overwritten. La lancha envía *`task: "classify"` y *`label_policy`, y el plan leído lleva
*`task=classify`. Una detección o modelo de segmentación envía tampoco clave y mantiene *`0.35`. Qué corrido un
modelo toma está decidido por el modelo escogido, nunca adivinó: un *schema mezclando cajas e imagen-clases
de nivel ofrece ambas clases de modelo, un clasificar el plan del modelo lista las clases de caja como *ninguna forma estos
productos de modelo*, y escogiendo un modelo cambia los controles. Un clasificar el modelo no es un candidato para
un *schema sin imagen-clase de nivel, ni un detector para un *schema de imagen-clases de nivel sólo; cada
estancias en el seleccionar, inutilizado, nombrando qué  contesta. Clases cuyos nombres leídos como la misma palabra
está listada como *lee como la misma palabra como ...*. Un modelo que ofertas tanto clases encima uno *schema está
tratado como carrera de región.

**Reemplazando un pase más temprano es un *tick, fuera por *default.** La configuración viva - el modelo,
la afinidad puntual mínima, las clases puntuales, y la cuenta de qué una carrera consideraría -
sienta bajo *whichever resumen el modo escribió, en cada modo con algo dejó para lograr:
durante un corrido también, con sus campos y el *tick discapacitados, y bajo un *`done`, *`stopped` o
*`failed` resumen siempre que el trabajo tiene un *untouched la ventaja dejó, si o no cualquier cosa en él
es *pre-*labeled. Dónde el trabajo aguanta
*pre-*labeled marcos, debajo  sienta **Reemplazar las #sello de modelo en *N *pre-*labeled marco(*s)**,
*unticked, diciendo que enmarca cualquiera ha editado, confirmado o *skipped en este trabajo, o que
otro lote confirmó, nunca es tocado y que esto no puede ser deshecho. *N Es el trabajo
*`pre_labeled` cuenta, así que  incluye enmarca otro lote confirmó:  es un superior atado,
porque ninguna cuenta declarada más barata existe. *Ticked, la línea de cuenta añade que el corrido también reemplaza
las #sello de modelo en aquellos *N marcos, y el lanzadores -
*`Start`, *`Run again`, *`Continue` o *`Try again` - va vivo. Un trabajo con nada *untouched izquierdo
y la caja *unticked no ha corrido para lanzar en absoluto, así que la prensa es discapacitada y el aviso nombra
el *tick tan qué daría el corrido algo para hacer. El resumen de una carrera resuelta informa cuántas
regiones de modelo más tempranas  reemplazó, y cuántos marcos  dejó sólo porque otro lote
les confirmó (*`assets_protected`): *pre-*labeled marcos en una carrera de reemplazar, y marcos sin
#sello en cualquier carrera.

*`POST /jobs/{id}/pre-label` Respuestas *`202` con un trabajo de fondo, en la exportación y
peso-rutas de descarga' contrato, y el diálogo lo encuesta exactamente tan *`ExportDialog` urnas una
exportación: nada aquí esperas para el corridos para acabar, pero nada cierra sobre un resultado oculto
tampoco. Un diálogo reabierto después de un *reload, en un segundo tabulador, o sobre una carrera lanzada de una
terminal lee *`JobOut.pre_label_run` - el corrido el trabajo él recuerda - más que
 un *id un componente pasó para mantener. Cada negativa la ruta puede producir logra el diálogo
como prosa - un trabajo cuyo lote paró ser *`in_annotation` bajo la prensa, un trabajo alguien
completó debajo lo, una conexión cuyos sitios de respuestas del modelo más que palabras, un clavó *schema
sin clase una detección puede ser escrita tan, y un local *runtime aquello no es instalado, cuyo
mensaje lleva el exacto *`pip install` para correr.

#### Coche-marcaje de la Visión general

La palabra del producto para un *pre-etiquetar corrido es **coche-#sello**: la persona lee *Coche-#sello*, el cable
y el CLI mantienen *`pre_label`, y lo que una carrera escribe es todavía **pre-*labeled*.  Está ofrecido sobre la
mesa de Lotes siempre que algún lote del proyecto declara *`pre_label` en su propio
*`allowed_actions` - leído del listado, nunca derivado de estatal aquí - y es ausente *otherwise.

**Mientras las imágenes están esperando,  es una línea  entre la banda y la mesa**: un robot boxeado, *233
ventajas no tienen ninguna #sello todavía. Un modelo les puede reclutar para ti para comprobar.*, entonces **Coche-etiquetarles** y
un ✕ (*No ahora*). La cuenta es el *`progress.unannotated` de cada lote que declara la carrera,
dejando fuera de un lote un modelo está reclutando ahora (su *`pre_label_run` *queued o corriendo), así que empezando una
carrera es lo que  marcas la línea va. **No ahora** lo pone fuera a la banda como botón de icono tranquilo
(*Coche-#sello*, su *tooltip *Coche-#sello 233 ventajas*) y está recordado por proyecto en este
navegador, contra la cuenta  estuvo dicho a: la línea vuelve sólo cuándo más las imágenes están esperando
que aquello - las imágenes nuevas llegaron. Con lotes que declara la carrera y nada esperando, no hay ninguna
línea y el icono de la banda todavía lo ofrece, desde un *re-atropellar *pre-*labeled la obra es legal dónde
declarado. Ambos abren el diálogo del proyecto sobre cada lote que declara la carrera; la
carta de fila de un lote y la #panel lo abre encima que lote sólo, Coche *titulado-#sello* y el nombre del lote.

La línea llega durante una sesión - un lote aprobó, imágenes *ingested - por inaugurales su fila y
ascendiendo a sitio, y hojas por cerrarlo, la mesa que sigue; una página que cargas con obra
esperar sencillamente lo asoma. Puesto fuera, sus viajes de botón a la banda y acaece el icono
([*`DESIGN.md`](../../DESIGN.md#a-line-that-offers-work)).

El diálogo toma el mismo modelo y controlesdeafinidad puntual como el por-diálogo de trabajo
(un componente, una copia de la prosa, incluyendo el clasificar controles encima), entonces una lista de control de los lotes que declara la acción,
cada cual con su *untouched cuenta y comprobado por *default cuándo aquella cuenta es encima cero. Su botón
de inicio dice qué  logrará - *Coche-etiquetar *· 233 imágenes*, el *untouched imágenes del comprobó
lotes - y postes *`POST /projects/{id}/batches/pre-label` con exactamente el comprobados *ids, tan lo que
las carreras es qué estuvo visto. **El elegir es por el lote y la lancha es por trabajo**: la respuesta aguanta uno rema para cada
trabajo abierto de cada lote comprobado, y el diálogo lista cada cual bajo el nombre de su lote, enlazando a
la #panel de aquel lote y diciendo tan cuando  unió un corrido ya en vuelo; un lote cortado a tres
trabajos lee como tres filas, *`BATCH · job N`. Cada fila sigue su carrera propia a través de
*`GET /background-jobs/{id}`: **Queued*, *Marcaje* con su cuenta, entonces *Hecho*, *Anulado* o
*Fallado* con la razón en prosa. Cuándo una carrera acaba la Visión general *re-lee el proyecto una vez, con el
diálogo abierto o cerró. La fila del lote en la mesa de Visión general asoma un **Reclutando *n/*m** metro mientras el
lote  *`pre_label_run` - la carrera más nueva a través de sus trabajos - es vivo, y el diálogo propio de cada trabajo
lee que la carrera del trabajo después. Una negativa - un alfiler sin clase las formas del modelo pueden ser
escritas tan, nombrando el lote para dejar fuera - *renders como prosa en el diálogo, y ningún trabajo está
lanzado.

#### Revisando un *pre-*labeled lote

Las #sello de un modelo están revisadas en el *annotator, un marco a la vez. La #panel del lote lleva el progreso de la
carrera (la fila está **Reclutando *n/*m** el metro y la #panel es *Un modelo está reclutando línea* de #sello,
mientras  es vivo) y la acción hecha después, y nada más de ellos: confirmando o *discarding las #sello de un modelo no es disponible al por mayor
*anywhere en el navegador.
En el editor un marco que aguanta sólo las #sello de un modelo es *`pre_labeled`, y un *unedited una ofertas
**Confirman #sello** (*`pre_labeled → annotated`, el *`confirm` acción) de su propio
*`allowed_actions`. Sacando las #sello de un modelo es el editor  normal elimina, y un reemplazando
*re-corrido del *Pre-diálogo de #sello es la manera de rehacer  el pase de la máquina sobre marcos todavía
*`pre_labeled`. Por-umbrales de clase y un filtro de umbral son intencionadamente no aquí todavía.

### El Añadir diálogo de imágenes, y el orden las fuerzas de ámbito

Añade las imágenes es **un diálogo  sobre el proyecto, no una página**: centrado, tres pasos en una pista -
**1. Carga**, **2. Encuadres & de marcos**, **3. Lote** - abierto de la barra de proyecto es *Añadir
imágenes* (un botón encima Visión general e imágenes, la primera entrada del desbordamiento en otro lugar) y de la invitación de una sección
vacía. *`ProjectScreen` Lo posee (*`AddImagesDialog`, *`screens/addImages/`), así que cada
puerta abre el mismo un, y los controles anfitriones si  es abierto en el *URL como *`?add=images` en la
sección  estuvo abierto encima. *`/projects/:id/ingest`, la página  utilizó para ser, redirige a
*`/projects/:id/overview?add=images` con *`replace`.

**El flujo *outlives el diálogo.** Sus vidas estatales en el componente por encima del *`Dialog`, el cual
*`ProjectScreen` mantiene montado mientras  está cerrado, así que cerrando escondrijos el flujo más que *discarding
lo: una carrera mantiene encuestar y todavía *refreshes la mesa de lote cuándo  aterriza, un clip mantiene descodificar,
y *Añadir las imágenes* reabre encima lo. Una vez el flujo ha resuelto - un lote hizo, una importación anulada o
inicios que cierran fallados el próximos uno encima. Dejando el proyecto *unmounts lo, el cual es una importación
de clip  es anular por la misma ruta el Anular el botón toma.

**La pista.** Tres segmentos llenan como los movimientos de flujo - un *`scaleX` transforma, 300*ms en la facilidad
fuerte-fuera (*`cubic-bezier(0.23, 1, 0.32, 1)`) - y un segmento logrado antes de que el asomado puede ser
pulsado para andar atrás a él, hasta una carrera existe: una carrera es una fila  en el servidor y no puede ser
*un-lanzado, tan de paso 3 no hay ningún excursionismo atrás. La página de cada paso introduce del lado el
paseo está encabezando (24*px y opacidad, 220*ms); moción reducida debajo nada mueve. El *footer lleva
una manera atrás, un secundario, y el paso es uno  acción llenada. Qué paso el flujo ha *logrado* está
derivado del dato - una carrera o una importación es paso 3, una fuente registrada o un clip leído alguien
escogió cortar es paso 2 - nunca almacenado junto a él.

El diálogo corre **tres mecanismos, elegidos por qué las limas resultan para ser más que por un cambio
de modo**: imágenes, *`.pcd`/*`.ply` escáners, y un clip. Los escáners son *routed por prórroga primero y una gota
que les mezcla con cualquier cosa más está rechazada en palabras; un en fila india el vídeo de llamadas del navegador es un
clip , *donde el anfitrión tiene unos medios de comunicación *runtime*; todo más es imágenes, incluyendo un directorio que
pasa para aguantar un clip. Sin medios de comunicación *runtime (*`useMediaRuntime()` es *`null`) el diálogo nunca
menciona vídeo; el diálogo no ofrece el servidor-lado *ingest, el cual es un CLI , *MCP y ruta de RESTO. Las dos clases de directorio
comparten su carrera (*`useIngestRun`); el clip comparte no *lifecycle con ellos, porque las cosas
detrás les  no - un directorio es uno  *`IngestJob`, un clip es un *`VideoImportService` sesión
con un tramo arbitrario de tiempo en el medio (*`useClipImport`). Ve
[*ingest.*md](ingest.md#a-video-import-is-a-session-not-a-run).

#### Paso 1, Carga: la selección leída atrás, entonces envió

Un *dropzone toma limas o una carpeta (*Escoge limas*, *Escoger una carpeta*, o una gota *anywhere en el
paso, el cual reemplaza la selección). Qué estuvo escogido está leído atrás antes de que cualquier cosa está enviada,
**preestreno primero y sin carta alrededor lo**: las ventajas de medios de comunicación en el ancho lleno de la columna - el
clip él, *playable; los cuadros como mosaico, el primer en dos veces la medida y cuatro junto a él,
el último refrán cuántos más; los escáners por nombre - con el ✕ aquello lo aclara encima su esquina, entonces
uno *caption: qué estuvo escogido, su medida y hechos encima una línea (para un clip, la
lectura propia del descodificador: duración *· medida encima pantalla *· bytes *· envase *· *codec *· tasa de fuente), y *Escoger otra vez*.
Si *este navegador* puede descodificar un clip es un punto  y palabras debajo lo, y por qué aquellos asuntos -  está
descodificado aquí y nunca cargado - es en su *info carta. El paso de Ventajas del diálogodeproyecto nuevo es esta
vista misma. Las imágenes y los escáners están nombrados aquí
(*nombre de Fuente*, sugiriendo la raíz de la primera lima, porque sin uno el servidor nombra la fuente
- y el lote después de que él - por el cargar es el contenido digiere), y los escáners declaran su **marco
de coordenada** aquí también, sin *default:  monta en la inscripción él, y el servidor puede no leído
él de los bytes. El primario es *Carga *N las imágenes* / *Cargan *N escáners*, el cual registra la fuente
- un *multipart petición, tan  hay un estado pendiente y ningún porcentaje - o, para un clip, *Escoger
marcos*, ofreció una vez el descodificador lo ha leído. Nada sobre un clip está cargado en absoluto.

Una inscripción rechazada *renders en la prosa compartida bajo la selección; andando atrás para dar un paso 1
después de una inscripción lee la elección atrás con la manera encima adelante, y su ✕ es un lleno retomar
(las estancias de fuente registradas en el servidor; la inscripción es idempotente).

#### Un clip está inspeccionado antes de que cualquier cosa está registrada

Nada sobre un clip logra el servidor hasta una persona ya ha visto qué  es:
*`@visionset/media` abre la lima en este navegador y envase de respuestas, *codec, medida de exposición,
duración y tasa de fuente, y sólo entonces es una tasa escogida, una sesión abierta y el primer marco
envió. Los hechos salen el envase, nunca de la prórroga, y cada cual puede faltar sin
la carta que cae aparte: un *unparsed el envase lee *`unreadable`, y la tasa lee *`variable`
donde la inspección  *`sourceFps` es *null. Aquel campo es **opcional a propósito** -  es la tasa
el clip estuvo *disparado* en, y un variable-marco-clip de tasa tiene no solo un.  Monta al servidor como
*`VideoMetadata.fps`, todavía *null, y la tasa la importación está siendo *cortada* en nunca es escrito allí
para llenar el vacío: aquello uno es *`extraction_fps`.

Un clip el descodificador del navegador no tomará nunca logra paso 2.  Coge uno  de *`VideoRefusal` está
cerrado conjunto de razones, cada escritos como propio título y remedio: ninguna pista de vídeo, un envase que
 no *parse, un *codec este navegador  *`VideoDecoder` no maneja (otro navegador puede;
*re-codificando a *H.264 ), o un navegador sin *WebCodecs, *`OffscreenCanvas` o trabajador de módulo para
ofrecer - cuál es también lo que una página servida fuera de un contexto seguro parece. Ninguna sesión está abierta
en cualquier de aquellos casos, así que una negativa cuesta el proyecto nada.

**Cada importación es una fuente nueva , y ninguno de ellos *collide.** Un *`VIDEO` fuente  *locator es el
opaco *`video-import:<uuid4>` las mentas de sesión, así que importando el mismo clip dos veces produce dos
fuentes y *re-hace la obra. El contenido único que dirige salva el almacenamiento: derrumbamiento de marcos idénticos
a una ventaja, el cual es por qué el resultado dice el lote puede aguantar menos marcos que la estimación.

#### Paso 2, encuadres & de Marcos, y A

Un clip está cortado aquí: un jugador de preestreno compacto y la mano-rodado *multi-variar ***timeline editor**
debajo lo, su pista vacía que invita el arrastrar de interior él. La selección es segundos enteros : un arrastrar
pinturas segundas celdas, unos inicios de gama en un segundo exacto y fines sólo antes de su último un cierra
(el segundo final parcial del clip es el celda más corta), y sólo los segundos de marcador están
etiquetados bajo la pista. Los mangos arrastran y *nudge por un segundo (turno para diez), Elimina saca
una gama, y unos matorrales de clic el jugador - dentro de una gama seleccionada él preestrenos, tocando de aquel
momento y parando donde los fines de gama. Junto a él, **Marcos por segundo** es un número escrito (cualquier
positivo un; un espacio o un cero *withholds la importación, con la razón bajo el campo), y
**la medida** es un seleccionar de porcentajes por lado, 10% a 100% en *fives, cada opción que dice la
resolución  almacena. La cuenta  vienen a es exacto - el *mirrored *`ceil` aritmética sobre la
selección fusionada, *ported del *kernel - y  está dicho una vez, en la acción, *Importación *N marcos*,
el número el servidor esperará; ninguna línea bajo los campos lo repite.

**A** ventajas el paso y es igual para todo tres clases (en el diálogodeproyecto nuevo, donde el
proyecto no tiene ningún lote todavía,  es el nombre de lote  solo): un seleccionar de **lote Nuevo** (entonces su nombre, *defaulting a
la fuente es o el clip es) o uno de los** lotes de borrador de **el proyecto. Qué borradores pueden tomar más está
leído del cable, nunca de *`state`: un borrador no declarando *`edit_membership` está listado y
*withheld con su razón, y un lote que declara  está ofrecido cualquier cosa  su estado lee. Un objetivo
malo es 404 o 409 *antes de una fila de trabajo existe*, de modo que negativa *renders en este paso, junto a la
elección que lo causó. Para imágenes y escanea el primario es *Crea lote* (o *Añadir a lote* para un
borrador); la carta de fuente encima  nombra qué estuvo cargado.

#### Paso 3, Lote: la carrera, entonces dos maneras encima

La carrera de directorio asoma *`processed of total` contra una barra y su estatal - un directorio declara cuántas
 limas  aguanta antes del primero está leído - y dice la carrera mantiene ir si el diálogo está
cerrado. Todo después de la lancha es en el trabajo: *`error` es el causa fatal, y *`failures`
el por-informe de lima, **agrupado por amable** (*`unsupported` es ruido de operador, *`corrupt` es pérdida de dato),
nombra tan *basenames con la serie llena en *`title` porque para un directorio *ingest
*`IngestFailure.name` es la ruta de servidor llena. Un *`failed` la carrera ofrece ***Resume**, el cual es un rehacer,
no un *skip, y un rechazado *resume está titulado aparte del error propio de la carrera.

Un clip asoma *`materialized of expected` marcos: *`expected_frame_count` estuvo computado servidor-lado en
*`start`, tan  hay un denominador antes del primer marco existe, y la cuenta es el hilo
principal   la cuenta propia de qué el fregadero tomó (ve [*`media`](architecture/frontend/media.md)). **Anula
la importación** es el *footer es mientras la importación es en vuelo:  para descodificar y echa el escenificado
enmarca fuera, y ninguna ventaja y ningún lote existen todavía, tan  hay nada para deshacer.  Va inutilizado,
con la razón junto a él, una vez el cometer es en vuelo - una transacción que no puede ser tomado
atrás. Un rechazado comete *renders tan prosa aparte de un descodificar fallo, porque los dos tienen
remedios diferentes.  hay no *Resume para un clip: una sesión parada está abortada y retomó.

Un flujo resuelto nombra el lote  llenó - **“el nombre” está a punto, como borrador**, con la
cuenta propia del lote, porque *`processed` no es la medida del lote una vez contenta dirigir derrumbamientos
elementos idénticos - y ofrece dos maneras encima:

- **Aprobar intercambios** de lote el contenido del paso para la aprobación, en sitio: la misma forma el
  lote  propio aprueba sorteos de diálogo (*`ApproveFields`, *`useApproveForm` en *`BatchLifecycle.tsx`) -
  *Empieza anotar ahora*, el plegó Trabajos con *Una Ruptura* / *de trabajo* y su *stepper - con sus
  botones en el *footer, porque un diálogo sobre un diálogo es el cosa un flujo modal no tiene que
  abrir. Aprobado, el paso dice qué aterrizado (*Aprobado contra *v3, cortado a 2 trabajos, y abrir para
  anotación.*) Y las ofertas **Abren el lote** - su #panel en la Visión general, a través de *`onOpenBatch`,
  el cual también cierra el diálogo porque la alocución del destino no lo aguanta. La aprobación está
  ofrecida en el lote  *`approve` *declaration y un activo *schema; sin un *schema el paso dice
  qué necesidades de aprobar y dónde para  definirlo, y ofrece el lote en cambio.
- **Añadir otra fuente** empieza el paseo encima. Los lotes esta sesión hizo está mantenido y listó.

Para imágenes y escanea el *footer  la manera atrás es **A otro lote** - la misma fuente, atrás para
dar un paso 2: *re-*ingesting una fuente registrada es libre. ** Está ofrecido, nunca tomado**: ningún redirigir encima
conclusión, porque el mismo paso lleva el por-informe de lima, y un *`failed` la carrera coge el
resultado  también - una carrera parcial tiene un lote. *`batch_id` No es en la fila de trabajo hasta que  completa, así que un
corrido en el vuelo tiene nada para abrir, y uno que nunca logró un lote dice tan en palabras más que
ofrecer un botón que no puede obrar.

Nada está filtrado en el navegador y  hay no *`react-dropzone`. Cada filtro la biblioteca
aplicaría - *MIME tipo, medida, por-rechazo de lima - es una regla el servidor ya posee y rechaza
mejor, con el *kernel  razón propia; duplicándolo aquí sería una segunda ortografía de la
listadeformato aceptado.  hay no *`partial` clase de fallo más:  fue con el servidor-descodificador
de lado (#452), y un medio-el clip descodificado es ahora una sesión aguantando marcos y cero ventajas.

### El *schema editor, y el tres 409*s

El editor es donde *`docs/content/api.md`  "rama en el código, nunca en el estado" gana
su mantener, porque todo tres negativas  puede cumplir es **409**, y cada cual tiene su remedio
propio - *branching en el estado diría ninguno de ellos aparte:

| Código | qué  significa | lo que las ofertas de editor |
| --- | --- | --- |
| *`DESTRUCTIVE_SCHEMA_CHANGE` | la versión nueva angosta el contrato | **Salva en todo caso**, el cual *retries con *`?allow_destructive=true` |
| *`SCHEMA_CHANGE_WOULD_ORPHAN` | las anotaciones ya existen bajo una clase afectada | **Cercana**, y nada más |
| *`STALE_WRITE` | el borrador movió desde entonces  era último leído - un segundo escritor es salva, o un publicar, aterrizó primero | ***Reload el borrador**, el cual *discards la copia local y *re-semillas del servidor |

Un cliente *branching en el estado ofrecería el *override para ambos del primer dos y
bucle para siempre en el segundo - el fallo *`SchemaChangeWouldOrphan`  *kernel *docstring
advierte aproximadamente, y la razón  es intencionadamente *no* una subclase de
*`DestructiveSchemaChange`. El tercio tiene un remedio de su propio, y  es tampoco del
otro dos es: "Salva en todo caso"  silenciosamente *overwrite cualquier cosa el otro escritor puesto allí,
el cual es la actualización perdida  *`STALE_WRITE` existe para impedir, y "Cercano" dejaría el
editor que asoma un borrador el servidor ya no reconoce. *Reloading Es el remedio único que
 no tampoco perder obra o dejar la pantalla *lying.

*`SchemaService.preview` Es *routed en *`POST .../schema/preview` -  contesta ambas puertas el
lo publicar , *`is_destructive` y *`is_refused`, sin escritura cualquier cosa - y
**el editor lo llama**: una vez antes de una clase deja el borrador, una vez antes de un publicar, y
una vez el borrador ha aguantado todavía para 400*ms, así que el cometer la barra puede listar qué ahorro publicaría.
El primeros dos son por tanto contestados antes de cualquier publicar está enviado. Una clase que ya
lleva las #sello nunca logra un publicar petición en absoluto:  coge uno  el diálogo terminal que nombra
las anotaciones y ventajas que lo bloquea, contado, y ningún botón que inicios un salvar el
diálogo sabe será rechazado. Una clase que lleva ninguno coge una confirmación , el cual nombra
cuántas clases estrechas y declara que nada ya *labeled está invalidado.
También nombra lo que el estrechamiento *defers: un lote todavía abre en el *outgoing la versión mantiene
escribir la clase que estuvo caído, y aquellas #sello bloquean una emisión más que este salvar.

**La sección de Clases es una mesa , y una clase está editada en una #panel junto a él.** El borde de carreras de la sección a
borde bajo la barra de proyecto, como la Visión general e imágenes  (bajo *`lg`, dentro de la columna de
la #tira,  está enmarcado en cambio), y de *`lg`  está cabido a la ventana: el interior de
rollos de la mesa él bajo un encabezamiento pegajoso, su columna *hairlines llevado encima bajo la última fila.  Está
compuesto superior a inferior como:

1. **Una banda**, 48*px: el icono de etiqueta, **Clases** y cuántos (*12*, o *3 de 12* mientras una lente o
   el filtro angosta él), y en el derecho cómo la mesa está mirada en - una lente, **Todo** / **Cambiado
   en recluta** / **No utilizado**; un **Filtro** por nombre, el cual *`/` foco de *anywhere en la página y
   la evasión aclara; el **botón** de icono de la Historia (Historia *nombrada, versión *N activo*, su *tooltip
   *Historia *· *vN*), el cual abre la #panel de historia (abajo); y junto a él **Nuevo**, la acción de delantero de
   la sección y, hasta el borrador aguanta un cambio, su un control llenado.
2. **Avisos**, sólo cuándo  hay algo para decir, cada cual una línea a través de la sección: una versión
   publicó debajo un borrador sucio, un *stale borrador, un *autosave o publicar negativa - siempre en
   prosa, nunca como código.
3. **La mesa** (*`ListGrid`), una fila por clase en *hotkey orden, 44*px filas, cada columna al mando de
   un icono y una palabra: **Clase** - su color, su nombre (*clase Nueva* mientras  tiene ninguno) y cuántos
    atributos, *inline y *muted; **Formas** - un chip pequeño para cada forma  puede ser
   dibujado con, nombrado para él (*Caja*, **Rotated caja*, *Polígono*, *Etiqueta*, *3D caja*), envolviendo a una
   segunda línea en una columna estrecha más que *clipping; la clase de una versión publicada lee el mismo
   debajo **Dibujado como**. (Las marcas de la historia de versión todavía dibujan cada forma como el *annotator hace.)
   **Atributos** - por nombre, con *\** en el requerido unos, truncados, la lista entera con la clase de cada
   un en un *tooltip, o una pizca;
   **Anotaciones** - la cuenta, bien-alineado, junto a una barra delgada en el color de la clase medido
   contra el proyecto  la mayoría de-clase utilizada, o *No utilizado todavía*; **Imágenes** - cuántos lo llevan;
   **Clave** - su *hotkey, 1 a 9 para las primeras nueve clases, ninguno después de que; y una **⋯** carta. Cerca
   llena una fila inmediatamente.
4. **El cometer barra**, flotando sobre el pie de la mesa una vez el borrador aguanta algo (abajo) -
   no toma ninguna fila del diseño.

Pulsando el nombre de una fila abre su clase en la **#panel de clase**, en el borde derecho de la página;
**Nuevo** abre la misma capa en una clase que no existe todavía. ↑ Y ↓ (o *J y *K) movimiento
entre las filas, e introducir abre el enfocado uno. Las ofertas de carta de **⋯** una fila **Editan clase**,
**Deshacer sus cambios** para una clase el borrador ha editado, y **Sacar clase** - pedido del servidor
primero, como cada traslado, así que unos marcos de clase ya llevan está rechazado en el diálogo que dice
qué marcos; el elemento nunca es *greyed fuera al frente de la respuesta. El encabezamiento de
la #panel nombra la clase - *Editar* y su nombre como la #panel abrió, junto a su color, o **Añadir
clase** - encima una línea de estado: cuánto está dibujado con la clase, la versión que lo presentó y
si el borrador lo ha tocado (*427 anotaciones *· desde *v1 *· editados en borrador*), o, cuándo añadiendo,
que  une el borrador y barcos con la versión próxima. La misma línea dice lo que parones el ahorro
de clase - un nombre que es vacío o pertenece a otra clase, ignorando caso, como el *API requiere, o un
atributo sin un nombre - así que un error nunca mueve las filas abajo lo.

El ente es un **inspector **: uno rema por hacienda, su #sello en una columna izquierda y su valor en el
derecho, así que la acción de #sello un borde y el valora otro. **Nombre**. **Color**, el *swatches ellos en
la fila: primero el color el nombre deriva (un *dashed red, comprobado mientras ninguno está declarado, y la
manera atrás a él), entonces los doce colores de la paleta de clase, el escogido uno con un control encima él en
*whichever de blanco o cercano-negro lee encima lo, y última la manera a cualquier otro color, ronda como el
resto - un **+** en una red, o, una vez la clase tiene un color de la paleta, aquel color comprobado con un
pequeño **+** en su esquina, llenado en colocar tan nada en los movimientos de fila.  Abre el *picker de él -
saturación y brillo en una plaza; un *eyedropper
donde el navegador tiene un (dejado fuera en otro lugar), *hue en una #tira y copia; y el color escrito como
*Hex, *RGB o *HSL, escrito o *pasted en cualquier del tres y sólo tomado una vez  es un color entero . Ambos
*sliders también movimiento con los tonos de flecha. no hay ninguna opacidad: la tela pone su transparencia propia en
cada forma y chip. En la clase del diálogodeproyecto nuevo rema el color es un *swatch solo cuyo
*popover controles igual *swatches, el último un que abre el *picker debajo les.
**Atajo**, el sitio de la clase en la lista, elegido como número, cada nombrando la clase cuyo sitio
 toma; los primeros nueve sitios son el *annotator  *hotkeys 1 a 9, y la fila dice que qué tono elige
la clase o cuyo sitio  tomaría. La #puesto de una clase es parte de la versión publicada, así que
moviendo  es un *unsaved cambio como cualquier otro. **Dibujado tan**, las formas la clase está dibujada con tan chips en un campo, cada cual con su propio sacar
(*Backspace en el campo toma el último un posterior); pulsando el campo abre una lista de las formas las
ofertas de servidor - cajas, *rotated caja, polígono, máscara, *keypoints, *polyline y etiqueta para imágenes, 3D caja y
3D *polyline para punto-escáners de nube - cada cual con una línea en qué  pide de la persona que lo dibuja, y
escribiendo angosta él por nombre. Eligiendo un lo añade y eligiendo un escogido uno lo toma fuera. Una clase puede
aceptar muchos, imagen y formas de escáner juntos (cada #sello está comprobada contra su ventaja propia cuándo
 está escrito), y el último un que está no puede ser tomado fuera: su chip tiene ningún sacar y su fila en
la lista dice por qué, en palabras (*Unas necesidades de clase al menos una forma*). El campo está cerrado, con su
Los chips todavía legibles, mientras las cargas de conjunto ofrecidas o falla para leer (un falló leído dice tan, con un
*retry) y mientras un salvar es en vuelo; el teclado logra todo de él, y la evasión pone la lista fuera
sin cerrar la #panel. Una clase con un
*keypoint *spec lo asoma leído-único debajo **Dibujado como**: ***Keypoints**, sus nombres de punto en orden, y
**Esqueleto**, cada borde como par de nombres; un *keypoints la clase sin una dice tan. El *spec está
escrito sobre el *API, y cada editar aquí lleva él a través de sin cambios. Cuándo editando, **En el uso** dice lo que un editar costes encima uno tacha: el hecho - las #sello de una clase y los
marcos  son encima (*4,372 #sello encima 5 marcos*), o *No utilizados todavía* - y en su fin un *glyph
cuya carta dice lo que sigue. Una clase que no es utilizado todavía cambia libremente (un *info *glyph: *Cualquier
cambio aquí es libre.*). Una clase en el uso no puede ser sacado, y no puede perder una forma sus #sello están
dibujadas tan, hasta aquellas #sello están aclaradas (un aviso *glyph, *esperas de Traslado para estas #sello*:
*Sacando la clase, o una forma su uso de #sello, esperas hasta que  están aclarados.*). Tampoco es un error: nada ha
fallado, y una negativa, cuándo el servidor hace uno, está dicho en la línea de estado de la #panel.

**Los atributos** siguen, con su cuenta, como lista
densa: un 32*px fila por atributo con su clase como un icono, su nombre, cuántos elecciones  ofrece, un
asterisco en una columna de su propio cuándo  está requerido (descansando el puntero encima  abre *Requerido*:
*Una anotación de esta clase necesita un valor para este atributo.*), y una basura tranquila en el fin de la fila que pide antes de que  saca (*Saca *occluded?* — Anula, o
**Sacar atributo**). Una fila es
marcada *nuevo* cuándo la versión activa no tiene el atributo.  Abre - un a la vez - a
sus filas propias, colgados de su galón por líneas de árbol delgado: **Nombre**; **Amable** - **Texto**, **Número**,
**Booleano** o **Elección**; para una elección, **Elecciones**, cada cual en una bandeja gris pequeña - un punto y la
palabra, y su propio sacar junto a ellos - seguidos por un **Añadir** campo para escribir el próximo a, dónde
Introducir o una coma añade qué está escrito, dejando el campo lo añade, y *Backspace en el campo vacío
toma el último un atrás; pulsando una elección lo hace el *default, criado fuera de su bandeja con su punto
llenado (pulsando el *default aclara él), y una elección la versión activa no tiene sienta en un
*info-*tinted bandeja, marcado *nuevo*; para cualquier otra clase, ***Default**, en el control su clase pide - para un booleano, **Puso *default** hasta que uno
está puesto, entonces un cambio (Encima o Fuera) con un botón claro que lo toma atrás a ninguno;
y **Requirió**. Cambiando la clase aclara el *default, y sacando la opción que era el *default
lo aclara. **Añade el atributo** sienta en la sección está encabezando, por encima de la lista, así que  se queda donde  estuvo
pulsado; el atributo nuevo llega último, abierto, con su nombre en foco, y rollos él a vista.
El *API residuos un atributo sin un
nombre, así que ninguno logra el borrador: Salva tranquilamente cae uno nadie tocó, y rechaza uno aquello estuvo
llenado en pero no nombrado, diciendo tan en la línea de estado (*Nombre cada atributo, o sacar el
sin un nombre.*) Y poniendo foco en su nombre.

La #panel edita una copia. Nada logra el borrador hasta que **Salva** - o, cuándo añadiendo, **Añade … para
reclutar** - o ⌘↵ (*Ctrl+Introducir), y entonces la clase, sus campos y su sitio llegan tan uno cambia.
**Anula**, la evasión y el botón cercano dejan el borrador como  era. Mientras los cambios de controles de la #panel,
pulsando otra fila, **Nuevo** o **la historia** no lo reemplaza — una tostada dice *Llegada esta
clase primero* y el campo de nombre toma el foco atrás — así que un clic perdido no les puede echar fuera. Cuándo editando, **Saca**
sienta en el dejado del *footer y está comprobado con el servidor antes de la clase deja el borrador; una
negativa abre sobre la #panel, y cerrando  vuelve a la clase. Cerrando el foco de
regresos de la #panel a la fila de la clase, donde ahora sienta. El ente es el mismo *`ClassFields` componente el
*annotator es añadir-un-usos de diálogo de la clase, en su *stacked diseño.

Mientras el borrador aguanta *unsaved cambios, una fila lleva una marca - un punto en el *inset junto a su
*swatch, su #hueco reservó tan nada mueve, cuyo *tooltip dice qué cambiado en el *kernel  palabras
propias: verde para un nombre la versión activa no declara (también dicho como *Nuevo* junto al nombre),
azul para una clase el preestreno  *diff menciona, ámbar para una clase el preestreno dice los marcos todavía
llevan. Una clase el borrador sacó estancias en la mesa donde  estuvo, atacado a través de, rojo marcado,
con **Restaurar**, el cual lo pone atrás como la versión en vigor declara él - un traslado es un ahorro
de cambio  publicaría, y  está visto como uno. El filtro nunca cambia qué clase un editar
alocuciones; cuándo nada empareja, la mesa dice tan en su sitio. Un *schema sin las clases asoma
un estado vacío bajo la banda, *Ninguna clase todavía. Una clase es un nombre  para qué  dibujas, y las
formas  puede ser dibujado con.*, con su clase **Nueva propia**; *otherwise **Nuevo** sienta en la banda de
la sección junto al botón de Historia, y la barra de proyecto dibuja ninguna acción de Clases. Qué clase la #panel es abierta encima es estado de componente, no el *URL:  es
una lente  en la sección la persona es ya en, la misma prueba el ser de versión lee pases. La
barra de estado dice lo que los controles de sección: *12 clases *· 14,971 anotaciones*.

**Una clase que tiene ningún nombre todavía toma tampoco ruta.** El borrador puede aguantar un - nombrando una
clase está escrita obra , y el borrador existe obra tan escrita sobrevive - pero el contrato
publicado rechaza un nombre de espacio, así que el preestreno lo rechaza demasiado. El editor por tanto mantiene
un *unnamed clase fuera de cada ente de preestreno: sacando un es un lugareño edita sin petición,
y sacando una *clase* nombrada mientras uno espera para unos preestrenos de nombre el nombró clases sólo.
La #panel mantiene nueva unos de llegar: **Nuevo** escribe nada hasta que  está entregado, y
 rechaza un nombre de espacio en sitio (*Nombre esta clase.*). Un *unnamed la clase todavía puede provenir un
borrador salvado antes de que aquello; Salva rechaza el espacio con su mensaje propio y abre que la capa de
la clase - una respuesta más que un *greyed botón.

Aquello  no *demote el 409. Nada está cerrado entre un preestreno y el publicar, así que
alguien puede etiquetar una clase en el vacío y girar un preestreno que miraba seguro a una negativa -
cuál es por qué el publicar es la negativa propia se queda autoritaria, y por qué lo *renders a través del mismo
 bloqueador ve el preestreno alimenta más que a través de una segunda presentación que podría
ir a la deriva de él. El preestreno saca un viaje de ronda condenado; no decide.

*`compare` **Es** *routed desde entonces #231, y  contesta la cuestión vecina - qué
dos *publicó* las versiones hicieron a cada cual otro. Los usos de #panel de la Historia él para cada versión en contra
el antes, y la mesa para las marcas en una versión que es leído, y la sección
nunca computa un *diff aquí, más que  hace para la lista propia del borrador: *`domain/schema_diff.py` es el deletreando de aquella regla, y un
*TypeScript la copia iría a la deriva hasta la pantalla llamó un cambio seguro que el *API entonces
rechazó.

**El borrador *autosaves, en el servidor, en un *debounce.**  hay ningún "salvar botón" de borrador para
recordar para pulsar: cada editar *reschedules un 400*ms temporizador, y cuándo  dispara el borrador entero
- clases, nota y la versión  estuvo basado encima - está escrito a través de *`PUT
.../schema/drafts/curated`, nombrando la revisión  era último leído en. La respuesta
*`revision` está plegado atrás al borradorlocalmenteaguantado así que el próximo *keystroke es escribir nombres
él en turno; nada sobre aquel escribir nunca invalida la consulta que semillas el editor,
porque haciendo así que  *refetch en cada *keystroke y entregar el *derivation un objeto fresco a
*re-semillas de *mid-frase - *overwriting qué está siendo escrito, sin *unmount para  culparlo encima.
Cambiando a otro proyecto mientras un escribir es todavía pendiente no lo pierde tampoco: las
vidas de temporizador por encima de los tabuladores, en *`ProjectScreen`, y un cambio de ruta *flushes el pendiente escribe
al proyecto  pertenece a más que sencillamente anulándolo.

**Salva *flushes el pendiente *autosave primero.** Editorial pasa por el que envía borrador
sólo *`{revision, allow_destructive}`, nunca las clases ellos, tan  hay
*structurally ninguna manera de publicar algo otro que qué es encima pantalla - cuál significa la
revisión  nombra tiene que ser actual. A la espera del *flush antes de editorial es lo que parones un
teclista rápido de editorial la versión que *predates su último *keystroke.

### El cometer barra y la #panel de Historia

***Versioning Parece cuándo  hay algo a versión.** Mientras el borrador empareja la versión
en vigor, nada en el pie de la sección dice tan. El primero editar cria el **cometer barra**:
una isla que flota sobre el pie de la mesa, centrado - una píldora con un *hairline borde y un blando,
*layered sombra que impulsos él de la mesa en cualquier tema.  Asciende de su pie propio con a escaso
 se apaga, escala e impulso (200*ms en una facilidad fuerte-fuera, en absoluto moción reducida debajo) y
toma ninguna fila del diseño: la mesa mantiene su cota llena, nada encima  mueve, y la
mesa mantiene sala bajo su última fila así que cada rollos de fila aclaran de la isla. Mientras es abajo él
 es inerte, y un estado tacha aquello es siempre presente (*Versión *N activo *· *unsaved los cambios
crean *vN+1*) dice a un lector de pantalla lo que la isla dice al ojo. Bajo *`lg`, donde los rollos
de página,  engancha por encima de la barra de estado y la sala para la última fila está aguantada en el fin de la página;
en un teléfono su pliegue de palabras a la cuenta, el número del aviso y *Salvar*, totalidad hablada todavía.
 Aguanta:

- ***N Cambios en borrador** - contado de qué *`POST .../schema/preview` dice, en el *kernel  propio
  *wording y nunca computado en el cliente, pidió una vez el borrador ha aguantado todavía para 400*ms
  (*`ClassFields` *emits un editar por el carácter escribió, y cada nombre intermedio es un paseo  sobre
  cada anotación en el proyecto que nadie pedido). Un borrador cuyos cambios únicos el *kernel
  *diff no lista - un color, el sitio de una clase - lee **Unsaved cambios*; la
  primera versión de un proyecto cuenta las clases  declararía.
- **Reseña**, un *popover por encima de la isla que lista aquellos cambios, cada línea que abre la clase  es
  aproximadamente, y la ofrenda de línea de una clase sacada **Restaura**.
- Un **N marcos en la placa* de manera cuándo el preestreno está rechazado (ve *Marcos en la manera* abajo).
- ***Discard**, El cual hace el borrador la versión en vigor otra vez. Nada está pedido primero: la
  tostada que dice tan las ofertas **Deshacen**.
- **Salvar versión *N+1**, la página está llenada control  mientras la barra es arriba - los** pasos Nuevos de
  **la barra de proyecto atrás a *`outline` entretanto.

La barra No tiene ningún campo para el mensaje de una versión: una versión está publicada sin uno, excepto una
versión restaurada, cuyo borrador lleva *Restaura versión *N* y lo publica como su descripción.

El** botón de icono de la Historia de **la banda abre la **#panel de Historia** en el borde derecho de la página: cada
versión, más nuevo primero, uno tacha cada cual - su mensaje (*Ningún mensaje* cuándo  tiene ninguno), y en el fin de la
línea cuándo  estuvo publicado, o *Activo* encima el en vigor - en un *graph de caminos. El camino
principal es el contrato comisariado ; las versiones publicaron mientras anotando, agrupados por *`provenance` (ve
[el *annotator](ui/annotator.md#the-pinned-version-and-adding-a-class)), rama fuera él en un camino
de su propio y *rejoin lo. Señalando en o enfocando una línea pone **Restaurar** donde su tiempo era -
no ofrecido para el activo un, el cual el borrador ya inicios de. Pulsando una línea abre que
versión y pone la #panel fuera; pulsando la versión ya abierta vuelve al borrador. La
capa dice nada sobre qué cambiado: aquello está leído en la mesa, donde  hay sala para él.

**Viendo una versión publicada** asoma sus clases en la misma mesa, leído-único, bajo una jefa de
uno cota fija. En su izquierdo, el mensaje de la versión como su título y uno tachan debajo lo: dónde
 provino (*Publicado de Clases*, *Del *annotator*, o su sesión de anotar), cuándo, la
versión  está comparado con, y qué  cambió - *2 nuevo *· 1 sacó *· 1 angosta*. En su derecho,
**Atrás para reclutar**; el explorador de versión - pasos a la versión más vieja y más nueva (*`[` y *`]` de
*anywhere en la página), una ventana de como máximo nueve puntos en sus caminos' colores que *tapers en un
borde con más más allá lo, y **vN de M*, el cual abre cada versión como listar *searchable por número
o mensaje; y **Restaurar *vN**, o *versión Activa* en la misma sala. Nada en la medida de
cambios de la jefa de una versión al próximo, así que la estancia de pasos bajo el puntero y la mesa nunca movimientos.

La mesa está marcada contra la versión antes de que (*`GET .../schema/compare`): una fila tocada lleva
una barra en su borde en su color de estado y *Nuevo*, *Cambiado* o *Sacado* después de su nombre, con el
*kernel  frases aproximadamente encima cerca. Una clase la versión cayó mantiene la fila  aguantó, atacado
a través de. En una fila cambiada la celda que cambiado es *lifted, y en él sólo qué movido es un chip -
**+** añadido, **−** sacado y atacado, *opcional → requerido* - mientras qué quedado lee sencillo. Una
clase la comparación llama destructiva lleva *Angosta*; si un cambio angosta es el
*kernel  solo, y una clase  habla aproximadamente es marcado cambiado incluso cuándo ninguna celda asoma qué. Un
*hotkey aquello movió espectáculos su dígito viejo atacado junto al nuevo un. Pulsando una fila abre la clase
en lleno, en una #panel puso fuera como la #panel de clase - las mismas filas de inspector - con nada para
cambiar: su color, tono y formas, y sus atributos con su clase, si cada cual está requerido,
y sus elecciones o *default, cerrados por **Cercanos**. La sección tiene ningún editar *affordance en absoluto - ningún
cometer barra, ningún Nuevo, ninguna carta de fila, ningún restaurar de una clase y ningún campo - y aquellos controles
son ausentes más que discapacitados, porque una versión publicada es inmutable y un control discapacitado
dice "no ahora" cuándo  hay ningún ahora. Una versión que declara ninguna clase dice tan en sitio de la
mesa.

**Restaura no reescribe historia.**  Hace el borrador que las clases de la versión, con la nota
*Restaura versión *N*; nada está publicado hasta que Salva, el cual les publica como la versión próxima.
Restaurando sobre *unsaved la obra lo reemplaza, así que la tostada que anuncia el restaurar las ofertas **Deshacen**.

**Qué versión está siendo leída es estado de componente, no el *URL.** La sección es un
destino ; una versión alguien está mirando en es una lente en la sección  son ya en.
Las reglas de navegación ([*`docs/content/ui/navigation.md`](ui/navigation.md)) declara la prueba.

La página No escribe ninguna descripción de su propio: el cometer la barra no tiene ningún campo para uno, así que una versión
está publicada sin un mensaje a no ser que  es un restaurar, cuyo borrador lleva *Restaura versión *N*.
 hay en ninguna parte para editar una descripción después - ninguna ruta, porque ningún método de servicio,
porque una versión es inmutable.
Él ahora viajes como el borrador  *`note` - una serie requerida el *autosave siempre envía, espacio
o no, más que un campo el cliente omite cuándo  hay nada escribió. El punto
 protegió no es perdido, sólo movió: una nota de espacio todavía acaece un *`null` descripción, porque
*`SchemaDraftService.publish` envía *`draft.note or None` a *`create_version` - la serie
vacía nunca logra la versión como él.

### Marcos en la manera

Un rechazado publica declara cuántos marcos lobloquean, y aquellos marcos son todavía allí
después. No tienen ninguna sección de su propio:  viven en un diálogo, logró tres maneras -
el **N marcos en la placa* de manera en el cometer barra, un Salvar los residuos de preestreno (*Este
borrador no puede ser salvado todavía*), y un traslado de clase los residuos de preestreno (*"*<class>" no puede ser sacado
todavía*, cerrado con **Mantener *<class>**).  Lee el listado detrás de las cuentas propias del preestreno
(*`POST .../schema/blocking-assets`, [*api.*md](api.md#reaching-what-is-in-the-way)) - El mismo paseo
sobre el proyecto, de la misma propuesta - así que el número el diálogo cita y las filas en él
no puede venir para discrepar. La negativa es terminal quieta :  hay no *override, sólo **Cercano** o
**Mantener *<class>**.

** Pide sobre el borrador el editor está asomando**, no una copia de él: la lista de clase proviene
el editor  propio *derivation, porque una segunda ortografía del cual las clases son encima pantalla es una
#panel que contesta sobre una propuesta nadie está mirando en. El leído es *deferred hasta aquella lista
ha aguantado todavía para el mismo 400*ms el *autosave resuelve encima.

El diálogo lista los cambios de estrechamiento y el por-cuentas de clase y, para un anfitriones que puede abrir un
lote, el primeros doce marcos bloqueadores y el total, porque cada fila *fetches un *thumbnail encima
monte y un angostando que huérfanos cinco mil marcos  *otherwise abiertos cinco mil
peticiones inmediatamente. El resto está declarado tan texto más que ofrecido como "ver todo", desde entonces
no hay ninguna vista angostó a aquellos marcos para enviar cualquiera a; la sección de Ventajas lista cada
imagen del proyecto, y puede ser angostado a una fuente pero no a aquellos marcos. **Unos enlaces
de fila a cada lote que aguanta su marco, nunca a un** - una anotación lleva un
*`asset_id` y ningún lote, así que un marco en tres lotes tiene tres destinos sinceros y
ningún preferidos uno, y un marco en ninguno coge ningún enlace más que una suposición. Aquello hace la
lista *pointless sin una ruta de lote, así que un anfitrión aquello alambra ninguno coge las cuentas  y ningún marco.

### Añadiendo una clase de la página de anotación

Una clase que no existe utilizado para costar un viaje de ronda a través de la sección de Clases **y un
lote nuevo**, porque el viejo uno clava la versión vieja. El *`+` en la paleta de herramienta
abre un diálogo que lleva los mismos campos (*`patterns/ClassFields.tsx`, compartidos con la
sección de Clases así que los dos no pueden ir a la deriva en geometrías, derivó colores o cómo las opciones de un
atributo están escritas), y el flujo es dos llamadas  en uno ordena:

1. **Salvar** las anotaciones pendientes,
2. **Publicar** la versión próxima - las clases de la *versión* activa más el nuevos un,
   nunca el alfiler del lote, porque las versiones son lineales y componiendo en un *stale el alfiler
   silenciosamente eliminaría todo publicó desde entonces.

*Re-Clavando el lote utilizó para ser un tercer paso aquí; publicando una versión aditiva
ahora mueve el alfiler de cada lote abierto en el mismo *kernel transacción, tan  hay ninguna
segunda petición dejó para ordenar, residuos o *skip.

**Paso 1 es primero porque el *schema *refetch reconstruye el *annotator tienda.** La
tienda es un *`useMemo` *keyed en el *schema, tan editorial antes de salvar *discards últimas pocas cajas del
usuario con una tostada de éxito encima pantalla - ningún error, nada para ver.
*`addClass.test.ts` Afirma la secuencia y falla si cualesquier dedos de par.

Encima éxito la clase nueva acaece el activo un. Aquel estado se mantiene a base de la página más que
 en la tienda, así que  sobrevive el reconstruir, y su dígito *hotkey llega libre
porque el orden de paleta *es* el *hotkey orden (#46).

***`Create and add another` Acumula en el servidor, no sólo en este componente.**
Las clases un sentando ha escrito es el proyecto  *`annotation` *schema borrador - una
fila de su propio, aguantado aparte de la sección de Clases  *`curated` borrador así que un medio-composición
de editor acabado puede nunca la filtración a qué este diálogo publica. Cada banco
escribe a través de, así que un tabulador cerrado pierde nada, y Anular es confirmar *discards la
fila compartida junto con la forma local. Porque el borrador no tiene ningún autor, abriendo el
diálogo a uno que ya aguanta las clases no les pliega a un frescos sentando
silenciosamente:  dice qué es pendiente y ofrece un *discard, desde aquellas clases pueden ser
alguien  más es y confirmando sin pedir publicaría clases esta persona
nunca escribió.

Confirmando publica *a través del borrador*: uno más escribe, compuesto en las clases activas del
proyecto más este sentando es - plegable en cualquier está escrito pero
no todavía amontonado - y entonces un publicar nombrando sólo la revisión que escribe
regresado. El servidor publica exactamente lo que los controles de borrador y nada un
cliente podría enviar en cambio, el cual es lo que  marcas él *structurally imposible de
publicar una versión otro que el encima pantalla. El leído él es *gated en el
diálogo que es abierto, la misma disciplina *`activeSchema` encima ya mantiene: un
*annotator página que lo pidió encima cada monte sería una petición  nada en
aquella página necesitó todavía.

Tres otras decisiones el editor hereda más que inventa:

- **Una versión es inmutable**, así que los borradores de editor y *publica *N+1*. Las
  versiones pasadas están leídas-únicos porque  están leídos-únicos - no hay ningún control, no
  inutilizado unos.
- ***`?confirm=true` Y *`?allow_destructive=true` es palabras diferentes** y nunca
  es fusionó. *`confirm=` Los guardias que destruyen dato (eliminando un proyecto);
  *`allow_destructive=` los guardias que angostan un contrato. Cada cual tiene su diálogo propio.
- **Un 404 de *`GET /schema` es una respuesta**, no un fallo: un proyecto empieza
  *schema-menos a propósito, de modo que el código acaece un borrador vacío  más que una superficie
  de error.

La geometría *picker ofertas lo que *`GET /geometries` publica - el *kernel
*`IMPLEMENTED_GEOMETRIES`, las geometrías un *`Annotation` puede llevar. *`GeometryType` Declara
más; el *kernel residuos el resto en escribir tiempo con *`UnsupportedGeometry`, y ofreciendo una
elección el *API rechazará es peor que no ofreciéndolo. El cliente No mantiene ninguna lista de su
propio, sólo el orden las formas están asomadas en (*`GEOMETRY_ORDER` en *`data/geometryCategory.ts`).
Mientras las cargas de conjunto, o si el leídos falla, el *picker espectáculos las formas propias de la clase inutilizados,
y un fallo está dicho con un *retry (#1128).

*`polyline` Estuvo ofrecido aquí para una emisión antes de que cualquier cosa dibujó un (#223), y #342 cerró
que vacío: una clase de camino ahora coge una herramienta real en el *annotator  #tira. El *picker no cambió
, el cual es el punto  - el *schema el editor ofrece lo que un *`Annotation` puede llevar, y
si una herramienta existe para  es el *annotator  empresarial de declarar, no esta pantalla es.

Las formas están ofrecidas como puestos de ***toggle botones, uno por forma**, cada asomando la forma como el
*annotator lo dibuja y su nombre, y el *toggles está **agrupado por categoría** más que piso listado
(#375): *`bbox`, *`obb`, *`polygon` y *`classification_tag` bajo *Visión de Ordenador Básico*, *`polyline` bajo
*Robóticas y ANUNCIO*. Cada categoría es un grupo etiquetado , y una categoría con nada ofreció debajo él
*renders no encabezar en absoluto. La misma agrupación y *toggles parecer en el *annotator es añadir-un-diálogo
de clase sin un segundo sitio de llamada, porque ambos *render *`patterns/ClassFields.tsx`. Una clase mantiene al menos
 una forma: el último un que está no puede ser girado fuera, y dice por qué.

Una descripción **de clase** no es editable, porque *`LabelClassBody` no lleva
uno. A la izquierda fuera más que almacenado dónde no sobreviviría un viaje de ronda.

## Ninguna pantalla llama *`fetch`

Nada en *`@visionset/ui-core` llamadas *`fetch`, construye un transporte, o sabe una base
*URL o un *credential - *`tests/scripts/ui_core_boundary.test.mjs` controles que línea. Una
pantalla logra dato a través de *`VisionSetDataClient`, el portuario el envase declara y un
anfitrión satisface; el *OSS la implementación propia de la aplicación es *`createOssDataClient`. Todo
aproximadamente *qué* puede ser pedido - rutas, parámetros, #ente, formas de respuesta - proviene
 *`src/generated/api.ts`, generado del comprometido *`openapi.json` y *gated
en contra él en cada petición de atracción. Una pantalla que *mistypes una ruta falla para compilar.

Una pantalla logra el cliente a través de un gancho:

```tsx
const client = useApiClient();
const projects = useQuery({
  queryKey: ["projects"],
  queryFn: async () => unwrap(await client.GET("/projects", {}), checks.checkListProjects),
});
```

*`unwrap` Es el adaptador solo entre los dos modelos en juego. El puerto  *`DataResult`
nunca echa -  contesta *`{ok, data, error, failure, status}` y deja la rama a
la visita - mientras *TanStack el modelo entero de la consulta es resolver-o-rehusar, y "rehusado" es
lo que paseos *`isError`, *retries y la superficie de error. Porque cada llamada pasa por
*`unwrap`, ninguna pantalla en este repositorio escribe *`if (error)` a mano.

## Leyendo una negativa

El *API *emits [un error *body](api.md) en cada estado: *`{code, message, detail?}`.
*`unwrap` Turnos él a un *`ApiError` de quién **primer** campo es el código , porque
*`docs/content/api.md`  la regla es que rama de clientes en el código y nunca en el estado -
*`DESTRUCTIVE_SCHEMA_CHANGE` y *`SCHEMA_CHANGE_WOULD_ORPHAN` es ambos 409 y sólo
el primero es *retryable con una bandera.

Dos códigos son el cliente   propios, para respuestas el contrato no puede describir:

| Código | cuando |
| --- | --- |
| *`NETWORK_ERROR` | la petición nunca logró un servidor - la mayoría de fallo probable en una herramienta cuyo servidor  empiezas a mano |
| *`MALFORMED_RESPONSE` | algo contestó, pero no con la forma del contrato: un *proxy, una puerta, una página de error del HTML |

*`ApiError.incidentId` Lee *`detail.incident_id`, el cual es donde un 5*xx pone el
cosa una persona puede citar cuándo el mensaje él es intencionadamente *withheld.

## El *credential

no hay ninguna cuenta, y desde entonces #179  hay normalmente nada para escribir tampoco.

**En esta máquina, el servidor firma el navegador en.** La aplicación pide una vez, con
*`GET /session`; las respuestas de servidor por poner un *`HttpOnly` galleta cuándo la petición
provino *loopback *y* dirigió el servidor como *loopback. La riña entera - los
modos, el *DNS-*rebinding caso, por qué una galleta es más segura aquí que qué  reemplazó -
es en [*auth.*md](auth.md#the-browser-session). Qué asuntos en este lado es que el
*credential es uno **ningún guión aquí puede leer**, así que "soy firmó en?" Es una cuestión
la aplicación tiene que pedir más que respuesta por mirar.

Aquello es por qué la aplicación  estado de sesión propia existe y la puerta no prueba
*`token !== null`. Cuatro estados: *`checking` (el redondea viaje, durante qué la
aplicación  *`TokenGate` *renders **nada** - un *login forma que centellea delante de
alguien quién nunca tiene que ver uno es peor que un marco de espacio), *`session`, *`token`,
*`none`. Las carreras de sonda una vez por monte, el cual es qué mantiene *`signOut` significativo: uno
aquello podría correr otra vez firmaría una máquina-usuario local directamente atrás en, y un 401 en
una sesión oscilaría a través de la puerta para siempre. Esta máquina estatal entera - la
sonda, los cuatro estados, la puerta - es el *standalone la aplicación es; el envase
reutilizable debajo toma un cliente ya llevando un *credential y nunca pide qué
uno estuvo obtenido.

**Un *token es el otro *credential**, *minted fuera de banda con
*`visionset token create --name ui`, presentado como *`Authorization: Bearer`, y la
manera única en para un navegador el servidor no firmará en - un *LAN cliente, un despliegue
que corre *`never`. La forma **verifica antes de que  adopta**:  pasa uno
*`GET /projects` con un *throwaway cliente y llamadas únicas *`signIn` en un 200. Almacenando
cualquier era *pasted y dejando la primera pantalla falla pondría el error en una
lista de proyecto, el cual entonces informa un problema sobre proyectos cuándo el problema real es
el *credential.

La forma es la **primera entrada ** sólo:  es lo que  un navegador que aguanta ningún *credential ve,
y por tu cuenta máquina nunca es visto. Una vez un *credential está aguantado, dirigiendo  es
**Acceso > de Encuadres ** (bajo *Este navegador*), no un control en el raíl. El acceso dice qué
*credential este navegador está utilizando - *sesión de Navegador* o **Token*, nunca el secreto - y
las ofertas **Utilizan un diferentes *token**, un *inline forma que verifica exactamente como la puerta es hace
(tanto pedir la aplicación  *`useTokenCheck`), y, en un *token, **Signo fuera**, el cual lo olvida y
regresa el navegador a la forma. En un Signo de *sesión del navegador fuera* no es ofrecido, porque una
página no puede eliminar una galleta puede no leído. *`SettingsScreen` Toma esto como un opcional
*`access` *prop (*`credential`, *`adoptToken`, *`onSignOut`) de su anfitrión y deja la sección
fuera cuándo ninguno está dado; él nunca controles o comprueba un *credential él.

Las negativas están dichas aparte por qué para hacer luego, no por estado: un 401 dice el *token estuvo
rechazado (*mistyped, revocado, o *minted para un diferente *workspace - el *API contesta
uno idéntico 401 para todo cuatro casos y un cliente no tienen que fingir *otherwise), y un
*`NETWORK_ERROR` dice el servidor no está contestando y nombra *`visionset server`.

### Dónde  está mantenido, y por qué

***`sessionStorage`.** El *credential sobrevive un *reload - cuál asuntos, porque la
página de anotación es el  pantalla alguien sienta encima para una hora y perdiendo el *token
en un accidental *refresh, con *unsaved geometría en la tela, es el momento peor
este producto tiene - y  es por tabulador, así que dos *workspaces en dos tabuladores  no *overwrite
cada cual otro.

*`localStorage` Estuvo rehusado:  escribe un largo-portador vivido *credential a disco sin
*expiry, y *VisionSet *tokens es válido hasta que alguien corre *`visionset token revoke`.
En-memoria-único estuvo rehusado para el *reload. Una galleta necesitaría un *login *endpoint el
*API no tiene.

Contra *XSS, *`sessionStorage` no es *meaningfully más seguro que un variable - un guión
inyectado puede leer un Reaccionar contexto tan fácilmente, y no necesita el *token en absoluto
cuándo ya está corriendo en una página autenticada. El defensa es un
Contenido -Seguridad-Póliza, no una elección de almacenamiento.

Cada acceso es *guarded: *`sessionStorage` **echa** más que regresar *null cuándo
un navegador lo rechaza, durante el primer *render, antes de cualquier frontera de error existe. El
*fallback es un en-tienda de memoria, así que la sesión degrada a "hasta que te *reload" en vez de
 a una página de espacio.

## El tema, y donde la elección está mantenida

Ligero y la oscuridad es una  *stylesheet: cada *token tiene un *counterpart bajo *`.dark` en
*`<html>`, y una pantalla sigue que clase a través de *`useTheme` y nunca lo pone. El
*standalone conjuntos de aplicación él del **Sistema / elección / Oscura** Ligera en Aspecto >
de Encuadres (*`/settings/appearance`; [navegación.*md](ui/navigation.md#the-rail)), El cual
reemplazó la carta de tema del raíl en #1285 — un *segmented control en la fila de Tema, el icono de la
elección junto a cada nombre. El sistema sigue
*`prefers-color-scheme`, luz cuándo el sistema dice nada, y mantiene seguir lo
vivo; Ligero y la oscuridad lo clava.

**La elección es la espectadora  es, mantenido en este navegador y nunca en el servidor.**  Es una
preferencia de vista  como un *thumbnail medida, así que  pasa por *`ui-core`  *`data/prefs.ts`
a *`localStorage` bajo *`visionset.prefs.theme`, con la misma sonda-escribir guardia y
en-memoria *fallback como cada preferencia allí. Nada sobre un tema está enviado al *API,
dos navegadores encima uno *workspace cada cual mantiene su propio, y perdiendo  cuesta un clic.

La aplicación  *`index.html` lee el mismo tono en un *inline guión y pone *`.dark` antes de
la primera pintura, porque la entrada de módulo es *deferred y una página oscura  *otherwise
centellea ligero; *`startTheme` en *`ui-core`  *`lib/theme.ts` toma encima de él, y la
aplicación  *`src/prePaint.test.ts` controles el dos a las mismas respuestas. *`SettingsScreen` Pone
nada él:  toma la elección actual como *`theme` e informa un nuevo uno a través de
*`onThemeChange`. La aplicación pasa *`useThemePreference()` y *`setThemePreference`; un anfitrión
que montes las pantallas pasa su estado propio y llama *`startTheme` y
*`setThemePreference`, o pone la clase él.

### Qué este navegador recuerda, y las reinicializaciones

Diseño > de encuadres y puntas, bajo *Este navegador*, aguanta dos reinicializaciones. Cada cual aclara sólo su propio *`visionset.prefs.*`
tonos, a través de *`data/prefs.ts`, y dice si  había cualquier cosa para aclarar:

| El botón | Aclara | Escrito por |
| --- | --- | --- |
| **diseño de Reinicialización** | *`detail-width:*`, cada *resizable la #panel es y el ancho de la capa | *`DetailPane`, *`SideSheet` (la capa de modelo), la capa de lote de la Visión general, el Espectáculo de #panel |
| **de lado de anotación otra vez** | *`autolabel.dismissed.*` y *`annotator.precise-device` | el coche-oferta de #sello No "es ahora", el *annotator  pistadeaparato preciso |

Las familias claves están nombradas una vez en *`data/prefs.ts` (*`PANEL_WIDTH_PREF_PREFIX`,
*`AUTO_LABEL_DISMISSAL_PREF_PREFIX`, *`PRECISE_DEVICE_HINT_PREF`) y los escritores utilizan
aquellos nombres, así que una reinicialización no puede ir a la deriva de qué él reinicializaciones. Tampoco toca el tema, el
raíl  estatal, los tabuladoresdeproyecto abierto, o el *annotator es por-proyectar conexión preferida
y sugerir objetivo: aquellos son elecciones  hechos dónde  toman efecto, no sobras.

### Qué el *workspace carreras con: Integraciones y Servidor

Integraciones, Servidor y Aproximadamente sentar bajo ***Workspace** en el índice, aparte de las dos
secciones mantuvieron en este navegador; el *info la carta junto a aquel nombre dice una vez que  están
leídos-únicos, conjunto donde los inicios de servidor, y que un cambio toma un retomar (*Este
navegador* es dice que nada allí está salvado en el servidor). Las integraciones y El Servidor leídos
*`GET /settings` (*`useWorkspaceSettings`), el objeto *`visionset settings --json` y el
*MCP la herramienta publica también, y asomarlo tan campos: nada en cualquier sección es una entrada. Un
cargando leído dibuja filas de esqueleto y un fallados uno el estado de error, como cada otro lee
hace.

- ***MLflow Siguiendo** (Integraciones) dice *Habilitado* o *Fuera* en su fila, con un **Setup
  enlace* de guía a la guía de seguir en el fin de la fila; con seguir fuera, la fila dice
  que las carreras no son *logged y nombra *`VISIONSET_MLFLOW_ENABLED`. Habilitado, las filas siguen para
  el servidor de seguir como *`scheme://host:port` (o el esquema y "tienda local" cuándo el
  *URI nombra no anfitrión), el experimento, el modo de autentificación ("*Token, configurado"), y
  si un *CA el fardo y un certificado de cliente están configurados; si el cliente es
  instalado es siempre dibujado. Un *`problem` es un aviso por encima de las filas, *worded como las
  palabras de servidor él. Qué el estado puede llevar, y por qué nunca lleva un secreto, es
  [siguiendo.*md](tracking.md#reading-the-status).
- **Conexiones de modelo** (Integraciones) aguanta ninguna copia de la forma de conexión.  Cuenta
  las conexiones la página de Modelos  propio leer regresos, con cuántos no es poner arriba
  (*`setup_state`), y enlaces a *`/models`; las olas anfitrionas que *URL como *`modelsHref` y
  *navigates a través de *`onOpenModels`.
- **El servidor** lista cada *`VISIONSET_JOB_*` variable bajo #sello a escasa, con su valor
  aquí, su *default, el nombre de la variable, y un botón que copias el nombre. Cuándo el
  servidor rechaza un valor, los valores son *withheld y la negativa está asomada en cambio.

### Los detalles de un proyecto

Los proyectos no son en Encuadres. El nombre y la descripción de un proyecto están editados en un diálogo,
*Editar detalles…*, de la carta propia del proyecto y de la carta de su fila en la lista de proyecto
(*`ProjectDetailsDialog`).  Salva con *`PATCH /projects/{id}` (*`useUpdateProject`),
enviando sólo los campos que cambió — un *trimmed nombre, una descripción como escrito, un *emptied
uno siendo cómo él está aclarado. Salva está inutilizado hasta que algo cambiado y mientras el nombre
es espacio ; una negativa, como un nombre otros controles de proyecto, *renders tan prosa bajo los
campos y mantiene qué estuvo escrito. Eliminando un proyecto es la carta  es *Elimina…*.
*`/settings/projects/:id`, la alocución los encuadres de un proyecto tuvieron, redirige al proyecto.

El desbordamiento es Rebautizar y Eliminar estancia donde  son; ambas superficies utilizan la misma mutación
y el mismo texto de negativa.

## El 401 está manejado una vez

*`VisionSetDataProvider` Observa cada normalizado *`unauthorized` respuesta del
puerto, incluyendo una ventaja directa o *thumbnail petición, y llama el anfitrión
*`onUnauthorized` una vez por dato de/autorización activa-activación de alcance - en esta aplicación, aquello aclara el
*token. *Cache Las suscripciones quedan un *backstop más que el mecanismo único: el
cliente es un *prop, así que una visita puede suministrar su propio, y un *handler configurado en
la construcción es entonces sencillamente ausente para la aplicación entera.

Manejando él por pantalla falla en una manera concreta. Un *token revocado mientras un *annotator
tiene un trabajo productos abiertos un 401 de *whichever fuegos de petición luego - normalmente un
de fondo *refetch nadie está mirando en. Un por-control de pantalla dejaría aquella pantalla
que asoma un error y cada otra pantalla que asoma *stale dato que  nunca *refresh.

*Retries Sigue: un 401 no es transitorio, y *retrying uno es tres más peticiones con
un *credential ya sabidos para ser malos.

## Cargando, vacío, error

```tsx
<Async query={projects} empty={{ title: "No projects yet", action: <Button>New project</Button> }}>
  {(page) => <ProjectTable rows={page.items} />}
</Async>
```

Las tres ramas una pantalla dada prisa *skips es los *`Async` escribe. *Emptiness Es
**optar-en y pidió**: el *default el predicado es el *API  lista propia *envelope
(*`total === 0`) y nada más, porque un componente que adivinado sería incorrecto para
*`dataset_stats`, cuyo *zeroes es una respuesta real sobre un real *dataset.

## Encuestando

*`usePollingQuery` Para las operaciones que llegada en su horario propio - *ingest, y
cualquier cosa más lanzado con un 202. El predicado está nombrado para el **estado** resuelto
más que para "mantener yendo", porque los estados terminales están enumerados en el ámbito
y el corriendo unos no son; un predicado escrito al revés silenciosamente mantiene
encuestar un estatal alguien añade más tarde.

## Dónde el *API es

El envase reutilizable nunca lee *`import.meta.env` - una biblioteca que  sólo podría
ser construido una manera. La aplicación decide *`baseUrl` y lo entrega a *`createOssDataClient`
cuándo  construye el cliente el envase reutilizable utilizará.

- **Producción**: *`""`. *`visionset server` Sirve el *API en la raíz y el fardo en
  *`/app`, así que una petición relativa ya aterriza encima lo.
- **Desarrollo**: *`"/api"`, *proxied por *vite a *`http://127.0.0.1:8000` (*override con
  *`VISIONSET_API`).

El componer *stack añade un tercer caso que cambia nada aquí: *nginx encima :8080 respuestas
*`/api/` él y lo envía al *API, así que la petición de la aplicación nunca logra *vite
*proxy. La aplicación es sin cambios cualquier manera -  pide su origen propio para *`/api`, y
algo delante de él sabe donde el *API es. Cuál es el punto  del prefijo.

El *proxy más que *CORS en el servidor, y el prefijo más que *proxying el
*API  rutas propias. *CORS Pondría un *middleware delante de cada respuesta *en
producción también*, y el coger-todo *`Exception` *handler vidas en
*`ServerErrorMiddleware`, fuera del usuario *middleware *stack - así que un *CORS la capa
no corrida en un 500 en todo caso. El prefijo existe porque el *API posee la raíz: *`/projects`
es ambos un reales *endpoint y una ruta de cliente el BALNEARIO querrá.


## Selectors

Cada control unos paseos de prueba lleva un ***`data-testid`**, y aquello es la póliza
más que un hábito. Tres *suites depende encima él - el *annotator  76 escenarios,
*`ui-core`  pruebas de componente, y #59  ciclo de navegador - y las alternativas cada
fallar en su manera propia: un *CSS la clase es el sistema de diseño  es para cambiar, y una serie
visible es la copia  es.

Las reglas:

- **Nombrar la cosa, no el *widget.** *`save`, *`approve-${batch.name}`,
  *`object-row-0` - nunca *`primary-button-2`.
- ***Interpolate El identificador propio del ámbito** cuándo un control repite:
  *`class-${name}`, *`release-${tag}`, *`version-${n}`. Una prueba entonces lee la manera el
  producto hace.
- **Estatal continúa en *`data-*`, no en una clase.** *`data-active`, *`data-selected`,
  *`data-hidden`, *`data-collapsed`. #50 movió una aserción de un literal
  *`rgb(143, 211, 244)` para exactamente esta razón:  clavó el sistema de diseño más que
   el comportamiento, y  cogía *más fuerte* en el movimiento, porque un *`data-` el atributo
  puede ser afirmado en cada fila inmediatamente.
- **Funciones donde una función es la reclamación .** *`getByRole("dialog")`,
  *`toHaveAccessibleName`, *`aria-current` - si la aserción es aproximadamente accesibilidad,
  un *`data-testid`  sería probar la cosa incorrecta.

## El ciclo de navegador

*`pnpm --filter @visionset/app cycle` Carreras el producto entero contra un servidor real:
*`visionset server` sirviendo el fardo construido fuera de *`_static/`, el real *API, el real
*kernel, y no *mocks *anywhere. *Token → Proyecto → *schema → *ingest → aprobar →
anotar → la llegada → completa → promover → publicar → verificar → descarga → de exportación.

 Es una prueba , intencionadamente: cada paso necesita el la salida de último un, y partiéndolo
 significaría cualquier diez signo-*ins o compartido estatal que marcas la carga de orden-aguantando
e invisible. *`test.step` Da el informando un *multi-lima de prueba habría comprado.

** Encontró tres vacíos que cada otro *suite era *structurally ciego a**, porque
cada cual es aproximadamente una pantalla  efecto en otro:

1. Nada invalidó la lista de lote cuándo un *ingest **completado** - único cuándo
    lanzó, antes del lote existe - así que un usuario quién *ingested y entonces andado a la
   lista de lote no "vio Ningún lote todavía" sobre un lote que era allí mismo.
2. Nada empezado o completó un **trabajo**. *`BatchService.complete` Residuos mientras un
   trabajo es excepcional y *`JobService.complete` residuos mientras una ventaja es *unsettled,
   así que un lote anotó enteramente en el navegador nunca podría dejar *`in_annotation`.
3. Nada **promovió** un lote completado al tronco, así que una emisión podría sólo
   nunca ser publicado sobre un vacío *dataset.

Cada cual es ahora poseído por la pantalla el ámbito dice lo posee, y el ciclo afirma todo
tres.

Es también el sitio único una ruta  *callback el cableado está ejercitado en absoluto. El ciclo
utilizó para lograr el lote por andar atrás a través del proyecto después de un *ingest -
*`jobIdOf`  forma, el *helper #160 eliminado para la misma razón - tan desde entonces #181 él
clics la carrera resuelta  propio **Abierto** en cambio, en el Añadir diálogo de imágenes. Eliminando el *`onOpenBatch` *prop en
*`routes.tsx` hojas cada verde de prueba de la unidad y falla este paso.
