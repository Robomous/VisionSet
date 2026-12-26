# Navegación

Esta página define el navegador *sitemap y las reglas para emotivos entre pantallas. Cada *sub-la vista
proporciona una manera atrás a su padre de modo que enlaces y *reloads ventaja al mismo destino.
Ve [El navegador *client](../ui.md) y [Aplicación *architecture](../architecture/frontend/app.md) para
la implementación de encaminamiento.

## El *sitemap

Mapas de navegación 1:1 a objetos de ámbito. Esto es la estructura de objetivo ; dónde la implementación
difiere, la implementación es qué es mal. **Cualquier cambio que movimientos una pantalla, añade o saca una
sección o *nav entrada, o cambia un punto de entrada actualiza este bloque en la misma petición de atracción.**

```
/                                  → /projects (no Home page; the list is the front door)
/projects                          Projects list (rail destination)
/models                            Models — model connections as cards (workspace-scoped)
/settings                          → redirects to /settings/appearance, replacing the history entry
/settings/<section>                Settings (rail destination) — one page: what this browser keeps,
                                   then what the workspace runs with; each section is a path
                                   segment and a place on the page, named in the index column:
    appearance                       Appearance — the theme: System, Light or Dark (this browser)
    browser                          Layout and tips — Keep drawing tool between frames (the editor's
                                     continuous-annotation preference), Reset layout and Show
                                     dismissed tips again
    access                           Access — which credential this browser uses; Use a different
                                     token, and Sign out on a token (this browser)
                                     under Workspace, read-only:
    integrations                     Integrations — MLflow tracking status (GET /settings) and a
                                     link to Models, read-only
    server                           Server — the job executor's variables and defaults, read-only
    about                            About — the version the server reports (GET /health)
/settings/projects/:id             → redirects to /projects/:id/overview, replacing the history entry:
                                   a project's details are its menu's Edit details… now
/projects/:id                      → redirects to /projects/:id/overview
/projects/:id/<section>            Project — sections as path segments, drawn as a section
                                   toolbar across the pane at ≥lg and a tab strip below, in
                                   this order (segment → the label a person reads):
    overview                         Overview (console) — the project's batches are listed here
                                     and opened in a panel beside the table (?batch=:batchId,
                                     written with replace; closing removes it)
    images                           Assets — every image ingested, regardless of batch or
                                     dataset membership; read-only. Narrowed by source
                                     chips (component state) or to one batch (?batch=:batchId,
                                     written with replace; the chip's × removes it) — the
                                     Overview's batch panel links to it; an image opens in a
                                     viewer dialog (component state, no route of its own)
    schema                           Classes (contract)
                                       ├─ History: a panel INSIDE Classes, not a sibling; View shows a
                                       │  version read-only in the section's own table
                                       └─ frames in the way: a dialog opened from Classes; each row opens
                                          the holding batch's panel on the Overview, once per batch
    dataset                          Dataset — a section, not a buried route; a line of versions
                                       (component state, the working copy by default): the
                                       open version's facts over the docked releases, and the wall;
                                       a release's export is a section of its facts, and the
                                       project's recipes are chosen there, each written in a
                                       dialog over the page; the wall shows the open version's
                                       Images or its Analytics (component state, Images by
                                       default), and its metric, filters and selection are
                                       component state too
    (any section)?add=images         Add images — a three-step dialog over the section it was
                                     opened from (written with replace; closing removes it)
/jobs/:jobId                       Annotator (outside the shell: full viewport, no rail)

Redirects kept as promises (a bookmarked URL is one):
/projects/:id?tab=X             → /projects/:id/X, every other query parameter kept;
                                  `versions` → schema, an unknown X (`batches` among them)
                                  → overview
/projects/:id/batches           → /projects/:id/overview, replacing the history entry: it was
                                  a section until the batch list moved onto the Overview
/projects/:id/batches/:batchId  → /projects/:id/overview?batch=:batchId, replacing the history
                                  entry: it was a page of the batch's own (a gallery) until the
                                  batch moved into the Overview's panel
/projects/:id/ingest            → /projects/:id/overview?add=images, replacing the history
                                  entry: Add images was a page until it became a dialog
/inference                      → /models, the page's address before it was named for
                                  the noun it catalogues
```

El orden de sección es orden de obra : qué un proyecto *es* y lo que las necesidades que hacen (Visión general, donde sus
lotes están listados y abiertos), qué vino *en* (Ventajas — cada un), qué  * significa* (Clases),
qué vino *fuera* (*Dataset). Un proyecto tiene cuatro secciones.

**Los lotes No tienen ninguna sección y ninguna página de su propio.** Un lote está listado en la mesa de Lotes de
la Visión general y abierto de allí, en una #panel junto a la mesa (una capa bajo *`lg`). El lote
abierto es la Visión general   *`?batch=` parámetro de consulta, así que un *reload o un *pasted el enlace abre la misma
#panel;  está escrito con *`replace`, porque andando a través de los lotes uno tras otro está
mirando, no yendo, y cerrando la #panel lo saca. La mesa es *paged diez a una página de su
banda, así que un lote nombrado por el *URL, o dado un paso a de su #panel, trae su página propia a vista. Todo aquello nombra un lote — Añade imágenes'
*Abrir el lote*, el *annotator' manera atrás, el apellido de una corrección, un *pre-el enlace de diálogo de #sello —
lo abre allí (*`PARENT.batch`). Las alocuciones viejas redirigen a la Visión general, reemplazando la
entrada de historia: *`/projects/:id/batches`, el cual era una sección , y
*`/projects/:id/batches/:batchId`, el cual era una página .

**Las imágenes de un lote son la sección de Ventajas angostó, no una página del lote.** Los enlaces de #panel de
la Visión general, de la cuenta en su hacienda de Imágenes, a *`/projects/:id/images?batch=:batchId` (*`PARENT.batchAssets`, una navegación:  es
otra sección ). El parámetro comparte su nombre con la #panel es y está leído sólo en sus Ventajas
de — sección propias ignora la Visión general  *`?batch=`, y dejando una sección lo cae. La sección
lee el listado del lote sólo una vez los lotes del proyecto loaguantan (un *id no aguantan es
*lote Desconocido*, y nada de otro proyecto es *fetched), nombra el lote en un chip desmontable, y el chip es × saca el
parámetro con *`replace`, porque levantamiento un filtro está mirando, no yendo.

**La #sello de una sección no es su segmento.** Los segmentos se quedan los sustantivos del producto —
*`/projects/:id/schema` es lo que enlaces, el CLI y el *API lo llama — mientras las #sello son las
palabras  una persona lee: Clases para *`schema`, Ventajas para *`images`. Un *bookmarked *URL es una promesa, así que un *relabel nunca
rebautiza un segmento; *`images` es el el segmento añadió, y  es nuevo más que rebautizó. Dónde
esta página dice *Lotes* o **Schema* como concepto de ámbito  significa el lote o el *schema, no una
sección.

**Sitio de definición de ruta solo**: *`frontend/app/src/routes.tsx`. Ninguna ruta está definida
en otro lugar, cada destino está declarado en su *`PARENT` mapa, y *`ui-core` importaciones ningún *router —
tan *`resolveProjectTab` sólo puede decir lo que un *stale *`?tab=` el valor resuelve a, nunca cambiar el
*URL. Un segmento de sección desconocido es un 404 , porque nada nunca enlazado a un; un desconocido
*`?tab=` el valor redirige a *`overview`, porque los enlaces viejos existen.

## Títulos de página

Cada página pone el título del tabulador de navegador: sus partes unieron por *` · `, la mayoría de concretos primero
porque los tabuladores cortados el fin, y *`VisionSet` último. Un título nombra la página antes de sus récords está
leída y añade sus nombres una vez  son.

| Título | de ruta |
| --- | --- |
| *`/projects`, *`/models` | *`Projects · VisionSet`, *`Models · VisionSet` |
| *`/settings/<section>` | *`<section label> · Settings · VisionSet` |
| *`/projects/:id/<section>` | *`<section label> · <project> · VisionSet` |
| *`?add=images` sobre una sección | *`Add images · <project> · VisionSet` |
| *`/jobs/:jobId` | *`Annotate · <batch> · <project> · VisionSet` |
| una alocución desconocida | *`Page not found · VisionSet` |

Un redirigir toma el título de donde  aterriza. Los títulos son el anfitrión  es, puesto en
*`frontend/app/src/shell/PageTitle.tsx` de las consultas las pantallas ya acción; *`ui-core`
pone ninguno.

## Puntos de entrada

- **Anotar introduce por trabajo.** Un proyecto  *`Annotate` el control abre el escogido *`in_annotation`
  el un trabajo del lote directamente (*`/jobs/:jobId`) cuándo  ha exactamente uno, y la #panel del lote
  *otherwise — la #panel lista los trabajos, cada cual con su propio *Abierto*, así que  es donde un trabajo está
  escogido cuándo  hay muchos, y la puerta propia del trabajo es la puerta única. La
  barra superior de la #panel lleva el *`approved → in_annotation` transición, y un *Anotar* sólo para un lote
  con exactamente un trabajo. Abriendo un trabajo sólo *navigates: el editor él toma un *`pending` trabajo a
  *`in_progress` cuándo  lo abre.
- **Por-obra de marco pasa en el *annotator, no junto al lote.** La #panel declara los hechos de
  un lote y sus trabajos; no dibuja ningún marco. Mirando en los marcos de un trabajo, moviéndoles a través de los
  estados y eligiendo entre ellos es el editor  es (la #panel de su muelle de marco de marcos, y su trabajo revisa —
  un diálogo, no una ruta, donde los marcos indecisos están resueltos y el trabajo acabado), así que un lote-la
  verja ancha nunca sienta debajo un por-control de trabajo con dos alcances para los mismos marcos.
- **Un lote de corrección está logrado del lote que las necesidades que corrigen**, nunca de una "forma
  de" lote nueva: la barra superior de la #panel lo ofrece (*Correcto*) en un *`completed` lote, capacidad-*gated, y la
  corrección nueva entonces abre en la #panel. El *annotator está leído-enlaces de *aviso único* a él
  más que duplicarlo — unos segundos lotes de sitio están hechos es un segundo sitio las reglas pueden
  ir a la deriva.
- ***Dataset Es primero-clase.**  Es el producto   objeto central y es *reachable en ≤1 clic
  de cualquier sección de proyecto. Nunca es *gated detrás, o *discoverable sólo a través de, *onboarding.
- **La lista de controlde4 pasos es *onboarding, no navegación.** Él puertas nada y nunca es la
  ruta única a una pantalla, y se se retira dos veces encima: cuándo el viaje está acabado, y
  cuándo alguien lo rechaza. El despido es por proyecto y persistió.

## Qué es una sección, y qué es un inciso

- **Las recetas viven en la exportación de una emisión**, no una sección de su propio y no dejado de lado junto a las
  versiones: una receta es un recurso de proyecto nombrado  sin estatal aquello existe para una exportación, así que
   está escogido, escrito, editado y eliminado dónde  está utilizado — la sección de Exportación   la receta selecciona,
  con un "+" junto a su #sello que escribe un nuevo un. Cada cual abre en un diálogo sobre la página, nunca
  en una ruta.
- **Editando una clase pasa en una #panel en el derecho de la sección de Clases, no en una ruta o un *sub-vista.**
  La sección es una mesa  de clases; una fila abre su clase en la #panel de clase, y cerrando
   regresa a la misma mesa, foco en aquella fila. Qué clase es abierta
  es estado de componente y no el *URL - nadie enlaza a "la clase abierta", la misma prueba que mantiene
  la versión que es leído fuera de la alocución. Las filas de una versión publicada abren también, para leer la clase
  en lleno; nunca abren para editar.
- **Vidas de historia de la versión dentro de la sección de Clases**, no junto a él, como la #panel abierta de
  la banda de la sección (el **botón** de icono de la Historia, junto a **Nuevo**): cada versión en un *graph de caminos, cada abriendo en una
  prensa, con **Restaurar** en su línea. Una versión abre en la mesa propia de la sección, leído-único y
  marcado en contra el antes de que lo, bajo una jefa que ventajas atrás al borrador, pasos a las versiones
  más viejas y más nuevas (*`[` y *`]`), y restaura él - y qué versión está asomada es estado
  de componente, no el *URL. Qué salvando el borrador publicaría no es un sitio tampoco:  asciende en la
  sección es comete barra una vez el borrador aguanta algo. *`?tab=versions` Sobrevive como redirigir
  y no parece en la navegación.
- **Los marcos que bloquean un estrechamiento es un diálogo  sobre Clases, no una pantalla** — una vista *de*
  el borrador el editor está asomando, logrado del cometer los marcos de *la barra en la placa* de manera, de un Salvar
  los residuos de preestreno, y de un traslado de clase  rechaza. Unos enlaces de fila a **cada** lote
  que aguanta su marco más que uno, porque una anotación lleva un *`asset_id` y ningún lote.
   Asoma una ventana de los marcos y declara el total como texto más que un "ver todo": el
  destino tal control necesitaría es una vista angostó a exactamente aquellos marcos, y la
  sección de Ventajas, el cual lista cada imagen del proyecto y angosta sólo por fuente, tiene no
  tal filtro.

## Dos salpicaderos, y qué les separa

**No montado por el *standalone aplicación.** La ruta de Casa estuvo sacada: *`/` redirige a la lista de proyecto, y el raíl lleva ninguna entrada de Casa. *`HomeScreen` Y *`GET /home` todavía existir (un reutilizable *`ui-core` pantalla y su *API leído), y lo que sigue les describe para un anfitrión aquello lo monta.

**La casa es el *workspace  salpicadero; la visión general es el proyecto  es.** Ellos  no *overlap, porque
 contestan cuestiones diferentes: la casa pide *qué está esperando encima me, *anywhere*, el cual ningún proyecto
solo puede contestar, y la visión general pide *qué  este control de proyecto*. Tan En casa lleva nada
proyecta-*scoped — ninguna distribución de clase, ninguna muestra, ningún *schema estado — y cada fila encima  es un
enlace profundo  a la pantalla que posee la cosa. Casa  *resume el objetivo está **derivado, nunca
persistió**. Las filas de servidor la obra elegible que utiliza *`annotation_job_asset.touched_at` y caídas
atrás para progresar para lotes sin un tacto grabado.

**La visión general nunca duplica la función llena de una sección.** Un número encima él aquello tiene una sección para
contestar  es una *puerta * a aquella sección: la carta entera es un botón real , teclado-*reachable y
anunciado como una acción (Ventajas, Clases y En *dataset); *Hecho* es una cifra sencilla, porque
los lotes que respuesta  es la #panel  directamente abajo. Las cuatro cifras son cuatro cartas iguales ,
cada cual con un metro donde el número es una acción  de algo y como máximo una acción - un puntero,
etiquetado de qué los lotes declaran (*borrador de Reseña*, *Reseña y añadir a *dataset*, *Publicar una
emisión*), aquello abre el sitio donde las vidas de acción. *Hecho* cuenta las imágenes una persona ha
decidido, leído de los lotes' progreso - las imágenes de cada lote aquello ha sido cortado a
trabajos, menos aquellos quietos *unannotated y aquellos aguantando sólo un *unjudged borrador de modelo - y su
línea de contexto dice cuántos queda, así que el dos siempre añade arriba; no utiliza la estadística
de proyecto' *`annotated_pct`, el cual cuenta el modelo recluta nadie ha revisado. El activo *schema
la versión no es un chip por encima de la página;  es la sección de Clases  es para decir. Una sección con nada
todavía dice tan en palabras más que asomar un cero.  Hay ninguna #panel de emisiones: el *En *dataset*
la carta dice lo que #ninguno controles de emisión todavía y puntos en el *Dataset  emisiones. La *carta* de Clases,
último del cuatro, cuenta las clases, asoma su distribución como donut en su cercar carta, y
abre la sección de Clases, donde las vidas de leyenda llenas. La fila de un lote abre su #panel - sus trabajos, quién les aguanta y qué lejos cada cual
ha venido - excepto un borrador es, el cual abre su aprobación: aprobando es el cosa un borrador está
abierto para, y una vez aprobó la #panel abre en el paso próximo del lote. Sus punteros ("Reseña y
aprobar", "Reseña e inicio", "Reseña y añadir a *dataset", "Anotar") vive en la carta de la fila -
detrás de su *`⋯` y un derecho-clic en la fila, una lista; nada parece encima cercar - y está etiquetado del lote  *`allowed_actions`;  abren la #panel del
lote (un borrador es, su aprobación; *Anota* en un lote de un trabajo, aquel trabajo), donde la
acción él vive con su *gating y negativas. Explorando las imágenes es la sección de Ventajas   trabajo, no la Visión general es.

**Las leyes de Visión general encima nada excepto lotes, y por qué.** Un lote No tiene ninguna sección y ninguna página
de su propio - la Visión general es donde los lotes están listados - tan lo que un lote puede ser pedido para hacer está
hecho aquí, en la barra superior de su #panel, y en ninguna parte más. El proyecto-Coche **ancho-diálogo** de #sello corre un
modelo sobre los lotes que declara *`pre_label`:  abre de una línea entre la banda de Lotes
y la mesa mientras las imágenes son esperando a #sello, o del icono tranquilo de la banda una vez que la línea
está puesta fuera. Un lote que declara  ofrece el mismo diálogo encima él sólo de su carta de fila
y la barra superior de su #panel. La #panel - una capa sobre la página  *scrim, puesto fuera por una prensa exterior lo
y *resized de su borde izquierdo, sin *footer - controles cada otra acción al final de su barra
superior, cada cual un botón de fantasma, los iconos nombraron por su *tooltips y *Anotar* y *Corregir* por sus
palabras propias: *elimina* y, en un lote completado, *Corrige* primero, entonces, pasado un *hairline, **uno
envía control por estatal** - aprobar, el inicio que anota, anota, *completo* (de quién
confirmación aguanta el *añadir al *dataset* cambio) y *añadir a *dataset*. Cada cual está ofrecido del
 lote  *`allowed_actions` - un *withheld una estancias, inutilizados con su razón - cada cual con su
propio *gating y negativas, y su resultado o la negativa dicha en una tostada que nombres el lote. La interfaz dice *añade a *dataset* para qué el *kernel, *API, CLI y *MCP llamada
*`promote`: la misma operación, nombrado para qué una persona ve  hace. Nada más en la Visión general muta: los números, el raíl de clase y las
imágenes son punteros. **Añade imágenes** y **Anotar** acabar la banda de lotes, después de sus herramientas y un *hairline: Añade imágenes, un *`ghost` botón de icono,
abre el diálogo cuyo resultado es un lote nuevo  (ve *Dentro de un proyecto*); Anota, la página está llenada control , está dibujado
sólo mientras un lote es abierto para anotación. Mientras la banda no puede ser dibujada - las cuentas o los
lotes todavía cargando, o fallados - Añadir las imágenes es la barra de proyecto   la primera entrada del desbordamiento
en cambio, así que la Visión general nunca pierde su manera a él.

## Maneras fuera

- **Un *sub-la vista dentro de un proyecto lleva una manera fuera, y una sección lleva ninguno.** Con las secciones del
  proyecto en un *toolbar, los proyectos abiertos en tabuladores y el *workspace
  destinos en el raíl, una cadena de antepasado dentro de un proyecto dice nada ellos  no. Así que una página que sienta *bajo*
  una sección llevaría uno controla atrás al nivel encima él (*`patterns/BackLink.tsx`:
  *`← <project name>`), y una sección — las cuatro secciones de un proyecto — lleva nada: el
  *toolbar es su manera alrededor y los proyectos de *el raíl* su manera arriba.  hay no tal página hoy:
  Añade imágenes, el último un, es un diálogo sobre la sección  estuvo abierto de, y cerrando  es
  su manera  fuera. El editor de anotación mantiene su flecha propia para la misma razón —
   es una herramienta  que toma la pantalla entera, y su flecha significa *arriba* al lote.
- **Estructural, nunca *`navigate(-1)`.** La historia no es un padre:  significa el marco
  anterior cuándo  anduviste a través de un trabajo, nada en absoluto en un tabulador fresco, y una ventaja a la vez después de andar
  adelante a través de un trabajo. Cada destino tiene que ser el mismo aun así la página era logró
  — *clicked a través de, *pasted, *reloaded, o anduvo adelante de un *sibling. Los destinos
  viven en uno *`PARENT` mesa en *`app/src/routes.tsx`, porque un destino es un hecho  sobre
  la mesa de ruta y *`ui-core` intencionadamente tiene no *router.
- **La sección de un proyecto es un nivel.** Las secciones son segmentos de ruta
  (*`/projects/:id/schema`) porque alguien enlaza a un y regresos a él — que marcas él
  a algún lugar  eras, así que es a algún lugar tú puede ser enviado atrás a. El *annotator  la manera arriba es
  la #panel del lote en la Visión general, porque aquello es donde los lotes del proyecto están listados y
  el trabajo estuvo abierto de. Eliminando un lote de su #panel cierra la #panel y estancias allí.
- **El *affordance nombres su destino.** "Atrás" sólo es una promesa aproximadamente historia;
  "Visión general", o el nombre propio de un proyecto, es una promesa aproximadamente estructura — el el control
  puede mantener. Un nombre aquello no ha cargado todavía cae atrás al sustantivo (*`parentLabel`) más que
   a nada, así que el control no cambia ancho bajo un cursor que ya está
  apuntando en él; los paseos de #sello llenos en *`title` donde el ancho lo corta corto.
- ***Placement Sigue el *pane.** En una página acolchada el control es la primera cosa  por encima del
Encabezamiento de página — un fantasma *`xs` botón, estiró dejado por el *gutter así que su #sello alinea con el
  *`<h1>` debajo lo. En el lleno-*bleed editor de anotación  es el primer control  en la
  barra, un fantasma atrás-la flecha que encabeza la columna del raíl de herramienta, porque la barra  *breadcrumb
  junto a él ya nombra el lote  regresa a.
- **Una pantalla toma navegación como un opcional *callback, nunca una ruta.** *`ui-core` No puede
  importar un *router, así que un anfitrión aquello ha en ninguna parte para enviar cualquiera *renders ningún control más que
   un muerto un. Las olas anfitrionas cada *URL; la pantalla suministra cada #sello.

## Dentro de un proyecto

- **Las secciones son un *toolbar a través del *pane.** En *`lg` y encima, cada ruta bajo
  *`/projects/:id/` — las cuatro secciones (Visión general, Ventajas, Clases, *Dataset), y el Añadir diálogo
  de imágenes sobre *whichever es abierto — *renders bajo un 48*px barra de proyecto que abarca el *pane del borde del
  raíl, directamente bajo los tabuladoresdeproyecto abierto (*`patterns/ProjectNav.tsx`  *`bar`
  diseño, puso fuera por *`ProjectShell`, compuesto por *`screens/ProjectFrame.tsx`).  Reemplazó un
  180*px columna: el *toolbar cota de costes las páginas tienen que de sobra en vez de ancho la #panel
  y la necesidad de mesas. Él *renders en ninguna parte más: no en la lista de proyecto, Modelos, o
  el *annotator — el página de un proyecto que estands fuera de su marco, porque un
  editor necesita la pantalla entera. Un diálogo sobre una sección — Añade las imágenes entre ellos — deja que
  la sección encendió debajo. Bajo el *toolbar una sección lee
  en el acolchado, *capped columna cada página exceptúa —  **Imágenes**, el cual pone su verja y la
  imagen seleccionada a través del entero *pane (*`ProjectShell`  *`bleed`) y cabe la ventana, tan sólo
  sus rollos de verja.
- **La barra es la sección   encabezamiento.** Las secciones No dibujan ningún encabezamiento de su propio: el tabulador abierto
  nombra la página (cada sección mantiene un *`sr-only` *`h1`), y la barra lleva, dejado a derecho,
  un tabulador por sección — un enlace real con *`aria-current="page"`, la cuenta de la sección junto a
  su nombre — entonces uno tacha sobre la sección abierta después de un *hairline *divider, entonces las acciones de la
  sección y el desbordamiento. La línea dice lo que las cuentas  no: la descripción del
   proyecto encima Visión general (o qué lejos etiquetando ha venido, sin un), la versión en vigor
  en Clases, la emisión más tardía en *Dataset; las imágenes tiene ninguno, porque su banda propia describe
  sus fuentes. Las cuentas llegan juntas, una vez cada uno ha contestado, y un tabulador mantiene su
  ancho cuándo  abre (su medio-#sello de peso está reservada debajo), así que cambiando la sección
  mueve nada en la barra.
- **Una sección el proyecto no puede abrir todavía es *withheld, no escondido.** Un proyecto sin imágenes tiene
  nada un *dataset podría aguantar, así que su ***Dataset** el tabulador está dibujado *muted y discapacitado, su razón en
  su *tooltip (*Añade imágenes primero — el *dataset está construido de ellos*), *focusable así que el teclado
  logra la razón, y pulsando  va en ninguna parte. Su dirección — escribió, *pasted, *bookmarked —
Resuelve a la Visión general y está reemplazado allí, como cualquier sección la pantalla no ofrece
  (*`withheldSections` en *`patterns/projectSections.ts`, leído por *`ProjectFrame` para la barra y por
  *`ProjectScreen` para la alocución). Visión general, las ventajas y Las Clases se quedan abiertas: las clases pueden ser definidas
  antes de cualquier imagen. Mientras la cuenta del proyecto todavía está cargando nada es *withheld, así que un proyecto
  lleno nunca *flickers un tabulador discapacitado; las primeras imágenes abren el *Dataset en sitio.
- **La barra ofrece lo que la sección abierta es aproximadamente, y sólo aquello.** Visión general: nada — su
  **Añadir imágenes** (un *`ghost` botón de icono) y **Anotar** (llenado, sólo mientras un lote es abierto para anotación)
  acaba la banda de lotes, junto a los lotes  obran encima, y una Visión general sin las imágenes todavía
  hace su invitación es Añadir imágenes el llenados uno; mientras tampoco está dibujado (la página es lee
  pendiente o fallado), Añadir las imágenes es el desbordamiento   primera entrada. Ventajas: nada — su **Añadir imágenes**, un *`ghost` botón
  de icono, acaba la banda de la sección después de sus herramientas, y la invitación de una sección vacía lo lleva; mientras
  tampoco está dibujado (la primera página pendiente o fallado),  es el desbordamiento   primera entrada. Clases: ninguno en la barra — **Nueva**
  sienta en la banda de la sección junto al botón de icono de la Historia mientras el borrador tiene clases (la
  mesa vacía mantiene su clase **Nueva propia**; una versión pasada, el cual nadie añade a, ofrece ninguno),
  dando un paso atrás a *`outline` mientras el cometer la barra es **Salva la versión** es arriba. *Dataset: **Publica emisión**. En Clases y *Dataset, Añadir
  las imágenes es el desbordamiento   primera entrada, así que  es un clic  de cada sección sin
  llenar las secciones no es aproximadamente; el desbordamiento también los controles Rebautizan y Eliminar proyecto.
  Las acciones propias de una sección pertenecen para declarar los controles de sección (el diálogo de clase, el publicar
  diálogo), así que la sección *renders les y ellos portal a la barra
  (*`patterns/SectionActions.tsx`). Las #sello son el *fewest palabras que todavía decir qué pasa,
  cada cual después de un icono. Uno control llenado por ver controles quietos: el Añadir diálogo de imágenes  *footer
  tiene su propio, sobre un *scrim, así que la barra es es fuera de lograr mientras  es abierto. El *Dataset
  los sorteos *Publican emisión* para la copia laborable y nada para una emisión, cuya exportación es una
  sección  de sus hechos en la columna.
- **El *Dataset  las vistas son estado de componente .** Qué versión es abierta está escogido en el
La sección queda columna, y una receta es un diálogo ; ninguno es un segmento de ruta  o un
  parámetro de consulta, en la regla bajo aquel no todo seleccionable es un sitio.
- ***Analytics Es una vista de la versión abierta, no una sección o una ruta.** Un cambio al final
  de la banda de la #muro (*Imágenes*, **Analytics*) gira la #muro a la versión midió: uno
  métrico  barras, una verja del cuadro para donde las #sello sientan, o el mapa del *dataset  *embeddings, junto a una galería de las ocurrencias detrás les (*`dataset/analytics/`), para la
  copia laborable y para cualquier emisión. Qué vista está asomada es el anfitrión  *dataset *`tab`
  (*`analytics`), aguantado tan estado de componente; el métrico, los filtros, la barra seleccionada y la
  ocurrencia elegida son la vista  propio (*`useAnalyticsViewState`, el *seam un anfitrión podría más tarde
  movimiento a su *URL). Ninguno de él es en la alocución hoy. Una versión sin ventajas es *withheld,
  no escondido: el cambio  *Analytics está inutilizado con su razón junto a él (*Nada para medir
  todavía — añadir un lote al *dataset primero*, o *Esta emisión aguanta ninguna ventaja para medir*), y
  mientras la cuenta de la copia laborable está cargando nada es *withheld. Un proyecto sin las imágenes nunca
  lo logra, porque su *Dataset el tabulador es *withheld primero.
- **Una comparación es un modo  de aquella vista, no un sitio.** *Compara*, en el *Analytics banda, pone dos
  [*sides](../analytics.md#comparing-in-the-browser) donde la respuesta propia de la versión abierta era, y
  *la parón que compara* trae que respuesta atrás. Los lados son la vista   estado propio: abriendo otra
  versión acaba la comparación, y la alocución no cambia.
- **Una vista salvada no es un sitio tampoco.** *Salvó vistas*, en el *Analytics banda, abre el
  proyecto es [*curation *views](../curation.md#in-the-browser) en una capa sobre la página; cuál es
  abierto es el estado propio de la capa. *Abierto en *Analytics* abre la versión la vista estuvo salvada para y
  entrega la vista su empezando estatal una vez, así que volviendo a aquella versión más tarde empieza de nuevo. La
  alocución no cambia.
- **Una corrección creada abre donde cada lote hace.** *Selección correcta*, en el *Analytics
  galería, es un diálogo sobre la página; *lote Abierto* en qué  creó hojas para la #panel de lote de
  la Visión general (*`?batch=`).
- **La identidad del proyecto es el tabuladordeproyecto abierto, no una línea por encima del contenido.** El tabulador
  a través del superior ya nombra el proyecto, así que ninguna línea de ceja lleva el nombre o un
Chipdeversión activa sobre el contenido. El *schema espectáculos de versión donde  está utilizado — en la* carta de Anotaciones de *la
  Visión general (*`schema v4`), en la sección de Clases y su línea de barra, y
  en el *annotator  carta de información del marco. Los espectáculos de descripción encima Visión general sólo, como su línea de barra.
- **Abajo *`lg` el mismo componente acaece la #tira de tabulador .** La lista de tabulador sienta en el dejado
  con las acciones de la sección y el desbordamiento en su derecho, el contenido en la #panel
  debajo; el cambio es un *`matchMedia` respuesta, así que una navegación es en
  el *DOM a la vez y nada está leído dos veces. Elementos mismos, dato mismo, dos diseños.
- **La superficie de la barra es *`background` con un *hairline**, no el *chrome  *`sidebar-*`
  *tokens:  pertenece a un proyecto y lee tan parte de la página, donde el raíl, los tabuladores
  y la barra de estado pertenecen al *workspace.

## El marco de banco de trabajo

- **Cada página pero el *annotator sienta en uno enmarca**: el raíl en el izquierdo, los tabuladoresdeproyecto
  abierto a través de la copa, la barra de estado a lo largo del fondo (*`app/src/shell/AppShell.tsx`). Los
  rollos de documento; el raíl y los tabuladores #se aferran el superior y la barra de estado hasta abajo
  . El *annotator estands fuera de la concha: el entero *viewport, sin raíl principal,
  ningún tabulador y ninguna barra de estado, porque su zum apto está medido de su *pane.  Queda por
  su control posterior propio (ve *Maneras fuera*), no por el raíl, y ⌘*B  nada allí.
- **Visitando un proyecto abre su tabulador, y las estancias de tabulador hasta que  está cerrado.** Los proyectos están
  aguantados la manera  unas limas de controles del editor: dos proyectos son un clic  aparte, no un viaje a través de
  la lista. Un tabulador es un enlace real  a la última alocución  eras en dentro de aquel proyecto, así que
  regresando tierras donde  dejaste. Cerrando el tabulador abierto va al tabulador que deslizamientos a su
  sitio, o a la lista de proyecto cuándo  era el último. El *`+` al final de la #tira abre
  cualesquiera proyectan no ya abiertos. La lista persiste por navegador (*`localStorage`, *capped en
  ocho, más viejo caído primero); un tabulador cuyo proyecto el servidor contesta 404 para se
  cierra (*`app/src/shell/openProjects.ts`, *`ProjectTabs.tsx`).
- **Tabuladores que  pliegue cabido no; el abierto uno nunca hace.** Un tabulador mantiene su ancho natural,
  *sized al nombre hasta 208*px, así que ningún nombre está cortado para hacer sala para otro. Los tabuladores que
  aptos está dibujado en orden y el pliegue de resto detrás de un **N más* control antes del *`+`, cuya
  carta abre un proyecto plegado o cierra uno en sitio (su ×, o Eliminar en la fila). El
  tabulador abierto es siempre dibujado: pasado el borde  toma las últimas #hueco en su orden propio, y qué
   desplaza pliegues. El punto de pliegue está medido de los nombres como dibujados, así que  mueve con
  la ventana y con un nombre que llega tarde (*`foldTabs`).
- **Los tabuladores no son un segundo *sitemap.**  Son un atajo para proyectar  rutas que ya
  existir, y llevar ningún destino de su propio; la lista de proyecto en el raíl se queda el
  coloca aquello contesta "lo que los proyectos existen".
- **Los estados de barra del estado, y cambia nada.** Dos mitades. En el izquierdo, los
  hechos propios de la página, escritos allí por la pantalla (*`ui-core`  *`PageStatus`): qué la lista encima la pantalla
  añade hasta - *13 ventajas *· 11 para anotar*, *3 listo *· 1 no poner arriba* - cuál la página entonces hace
No repetir. Cuántas filas los controles de lista, y de cuántos mientras un filtro lo angosta, es el
  *paged mesa  *footer es (*`DESIGN.md`, **Paging una mesa*), no la barra es. En el derecho, el *workspace es: cualquier
  descarga de peso en vuelo con su progreso, cuántas conexiones de modelo están a punto, y
  qué *credential esta página está utilizando - leído del servidor a través de las mismas consultas y
  predicados los usos de página de los Modelos. Sus enlaces de resumen de los modelos a Modelos; en Modelos él y las
  descargas dan un paso aparte, porque la verja asoma cada estatal y corrido.  Dibuja ninguna luz
  de salud: uno falló leído no es prueba el servidor es abajo.

## El raíl

- **El raíl es para destinosdenivel superior sólo.** Por-navegación de regreso de la pantalla nunca se lo
   mantiene a base de — aquello es qué lo deja nombre donde  va. Un destino de raíl No tiene ninguna manera fuera de
  su propio, para la razón una sección tiene ninguno: el raíl *es* , y una segunda respuesta a
  "dónde soy I" dentro del *pane lo contradiría.
- **Qué gana una entrada de raíl**: un *workspace-destino de nivel aquello ha en ninguna parte más para vivir —
  un objeto cada usos de proyecto, o la página que controles el *workspace es y los encuadres de
  este navegador. Conexiones de modelo No llevan ningún proyecto *id, así que un tabulador de proyecto declararía un alcance el
  objeto no tiene. Los encuadres lista un proyecto sólo una vez  es abierto como tabulador, y sólo para
  editar su nombre y descripción o eliminarlo, el cual el desbordamiento propio del proyecto también ofertas.
  Un destino que pertenece a un proyecto no capacita, aun así a menudo  está visitado:
  las secciones de un proyecto son los tabuladores de su barra. Las entradas actuales: la marca, Proyectos, Modelos,
  el derrumbamiento *toggle en la fila de la marca, y Encuadres en el inferiores — nada más. El tema dejó el raíl para Encuadres
  (#1285), y tan hizo el *credential (Acceso > de Encuadres): una preferencia o una cuenta-gustar
  el control nunca necesita una #hueco de raíl de su propio. La entrada de Modelos está nombrada para el
  sustantivo  lista — los modelos un *workspace puede correr — más que para uno utiliza de ellos, y su
  ruta es *`/models`; *`/inference`, la alocución  hubo antes, redirige allí.
- **Los encuadres es una entrada , una página, con sus secciones en el *URL.** Los enlaces de raíl a
  *`/settings`, el cual redirige a la primera sección con *`replace`, como *bare proyecto *URL
  hace; la entrada es corriente  (*`aria-current="page"`) en *`/settings` y cada ruta debajo lo.
  Cada sección es encima el página; su segmento es un sitio  encima lo. Abriendo una alocución pone
  la página en aquella sección; como los rollos de persona, el índice marca la sección que es leído
  (*`aria-current="location"`) y la alocución sigue con *`replace`, así que  puede ser compartido
  y Atrás deja Encuadres más que andar el rollo; una prensa en los rollos de índice
  allí. Una sección une la página sólo cuándo  tiene contenido; un segmento desconocido es un 404 .
  Las secciones son Aspecto , Diseño y puntas y Acceso bajo *Este navegador*, entonces Integraciones,
  Servidor y Aproximadamente bajo **Workspace*, así que un *workspace el hecho nunca es leído como preferencia
Este navegador mantiene. Los proyectos no son en Encuadres: *`/settings/projects/:id` redirige al
   proyecto, cuya carta edita sus detalles.
- **Los derrumbamientos de raíl y expande**: 56*px colapsado (*`--spacing-rail`, el *default), 240*px
  expandido (*`--spacing-rail-expanded`), *toggled con ⌘*B / *Ctrl+*B o de la fila superior del raíl,
  y recordado por navegador (*`app/src/shell/railState.ts`). Colapsado, la marca es el
  expandir botón —  gira al icono de #panel bajo el puntero o foco; expandido, el
  botón de derrumbamiento — el mismo 32*px la plaza — sienta en el fin derecho de la fila del logotipo, acabando
  donde el fin de filas. Colapsado no **hay ninguna #sello *anywhere**: cada entrada es un icono  cuya
  #sello es su nombre accesible  y su *tooltip (el *toggle  *tooltip también asoma ⌘*B). Expandido,
  el logotipo lleno y el espectáculo de #sello, y el *tooltips va. Cada icono sienta en el mismo 40*px
  la #hueco centrada en *x = 28 en ambos estados, la marca del logotipo en aquel eje, así que expandiendo sólo añade
  #sello.
- **El raíl mantiene a las líneas del marco.** Las filas son 36*px en un 40*px tono dentro de un 8*px *inset
  en ambos lados (el borde del raíl está dibujado fuera de su ancho), con pegar las áreas crecidas al
  tono. La primera fila está centrada en *y = 60 — la #tira de tabulador  36*px mitad de plus del 48*px
  encabezamiento cada página abre con — así que el destino actual sienta en la línea de título de su página.
  Los encuadres acaba 6*px por encima de un 28*px pie que lleva
  la barra de estado  *hairline a través del raíl, como la fila de la marca lleva la #tira de tabulador es: nada
  sienta a través de cualquier línea.
- **Actual, interior y cercó nunca mira igualmente.** Corriente (*`aria-current="page"`): el
  *`sidebar-accent` superficie, un *inset red, el peso de medio y tinta llena — la red y el
  peso lo dicen aparte sin color. Interior: Proyectos, mientras uno de sus proyectos es abierto,
  mantiene peso y tinta llenos y cae la superficie, porque el "aquí" es la sección encendida en
  los tabuladores de la barra de proyecto. Cercado: la superficie en 60%, ninguna red, ningún peso.
- **El tema está escogido en Encuadres, y las pantallas sólo losiguen.** Sistema > de
  ofertas de Aspecto de encuadres, Luz y Oscuro como tres azulejos radiofónicos, cada dibujando un preestreno pequeño de su
  tema. El sistema sigue *`prefers-color-scheme`, luz cuándo el sistema dice nada, y mantiene
  seguir lo vivo. La elección está mantenida por navegador a través de *`ui-core`  *`data/prefs.ts`, nunca
En el servidor. *`index.html` Conjuntos *`.dark` en *`<html>` antes de la primera pintura y *`main.tsx`
  toma encima de él (*`startTheme` en *`ui-core`  *`lib/theme.ts`), así que una página nunca pinturas en
  el tema incorrecto primero. Una pantalla lee el tema sólo de *`.dark` (*`useTheme`) y nunca
  lo pone: *`SettingsScreen` toma la elección actual de su anfitrión (*`theme`) y entrega un nuevo
  uno atrás (*`onThemeChange`), así que un anfitrión que montes las pantallas mantiene su estado de tema propio.
- **El cambio es instante .** Una #panel *flipped muchas veces un día — por un acorde tan a menudo como no —
  es donde costes de moción más de él dice, y animando el ancho  *re-poner fuera de la #panel de la
  Visión general y las mesas junto a él encima cada marco. Las #sello no se apagan en cualquier.
  Las páginas junto al raíl *reflow una vez, al ancho nuevo.

## El navegador, y qué pertenece en el *URL

- **El botón Posterior del navegador se queda correcto, y nunca es la manera única fuera.** Nada aquí
  lo reemplaza; un *`replace` la navegación es derecho quieto  donde un cambio es una vista  del mismo
  recurso más que un sitio (la sección de un proyecto, o el *annotator  ventaja actual). Un
  *URL que ya no describe qué es encima la pantalla no es un sitio  puedes enviar alguien, y
  *`replace` es lo que parones Atrás de andar atrás a través de secciones — o un cuadro a la vez
   a través de una sesión de anotación.
- **Un control que el medio "me asomo más de qué I soy ya en"  no *navigate.** La flecha de la
  página de anotación significa *arriba*:  sale al lote, salvando primero. El botón de verja del muelle de marco
  significa *el cambio enmarca* — tan  abre los marcos del trabajo sobre el cuadro, dentro del editor, y
  el *URL no mueve. Remontando y mirando en vuestros marcos propios son intenciones diferentes , y sólo uno
  de ellos es una razón para dejar. El *overlay es un *switcher y nada más: #ninguno acciones
  de lote, ninguna selección, ningún cambio de ruta.
- **No todo seleccionable es un sitio.** La sección de un proyecto es un segmento de ruta porque
  alguien enlaza a él y regresos a él; el *schema versión alguien está mirando en es
  estado de componente, porque  es una lente  en la sección  son ya en. La prueba es si la cosa
  sobrevive ser *pasted a un colega como destino — si la respuesta son " querría
  el actual uno en cambio",  es estado de vista  y el *URL no lo tendría que llevar. Cogiendo este
  incorrecto en la otra dirección es peor que  mira: *`ui-core` tiene no *router, así que cada
  *URL-la elección aguantada tiene que ser roscada a través del anfitrión como *prop y un *callback.
