# Navegación

Esta página define el mapa del sitio del navegador y las reglas para moverse entre pantallas. Cada
subvista ofrece cómo volver a su nivel superior, para que los enlaces y las recargas lleven al
mismo destino. Consulta [El cliente de navegador](../ui.md) y
[Arquitectura de la app](../architecture/frontend/app.md) para ver la implementación del
enrutamiento.

## El mapa del sitio

La navegación corresponde 1:1 con los objetos del dominio. Esta es la estructura objetivo; donde la
implementación difiere, la que está mal es la implementación. **Todo cambio que mueva una pantalla,
agregue o quite una sección o una entrada de navegación, o cambie un punto de entrada, actualiza
este bloque en el mismo pull request.**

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

El orden de las secciones es el orden de trabajo: qué *es* un proyecto y qué falta hacer (Overview,
donde se listan y se abren sus lotes), qué *entró* (Assets: todos), qué *significa* (Classes), qué
*salió* (Dataset). Un proyecto tiene cuatro secciones.

**Los lotes no tienen sección ni página propia.** Un lote se lista en la tabla Batches de Overview y
se abre desde ahí, en un panel junto a la tabla (un panel deslizante por debajo de `lg`). El lote
abierto es el parámetro de consulta `?batch=` de Overview, así que una recarga o un enlace pegado
abren el mismo panel; se escribe con `replace`, porque recorrer lotes uno tras otro es mirar, no ir a
otro lado, y cerrar el panel lo elimina. La tabla se pagina de diez en diez desde su banda, así que
un lote nombrado por la URL, o al que se avanza desde su panel, pone a la vista su propia página.
Todo lo que nombra un lote (*Open the batch* de Add images, el camino de regreso del editor de
anotaciones, el linaje de una corrección, el enlace de un diálogo de preetiquetado) lo abre ahí
(`PARENT.batch`). Las direcciones antiguas redirigen a Overview, reemplazando la entrada del
historial: `/projects/:id/batches`, que era una sección, y `/projects/:id/batches/:batchId`, que era
una página.

**Las imágenes de un lote son la sección Assets acotada, no una página del lote.** El panel de
Overview enlaza, desde el conteo de su propiedad Images, a `/projects/:id/images?batch=:batchId`
(`PARENT.batchAssets`, una navegación: es otra sección). El parámetro comparte nombre con el del
panel y solo se lee en su propia sección: Assets ignora el `?batch=` de Overview, y salir de una
sección lo descarta. La sección lee el listado del lote solo cuando los lotes del proyecto lo
contienen (un ID que no contienen es *Unknown batch*, y no se consulta nada de otro proyecto),
nombra el lote en un chip removible, y la × del chip elimina el parámetro con `replace`, porque
quitar un filtro es mirar, no ir a otro lado.

**La etiqueta de una sección no es su segmento.** Los segmentos siguen siendo los sustantivos del
producto (`/projects/:id/schema` es lo que se enlaza, y así lo llaman la CLI y la API), mientras que
las etiquetas son las palabras que lee una persona: Classes para `schema`, Assets para `images`. Una
URL guardada en marcadores es una promesa, así que cambiar una etiqueta nunca renombra un segmento;
`images` es el único segmento agregado, y es nuevo, no renombrado. Donde esta página dice *Batches*
o *Schema* como concepto del dominio, se refiere al lote o al esquema, no a una sección.

**Un único lugar de definición de rutas**: `frontend/app/src/routes.tsx`. No se definen rutas en
ningún otro lugar, cada destino se declara en su mapa `PARENT`, y `ui-core` no importa ningún
router; por eso `resolveProjectTab` solo puede indicar a qué se resuelve un valor obsoleto de
`?tab=`, nunca cambiar la URL. Un segmento de sección desconocido es un 404, porque nada enlazó
jamás a uno; un valor de `?tab=` desconocido redirige a `overview`, porque existen enlaces antiguos.

## Títulos de página

Cada página define el título de la pestaña del navegador: sus partes unidas por ` · `, la más
específica primero porque las pestañas cortan el final, y `VisionSet` al último. Un título nombra la
página antes de que se lean sus registros y agrega sus nombres una vez leídos.

| Ruta | Título |
| --- | --- |
| `/projects`, `/models` | `Projects · VisionSet`, `Models · VisionSet` |
| `/settings/<section>` | `<section label> · Settings · VisionSet` |
| `/projects/:id/<section>` | `<section label> · <project> · VisionSet` |
| `?add=images` sobre una sección | `Add images · <project> · VisionSet` |
| `/jobs/:jobId` | `Annotate · <batch> · <project> · VisionSet` |
| una dirección desconocida | `Page not found · VisionSet` |

Una redirección toma el título del lugar donde termina. Los títulos son del host, definidos en
`frontend/app/src/shell/PageTitle.tsx` a partir de las consultas que las pantallas ya comparten;
`ui-core` no define ninguno.

## Puntos de entrada

- **Annotate entra por tarea.** El control `Annotate` de un proyecto abre directamente la única
  tarea del lote `in_annotation` elegido (`/jobs/:jobId`) cuando tiene exactamente una, y el panel
  del lote en otro caso: el panel lista las tareas, cada una con su propio *Open*, así que ahí se
  elige una tarea cuando hay varias, y la puerta propia de la tarea es la única puerta. La barra
  superior del panel contiene la transición `approved → in_annotation`, y un *Annotate* solo para un
  lote con exactamente una tarea. Abrir una tarea solo navega: el propio editor pasa una tarea
  `pending` a `in_progress` cuando la abre.
- **El trabajo por fotograma ocurre en el editor de anotaciones, no junto al lote.** El panel
  declara los datos de un lote y sus tareas; no dibuja fotogramas. Mirar los fotogramas de una
  tarea, pasarlos por los estados y elegir entre ellos es cosa del editor (el panel de fotogramas de
  su dock de fotogramas, y su revisión de tarea: un diálogo, no una ruta, donde se resuelven los
  fotogramas sin decidir y se termina la tarea), así que una cuadrícula de todo el lote nunca queda
  debajo de un control por tarea, con dos alcances para los mismos fotogramas.
- **A un lote de corrección se llega desde el lote que necesita corrección**, nunca desde un
  formulario de "lote nuevo": la barra superior del panel lo ofrece (*Correct*) en un lote
  `completed`, sujeto a capacidades, y la nueva corrección se abre entonces en el panel. El aviso de
  solo lectura del editor de anotaciones *enlaza* a él en lugar de duplicarlo: un segundo lugar
  donde se crean lotes es un segundo lugar donde las reglas pueden desviarse.
- **Dataset es de primera clase.** Es el objeto central del producto y se llega a él con ≤1 clic
  desde cualquier sección del proyecto. Nunca está condicionado a la incorporación inicial, ni se
  descubre solo a través de ella.
- **La lista de 4 pasos es incorporación inicial, no navegación.** No condiciona nada, nunca es el
  único camino a una pantalla, y se retira sola de dos maneras: cuando el recorrido termina y cuando
  alguien la descarta. El descarte es por proyecto y se persiste.

## Qué es una sección y qué es una subsección

- **Las recetas viven en la exportación de una release**, no en una sección propia ni archivadas
  junto a las versiones: una receta es un recurso con nombre del proyecto, sin estado, que existe
  para una exportación, así que se elige, escribe, edita y elimina donde se usa: el selector de
  receta de la sección Export, con un "+" junto a su etiqueta que escribe una nueva. Cada una se
  abre en un diálogo sobre la página, nunca en una ruta.
- **Editar una clase ocurre en un panel a la derecha de la sección Classes, no en una ruta ni en una
  subvista.** La sección es una tabla de clases; una fila abre su clase en el panel de clase, y
  cerrarlo regresa a la misma tabla, con el foco en esa fila. Qué clase está abierta es estado del
  componente y no la URL: nadie enlaza a "la clase abierta", la misma prueba que deja fuera de la
  dirección la versión que se está leyendo. Las filas de una versión publicada también se abren,
  para leer la clase completa; nunca se abren para editar.
- **El historial de versiones vive dentro de la sección Classes**, no a su lado, como un panel que
  se abre desde la banda de la sección (el botón de icono **History**, junto a **New**): cada versión
  en un grafo de carriles, cada una se abre al presionarla, con **Restore** en su línea. Una versión
  se abre en la tabla de la propia sección, de solo lectura y marcada contra la anterior, bajo un
  encabezado que lleva de vuelta al borrador, avanza a las versiones más antiguas y más nuevas
  (`[` y `]`) y la restaura; y qué versión se muestra es estado del componente, no la URL. Lo que
  publicaría guardar el borrador tampoco es un lugar: aparece en la barra de confirmación de la
  sección cuando el borrador contiene algo. `?tab=versions` sobrevive como redirección y no aparece
  en la navegación.
- **Los fotogramas que impiden acotar el esquema son un diálogo sobre Classes, no una pantalla**: una
  vista *del* borrador que el editor está mostrando, a la que se llega desde el distintivo *frames in
  the way* de la barra de confirmación, desde un Save que la vista previa rechaza y desde una
  eliminación de clase que esta rechaza. Una fila enlaza a **todos** los lotes que contienen su
  fotograma y no a uno solo, porque una anotación lleva un `asset_id` y ningún lote. Muestra una
  ventana de los fotogramas y declara el total como texto, no como un "ver todos": el destino que ese
  control necesitaría es una vista acotada exactamente a esos fotogramas, y la sección Assets, que
  lista todas las imágenes del proyecto y solo acota por fuente, no tiene ese filtro.

## Dos tableros, y qué los separa

**La app independiente no lo monta.** Se eliminó la ruta Home: `/` redirige a la lista de proyectos,
y la barra lateral no tiene entrada Home. `HomeScreen` y `GET /home` todavía existen (una pantalla
reutilizable de `ui-core` y su lectura de API), y lo que sigue los describe para un host que la monte.

**Home es el tablero del workspace; Overview es el del proyecto.** No se traslapan, porque responden
preguntas distintas: Home pregunta *qué está esperándome, en cualquier parte*, cosa que ningún
proyecto puede responder por sí solo, y Overview pregunta *qué contiene este proyecto*. Así que Home
no tiene nada acotado a un proyecto (ni distribución de clases, ni muestras, ni estado del esquema),
y cada fila en él es un enlace profundo a la pantalla dueña del elemento. El destino para retomar de
Home se **deriva, nunca se persiste**. El servidor ordena el trabajo elegible usando
`annotation_job_asset.touched_at` y recurre al progreso para los lotes sin un toque registrado.

**Overview nunca duplica la función completa de una sección.** Un número en él que tiene una sección
que lo responde es una *puerta* a esa sección: toda la tarjeta es un botón real, alcanzable con el
teclado y anunciado como acción (Assets, Classes e In dataset); *Done* es una cifra simple, porque
los lotes que la responden son el panel justo debajo. Las cuatro cifras son cuatro tarjetas iguales,
cada una con un medidor donde el número es una parte de algo y como máximo una acción: un enlace,
rotulado según lo que declaran los lotes (*Review draft*, *Review and add to dataset*, *Publish a
release*), que abre el lugar donde vive la acción. *Done* cuenta las imágenes que una persona ha
decidido, leídas del progreso de los lotes (las imágenes de cada lote que se ha dividido en tareas,
menos las aún sin anotar y las que solo contienen un borrador de modelo sin juzgar), y su línea de
contexto dice cuántas faltan, así que las dos siempre suman; no usa el `annotated_pct` de las
estadísticas del proyecto, que cuenta borradores de modelo que nadie ha revisado. La versión activa
del esquema no es un chip sobre la página; le corresponde declararla a la sección Classes. Una
sección sin nada todavía lo dice con palabras en lugar de mostrar un cero. No hay panel de releases:
la tarjeta *In dataset* dice qué no contiene aún ninguna release y apunta a las releases de Dataset.
La tarjeta *Classes*, la última de las cuatro, cuenta las clases, muestra su distribución como un
anillo en su tarjeta al pasar el cursor, y abre la sección Classes, donde vive la leyenda completa.
La fila de un lote abre su panel (sus tareas, quién las tiene y cuánto ha avanzado cada una),
excepto la de un borrador, que abre su aprobación: aprobar es lo único para lo que se abre un
borrador, y una vez aprobado, el panel se abre en el siguiente paso del lote. Sus enlaces ("Review and
approve", "Review and start", "Review and add to dataset", "Annotate") viven en el menú de la fila
(detrás de su `⋯` y de un clic derecho sobre la fila, una sola lista; nada aparece al pasar el
cursor) y se rotulan según el `allowed_actions` del lote; abren el panel del lote (el de un borrador,
su aprobación; *Annotate* en un lote de una sola tarea, esa tarea), donde vive la acción misma con
sus controles y rechazos. Explorar imágenes es trabajo de la sección Assets, no de Overview.

**Overview no actúa sobre nada salvo los lotes, y por qué.** Un lote no tiene sección ni página
propia (Overview es donde se listan los lotes), así que lo que se le puede pedir a un lote se hace
aquí, en la barra superior de su panel, y en ningún otro lugar. El diálogo **Auto-label**, de todo el
proyecto, ejecuta un modelo sobre los lotes que declaran `pre_label`: se abre desde una línea entre
la banda Batches y la tabla mientras hay imágenes esperando etiquetas, o desde el icono discreto de
la banda una vez que esa línea se ha ocultado. Un lote que lo declara ofrece el mismo diálogo, solo
sobre sí mismo, desde el menú de su fila y la barra superior de su panel. El panel (un panel
deslizante sobre el velo de la página, que se cierra al presionar fuera de él y se redimensiona desde
su borde izquierdo, sin pie) contiene todas las demás acciones al final de su barra superior, cada
una un botón fantasma, con los iconos nombrados por sus tooltips y *Annotate* y *Correct* por sus
propias palabras: primero *delete* y, en un lote completado, *Correct*; luego, tras una línea fina,
**un control de avance por estado**: aprobar, iniciar la anotación, anotar, *complete* (cuya
confirmación contiene el interruptor *add to the dataset*) y *add to dataset*. Cada uno se ofrece
según el `allowed_actions` del lote (uno retenido permanece, deshabilitado con su motivo), cada uno
con sus propios controles y rechazos, y su resultado o rechazo se comunica en un toast que nombra el
lote. La interfaz dice *add to dataset* para lo que el kernel, la API, la CLI y MCP llaman `promote`:
la misma operación, nombrada por lo que una persona la ve hacer. Nada más en Overview muta: los
números, la barra lateral de clases y las imágenes son enlaces. **Add images** y **Annotate** cierran
la banda de lotes, después de sus herramientas y de una línea fina: Add images, un botón de icono
`ghost`, abre el diálogo cuyo resultado es un lote nuevo (consulta *Dentro de un proyecto*);
Annotate, el control relleno de la página, se dibuja solo mientras hay un lote abierto para
anotación. Mientras no se pueda dibujar la banda (los conteos o los lotes aún cargando, o con error),
Add images es en cambio la primera entrada del menú de desbordamiento de la barra del proyecto, así
que Overview nunca pierde cómo llegar a él.

## Salidas

- **Una subvista dentro de un proyecto tiene una sola salida, y una sección no tiene ninguna.** Con
  las secciones del proyecto en una barra de herramientas, los proyectos abiertos en pestañas y los
  destinos del workspace en la barra lateral, una cadena de ancestros dentro de un proyecto no dice
  nada que ellos no digan. Así, una página ubicada *debajo* de una sección tendría un control de
  regreso al nivel superior (`patterns/BackLink.tsx`: `← <project name>`), y una sección (las cuatro
  secciones de un proyecto) no tiene nada: la barra de herramientas es su forma de moverse y
  *Projects* de la barra lateral, su forma de subir. Hoy no existe tal página: Add images, la última,
  es un diálogo sobre la sección desde la que se abrió, y cerrarlo es su salida. El editor de
  anotaciones conserva su propia flecha por la misma razón: es una herramienta que ocupa toda la
  pantalla, y su flecha significa *subir* al lote.
- **Estructural, nunca `navigate(-1)`.** El historial no es un nivel superior: significa el fotograma
  anterior cuando recorriste una tarea, nada en absoluto en una pestaña nueva, y un activo a la vez
  después de avanzar por una tarea. Cada destino tiene que ser el mismo sin importar cómo se llegó a
  la página: haciendo clic, pegando, recargando o avanzando desde una página hermana. Los destinos
  viven en una sola tabla `PARENT` en `app/src/routes.tsx`, porque un destino es un dato de la tabla
  de rutas y `ui-core` deliberadamente no tiene router.
- **La sección de un proyecto es un nivel.** Las secciones son segmentos de ruta
  (`/projects/:id/schema`) porque alguien enlaza a una y regresa a ella; eso la convierte en un lugar
  donde estuviste, así que es un lugar al que se te puede enviar de vuelta. El camino hacia arriba del
  editor de anotaciones es el panel del lote en Overview, porque ahí se listan los lotes del proyecto
  y desde ahí se abrió la tarea. Eliminar un lote desde su panel cierra el panel y permanece ahí.
- **El control nombra su destino.** "Back" solo es una promesa sobre el historial; "Overview", o el
  nombre propio de un proyecto, es una promesa sobre la estructura: la que el control puede cumplir.
  Un nombre que aún no ha cargado recurre al sustantivo (`parentLabel`) en lugar de quedar vacío, así
  el control no cambia de ancho bajo un cursor que ya apunta hacia él; la etiqueta completa va en
  `title` donde el ancho la corta.
- **La ubicación sigue al área de contenido.** En una página con margen interior, el control es lo
  primero sobre el encabezado de la página: un botón fantasma `xs`, desplazado a la izquierda por el
  margen para que su etiqueta se alinee con el `<h1>` de abajo. En el editor de anotaciones a sangre
  completa es el primer control de la barra, una flecha fantasma de regreso que encabeza la columna de
  la barra de herramientas lateral, porque la ruta de navegación a su lado ya nombra el lote al que
  regresa.
- **Una pantalla recibe la navegación como un callback opcional, nunca como una ruta.** `ui-core` no
  puede importar un router, así que un host que no tiene a dónde enviar a nadie no renderiza ningún
  control en lugar de uno muerto. El host escribe cada URL; la pantalla aporta cada etiqueta.

## Dentro de un proyecto

- **Las secciones son una barra de herramientas a lo ancho del área de contenido.** En `lg` y
  superiores, toda ruta bajo `/projects/:id/` (las cuatro secciones: Overview, Assets, Classes,
  Dataset, y el diálogo Add images sobre la que esté abierta) se renderiza bajo una barra de proyecto
  de 48px que abarca el área de contenido desde el borde de la barra lateral, directamente bajo las
  pestañas de proyectos abiertos (el diseño `bar` de `patterns/ProjectNav.tsx`, dispuesto por
  `ProjectShell`, compuesto por `screens/ProjectFrame.tsx`). Reemplazó una columna de 180px: la barra
  cuesta altura, que a las páginas les sobra, en lugar del ancho que necesitan el panel y las tablas.
  No se renderiza en ningún otro lugar: ni en la lista de proyectos, ni en Models, ni en el editor de
  anotaciones, la única página de un proyecto que queda fuera de su marco, porque un editor necesita
  toda la pantalla. Un diálogo sobre una sección (Add images entre ellos) deja esa sección iluminada
  debajo. Bajo la barra, una sección se lee en la columna con margen y ancho limitado que usan todas
  las páginas, excepto **Images**, que dispone su cuadrícula y la imagen seleccionada a lo ancho de
  toda el área de contenido (el `bleed` de `ProjectShell`) y se ajusta a la ventana, así que solo su
  cuadrícula se desplaza.
- **La barra es el encabezado de la sección.** Las secciones no dibujan encabezado propio: la pestaña
  abierta nombra la página (cada sección conserva un `h1` `sr-only`), y la barra contiene, de
  izquierda a derecha, una pestaña por sección (un enlace real con `aria-current="page"`, con el
  conteo de la sección junto a su nombre), luego una línea sobre la sección abierta tras un divisor
  fino, y luego las acciones de la sección y el menú de desbordamiento. La línea dice lo que los
  conteos no: la descripción del proyecto en Overview (o cuánto ha avanzado el etiquetado, si no
  tiene), la versión vigente en Classes, la última release en Dataset; Images no tiene ninguna, porque
  su propia banda describe sus fuentes. Los conteos llegan juntos, una vez que todos han respondido, y
  una pestaña conserva su ancho al abrirse (su etiqueta en peso medio está reservada debajo), así que
  cambiar de sección no mueve nada en la barra.
- **Una sección que el proyecto aún no puede abrir se retiene, no se oculta.** Un proyecto sin
  imágenes no tiene nada que un dataset pueda contener, así que su pestaña **Dataset** se dibuja
  atenuada y deshabilitada, con su motivo en el tooltip (*Add images first — the dataset is built from
  them*), enfocable para que el teclado llegue al motivo, y presionarla no lleva a ningún lado. Su
  dirección (escrita, pegada o guardada en marcadores) se resuelve en Overview y se reemplaza ahí,
  como cualquier sección que la pantalla no ofrece (`withheldSections` en
  `patterns/projectSections.ts`, que leen `ProjectFrame` para la barra y `ProjectScreen` para la
  dirección). Overview, Assets y Classes permanecen abiertas: las clases se pueden definir antes de
  cualquier imagen. Mientras el conteo del proyecto aún carga no se retiene nada, así que un proyecto
  con contenido nunca muestra un parpadeo de pestaña deshabilitada; las primeras imágenes abren
  Dataset en el acto.
- **La barra ofrece aquello de lo que trata la sección abierta, y solo eso.** Overview: nada; su
  **Add images** (un botón de icono `ghost`) y **Annotate** (relleno, solo mientras hay un lote abierto
  para anotación) cierran la banda de lotes, junto a los lotes sobre los que actúan, y un Overview sin
  imágenes todavía convierte en relleno el Add images de su invitación; mientras no se dibuje ninguno
  de los dos (las lecturas de la página pendientes o fallidas), Add images es la primera entrada del
  menú de desbordamiento. Assets: nada; su **Add images**, un botón de icono `ghost`, cierra la banda
  de la sección después de sus herramientas, y la invitación de una sección vacía lo incluye; mientras
  no se dibuje ninguno (la primera página pendiente o fallida), es la primera entrada del menú de
  desbordamiento. Classes: ninguna en la barra; **New** está en la banda de la sección junto al botón
  de icono History mientras el borrador tiene clases (la tabla vacía conserva su propio **New class**;
  una versión pasada, a la que nadie agrega, no ofrece ninguno), y retrocede a `outline` mientras el
  **Save version** de la barra de confirmación está visible. Dataset: **Publish release**. En Classes y
  Dataset, Add images es la primera entrada del menú de desbordamiento, así que está a un clic desde
  cualquier sección sin saturar las secciones de las que no trata; el menú también contiene Rename y
  Delete project. Las acciones propias de una sección pertenecen a estado que la sección guarda (el
  diálogo de clase, el diálogo de publicación), así que la sección las renderiza y se insertan en la
  barra mediante un portal (`patterns/SectionActions.tsx`). Las etiquetas son las menos palabras que
  aún dicen qué pasa, cada una después de un icono. Se mantiene un control relleno por vista: el pie
  del diálogo Add images tiene el suyo, sobre un velo, así que el de la barra queda fuera de alcance
  mientras está abierto. Dataset dibuja *Publish release* para la copia de trabajo y nada para una
  release, cuya exportación es una sección de sus datos en la columna.
- **Las vistas de Dataset son estado del componente.** Qué versión está abierta se elige en la columna
  izquierda de la sección, y una receta es un diálogo; ninguna es un segmento de ruta ni un parámetro
  de consulta, según la regla de abajo de que no todo lo seleccionable es un lugar.
- **Analytics es una vista de la versión abierta, no una sección ni una ruta.** Un conmutador al final
  de la banda del muro (*Images*, *Analytics*) convierte el muro en la versión medida: las barras de
  una métrica, una cuadrícula de la imagen que muestra dónde están las etiquetas, o el mapa de los
  embeddings del dataset, junto a una galería de las apariciones que hay detrás
  (`dataset/analytics/`), para la copia de trabajo y para cualquier release. Qué vista se muestra es la
  `tab` del dataset del host (`analytics`), guardada como estado del componente; la métrica, los
  filtros, la barra seleccionada y la aparición elegida son estado de la propia vista
  (`useAnalyticsViewState`, la única juntura por la que un host podría más adelante moverlo a su URL).
  Hoy nada de eso está en la dirección. Una versión sin activos se retiene, no se oculta: el Analytics
  del conmutador está deshabilitado con su motivo al lado (*Nothing to measure yet — add a batch to the
  dataset first*, o *This release holds no assets to measure*), y mientras carga el conteo de la copia
  de trabajo no se retiene nada. Un proyecto sin imágenes nunca llega ahí, porque antes se retiene su
  pestaña Dataset.
- **Una comparación es un modo de esa vista, no un lugar.** *Compare*, en la banda Analytics, pone dos
  [lados](../analytics.md#comparing-in-the-browser) donde estaba la respuesta de la versión abierta, y
  *Stop comparing* recupera esa respuesta. Los lados son estado de la propia vista: abrir otra versión
  termina la comparación, y la dirección no cambia.
- **Una vista guardada tampoco es un lugar.** *Saved views*, en la banda Analytics, abre las
  [vistas de curaduría](../curation.md#in-the-browser) del proyecto en un panel deslizante sobre la
  página; cuál está abierta es estado del propio panel. *Open in Analytics* abre la versión para la
  que se guardó la vista y le entrega a la vista su estado inicial una sola vez, así que volver a esa
  versión más tarde empieza de cero. La dirección no cambia.
- **Una corrección creada se abre donde se abren todos los lotes.** *Correct selection*, en la galería
  Analytics, es un diálogo sobre la página; *Open batch* sobre lo que creó sale hacia el panel de lote
  de Overview (`?batch=`).
- **La identidad del proyecto es la pestaña de proyecto abierto, no una línea sobre el contenido.** La
  pestaña de arriba ya nombra el proyecto, así que ninguna línea de antetítulo lleva el nombre ni un
  chip de versión activa sobre el contenido. La versión del esquema se muestra donde se usa: en la
  tarjeta *Annotations* de Overview (`schema v4`), en la sección Classes y su línea de barra, y en la
  tarjeta de información del fotograma del editor de anotaciones. La descripción se muestra solo en
  Overview, como su línea de barra.
- **Por debajo de `lg`, el mismo componente se convierte en la tira de pestañas.** La lista de pestañas
  va a la izquierda, con las acciones de la sección y el menú de desbordamiento a su derecha, y el
  contenido en el panel de abajo; el cambio es una respuesta de `matchMedia`, así que hay una sola
  navegación en el DOM a la vez y nada se lee dos veces. Los mismos elementos, los mismos datos, dos
  diseños.
- **La superficie de la barra es `background` con una línea fina**, no los tokens `sidebar-*` del
  marco de la interfaz: pertenece a un proyecto y se lee como parte de la página, mientras que la barra
  lateral, las pestañas y la barra de estado pertenecen al workspace.

## El marco del área de trabajo

- **Toda página salvo el editor de anotaciones está en un mismo marco**: la barra lateral a la
  izquierda, las pestañas de proyectos abiertos arriba y la barra de estado abajo
  (`app/src/shell/AppShell.tsx`). El documento se desplaza; la barra lateral y las pestañas quedan
  fijas arriba y la barra de estado abajo. El editor de anotaciones queda fuera del marco: todo el
  viewport, sin barra lateral principal, sin pestañas y sin barra de estado, porque su zoom de ajuste se
  mide a partir de su área. Se sale de él con su propio control de regreso (consulta *Salidas*), no con
  la barra lateral, y ⌘B no hace nada ahí.
- **Visitar un proyecto abre su pestaña, y la pestaña permanece hasta que se cierra.** Los proyectos se
  mantienen como un editor mantiene archivos: dos proyectos están a un clic, no a un recorrido por la
  lista. Una pestaña es un enlace real a la última dirección en la que estuviste dentro de ese proyecto,
  así que regresar te deja donde estabas. Cerrar la pestaña abierta lleva a la pestaña que se desliza a
  su lugar, o a la lista de proyectos si era la última. El `+` al final de la tira abre cualquier
  proyecto que no esté ya abierto. La lista se persiste por navegador (`localStorage`, con un tope de
  ocho, descartando primero la más antigua); una pestaña cuyo proyecto el servidor responde con 404 se
  cierra sola (`app/src/shell/openProjects.ts`, `ProjectTabs.tsx`).
- **Las pestañas que no caben se pliegan; la abierta nunca.** Una pestaña conserva su ancho natural,
  ajustado al nombre hasta 208px, así que ningún nombre se corta para hacer lugar a otro. Las pestañas
  que caben se dibujan en orden y el resto se pliega detrás de un control *N more* antes del `+`, cuyo
  menú abre un proyecto plegado o cierra uno en el sitio (su ×, o Delete en la fila). La pestaña abierta
  siempre se dibuja: pasado el borde toma los últimos lugares en su propio orden, y lo que desplaza se
  pliega. El punto de plegado se mide a partir de los nombres tal como se dibujan, así que se mueve con
  la ventana y con un nombre que llega tarde (`foldTabs`).
- **Las pestañas no son un segundo mapa del sitio.** Son un atajo a rutas de proyecto que ya existen y
  no tienen destino propio; la lista de proyectos en la barra lateral sigue siendo el único lugar que
  responde "qué proyectos existen".
- **La barra de estado declara y no cambia nada.** Dos mitades. A la izquierda, los datos propios de la
  página, escritos ahí por la pantalla (el `PageStatus` de `ui-core`): a qué suma la lista en pantalla
  (*13 assets · 11 to annotate*, *3 ready · 1 not set up*), que entonces la página no repite. Cuántas
  filas contiene la lista, y de cuántas cuando un filtro la acota, corresponde al pie de la tabla
  paginada (`DESIGN.md`, *Paging a table*), no a la barra. A la derecha, los del workspace: cualquier
  descarga de pesos en curso con su progreso, cuántas conexiones de modelo están listas y qué credencial
  usa esta página, leídos del servidor mediante las mismas consultas y predicados que usa la página
  Models. Su resumen de modelos enlaza a Models; en Models, este y las descargas se apartan, porque la
  cuadrícula muestra cada estado y ejecución. No dibuja ningún indicador de salud: una lectura
  fallida no es prueba de que el servidor esté caído.

## La barra lateral

- **La barra lateral es solo para destinos de nivel superior.** La navegación de regreso propia de cada
  pantalla nunca vive en ella: eso es lo que le permite nombrar a dónde va. Un destino de la barra
  lateral no tiene salida propia, por la misma razón que una sección no la tiene: la barra *es* la
  salida, y una segunda respuesta a "dónde estoy" dentro del área de contenido la contradiría.
- **Qué gana una entrada en la barra lateral**: un destino de nivel workspace que no tiene otro lugar
  donde vivir: un objeto que todos los proyectos usan, o la página que contiene la configuración del
  workspace y de este navegador. Las conexiones de modelo no llevan ID de proyecto, así que una pestaña
  de proyecto declararía un alcance que el objeto no tiene. Settings lista un proyecto solo una vez que
  está abierto como pestaña, y solo para editar su nombre y descripción o eliminarlo, cosa que el menú
  de desbordamiento del propio proyecto también ofrece. Un destino que pertenece a un solo proyecto no
  califica, por más seguido que se visite: las secciones de un proyecto son las pestañas de su barra.
  Las entradas actuales: el isotipo, Projects, Models, el control de colapso en la fila del isotipo y
  Settings abajo; nada más. El tema pasó de la barra lateral a Settings (#1285), al igual que la
  credencial (Settings > Access): una preferencia o un control de tipo cuenta nunca necesita un lugar
  propio en la barra. La entrada Models se llama por el sustantivo que lista (los modelos que un
  workspace puede ejecutar), no por uno de sus usos, y su ruta es `/models`; `/inference`, la dirección
  que tenía antes, redirige ahí.
- **Settings es una entrada, una página, con sus secciones en la URL.** La barra lateral enlaza a
  `/settings`, que redirige a la primera sección con `replace`, como hace la URL de un proyecto sin más;
  la entrada está activa (`aria-current="page"`) en `/settings` y en toda ruta bajo ella. Todas las
  secciones están en la misma página; su segmento es un lugar en ella. Abrir una dirección sitúa la
  página en esa sección; a medida que la persona se desplaza, el índice marca la sección que se está
  leyendo (`aria-current="location"`) y la dirección la sigue con `replace`, así que se puede
  compartir y Back sale de Settings en lugar de recorrer el desplazamiento; presionar en el índice
  desplaza hasta ahí. Una sección se suma a la página solo cuando tiene contenido; un segmento
  desconocido es un 404. Las secciones son Appearance, Layout and tips y Access bajo *This browser*,
  y luego Integrations, Server y About bajo *Workspace*, así que un dato del workspace nunca se lee
  como una preferencia que guarda este navegador. Los proyectos no están en Settings:
  `/settings/projects/:id` redirige al proyecto, cuyo menú edita sus detalles.
- **La barra lateral se colapsa y se expande**: 56px colapsada (`--spacing-rail`, el valor
  predeterminado), 240px expandida (`--spacing-rail-expanded`), se alterna con ⌘B / Ctrl+B o desde la
  fila superior de la barra, y se recuerda por navegador (`app/src/shell/railState.ts`). Colapsada, el
  isotipo es el botón de expandir: se convierte en el icono de panel bajo el puntero o el foco;
  expandida, el botón de colapsar (el mismo cuadrado de 32px) queda en el extremo derecho de la fila del
  logotipo, terminando donde terminan las filas. Colapsada, **no hay etiquetas en ningún lado**: cada
  entrada es un icono cuya etiqueta es su nombre accesible y su tooltip (el tooltip del control también
  muestra ⌘B). Expandida, se muestran el logotipo completo y las etiquetas, y los tooltips desaparecen.
  Cada icono ocupa el mismo espacio de 40px centrado en x = 28 en ambos estados, con el isotipo en ese
  eje, así que expandir solo agrega etiquetas.
- **La barra lateral respeta las líneas del marco.** Las filas miden 36px con un paso de 40px dentro de
  un margen de 8px a ambos lados (el borde de la barra se dibuja fuera de su ancho), con zonas de clic
  ampliadas hasta el paso. La primera fila está centrada en y = 60 (los 36px de la tira de pestañas más
  la mitad del encabezado de 48px con el que abre cada página), así que el destino actual queda en la
  línea del título de su página. Settings termina 6px por encima de un pie de 28px que continúa la
  línea fina de la barra de estado a través de la barra lateral, como la fila del isotipo continúa la
  de la tira de pestañas: nada cruza ninguna de las dos líneas.
- **Actual, dentro y con el cursor encima nunca se ven igual.** Actual (`aria-current="page"`): la
  superficie `sidebar-accent`, un anillo interior, el peso medio y la tinta plena; el anillo y el
  peso lo distinguen sin color. Dentro: Projects, mientras uno de sus proyectos está abierto,
  conserva tinta plena y peso y pierde la superficie, porque el "aquí" es la sección iluminada en las
  pestañas de la barra del proyecto. Con el cursor encima: la superficie al 60%, sin anillo y sin
  peso.
- **El tema se elige en Settings, y las pantallas solo lo siguen.** Settings > Appearance ofrece System,
  Light y Dark como tres mosaicos de opción única, cada uno con una pequeña vista previa de su tema.
  System sigue `prefers-color-scheme`, claro cuando el sistema no dice nada, y lo sigue en vivo. La
  elección se guarda por navegador mediante `data/prefs.ts` de `ui-core`, nunca en el servidor.
  `index.html` pone `.dark` en `<html>` antes del primer pintado y `main.tsx` toma el relevo
  (`startTheme` en `lib/theme.ts` de `ui-core`), así que una página nunca se pinta primero con el tema
  equivocado. Una pantalla lee el tema solo de `.dark` (`useTheme`) y nunca lo define: `SettingsScreen`
  toma la elección actual de su host (`theme`) y le devuelve una nueva (`onThemeChange`), así que un
  host que monta las pantallas conserva su propio estado de tema.
- **El cambio es instantáneo.** En un panel que se alterna muchas veces al día (a menudo con un atajo),
  el movimiento cuesta más de lo que comunica, y animar el ancho volvería a maquetar el panel de
  Overview y las tablas a su lado en cada fotograma. Las etiquetas tampoco aparecen gradualmente. Las
  páginas junto a la barra lateral se reacomodan una vez, al nuevo ancho.

## El navegador, y qué va en la URL

- **El botón Back del navegador sigue siendo correcto, y nunca es la única salida.** Nada aquí lo
  reemplaza; una navegación con `replace` sigue siendo correcta donde un cambio es una vista del mismo
  recurso y no un lugar (la sección de un proyecto, o el activo actual del editor de anotaciones). Una
  URL que ya no describe lo que hay en pantalla no es un lugar al que puedas enviar a alguien, y
  `replace` es lo que impide que Back recorra hacia atrás las secciones, o una imagen a la vez a través
  de una sesión de anotación.
- **Un control que significa "muéstrame más de donde ya estoy" no navega.** La flecha de la página de
  anotación significa *subir*: sale al lote, guardando primero. El botón de cuadrícula del dock de
  fotogramas significa *cambiar de fotograma*; por eso abre los fotogramas de la tarea sobre la imagen,
  dentro del editor, y la URL no se mueve. Subir y mirar tus propios fotogramas son intenciones
  distintas, y solo una de ellas es motivo para salir. La superposición es un selector y nada más: sin
  acciones de lote, sin selección, sin cambio de ruta.
- **No todo lo seleccionable es un lugar.** La sección de un proyecto es un segmento de ruta porque
  alguien enlaza a ella y regresa a ella; la versión del esquema que alguien está mirando es estado del
  componente, porque es un lente sobre la sección en la que ya está. La prueba es si sobrevive a que se
  la pegues a un colega como destino: si la respuesta es "querrían la actual en su lugar", es estado de
  la vista y la URL no debería llevarlo. Equivocarse en la otra dirección es peor de lo que parece:
  `ui-core` no tiene router, así que cada elección llevada en la URL tiene que pasarse por el host como
  una prop y un callback.
