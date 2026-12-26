# Principios de la interfaz del producto

Usa estas reglas al diseñar pantallas de VisionSet para explorar datos, crear etiquetas y
supervisar el trabajo. [DESIGN.md](../../../DESIGN.md) define la base visual: tipografía, color,
espaciado, movimiento y accesibilidad.

Consulta [Navegación](navigation.md), [El área de trabajo de anotación](annotator.md) y
[El cliente de navegador](../ui.md) para los detalles de cada pantalla.

## Principios

**Primero el escritorio.** VisionSet es una herramienta profesional que se usa en pantallas de
escritorio y portátil, así que una pantalla se diseña primero para una ventana ancha y apaisada y
se degrada desde ahí. Una superficie con paneles (controles junto a una vista previa, una lista
junto a su detalle) usa el ancho que se le da: se ensancha hasta el tamaño útil de su contenido en
lugar de detenerse en una columna cómoda para un teléfono, y gasta la altura en aquello sobre lo que
se trabaja y no en margen vacío. Las tabletas en horizontal conservan todas las funciones, en menos
columnas; el diseño se apila según el ancho de la propia superficie (una consulta de contenedor) y
no adivinando un dispositivo. Un teléfono no es un objetivo: nada puede romperse en uno, pero ningún
diseño de escritorio cede espacio, densidad ni una segunda columna para adaptarse a él.

1. **Primero los datos.** VisionSet es una herramienta de datasets, y toda pantalla a nivel de
   proyecto muestra datos reales (conteos, distribuciones, muestras) antes que configuración. La
   prueba: si una pantalla se renderizara igual para un proyecto vacío y para uno de 100k imágenes,
   está mal. Un editor de esquemas es el mismo documento en ambos casos, por eso no puede ser la
   cara de un proyecto.
2. **Densidad antes que espacio en blanco, en las superficies de datos.** Nuestros usuarios son
   ingenieros de ML y anotadores profesionales que trabajan con ontologías grandes (una ontología
   de cincuenta clases es común). Prefiere listas compactas, tablas y diseños de dos paneles a
   formularios amplios de una sola columna. Esto no autoriza el amontonamiento: autoriza mostrar más
   de aquello a lo que vino el usuario.
3. **Orientado a la acción.** Toda pantalla principal responde "¿qué hago ahora?" con una sola
   acción primaria clara. En una página de proyecto esa acción es anotar, nunca configurar.
4. **Nunca deshabilitar sin explicación.** Un control permanece habilitado y responde con un
   mensaje, o lleva al lado una explicación de qué lo habilitaría, o no se renderiza. Un botón gris
   deshabilitado sin más está prohibido: es una pregunta que la interfaz se niega a responder. El
   corolario también vale a la inversa: un control que existe solo porque podría llegar un callback
   no renderiza nada cuando el callback falta, en lugar de un botón muerto.
5. **Las acciones destructivas declaran su alcance de daño.** Un diálogo de confirmación nombra lo
   que se destruirá, con su conteo: *"Deletes the class and 4,372 annotations across 3 versions."* Un
   diálogo que pregunta "¿estás seguro?" sin decir qué cuesta el sí es un reductor de velocidad, no
   una confirmación. Cuando el conteo no se puede obtener con exactitud, la acción no se entrega con
   un diálogo que adivina.
6. **Los estados vacíos invitan.** Un estado vacío nombra el espacio, lo explica en una línea y
   ofrece la siguiente acción útil con una etiqueta que empieza con un verbo: "Add your first images
   to see stats here", nunca un "No items" a secas. Por lo demás, una sección sin nada no se
   renderiza: ni marcador de posición, ni disculpa.

## Semántica de estados

La base visual define las familias de estado y prohíbe expresar el estado solo con color
([`DESIGN.md`](../../../DESIGN.md)); esta es la correspondencia de referencia del producto. Un estado
elige una intención, nunca un color, y hay **una sola correspondencia en todo el producto**:

| Familia | Estados |
| --- | --- |
| `success` | Hecho, resuelto, exitoso: `annotated`, `accepted`, `completed` de lote, `completed` de ingesta, `succeeded` de exportación |
| `warning` | Esperando a una persona: `review_pending` |
| `error` | Fallido: `failed` de ingesta, `failed` de exportación, un archivo corrupto, un rechazo |
| neutral | No ha pasado nada, o se tomó una decisión y nada está mal: `unannotated`, `skipped`, `draft` de lote, `queued`/`cancelled` de exportación |
| `info` | Hay trabajo en curso: `in_annotation` de lote, `running` de ingesta, `running` de exportación |

Se siguen tres reglas, y cada una fue un defecto real antes de ser regla:

1. **El estilo `error` es solo para errores.** Un fotograma `skipped` y una exportación
   `cancelled` son *decisiones*; pintarlos de rojo le dice a quien eligió un resultado que salió mal.
2. **`warning` significa una sola cosa: algo está esperando a una persona.** No es "en curso": el
   trabajo en curso es el estado sano mayoritario, y colorear de ámbar el estado mayoritario hace que
   una lista de trabajo común se lea como una lista de problemas.
3. **"Terminado" tiene un solo color.** Un lote completado y una ejecución de ingesta completada
   son el mismo hecho sobre dos sustantivos y se leen igual.

**La palabra siempre acompaña al color.** El distintivo lleva su etiqueta, el punto lleva la palabra
al lado, y donde un punto no tiene espacio, el nombre accesible y el tooltip la llevan
(`● annotated · Saved`). El punto por activo también lleva un segundo canal sin color
(`filled` / `ring` / `hollow` / `muted` dice cuánto ha avanzado un fotograma), así que el vocabulario
sobrevive en una pantalla monocroma.

La única grafía de los estados por activo es
`frontend/ui-core/src/screens/batchState.ts` (`PROGRESS_TONE`, `progressDotClass`,
`progressCellClass`). Cada una de las otras familias escribe su propio mapa pequeño junto a sus
propias etiquetas, tipado contra la unión compartida `BadgeTone`, así que un tono nuevo es un error
de compilación y no una diferencia que nadie nota.

## Números

- Los valores estadísticos usan **cifras tabulares**, así un número que se actualiza no desplaza a
  los de al lado.
- Los conteos ≥ 1000 llevan separadores de miles según la configuración regional, mediante una sola
  función auxiliar compartida: `6431` y `6,431` en la misma pantalla es como sale mal una decisión
  tomada en cada punto de llamada.
- Tiempos relativos por debajo de 7 días (`2d ago`), absolutos más allá (`Jan 14, 2026`).
- Un porcentaje derivado de un denominador cero es `0`, nunca `NaN` y nunca oculto.

## Carga y trabajo asíncrono

La base general de retroalimentación (umbrales, visibilidad mínima, prosa para esperas largas) está
en [`DESIGN.md`](../../../DESIGN.md). Encima de ella hay dos reglas de producto:

- **El progreso indeterminado se muestra como prosa, nunca como barra.** Una pista vacía se lee como
  *0%*: una mentira en el único caso en que la verdad es "esto avanza, y nadie puede decir cuánto
  ha avanzado". Una ejecución con total desconocido recibe una frase; la barra aparece cuando hay una
  fracción que dibujar.
- **Un umbral que oculta un estado necesita evidencia de que el estado ocurre**, medida en una
  máquina real y no argumentada desde la percepción. Una demora que no suprime nada compra un
  segundo estado que mantener.

## Listas y filtrado

Toda lista que pueda superar ~20 filas lleva un campo de filtro. El filtrado es del lado del cliente
e instantáneo, coincide con una subcadena del nombre sin distinguir mayúsculas, y nunca oculta el
conteo de lo que descartó.

### Una lista filtrada por lo que habilitan sus elementos

Cuando los elementos de una lista son cosas que una persona configura para que *otra cosa* sea
posible, cada elemento dice qué capacidades habilita, en palabras del usuario, y la lista se filtra
en lugar de dividirse en secciones: una opción por cada dimensión en que varían los elementos, cada
una en **All** hasta que alguien elija, combinadas de modo que un elemento se muestra solo mientras
responda a todas las opciones. Un elemento que habilita dos capacidades es un elemento, no dos
copias. La página Models es el ejemplo. Cuatro reglas la mantienen honesta:

- **Los valores salen del vocabulario de los propios datos**, nunca de una lectura del lado del
  cliente sobre qué es un elemento. En Models eso es `capabilities`, que el servidor deriva de los
  pesos del modelo, y `origin`, que el servidor registra.
- **Un filtro ofrece solo lo que está en la página, y no se ofrece hasta que hay una elección que
  hacer.** Las opciones son los valores distintos que llevan los elementos; una dimensión en la que
  todos los elementos coinciden se omite, porque un desplegable cuyas opciones muestran todas los
  mismos elementos es el control muerto del principio 4 con una etiqueta más amable. El conjunto de
  filtros en pantalla es por lo tanto un dato sobre los datos, derivado en cada renderizado.
- **Nada declarado es invisible.** Un valor para el que el build no tiene texto se ofrece en crudo y
  se muestra en crudo en el elemento, y un elemento que no declara ninguna capacidad igual aparece
  bajo **All**. Un elemento al que ningún filtro llega es un elemento sobre el que nadie puede actuar.
- **Un resultado vaciado declara el hecho y no invita a nada.** Cada opción ofrecida la responde
  algún elemento, así que lo que no dejó nada es la combinación; la página dice *nothing here
  matches*, conserva el conteo de lo que ocultó y ofrece **Clear**. La acción dominante de la vista
  permanece en el encabezado.

Un filtro de texto que cruza una lista así acota lo que muestran los filtros, y se rige por la misma
regla del resultado vaciado.

## Pestañas

Una sola forma de pestaña en todo el producto (la primitiva `Tabs` de `@robomous/ui-core`): una fila
sobre una línea fina de ancho completo; la pestaña activa lleva una regla de acento de 2px apoyada
en esa línea, más texto en color de primer plano; una pestaña inactiva no lleva borde, relleno ni
sombra, y recibe un relleno sutil al pasar el cursor o enfocarla. La pestaña inactiva conserva el
mismo borde de 2px en `transparent`, así que seleccionar una no desplaza la fila. Deliberadamente
**no hay aumento extra de peso** en la pestaña activa: el color y la regla ya lo comunican, y una
segunda señal recalcula las métricas de la fila sin necesidad.

**El espacio entre una barra de pestañas y su contenido pertenece al slot de contenido de la
primitiva, y a nada más**: una sola declaración, y un consumidor no debe agregar un espacio propio.
La primitiva es su dueña porque esa es la dirección que nadie puede olvidar. Conoce dos valores: el
conmutador segmentado conserva los 8px de Nova, y una barra `line` (navegación sobre el contenido de
una página, como en la tira del proyecto por debajo de `lg`) toma la unidad de diseño, 16px. Se
verifica midiendo, no con una cadena de clases.

Ningún panel repite el nombre de su propia pestaña como título: la pestaña ya rotula el panel, así
que un título con la misma palabra es un tartamudeo tanto para un lector como para un lector de
pantalla. La única excepción es una barra de pestañas que sea la forma de la barra de herramientas
de secciones en un viewport angosto (las secciones de un proyecto por debajo de `lg`), donde cada
sección es una página con su propio `h1`, y la tira es la manera en que la barra se angosta y no un
conjunto de paneles.

## Reglas de pantalla

### Home

**La app independiente no lo monta.** Se eliminó la ruta Home: `/` redirige a la lista de proyectos,
y la barra lateral no tiene entrada Home. `HomeScreen` y `GET /home` todavía existen (una pantalla
reutilizable de `ui-core` y su lectura de API), y lo que sigue los describe para un host que la monte.

Home es la portada del workspace y responde una pregunta distinta a la de una lista: una lista
responde *qué existe*; Home responde **qué está esperándome, y por dónde sigo**, cosa que ningún
proyecto puede responder por sí solo. No tiene nada acotado a un proyecto; cada fila es un puntero, y
presionarla va a la pantalla dueña del elemento.

- **Dos estados.** Un workspace sin proyectos renderiza una invitación y nada más: un título, una
  línea de texto, la acción dominante **Create Project** y tres tarjetas discretas que nombran el
  ciclo (ingest, annotate, release) sin controles. Una vez que existe un proyecto, este estado no
  vuelve nunca, y el tablero se renderiza con ceros reales dondequiera que los números sean de verdad
  cero.
- **Una sección sin nada no se renderiza**: está ausente, no hay marcador de posición. Las tarjetas
  estadísticas son la excepción deliberada: un conteo de cero es una medición, y unas tarjetas que
  aparecieran y desaparecieran harían saltar la columna lateral en cada visita.
- **La tarjeta para retomar** nombra un proyecto, un lote, un conteo en cifras tabulares y una imagen
  del fotograma que abriría. Contiene la acción dominante de la vista. Se ordena según cuándo alguien
  trabajó por última vez en el lote; los lotes sin trabajo registrado quedan detrás de todos los que
  tienen alguno, ordenados entre sí por progreso.
- **La etiqueta es determinante, y la elige la respuesta HTTP.** La tarjeta renderiza una de tres
  promesas: **Continue Annotating** (un fotograma que nadie ha juzgado), **Review Annotations**
  (etiquetado terminado, fotogramas esperando a un revisor), **Open Batch** (nada que abrir en el
  editor). Las dos primeras van al editor, la tercera al panel del lote en el Overview del proyecto: un
  botón que asegurara un fotograma que no existe aterrizaría en algo vacío. Cuál aplica lo decide el
  kernel y va en la respuesta, porque un juicio escrito una vez en el kernel y otra en el navegador es
  un juicio que se desvía.
- **Las filas de atención** son de una línea cada una: un lote que contiene fotogramas esperando
  revisión, un lote que contiene fotogramas que un modelo etiquetó y nadie ha leído, una tarea en
  segundo plano fallida, una en ejecución. Las dos filas de lote no deben leerse igual (la primera
  espera a un *revisor*, la segunda a un *anotador*), y un lote que tiene ambas cosas recibe ambas
  filas, ya que una línea no puede pedirles algo a dos personas. Cualquiera de las dos abre el panel
  del lote en el Overview del proyecto, donde están sus tareas y cada una se abre en el editor. Una fila
  de tarea en segundo plano no enlaza a ningún lado y lo dice al no ser un enlace: ninguna pantalla
  muestra una tarea en segundo plano, e inventar un destino sería el botón muerto del principio 4 con
  una etiqueta más amable.
- **Activity** es una proyección sobre marcas de tiempo que ya existen, nunca un registro de eventos,
  limitada a unas ocho y con las más nuevas primero. El texto no debe exagerar lo que registra una
  marca de tiempo: una fila de ingesta informa *los últimos datos que llegaron*, no que una ejecución
  terminó, y una fila de esquema informa que se creó una versión, porque cuál versión está activa se
  deriva.
- **La acción dominante sigue al estado.** El primer uso ofrece Create Project. Un workspace con algo
  por dónde seguir ofrece la acción a la que se haya resuelto la tarjeta para retomar, y el New
  Project del encabezado retrocede a un tratamiento secundario detrás de ella. Solo un workspace sin
  nada abierto (todos los lotes terminados, nada esperando a un revisor) ofrece New Project como
  acción dominante. El llamado a la acción del primer uso abre el mismo diálogo que abre el botón de
  la lista de proyectos, en lugar de navegar a la pantalla que lo contiene: un botón rotulado
  *Create Project* que solo se moviera a otro lado prometería una acción que no realiza.

### Superficies de proyecto

La vista de proyecto es la cara de un proyecto, y el principio 1 es la regla que existe para cumplir.

**La identidad del proyecto es la pestaña de proyecto abierto** ([navigation.md](navigation.md),
*Dentro de un proyecto*): la pestaña nombra el proyecto, así que una sección abre directamente con su
propio título, sin línea de antetítulo encima. **Un chip sin datos se omite, nunca se renderiza como
marcador de posición**: inventar un campo para llenar un chip, o renderizar `Unknown`, es el error de
"No description." con un borde alrededor; la versión del esquema, por ejemplo, se lee en la tarjeta
*Annotations* de Overview como `schema v4` y como `no schema yet` cuando no hay ninguna. La
descripción se muestra solo en Overview, bajo su línea de metadatos, **si la hay**; si no, renderiza
*nada*, porque "No description." gasta una línea hablándole a alguien de un campo y no de su
proyecto. El encabezado de cada sección lleva una frase simple bajo su título; cuántos datos contiene
el proyecto lo dicen el número *Assets* de Overview y el total propio de la sección Assets, no un chip.

La navegación lleva aquello de lo que trata la sección abierta, y el menú de desbordamiento (`⋯`) el
resto; el encabezado propio de cada sección lleva las acciones de esa sección como `secondary`,
alineadas a la derecha. Overview es el único lugar donde, en cambio, las acciones están en la página:
los lotes no tienen sección propia, así que lo que actúa sobre ellos está sobre la tabla Batches,
junto a los lotes sobre los que actúa: el Auto-label de todo el proyecto, como una línea mientras hay
imágenes en espera y como un icono en su fila de herramientas una vez que esa línea se ha ocultado, y
al final de la banda **Add images** y **Annotate** ([navigation.md](navigation.md), *Dos tableros*).
En Overview la acción dominante es **Annotate**, porque el principio 3 pregunta qué vino a hacer el
usuario y la respuesta nunca es "cambiarle el nombre a esto".

**Annotate tiene tres formas, y el costo de la elección sigue a la ambigüedad.** Sin ningún lote
abierto para anotación no hay a dónde enviar a nadie, así que el botón está ausente: el principio 4, en
lugar de un control deshabilitado que nunca dice qué lo habilitaría. Add images sigue disponible junto
a él como un botón de icono `ghost` discreto, antes de él al final de la banda, con un solo camino a
él por sección: la banda en Overview (la primera entrada del menú de desbordamiento mientras la banda
no se pueda dibujar, y el enlace de su primer paso mientras el proyecto no tiene imágenes), la barra en
Images y el menú de desbordamiento en Classes y Dataset. Con exactamente uno, salta directo ahí: a la
única tarea de ese lote cuando tiene exactamente una, y a su panel para elegir una tarea en otro caso,
ya que un lote dividido en varias es una segunda elección que nadie ha hecho aún. Con dos o más dice
`Annotate ▾` y abre un menú de esos lotes, cada fila con el nombre del lote, su conteo restante y la
versión del esquema que tiene fijada. La flecha no es decoración: un botón que abre una elección no
debe tener la forma de uno que salta. La versión fijada se gana su lugar porque el lote que elijas
decide bajo qué esquema anotas. Nunca un valor predeterminado silencioso, ni uno recordado de la vez
anterior: el destino de un control no puede ser una función del historial de la sesión.

**El primer uso renderiza exactamente una invitación, guiada por el estado del proyecto.** Sin clases
ni imágenes invita a agregar imágenes (nombrando el otro orden debajo, en prosa, porque ambos son
legítimos; las imágenes van primero porque son lo que Overview tiene para mostrar); con clases y sin
imágenes vuelve a invitar a agregar imágenes; con imágenes y sin clases invita a las clases. Un
proyecto con ambas no recibe invitación y es la consola. **Guía y nunca condiciona**: Add images y
Classes siguen accesibles de forma independiente en todo momento, y donde la invitación tiene la
acción dominante de la página, la navegación hace retroceder su propio Add images a un tratamiento
secundario.

### El versionado es a demanda, no modal

Editar clases va primero; el versionado aparece cuando hay algo que versionar. Mientras el borrador
coincida con la versión vigente no hay nada que guardar, así que nada en la página ofrece hacerlo: la
sección Classes es su tabla, y la versión vigente se nombra en la barra del proyecto (*Version 1 in
force*) y en el botón **History** de la banda (*History · v1*). La primera edición levanta una **barra
de confirmación** al pie de la sección (cuántos cambios, un **Review** de ellos, **Discard** y **Save
version N+1**), nunca un diálogo, un tooltip ni un botón de guardar deshabilitado: lo que haría guardar
está en la barra antes de presionarlo. Su altura está reservada, esté visible o no, así que nada se
mueve cuando sube, y mientras está abajo es inerte. Una línea de estado siempre presente (*Version 1
active · unsaved changes create v2*) le dice a un lector de pantalla lo que la barra le dice a la
vista. Mientras la barra está arriba, su Save es el control relleno de la página y el **New** de la
banda retrocede a `outline`, así que se mantiene un solo control relleno; Save nunca se deshabilita
por "nada que guardar": guardar nada responde con un toast y no emite ninguna petición.

## Contratos de componentes

Contratos de presentación, todos en `ui-core`, todos solo de datos: sin consultas y sin router:

| Componente | Contrato |
| --- | --- |
| `StatCard` | Etiqueta atenuada en tamaño meta sobre un valor grande, superficie teñida, sin borde. Se usa en cuadrículas de 3–4. Línea de contexto opcional bajo el valor. |
| `DistributionBar` | Una fila de un gráfico de barras: muestra de color · etiqueta de ancho fijo · barra proporcional en el color de la clase · conteo alineado a la derecha. Todas las barras de un gráfico comparten una sola escala de valor máximo. |
| `ClassListRow` | Muestra de color + nombre + una línea secundaria `geometry · count`. Seleccionada = fondo teñido + regla de acento izquierda de 2px que cubre toda la altura de la fila. La fila entera es el objetivo del clic y un `<button>` real, excepto cuando lleva chips de forma, que son objetivos de presión y no pueden anidarse dentro de un botón: esa fila es un `role="group"` con un botón interno de nombre, al que se accede con el mismo identificador `-name` en ambos marcados. Una fila que lleva un rechazo nunca toma la forma de grupo, porque solo el botón puede deshabilitarse. |
| `EmptyState` | Un dibujo + un título que nombra el espacio + una línea de texto + un llamado a la acción que empieza con verbo. Nunca un "No items" a secas. No es una tarjeta: sin borde ni relleno alrededor del estado. El dibujo es una ventana discreta (tres puntos, una regla, líneas esqueleto) con una tarjeta levantada delante, más ancha que ella, que contiene aquello para lo que es el espacio, con un elemento en coral de Robomous (verde solo para éxito, rojo solo para un error). Un motivo por espacio (projects, images, classes, models, dataset, versions, batches, search, success, error); un espacio sin motivo propio usa el motivo simple, cuya tarjeta frontal contiene un icono. `compact` lo dibuja a cuatro quintos, para un panel, un panel deslizante o un formulario; `inline`, donde una tabla o una lista no tiene filas (o ninguna coincide), dibuja solo la tarjeta frontal y lee el título y su línea como una sola frase. El estado vacío propio de una vista (`place="top"`) (Assets y Classes de un proyecto vacío, una página Projects o Models vacía, una búsqueda o filtro que no coincide con nada, que toma el lugar de la cuadrícula) se ubica en un solo punto de la pantalla, siempre en el tamaño predeterminado: la misma caja en los mismos píxeles sea cual sea la vista, en el centro de la pantalla (un estado típico, con dibujo, título, una línea y un botón, centrado en él, de modo que uno más largo crece hacia abajo sin mover su dibujo) y, en una pantalla demasiado baja para eso, justo debajo del marco de la interfaz, restando el marco adicional de cada vista; en todos los anchos, ya que por debajo de `lg`, donde la navegación de un proyecto se convierte en una tira de pestañas, una página de lista deja el espacio de la tira (`.vs-empty-top`, asegurado por `frontend/app/e2e/empty-states.spec.ts`). El Overview de un proyecto vacío dibuja sus pasos en el mismo punto en lugar de un dibujo (`docs/content/ui.md`, Overview). El dibujo se asienta pieza por pieza, una sola vez: la ventana como escenario, la tarjeta frontal subiendo sobre ella, la pieza coral aterrizando primero, y cada una de las otras apareciendo en su lugar según su distancia de ella, con resortes (`patterns/empty/settle.ts`); las palabras siguen en orden de lectura. El estado de una fila de tabla llega en un solo paso. La tarjeta frontal se eleva 2px mientras el puntero está sobre la invitación; con movimiento reducido, el dibujo y las palabras solo aparecen con un fundido. El dibujo es decoración y está oculto para la tecnología de asistencia. |
| `ErrorPage` | Una página que no puede ser lo que se pidió (una dirección donde no vive nada, "No such page"; un registro que ya no está, "No such project", "No such job": un 404, que es una respuesta, así que nunca Try again; una pantalla que dejó de funcionar, la red ante fallos `ErrorBoundary`) como un solo bloque en el centro de la pantalla: el canvas, un título, una línea y **una** salida. La lista de proyectos para los dos primeros, como un enlace dibujado como enlace (`WayLink`, con la flecha apuntando hacia atrás), nunca un botón relleno, ya que ir a algún lado no es una acción, y que se abre en una pestaña nueva como cualquier otro; Try again para el tercero, y solo cuando reintentar no sirvió, Reload the page en su lugar. El Back del navegador ya está ahí, así que nunca es un segundo botón, y un host sin a dónde enviar a nadie no dibuja ninguno. La página del proyecto reemplaza todo su marco (sin pestañas sobre un proyecto inexistente, sin ninguna sección rechazando debajo), y la del editor de anotaciones llena la ventana. El canvas (`patterns/error/ViewfinderArt.tsx`) es una calle en grises con un contorno interior y grano de película, así que se lee como una foto, bajo una caja delimitadora en el coral de los estados vacíos (rojo para una pantalla fallida): en una página inexistente, la caja mira alrededor una vez (el auto, la señal, el edificio, cada uno etiquetado por lo que es) y vuelve al cielo preguntando por el último segmento de la dirección; luego es del puntero, se ajusta a las cosas como lo hace una herramienta de etiquetado y lo sigue por el cielo con una retícula, y un clic mira ahí y dice que no encontró ninguna página. Un registro que ya no está es el contorno discontinuo del auto con la caja enganchándose a él; una pantalla fallida se desalinea en tres bandas con una costura roja en cada corte. Con movimiento reducido nada se desplaza por sí solo. Decorativo y oculto para la tecnología de asistencia; asegurado por `frontend/app/e2e/error-pages.spec.ts`. |
| `ThumbnailGrid` | Mosaicos cuadrados, separación de 6px, radio pequeño. El último mosaico se convierte en un desbordamiento `+N` que enlaza hacia adelante. Las miniaturas faltantes muestran un icono de foto sobre un relleno sutil, nunca un glifo de imagen rota. |
| Chip | La primitiva `Badge` de `@robomous/ui-core`, que ya es uno. Gana variantes; no se reimplementa. |

**El color de clase es un dato, no marco de la interfaz.** Aparece como una pequeña muestra o una
barra delgada y nunca inunda una tarjeta ni una fila: la regla de contenido antes que marco aplicada a
un color que eligió el *kernel*. La única derivación vive en `frontend/ui-core/src/palette.ts`
(`classColor`, primero el color del esquema, si no un hash del nombre); una segunda ruta de derivación
es un defecto.

**Un selector de geometría agrupa sus opciones por categoría, y la categoría es solo de
presentación**: el kernel no acepta ningún concepto de categoría, porque un segmento de mercado no es
un concepto del dominio. El único mapa es `frontend/ui-core/src/data/geometryCategory.ts`, declarado
total sobre la unión generada `GeometryType`, así que una geometría sin categoría hace fallar el build
en lugar de caerse en silencio de una lista; los títulos son etiquetas no seleccionables, y una
categoría sin nada debajo no renderiza ninguno.

**Una opción que es un identificador más los datos sobre él ocupa dos líneas**: el identificador en el
rol de etiqueta y los datos debajo en el rol meta. Es la prop `meta` de `SelectItem`, así que el
disparador cerrado muestra las mismas dos líneas que la lista abierta; el disparador crece para que
quepan, dejando cada select de una línea en la altura de control del contrato. **Nada se trunca**: un
identificador cortado a la mitad no es un identificador, así que uno largo pasa a otra línea.

## Especificaciones de diseño (implementación actual)

La base visual define los *principios* de diseño ([`DESIGN.md`](../../../DESIGN.md)); los valores
exactos de abajo son decisiones a nivel de pantalla de la implementación actual y se definen aquí.

- **Anchos de página**: listas/tableros/detalle `max-w-page` (`--container-page: 96rem`, una extensión
  de diseño en `@theme inline`, que consume `PaddedContent` de `ui-core`, la única declaración que
  comparten el área con margen y el marco del proyecto); formularios/configuración `max-w-3xl`;
  centrado, `px-4 md:px-6 py-6`. Dentro de un proyecto el contenido conserva esa columna bajo una barra
  de herramientas de secciones de 40px que abarca el área de contenido en `lg` y superiores: solo
  navegación y el único control relleno, ya que la identidad no está en ella.
- **Anchos de diálogo**: el `max-w-lg` predeterminado de la primitiva para una confirmación o un
  formulario de campos individuales apilados; `max-w-2xl` para un formulario cuyos campos van lado a
  lado (su cuadrícula se divide en un punto de quiebre de *viewport*, así que la caja debe ser lo
  bastante ancha para una división que no puede impedir); `max-w-3xl` para un diálogo cuyo contenido
  es una cuadrícula y no un formulario. Tres tamaños; un cuarto necesita una razón escrita y no un
  valor elegido a ojo, y el editor de recetas es ese caso: un área de trabajo de controles junto a
  una vista previa, de `min(96rem, 100vw - 2rem)` de ancho y `min(64rem, 100dvh - 2rem)` de alto,
  porque sus dos paneles y la lista de operaciones son el trabajo y no un formulario sobre él. **Todo
  diálogo cuyo contenido crece con los datos lleva `max-h-[85vh] overflow-y-auto`**: un diálogo
  centrado más alto que el viewport se desborda por ambos bordes y se lleva consigo su propio pie, lo
  que no es un estado del que una persona pueda recuperarse.
- **Encabezado de página**: título y subtítulo a la izquierda, acciones a la derecha, línea fina
  debajo, margen a escala de sección abajo.
- **Cuadrículas**: tarjetas con `gap-6`, 2/3 columnas según el punto de quiebre; 16px es la unidad de
  diseño predeterminada, 24px separa las secciones de página. Detalle a dos columnas: `1fr / 320px`,
  apiladas por debajo de `lg`. Puntos de quiebre 640 / 768 / 1024 / 1280.
- **Los anchos de la barra lateral** están con las demás reglas de la barra en
  [navigation.md](navigation.md).
