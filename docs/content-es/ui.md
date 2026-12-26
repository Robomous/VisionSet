# El cliente de navegador

La aplicación de navegador usa `@visionset/ui-core` para las pantallas, el acceso a la API y los
controles compartidos. `@visionset/app` aporta el enrutamiento, el diseño y la configuración
propia del navegador. Esta página explica cómo se aplican al workspace, desde iniciar sesión hasta
descargar una release.

Consulta [Navegación](ui/navigation.md) para el mapa del sitio y [DESIGN.md](../../DESIGN.md) para
el contrato visual.

## Qué entregó M5
La prueba de extremo a extremo del navegador construye el bundle y lo ejecuta contra un servidor de
VisionSet. Ejecuta `pnpm --filter @visionset/app cycle` para ejercitar el inicio de sesión, la
configuración de proyecto y esquema, la ingesta, la anotación, la promoción, la publicación, la
verificación y la exportación.

## Rutas

`@visionset/app` es solo el armazón, y `src/routes.tsx` es todo él.

| ruta | qué es | tras el control de token |
| --- | --- | --- |
| `/` | redirige a `/projects`; no hay página de inicio | sí |
| `/projects`, `/projects/:id/overview\|images\|schema\|dataset` | Projects, Overview, Assets, Classes y Dataset | sí |
| `/projects/:id/batches`, `/projects/:id/batches/:batchId`, `/projects/:id/ingest` | Redirige a Overview y abre el panel del lote o el diálogo Add images cuando corresponde | sí |
| `/models` | conexiones de modelos, en el ámbito del workspace; `/inference` redirige aquí | sí |
| `/settings/appearance\|browser\|integrations\|server\|about`; `/settings` redirige a la primera sección | la página Settings del workspace, una sola página donde cada sección es un lugar; una sección desconocida es un 404 | sí |
| `/settings/projects/:id` | redirige al Overview del proyecto: su nombre y descripción se editan desde su propio menú (*Edit details…*) | sí |
| `/jobs/:jobId` (`?asset=<id>`) | la página de anotación, fuera del armazón: todo el viewport, sin barra lateral (rail) principal | sí |
| `/demo` | la demostración del editor de anotaciones (`?scene=bench` para el benchmark de #49) | **no** |
| `/styleguide` | el sistema de diseño renderizado | **no** |

Las dos últimas no necesitan servidor ni credencial (la imagen de la demostración es una URI `data:`
y la guía de estilo es CSS puro), así que ponerlas tras el control pediría un token para ver una
página que no puede usarlo. También permiten que la batería de pruebas del navegador se ejecute sin
backend.

Dos direcciones de esa zona son redirecciones que se mantienen como promesas. `/projects/:id` llega
a la sección predeterminada del proyecto, Overview; y `/projects/:id?tab=X`, la forma que tenían las
secciones antes de ser segmentos de ruta, llega a `/projects/:id/X` con todos los demás parámetros
de consulta intactos: `versions` va a Schema porque el historial vive dentro de él y un valor
desconocido va a Overview, porque una URL que alguien guardó es una promesa. Un *segmento*
desconocido es un 404: nada enlazó nunca a uno.
[`docs/content/ui/navigation.md`](ui/navigation.md) es el mapa del sitio canónico.

El segmento de sección y el `?asset=` (#353) del editor de anotaciones se mantienen verdaderos, no
solo se leen, y es la misma regla dos veces: cada uno se **reescribe** a medida que la página cambia,
con `replace` en lugar de `push`. Una URL que ya no describe lo que está en pantalla no es un lugar
al que puedas enviar a alguien, y `replace` es lo que impide que Atrás vuelva a recorrer las
secciones o, en el editor de anotaciones, una imagen a la vez a lo largo de una sesión de anotación.
`ui-core` no importa ningún router, así que en ambos casos la pantalla reporta y `routes.tsx`
escribe la dirección: `resolveProjectTab` (en qué se convirtió un `?tab=` obsoleto) y
`assetParamFor` son esas dos decisiones, puras y comprobables sin navegador;
`projectRedirectTarget`, en `routes.tsx`, convierte la primera en una dirección y
`src/routes.test.tsx` verifica cada fila.

El basename del router es `import.meta.env.BASE_URL`, que es lo que vite sustituye por su opción
`base`, así que el router y el bundle no pueden discrepar sobre el prefijo `/app` bajo el que sirve
el wheel. Una **recarga** en una ruta del cliente es una solicitud real de una ruta que ningún
archivo respalda; [`api.md`](api.md#where-the-ui-lives) describe el mecanismo de respaldo del
servidor que la responde.

El armazón es el banco de trabajo: una barra lateral (rail) plegable (el logotipo, Projects, Models,
el control para plegar, las secciones del proyecto abierto mientras haya uno, Settings; 56px plegada
por defecto, 240px desplegada), las pestañas de proyectos abiertos arriba y la barra de estado
abajo; las reglas están en [`ui/navigation.md`](ui/navigation.md#the-workbench-frame). Cualquier
cosa más rica que crezca en la barra lateral es justo lo que la auditoría de aplicación delgada
busca detectar: una capacidad en `app/` es una que la futura interfaz empresarial no puede
reutilizar. `Models` se sumó por la decisión registrada en #421 (2026-08-08), como *Inference* hasta
que la página se renombró según el sustantivo que lista: lo que merece una entrada es un destino del
ámbito del workspace que no tiene otro lugar donde vivir, nunca la frecuencia de uso. Settings se
sumó en #1287 bajo la misma regla, enmendada para decirlo: no es un objeto, pero nada en él
pertenece a un proyecto.

### Paneles y cuál recibe cada ruta

`AppShell` renderiza la barra lateral y un `<Outlet/>` sin más; el panel a su lado es una **ruta de
diseño anidada**, así que elegir uno es una decisión de enrutamiento y el armazón queda solo
como composición. `ListPane`, `PaddedPane` y `ProjectPane` están dentro del armazón y del marco del
banco de trabajo: las pestañas de proyectos abiertos arriba, la barra de estado abajo.
`FullBleedPane` es un **hermano** de `AppShell` bajo el mismo control de token, no un hijo: el
editor de anotaciones queda fuera del armazón, así que tampoco tiene barra lateral. Se sale de él
con su propio control para volver.

| panel | rutas | tratamiento |
| --- | --- | --- |
| `ListPane` | `/projects`, `/models` | pestañas y barra de estado; todo el ancho junto a la barra lateral, sin relleno ni límite: la página es una tabla a sangre (el `ListPage` de `ui-core`) que fija su propio margen interior |
| `PaddedPane` | todo lo demás | pestañas y barra de estado; el `PaddedContent` de `ui-core`: `px-4 py-6 md:px-6`, contenido limitado a `max-w-page` (`--container-page: 96rem`) |
| `ProjectPane` | `/projects/:id/<section>`, y las dos direcciones antiguas que redirigen a una: `/projects/:id/ingest`, `/projects/:id/batches/:id` | pestañas y barra de estado; todo el ancho junto a la barra lateral, sin relleno propio: `ProjectFrame` dispone la barra de herramientas de sección del proyecto a lo ancho del panel y, debajo, la misma columna de contenido con relleno y límite |
| `FullBleedPane` (fuera de `AppShell`) | `/jobs/:jobId` | todo el viewport, `h-screen`, `overflow-hidden`: sin barra lateral principal, pestañas ni barra de estado |

Una columna con relleno y límite es adecuada para un formulario y errónea para la única pantalla
frente a la que alguien pasa una hora. Encajonar el editor de anotaciones costó más que la
apariencia (#183): `fitToViewport` deriva el zoom del `getBoundingClientRect` del panel, así que un
panel reducido abría cada activo más pequeño de lo necesario y aplicaba las constantes de
tolerancia (todas en píxeles de *pantalla*, divididos por el zoom) con un zoom que nadie eligió.
Además, `h-screen` *más* `py-6` hacía el documento de 948px de alto en una ventana de 900px, así que
la insignia propia del canvas quedaba cortada y toda la página se desplazaba.

`FullBleedPane` usa `h-screen` en lugar de `min-h-screen` o `flex-1`: fijar la altura es lo que hace
que «el panel del canvas es lo único con `overflow`» sea estructural y no incidental. El atajo ⌘B de
la barra lateral pertenece al armazón, así que no hace nada en el editor de anotaciones.

Los paneles del armazón se anidan bajo **un** solo `AppShell` en vez de bajo dos armazones hermanos,
así que hay una sola copia que mantener correcta. El estado de las pestañas de proyectos abiertos
vive en ese armazón (`OpenProjectsProvider`) y no en la tira, porque la tira se dibuja dentro de
cada panel y los paneles son hermanos: pasar de un proyecto a la lista vuelve a montar la tira, y el
estado guardado allí olvidaba dónde estaba cada pestaña. Que el editor de anotaciones no tiene barra
lateral ni adornos del banco de trabajo, y que su control para volver regresa a un armazón que tiene
ambos, se comprueba en `e2e/annotate.spec.ts`.

Se desplaza el documento y no un panel interior, así que un desbordamiento lateral sigue siendo un
hecho sobre el documento: eso miden las comprobaciones del ancho mínimo adaptable. La altura de la
barra de estado se publica como `--page-inset-bottom`, que las secciones que se ajustan a la ventana
restan de su altura y que la barra de confirmación de Classes suma a su propio desplazamiento, para
que cada una termine sobre la barra en vez de pasar por debajo.

## Pantallas

Una pantalla es un componente en `@visionset/ui-core` y una ruta en `@visionset/app`. Recibe la
**navegación como un callback**, nunca un router: una pantalla que llamara a `useNavigate` solo
funcionaría dentro de un árbol de `react-router`, una dependencia que la futura interfaz empresarial
no tiene por qué compartir.

Las claves de consulta son jerárquicas (`["projects"]` → `["projects", id]` →
`["projects", id, "schema"]`) porque TanStack Query compara un **prefijo**. Así, invalidar
`["projects", id]` tras un cambio de nombre actualiza el proyecto, su esquema y su lista de
versiones, y la mutación nunca tiene que enumerar lo que afectó.

### Home, la única pantalla que compone el servidor

**La aplicación independiente no la monta.** Se eliminó la ruta Home: `/` redirige a la lista de proyectos, y la barra lateral no tiene entrada Home. `HomeScreen` y `GET /home` aún existen (una pantalla reutilizable de `ui-core` y su lectura de API), y lo que sigue los describe para un anfitrión que la monte.

`/` era el panel del workspace. Redirigió a la lista de proyectos hasta que hubo cifras que valía la
pena mostrar, y lo que la hace una página y no una segunda lista es que responde otra pregunta: una
lista dice qué existe, esta dice qué está esperando y por dónde seguir, lo cual abarca todos los
proyectos, así que ninguna pantalla acotada a un proyecto puede responderlo.

**Una consulta, `useHome`, sobre un endpoint.** `GET /home` devuelve toda la página en una respuesta:
totales, el lote para retomar, lo que requiere atención, una lista corta de proyectos recientes y un
registro de actividad derivado. Se compone en el servidor porque la alternativa es una solicitud por
proyecto y por pregunta, con el navegador uniendo los resultados, lo cual es más lento y se dibuja
por partes a medida que llegan.

El resumen es una **proyección de solo lectura**. No declara `allowed_actions` y ninguna mutación lo
toma como entrada; cada fila enlaza directamente a un recurso cuya propia forma en la respuesta HTTP
dice qué se puede hacer con él. Una segunda copia de esas declaraciones aquí sería la tabla
replicada a mano que el contrato de capacidades prohíbe, una capa más arriba.

**El destino para retomar declara su propio tipo, y la pantalla lo muestra en vez de deducirlo.**
`annotate` significa que `next_asset_id` es un fotograma que nadie ha juzgado (sin etiquetas o solo
con una conjetura sin revisar de un modelo; en ambos casos, un fotograma en el que el editor de
anotaciones puede escribir), `review` significa que es uno que espera a un revisor, y `open`
significa que el lote está resuelto por completo y no hay ningún fotograma. La etiqueta de la
tarjeta lo sigue (*Continue annotating*, *Review annotations*, *Open batch*) y también su destino:
las dos primeras abren el editor, la tercera el panel del lote en el Overview. Los dos casos del
editor son la misma ruta porque un fotograma `review_pending` se abre en solo lectura con las
acciones de revisión, que es la postura que ya toma
[la sección del editor de anotaciones más abajo](#review-is-a-flow-not-an-api-only-edge).

El orden entre los tres se resuelve en el servidor. Es un juicio sobre qué debería hacer alguien a
continuación y no un hecho que el resto de la respuesta repita, así que un cliente que lo derivara
de nuevo mantendría una segunda copia de una regla que puede desviarse: la forma de defecto que el
contrato de capacidades existe para evitar. Los lotes se ordenan por la última vez que alguien
trabajó en ellos; los que nadie ha trabajado desde que eso se empezó a registrar van al final y se
ordenan entre sí por progreso. Ese segundo grupo incluye todos los lotes de un workspace creado
antes de que existiera la marca de tiempo, ya que se agregó sin rellenar los datos previos.

**La lista de atención nombra a quién se está esperando.** Un lote con fotogramas pendientes de
revisión espera a un revisor; un lote con fotogramas que un modelo etiquetó y nadie ha leído espera
a un anotador, y su fila lo dice en vez de leerse como la primera:
*48 model-labeled frames waiting on an annotator*. Ambas filas abren el panel del lote en el
Overview, donde están sus tareas y cada una se abre en el editor
([más abajo](#reviewing-a-pre-labeled-batch)); un lote con ambos tipos recibe las dos filas.

Algo de la página sigue siendo consecuencia del formato de almacenamiento y no una elección, y se
declara en el endpoint además de aquí: la entrada `ingest` del registro de actividad es el
`Asset.ingested_at` más reciente de un proyecto y no el fin de una ejecución, porque una tarea de
ingesta no registra ninguna hora.

Un workspace sin proyectos devuelve ceros, nulos y listas vacías. Ese es el estado de primera
ejecución, y `totals.projects` es cómo la pantalla lo reconoce: no una bandera, que sería una
segunda forma de decir un hecho que la respuesta ya contiene.

### Las listas del workspace: tablas a sangre

La lista de proyectos y la página Models comparten una composición (`patterns/ListPage.tsx`),
dispuesta en un panel sin relleno ni límite de ancho (`ListPane`), así que la tabla es la página:

1. **Una banda de encabezado**, de 48px: el icono y el nombre de la página, nada más.
2. **Una banda de herramientas** bajo una línea fina: cómo se está mirando la lista (búsqueda,
   filtros, el orden en que está, como iconos discretos a la derecha; `DESIGN.md`, *Band tools*) y,
   al final, tras una línea fina, la única acción rellena de la página, **New** con un signo más
   (llamada *New project*, *New model*). Está ahí incluso antes de que haya algo que filtrar, ya que
   es como se crea el primero.
3. **La cuadrícula**, de borde a borde, sin tarjeta alrededor: líneas finas entre columnas además de
   filas, cada columna nombrada en su encabezado con un icono y una palabra, celdas de encabezado de
   36px sobre un relleno tenue y filas de 44px.

Una lista se **pagina**, 25 filas por página (`DESIGN.md`, *Paging a table*): bajo la cuadrícula, un
pie dice qué filas están en pantalla (*26-50 of 312 projects*,
*1-2 of 2 models · filtered from 4* mientras una búsqueda o un filtro las reduce) y lleva las filas
por página y los pasos. El área de la cuadrícula se desplaza; el pie queda debajo. Una búsqueda, un
filtro o un nuevo orden vuelven a empezar en la primera página.

Nada se dice dos veces. Cuántas filas hay, y de cuántas, le toca al pie. Lo que suman las filas (sus
imágenes, cuántas están listas, cuántas esperan revisión, sobre todas las filas que deja la búsqueda
y no solo las de la página en pantalla) se dice en la mitad izquierda de la barra de estado
(`PageStatus`). Sin conteo junto al título, sin línea de totales al pie. El botón del encabezado es
la única forma de crear de la página: no hay una segunda fila "New ..." bajo la última, y el mensaje
de una lista vacía nombra ese botón en vez de repetirlo.

El texto del encabezado, el primer control de la barra de herramientas y la primera columna empiezan
todos en el margen interior del panel, el de la barra de estado, así que la página tiene un solo
borde izquierdo.

### La lista de proyectos, un libro mayor

`/projects` es esa tabla, una fila de 44px por proyecto: el proyecto (miniatura de portada, su
nombre con la línea fina de un enlace debajo y una flecha que aparece al apuntar la fila, y una
línea truncada de descripción al lado), **Assets**, **Annotated**, **Classes**, **Status**,
**Release** (el tag de la última release, con su conteo de activos y fecha en el tooltip; un guion
si no hay ninguna, pues la columna Status ya dice *Not released*) y **Activity**.

**Annotated dice el trabajo que queda, no el ya realizado**: *248 to annotate* junto a un anillo de 14px
para el vistazo, *All annotated* con una marca cuando no queda nada, y un guion para un proyecto sin
imágenes (su Status ya lo dice). Lo que queda es lo que le queda a una persona: la cifra mayor entre
las imágenes sin anotación y los fotogramas de lotes activos que un anotador aún debe hacer, así que
un proyecto con preetiquetas de modelo que nadie ha leído nunca dice *All annotated* junto a un
Status de *Annotating*. El anillo es la proporción de las imágenes, se mantiene abierto mientras
quede algo y es visible en cuanto haya algo hecho; el conteo usa cifras tabulares y el anillo un
tamaño fijo, así que nada de la fila se mueve cuando cambia un número. La columna Status no dice
"left" por su cuenta: la columna de al lado lo hace.

**Las columnas vienen en dos anchos.** Una columna con una cifra corta (Images, Classes, Release,
Activity) mide 112px; una con unas pocas palabras (Annotated, Status) mide 176px; la columna del
proyecto toma el resto. Columnas iguales se leen como un ritmo, y una a unos píxeles de su vecina se
lee como un error. Images, Annotated, Classes, Activity y el nombre se ordenan, desde sus
encabezados o desde el icono **Sort** de la barra de herramientas, cuyo tooltip dice el orden en que
está la lista y cuyo menú lo cambia (una clave y luego ascendente o descendente); Activity, lo más
reciente primero, es el valor predeterminado, el icono lleva un punto mientras el orden sea otro, y
un proyecto que el workspace nunca fechó va al final en ambas direcciones. La búsqueda de la barra
de herramientas (un icono que se despliega en un campo al presionarlo o con ⌘K / Ctrl K) filtra por
nombre o descripción mientras escribes; cuando no coincide nada, la cuadrícula da paso a un estado
vacío que lo dice y ofrece **Clear search**, en el lugar donde está *No projects yet*: los estados
vacíos de una vista comparten un lugar, 4rem bajo su barra de herramientas. El pie de la tabla
cuenta los proyectos (*1 of 2 projects* mientras una búsqueda los reduce). La barra de estado cuenta sus imágenes y cuánto de
ellas queda por anotar (el mismo conteo que dicen las filas, sumado) y cuántos proyectos están en
revisión, la única etapa que espera a una persona. Toda la fila abre el proyecto; el nombre es el
único control real de la fila para un teclado; Rename y Delete quedan tras el `⋯` de la fila, así
que ninguno se activa por accidente al abrir. Un clic derecho en cualquier parte de la fila abre el
mismo menú (*Open*, *Rename…*, *Delete…*; [`DESIGN.md`](../../DESIGN.md#context-menus)).

Cada cifra viene en la **misma solicitud** que la lista: cada elemento de `GET /projects` lleva un
`digest` que el kernel calcula para todo el workspace en una pasada (`ProjectService.digests`). La
columna **Status** dice el `stage` del digest en palabras, con las familias de estado de todo el
producto: `In review` (advertencia, con los fotogramas en espera), `Annotating` (información; lo que
queda es de la columna Annotated), `Ready to add` y `Up to date` (éxito), `Not released`,
`Not started` y `No assets` (neutro). La etapa es la descripción del kernel de dónde está un
proyecto, nunca una capacidad: nada en la página depende de ella, y la pantalla no deriva nada de
ella a partir de los estados de los lotes.

### New project, y por qué el navegador nunca crea uno vacío

*New project* (el encabezado de la lista y la invitación de primera ejecución de Home) abre un
diálogo que pide cinco pasos obligatorios listados en un costado, cada uno un marcador de 24px sobre
la superficie atenuada (una marca al completarse, un anillo discontinuo en el paso actual, el número
en un paso por venir), unidos por una línea fina, con el nombre del paso y lo que pide (su respuesta,
al completarse) al lado: **Details** (el nombre, único sin distinguir mayúsculas, y una descripción
opcional), **Classes** (al menos una; el color, *Drawn as* y los atributos son los campos propios de
la página Classes, el paso se abre con una fila vacía para que todas las columnas estén en pantalla
desde el inicio, y lo que significa cada columna está en la tarjeta de información de su
encabezado), **Assets** (el paso de carga de Add images: imágenes, una carpeta, escaneos con su
sistema de coordenadas o un clip que este navegador pueda cortar), **Batch** (el nombre del nuevo
lote y, para un clip, los fotogramas a conservar: el paso de ajustes de Add images) y **Review**.
Continue permanece desactivado hasta que el paso tenga lo que necesita, con la razón al lado, así
que nadie llega a un Overview sin nada. Un paso ya alcanzado está a una pulsación, en su marcador.

No se escribe nada hasta **Create project**. Luego las escrituras se ejecutan en el orden del ciclo
de vida: `POST /projects`, las clases como versión 1 del esquema (`provenance: curated`), la carga (o
la importación del clip, cortado en este navegador) y la ingesta que llena un lote **en borrador**,
que espera a que una persona lo revise y apruebe; nada aquí lo aprueba. Una escritura que falla se
dice en su fila con Try again desde esa escritura, nunca un segundo proyecto; una vez que el
proyecto existe se puede abrir tal como está. Las escrituras se dibujan como una tarjeta de
actividad: la escritura en curso, *Step n of m* y el tiempo transcurrido, y luego una lista
*Activity* plegable (una marca rellena y su tiempo por cada escritura hecha, un indicador giratorio
en la que se ejecuta, un círculo discontinuo en las que faltan, cada una con una línea de lo que
contiene). Cuando llega el lote, el diálogo lo dice y *Open* es la única pulsación que queda. La
API, la CLI y MCP siguen creando un proyecto vacío; solo el navegador pide los cinco.

### La vista del proyecto, y la única pantalla cuya sección va en la URL

Un proyecto tiene cuatro secciones (Overview, Assets, Classes, Dataset) y son **navegación**, no
cinco cosas apiladas en una columna (#171): desde `lg`, una barra de herramientas a lo ancho del
panel; por debajo de `lg`, una tira de pestañas sobre el contenido, un solo componente
(`ProjectNav`) que dibuja el diseño que le entregue la respuesta de `matchMedia` de
`ProjectShell`. La barra es el encabezado de la sección: las pestañas con sus conteos, una línea
sobre la sección abierta y las acciones de esa sección (Publish en Dataset; Classes dibuja su
**New** en su propia banda; Add images y Annotate del Overview cierran su banda de lotes, y Add
images de la sección Assets cierra su banda) y luego el menú de desbordamiento, donde está Add
images en Classes y Dataset. La identidad del proyecto es la pestaña de proyecto abierto sobre la
barra, así que no hay un antetítulo sobre el contenido, y el contenido abre directo en la sección.
Overview es la predeterminada, porque un editor de esquemas es configuración y se ve igual en un
proyecto vacío y en uno lleno; las reglas están en [navigation.md](ui/navigation.md),
*Inside a project*.

La sección viaja como el **último segmento de ruta** de la URL, así que sobrevive a una recarga y se
puede enlazar. Eso no mete un router en `ui-core`: `ProjectScreen` recibe `tab` como cadena sin
procesar y devuelve una normalizada por `onTabChange`, y recibe `hrefFor` para que sus elementos
sean enlaces reales, igual que las demás pantallas reciben la navegación. Normalizar es tarea de la
pantalla, así que un valor desconocido abre la predeterminada en vez de nada. Sin `onTabChange`, la
pantalla guarda la sección ella misma y la navegación sigue funcionando, lo que permite que una
prueba de componentes (o un anfitrión sin router) muestre la pantalla sin cambios.

**Las etiquetas visibles no son los segmentos.** Classes es `/projects/:id/schema`: los segmentos
siguen siendo los sustantivos del producto, porque una URL guardada es una promesa, y solo cambiaron
las palabras que lee una persona. Images, `/projects/:id/images`, es el único segmento nuevo.
**Los lotes no tienen sección.** Se listan en el Overview, y `/projects/:id/batches`, que era una
sección, redirige a `/projects/:id/overview` y reemplaza la entrada del historial. La dirección
propia de un lote, `/projects/:id/batches/:batchId`, era una página propia (la galería del lote) y
ahora redirige, reemplazando la entrada del historial, a `/projects/:id/overview?batch=:batchId`: un
lote se abre en el panel del Overview, y el lote abierto es ese parámetro de consulta, escrito con
`replace` y eliminado al cerrar el panel, así que una recarga o un enlace pegado abre el mismo.
`PARENT.batch` en `routes.tsx` lo escribe, y por eso *Open the batch* de Add images, la flecha para
volver del editor de anotaciones y *Correct this batch*, los enlaces del diálogo de preetiquetado y
el linaje de una corrección llegan todos ahí.
**Add images es un diálogo, no una página**, y si está abierto también lo dice la URL:
`?add=images` en la sección sobre la que se abrió, escrito y eliminado con `replace` como `?batch=`,
así que una recarga o un enlace pegado lo abre y Atrás sale de la página en vez de reabrirlo.
`/projects/:id/ingest`, su antigua página, redirige a `/projects/:id/overview?add=images` y
reemplaza la entrada del historial
(consulta [El diálogo Add images](browser-workflows.md#the-add-images-dialog-and-the-order-the-domain-forces)).

**Cada sección es dueña de su consulta.** Solo se monta la sección abierta, así que una consulta que
vive en la sección que la muestra sigue a la sección: la lista de versiones se lee cuando se abre
Schema y no en cada visita a un proyecto, y la tabla de lotes del Overview deja de sondear mientras
se muestra otra sección. Lo que se ejecuta arriba es lo que la barra del proyecto siempre dibuja (el
proyecto, su esquema activo, sus estadísticas, los conteos de su dataset y sus lotes), compartido
por clave con las secciones que también lo quieren.

Una sección no tiene encabezado propio: su pestaña la nombra, y la línea de la barra dice lo que los
conteos no pueden: la descripción del proyecto en Overview (o, si no hay, hasta dónde llegó el
etiquetado), *Version 3 in force* en Classes, *Latest release v1 · Sep 29* en Dataset, nada en
Images, cuya banda describe sus fuentes. Cada sección conserva un `h1` `sr-only` con la palabra de
la pestaña.

**Images es cada imagen que contiene el proyecto, agrupada según su origen, y no cambia ninguna.**
La sección se dispone como un panel y no como una página: desde `lg` ocupa el panel del proyecto de
borde a borde (el `bleed` de `ProjectShell`) y exactamente la altura entre los elementos fijos del
anfitrión (`--page-inset-top`, `--page-inset-bottom`) y la barra del proyecto, así que solo se
desplaza su cuadrícula; por debajo de `lg`, el mismo panel está en la columna con relleno como panel
enmarcado. La barra del proyecto la nombra; su `h1` es para quien navega por títulos, y nada sobre la
cuadrícula dice lo mismo dos veces. Quitar una imagen o cambiar sus etiquetas le corresponde al lote
que la contiene. Un proyecto sin ninguna es una invitación a *Add images*, que reemplaza el panel en
vez de repetir el control de la banda y abre el mismo diálogo.

*Fuentes, una página a la vez.* Cada fuente con imágenes es una sección, la más reciente primero,
leída de `GET /projects/{id}/assets?source_id=…` de sesenta en sesenta (`useAssetPages`); el resto
de una fuente se pide cuando el final de lo que llegó queda al alcance, con mosaicos de relleno
ocupando su lugar. Un proyecto sin fuente registrada lee el listado sin filtrar como una sola tanda.
Cada conteo es un `total` de la respuesta HTTP, nunca una suma de mosaicos (la barra de estado dice
el del proyecto: *61 images · 3 sources*, o *13 of 61 images* mientras está acotado), y una imagen
que el listado contiene pero ninguna fuente reclama (solo datos anteriores al registro de fuentes)
se cuenta en una línea bajo la cuadrícula en vez de ocultarse.

*Las imágenes de un lote.* `/projects/:id/images?batch=:batchId` acota la sección a las imágenes que
contiene ese lote, a las que enlaza el panel de lote del Overview desde el conteo de su propiedad
Images. Se leen de `GET /batches/{id}/assets` (de cien en cien, en el orden propio del lote, la
siguiente página cuando el final queda al alcance); el listado del proyecto no tiene filtro por
lote, así que nada lo acota a mano. La línea de fuente y el filtro de la banda dan paso a un chip,
*Batch: drive-01 ×*, cuyo × quita el acotamiento (escrito con `replace`) y devuelve todo el proyecto
conservando el tamaño de mosaico. Las imágenes del lote son una sola tanda y no una sección por
fuente: el listado del lote no lleva conteo por fuente, y un título que se atribuyera el total de
una fuente sobre una lectura parcial estaría mal. Entonces no hay filtro ni títulos de fuente; la
fuente de la imagen sigue nombrada en su detalle. La barra de estado dice *4 of 61 images* una vez
que la lectura del lote respondió, y nada antes; la nota de imágenes sin fuente es de todo el
proyecto y no se muestra; densidad, selección, teclas y Focus funcionan como en el proyecto
completo. Un lote sin imágenes lo dice, y uno que no se puede leer muestra el rechazo, con el chip
aún ahí para quitarlo. Solo se lee un lote que esté entre los lotes del propio proyecto: un ID que no
contienen (eliminado o de otro proyecto) es *Unknown batch*, dice que no está registrado y no
solicita nada.

*La banda.* Una fila sobre la cuadrícula dice qué contiene (*All sources* y cuántas imágenes de
cuántas fuentes, o el nombre y la descripción de una línea de la fuente elegida) y a la derecha
lleva sus herramientas como iconos discretos (`DESIGN.md`, *Band tools*). Con varias fuentes, la
primera es **Filter by source**: la fuente es su única propiedad, así que abre directo en las
fuentes, cada una con su primera imagen como portada, su nombre, una línea breve de qué es y su
conteo, agrupadas bajo *Videos*, *Sequences* y *Folders* cuando un proyecto tiene más de un tipo, y
con búsqueda cuando hay más de seis. Una *sequence* es una fuente `image_sequence` que escribió una
importación, como un segmento de OpenLane: tiene su propio icono y dice
*Sequence · 40 images · …*, y sus mosaicos llevan la leyenda *Image N* como los de una carpeta,
porque un activo no lleva su posición en una secuencia. Con una sola fuente, la banda es el nombre y
la descripción de esa fuente y no hay nada que filtrar. **View options** contiene el tamaño de
mosaico (tres densidades) y lleva un punto mientras no sea el predeterminado. Tras una línea fina,
**Add images**, un botón de icono `ghost` nombrado por su tooltip: el mismo control discreto que
cierra la banda de lotes del Overview.

*Títulos de fuente.* Con más de una fuente en la página, cada sección se titula con su icono y
nombre, y luego lo que es la fuente, dicho una vez:
*Video · 48 frames · 854 × 480 · JPEG · one every second · added Sep 29*. El icono y el nombre son un
solo control que acota la página a la fuente, igual que elegirla en el menú. Un título se fija
mientras sus imágenes se desplazan: fijado, se eleva (una línea fina y una sombra suave) y cambia su
descripción por tu posición en la fuente (*Showing 21–48 of 4,812*), con ambos fundiéndose en una
celda; el título de la fuente siguiente lo empuja fuera. La posición no es una región viva, porque
cambia en cada desplazamiento.

*Mosaicos.* Un mosaico es la miniatura sin nada encima hasta que llega el puntero: entonces, o
mientras está seleccionado, una leyenda sobre un velo oscuro lo nombra (*Frame 12* para un fotograma
de video, *Image 3*, su lugar en su fuente, en otro caso) con su instante en el video, o su tamaño
cuando las imágenes de una carpeta difieren. Una carpeta de formas mezcladas muestra sus miniaturas
enteras en vez de recortadas. Los mosaicos de cada fuente son un `listbox` cuyas opciones son las
imágenes; la imagen seleccionada es la única en el orden de Tab, así que la cuadrícula es una parada
de Tab y Tab pasa al título de la fuente siguiente. La selección es un anillo de tinta de 2px con un
espacio del color de la página; el foco de teclado agrega fuera una banda de 3px del color del
anillo. Un clic derecho en un mosaico lo selecciona y abre su menú: *Focus on image* (no si ya está
enfocada), *Show only* su fuente (cuando la página muestra varias) y *Copy content hash*, que lo
confirma con un toast porque el menú que lo pidió ya se cerró. Nada en él escribe: la sección es de
solo lectura, salvo la eliminación de un mapa de profundidad descrita más abajo.

*La imagen seleccionada* está junto a la cuadrícula: la imagen ajustada sobre el color del
escenario, sus datos debajo (Source, Frame (índice y tiempo, para un fotograma), Size, Format, Added
y un Content hash corto y copiable) y un encabezado con su posición (*n of total*), anterior y
siguiente, y el control de foco en su extremo derecho. *Focus* (Enter, el recuadro, una segunda
pulsación en el mosaico seleccionado o el control) ensancha la imagen hasta el panel y pliega la
cuadrícula en un rail de dos columnas al lado, donde todas las imágenes menos la seleccionada pasan
a segundo plano; el mismo control, Enter o `Esc` la pliega de vuelta. Las dos columnas nunca
intercambian lugares, así que el control que expandió queda bajo el puntero para contraer.

*Una imagen con mapa de profundidad* lleva una lista **Depth map** bajo sus datos
(`screens/images/DepthFacts.tsx`, un `DescriptionList`): la proporción de píxeles válidos con su
conteo (*83.3% · 5 of 6*), el rango en metros sobre los píxeles válidos
(*No pixel carries a measurement* cuando ninguno es válido), el origen (*Measured*,
*Imported, not declared measured* o *Estimated by a model*), la fuente (*Not recorded* si no tiene
nombre) y el tamaño, con el título *metres, along the camera's z axis*. Las cifras son el
descriptor del servidor (`GET /projects/{id}/assets/{asset_id}/depth`), que solo se pide cuando el
`has_depth` del activo es true; una imagen sin mapa no muestra nada ni pide nada, y una lectura
rechazada es una frase en su lugar. **Remove depth map**, bajo la lista, pregunta primero, en una
tarjeta desde el botón (*Remove the depth map?*, que la imagen y sus etiquetas se quedan y que una
release que contiene el mapa conserva su propia copia, y luego Cancel (con el foco) y el destructivo
*Remove depth map*). Se ofrece siempre que haya un mapa, porque la capa viva no depende del estado
del lote, la tarea ni el progreso
([la decisión](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md)); el
éxito es un toast y la lista se va sin volver a pedir el descriptor, los listados de activos se
vuelven a consultar para que su `has_depth` se actualice, y un rechazo es un toast con su texto.

*Un escaneo de nube de puntos* ocupa el lugar de la imagen como su miniatura cenital en caché
(`ScanPreview`), y no solicita puntos hasta que **Open in 3D** los pide; la vista en vivo entonces
aparece sobre ella con un fundido, en el mismo lugar, y **Back to picture** regresa. Open sigue
abierto al usar el foco y se cierra con la imagen siguiente. Sus datos dicen Points y el formato del
escaneo donde una imagen dice Size y Format. Cada control está sobre la vista, y cada uno es la
lectura de lo que controla: el ángulo (3D, Top o Both lado a lado, apilados en el detalle angosto)
arriba; abajo, una píldora de leyenda, la rampa de color con los valores en sus extremos (los
percentiles 2–98 sobre los que el canvas la estira, en metros para la altura), que elige Height,
Intensity o RGB; y una píldora de puntos, *27,400 pts*, que lista las densidades a las que se puede
leer el escaneo (1/16, 1/8, 1/4, 1/2 y todo, con dos cifras significativas dentro del rango
1,000–2,000,000 de la ruta), cada una con su proporción del escaneo y lo que cuesta cargarla. Una
densidad nueva conserva los puntos y la cámara actuales hasta que lleguen los suyos. El recuadro
contiene estos controles, así que el recuadro de un escaneo no es a su vez el botón de foco. Las
etiquetas 3D de un miembro del dataset se dibujan en la vista y siguen el interruptor de etiquetas
del miembro. Sin WebGL2, la vista es la miniatura.

*Teclas.* La cuadrícula actúa ante una tecla solo mientras una de sus imágenes tiene el foco (un
título, un botón o el menú conservan el suyo) y, con nada enfocado, las flechas aún avanzan y traen
el foco. Las flechas mueven juntos la selección y el foco entre fuentes (arriba y abajo conservan la
columna); pasar de la última imagen que llegó de una fuente pide su página siguiente y llega allí.
La sección lee y no cambia nada; una imagen no conoce su lote, así que no ofrece cómo entrar en uno.

**Overview es la consola del proyecto, compuesta de componentes de proyecto**
(`patterns/project/`), y no cambia nada salvo los controles de los lotes, descritos más abajo. Se
dibuja como las listas Projects y Models: ancho completo bajo la barra del proyecto, sin tarjetas,
una hoja de celdas con una línea fina entre ellas, y cada texto empezando en el único margen del
panel. Desde `xl`, la página es exactamente la ventana entre la barra del proyecto y la de estado (el
documento nunca se desplaza; la tabla de lotes y las imágenes se desplazan dentro de sus celdas), con
un mínimo por debajo del cual la página se desplaza en vez de aplastar la tabla.

**Un proyecto sin nada aún no tiene consola: su Overview es la entrada, en tres pasos**
(`screens/firstRun/FirstRunSteps.tsx`), en el orden que sigue el trabajo. A lo largo de un rail,
*Define classes* va primero y es el paso en el que estás o, una vez que el proyecto tiene clases,
está hecho, las nombra y ofrece editarlas; *Add images* va segundo, abierto desde el inicio y
diciendo que ambos órdenes funcionan, y se convierte en el paso actual cuando las clases están;
*Label the first batch* va último, dice que se abre cuando se apruebe un lote de imágenes y no
ofrece nada. El camino de cada paso es un **enlace** bajo su frase (*Add images* a la dirección del
diálogo Add images (`?add=images`), *Define classes* y *Edit classes* a la sección Classes), así que
se abre en una pestaña nueva como cualquier enlace, y un clic simple se enruta en el lugar; la vista
no rellena ningún botón. Los pasos están solos en una columna, con espacio entre ellos (40px, frente
a 4 y 12px dentro de un paso), y el bloque está en el lugar de los estados vacíos, con su primera
línea en la línea sobre la que cada vista vacía dibuja su ilustración. Una vez que hay imágenes pero
no clases, la consola se muestra con una invitación encima, *Define your classes*.

**Cuatro celdas** arriba (Assets, Done, In dataset, Classes), cada una con su icono y nombre, su
cifra y una línea de contexto, con un medidor corto delante cuando la cifra es una proporción de
algo; la celda Classes, la última, abre un gráfico de dona de sus clases al pasar el cursor (más
abajo). Tres son una puerta a la sección que las posee: toda la celda es el objetivo (Assets a
Images, Classes a Classes, In dataset a Dataset), con una flecha al pasar el cursor. *Done* es una
cifra simple, porque los lotes que la responden son la tabla justo debajo. **Done cuenta las imágenes
que una persona decidió**, leídas del progreso de los lotes: en todos los lotes divididos en tareas
(un borrador no tiene), las imágenes que no están sin anotar ni meramente preetiquetadas por un
modelo (una imagen omitida y una en espera de revisión cuentan como hechas). Su línea de contexto
dice cuántas quedan y en cuántos lotes abiertos, así que ambas siempre cuadran; ninguna usa el
`annotated_pct` de las estadísticas del proyecto, que cuenta borradores de modelo que nadie revisó.
La línea de contexto de la celda In dataset dice cuántas imágenes llegaron desde la última release
(*120 since v2*), o *all in v2*. **Lo que necesita a alguien es una insignia en la fila de etiqueta de
una celda**, nunca una fila propia, así que las celdas quedan compactas y niveladas: *N to review* en
Images cuando hay lotes que declaran `approve`, *N to start* en Done cuando declaran `start`,
*N to promote* en In dataset cuando lotes terminados declaran `promote` (o *Unreleased* cuando el
trunk contiene imágenes que ninguna release tiene). La insignia abre sus pasos en un popover (al
pasar el cursor tras un breve retraso, al hacer clic y con Enter), uno por lote, cada uno un puntero
rotulado según lo que declara el lote (*Review and approve*, *Review and start*,
*Review and add to dataset*) hacia el panel de ese lote, más *Publish a release* hacia las releases
de Dataset cuando corresponda.

Bajo las celdas, en las mismas cuatro columnas para que cada línea vertical continúe la de arriba, la
**tabla de lotes** toma tres y un rail toma la cuarta. Los lotes no tienen sección propia,
así que en esta tabla se listan y se abren. Su banda lleva el nombre y el conteo, y luego sus
herramientas como iconos discretos (`DESIGN.md`, *Band tools*): una búsqueda por nombre, que `/` abre
desde cualquier parte de la página; el filtro **Show**, que abre directo en
*All / Open / In dataset*; y el icono *Auto-label* cuando corresponde
([más abajo](#auto-labeling-from-the-overview)); entre la banda y la tabla está la línea de
etiquetado automático mientras hay imágenes esperando etiquetas. La tabla tiene los encabezados de
columna de icono y palabra de las páginas de listas, que se quedan arriba mientras se desplaza. Cada
fila es el nombre del lote con su tamaño y versión fijada del esquema (el tamaño se cuenta en lo que
contiene el lote, leído de `BatchOut.modalities` con el propio lote: *12 images*, *12 scans* o
*12 assets* para un lote con ambos), su estado, un medidor simple de cuánto está hecho (o
*Drafting n/m* mientras un modelo lo preetiqueta, o *Not started* para un borrador) y las iniciales
de quien tiene sus tareas (un círculo discontinuo para una sin asignar). Bajo la última fila, las
líneas de columna siguen hasta el pie de la celda, así que una lista corta deja tabla y no página en
blanco. La tabla se maneja desde el teclado: J/K o las flechas se mueven entre filas, Enter abre una
y `/` enfoca el filtro. **Abrir una fila abre el panel de detalle del lote** (salvo la fila de un
borrador, que abre directamente su aprobación, y el panel cuando está aprobado; el panel de un
borrador aún se alcanza desde el menú de la fila, *Jobs and details*, o su dirección `?batch=`) como
una **panel deslizante sobre la página**, la excepción propia del panel de lote a
[`DESIGN.md`](../../DESIGN.md#detail-panels): entra por la derecha sobre el velo de la página, como
un diálogo, una pulsación en cualquier parte fuera de él lo cierra, y su borde izquierdo lo
redimensiona (el ancho es de la persona y se recuerda). El panel es el único hogar del lote: un lote
no tiene página, y la antigua dirección `/projects/:id/batches/:batchId` redirige aquí. **Una barra
en la parte superior** contiene, al inicio, el cierre (`≫`), anterior y siguiente (J/K recorren los
lotes sin cerrarlo) y *n of N*; al final, cada acción sobre el lote. Debajo, el lote se lee como una
página: su nombre como título grande y sus **propiedades**, una por fila, con un icono y una etiqueta
junto al valor (se leen, no se editan, así que no se iluminan al pasar el cursor, salvo el siguiente
paso de State e Images, que también son controles), y *Empty* donde una propiedad aún no tiene valor.
El estado es una de ellas: un chip de estado cuyo glifo dice la fase (el anillo discontinuo, el
anillo, el gráfico de sectores del etiquetado, la flecha al dataset, la marca) y cuya tarjeta dice
qué significa, no una insignia junto al nombre. Apuntar la fila State o enfocarla trae, junto al
chip, el siguiente paso del lote: el propio control de avance de la barra con su nombre (*Approve*,
*Start annotating*, *Annotate*, *Complete batch*, *Add to dataset*), al que acciona, y nada mientras
la barra lo retiene; *Open the dataset ↗* una vez que el lote está en él
(`patterns/project/useForwardStep.ts`). Done es la lectura propia de la tabla de lotes
(`LabeledReadout`): *18 of 48 · 38%*, la forma en que toda interfaz dice el progreso hecho (también
la columna Done de la tabla y las filas de tareas), con su anillo y, al apuntarlo, la misma tarjeta
que divide las imágenes por estado de anotación. Images (Scans o Assets, según la regla de la fila)
dice *48 images* y es el camino hacia ellas: *Open in Images ↗* llega a su lado al pasar el cursor o
enfocar y abre la sección Assets acotada al lote, `?batch=`. Lo que llega al pasar el cursor espera
4px a la izquierda, entra en 200ms y sale en 120ms, y, si no hay puntero, simplemente está ahí
(`patterns/project/SheetFacts.tsx`). Assigned dice quién tiene las tareas y cuántas no tiene nadie.
El resto (Review (aceptadas, en espera, omitidas), la versión del esquema, Kind (una corrección o no)
y cuántas de sus imágenes están In dataset) son siempre las mismas cuatro, y esperan tras
*4 more properties* (*Hide 4 properties* una vez abierto), que se abren en el lugar, no se pueden
alcanzar con Tab mientras están plegadas y siguen abiertas cuando J/K recorren los lotes. Una línea
fina, luego sus **tareas**, una fila de 44px cada una, sin marco ni líneas entre ellas: el número de
la tarea, su estado como glifo (un anillo sin empezar, un sector que se llena por cuartos, la marca
al terminar), quién la tiene, hasta dónde ha llegado (`done/images`, leído por tarea; al apuntarlo,
abre la división de la tarea por estado de anotación), cualquier borrador *to review* y a dónde lleva
la fila: *Open* al editor en esa tarea, o *View* cuando está terminada, en solo lectura. Toda la fila
es la entrada, y ↑/↓ recorren las filas; un anfitrión sin editor al que enviar una tarea dice en
cambio su estado en palabras. El panel abre con el foco en el paso de avance del lote, y Escape lo
cierra. No hay pie.

**El extremo de la barra superior lleva cada acción sobre el lote, cada una un botón de icono ghost
nombrado por su tooltip** (`patterns/IconAction.tsx`), salvo *Annotate*, que dice su nombre porque es
a donde va la mayoría de las visitas a un lote en etiquetado, y *Correct* (más abajo). *Auto-label*
va primero, cuando el lote declara `pre_label`; luego los controles del ciclo de vida, cada uno
ofrecido según los `allowed_actions` del lote (nunca según su estado leído aquí) y cada uno con sus
propias condiciones, rechazos y resultado. Un control retenido se queda, desactivado, y su tooltip
dice por qué. **El panel no tiene pie: lo que dice un control es un toast** (`SheetLine`, el
`Toaster` de la casa abajo a la derecha). El resultado de una pulsación y un rechazo se emiten una
vez por lote (con clave por su ID y con su nombre, ya que el panel puede haber avanzado cuando se
leen), con sus palabras y el camino a seguir (*Open the dataset ↗*), y sus palabras siguen el
reporte del control si se resuelve después de la pulsación; un rechazo permanece el doble de tiempo.
Un estado duradero (*All 48 images in the dataset*) no dice nada en el panel, porque State, su
*Open the dataset ↗* y la propiedad In dataset ya lo dicen. Así las palabras nunca se aprietan bajo
un cuadrado de 32px, la barra superior sigue siendo una fila de 48px sea cual sea el lote abierto, y
la página nunca se mueve por un mensaje (un cambio de rótulo no es retroalimentación). Fuera de un
panel, una línea se queda en su lugar, como fila. En el primer o último lote, la flecha que se
desactiva pasa su foco a la otra, así que un teclado que recorre los lotes conserva su lugar. La
interfaz dice *add to dataset* para el `promote` del kernel.

**Primero, lo que termina o bifurca el lote:** *Delete batch*, discreto como el resto y con el color
destructivo solo bajo el puntero o el foco, desactivado con su razón dondequiera que el lote no
declare `delete`, cuya confirmación le devuelve el foco al descartarse con Escape o *Cancel*; y en un
lote completado, *Correct*, un botón ghost que dice su nombre (su tooltip: *Create correction
batch*), cuya nueva corrección se abre luego en el panel. Una línea fina las separa de lo que sigue,
y se dibuja solo donde separa algo. **Luego, un paso de avance por estado**, según lo declare el
lote: *Approve* (abre el diálogo de aprobación, porque aprobar fija el esquema, corta las tareas y no
tiene vuelta atrás; y, con el interruptor activado, también inicia el lote), *Start annotating*,
*Annotate* (solo cuando el lote tiene exactamente una tarea, directo a ella), *Complete* y, en un
lote completado con imágenes aún fuera del dataset, *Add to dataset*. Todos son discretos (ningún
control de la barra va relleno) y el paso de avance es aquel en el que abre el panel: *Annotate*
mientras quede trabajo, *Complete* cuando no queda nada pendiente. El lote declara `complete` solo
cuando cada fotograma está resuelto, así que mientras queden fotogramas por hacer, *Complete* se
retiene y su tooltip los cuenta.

**Complete pregunta primero, y la respuesta contiene la elección.** Una pulsación abre una pequeña
confirmación (*Complete this batch?*, que cualquier tarea abierta se cierra con él y que un lote
completado no se puede reabrir) con un interruptor, *Add the labeled images to the dataset*,
activado por defecto y que conserva la última respuesta de la persona; su botón dice *Complete* sea
cual sea el interruptor. Activado, completa y agrega de una vez; desactivado, completa y dice
*Nothing is in the dataset yet*, y *Add to dataset* aparece a su lado. Un lote completado que está
por completo en el dataset no tiene paso de avance: su State dice *In dataset*, con
*Open the dataset ↗* al lado, en vez de ofrecer una pulsación que solo podría reportar que nada se
movió; un curador que saca una de sus imágenes devuelve *Add to dataset*, y esa pulsación es cómo se
restaura. Lo que el panel no hace es dibujar fotogramas: no hay cuadrícula de fotogramas, ni mover en
masa fotogramas entre estados, ni quitar fotogramas de un borrador, ni densidad de miniaturas aquí
ni en ningún lugar de la aplicación: el trabajo por fotograma ocurre en el editor de anotaciones.

Nada en una fila aparece al pasar el cursor. Un menú (la única columna de controles) lleva todo lo
que la fila puede hacer: *Jobs and details*, el paso de avance y *Auto-label*. La tabla se pagina
desde el pie que lleva toda tabla completa (`DESIGN.md`, *Paging a table*): *1–8 of 8 batches*, filas
por página desde 10 y los cuatro pasos, siempre ahí porque también es el conteo de la tabla. El paso
de avance es un puntero rotulado según los `allowed_actions` del lote (*Review and approve*,
*Review and start*, *Review and add to dataset*, *Annotate*) y abre el panel del lote (o, para
*Annotate* en un lote de una tarea, esa tarea), porque Approve, Start y Promote se quedan en el
panel con sus condiciones y rechazos.

La excepción de la página a no cambiar nada son los lotes, que no tienen sección donde actuar.
**Auto-label** (un modelo que redacta etiquetas en imágenes que nadie ha etiquetado aún) se ofrece
para el proyecto en conjunto sobre la tabla, como la línea o el icono de la banda descritos
[más abajo](#auto-labeling-from-the-overview), y solo donde algún lote declara `pre_label`. Un lote
que lo declara también ofrece **Auto-label** en el menú de su fila y en su panel, lo que abre el
mismo diálogo sobre ese único lote, titulado para él. **Add images** y **Annotate** cierran la banda
de lotes, después de las herramientas de la banda y una línea fina
(`patterns/project/BatchesActions.tsx`), con sus 28px: Add images es un botón de icono `ghost`
nombrado por su tooltip, siempre disponible y nunca lo urgente; Annotate es el único control relleno
de la página, dibujado solo mientras un lote está abierto para anotación. Un proyecto sin imágenes no
tiene banda, así que el *Add images* de su invitación es el relleno.

**La tarjeta Classes es la última de las cuatro, una cifra como las demás, y su distribución es su
tarjeta al pasar el cursor**: el conteo de clases y, en la línea de abajo, la proporción de la clase
más grande y las anotaciones que suman (*98% car · 436 annotations*, o *No annotations yet*). Ningún
gráfico está en la celda. Apuntar sus cifras (tras un breve retraso de intención) o llegar a su
puerta desde el teclado abre una tarjeta flotante con toda la distribución
(`patterns/project/ClassDonut.tsx`): una dona de las cinco clases más grandes con sus propios
colores y todas las demás plegadas en un arco gris (*+35 more*), así que sigue legible de tres
clases a cuarenta; una leyenda que nombra cada parte con su proporción; el conteo de clases en el
hueco, o la proporción y el nombre de la parte apuntada; y debajo cuán concentrado está el trabajo
(*4 classes of 10 make 80% of annotations*) o las cifras de la parte apuntada. Los arcos se dibujan
desde donde empieza cada uno, 260 ms con un ease-out fuerte; abierta desde el teclado, la tarjeta
llega de inmediato, y con movimiento reducido solo se funde. Un clic en las cifras sigue pasando por
la puerta. Las proporciones son solo de anotaciones: un activo puede mostrar varias clases, así que
las proporciones por activo se superponen y no sumarían un todo. Cuando una clase cae bajo el umbral
de desequilibrio, la tarjeta lleva un glifo de advertencia cuya tarjeta es la nota de desequilibrio
del proyecto ([`DESIGN.md`](../../DESIGN.md#warnings)); la puerta de la tarjeta abre la sección
Classes, donde vive la leyenda completa. El rail de debajo contiene solo el panel
**Images**. Muestra una vista previa de las primeras imágenes del proyecto en una cuadrícula que
llena lo que dejan las clases y se desplaza más allá, con el borde cortado desvaneciéndose; el
fotograma y tamaño de cada imagen aparecen al pasar el cursor, y cada una, como el *Browse* de la
banda, abre la sección Assets. No hay panel de releases: la insignia de la celda In dataset apunta a
las releases de Dataset. Los componentes solo tratan datos (modelos de vista que entran, callbacks
que salen), y `screens/overviewView.ts` es donde la respuesta HTTP se convierte en esos modelos de
vista. No hay tarjeta de actividad: la API pública no tiene un registro por proyecto.

### El dataset, sus releases y cómo sacar los datos

Una release es el único artefacto verdaderamente inmutable, y la pantalla lo refleja: una release no
ofrece editar ni eliminar, porque no existe `ReleaseService.delete`: solo la cascada propia de un
proyecto quita una, y el blob del manifiesto sobrevive incluso a eso.

**La sección es una línea de versiones, en dos columnas.** La columna izquierda muestra en su región
superior los datos de la versión abierta y, acoplada al pie, *Releases*: la *working copy* (el trunk
tal como está) y debajo cada release, la más reciente primero. El muro de imágenes toma el resto, y
la imagen seleccionada se abre a su lado. No hay tercer panel: los datos de una versión van sobre la
lista que la elige, así que el muro conserva el ancho. **Las releases van acopladas para que abrir
una nunca mueva la lista:** los datos difieren en altura de una versión a otra, así que se desplazan
en su propia región y las releases conservan la suya (con límite, con desplazamiento interno, su
lugar fijado por su propia altura), y la entrada recién presionada se queda bajo el puntero
(`screens/dataset/VersionNav.tsx`). Plegar el acople entrega su altura a los datos. La sección va a
sangre y ajustada a la ventana desde `lg`, con desplazamiento dentro de cada columna; por debajo, se
apilan.

**Una versión se lee como cuatro cifras sobre la página y un rail de paneles debajo**: la
hoja del Overview, así que Dataset se lee como las demás pantallas del proyecto: celdas sobre líneas
finas, sin tarjetas, un solo margen interior (`screens/dataset/VersionKpis.tsx`, `VersionFacts.tsx`;
el patrón es
[`DESIGN.md`](../../DESIGN.md#fact-sections-and-the-action-a-thing-is-opened-for)). Las cifras de la
working copy son lo que congelaría la próxima release: sus *Assets* frente a la release más reciente
(*Same as v0.4*, *+12 since v0.4*), cuánto está *Labeled* con un medidor, sus *Classes* con las
anotaciones y cuántas por activo, y las *Releases* hasta ahora. Su rail son sus clases (el
panel propio del Overview, leído del trunk): una barra con la proporción de cada clase y una leyenda
en la que también se dibuja una clase declarada que nadie etiquetó, porque ese es el hueco que
alguien que entrena con esto necesita ver. Bajo las clases, un panel *Quality* plegado y luego un
panel *Changes* plegado; *Changes* contiene el registro de membresía del trunk, en solo lectura, lo
más reciente primero, en la línea de las releases: cada cambio es un punto pequeño con dos líneas (el
lote que promovió, o cuántos activos salieron, *3 assets removed*) y, más discretos, cuántos activos
(*+39 assets*) o cuáles, la interfaz que lo escribió y cuándo. Cada release publicada entre medias es
su tag como una píldora en la misma línea (*v1.5 · Published · 2d ago*), así que el registro dice qué
cambios entraron en cada release, y la píldora la abre. Las eliminaciones seguidas de la misma
interfaz el mismo día se pliegan en una entrada, una fecha se dice una vez por cada serie de filas que
la comparte (la hora exacta al pasar el cursor) y nada tiene color: sacar un activo es una decisión,
no un error. La banda dice cuántas entradas hay. El registro es el propio del kernel y nunca se edita;
el actor es la interfaz que lo escribió (`rest`, `cli`, `mcp`), no una persona, y una operación que
este build no conoce se muestra tal como se escribió. Solo se ven las diez filas más recientes hasta
*Show all*. Las cifras de una release son lo que congeló: *Assets* frente a la release anterior,
*Annotations*, su *Split* (las proporciones y la semilla) y su *Schema* con el VisionSet que la
construyó. Su rail contiene *Proof* (la comprobación de integridad de esta sesión, *Not
verified*, *Verifying*, *Intact*, *Problems found*, con **Verify** al lado, y el hash del manifiesto
con dos botones de icono, copiar y descargar), luego *Quality* y *Export*, abierto por defecto porque
es para lo que se abre una release, con el modelo, la receta y el botón con el estado de la tarea como
respuesta, abierto o plegado. Todo panel se pliega y, plegado, su banda dice su respuesta; un panel
que se abre abajo en una columna corta se desplaza a la vista una vez que creció.

**Ambos rails llevan un panel *Quality* plegado: el [reporte de calidad](quality.md), en
solo lectura** (`screens/dataset/Quality.tsx`). Plegado, su banda dice la respuesta del reporte como
un chip (*2 blocking*, *3 warnings*, *No problems found*). Abierto, lista los hallazgos bajo
*Blocking*, *Warnings* e *Info*: el mensaje de cada hallazgo, su remedio, a cuántas cosas se refiere
y si un control rechaza por él: *Refused until it is dealt with*, *Refused unless someone consents* o
*Reported only*. Un hallazgo sobre trabajo de lotes o etiquetas enlaza al Overview, donde se listan
los lotes; uno sobre el esquema o sus clases enlaza a Classes (solo en un borrador, ya que una
release está congelada y nada en ella se puede corregir). Un activo no tiene dirección propia en la
aplicación, así que ningún hallazgo enlaza a uno. El reporte de la working copy se lee con el resto
de la working copy, porque es solo metadatos; el de una release vuelve a leer cada blob, como hace
verify, así que espera a **Check** y dice *Not checked* hasta entonces. Solo alcance de release: lo
que perdería el formato de un modelo es la advertencia y el consentimiento propios del panel Export.
El panel no otorga consentimiento ni cambia nada; publicar y exportar conservan sus propios controles
y diálogos. El reporte de una working copy que no se pudo leer se dice con *Try again*; el de una
release, en rojo junto a **Check**, que vuelve a preguntar.

**Lo que vale la pena saber y no retiene nada es un glifo de advertencia junto a aquello de lo que
trata** ([`DESIGN.md`](../../DESIGN.md#warnings)): activos sin etiquetas y una clase que nadie
etiquetó, en sus cifras; un esquema al que pasaría una publicación, en *Releases*; un formato que
no puede contener todas las formas, junto a *Model*; recetas que no se pudieron leer, junto a
*Recipe*; activos que salieron del dataset desde una release, junto al título de su muro. Lo que
bloquea (un rechazo, un consentimiento, una descarga fallida) sigue siendo una frase bajo su fila.

**Publicar pide consentimiento cuando no se ha revisado trabajo abierto.** *Publish* en la barra del
proyecto abre un diálogo para el tag y una partición opcional. Si un lote abierto contiene trabajo
guardado que nadie terminó sobre activos que contiene el dataset, el rechazo
(`RELEASE_HAS_UNREVIEWED_WORK`) se responde en el mismo diálogo: dice cuántos activos en cuántos
lotes abiertos, lista los lotes que nombra el rechazo y ofrece una casilla, *Publish anyway,
freezing that work as it stands*. El botón dice *Publish anyway* y sigue desactivado hasta marcar la
casilla; solo entonces se envía de nuevo la solicitud con `allow_unreviewed: true`. Esa solicitud
consume el consentimiento, que nunca se recuerda, y ningún otro rechazo ofrece uno.
`RELEASE_HAS_DELETED_LABELS`, un miembro cuyas etiquetas eliminó un lote abierto, no ofrece casilla:
se lee como una frase de rechazo común en el diálogo.

**Los estados son chips** (`patterns/StateChip.tsx`, [`DESIGN.md`](../../DESIGN.md#states)): un fondo
teñido, un glifo que se llena a medida que la cosa se acerca a estar hecha (el anillo discontinuo de
lucide, un gráfico por cuartos, una marca de verificación, una señal) y la palabra; lo que significa
más allá de la palabra es una tarjeta al pasar el cursor o enfocar.

El historial es una línea de versiones, la más reciente arriba: el tag de cada versión está sobre la
línea como una píldora (*v1.2*; la de la working copy es un *Now* discontinuo), con la línea pasando
por detrás, y la píldora de la versión abierta se rellena con la tinta. A su lado, una línea cada
una: un chip de estado solo donde corresponde (el de la working copy, *Changed since v0.4*,
*Same as v0.4*, *Never published*, y el de una release que no pasó su verificación, *Failed check*), el
cambio que más importa con cuántos más (*Schema v3 → v4 +2 more*), la partición de la release como
una pequeña barra con sus tres proporciones (una pista discontinua si no hay) y su día; mientras está
abierta, la línea dice en cambio el tamaño de la versión. Un movimiento de esquema o de partición
tiene prioridad sobre un conteo, porque cambia con qué entrena un modelo; una release que no cambió
nada dice *No changes*. El segmento que entra a la working copy es discontinuo: nada por encima de la
release más reciente está congelado.

La versión abierta es una superficie suave solo detrás de sus palabras (nunca sobre la línea, que
conserva su propia columna para que el conector corra sin cortes) y se despliega en el lugar bajo su
línea: los conteos que ganó o perdió, el esquema que movió, su verificación cuando se ejecutó una en
esta sesión (*Intact*, o *Some files no longer match*) y su partición en tres columnas parejas
(*Train 60% · 35*) con lo que era cuando se movió (*Was 80/10/10*) y su semilla. El reporte de
partición de la release abierta da proporciones y conteos; la proporción solicitada se agrega donde
difiere (*70% asked*) y va sola, marcada como *asked*, cuando no hay otra. Cada una lleva un glifo de
información cuya tarjeta la explica en una línea (*Net change since v1.2*: *Added minus removed.*).
Los detalles quedan fuera del botón de la línea, así que sus glifos son paradas propias, y los de una
entrada plegada están inertes. El historial nunca inicia una verificación: lee la misma
verificación a pedido que ejecutan los datos de la release.

El color es el mapeo de estado y nada más. La línea, los nodos y cada cambio son neutros (un conteo
que subió no es un éxito y uno que bajó no es un error), y las particiones de un reparto son un neutro
en tres intensidades, porque una partición es un tipo, no un estado. Las diferencias son **netas**
(una release lleva conteos, no una membresía que un cliente pueda comparar), así que *+28 assets* es
cuánto más grande es la versión que la anterior, nunca una lista de qué activos ni de los lotes de
los que vinieron. La working copy no anota esquema ni partición, porque todavía no fijó ninguno; su
partición se elige al publicarla.

El muro de una release son sus imágenes **que aún están en el dataset** (el listado es el del trunk,
acotado por `release_id`), y el encabezado dice cuántas salieron desde entonces cuando los conteos
difieren. En la working copy, un punto marca una imagen que la release más reciente no tiene.

**Publish está en la barra del proyecto; Export, en la columna.** La acción de avance de la working
copy es **Publish** (con su icono, llamada *Publish release* para la tecnología de asistencia), el
único control relleno de la barra. La de una release es su sección *Export*, con el resto de sus
datos, así que la barra no dibuja nada para una release. El formulario de exportación (`ExportForm`,
un render prop) envuelve solo los datos de la release: un Export plegado mantiene montados su cuerpo
y su tarea, y abrir otra versión nunca vuelve a montar la columna ni el muro. `DatasetScreen` aún
recibe `tab`/`onTabChange` como las demás pantallas, así que ningún anfitrión tiene que cambiar; todo
nombre abre la working copy, y `analytics` cambia su muro a la vista Analytics.

**Analytics mide la versión abierta junto a las apariciones detrás de cada cifra**
(`screens/dataset/analytics/`). El cambio de vista es de
[navigation.md](ui/navigation.md#inside-a-project); la vista se describe en
[Analítica del dataset](analytics.md#the-browser-view).

**Una receta se elige, se escribe y se edita donde se usa: en la exportación de una release.** Una
receta es un recurso con nombre del proyecto (sin estado, sin `allowed_actions`, toda escritura
incondicional, `docs/content/preprocessing.md`) y existe para una exportación, así que no se guarda
junto a las versiones. El *Recipe* de la sección Export es un selector: primero *No recipe* y luego
las recetas del proyecto por nombre; lo que hace cada una, el modelo del que vinieron sus
sugerencias y la última exportación que la ejecutó son su tarjeta junto a la opción resaltada. El
"+" junto a la etiqueta del campo escribe una nueva. Una vez elegida una receta, lo que hace es una
línea bajo el selector, con *Edit recipe* y *Delete* tras el "⋯" del final
(`screens/dataset/RecipeChoice.tsx`). Escribir y editar abren la receta en un modal sobre la página
(`screens/dataset/recipe/RecipeDialog.tsx`); una receta guardada ahí es la que ejecuta la
exportación, y una eliminada vuelve a *No recipe*. Escape, el botón de cerrar o una pulsación fuera
lo cierran, y al cerrar se le pregunta al modal si su borrador tiene trabajo sin guardar
(`RecipeEditorHandle`, consultado en ese momento, nunca reflejado en la página) y, si lo tiene,
pregunta primero *Discard changes to yolo-640?* (*Keep editing* deja todo como estaba).

**El editor de recetas usa una sola página.** El encabezado dice *New recipe* o *Edit recipe*, con
*Name* y *Model* debajo. Los ajustes editables y la vista previa están lado a lado. Por debajo de un
ancho de modal de 40 rem, la vista previa pasa bajo los ajustes y ambos se desplazan juntos. En el
diseño más ancho, el panel de ajustes se desplaza por separado y mantiene visible la barra
inferior. El modal nunca es más ancho que la ventana menos 2 rem; nada en él termina más allá de su
borde derecho, ninguna opción de un grupo de alternancia es más angosta que su etiqueta y los
interruptores de aumento terminan en un mismo borde. jsdom no puede medir eso, así que lo hace
`frontend/app/e2e/dataset.spec.ts`, en Chromium a 1440 y 390 px.

La barra inferior ofrece *Cancel* y *Create recipe* o *Save changes*. La acción de guardar se habilita
cuando el borrador cambia y pasa la validación. Enter en un campo envía el borrador. Escape, el botón
de cerrar, *Cancel* y una pulsación fuera del modal usan el mismo flujo de cierre y preguntan antes
de descartar cambios sin guardar.

**El primer problema de la página, de arriba abajo, retiene el guardado.** Se dice una vez, junto a
los botones (dos líneas como máximo, a la altura de los botones, así que un problema nunca mueve la
barra) en el color destructivo (*Width is a whole number from 32 to 8192.*); el campo del que trata
tiene `aria-invalid` y apunta a él (`aria-describedby`). Primero va el nombre, luego el tamaño y luego
los límites del aumento. Aquello por lo que se rechazó el último guardado se dice en el mismo lugar,
hasta que cambie el borrador. Para una receta que ejecutó una exportación, la franja tiene una línea
*Used by* (*The v0.5 YOLO11 export and 2 earlier*) leída de su `used_by`, con la etiqueta de catálogo
del destino o, para una exportación que nombró un formato, el formato. El formulario de exportación
vuelve a leer las recetas cuando una exportación con una de ellas tiene éxito, así que la línea está
al día cuando se vuelve a abrir la receta. La coincidencia es por nombre, así que la línea sigue las
salvedades que declara [preprocessing.md](preprocessing.md#which-exports-ran-a-recipe).

**Cada control que no aplica se queda donde está**, atenuado y desactivado en el control mismo (el
tamaño con *Original*, las variantes sin nada activado), así que ningún navegador admite una
pulsación de tecla en él.

*Name* es un campo monoespaciado que dice *Suggested* dentro mientras el nombre se sugiere a partir de
las elecciones (`yolo11-640-aug2`), hasta que alguien escribe. *Model* es el selector agrupado de la
sección Export (`patterns/ExportTargetSelect.tsx`) en su forma `compact` (una línea, solo el nombre
del modelo), opcional, con *Any model* como primera opción de la lista, que lo borra. En esa forma,
las opciones de la lista también son solo los nombres: lo que recibe un modelo, y el formato que
escribe, es una tarjeta junto a la opción que resalta el puntero o el teclado. La primera tarjeta
espera 400 ms y las siguientes siguen el resaltado de inmediato y sin movimiento, como los tooltips,
así que recorrer la lista no es un parpadeo de tarjetas; un lector de pantalla oye las tareas con la
opción, y un Escape cierra la lista, tarjeta incluida. Lo que recibe el modelo elegido y cómo entrena
(*classify · detect · segment*, luego *Letterboxes to 640 on its own.* cuando `trainer_resizes` está
activado, o si no *Trains with letterbox at 640.*, o el formato que escribe) está tras un glifo de
información junto a la etiqueta *Model*; el título de la tarjeta son las tareas, no el nombre, porque
el selector ya muestra el nombre. Una receta nueva empieza con el modelo con el que el proyecto
exportó por última vez una receta, cuando existe. Elegir un modelo preselecciona el tamaño a partir
de sus sugerencias: `recommended_strategy` como ajuste y `recommended_size` en el ancho y el alto.
Las sugerencias se leen de la respuesta HTTP; nada en el navegador calcula un tamaño. **Cambiar el
modelo reescribe la sugerencia solo en los campos en los que nadie ha escrito**, así que un tamaño
elegido a propósito sobrevive a un cambio de modelo (`recipeDraft.ts`, `touched`).

**Los controles.** *Resize* (cada imagen, cada partición) es el ajuste como cinco tarjetas que
dibujan lo que hacen (`FitArt`, `art.tsx`): una fotografía ancha que se encuentra con el marco del
tamaño de abajo, reducida con el resto rayado como relleno para Letterbox, deformada para llenarlo
para Stretch, ampliada más allá del marco para Fill, dibujada bastante más allá por todos los lados a
su propio tamaño para Crop, sin marco para Original. Son un grupo de alternancia (radios, con flechas
entre ellos), cinco por fila, o tres donde la columna es angosta. Lo que hace el ajuste elegido está
tras el glifo de información junto a *Fit* y es la descripción del grupo para un lector de pantalla;
las líneas de los dos ajustes que recortan dicen que las etiquetas cortadas en su mayor parte se
descartan. Debajo, el ancho y el alto como campos numéricos en píxeles y los tamaños comunes (320 a
1280) como segundo grupo de alternancia. El relleno no se pregunta: un letterbox o un recorte
conserva el gris que tiene la receta (114 en una nueva). *Augment* (solo imágenes de entrenamiento) es
**una fila por cada operación que lista el catálogo del servidor** (`GET /augmentation-operations`,
leído una vez por sesión), en su orden (hoy *Flip*, *Brightness* (brillo y contraste) y *Rotate*
(cuartos de vuelta)), cada una con su icono de lucide, su nombre, un glifo de información y **su
interruptor al final de la fila**, para que lo activado se lea por un mismo borde. El cliente solo
guarda palabras por operación (`recipe/words.ts`); lo que la operación hace a las etiquetas y su
familia son del catálogo, y una operación para la que el cliente no tiene palabras igual recibe una
fila, bajo su propio ID, con un icono según su familia y una tarjeta de información sin dibujo. Lo
que hace un paso se dice una vez, en su tarjeta de información (`ArtTip`): lo dibuja (original →
resultado; el brillo como un resultado más oscuro y otro más claro, tan separados como su magnitud),
lo titula con la respuesta (*Mirrors left to right*), dice el resto en una línea y, debajo, la familia
y la versión registrada; un lector de pantalla oye las mismas palabras como descripción del
interruptor. Los parámetros de un paso se dibujan según lo que declara su versión registrada y se
abren dentro de su fila mientras el interruptor está activado (por altura, 220 ms, ease-out fuerte, y
se cierran de vuelta): un control deslizante para un número acotado por ambos lados, con su límite
inferior abierto un paso hacia dentro y su valor en un chip al final de la fila (la magnitud de
Brightness va de ±5 a ±50 %); un campo numérico para un número que no lo está; un interruptor para
un valor booleano. Un parámetro que la operación nunca lee (`inert`, como la magnitud de Flip y de
Rotate) no se dibuja. Un paso conserva la versión y los parámetros con los que se guardó, así que
una receta abierta y guardada sin editar devuelve lo que era. **Con una release y un modelo, una
operación que el resolvedor rechaza ahí se queda en la página, atenuada, con la razón del resolvedor
debajo** (una frase simple por código de razón, que nombra la geometría y las clases de las que
trata (tres, luego *+N more*), y la frase propia del resolvedor para un código para el que el
cliente no tiene palabras) y con su interruptor desactivado mientras está apagado (uno ya activado
aún se puede apagar); una condición que agrega el resolvedor es un glifo de advertencia junto al
nombre. El estado nunca es solo color: la razón es texto en la fila, y la descripción del
interruptor la contiene (o la condición), así que un lector de pantalla oye el porqué con el
interruptor. Un interruptor desactivado sale del orden de tabulación, así que el teclado lo pasa por
alto. Los veredictos son del servidor (`POST /releases/{id}/recipe-assessment`, una consulta con
todas las operaciones activadas para las filas apagadas, y la del propio borrador para las filas
encendidas), y se vuelven a pedir cuando cambia el modelo; el cliente no emite ninguno. El modelo es
el propio de la receta o, si no, el que eligió la exportación. Por último, las variantes por imagen
de entrenamiento, una elección de una a ocho, con un glifo de información cuya tarjeta dibuja las
tres particiones, donde la pila de la de entrenamiento crece una tarjeta por variante, y dice que
las variantes se escriben solo para la partición de entrenamiento. Activar el primer aumento fija
una variante y apagar el último la borra, que son las dos reglas cruzadas propias de la
especificación; todos los demás límites del cuerpo de la solicitud se dicen junto al guardado y lo
retienen. Esos límites son la forma del cuerpo, no una regla del kernel que el cliente replique: el
servidor igual responde 422 a un cuerpo que el formulario no construyó.

**Un preajuste y un balance.** Sobre el ajuste, *Start from a preset* es un selector sobre el catálogo
de preajustes del servidor (`GET /recipe-presets`, leído una vez por sesión; ausente hasta que carga,
y una lectura fallida no cuesta nada más): cada opción es el título del preajuste, lo que hace y las
tareas para las que sirve. Nada se aplica hasta elegir uno; elegirlo reemplaza los aumentos y las
variantes del borrador con los del preajuste y conserva el nombre, el modelo, el redimensionado y el
balance, y la línea bajo el selector dice entonces que el borrador partió de él y es de la persona
para editarlo y guardarlo. Bajo los aumentos, *Balance* (solo imágenes de entrenamiento) es un grupo
de alternancia, *Off* por defecto (el balanceo nunca es automático), luego *Uniform* y
*Class targets*. *Class targets* lista las clases de la versión del esquema de la release (si no, la
más reciente del proyecto), cada una con un objetivo numérico donde un campo vacío no nombra ningún
objetivo, y cualquiera de las dos políticas admite un *Max variants* opcional. Una regla que el cuerpo
de la solicitud rompería (balanceo sin aumento, ningún objetivo de clase, un número menor que 1) se
dice junto al guardado y lo retiene (`recipeDraft.ts`), y una receta guardada con un balance se lee de
vuelta en los mismos campos.

**Qué producen.** El panel derecho es una vista previa y, cuando el diálogo se abrió desde la
exportación de una release, los conteos de esa release. La vista previa es el renderizado propio del
servidor (`POST /projects/{id}/preprocessing-preview`) de la primera imagen de entrenamiento de la
release a través del borrador, pedido una vez que el borrador lleva 300 ms quieto, con *Original* y
*Variant 1…n* para elegir mientras las variantes están activadas, e *Image 1…4* cuando la release
tiene más de una imagen de entrenamiento. Cada imagen y variante es una de las semillas propias de la
exportación: *As exported* muestra la variante `k` de esa imagen exactamente como la dibuja la
exportación, con sus valores muestreados por paso, las etiquetas que un paso cortó, redujo u ocultó, y
una clave atenuada (`recipe … · image … · variant k`) que coincide con el plan que registra el reporte
de exportación. *Full strength* muestra cada paso con su intensidad declarada y dice que es una
ilustración que ninguna exportación escribe. Una imagen reducida al límite de 512 píxeles dice el
tamaño al que se muestra y el tamaño que escribe la exportación, y un borrador que la exportación del
modelo elegido rechazaría lo dice junto a la imagen. Es opcional: sin release, con una release sin
partición, con un borrador que aún no se puede enviar o con un renderizado que el servidor rechazó, el
panel dibuja en cambio el ajuste (la opción bajo el puntero o el foco antes de elegirla) sobre un
escenario cuya leyenda es lo que hace el ajuste dibujado, dice el rechazo discretamente en prosa
atenuada, y el guardado nunca queda retenido por ello. La imagen es un activo del proyecto a través
de la receta sola; los conteos son la exportación, después de que su formato acota lo que contiene.
Los conteos (*For v1.0 · YOLO11*) son la evaluación de receta del servidor sobre el borrador ya
estable para ese modelo (`POST /releases/{id}/recipe-assessment`): imágenes de entrenamiento, las
variantes agregadas, validación y prueba declaradas sin cambios, las imágenes escritas y las
etiquetas que un redimensionado con recorte descarta o recorta cuando lo hace. Una release sin
partición da un solo conteo, declarado como tal; un borrador que una exportación rechazaría dice ese
rechazo en prosa en vez de conteos. Sin modelo, aquí o en la exportación, el panel pide uno en lugar
de adivinar lo que escribe un formato. Para un borrador con balance, a los conteos les sigue lo que
planea el balance (*N variants for M train images* y una tabla con las etiquetas de entrenamiento de
cada clase antes y después, con su objetivo), la rechace o no la exportación; una clase con objetivo y
sin etiqueta de entrenamiento dice *no train label to copy*, y una que el plan deja corta dice
*below target*. Una clase puede subir sin un objetivo, porque una variante copia todas las etiquetas
de su imagen. Abierto sin release, el panel solo muestra el dibujo. La receta sigue siendo del
proyecto en cualquier caso.

Guardar es crear para una receta nueva y un `PUT` de reemplazo completo en el nombre guardado para una
que existe; `PREPROCESSING_RECIPE_NAME_TAKEN` y cualquier otro rechazo se muestran con el vocabulario
junto al guardado. El éxito es una vista propia (*yolo-640 is ready*, o *Changes to yolo-640 are
saved*, con lo que hace la receta) con *Done* y *Keep editing*. Eliminar pregunta primero: solo se va
la receta, y una exportación ya ejecutada conserva su propia copia; un rechazo como
`PREPROCESSING_RECIPE_NOT_FOUND` es prosa en el diálogo. La exportación envía el nombre elegido como
`recipe=`, y nada para *No recipe*; una lectura de recetas que falló se dice, y la exportación se
ejecuta sin ninguna. Los dos 409 que puede responder una exportación
(`AUGMENTATION_REQUIRES_SPLIT`, `PREPROCESSING_STEP_UNSUPPORTED_GEOMETRY`) son rechazos, nunca
consentimientos: prosa con el remedio y sin casilla.

**El trunk es una cuadrícula de imágenes, que se miran una a la vez.** Cada activo promovido es un
mosaico (la imagen, con cuántas etiquetas lleva y su número de fotograma sobre el pie, ambos leídos
del propio listado), cuarenta y ocho por página, en orden de promoción. La cuadrícula es un listbox,
como el panel deslizante Images: una pulsación selecciona un mosaico, las flechas mueven la selección por mosaico
y por fila (pasando de página en su borde), Enter pone la imagen en foco y Escape retrocede. Sobre un
botón del detalle, Enter presiona ese botón. La imagen seleccionada se abre junto al muro **en el
detalle propio de la sección Assets** (`screens/images/ImageDetail.tsx`), con el mismo recuadro,
encabezado, flechas y modo de foco, así que una imagen se lee igual dondequiera que se abra, y lo que
solo tiene un miembro entra por sus dos aberturas (`screens/dataset/Member.tsx`): sus etiquetas
dibujadas sobre la imagen con las formas y colores propios del editor de anotaciones, exactamente en
el marco de la imagen, con *Hide* y *Show*; y bajo los datos propios de la imagen, lo que hay en ella
contado por clase, su procedencia (quién hizo las etiquetas y con qué modelos) y las releases que la
contienen. Las etiquetas se leen a través del dataset
(`GET /datasets/{id}/assets/{asset_id}/annotations`) y no a través de una tarea, porque un miembro del
trunk no lleva ID de tarea y una etiqueta sobrevive al trabajo que la produjo. Es un visor: la única
escritura que ofrece es la eliminación (solo en la working copy, ya que una release contiene lo que
congeló), mediante una confirmación, porque corregir una etiqueta es tarea de un lote de corrección.

**La verificación es a pedido.** `verify` vuelve a leer y a calcular el hash de cada blob que nombra
el manifiesto (`BlobStore.exists` es `is_file()` sobre una ruta *nombrada por* el hash y no prueba
nada), así que no es algo que se ejecute porque se renderizó una lista. Un manifiesto roto se reporta
por separado: el servicio se detiene con `checked: 0`, así que cualquier otra cifra sería sobre un
documento que no es el que nombra su hash.

**Una release que el esquema activo ya no describe se rechaza con sus clases.** Publicar revalida
cada anotación del trunk contra el esquema activo, y el 409
`RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA` lleva los conteos por clase en `detail.blockers`, la misma
forma `ClassCount` que lee el diálogo de huérfanas del editor de esquemas. El diálogo de publicación
los muestra bajo la frase, una línea por clase, y dice qué hacer: corregir esas etiquetas en un lote
nuevo, quitar los fotogramas o publicar una versión que vuelva a describir las clases.

**Las fracciones de la partición se comparan a la manera del kernel.** `0.7 + 0.15 + 0.15` no es
`1.0` en coma flotante binaria, y el kernel usa `math.isclose(abs_tol=1e-9)`; una verificación más
estricta en el navegador rechazaría una receta que la API acepta.

**`allow_lossy` es la tercera palabra de control**, y aquí es donde vive. `confirm=` protege contra
destruir datos, `allow_destructive=` protege contra estrechar un contrato, y esta protege contra
emitir una **copia incompleta de algo que sigue intacto**. El kernel nunca captura las tres juntas, y
la UI tampoco: tres diálogos, tres preguntas.

**Una exportación se dirige a un modelo de destino, nunca a un formato.** El primer control de la
sección es *Model*: el catálogo que responde `GET /export-targets`, agrupado bajo *Ultralytics YOLO*,
*Community YOLO* y *Other formats*, con las opciones solo como nombres en el tamaño de control de la
aplicación, y lo que recibe cada modelo (las tareas que acepta o, para un formato sin vocabulario de
tareas, las geometrías que contiene) en una tarjeta junto a la resaltada. La elección se envía como
`target=`; resolver el formato le corresponde al servidor. Una familia para la que el build no tiene
encabezado cae bajo *Other formats* en vez de salir de la lista.

`GET /releases/{id}/export-compatibility` respondería la pregunta sobre la pérdida antes de intentar
nada; el diálogo no lo llama. El consentimiento aquí tiene forma de intento: intentar → leer
`LOSSY_EXPORT_NOT_CONSENTED` del 409 → preguntar → reintentar con la opción. El 409 lleva el reporte
de compatibilidad como `detail.compatibility`, evaluado para el destino elegido, y el aviso de
consentimiento lo lee dos veces: una frase que nombra el destino, lo que acepta y cuánto de esta
release descartaría o degradaría (*YOLOv10 accepts boxes only — 1,204 polygons would be dropped.*),
seguida de los activos que quedan fuera por completo, que ninguna fila de clase cuenta: una frase por
cada modalidad que el formato no puede escribir (`dropped_modalities`) y una para los sin tag
(`untagged_assets`): *12 assets carry no tag and would be left out.* La pregunta toma el foco y se
desplaza a la vista. Las clases perdidas siguen al botón, plegadas pasadas tres filas o con aumentos.
`FormatOut.lossy`, leído a través del formato del destino, hace la pregunta predecible de antemano,
porque el carácter con pérdida lo declara el **formato**: un formato solo de cajas delimitadoras
pierde un polígono, contenga o no uno el dataset de hoy.

### Descargas, y el cuarto caso de un mismo hallazgo

`<a href download>` no envía ningún encabezado `Authorization`, exactamente igual que
`<img src>`. Por eso un archivo de exportación y un manifiesto se obtienen con el cliente tipado y
se guardan con `saveBlob`: una URL de objeto, un ancla, `a.click()` y una revocación en el
siguiente tick. `a.click()` en lugar de un evento sintetizado: un `MouseEvent` construido por script
no es activación del usuario, y un navegador puede rechazar la descarga sin más.

### La página de anotación

Donde el motor de M4 se encuentra con la API de M3. Tres hallazgos le dieron forma.

**`next_pending_assets` es una cola de trabajo, no un medio de navegación.** La forma obvia de
construir `‹ filename n/m ›` es `GET /jobs/{id}/next?n=<count>`; es incorrecta, porque esa ruta
entrega activos **pendientes**, así que la lista se encoge a medida que el usuario trabaja, `n/m`
retrocede bajo sus ojos y no se puede volver a un activo ya anotado. La lista estable es el listado
de activos del lote filtrado a esta tarea: `BatchAssetOut` lleva `job_id` y `progress`, justo el par
que necesita la navegación.

**El esquema es la versión fijada del lote, nunca la activa del proyecto.** La aprobación fija la
versión activa, y esta solo se mueve mediante un `repin` explícito. Un editor validado contra un
esquema más nuevo ofrecería clases que la API luego rechaza, y el rechazo sería correcto aunque la
pantalla pareciera rota. La página recorre tarea → lote → *esa versión*.

**Guardar es una diferencia contra lo que el servidor contiene, y la respuesta se conserva.** El
editor de anotaciones genera ID en el cliente y el kernel genera los suyos (#40 rechazó un
`rebaseAnnotationId` por este motivo). Un guardado calcula lo creado / actualizado / eliminado
contra el registro que la página tiene del servidor y envía hasta tres llamadas de todo o nada,
**primero las eliminaciones**, de modo que un fallo deje el documento más pequeño a partir del cual
se puede construir un reintento. El kernel responde a cada una con las filas que almacenó, en el
orden en que se enviaron, y esa respuesta se vuelve el registro de la página (`settledSave`): las
filas almacenadas, y con cuál de sus propios ID conoce el servidor cada ID local. **Un guardado
nunca reescribe el documento en sí**: el siguiente plan lee a través de ese mapa una forma creada
aquí, así que se dirige al ID del servidor mientras la forma, su historial de deshacer y su
selección conservan los propios.

#### Guardado

**La página guarda sola.** Una vez que el documento lleva 1.2s sin cambios, se envía todo lo que
difiera del servidor. Navegar guarda primero y de inmediato (`‹`, Next, la galería, volver y los
movimientos de la revisión lo esperan), y `⌘S` guarda ya. No hay botón Save: el estado de guardado
de la barra indica en qué está el trabajo (`Edited`, `Saving`, `All saved`, o `Not saved` tras un
rechazo), y el rechazo en sí es una oración en la columna de avisos del escenario. Un fotograma de
solo lectura nunca guarda; allí no es posible ningún estado con cambios pendientes.

Esto reemplaza una política documentada de *no autosave*, cuyos tres motivos tienen ahora cada uno
una respuesta en lugar de descartarse:

1. **Antes, a un guardado le seguía una reconstrucción.** La página volvía a consultar después de
   cada guardado para conocer los ID del kernel y reconstruía el documento desde la respuesta, así
   que un guardado temporizado lo habría reconstruido bajo el cursor, habría soltado un arrastre,
   deshecho todo lo dibujado mientras el guardado estaba en curso y vaciado el historial de deshacer
   cada pocos segundos. Ahora un `FrameSession` por fotograma abierto (`frameSession.ts`) construye
   el documento **una sola vez**, a partir de la primera lectura, y conserva la propia respuesta del
   kernel a cada guardado como su registro del servidor. Una lectura posterior solo se toma en
   cuenta cuando llega mientras no hay nada que perder (sin trabajo sin guardar, sin guardado en
   curso, sin nada en progreso en el canvas), que es también como se corrige una lectura en caché
   desactualizada cuando se reabre un fotograma. Una lectura que llega mientras alguien trabaja se
   deja: lo que la página escribe es una diferencia contra lo que sabe que el servidor contiene, así
   que una fila que añadió otra persona nunca se elimina desde aquí.
2. **Cada llamada es de todo o nada, y un rechazo indica un índice.** Por eso un guardado
   automático nunca se dispara a mitad de un gesto (ni durante un arrastre, ni mientras se colocan
   los puntos de un polígono, pues el canvas informa de un gesto en curso con `onGestureChange`, ni
   mientras una sugerencia espera ser aceptada), y los guardados van de uno en uno, cada uno
   planificado contra lo que dejó el anterior. Un guardado automático rechazado **no se reintenta
   con un temporizador**: espera a que el documento cambie, así que el rechazo en pantalla trata
   sobre el trabajo recién hecho, una sola vez.
3. **"Lo olvidé" y "cerré la pestaña"** siguen cubiertos como antes: navegar guarda primero, y el
   control de `beforeunload` retiene la pestaña mientras haya algo sin guardar *o un guardado siga
   en curso*.

#### La revisión es un flujo, no una arista exclusiva de la API

`annotated → review_pending → accepted | annotated` son tres aristas legales de
`ASSET_PROGRESS_TRANSITIONS`, y hasta ahora el navegador no ofrecía **ninguna**. El estado "In
review" solo se podía poblar por la API o MCP, y `accepted`, el único estado que registra que una
persona revisó el trabajo, era inalcanzable con cualquier secuencia de clics.

La revisión de la tarea en el editor lleva las tres, como movimientos en el mosaico de un fotograma,
cada uno tomado de las propias `allowed_actions` del fotograma (la barra y el encabezado del editor
no llevan ninguna):

- **Submit for review** en un fotograma `annotated` (`submit_for_review`);
- **Return to annotator** en uno en revisión (`return_to_annotator`): nombrado por el acto y no por
  la arista que recorre, la misma decisión que toma `capabilities.py`: "back to annotated" describe
  la tabla, "return to annotator" describe lo que se está haciendo;
- **Accept** en uno en revisión (`accept`), que es el único origen que tiene esa arista. Ofrecer
  Accept en un fotograma `annotated`, como hacía antes la barra del editor, era ofrecer un rechazo,
  y uno silencioso.

**Hay una pantalla, no dos.** Qué controles aparecen depende del estado del fotograma, así que el
anotador y el revisor ven la misma página con el aspecto de aquello que está mirando. Es deliberado:
el producto no tiene una identidad de anotador a la que asignar trabajo, así que "revisor" es algo
que alguien está *haciendo*, no algo que alguien *es*.

Un fotograma enviado a revisión **no admite escrituras** (`review_pending` queda fuera de
`WRITABLE_PROGRESS`), así que la página es de solo lectura y su banner nombra el control que lo
deshace, que está en la misma barra de herramientas. `accepted` no tiene ninguna salida, por eso
corregir trabajo aceptado requiere un lote de corrección y no un movimiento de progreso, y el
banner dice eso en su lugar.

**El progreso de la tarea lee fotogramas *resueltos*, no el conteo de `annotated`**: el total menos
`outstandingWork`, que es el complemento de `SETTLED_PROGRESS`. Un indicador que solo contara
`annotated` iría *hacia atrás* cuando se acepta un fotograma, que es lo único que un indicador de
progreso nunca debe hacer. Tenía ese error, y nunca se manifestó porque nada podía producir
`accepted`; la ejecución del ciclo contra el servidor real lo detectó en cuanto llegaron los
movimientos de revisión, con 3 de 3 convirtiéndose en 2 de 3. La conjetura sin revisar de un modelo
se excluye del conteo igual que `unannotated`, por el mismo motivo: nadie ha tomado aún una decisión
sobre el fotograma. También se excluye un fotograma que espera revisión, que sigue siendo trabajo
que alguien le debe.

#### Solo lectura es un modo, no un accidente

El editor se abre como **visor** siempre que el fotograma que muestra no declare `annotate`, lo que
el kernel deriva de las tres dimensiones a la vez: el lote debe estar `in_annotation`, la tarea
debe estar en `OPEN_JOB_STATES` *y* el progreso del fotograma debe estar en `WRITABLE_PROGRESS`.
Una pregunta, tres causas.

**Y es una transición, no solo una forma de abrir** (#439). Al pulsar `Finish job` se cierra la
tarea bajo una ventana que ya está abierta, así que el workspace cambia a visor *en el lugar*:
misma página, sin navegación, sin recarga, en cada fotograma de la tarea y no solo en el último.
Nada en la página calcula eso: la mutación invalida las declaraciones de los fotogramas y la
respuesta de la API ha cambiado, porque `asset_actions` lee el estado de la tarea. Antes de #439 no
cambiaba, y la página seguía siendo un editor activo sobre un trabajo que acababan de decirle que
había terminado.

Antes de esto no tenía tal noción. `batchState` llegaba a la página y solo lo consumían los dos
efectos de inicio automático, así que un lote `completed` abría un editor totalmente activo: el
canvas dibujaba, la paleta activaba herramientas, el panel eliminaba objetos y el primer Save
mostraba `BATCH_NOT_IN_ANNOTATION` como un distintivo en bruto, con la navegación bloqueada mientras
hubiera cambios, porque moverse entre fotogramas guarda primero. La única salida era deshacer tu
propio trabajo.

Cómo se ve un visor:

- un banner en la parte superior que dice que es solo para ver, y **por qué**. Un lote cerrado y un
  fotograma resuelto son causas distintas con remedios distintos, así que reciben oraciones
  distintas; la del lote cerrado nombra el lote de corrección, porque la corrección solo hacia
  adelante es la respuesta a "entonces, ¿cómo arreglo esto?".
- `readOnly` en el propio `AnnotatorCanvas`, que es donde debe vivir la garantía: la entrada del
  puntero va directamente a la máquina de interacción, así que una barra de herramientas en gris
  igual permitiría que un arrastre dibujara una caja. Una **pulsación primaria no hace nada** y una
  tecla solo se ejecuta si se resuelve a una acción del *host*. Desplazar la vista, el zoom con la
  rueda, `mod+0`, el paso del cursor y el cursor siguen activos: un modo de solo lectura en el que
  no puedes moverte es una captura de pantalla.
- la paleta de herramientas oculta por completo (cada control en ella elige una herramienta de
  dibujo), y sin las escrituras del panel lateral: sin eliminar, sin reasignar clases, sin alternar
  tags. **Los controles de visibilidad se quedan**, porque ocultar es una decisión de la vista para
  la que el documento no tiene ningún campo.
- Save, Skip y Accept deshabilitados, cada uno por su propia declaración y no por el modo.

El panel del lote dice lo mismo una pantalla antes: una tarea terminada muestra *Done* en lugar de
ofrecer *Open* hacia el editor.

**Ver nunca inicia un lote.** Un mosaico de un lote `approved` abre el fotograma o escaneo en solo
lectura (nada en ese lote declara `annotate`), y la página no envía ninguna transición al montarse.
El banner lleva **Start annotating** mientras el lote declare `start`: envía
`POST /batches/{id}/start` y, cuando la tarea releída declara `start`, la página toma la tarea
(`POST /jobs/{id}/start`) y se convierte en el editor en el lugar, sin recarga. Un inicio rechazado
se dice en la columna de avisos del editor y la página sigue siendo un visor. Si el lote ya se había
iniciado en otra parte, el `INVALID_TRANSITION` no se muestra: la página vuelve a leer el lote y la
tarea, así que la tarea se toma igual que se habría tomado. Dentro de un lote que ya está
`in_annotation`, abrir una tarea `pending` sigue tomándola, como antes.

#### Añadir una clase donde la versión fijada no puede moverse

La cadena de añadir clase antes era guardar → publicar → volver a fijar, ejecutando el tercer paso
sin condiciones. `REPINNABLE_STATES` excluye `completed`, así que en un lote resuelto la versión se
publicaba y luego la fijación se rechazaba: una versión nueva en el proyecto, un lote todavía
juzgado contra la anterior y un error sobre un paso que nadie pidió.

Publicar una versión aditiva ahora mueve la versión fijada de cada lote abierto dentro de la propia
transacción del kernel, así que un lote completado simplemente no es uno de ellos: no queda una
segunda solicitud que rechazar. Lo que queda es **decirlo antes de pulsar**: la página lee la
declaración `repin` del lote antes de publicar nada; cuando no está, el diálogo dice que el lote
conservará su versión actual, que la versión se publica de todos modos y que un lote de corrección
aprobado de ahora en adelante la fijará, y el botón dice **Publish without re-pinning**. Dos actos,
dos palabras, y el usuario lee cuál está por realizar en lugar de enterarse por un rechazo.

#### Revertir una omisión es una acción, nunca un efecto secundario de dibujar

`progress_after_annotating` nunca mueve un activo hacia o desde `skipped`, porque esa es una
decisión de una persona y dibujar una caja no contradice una decisión. La regla es correcta, y hasta
#187 el navegador simplemente nunca ofrecía la única salida que permite
`ASSET_PROGRESS_TRANSITIONS`, así que un usuario podía etiquetar un activo omitido, ver que el
guardado tenía éxito y perder el trabajo en la promoción, ya que `PROMOTABLE_PROGRESS` excluye
`skipped`.

**El kernel ahora rechaza esa escritura de plano**, así que la pérdida silenciosa es inalcanzable y
no meramente algo que no se ofrece: `WRITABLE_PROGRESS` controla las tres escrituras de anotaciones
y un activo omitido responde `AssetNotWritable` (409 `ASSET_NOT_WRITABLE`); consulta
[jobs.md](jobs.md). Todo lo que sigue se mantiene y ahora es el camino *correcto* y no la única
protección: primero Include again, luego etiquetar. Las `allowed_actions` del activo del lote
declaran `annotate` exactamente cuando la escritura se aceptará, así que la página lee eso en vez
de derivarlo.

La página cierra esa brecha con el movimiento **explícito** en lugar de uno implícito. El progreso
del propio activo es la primera línea de su tarjeta de información, y el aviso de un activo
excluido (omitido) lleva **Include again**, que envía `unannotated` y se queda en el activo:
revertir no avanza, porque acabas de volver a él. Excluir ocurre en la revisión de la tarea, donde
tampoco avanza: un fotograma se excluye mientras sus vecinos están a la vista. Se rechazó hacerlo
automáticamente al guardar: sobrescribiría una decisión registrada sin preguntar, y aquí una
decisión es la acción de alguien, del mismo modo que lo son `confirm=`, `allow_destructive=` y
`allow_lossy` una capa más abajo. También se rechazó un aviso modal: un modal en medio del ciclo de
anotación interrumpe el único gesto para el que existe la página, y deja a un usuario que solo
quiere incluir de nuevo el fotograma sin nada que pulsar. En lo que la lectura automática acertaba
es en que `Save` nunca debe parecer inerte; no lo parece, porque un aviso junto al canvas dice por
qué el contador no se movió.

#### `?` abre un panel deslizante construido desde la tabla de asignaciones, no desde una copia de ella

La página antes pasaba `onHostAction={(name) => name === TOGGLE_HELP}`. Devolver `true` significa
que *el host manejó esta acción*, así que pulsar `?` (una asignación real en
`core/input/bindings.ts`) se consumía y luego se descartaba: el usuario no obtenía nada, y al motor
se le había dicho que la solicitud se atendió, así que nada más podía tomarla (#189). Una acción de
host sin manejar ahora devuelve `false`, que es para lo que sirve ese valor.

`ShortcutSheet` recibe un `Registry` y muestra lo que haya en él. Es el mismo mapa contra el que el
canvas resuelve las pulsaciones, porque ambos llaman a **`defaultRegistry(schema, overrides)`**, una
única forma exportada de la combinación, añadida para que los dos llamadores no puedan divergir.
Elimina una asignación y desaparece una fila; añade una clase al esquema y aparece un dígito. Ambas
cosas se prueban con pruebas de mutación, que es la verificación que el `HelpModal.tsx` escrito a
mano de v1 nunca tuvo.

El texto en inglés no se deriva: el `kind` de una acción es un discriminante, así que un
`Record<ActionKind, …>` lo convierte en una oración, y un undécimo tipo de acción no compila en
lugar de mostrar una fila en blanco. Las acciones de host permanecen abiertas (el core no enumera
ninguna capacidad), así que un nombre desconocido se muestra tal cual. `mod+c` / `mod+v` figuraban
como **deliberadamente sin asignar** hasta que #123 las reclamó; ahora son filas normales, y el
lugar que contenía la nota lleva el dato que pasó a ser el sorprendente: dentro de un campo de
texto, las dos combinaciones siguen siendo del navegador.

**Accept** llama al endpoint de progreso existente con `accepted` y solo está habilitado donde
`ASSET_PROGRESS_TRANSITIONS` permite el movimiento: ofrecerlo en un activo sin tocar sería ofrecer
un rechazo. **No** se relaja para cubrir un activo omitido: la forma de llegar a `annotated` desde
`skipped` es incluir de nuevo el fotograma y anotar, que es lo que dice la máquina. El zoom
`−`/`%`/`+` y el ajuste accionan la nueva referencia `viewRef` de `AnnotatorCanvas`, cuyo `fit` es
la misma implementación a la que llega `mod+0`, por eso esa combinación sigue interceptada en lugar
de reenviarse. El menú desplegable de versiones y Merge que dibuja el diseño de referencia original
**no están en la barra**. El modelo de ramas y fusiones detrás de ellos se declaró el 2026-08-10
reemplazado por el modelo de lote, revisión y release que el producto ya tiene (cf. #127), y hasta
el 2026-08-05 se mostraban deshabilitados para mantener la barra con la forma que muestra el diseño.
Es el único caso en que deshabilitar con motivo no sirve (el motivo sería "esta función no existe",
que no dice nada sobre qué habilitaría el control), así que se eliminaron.

#### La barra de herramientas y las geometrías sin herramienta detrás

La barra enumera `select` más un botón por cada geometría **dibujable** distinta que declara el
esquema, construida a partir de `drawableGeometry`. Un `classification_tag` no tiene botón y nunca
lo tendrá: no hay nada que dibujar, porque la etiqueta se refiere a toda la imagen, y la pestaña
Labels es donde se activa o desactiva.

**Seis herramientas**: caja, caja rotada (#1160), polígono, polilínea, el pincel de máscara y la
herramienta de puntos clave. `polyline` pasó una versión como el ejemplo desarrollado de esta
sección de algo declarado pero no dibujable (#223 entregó la geometría de extremo a extremo y no
llegó a la herramienta), y ahora es un botón activo.

La regla que demostraba ese ejemplo se conserva como mecanismo, y `PENDING_TOOLS` la contiene (ahora
está vacío, pues `mask` y `keypoints` tienen herramienta): **una geometría listada allí que un
esquema declare obtiene un botón deshabilitado con el motivo**, colocado después de todas las
herramientas utilizables, nunca un hueco. Un control ausente diría "este esquema no tiene carriles",
lo cual es falso, y es justo la ambigüedad que `ui-capabilities` prohíbe: ausente y aún no
disponible se ven idénticos y solo uno es cierto. Una clase que declara `polyline_3d` o `cuboid_3d`
**no** tiene botón en una imagen: esas dos se dibujan en un escaneo, en su propio
[editor](ui/annotator.md#editing-cuboids-and-polylines-on-a-scan), y se dibujan en solo lectura
sobre una imagen (consulta [abajo](#3d-labels-are-drawn-not-edited)).

Cuando un botón está deshabilitado usa **`aria-disabled`, nunca el atributo nativo `disabled`**.
Un `<button>` deshabilitado no recibe eventos del puntero, así que el tooltip nunca se abriría, y
un control deshabilitado con motivo cuyo motivo no se puede leer es un simple control
deshabilitado. La pulsación se rechaza en el manejador, porque activar una clase cuya herramienta no
existe dejaría a `toolFor` respondiendo `select` con esa clase activa: un canvas cuyo gesto primario
es inerte, que es el error que corrigió #198.

De esto se siguen dos cosas que conviene declarar para que no se "arreglen": un carril **no se
puede seleccionar desde el canvas** (`geometryContains` rechaza una trayectoria abierta: acertarle
es cuestión de distancia al segmento con una tolerancia independiente del zoom, y solo vale la pena
resolverlo junto a la herramienta que edita el resultado), y **no se puede arrastrar**. La lista de
objetos es como se selecciona un carril, lo que es una posibilidad real y no un hueco.

#### Sugerir una forma a partir de un clic

El botón de destellos (atajo `S`) activa la **herramienta de sugerencia**: haz clic en lo que
quieres y un modelo de segmentación propone su forma, que puedes ajustar antes de aceptarla.
Responde desde uno de dos lugares, una conexión de modelo en el servidor o un modelo que se ejecuta
en este navegador, y la barra de la herramienta, la fila sobre la imagen, lleva esa elección junto
con todo lo demás que dice la herramienta. A través de una conexión es `POST /inference/suggest`
(`docs/content/inference.md`).

**Se ejecuta a través de una conexión que puede responder a un clic**, que es un conjunto más
reducido que "las que están listas": solo las que declaran `point_suggest`. Un workspace cuyo único
modelo descargado responde a prompts de texto obtiene una barra que lo dice, y no se envía ninguna
solicitud: el servidor rechazaría cada una con razón, lo que es una respuesta correcta a una
pregunta que el editor no debió hacer. La barra distingue ese caso de no tener nada configurado y de
no tener nada descargado, porque cada uno es algo distinto que ir a hacer.

Cuando más de un modelo puede responder, la barra lleva la **lista de modelos**: una lista con
búsqueda agrupada por lo que se le pide a cada modelo (*Click to outline* para las conexiones por
las que puede pasar un clic, *Detect all* para los detectores), con la tarjeta del modelo resaltado
al lado (qué es, qué dibuja, dónde se ejecuta, qué pesos, de dónde vienen), que sigue a ↑/↓. Una
selección vale solo para esa solicitud: elegir un detector cambia lo que pide *Detect all*, nunca
por dónde pasa un clic. Solo se listan los modelos que están listos, responden a una de las dos
solicitudes y dibujan una forma que la clase activa admite; el resto se cuentan (*N not listed*),
con un ⓘ que dice por qué y *Manage models* al lado. Ambas elecciones se recuerdan **por
proyecto**, una preferencia sobre este navegador, así que sobrevive a salir del editor y no se
vuelve una configuración del workspace que comparten todos los que anotan; una que ya no existe o ya
no encaja recurre a la primera que sí. Con un solo modelo no hay ningún control, solo el nombre de
quien responde. La lista, como el lugar donde se ejecuta y la forma, se dibuja solo mientras no hay
nada pendiente: cambiar qué modelo responde mientras hay una propuesta en pantalla dejaría una forma
que nada en la barra explica. Mientras hay una solicitud en curso, el nombre del modelo permanece en
la barra como texto plano.

**Backend o Browser.** El primer control de la barra, un icono que abre una lista corta, es a dónde
va un clic. **Backend** es la conexión descrita arriba. **Browser** ejecuta un modelo de
segmentación más pequeño en este navegador, que responde sin que la imagen ni el clic salgan de la
máquina y sin que haya ninguna conexión configurada, útil cuando el workspace no tiene un modelo que
pueda responder a un clic o cuando se tarda en llegar al servidor.

Primero hay que descargarlo, y la barra lo dice: `Download` con su tamaño, unos 41 MB, con una
pulsación explícita, nunca por sí solo. Antes de esa pulsación la barra indica el tamaño de descarga
del modelo en el botón, y su licencia y fuente original detrás del ⓘ y en el menú pequeño sobre el
nombre del modelo. Los pesos verificados se almacenan en este navegador y normalmente sobreviven a
una recarga; el navegador igual puede desalojar su almacenamiento, y un modelo eliminado o
desalojado se puede descargar de nuevo. Si el almacenamiento no está disponible, una descarga
verificada puede quedar lista para la sesión actual sin que se describa como instalada.

Abrir la app, activar Suggest o elegir **Browser** nunca descarga pesos faltantes. Una elección
guardada de un modelo conocido permanece seleccionada y muestra la acción Download cuando ese modelo
no está instalado. Un modelo instalado solo se carga cuando la interfaz de sugerencias lo necesita,
y cargarlo desde el almacenamiento del navegador no vuelve a obtener el modelo. **Remove from this
browser**, en el menú del modelo, libera el modelo en ejecución y elimina sus pesos almacenados. La
fuente del modelo recibe solicitudes de artefactos durante una descarga explícita, pero la imagen y
los puntos que se anotan permanecen locales durante la inferencia en el navegador. Los despliegues
autoalojados pueden reemplazar la fuente pública de modelos con `VITE_MODEL_CDN_BASE_URL`.

**Alt-clic requiere Backend.** El modelo que se ejecuta aquí solo acepta puntos que estén *sobre* el
objeto; un punto que marca algo que no forma parte de él se rechaza en lugar de responderse con algo
que no es una exclusión. Cambia a Backend para refinar así. Todo lo demás (el primer clic, refinar
con más puntos, la tolerancia, `↵` y `Esc`) funciona igual en ambos.

El gesto:

| Pulsación | Qué hace |
| --- | --- |
| clic izquierdo | añade un punto sobre el objeto y vuelve a preguntar |
| alt-clic | añade un punto que **no** está sobre el objeto y vuelve a preguntar |
| `↵` | acepta la propuesta como una anotación |
| `[` / `]` | más gruesa o más fina: duplica o reduce a la mitad la tolerancia, sin abrir nada |
| `Esc` | borra los puntos; luego desactiva la herramienta |

Cada clic envía **todos** los puntos colocados hasta el momento (la ruta no tiene estado) y la
respuesta reemplaza la vista previa. El primer clic en un fotograma es el lento, porque el modelo
lee toda la imagen una vez; refinar después es rápido.

**Una espera se muestra sobre lo que el modelo está leyendo.** En el mismo cuadro en que sale la
solicitud, una banda de luz barre una región de la imagen (un vecindario del clic, la forma ya
propuesta al refinar, todo el fotograma para *Detect all*) y un chip al lado, colocado donde no
cubre la etiqueta de nombre de ninguna forma ni ninguna barra sobre la imagen, dice
`Looking at that…` (`Detecting every “car”…` para una detección). Pasado un segundo y medio, lo
suficiente para que sea plausible que este sea el primer clic en el fotograma, el chip dice
`Still looking…` y por qué ese es lento, y un ⓘ en la barra dice lo mismo. La barra mantiene un
spinner pequeño y el nombre del modelo que responde; la frase sigue siendo su estado activo, así que
un lector de pantalla la oye una vez. Con movimiento reducido la región se queda quieta y las
palabras permanecen.

No aparece nada en el cursor. Antes aparecían un anillo en el punto del clic y un cursor de ocupado,
y ambos se quitaron: junto al puntero, se leían como si la máquina se hubiera trabado y no como
trabajo en curso. El barrido cubre la región que se lee en lugar de marcar la mano, y no captura
clics.

Refinar mientras una respuesta sigue pendiente está bien y es la forma normal de trabajar: la forma
que ya está en pantalla sigue dibujada, así que conservas la mejor respuesta hasta ahora mientras se
obtiene la siguiente. El barrido recorre la caja de esa forma mientras tanto, y el Accept de la
propia propuesta rechaza su pulsación (*Waiting for the model…*) hasta que llega la forma más nueva.
`Esc` lo retira todo de inmediato. Un rechazo lo reemplaza con `Suggestion refused`, y las propias
palabras del servidor, que llevan el remedio, son la tarjeta del ⓘ, textuales, y la descripción del
botón para un lector de pantalla; así que nunca queda nada diciendo que hay una solicitud en curso
cuando ya terminó.

**La propuesta no es una anotación hasta que se acepta.** Se dibuja tenue con un contorno
discontinuo (el continuo es lo que recibe una anotación aceptada), lleva en su esquina un tag con ✦,
su clase y la confianza del modelo, y no está ni en el documento ni en el historial de deshacer. Sus
decisiones van con ella: una barra pequeña encima contiene la confianza, **Accept** (`↵`) y
**Discard** (`Esc`), como botones de icono. `Esc` es su deshacer. Cambiar de clase, cambiar de
fotograma o salir de la página la descarta, y no se escribe nada.

**Sus vértices se dibujan todo el tiempo que está activa**, que es lo que hace que el ajuste de
tolerancia sea algo que puedes ver y no un número que cambia. Una forma ya aceptada muestra sus
vértices solo mientras está seleccionada; una propuesta no está seleccionada y los muestra de todos
modos, porque elegir cuánto puede desviarse el polígono de la máscara es exactamente una pregunta
sobre dónde están los puntos.

**La forma se puede ajustar antes de aceptarla**, desde **Detail** en la misma barra: un chip,
`Detail · 23 pts`, que dice cuánto cuesta el contorno y abre una tarjeta pequeña debajo en lugar de
un panel sobre la imagen.

Un solo ajuste, y si aparece es la respuesta del servidor y no una conjetura del editor
(`docs/content/inference.md`). La tarjeta indica el conteo y la tolerancia (`23 points · 2.0 px`),
muestra una vista previa de los puntos del contorno y contiene un control deslizante por pasos de
*Coarse* a *Fine* con una marca en cada parada. Las paradas son la propia escalera de duplicación
del editor sobre la tolerancia (de `16` px a `0.25` px, con `1.0` por defecto), las mismas paradas
que `[` (la duplica) y `]` (la reduce a la mitad) recorren desde el teclado sin abrir nada, así que
el chip y el indicador siguen cada pulsación de corchete. De cualquier forma no cuesta ninguna
solicitud: la respuesta llevaba el contorno del que se redujo, y el editor lo vuelve a simplificar
aquí, así que la forma, sus vértices, el conteo del chip y la vista previa se mueven juntos. En un
objeto pequeño una tolerancia gruesa puede no dejar nada que mostrar; afina y la forma vuelve.

Cerrar la tarjeta devuelve el teclado al canvas cuando se abrió con el puntero, y ninguno de los
botones de la barra toma el foco al pulsarse, así que `[`, `]`, `Esc` y `↵` siguen funcionando.
Abierta desde el teclado, la tarjeta devuelve el foco al chip.

En una clase que almacena una caja, Detail no aparece en absoluto, porque la tolerancia cambia un
contorno y una caja no tiene ninguno. El editor no lo sabe; la respuesta lo dice, al no nombrar
ningún ajuste.

**Había dos ajustes aquí y ya no están.** Cerrar los huecos de la máscara y proponer cada pieza
separada se siguen haciendo, con valores predeterminados fijos. Como controles no hacían nada en una
máscara limpia común (cada posición daba la misma forma), y cada toque en uno volvía a ejecutar el
modelo para producirla.

**Si al ajustar no queda nada, se indica y los controles permanecen.** Un ajuste puede vaciar la
propuesta (cada pieza demasiado pequeña, o un contorno reducido hasta dejar de ser una forma), y
cuando lo hace, la barra dice qué pasó y cada control se queda donde estaba, así que el camino de
vuelta es el camino por el que llegaste. La vista previa nunca desaparece sin más.

**Un clic propone una forma.** Una máscara que vuelve en varias piezas es un objeto visto alrededor
de una oclusión, no varios objetos, así que una respuesta por puntos nunca se divide en varias
propuestas.

**Detect all propone cada instancia, y tú eliges cuáles conservar.** Junto al estado, *Detect all*
pide a una conexión de modelo de detección por texto (una que declare `text_detect`) cada instancia
de la clase activa en esta imagen, por el nombre de la clase (`POST /inference/detect`,
`docs/content/inference.md`). Se ejecuta solo en Backend: no hay detector en el navegador, así que
en el navegador el botón no está, y nada de lo que se pida allí se envía nunca al servidor en su
lugar. Cuando encajan varios detectores, pregunta al elegido en la lista de modelos. Sin una
conexión de detección lista que dibuje una forma que la clase admita, el botón está deshabilitado,
dice por qué en pocas palabras a su lado, y su descripción dice cuál falta. Un modelo que solo da
cajas responde cajas, incluso para una clase que también admite polígonos.

Cada candidato que no esté ya etiquetado empieza elegido, cada uno con su propia confianza, y el estado de la barra se lee
como un solo conteo, `N of M chosen`, un botón que abre la lista de candidatos. Mientras hay varios,
una pequeña barra de cola en la parte superior de la imagen muestra ✦ y el conteo de elegidos sobre
encontrados, con **Accept the chosen** (`↵`) y **Discard all** (`Esc`); una barra de revisión
acompaña al candidato en foco con su confianza, **Include / Leave out** y **Next**. Haz clic en un
candidato en la imagen, usa su barra de revisión o desmárcalo en la lista para dejarlo fuera;
permanece en pantalla para poder recuperarlo, dibujado como excluido: un contorno punteado, un
achurado blanco y del color de la clase en lugar de su relleno, toda la forma a media intensidad con
vértices atenuados, y `left out` en su tag. En una detección un clic solo elige (y mueve allí la
barra de revisión): un clic fuera de todo candidato no coloca ningún punto. El Accept de la cola
indica cuántos escribirá; sin ninguno elegido rechaza su pulsación y dice por qué, el lugar del
conteo en la barra también lo dice (`Choose a candidate to accept`, o `None chosen` donde la barra
es estrecha), y `↵` no escribe nada ni pasa al siguiente fotograma, como tampoco lo hace `↵`
mientras una respuesta sigue pendiente. `Esc` descarta todos los candidatos. Una detección no lleva
ningún contorno que reducir, así que Detail no aparece en ella.

**Aceptar es una acción y un deshacer.** `Accept` escribe las formas elegidas y un solo `mod+z` las
retira todas; `mod+shift+z` las recupera todas. Las que se dejaron fuera desaparecen con la
propuesta y nunca se escriben. Cambiar de clase o de fotograma mientras hay candidatos, o mientras
la respuesta está pendiente, los descarta y no escribe nada.

**La herramienta permanece activa mientras cambias de clase.** Activarla es una decisión sobre cómo
trabajar, y elegir la clase en la que trabajar es lo siguiente que haces, así que un cambio de clase
termina la propuesta en pantalla y no la herramienta. El siguiente clic pregunta bajo la nueva
clase, en su geometría y su color. Solo pulsar el botón de nuevo, o moverse a otro fotograma,
desactiva la herramienta.

Si llegas a una clase que no puede contener ninguna propuesta (un tag, un carril), la herramienta
**se estaciona** en lugar de apagarse: el botón se atenúa y dice por qué, la barra dice qué elegir y
el canvas vuelve a dibujar esa clase normalmente. Elige de nuevo una clase de caja o de polígono y
la herramienta continúa, sin nada que pulsar.

Aceptar crea anotaciones ordinarias, en un solo paso de deshacer, con `provenance: model`, el
`model_ref` que indicó la respuesta y su `confidence`: la misma ruta de escritura que sigue una
forma dibujada a mano, así que se aplican las mismas reglas del esquema y el fotograma se resuelve
del mismo modo.

**La herramienta se ofrece solo para una clase que puede contener la respuesta.** La propuesta
vuelve como un polígono para una clase de polígono y como la caja delimitadora de la forma para una
clase de caja; para una clase que admite ambas, una lista Box / Polygon después de la clase en la
barra dice cuál pide un clic, la misma preferencia que escriben la barra de herramientas y los chips
de forma de la fila de la clase. Un esquema cuyas clases son solo de tags o solo de carriles no
tiene ningún botón, porque no hay ningún tipo en el que la respuesta pudiera expresarse. Esa es la
respuesta para el *proyecto*; el estado estacionado de arriba es la misma pregunta hecha sobre la
clase que tienes activa, y atenúa el botón en lugar de quitarlo porque la respuesta cambia de nuevo
en cuanto eliges otra clase.

Activarla sin una conexión utilizable muestra, en la barra de la herramienta, qué falta (ninguna
configurada, o configurada con sus pesos aún sin descargar), con la explicación completa detrás de
su ⓘ y una acción para arreglarlo. Nada navega a otro lado, y ninguna salida pierde trabajo. Un
rechazo del servidor se dice en la misma barra, con las propias palabras del servidor detrás del ⓘ,
que es lo que lleva el comando de reinstalación cuando falta el runtime, o el motivo cuando la
plataforma no tiene ninguno.

#### Las etiquetas 3D se dibujan, no se editan

Un fotograma con un `polyline_3d` o un `cuboid_3d` pide su calibración
(`GET /projects/{id}/assets/{asset_id}/calibration`); un fotograma solo 2D nunca lo hace. Cada
etiqueta 3D se proyecta a través de la calibración **efectiva** con `projectLabels3D`, del núcleo
sin interfaz del editor, y se dibuja debajo de las anotaciones 2D exactamente como una polilínea 2D
sin seleccionar, con los tramos ocultos discontinuos. Solo intervienen los parámetros intrínsecos y
la distorsión plumb-bob: los puntos ya están en el sistema de coordenadas del sensor de la cámara, y
los parámetros extrínsecos llevan ese marco al rig. Un segmento se recorta en un plano cercano a 1
cm delante de la cámara y, con distorsión, en el radio donde el modelo de la lente empieza a
plegarse hacia atrás, radial o tangencialmente; una etiqueta completamente detrás de la cámara no
dibuja nada. Con distorsión, un segmento recto se muestrea para que se curve como lo curva la lente.

Una anotación raster `mask` no forma parte de esta superposición: en una imagen, el pincel la pinta,
la borra y la revisa en una capa propia (consulta la barra de herramientas en
[el editor de anotaciones](ui/annotator.md#the-tool-strip)), y una máscara que el editor no cambió
se devuelve byte por byte.

Un `cuboid_3d` se dibuja como sus doce aristas, cada una proyectada y recortada exactamente como lo
es un segmento de dos puntos de una trayectoria: una arista que cruza el plano cercano se corta en
él en lugar de descartarse, una arista completamente detrás de la cámara se descarta, y las aristas
de adelante igual se dibujan. Sus esquinas son el centro más la mitad del tamaño a lo largo del
rumbo `(cos yaw, 0, -sin yaw)`, el eje de ancho `(sin yaw, 0, cos yaw)` y el eje y del sensor
(`cuboidCorners`). Una caja no registra visibilidad, así que cada arista se dibuja continua.

La superposición no está en el documento: no se cuenta, no se lista, no se somete a pruebas de
impacto, no se selecciona, no se deshace ni se guarda. No dibuja **nada** cuando el fotograma no
tiene calibración, o cuando la calibración se midió con un tamaño distinto al del activo (nunca se
reescala). Cada uno de esos casos lo dice en un aviso discreto del editor, *3D labels are not drawn
on this image*, con el motivo. Una calibración que no se puede leer en absoluto no dibuja nada bajo
el mismo aviso, que lleva el rechazo: un modelo de lente que esta compilación no conoce lo rechaza
la verificación de la respuesta antes de cualquier proyección, así que muestra el genérico *The
server answered with something this app does not recognise.* bajo `MALFORMED_RESPONSE`. Una nueva
consulta que falla mientras ya hay una calibración dibujada la sigue dibujando y no muestra ningún
aviso.

#### Un mapa de profundidad es una capa para mirar a través, no una herramienta

Una imagen cuyo listado dice `has_depth` hace que se lea su descriptor
(`GET /projects/{id}/assets/{asset_id}/depth`; a una sin él nunca se le pide, y un `DEPTH_NOT_FOUND`
de una marca que quedó obsoleta significa que no hay mapa, no un error) y ofrece su mapa de
profundidad como una capa de solo lectura desde el dock del fotograma; no hay herramienta de
profundidad, porque un mapa de profundidad se mide, nunca se dibuja a mano. Las muestras
(`…/depth/data`, `VSDEPTH1`) se leen solo cuando la capa se activa, y se dibujan en un canvas del
tamaño propio del activo dentro de la única transformación del escenario, así que se mueve con el
zoom y el desplazamiento, con vecino más próximo en cada nivel de zoom. Los extremos de la rampa son
el mínimo y el máximo del descriptor sobre los píxeles válidos, nunca recalculados en el navegador;
un píxel sin medición es un achurado gris y nunca un color de la rampa. La capa no está en el
documento: no se cuenta, no se somete a pruebas de impacto, no se deshace ni se guarda. Cómo se lee
está en [el editor de anotaciones](ui/annotator.md#the-depth-layer).

#### Los escaneos de nube de puntos se ven en 3D, y sus etiquetas se editan allí

Un activo `point_cloud` aparece en galerías y listas con su miniatura de vista superior, y su
mosaico, celda de línea de tiempo y entrada de galería de fotogramas lo nombran como un escaneo y no
como un fotograma (la celda de la línea de tiempo dice `Scan 2, annotated`; un escaneo no tiene
número de fotograma). En la página de anotación su escenario es una vista WebGL2 en lugar del canvas
de imagen: la página obtiene `GET /projects/{id}/assets/{asset_id}/points` (como máximo 500,000
puntos, reducidos por el servidor; la esquina de la vista dice cuántos de los puntos del escaneo se
muestran) y los dibuja con el `PointCloudCanvas` del editor. Nada se reexpresa: la vista orbita
alrededor del **eje vertical del marco que declara la fuente del escaneo** (`+z` para `lidar_flu` y
`lidar_rfu`, `-y` para `camera_rdf`), y una fuente que no declara ningún marco se muestra con `z`
hacia arriba y no tiene etiquetas que dibujar.

Las etiquetas `cuboid_3d` de la tarea abierta sobre el escaneo se dibujan como sus doce aristas, y
un `polyline_3d` como sus segmentos, en el color de la clase, en el propio marco del escaneo: no se
pide ni se usa ninguna calibración. Las esquinas de un cuboide son su centro más la mitad de su
tamaño a lo largo del rumbo `cos(yaw)·forward + sin(yaw)·left`, en perpendicular a él y a lo largo de la
vertical (`cuboidCorners3D`). Las aristas se dibujan sobre los puntos en lugar de ocultarse dentro
de ellos. Ambos tipos viven en el documento de escaneo de la página, así que en el modo **Edit**,
que añade una vista superior ortográfica junto a la de perspectiva, los cuboides se pueden
seleccionar, dibujar, mover, redimensionar, girar, eliminar y guardar, y las polilíneas se dibujan
en el plano del suelo (Enter o doble clic termina, Escape cancela), sus vértices se arrastran, se
insertan con un clic en el segmento de la polilínea seleccionada y se quitan con alt-clic (nunca por
debajo de dos), y la etiqueta completa se elimina con Delete (consulta
[el editor de escaneos](ui/annotator.md#editing-cuboids-and-polylines-on-a-scan)). La visibilidad de
los vértices de una polilínea de escaneo no es editable: una polilínea nueva la omite, así que
permanece desconocida, y una polilínea importada conserva su visibilidad declarada, y un vértice
insertado se registra como sin etiquetar. El panel Annotations y el distintivo de objetos cuentan
ambos tipos.

Fuera de Edit, arrastrar orbita, un arrastre con el botón derecho o central (o shift-arrastre)
desplaza, y la rueda hace zoom; con el foco en la vista, las flechas orbitan, `+`/`-` hacen zoom y
`0` restablece. La inclinación de la órbita se mantiene entre la horizontal respecto al objetivo y
apenas menos que directamente hacia abajo desde arriba, medida respecto a la vertical declarada, así
que el escaneo nunca se ve desde abajo. Los controles de la esquina colorean los puntos por altura a
lo largo de la vertical, por intensidad o por el color propio del escaneo (un modo que el escaneo no
registra está deshabilitado con el motivo), apagan y encienden las etiquetas y restablecen la vista.
La vista inicial encuadra el cuerpo del escaneo, ignorando el 2% de retornos más lejanos en cada
eje. La barra de herramientas, el clúster de zoom y los atajos de canvas del escenario de imagen no
se muestran en un escaneo.

Un navegador sin WebGL2 recibe en su lugar un aviso, con el conteo de puntos, formato, marco y
límites del escaneo y su miniatura de vista superior. Una solicitud de puntos que falla, o un búfer
que esta compilación no puede leer, dice que los puntos del escaneo no se pudieron cargar. Si se
pierde el contexto gráfico, se indica, y la vista vuelve cuando el navegador lo restaura.

### El panel lateral de anotación

`AnnotatorPanel` (Classes, Tags y Annotations, tres regiones apiladas sin pestañas) vive en
**`ui-core`**, no en los adaptadores del editor. La premisa del editor es que
*"no posee ninguna interfaz que un producto querría rediseñar"*: se entrega sin interfaz, sin
Tailwind ni tokens de diseño, así que un panel estilizado dentro de `adapters/react` sería lo primero
contra lo que tendría que pelear quien lo integre. `ui-core` ya depende del editor, así que la
dependencia va en el sentido correcto.

La *capacidad* fue en sentido contrario y tenía que hacerlo. Ocultar un objeto debe quitarlo de la
**prueba de impacto** además del dibujo: `resolveTarget` lee el documento que se le da a la máquina,
así que filtrar solo la capa de renderizado deja una forma invisible que captura cada clic sobre
ella, lo que es peor que no ocultarla en absoluto. Solo el canvas es dueño de ese documento, así que
`AnnotatorCanvas` ganó una prop `hiddenIds` y el panel la controla. **El editor ganó una habilidad;
`ui-core` ganó la interfaz.**

Cuatro reglas que hereda el panel:

- **Una `Selection`, dos vistas de ella.** El panel lee y escribe el mismo almacén que el canvas, así
  que la ida y vuelta es una propiedad y no una sincronización.
- **Cada escritura es un comando.** La eliminación pasa por `removeAnnotationsCommand`, el camino que
  toma el teclado, así que una entrada del historial se lee igual sin importar cómo se haya pedido.
- **La reasignación de clase ofrece solo clases de geometría compatible**, porque el kernel juzga la
  geometría por clase (`DisallowedGeometry`): ofrecer el resto sería ofrecer un rechazo. Se aplica
  detrás de un botón, así que un selector manejado con el teclado no llena el historial de deshacer
  con estados que nadie eligió.
- **La lista de objetos son solo las formas dibujadas.** Un tag de clasificación no tiene coordenadas
  y no se muestra en ninguna capa, así que se asigna en la región Tags y se cuenta allí; listarlo aquí
  le daba un botón de ocultar que no oculta nada y hacía que un fotograma con tag pero sin dibujos
  dijera `1 object` sobre un canvas vacío.

La visibilidad es estado de la vista y devuelve el **mismo objeto de documento** cuando nada está
oculto, que es lo que mantiene al `memo` de `AnnotationLayer` sin volver a renderizar: el hallazgo de
#49 sobre `skipId`, desde el otro lado.

### Miniaturas, y el `<img>` que no puede funcionar

**Toda ruta excepto `/health` y `/openapi.json` necesita una credencial, y un `<img src>` no envía
ningún encabezado.** El navegador emite esa solicitud por sí mismo, con cookies y nada más, así que
apuntar un `<img>` a `GET /projects/{p}/assets/{a}/thumbnail` produce un 401 y un icono de imagen
rota en cada mosaico siempre que la credencial sea un token, y la API no acepta ningún token en la
cadena de consulta. Una *sesión* del navegador en realidad sí viajaría, ya que una cookie es justo
lo que un `<img>` envía; el mecanismo se queda porque debe funcionar para ambos, y una cuadrícula de
vistas previas que se mostrara solo a usuarios con sesión local sería el tipo de error que nadie
reproduce. Por eso `AssetThumbnail` obtiene los bytes con el cliente con credenciales y entrega el
resultado como una URL de objeto, que luego **revoca**, porque, si no, una cuadrícula que recorre
mil activos mantendría vivos mil JPEG sin que nada los referencie.

El costo es menor de lo que parece: para una imagen la ruta lleva
`Cache-Control: public, max-age=31536000, immutable` con el hash de la miniatura como su `ETag`, y
un `fetch` aprovecha la caché HTTP del navegador igual que un `<img>`. La vista previa de un escaneo
es `private, no-cache` y se revalida contra su `ETag` (un 304 cuando no cambió), porque declarar
otro marco para su fuente la vuelve a dibujar.

Un **`thumbnail_hash` NULL es un estado, no un fallo**: una vista previa que no se pudo generar
deliberadamente no es un `IngestFailure`, porque el activo existe y no se perdió nada. Dibuja un
marcador de posición y no ofrece ningún botón: el remedio, `backfill_thumbnails`, solo está
disponible desde la CLI y MCP.

**La paginación limita la respuesta, y un conteo que no se mueve es como se responde "¿ya lo vi
todo?".** `limit`/`offset` limitan la *respuesta*, y un cliente que lee los fotogramas de un lote los
pagina con `useInfiniteQuery` (`useBatchAssets`, exportado para los hosts): "¿ya lo vi todo?" es
`seen < total`, porque `total` es el tamaño de lo que coincidió con la solicitud (el lote completo, o
los fotogramas de una tarea cuando `job=` lo acota) y no se mueve mientras lo paginas. Las secciones
Overview y Assets de la app independiente leen en cambio el listado propio del proyecto
(`useProjectAssets`), una ventana a la vez; ninguna pantalla suya dibuja los fotogramas de un lote,
que muestra el editor.

#### Las tareas de un lote, en su panel

**Una vez que un lote tiene tareas, el panel las lista, y nada dibuja sus fotogramas.** Un lote se
divide en particiones, y una persona trabaja una parte, así que la tarea es la unidad que muestra el
panel: quién la tiene (o *Unassigned*), `done/images` leído del progreso propio de esa tarea
(`GET /jobs/{id}/progress`, nunca el del lote), un medidor, y *Open* hacia el editor en esa tarea o,
cuando está terminada, *Done*. No hay acordeón ni cuadrícula de fotogramas por tarea: una cuadrícula
de todo el lote debajo de un control por tarea pondría dos alcances para los mismos fotogramas en una
pantalla, y los fotogramas le corresponde mostrarlos al editor, en su superposición de galería de
fotogramas. El asignado se muestra, no se edita: el navegador no reasigna una tarea;
`PUT /jobs/{id}/assignee` sí. Las tareas se listan solo una vez que existen, el mismo control
`hasJobs` que usan las lecturas de progreso, así que un borrador dice
*No jobs yet. Approving the batch cuts it into jobs.* Una lectura fallida muestra su rechazo, con
*Try again*, en lugar de que las tareas desaparezcan silenciosamente: una lista vacía y una fallida
se ven idénticas para la verificación ingenua de `undefined` o cero elementos, y solo una de ellas
significa que no hay nada que abrir.

**Los fotogramas no se curan en bloque en el navegador.** Un lote no tiene cuadrícula de fotogramas,
ni movimientos de progreso en bloque ni edición de la membresía del borrador; el trabajo por
fotograma (etiquetar, excluir, volver a incluir, enviar a revisión, aceptar, confirmar las etiquetas
de un modelo) ocurre en el editor, un fotograma a la vez, y la membresía de un borrador se edita
solo por la API y MCP ([batches.md](batches.md#membership-is-editable-in-draft-and-nowhere-else)).

#### La entrada

**`Start annotating` está en la barra superior del panel solo para un lote `approved`, y allí es la
transición y no una puerta.** Esa pulsación es `POST /batches/{id}/start`, el siguiente paso propio
del lote declarado como `start` en sus `allowed_actions`, y no navega a ningún lado: el panel vuelve
a leer el lote como `in_annotation`, y la puerta propia de la tarea es entonces la que lo abre. No
tiene ningún icono; es un cambio de estado, no un enlace.

**Una vez abierto el lote, la entrada al editor es la puerta propia de la tarea, porque solo una
tarea responde qué fotogramas.** Un lote se divide en particiones, así que un control en la barra
tendría que elegir una tarea silenciosamente; el panel lista las tareas, y cada una sin terminar
lleva *Open*, directo al editor en esa tarea. La única excepción no oculta ninguna elección: un lote
con exactamente una tarea tiene *Annotate* en su barra superior, que abre esa tarea, y el panel se
abre con el foco en él mientras quede trabajo. Ninguno toma la tarea: abrir una solo navega, y es el
propio editor el que lleva una tarea `pending` a `in_progress` cuando la abre.

**El `Annotate` de la franja de lotes sigue la misma regla un nivel más arriba.** Dice su nombre, con
el lápiz antes, y su tooltip dice a dónde va. Abre el lote que está abierto para anotación:
directamente en la única tarea de ese lote cuando tiene exactamente una, y si no, en el panel del
lote para elegir una tarea. Con dos o más lotes abiertos es un **botón dividido**: la etiqueta abre
el lote abierto más nuevo que todavía tiene trabajo (su tooltip lo nombra e indica cuánto queda), y
el chevrón unido a él lista todos los lotes abiertos, porque el lote decide contra qué versión del
esquema se juzga el trabajo; elegir uno aplica entonces la misma regla, su única tarea o su panel.
El lote de la etiqueta se lee del orden de la lista, nunca de una elección recordada.

### Lotes, y una máquina que solo avanza

`draft → approved → in_annotation → completed`, **sin ruta de vuelta a `draft`**: las tareas ya
están divididas contra el esquema fijado. Por eso el panel ofrece una sola acción hacia adelante por
estado y nunca una reversión: una acción que se rechazaría es una acción que no debe dibujarse.

La aprobación es cuando la versión activa del esquema del proyecto **se fija al lote y deja de
moverse**, por eso la fila y el panel de un lote en Overview no muestran ninguna versión fijada hasta
entonces. `complete` es *derivado* y no automático (el servicio lee las tareas y rechaza mientras
alguna esté pendiente), así que ese botón se ofrece y su rechazo es real.

**El diálogo de aprobación** pregunta *Approve {name}?* y dice lo que cuesta en una oración: sus
imágenes se congelan, la versión del esquema del proyecto se fija (nombrada cuando se conoce; nunca
se lee para adelantarse al rechazo del servidor, cuyo remedio *Define your labels* se mantiene), y
no se puede volver al borrador. Su único interruptor, **Start annotating now**, está activado por
defecto: aprobar entonces envía `start`, las mismas dos solicitudes que envía *Approve and start*, y
un inicio rechazado deja el lote aprobado y lo dice en el diálogo. Desactivado, el lote se detiene
en `approved`, la ventana para asignar sus tareas, e iniciar sigue siendo el acto explícito que es.
El botón siempre dice *Approve*. Las **tareas** están plegadas detrás de su respuesta (*One job*, *3
jobs of up to 25*), porque el lote común es una tarea; al desplegarlas, es *One job* o *Split*, y
dividir es indicar las imágenes por tarea en un control de pasos (de cinco en cinco en un lote de
más de 20 imágenes, de uno en uno por debajo, o escrito; empieza en 25, o en la mitad de un lote
menor) con las tareas que produce al lado: **single job** y **by size N** en la API. Cada apertura
parte de esos valores predeterminados. `BySegments` está deliberadamente ausente, la misma decisión
que tomó la CLI: el único cliente que tiene una partición exacta es un programa, es la única
estrategia que puede estar *mal*, y expresarla significa escribir tuplas de UUID. Su `kind` siempre
se envía explícitamente: el discriminador de una unión discriminada emitido por defecto se lee como
opcional en el esquema, mientras que pydantic lo necesita en el diccionario para elegir una
variante.

#### Dos pasos como uno

Dos pares de pasos del ciclo de vida se ofrecen como un solo control, en las pantallas donde una
persona los da juntos. **Approve** con su interruptor *Start annotating now* activado, su valor por
defecto, lleva un borrador por `approved` hasta `in_annotation`, en el diálogo de aprobación del
lote y, en el mismo lugar, como último paso del diálogo Add images, que dibuja el mismo formulario.
**Complete**, con su interruptor *Add the labeled images to the dataset* activado, cierra el lote y
mueve su trabajo al trunk; es la única forma del panel de terminar un lote, retenida hasta que el
lote la declare, y dice lo que movió la pulsación en la misma oración que usa *Add to dataset*. Su
pulsación es una sola solicitud, `POST /batches/{id}/finish`, que cierra las tareas abiertas y el
lote en una sola transacción del kernel; un rechazo se dice en palabras y no cierra ninguna tarea,
incluso cuando un activo se reabrió después de la última lectura del lote por el panel.

Ninguno es una transición nueva. Cada control envía las dos solicitudes que una persona podría enviar
una a la vez, en orden, y se detiene donde el kernel lo detiene: un rechazo en el segundo paso deja
el lote donde lo puso el primero, y el control lo dice: el resultado del primer paso como una línea
(*Approved against v3*, *Completed, closing 1 open job*), y debajo el rechazo del segundo en el
vocabulario compartido, nunca en su lugar. La línea permanece una vez que la declaración propia del
lote ha avanzado, porque es lo único en la pantalla que explica el estado en que se encuentra ahora
el lote.

*Approve and start* se ofrece solo mientras el proyecto tenga un esquema activo. La aprobación fija
uno, y `allowed_actions` no puede decir si hay uno que fijar: ese es un dato del proyecto y no un
estado del lote, así que la interfaz lee el esquema por sí misma. Sin uno, el lote conserva sus
controles existentes y la tarjeta de ejecución dice en palabras qué necesita la aprobación, con el
acceso a la sección del esquema al lado, y mantiene *Open batch* relleno. Solo un esquema que no
existe cuenta como ninguno: cualquier otro fallo de esa lectura no dice nada sobre el proyecto, y la
tarjeta ofrece lo que siempre ofreció.

#### Eliminar un lote

El único control de la barra superior del panel que termina un lote en lugar de hacerlo avanzar, y
el único irreversible, así que va primero entre las acciones del lote, separado por una línea fina
del paso hacia adelante que está al final, discreto hasta que se le apunta o recibe el foco, cuando
toma el color destructivo, y pregunta antes de actuar. Es un solo componente
(`screens/DeleteBatch.tsx`) para que haya una sola forma de expresar qué estados se pueden eliminar,
el alcance del daño y la confirmación, en lugar de una copia a mano de la regla una capa por encima
de la que quita `capabilities.ts`.

La disponibilidad es `delete` en las `allowed_actions` propias del lote. Cuando no está declarada,
el botón está **deshabilitado con el motivo** en su tooltip (la oración es de `withheldBecause`,
compartida con todos los demás controles retenidos en estas pantallas). Eso incluye un lote
`completed`: el botón se queda, deshabilitado, y su tooltip señala un lote de corrección, la ruta a
seguir, *Correct*, a su lado. Decide la declaración, nunca la palabra del estado: un lote completado
cuya declaración sí incluya `delete` (un servidor más nuevo) obtiene un botón activo.

Lo que dice el diálogo es el alcance **verificado** del daño. El lote, sus tareas y el progreso por
fotograma desaparecen; los fotogramas y sus anotaciones se quedan, porque `annotation.asset_id` es
el único padre de una etiqueta y la cascada de un lote no puede alcanzar ninguna. Ambos números que
cita salen de `BatchOut`, que el panel ya cargó; un conteo de *tareas* necesitaría una segunda
solicitud. Tras la eliminación el panel se cierra y quita `?batch=` de la dirección: todo aquello de
lo que trata ha dejado de existir, y la tabla al lado sigue siendo Overview.

#### Preetiquetado: la interfaz para la que se declaró `text_detect`

**El control está en el panel del lote, condicionado a `pre_label` en las `allowed_actions` propias
del lote**, nunca al estado del lote leído localmente, la misma regla que sigue cada control en
estas pantallas. Los fotogramas de un lote se dividen en tareas y una ejecución alcanza los activos
de cada tarea abierta, así que el lanzamiento es una ejecución por tarea abierta, y el diálogo que
se abre desde el panel es sobre el lote ([abajo](#auto-labeling-from-the-overview)). El diálogo que
se construyó primero para esto (sobre una tarea, con título por ambos, *Pre-label BATCH · job N*,
condicionado a `pre_label` en las `allowed_actions` propias de esa tarea) sigue en `ui-core` como
`PreLabelDialog`, y contiene las piezas que el diálogo del lote reutiliza (los ajustes, el listado
del prompt, la casilla de reemplazo), así que todo lo que sigue sobre ellas vale para ambos; ninguna
pantalla de la app independiente monta el lanzamiento por tarea. Es la razón por la que la capacidad
dejó de estar huérfana: una conexión podía declarar `text_detect` desde el día en que la página
Models (entonces llamada Inference) describió la habilidad, y nada en la app se lo pidió nunca a
ninguna hasta que existió este control.

El selector de modelo se limita a las conexiones cuyas `capabilities` incluyen `text_detect`, leídas
de la respuesta HTTP en lugar de adivinadas por un nombre o un ID de modelo, según la regla vigente
de `inferenceQueries.ts`. El campo de confianza tiene `0.35` como valor predeterminado y se llama
**prompt affinity** (afinidad con el prompt), deliberadamente nunca "confidence" ni "accuracy": un
modelo de prompt de texto puntúa lo bien que una región coincide con las palabras que se le pidieron,
la herramienta de sugerencia de un modelo de prompt por puntos puntúa la calidad de la máscara contra
un clic, y ambas usan escalas distintas (37-78% observado en el primero, 68-98% en el segundo), así
que un porcentaje a secas junto a una forma no diría en cuál estaba. El diálogo por tarea declara
cuántos de los activos **de la tarea** están sin tocar, leídos de `GET /jobs/{id}/progress` y nunca
de los conteos del lote, porque eso es lo que la ejecución realmente considerará y un número de todo
el lote aquí ofrecería etiquetar fotogramas que otra persona tiene: un activo ya preetiquetado,
anotado, omitido, en espera de revisión o aceptado se pasa por alto, y una etiqueta que llega entra
como `pre_labeled`, nunca `annotated`, de modo que un anotador corrige la conjetura de una máquina en
lugar de heredarla silenciosamente como trabajo propio.

**El prompt se nombra, y también todo lo que queda fuera de él.** Un conteo de activos no dice nada
sobre qué clases buscará una ejecución, así que un esquema cuyo `vehicle` requiere un atributo
completa una ejecución, no etiqueta ningún vehículo y se lee exactamente como una ejecución que
debería haber etiquetado algo. El diálogo lee `GET /batches/{id}/pre-label?connection_id=` para el
modelo elegido (y de nuevo cuando cambia el modelo, porque un esquema de clases de polígono es un
prompt para un segmentador y un rechazo para un detector) y muestra tres cosas: las clases que pide;
junto a ellas cada clase que no pide, con el motivo (ninguna forma que produzca este modelo, o un
atributo que una predicción no puede aportar); y lo que escribe la ejecución (*Writes boxes.*). Las
listas vienen en la respuesta HTTP en lugar de derivarse del esquema fijado en el navegador, porque
el mismo recorte decide con qué hace realmente el prompt la ejecución. Se muestran de nuevo bajo el
resumen de una ejecución terminada, que es donde realmente se lee una ejecución que no etiquetó nada.
Un esquema sin ninguna clase que se pueda pedir rechaza esta lectura, y el diálogo muestra ese
rechazo y deja `Start` inactivo en lugar de esperar a que la pulsación lo produzca.

**Un modelo que asigna tags a imágenes completas realiza un tipo distinto de ejecución.** El diálogo
lee las `offers` del modelo: cuando cada oferta que responde al esquema fijado es `classify` (la
única de SigLIP 2), la ejecución es una ejecución de clasificación, y el diálogo lo dice por lo que
pregunta. El campo de prompt affinity cede su lugar a **Labels per image**, una elección segmentada
entre *Several* (`multi_label`, el valor predeterminado, el propio del servidor) o *One*
(`single_label`: solo la etiqueta principal, y nada en una imagen que ya tiene un tag), y **Minimum
score**, vacío por defecto. Vacío omite `minimum_confidence`, así que el servidor aplica su mínimo
de clasificación de `0.001` en lugar del `0.35` del detector; un valor escrito de 0 a 1 se envía. El
texto dice que las puntuaciones son similitud en bruto, no probabilidades, que un mínimo más alto
devuelve menos etiquetas, y que una clase que una imagen ya tiene y cualquier imagen que alguien
haya revisado nunca se sobrescriben. El lanzamiento envía `task: "classify"` y `label_policy`, y la
lectura del plan lleva `task=classify`. Un modelo de detección o segmentación no envía ninguna de
las dos claves y conserva `0.35`. Qué ejecución toma un modelo lo decide el modelo elegido, nunca se
adivina: un esquema que mezcla cajas y clases a nivel de imagen ofrece ambos tipos de modelo, el
plan de un modelo de clasificación lista las clases de caja como *no shape this model produces*, y
elegir un modelo cambia los controles. Un modelo de clasificación no es candidato para un esquema
sin ninguna clase a nivel de imagen, ni un detector para un esquema solo de clases a nivel de
imagen; cada uno permanece en el selector, deshabilitado, indicando a qué responde. Las clases cuyos
nombres se leen como la misma palabra se listan como *reads as the same word as ...*. Un modelo que
ofrece ambos tipos sobre un mismo esquema se trata como una ejecución de regiones.

**Reemplazar una pasada anterior es una casilla, desactivada por defecto.** La configuración activa
(el modelo, la prompt affinity mínima, las clases del prompt y el conteo de lo que una ejecución
consideraría) está debajo del resumen que haya escrito el modo, en cada modo en que quede algo que
alcanzar: también durante una ejecución, con sus campos y la casilla deshabilitados, y bajo un
resumen `done`, `stopped` o `failed` siempre que a la tarea le quede un activo sin tocar, haya o no
algo preetiquetado en ella. Cuando la tarea contiene fotogramas preetiquetados, debajo está
**Replace the model labels on N pre-labeled frame(s)**, sin marcar, que dice que los fotogramas que
alguien haya editado, confirmado u omitido en esta tarea, o que otro lote haya confirmado, nunca se
tocan y que esto no se puede deshacer. N es el conteo `pre_labeled` de la tarea, así que incluye
fotogramas que otro lote confirmó: es una cota superior, porque no existe un conteo declarado más
barato. Marcada, la línea del conteo añade que la ejecución también reemplaza las etiquetas del
modelo en esos N fotogramas, y el lanzamiento (`Start`, `Run again`, `Continue` o `Try again`) se
activa. Una tarea sin nada sin tocar y con la casilla sin marcar no tiene ninguna ejecución que
lanzar, así que la pulsación está deshabilitada y el aviso nombra la casilla como lo que daría a la
ejecución algo que hacer. El resumen de una ejecución terminada reporta cuántas regiones de modelo
anteriores reemplazó y cuántos fotogramas dejó intactos porque otro lote los confirmó
(`assets_protected`): fotogramas preetiquetados en una ejecución de reemplazo, y fotogramas sin
etiquetas en cualquier ejecución.

`POST /jobs/{id}/pre-label` responde `202` con una tarea en segundo plano, según el contrato de las
rutas de exportación y descarga de pesos, y el diálogo la consulta exactamente como `ExportDialog`
consulta una exportación: nada aquí espera a que termine la ejecución, pero tampoco nada se cierra
sin que se vea el resultado. Un diálogo reabierto tras una recarga, en una segunda pestaña, o sobre
una ejecución lanzada desde una terminal lee `JobOut.pre_label_run` (la ejecución que la propia
tarea recuerda) en lugar de un ID que un componente haya conservado por casualidad. Cada rechazo que
la ruta puede producir llega al diálogo en prosa: una tarea cuyo lote dejó de estar `in_annotation`
durante la pulsación, una tarea que alguien completó durante la pulsación, una conexión cuyo modelo
responde a lugares y no a palabras, un esquema fijado sin ninguna clase en la que se pueda escribir
una detección, y un runtime local que no está instalado, cuyo mensaje lleva el `pip install` exacto
que hay que ejecutar.

#### Autoetiquetado desde Overview

La palabra del producto para una ejecución de preetiquetado es **auto-label**: la persona lee
*Auto-label*, la API pública y la CLI conservan `pre_label`, y lo que escribe una ejecución sigue
siendo *pre-labeled*. Se ofrece sobre la tabla Batches siempre que algún lote del proyecto declare
`pre_label` en sus propias `allowed_actions` (leído del listado, nunca derivado del estado aquí), y
está ausente en caso contrario.

**Mientras hay imágenes esperando, es una línea entre la franja y la tabla**: un robot en un
recuadro, *233 assets have no labels yet. A model can draft them for you to check.*, luego
**Auto-label them** y una ✕ (*Not now*). El conteo es el `progress.unannotated` de cada lote que
declara la ejecución, dejando fuera un lote que un modelo está preetiquetando ahora (su
`pre_label_run` en cola o en ejecución), así que iniciar una ejecución es lo que hace que la línea
desaparezca. **Not now** la guarda en la franja como un botón de icono discreto (*Auto-label*, su
tooltip *Auto-label 233 assets*) y se recuerda por proyecto en este navegador, junto con el conteo
que se mostraba al pulsarlo: la línea solo vuelve cuando hay más imágenes esperando que ese, es
decir, llegaron imágenes nuevas. Con lotes que declaran la ejecución y nada esperando, no hay línea
y el icono de la franja sigue ofreciéndola, ya que volver a ejecutar sobre trabajo preetiquetado es
legal donde se declara. Ambos abren el diálogo del proyecto sobre cada lote que declara la
ejecución; el menú de fila y el panel de un lote lo abren solo sobre ese lote, titulado *Auto-label*
y el nombre del lote.

La línea llega durante una sesión (un lote aprobado, imágenes importadas) abriendo su fila y
subiendo a su lugar, y se va cerrándola, seguida por la tabla; una página que carga con trabajo
pendiente simplemente la muestra. Al guardarla, su botón viaja a la franja y se convierte en el icono
([`DESIGN.md`](../../DESIGN.md#a-line-that-offers-work)).

El diálogo usa los mismos controles de modelo y prompt affinity que el diálogo por tarea (un
componente, una sola copia del texto, incluidos los controles de clasificación de arriba), luego una
lista de verificación de los lotes que declaran la acción, cada uno con su conteo de imágenes sin
tocar y marcado por defecto cuando ese conteo es mayor que cero. Su botón de inicio dice a qué
llegará (*Auto-label · 233 images*, las imágenes sin tocar de los lotes marcados) y envía
`POST /projects/{id}/batches/pre-label` con exactamente los ID marcados, así que lo que se ejecuta
es lo que se vio. **La selección es por lote y el lanzamiento es por tarea**: la respuesta contiene
una fila por cada tarea abierta de cada lote marcado, y el diálogo lista cada una bajo el nombre de
su lote, con un enlace al panel de ese lote y diciéndolo cuando se unió a una ejecución ya en curso;
un lote dividido en tres tareas se lee como tres filas, `BATCH · job N`. Cada fila sigue su propia
ejecución mediante `GET /background-jobs/{id}`: *Queued*, *Labeling* con su conteo, y luego *Done*,
*Cancelled* o *Failed* con el motivo en prosa. Cuando termina una ejecución, Overview vuelve a leer
el proyecto una vez, con el diálogo abierto o cerrado. La fila del lote en la tabla de Overview
muestra un medidor **Drafting n/m** mientras el `pre_label_run` del lote (la ejecución más nueva
entre sus tareas) está activo, y el diálogo propio de cada tarea lee después la ejecución de esa
tarea. Un rechazo (una versión fijada sin ninguna clase en la que se puedan escribir las formas del
modelo, que nombra el lote que hay que dejar fuera) se muestra en prosa en el diálogo, y no se lanza
ninguna tarea.

#### Revisar un lote preetiquetado

Las etiquetas de un modelo se revisan en el editor de anotaciones, un fotograma a la vez. El panel
del lote muestra el progreso de la ejecución (el medidor **Drafting n/m** de la fila y la línea
*A model is drafting labels* del panel, mientras está activa) y después la proporción terminada, y
nada más sobre ellas: confirmar o descartar las etiquetas de un modelo no está disponible en bloque
en ninguna parte del navegador. En el editor, un fotograma que contiene solo las etiquetas de un
modelo es `pre_labeled`, y uno sin editar ofrece **Confirm labels** (`pre_labeled → annotated`, la
acción `confirm`) desde sus propias `allowed_actions`. Quitar las etiquetas de un modelo es la
eliminación ordinaria del editor, y una nueva ejecución de reemplazo desde el diálogo Pre-label es la
forma de rehacer la pasada de la máquina sobre fotogramas todavía `pre_labeled`. Los umbrales por
clase y un filtro por umbral deliberadamente aún no están aquí.

Continúa con [Flujos y configuración del navegador](browser-workflows.md).
