# Anotaciones

Una anotación etiqueta un activo. Registra una clase, una geometría, atributos y la procedencia.
Para crear o editar etiquetas, usa una tarea de anotación abierta. `AnnotationService` comprueba
que el lote, la tarea y el progreso del activo permitan la escritura, y luego valida cada etiqueta
contra el [esquema](schemas.md) fijado del lote.

```python
from visionset.kernel.domain import Annotation, BboxGeometry
from visionset.kernel.services import AnnotationService, JobService, WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    annotations, jobs = AnnotationService(workspace), JobService(workspace)

    for asset in jobs.next_pending(job.id, 20):
        annotations.add(
            job.id,
            [
                Annotation(
                    asset_id=asset.id,
                    label_class="sign",
                    schema_version=1,  # ignored — the batch's pin is stamped in
                    geometry=BboxGeometry(x=12.0, y=40.0, width=80.0, height=64.0),
                    attributes={"occluded": False, "weather": "wet"},
                    provenance="human",
                )
            ],
        )
        # the asset moved to `annotated` on its own; no jobs.mark needed

    jobs.complete(job.id)
```

## Las violaciones del esquema son un rechazo estricto, al escribir, en el kernel

No una advertencia, no la buena fe de una interfaz, no un reporte nocturno. Cada escritura se
valida antes de guardar nada, y la llamada completa se revierte ante el primer rechazo.

| Rechazo | Cuándo |
| --- | --- |
| `LabelClassNotInSchema` | La clase no está en la versión fijada. Se compara por nombre **exacto**. |
| `DisallowedGeometry` | La geometría no es una de las que acepta esa clase. |
| `MissingRequiredAttribute` | Un atributo `required` no tiene valor. Un `default` *no* se rellena. |
| `UnknownAttribute` | La anotación trae un atributo que la clase no declara. |
| `InvalidAttributeValue` | Tipo incorrecto para su categoría, o fuera de las opciones de un `select`. |
| `DuplicateClassificationTag` | Un segundo tag del activo completo de una clase que el activo ya tiene (ver abajo). |
| `KeypointCountMismatch` | Una etiqueta de puntos clave cuyos puntos no son los de la especificación de la clase en cantidad y orden (`KEYPOINT_COUNT_MISMATCH`). |
| `AnnotationGeometryOutOfBounds` | Una figura sin ninguna superposición con el marco de su activo, o una máscara que no tiene el tamaño del activo (`ANNOTATION_GEOMETRY_OUT_OF_BOUNDS`). Una figura que cruza el borde se guarda como se dibujó; recortarla es trabajo del exportador. Un tag no tiene marco del que salirse. |

Todos comparten `InvalidAnnotation`, así que una interfaz responde 422 sin enumerarlos. Capturar
la clase base es seguro aquí de una manera en que capturar `DestructiveSchemaChange` no lo es:
ninguna opción anula ninguno de estos, así que no hay nada que reintentar en un bucle. El remedio
es corregir la anotación, o escribir una versión del esquema que la describa.

La regla de geometría es **por clase**, no por versión: una `LabelClass` declara un conjunto de
`geometries` y esto es la pertenencia a *ese* conjunto. `SchemaService.allowed_geometries` es la
unión de las clases de una versión: la respuesta correcta a "¿qué puede dibujar este proyecto?" y
la herramienta equivocada aquí, donde dejaría pasar un polígono bajo una clase solo de cajas.

Que una clase acepte más de una figura es normal, no un caso límite: la misma señal merece una
caja a lo lejos y un contorno de cerca, y es una sola clase en ambos casos. Qué figura lleva una
etiqueta dada es asunto de la propia anotación. Consulta [schemas.md](schemas.md).

## La versión es la del lote, no la del proyecto

```python
schemas.create_version(project.id, [...])  # the project is now on version 2
annotations.add(job.id, [...])  # still judged by version 1
```

El trabajo se juzga contra `Batch.schema_version`, fijada en la aprobación y movida solo por un
`repin` explícito ([batches.md](batches.md)). Ese es justamente el sentido de fijarla: un esquema
que evolucionara a mitad del lote cambiaría las reglas del trabajo ya en curso. Consulta
[batches.md](batches.md).

El servicio **estampa** esa versión en lo que guarda, del mismo modo que deja que `id` se genere
solo: lo que quien llama haya puesto en `schema_version` se reemplaza, porque la versión fijada es
un hecho del lote y no una opinión de quien escribe. `update` hace lo mismo con `asset_id`: gana
el guardado, porque mover una etiqueta de un activo a otro es una eliminación y un alta, no una
edición.

`Annotation.schema_version` sigue siendo un campo obligatorio con `ge=1`, así que quien llama
tiene que escribir *algún* número ahí y bien puede ser `1`. El modelo no puede darle un valor
predeterminado: una `Annotation` no sabe en qué lote está a punto de escribirse, la misma razón
por la que el modelo tampoco puede validar la clase, la geometría ni los atributos.

## Cada llamada es todo o nada

`add`, `update`, `delete`, `enter_unreviewed` y `add_imported` reciben cada uno una secuencia y se
ejecutan en una sola transacción.
Un payload con una caja incorrecta no guarda nada: un activo etiquetado a medias no es un estado
al que quien llama pueda llegar.

`add` sobre una secuencia vacía no hace nada, igual en el SDK, REST (`[]`, un 201 con `total: 0`),
la CLI (archivo `[]`) y MCP: la tarea aún debe existir y su lote estar en `in_annotation`, así que
una tarea desconocida o un lote cerrado se rechazan como en cualquier escritura, pero no se guarda
nada, no se publica ningún evento y ninguna tarea, lote ni activo cambia de estado; el inicio
automático de MCP tampoco se ejecuta.
`update` y `delete` siguen rechazando una lista vacía en la CLI y MCP.

Esa es también la razón por la que cada uno publica exactamente un
[`AnnotationsWritten`](events.md) después de la confirmación, con el nombre de su operación: uno
por llamada, no uno por caja, porque la llamada es lo que ocurrió. `enter_unreviewed` llama `add`
a su operación, igual que el propio `add`: en ambos casos llegan filas nuevas, y el evento no
indica qué progreso dejó la escritura.
`add_imported` no publica ninguno: escribe en un borrador, que no tiene tarea que nombrar, y el
[`BatchApproved`](events.md) que sigue a la importación es el evento que declara que el trabajo
existe.

## Los atributos se identifican por su nombre exacto

```python
attributes = {"occluded": False, "weather": "wet"}
```

Las claves son exactamente `Attribute.name`, y por eso ese campo se guarda sin espacios en los
extremos: un espacio final sería un segundo atributo que nadie puede ver. Es la misma comparación
por nombre exacto que usa el clasificador de cambios, por la misma razón (consulta
[schemas.md](schemas.md)).

Si un valor es aceptable lo decide `Attribute.rejects`, el único método que lo responde, y es el
mismo contra el que se comprueba el `default` propio de un atributo. Un valor y un predeterminado
nunca pueden medirse con criterios distintos.

## Los tags del activo completo no tienen coordenadas, y hay como máximo uno por clase

Una clase ``classification_tag`` produce una anotación cuya geometría tiene **cero campos**. Dice
algo sobre el activo, no sobre un lugar en él ("este fotograma es de noche"), así que no tiene
nada que mover, nada que redimensionar ni vértices.

Por eso también **un activo tiene como máximo un tag de una clase dada**. Dos cajas bajo una
clase son dos hechos, porque cada una tiene sus propias coordenadas; dos tags de una clase son la
*misma afirmación hecha dos veces*. Desde #121 el kernel lo impone:

- un **índice único parcial** sobre `(asset_id, label_class)`, restringido a la geometría de tag,
  de modo que el segundo no puede guardarse;
- `AnnotationService.add` y `.update` lo rechazan primero, con `DuplicateClassificationTag` (el
  sexto rechazo `InvalidAnnotation` de la tabla de arriba), así que quien llama recibe una oración
  y un `index` en lugar de un fallo de restricción sin procesar;
- la comprobación se ejecuta **dentro de una llamada** además de contra el almacén, porque `add`
  es todo o nada y de otro modo el índice rechazaría al confirmar, cuando ya no se puede
  reconstruir la posición culpable.

Está en la familia `InvalidAnnotation` aunque es el único de ellos que lee el almacén, porque el
*remedio* es el de la familia: corregir la anotación. No hay ninguna opción que lo anule ni un
estado que cambiar antes: el tag ya está ahí. El estado es **422 y no 409** por la misma razón:
409 significa "cambia el estado y vuelve a enviar", y eliminar el tag existente para añadir uno
idéntico no es un remedio que alguien quiera.

`AnnotationService.update` aún puede *mover* un tag a otra clase, y una actualización de un tag
que no cambia nada no es un duplicado: la fila que se reemplaza sale de la comparación antes de
que se juzgue su reemplazo.

**Una migración colapsó los duplicados que los workspaces ya tenían**, porque eran legales antes
de que existiera el índice y negarse a abrirlos habría dejado al propietario con un remedio que no
puede aplicar: este producto no incluye una consola SQL. Sobrevive solo como historia: toda la
cadena anterior a la primera versión se colapsó en la línea base, así que
`uq_annotation_asset_classification` se declara en `_tables.py` y una base de datos nueva se crea
con él. Vale la pena dejar registrada la regla que aplicó: sobrevivía el `id` lexicográficamente
menor, un desempate arbitrario por construcción (las filas son una sola afirmación), elegido por
ser determinista, para que dos máquinas que migraran la misma copia de un workspace coincidieran.
Podía descartar un mapa `attributes` distinto en la fila perdedora, algo que se declaraba en lugar
de ocultarse. Consulta [persistence.md](persistence.md#migrations-and-format_version).

La regla propia del editor de anotaciones (`core/interaction/tags.ts`) no cambió y ahora es un
reflejo en lugar de una compensación: `tagCommand` sobre una clase que ya tiene tag devuelve un
comando que no cambia nada, así que nunca se *solicita* un segundo tag, y `untagCommand` sigue
quitando todos los tags de la clase.

**Revisar los tags de un modelo no escribe nada nuevo.** El editor lista cada tag con su procedencia
y, en el caso de un tag de un modelo, su `confidence`: un puntaje de similitud sin procesar del
clasificador, no una probabilidad calibrada. *Reject* elimina esa anotación del modelo por su ID, de
forma que se puede deshacer; el tag de una persona nunca se toca, sea cual sea su clase. *Accept* es
una marca que conserva la sesión del editor: no se guarda, no cambia la procedencia (una
actualización rechaza ese cambio, arriba) ni mueve el progreso; el *Confirm labels* propio del
activo (`pre_labeled → annotated`) es lo que registra la revisión. Una revisión puede limitar el
fotograma a una etiqueta (*single-label*); esa es una elección del editor hecha durante la revisión,
no una regla del kernel, que permite un tag por clase y cualquier número de clases. Empieza en
multietiqueta en cada tarea, porque el `label_policy` de la ejecución no se guarda. Con
single-label, activar un tag (con su chip o con un dígito) no está disponible mientras haya otro tag
de una persona o aceptado, *Confirm labels* se rechaza mientras haya más de un tag en el fotograma,
y no se elimina nada en lugar de la persona. Consulta [el editor de
anotaciones](ui/annotator.md#reviewing-model-labels).

## Una polilínea puede declarar cuáles de sus vértices son visibles

`PolylineGeometry.visibility` es un dato opcional por vértice: un `VertexVisibility` por punto, en
el orden de los puntos. Los tres estados son los de la visibilidad de puntos clave de COCO, con los
enteros de COCO en la API pública:

| Valor | Estado | Significa |
| --- | --- | --- |
| `0` | `unlabeled` | nadie juzgó este vértice |
| `1` | `occluded` | juzgado, y oculto |
| `2` | `visible` | juzgado, y visto |

**Solo esos enteros.** Un estado se acepta solo como el entero JSON `0`, `1` o `2`: `true`, `"2"` y
`2.0` se rechazan en lugar de convertirse (de otro modo un booleano se leería como `1` y guardaría
`occluded` para un cliente que quiso decir "visible"). Un `null` explícito para la lista completa
también se rechaza; lo desconocido es la clave ausente. La misma regla vale en REST (422
`VALIDATION_ERROR`), por MCP y en el propio modelo del kernel.

**La ausencia es una respuesta en sí.** Una polilínea sin `visibility` significa que nadie lo dijo,
no "todos los vértices visibles", y la clave se **omite** de toda respuesta, fila guardada y
manifiesto de release en lugar de escribirse como `null`. Eso mantiene una polilínea sin ella
idéntica byte por byte a una guardada antes de que existiera el campo, así que no cambió ningún
hash de manifiesto (consulta [releases](releases.md#the-manifests-own-format-version)).

**La longitud debe coincidir con `points`.** Una lista que nombre más o menos estados que los puntos
que hay se rechaza al construir la geometría (un 422 `VALIDATION_ERROR` por REST, un error de
entrada por MCP) y nunca se rellena ni se trunca para ajustarla. Una actualización reemplaza la
geometría completa, así que le toca a quien llama enviar ambas listas juntas: una actualización que
mueve un punto conserva el `visibility` que envíe, una que añade un punto sin extender `visibility`
se rechaza, y una que omite `visibility` lo borra. **Para conservarlo, reenvíalo**, copiado de la
anotación guardada y ajustado junto con los puntos. Nada en la respuesta de una actualización
advierte que se descartó, así que la descripción MCP de `update_annotations` y el recurso
`visionset://annotation-geometry` lo dicen de antemano, igual que el esquema REST `PolylineBody`.

El preprocesamiento la mantiene alineada: un cambio de tamaño o un volteo mueven los puntos y
conservan la lista sin cambios, ya que ninguno reordena los vértices. Un giro nunca se encuentra
con una: `rot90` y `rotate` rechazan las polilíneas sin más (consulta
[preprocesamiento](preprocessing.md)). De los formatos de exportación solo `openlane-2d` tiene un
espacio por vértice, y su importador lo vuelve a leer; consulta
[releases](releases.md#the-lane-formats).

## Una caja rotada es un centro, un tamaño y un ángulo

`obb` (#1160) es un rectángulo girado en el plano de la imagen, en **píxeles** del activo (x hacia
la derecha, y hacia abajo): su propia variante, no una `bbox` con un ángulo, de modo que ningún
código que lea una caja alineada a los ejes puede alcanzarla. Tiene cinco campos:

| Campo | Significado |
| --- | --- |
| `cx`, `cy` | el centro del rectángulo |
| `width`, `height` | las longitudes de sus lados, cada una finita y estrictamente mayor que cero |
| `angle` | radianes: el lado del ancho va a lo largo de `(cos angle, sin angle)` y el lado del alto a lo largo de `(-sin angle, cos angle)`. Con y hacia abajo, un ángulo positivo gira en sentido horario en pantalla |

Las cuatro esquinas, en orden, son `c - w/2·u - h/2·v`, `c + w/2·u - h/2·v`, `c + w/2·u + h/2·v`
y `c - w/2·u + h/2·v`, con `u` y `v` las dos direcciones de arriba; con `angle` 0 eso es arriba a
la izquierda, arriba a la derecha, abajo a la derecha, abajo a la izquierda, el orden del anillo de
una `bbox`.

**Un rectángulo, una sola representación.** Sumar `pi` al ángulo, o intercambiar los lados y sumar
`pi/2`, dibuja los mismos píxeles, así que cada caja se guarda en forma canónica, y una lectura
puede expresar una caja de forma distinta a la escritura que la creó:

1. cuando `width < height` los lados se intercambian y `angle` aumenta en `pi/2`, así que siempre
   `width >= height`;
2. `angle` se reduce módulo `pi` a `[-pi/2, pi/2)`; el propio `pi/2` se guarda como `-pi/2`;
3. un cuadrado (`width == height` exactamente) lo reduce además, módulo `pi/2`, a `[-pi/4, pi/4)`;
4. `-0.0` se guarda como `0.0`.

La reducción es el `remainder` de IEEE, que es exacto, así que una caja canónica es un punto fijo y
se serializa en los mismos bytes por muchas veces que se lea y se vuelva a escribir. Dos
representaciones de una caja coinciden hasta el último bit cuando sus ángulos difieren en una
cantidad representable exactamente; si no, el redondeo de coma flotante del ángulo enviado puede
dejarlas a un ulp de distancia. Una caja con un lado cero o negativo, un campo NaN o infinito, o
esquinas que desbordan un float se rechaza con la redacción del kernel: un 422 por REST, un error de
entrada por MCP.

**Cómo convertirla.** Las cuatro esquinas son exactamente el rectángulo, así que `obb_polygon`
convierte una en un `polygon` de cuatro vértices sin perder nada, y `obb_from_corners` vuelve a
leer cuatro esquinas ordenadas como una caja (en cualquier sentido, desde cualquier inicio),
rechazando todo lo que no sea un único rectángulo dentro de `OBB_CORNER_TOLERANCE` (un `1e-6`
relativo): un número de puntos incorrecto, una coordenada no finita, un área cero, un paralelogramo
o un trapecio. `obb_enclosing_box`, la caja alineada a los ejes que rodea las esquinas, es **con
pérdida** siempre que el ángulo no sea múltiplo de `pi/2`, y solo la escribe un exportador que
declare `obb` en `degraded_geometries`; consulta
[releases](releases.md#dropped-is-not-degraded-and-one-word-for-both-was-a-lie). `yolo-obb` y
`dota` escriben una caja rotada como sus cuatro esquinas y la vuelven a leer mediante
`obb_from_corners`; consulta [los formatos de cajas rotadas](releases.md#the-rotated-box-formats).
`cvat-images` y `cvat-video` escriben una como un `<box>` de CVAT y su `rotation` y la leen de
vuelta de la misma forma; consulta
[los formatos XML de CVAT](releases.md#the-cvat-xml-formats). Nada proyecta en silencio una caja
rotada sobre una alineada a los ejes.

**Contra el marco**, una caja rotada se juzga por el propio rectángulo, no por su caja envolvente:
puede sobresalir de los bordes, pero una cuyo rectángulo no toque el marco en absoluto se rechaza
como cualquier otra etiqueta completamente fuera de su activo, aunque su caja envolvente alcance a
entrar.

## Una máscara son píxeles codificados por longitud de tramo sobre todo el activo

`mask` (#1162) es un raster binario sobre la cuadrícula completa de píxeles del activo, guardado en
la propia anotación como codificación por longitud de tramo comprimida de
[COCO](https://cocodataset.org/#format-data). Tiene tres campos:

```json
{ "type": "mask", "size": [height, width], "counts": "<string>" }
```

| Campo | Significado |
| --- | --- |
| `size` | `[height, width]` en píxeles, en el orden de COCO. Debe ser igual al tamaño en píxeles del activo; cualquier otro tamaño se rechaza con `ANNOTATION_GEOMETRY_OUT_OF_BOUNDS` (422) |
| `counts` | la cadena RLE comprimida |

**Límites.** Cada lado va de 1 a 32768, el área es de como máximo 100,000,000 píxeles y `counts`
tiene como máximo 1,048,576 caracteres. Una máscara fuera de ellos, o mal formada, se rechaza: un
422 `VALIDATION_ERROR` por REST, un error de entrada por MCP.

**La disposición.** Los píxeles se leen por columnas: hacia abajo en la primera columna, luego en la
siguiente, así que el píxel `(x, y)` está en el índice `x * height + y`. La cadena codifica tramos
alternos, el primero contando el fondo, luego el primer plano (`1`) y luego el fondo otra vez; el
primer tramo es `0` cuando la máscara empieza en primer plano. Los tramos deben sumar exactamente
`height * width`. Una máscara toda de fondo es válida.

**La decodificación está limitada por el tamaño declarado, no por la cadena.** Primero se comprueban
la longitud de la cadena y el ancho de cada valor, y un total acumulado que supere `height * width`
se rechaza en el momento en que lo supera, así que una cadena corta que declare un área enorme no
reserva nada proporcional a esa área.

**Una máscara, una sola representación.** Una máscara se vuelve a codificar al construirse, así que
máscaras iguales siempre tienen `counts` iguales, y una lectura puede escribir `counts` de forma
distinta a la escritura que la creó. Las listas de tramos sin comprimir nunca se aceptan en la API
pública; solo un adaptador de importación puede leer una, mediante `canonical_runs` del kernel.

**Los huecos y las regiones separadas son solo píxeles** y sobreviven exactamente. La geometría
guarda únicamente tramos, nunca bytes de imagen.

**Una máscara es una instancia de una clase.** Un mapa semántico de ID de clase se convierte en una
anotación `mask` por cada clase presente, y un índice que no es una clase (fondo, ignorado, vacío)
no produce ninguna. `split_class_map` hace la división y `compose_class_map` la operación inversa;
la composición reporta los píxeles reclamados por más de una clase y conserva en ellos el ID de
clase más bajo.

**Cómo convertirla.** `rasterize_polygon` y `rasterize_rings` encienden los píxeles cuyos centros
caen dentro de la figura (par-impar), así que se pierde el detalle de menos de un píxel y un
polígono completamente fuera del marco da una máscara vacía. `trace_mask` va en sentido contrario a
lo largo de los bordes de píxel, sobre esquinas enteras: devuelve el anillo exterior de cada región
4-conexa y sus huecos, y rasterizar el resultado devuelve exactamente la máscara. Un `polygon` no
tiene huecos, así que conservar solo los anillos exteriores los pierde.

Las máscaras COCO RLE se importan y exportan con `coco`, los mapas PNG de índices de clase con
`segmentation-png` y los mapas de segmentos panópticos de COCO con `coco-panoptic` (consulta
[importación](import.md#formats), [releases](releases.md#the-segmentation-png-format) y
[releases](releases.md#the-coco-panoptic-format)); el editor de anotaciones las pinta, borra y
revisa con su pincel (consulta [la barra de herramientas](ui/annotator.md#the-tool-strip)), y nunca
convierte una en polígono. Consulta [releases](releases.md#the-manifests-own-format-version) para
el manifiesto y [preprocesamiento](preprocessing.md) para ver cómo la trata un paso.

## Los puntos clave son una lista ordenada de posiciones con nombre

`keypoints` (#1158) es un conjunto de al menos un punto `[x, y]` en **píxeles del activo**, nunca
normalizados, y la **posición en la lista es la identidad de cada punto clave**:

```json
{ "type": "keypoints", "points": [[412.0, 96.5], [430.0, 140.0], [398.5, 141.0]], "visibility": [2, 2, 1] }
```

| Campo | Significado |
| --- | --- |
| `points` | al menos un `[x, y]`, cada coordenada finita |
| `visibility` | opcional, un estado por punto, en el orden de los puntos; ausente cuando se desconoce, nunca `null` |

**El orden tiene significado.** El punto `i` es el mismo punto de referencia en todas las
anotaciones de la clase, así que nada ordena, deduplica, rellena ni trunca nunca la lista, y dos
puntos clave pueden compartir un píxel. Qué punto de referencia es cada posición viene de la
especificación de puntos clave de la clase, cuando declara una; consulta
[esquemas](schemas.md#a-keypoints-class-may-name-its-points-and-join-them).

**Los puntos clave se crean en el navegador.** Con una clase que declara un esqueleto con nombres,
la herramienta de puntos clave coloca una persona articulación por articulación en el orden del
esquema, y cada pulsación toma la siguiente articulación sin etiquetar; luego una articulación se
puede arrastrar, desplazar, omitir, marcar como oculta o sin etiquetar y deshacer, y una persona se
elimina completa. Una clase sin puntos clave con nombre se rechaza indicando el motivo, y una pose
guardada cuyo número de puntos no es el de la especificación se muestra bloqueada y se conserva tal
como está guardada. Las poses de un modelo o de una importación se revisan en el panel: corrige las
articulaciones que conserves y descarta el resto. Consulta
[el editor de anotaciones](ui/annotator.md#the-tool-strip).

**La visibilidad** es el campo de la polilínea con el mismo validador: un `VertexVisibility` por
punto, `0` sin etiquetar, `1` oculto, `2` visible, solo como enteros JSON estrictos (consulta
[arriba](#a-polyline-may-say-which-of-its-vertices-are-visible)). Un punto clave que nadie colocó
conserva su posición y lo declara con `0`; nunca se deja fuera de la lista.

**Cantidad.** Sin una especificación se acepta cualquier cantidad de al menos uno. Con una, la
anotación debe tener exactamente tantos puntos como nombres tiene la especificación, en ese orden,
o se rechaza con `KEYPOINT_COUNT_MISMATCH` (422).

**Contra el marco**, una etiqueta de puntos clave debe tener al menos un punto dentro del marco del
activo, bordes incluidos, cuando se conoce el tamaño del activo; de lo contrario se rechaza con
`ANNOTATION_GEOMETRY_OUT_OF_BOUNDS` (422). Cualquier punto cuenta, sea cual sea su visibilidad:
pasa una etiqueta cuyo único punto dentro del marco está sin etiquetar (`0`). Otros puntos pueden
quedar fuera, como pueden quedar los de una polilínea. Es una figura 2D: un escaneo de nube de
puntos la rechaza como a cualquier otra figura de píxeles.

`coco` escribe los puntos clave como filas de puntos clave y `ultralytics` como un dataset de pose;
todas las demás exportaciones reportan cada uno como descartado (consulta
[releases](releases.md#the-manifests-own-format-version)). `hflip` solo refleja las coordenadas y
no intercambia los puntos clave con nombres de izquierda y derecha, porque ningún metadato indica
qué pares se reflejan entre sí; consulta [preprocesamiento](preprocessing.md).

## Una polilínea 3D se lee contra una calibración

`polyline_3d` es un recorrido abierto de al menos dos puntos `[x, y, z]`, en orden, en **metros en
el sistema de coordenadas del sensor de la cámara** (el de OpenCV: x a la derecha, y hacia abajo, z
hacia delante), nunca en píxeles. Es su propia variante, no una `polyline` con una coordenada z, de
modo que ningún código que lea puntos 2D puede alcanzarla, y conserva exactamente las reglas de la
polilínea: un recorrido cuyos puntos son todos un mismo punto se rechaza, y `visibility` es el
mismo campo opcional por vértice con el mismo validador. No se aplica ninguna comprobación de
límites del marco de imagen; un punto fuera del marco, o detrás de la cámara, es una etiqueta
legal. Consulta
[Las etiquetas tridimensionales son etiquetas de imagen calibradas](architecture/decisions/three-dimensional-labels-are-calibrated-image-labels.md).

**Cada escritura necesita una calibración que corresponda.** La calibración efectiva del activo (su
propia anulación; si no la tiene, la de su fuente; consulta
[fuentes](sources.md#camera-calibration)) debe existir, o la escritura es `CALIBRATION_MISSING`
(409), y debe haberse medido con el tamaño del activo, o es `CALIBRATION_RESOLUTION_MISMATCH` (422).
La comprobación está en el único embudo por el que pasa cada escritura, así que `add`, `update`, la
puerta de importación y la puerta de preetiquetado la cumplen todas, en todas las interfaces. Una
importación rechaza una etiqueta 3D sobre una imagen antes de escribir nada: crea sus activos, y un
activo de imagen nuevo aún no tiene calibración. Un escaneo no necesita ninguna, así que los
importadores `kitti` y `nuscenes` escriben etiquetas `cuboid_3d` en los escaneos que importan
(consulta [import.md](import.md)).

En una imagen no existe ninguna herramienta de dibujo para ella. El navegador interpreta una, la
mantiene fuera de la escena y la deja fuera de lo que compara un guardado, así que una tarea que
contiene una etiqueta 3D se carga y todas las demás etiquetas se guardan a su alrededor sin
tocarla. La página de anotación la dibuja en modo de solo lectura, proyectada mediante la
calibración efectiva del activo; consulta [interfaz](ui.md#3d-labels-are-drawn-not-edited). En un
escaneo se dibuja y se edita; consulta
[abajo](#on-a-point-cloud-scan-3d-labels-are-read-in-the-sources-frame) y
[el editor de escaneos](ui/annotator.md#editing-cuboids-and-polylines-on-a-scan). Solo `kitti`
exporta una etiqueta 3D, un `cuboid_3d` en un escaneo; consulta
[releases](releases.md#a-3d-label-travels-with-its-calibration).

## Un cuboide 3D es un centro, un tamaño y una guiñada

`cuboid_3d` es una caja en el mismo sistema de coordenadas del sensor, en metros, sujeta a todas las
reglas anteriores: su propia variante, sin comprobación de límites del marco de imagen, y una
escritura, importación, publicación o vista previa que necesita una calibración que corresponda
(`CALIBRATION_MISSING`, `CALIBRATION_RESOLUTION_MISMATCH`). Tiene tres campos y nada más:

| Campo | Significado |
| --- | --- |
| `center` | `[x, y, z]`, el centro geométrico de la caja (no el de la cara inferior) |
| `size` | `[length, width, height]`, cada uno finito y estrictamente mayor que cero. `length` va a lo largo del rumbo, `width` de través y `height` a lo largo del eje y del sensor |
| `yaw` | radianes, un giro de mano derecha sobre el eje +y (hacia abajo) del sensor. En `0` el rumbo es +x del sensor; en general es `(cos yaw, 0, -sin yaw)` y el eje del ancho es `(sin yaw, 0, cos yaw)`, la convención `rotation_y` de KITTI |

**`yaw` se comprueba por rango, no se normaliza.** Debe estar en `[-pi, pi]`, ambos extremos
incluidos (son el mismo giro); un valor fuera se rechaza en lugar de envolverse, así que lo que se
guarda es el número que se envió, como float, y una ida y vuelta nunca lo cambia. Todos los campos
rechazan NaN e infinito.

El alabeo y el cabeceo no se modelan: la caja está en posición vertical en el sistema de la cámara.
Una rotación completa sería una extensión de esta forma, no una alternativa. No hay `visibility`:
una caja no es un recorrido ordenado, y la clave se rechaza. Como `polyline_3d`, no tiene
herramienta de dibujo en una imagen; la página de anotación dibuja sus doce aristas en modo de solo
lectura, con las mismas reglas (consulta [interfaz](ui.md#3d-labels-are-drawn-not-edited)). En un
escaneo se dibuja y se edita; consulta
[abajo](#on-a-point-cloud-scan-3d-labels-are-read-in-the-sources-frame) y
[el editor de escaneos](ui/annotator.md#editing-cuboids-and-polylines-on-a-scan).

## En un escaneo de nube de puntos, las etiquetas 3D se leen en el marco de la fuente

Una `polyline_3d` o un `cuboid_3d` en un activo `point_cloud` están en el **marco propio del
escaneo**, el que declara su fuente (consulta
[fuentes](sources.md#point-cloud-directories-and-their-frame)), en las unidades de ese escaneo, y no
necesitan calibración: el embudo de escritura comprueba en cambio el marco declarado, y un escaneo
sin ninguno es `CALIBRATION_MISSING` (409). En un cuboide, `length` va a lo largo del rumbo, `width`
de través y `height` a lo largo del eje **arriba** del marco; con `yaw` 0 el rumbo es el eje
delantero del marco, y `yaw` lo gira con mano derecha sobre arriba, en sentido antihorario visto
desde arriba. En `lidar_flu` esa es la convención lidar de KITTI, rumbo `(cos yaw, sin yaw, 0)`; en
`lidar_rfu` es `(-sin yaw, cos yaw, 0)`.

Un escaneo no tiene píxeles, así que un `bbox`, `obb`, `polygon`, `polyline` o `mask` sobre uno se
rechaza con `INVALID_ANNOTATION` (422); un `classification_tag` se acepta.

## Un número es finito, en todas las interfaces

Una coordenada, un ángulo, un tamaño, un punto de clic y un atributo de valor numérico rechazan
`NaN`, `Infinity` y `-Infinity` cuando se construye el valor, en todas las geometrías. JSON no puede
transportarlos, así que guardar uno se leería de vuelta como `null`. El rechazo es del propio
kernel, así que el SDK, REST, MCP y los importadores responden igual: un 422 `VALIDATION_ERROR` por
REST (lo mismo para los puntos de `/inference/suggest`) y un error de entrada por MCP, sin escribir
nada. Nada se recorta ni se reemplaza. Una importación cuyos números finitos se desborden a
infinito al escalarse rechaza su fuente con `IMPORT_SOURCE_UNREADABLE`, y un workspace que haya
guardado un valor así antes de esta regla lo elimina al abrirse: consulta
[persistence.md](persistence.md#migrations-and-format_version).

## La procedencia es una regla propia del modelo, no del servicio

No existe `InvalidProvenance`. Que `provenance="model"` requiera un `model_ref`, y que `confidence`
esté dentro de `[0, 1]`, son validadores de la propia `Annotation`. Una anotación que incumpla
cualquiera de los dos no puede construirse, así que nunca llega a un servicio para que se reporte.
Esa es la división que ya traza [schemas.md](schemas.md): la validez de cada valor es de pydantic,
y la validez que necesita otro objeto es del servicio.

**Una edición conserva quién creó la etiqueta.** `update` recibe un `AnnotationReplacement`, no una
`Annotation`: un reemplazo cuyo `provenance`, `model_ref` o `confidence` difiera del guardado se
rechaza con `InvalidAnnotation` (422 `INVALID_ANNOTATION`, con `detail.index` que lo identifica), y
un reemplazo que omita `model_ref` o `confidence` conserva el guardado, de modo que la etiqueta de
un modelo se puede editar sin reenviar su `model_ref`. `update` estampa los tres a partir de la
anotación guardada, igual que conserva el `asset_id` guardado: una caja que una persona movió sigue
siendo la caja de un modelo, y la caja de una persona no puede volver a estamparse como de un modelo
(#952). Una edición cambia lo que dice una etiqueta, nunca quién la creó, y eso es lo que permite
que un lote posterior lea como `pre_labeled` un activo cuyas etiquetas son todas creadas por un
modelo.

La disyuntiva es deliberada: una caja de un modelo que una persona corrigió sigue siendo `model`,
así que cuando un lote posterior se arma sobre ese activo, vuelve a abrirse como `pre_labeled`. Una
ejecución de preetiquetado de reemplazo en ese lote aún deja intacta la corrección mientras el
fotograma esté confirmado en otro lote (una persona lo movió a `annotated`, `review_pending` o
`accepted` allí, o ese lote se completó con él resuelto así), y solo entonces el fotograma está
fuera del dataset; una corrección que ya nadie respalda (su lote omitió el fotograma) puede
reemplazarse. Consulta [preetiquetado](batches.md#pre-labeling) para la regla.

Una anotación aceptada desde la herramienta de sugerencia del editor se escribe de esta forma y de
ninguna otra: un `add` ordinario con `provenance="model"`, el `model_ref` que nombró la sugerencia,
su `confidence` y un `suggested_by` que nombra la conexión que respondió y el tipo de prompt con
que se la consultó. No hay una ruta aparte para ella, ni validación relajada, ni vínculo de vuelta
a la conexión: la identidad del modelo se **copia** al escribir, así que eliminar la conexión
después deja el registro intacto. El gesto está en [ui.md](ui.md); lo que propone está en
[inference.md](inference.md).

**Una etiqueta creada por un modelo también puede declarar cómo se creó.** `inference` en una
anotación es un registro del ID del modelo de la conexión y su revisión exacta, la `task` cuya
oferta produjo la figura de la etiqueta, el tipo de `prompt` con que se la consultó y el driver que
la ejecutó (`runtime`: `sam`, `grounding-dino`, `http`, ...). Una ejecución de preetiquetado y una
propuesta aceptada lo escriben, en la misma transacción que la etiqueta, y también `add` para una
etiqueta que nombra la conexión que la sugirió.

**El cliente nombra la conexión, nunca el modelo.** `suggested_by` en una etiqueta nueva (el mismo
campo por REST, la CLI y MCP) lleva un `connection_id`, un tipo de `prompt` y una `task` opcional.
Dentro de la transacción de la escritura, el servicio lee la conexión guardada y registra el ID de
modelo, la revisión y el driver *de ella*; el cliente no puede proporcionar ninguno de los tres, y
ninguna entrada lleva un campo `inference`. La afirmación se comprueba como se comprueba el origen
de una propuesta aceptada, contra lo que la conexión es ahora: la etiqueta debe ser
`provenance="model"`, su `model_ref` debe ser el `model_id@model_revision` de la conexión (una
conexión redirigida después de la sugerencia se rechaza, no se registra como un modelo que nunca vio
la imagen), la conexión debe ser de las que se consultan con ese tipo de prompt, y una tarea
nombrada debe ser una que responda con la figura de la etiqueta. Cualquier falla rechaza la llamada
completa con `INVALID_ANNOTATION` y el `index` del elemento. Sin una tarea nombrada, el registro
toma la única tarea cuyas ofertas para ese prompt producen la figura, o ninguna: la regla del
preetiquetado. La admisión no se consulta: un veredicto decide qué se ofrece, no lo que pueden decir
las etiquetas de una conexión existente. Una etiqueta escrita sin `suggested_by` ni
`suggested_in_browser` se lee con `inference: null`.

**Un modelo ejecutado en el navegador es una afirmación del cliente.** No hay ninguna conexión que
nombrar, así que una nueva etiqueta `provenance="model"` lleva en cambio `suggested_in_browser`,
por REST, la CLI y MCP: un tipo de `prompt` y una `task` o `null`. El servidor **no puede
verificar** nada de eso. Registra `model_ref` dividido en su último `@` como ID de modelo y revisión
(el propio `model_ref` no cambia), la tarea y el prompt tal como se enviaron, `runtime: "browser"`
y ningún `components`. Un `model_ref` sin las dos partes, una etiqueta que no sea de un modelo, o
ambas afirmaciones en una etiqueta rechazan la llamada completa con `INVALID_ANNOTATION` y el
`index` del elemento. `browser` está reservado: ningún driver de inferencia puede tomar ese ID.

**La etiqueta de un pipeline afirma cada etapa.** `suggested_by` también puede llevar `components`:
las etapas de un pipeline compuesto en orden de ejecución, exactamente como las nombró el
`origin.components` de la propuesta aceptada (cada una con un `connection_id` y el `role`, ID de
modelo, revisión, tarea, tipo de prompt, driver y `parameters` de la etapa), con la última ejecutada
por el `connection_id` propio de la afirmación. Cada etapa se comprueba como se comprueba la etapa
de una propuesta pendiente: su conexión debe seguir existiendo y seguir ejecutando ese modelo,
revisión y driver, o la llamada completa se rechaza con `INVALID_ANNOTATION` que nombra el rol de la
etapa, así que un pipeline nunca se registra con una etapa que no se ejecutó. El registro lleva
entonces esas etapas como sus `components`. Los roles, el orden y la última etapa siguen las reglas
del registro compuesto que aparecen abajo; una afirmación que las incumpla se rechaza antes de leer
nada. Así es como el editor vuelve a escribir una etiqueta aceptada cuando deshacer una eliminación
la recupera ([ui/annotator.md](ui/annotator.md#reviewing-model-proposals)). `null` en el registro
completo o en un campo significa *no registrado*, nunca "ninguno": toda etiqueta anterior a la
[migración 33](persistence.md#migrations-and-format_version) es un caso así, una figura que dos
tareas ofrecidas producen no tiene `task`, y una conexión que nunca registró su driver no tiene
`runtime`. No se rellena nada a partir de `model_ref`, porque una tarea o un prompt inferidos del
nombre de un modelo serían inventados. Lo que el prompt *decía* (las frases, los puntos) nunca se
guarda. Solo una anotación `provenance="model"` puede llevar un registro, y una edición conserva el
guardado, como conserva `model_ref`. El registro se guarda una vez por valor distinto y lo comparten
todas las etiquetas que describe ([persistencia](persistence.md#migrations-and-format_version)); no
forma parte de un [manifiesto de release](releases.md), así que no cambia el hash ni la verificación
de ninguna release publicada.

**Una ejecución de preetiquetado y la aceptación de una propuesta registran el mínimo que superó la
etiqueta.** `minimum_confidence` es el puntaje mínimo vigente para la clase de la etiqueta cuando
se consultó al modelo: el mínimo propio de la clase si la solicitud fijó uno, si no el de toda la
ejecución (el del detector de un pipeline). Es un corte sobre el puntaje no calibrado del modelo,
no una probabilidad, y superarlo no aceptó nada: un preetiquetado sigue siendo `pre_labeled`, y una
propuesta se guardó solo porque se aceptó. `null` significa no registrado, como en toda etiqueta
anterior, en una etiqueta aceptada desde un origen creado antes de que se registraran los mínimos y
en toda etiqueta que escribió una ejecución de seguimiento
([por clase](batches.md#confidence-floors-by-class)). En una etiqueta aceptada desde una
[sugerencia por ejemplos](#suggesting-objects-from-class-examples) es el `min_score` de la
sugerencia, en la misma escala de similitud que el `confidence` de la etiqueta, nunca el mínimo del
detector.

**Una etiqueta compuesta registra cada etapa.** Cuando un pipeline creó la etiqueta (por ejemplo,
la caja de un detector que sirve de prompt a un segmentador), el registro lleva `components`: las
etapas en el orden en que se ejecutaron, cada una con su `role` (`detector` o `segmenter`), ID de
modelo y revisión, tarea, tipo de prompt, driver y `parameters`. La última etapa produjo la
etiqueta, así que debe coincidir con el `model_id` y `model_revision` propios del registro; un
registro compuesto nombra al menos dos etapas y cada rol una vez. `parameters` contiene solo
valores reproducibles (un umbral, un límite) bajo nombres que no sean un prompt, una credencial ni
texto libre, y sus valores de cadena son tokens cortos. Un `components` vacío es un solo modelo, y
es lo que tiene toda etiqueta anterior. Consulta
[una etiqueta compuesta registra cada etapa](architecture/decisions/a-composite-label-records-every-stage.md).

**Una segunda puerta escribe la misma procedencia sin supervisión.**
`AnnotationService.enter_unreviewed` es la única otra forma en que una anotación
`provenance="model"` entra a un workspace, y las dos puertas difieren en ambos extremos. `add`
acepta un activo que esté `unannotated`, `annotated` o `pre_labeled` y cualquiera de las dos
procedencias, y deja las etiquetas nuevas en `annotated` (toma un activo `pre_labeled` del mismo
modo que etiqueta uno sin tocar); `enter_unreviewed` acepta solo un activo `unannotated` (o, si se
le pide reemplazar, uno `pre_labeled` cuyas etiquetas de modelo sustituye en la misma transacción)
y solo `provenance="model"`, y deja sus etiquetas en `pre_labeled`, porque nada ha juzgado lo que
escribió. El gesto detrás de ella es una acción a nivel de lote, no de activo: consulta
[batches.md](batches.md).

**Las etiquetas importadas entran por una puerta propia, antes de la aprobación.**
`AnnotationService.add_imported` es exclusivo del kernel y es como `ImportService` escribe las
etiquetas de un dataset externo: solo `provenance="import"`, con `job_id=None`, en un lote que aún
sea un `draft`. Un borrador no tiene versión fijada, así que estas etiquetas se juzgan contra la
versión activa del proyecto, la que luego fija la aprobación, y se estampan con ella. Rechaza
cuando el lote ya pasó de `draft` (`BatchNotEditable`), un activo que el lote no contiene
(`AssetNotInBatch`) y un activo que está en el trunk o contenido por cualquier otro lote
(`AssetNotWritable`), porque una etiqueta depende de su activo y de otro modo aparecería en ese
trabajo sin revisar. La aprobación entonces inicia cada activo etiquetado como `annotated`,
exactamente como inicia un lote de corrección, y una persona los revisa y promueve. Consulta
[una importación es un lote etiquetado](architecture/decisions/an-import-is-a-labeled-batch.md).

### Una propuesta aceptada declara de qué se derivó

`derivation` en una anotación (solo en el kernel; ninguna interfaz REST, CLI ni MCP lo lee todavía)
registra cómo se derivó una etiqueta aceptada de una propuesta. Se escribe en la misma transacción
que la etiqueta, por las cuatro aceptaciones y nada más; `add`, `enter_unreviewed` y una
importación rechazan con `INVALID_ANNOTATION` y su `index` una etiqueta que traiga su propio
`derivation`, y una edición lo ignora:

| `kind` | Escrito por | `occurrence_id` | `seeds` | `algorithm` y `parameters` |
| --- | --- | --- | --- | --- |
| `model_proposal` | `ProposalService.accept` | `null` | ninguno | ninguno; para una sugerencia por ejemplos, `max_positive_cosine_less_negative_excess` y su `min_score` |
| `track_proposal` | `TrackService.accept_proposals` | la aparición de la caja | ninguno | la regla de la ejecución (`greedy_iou_v1`), sus parámetros de asociación, `mode` y `minimum_confidence` |
| `interpolation` | `InterpolationService.accept` | la aparición de la etiqueta | ambos fotogramas clave | `linear_v1`, el `timing` y el `fraction` de la etiqueta |
| `propagation` | `PropagationService.accept` | la aparición de la etiqueta | todas las semillas de la ejecución | `nearest_seed_v1`, la `direction` y el `rank` de la propuesta |

Cada registro nombra además el `proposal_id` desde el que se aceptó (para una caja de track, el ID
del track propuesto, que no es el de la caja) y su propio `revision`: el
[`annotation_revision`](#keyframes-a-judged-annotation-at-an-occurrence) de la etiqueta tal como
quedó guardada. Una semilla nombra la anotación, la aparición en la que se leyó y la revisión que
tenía entonces. La revisión del modelo y el runtime no se repiten: un registro `model_proposal`,
`track_proposal` o `propagation` no puede existir sin el registro `inference` de la etiqueta, que
los contiene por valor. `parameters` sigue las reglas de un componente de pipeline: valores
reproducibles bajo nombres que no sean un prompt, una credencial ni texto libre.

**El historial se lee, nunca se reescribe.** Una edición conserva el registro guardado, como
conserva `inference`, así que una etiqueta movida después de la aceptación sigue declarando de qué
se derivó, y `edited_since_derived` indica que cambió comparando su revisión actual con la
registrada. Un fotograma clave editado o eliminado después no toca las etiquetas derivadas de él;
`changed_seeds(record, current)` nombra las semillas cuya anotación ya no existe o está en otra
revisión. Una conexión eliminada o redirigida deja ambos registros como estaban. Una importación no
lleva registro, y toda etiqueta anterior a la
[migración 38](persistence.md#migrations-and-format_version), o no aceptada desde una propuesta,
tiene `derivation: None`; no se rellena nada. El registro no forma parte de un
[manifiesto de release](releases.md).

## `delete` no tiene `confirm=`

Es la única excepción a la regla de [projects.md](projects.md) y [batches.md](batches.md).
Eliminar una caja es el ciclo de edición ordinario del editor de anotaciones (dibujarla, mirarla,
quitarla de nuevo), no la destrucción de una entidad del ciclo de vida como lo es eliminar un
proyecto o un lote. Los controles del ciclo de vida son la protección en su lugar: una vez que el
trabajo se cierra (el lote, o solo esta tarea), nada aquí puede tocarlo.

## El progreso sigue a las anotaciones, en seis de sus aristas

| Actual | Tiene anotaciones | Pasa a |
| --- | --- | --- |
| `unannotated` | sí, juzgadas (`add`) | `annotated` |
| `unannotated` | sí, sin juzgar (`enter_unreviewed`) | `pre_labeled` |
| `annotated` | no | `unannotated` |
| `annotated` o `unannotated`, después de una aceptación en un fotograma `pre_labeled` | exactamente las etiquetas que tenía antes | `pre_labeled` |
| `pre_labeled` | sí, editadas por una persona (`add`/`update`) o confirmadas (`confirm`) | `annotated` |
| `pre_labeled` | no | `unannotated` |
| cualquier otro | cualquiera | *sin cambios* |

`skipped` y `accepted` son decisiones de personas, no consecuencias de que exista una fila, así que
las anotaciones nunca los mueven: `JobService.mark` es la única puerta a cualquiera de los dos.
`review_pending` es lo mismo: una persona solo llega a él enviándolo mediante `mark`, sin que lo
afecte ninguna de las aristas de arriba (la escritura sin supervisión de un modelo llega a
`pre_labeled`, no ahí). Consulta [jobs.md](jobs.md) para el lado de las decisiones y el párrafo de
arriba para el lado de las escrituras.

La regla es `progress_after_annotating` en `kernel/domain/task.py` (pura, así que una prueba puede
recorrerla contra `ASSET_PROGRESS_TRANSITIONS` en lugar de contra prosa), y `AnnotationService` la
aplica dentro de su propia transacción, así que las etiquetas y el progreso se confirman juntos.
Nunca llama a `JobService.mark`, que abriría una segunda sesión y escribiría desde ella mientras la
primera sigue abierta.

### Deshacer una aceptación devuelve el fotograma a revisión

Aceptar las figuras de un modelo en un fotograma `pre_labeled` lo resuelve: `annotated`. Las
etiquetas anteriores del fotograma nunca se juzgaron por sí solas, así que quitar lo aceptado
revierte eso. La escritura que añade solo etiquetas `provenance="model"` a un fotograma
`pre_labeled` registra, en la fila de la tarea para ese activo, un digest de las etiquetas que
encontró. Mientras solo `add`, `update` y `delete` toquen el fotograma, la escritura que deje
exactamente esas etiquetas lo devuelve a `pre_labeled`, incluso cuando las eliminaciones anteriores
lo dejaron sin ninguna, y volver a aceptar lo resuelve de nuevo. Esto se lee de las etiquetas
guardadas, no se pide: ningún parámetro lo solicita, y vale por igual para el deshacer del editor,
una eliminación manual y cualquier otra interfaz.

El fotograma permanece en `annotated` cuando:

- ya estaba `annotated` antes de la aceptación, por una confirmación, una edición o una etiqueta
  dibujada a mano;
- alguna etiqueta que tenía sigue cambiada o faltante, o se añadió alguna etiqueta. Una etiqueta
  aceptada de una propuesta se distingue de una idéntica que el fotograma ya tenía por su
  `derivation`. Una etiqueta escrita por un `add` simple, como lo son una respuesta de Suggest y una
  aceptación rehecha, no tiene ninguno: si es idéntica a una etiqueta que el fotograma tenía,
  eliminar esa devuelve el fotograma a revisión. Por la misma razón, una etiqueta que tenía un
  `derivation` y se eliminó y recuperó cuenta como cambiada;
- su progreso se fijó desde entonces, mediante `mark` (marcarlo `annotated` otra vez cuenta), o se
  editaron sus tracks, ya que cualquiera de las dos es un acto de una persona sobre el fotograma. Un
  fotograma con una etiqueta observada nunca vuelve a `pre_labeled`, donde una ejecución de
  preetiquetado de reemplazo podría eliminarla.

Deshacer una etiqueta dibujada a mano, o una edición, en un fotograma `pre_labeled` que ninguna
aceptación haya tocado no lo devuelve: ese trabajo se hizo cargo del fotograma. Un fotograma en el
que se aceptó antes del formato 45 no tiene digest y permanece en `annotated`.

## Un fotograma puede revisarse y no contener nada

Una muestra negativa (un fotograma que se miró y en el que no había nada que etiquetar) es un
activo `annotated` sin anotaciones, y se registra marcando el activo, no escribiendo una etiqueta:

```
PUT /jobs/{job_id}/assets/{asset_id}/progress   {"progress": "annotated"}
```

(`JobService.mark` en el SDK.) El editor no tiene control para ello (Skip es una decisión
distinta), así que un fotograma que se deje sin etiqueta permanece `unannotated`, lo que impide que
la tarea se complete. Los dos estados significan cosas distintas más adelante. Un fotograma
revisado y vacío resuelve la tarea, entra al dataset con la promoción y se publica como miembro sin
etiquetas (un archivo de etiquetas vacío en una exportación YOLO); un fotograma `skipped` resuelve
la tarea pero nunca se promueve. Escribir una etiqueta en el fotograma y volver a eliminarla es la
arista derivada `annotated → unannotated` de arriba, así que vuelve a marcarlo después.

## El trabajo solo ocurre dentro de un lote abierto y de una tarea abierta

Cada escritura requiere que el lote de la tarea esté en `in_annotation`, o si no
`BatchNotInAnnotation`, **y que la propia tarea esté abierta** (`OPEN_JOB_STATES`, o si no
`JobFinished`): los mismos dos errores que lanza `JobService`, alcanzados mediante las mismas tres
búsquedas (`require_job`, `require_open_batch`, `require_open_job`) en lugar de una segunda copia de
la cadena.

El segundo control no está implícito en el primero y llegó al final, en #439.
`JobService.complete` no completa el lote, así que una tarea terminada normalmente está dentro de
un lote que sigue en `in_annotation`: el control del lote no tenía nada que decir, y una tarea cuyo
trabajo había terminado seguía aceptando etiquetas. Consulta [jobs.md](jobs.md) para el conjunto y
el razonamiento.

Los controles actúan **antes** de que se mire el payload. Una escritura en trabajo cerrado es un
error, esté o no mal además la anotación, y enterarse solo a veces lo ocultaría.

Las lecturas no tienen controles: `get` y `for_asset` funcionan mucho después de que el lote se
cerró o la tarea terminó, porque una etiqueta sobrevive al trabajo que la produjo.

## Un track observa anotaciones; una anotación no sabe nada de tracks

Un track sigue un objeto a través de una fuente de secuencia (un video, o una secuencia de imágenes
o de nubes de puntos que escribió una [importación](import.md)); consulta
[la decisión](architecture/decisions/a-track-observes-frame-occurrences.md). Es
`Track(id, source_id, label_class, external_id?)` y un conjunto de observaciones, cada una
`(track_id, occurrence_id, annotation_id)`: una [aparición de fotograma](ingest.md) de la fuente del
track y una anotación ordinaria en el activo al que se decodificó esa aparición. `Annotation` no
tiene campo de track, así que el seguimiento no toca nada de lo anterior (validación del esquema,
procedencia, progreso), y `TrackService` es el único que escribe tracks.

- **Una observación por aparición, una por anotación.** Un track observa una aparición como máximo
  una vez, y una anotación se observa como máximo una vez en cualquier parte. Dos apariciones que se
  decodificaron a los mismos bytes son un solo activo, así que seguir un objeto en ambas necesita dos
  anotaciones sobre él (`OCCURRENCE_ALREADY_OBSERVED`, `ANNOTATION_ALREADY_OBSERVED`).
- **Un activo, varias fuentes.** Bytes idénticos importados en dos secuencias son un solo activo en
  apariciones de ambas, y cada fuente conserva sus propios tracks. `GET
  /projects/{id}/assets/{id}/occurrences` (`track occurrences --asset`, `list_asset_occurrences`)
  lista las apariciones de un activo en todas las fuentes, por registro de fuente y luego por
  posición.
- **Una fuente, una clase.** Observar la aparición de otra fuente, o fusionar tracks de dos
  fuentes, es `TRACK_SOURCE_MISMATCH`; un track se crea solo en una fuente de video, de secuencia de
  imágenes o de secuencia de nubes de puntos (`SOURCE_NOT_SEQUENCE`). Una anotación observada lleva
  la clase del track (`TRACK_CLASS_MISMATCH`) y está en el activo de la aparición
  (`ANNOTATION_NOT_AT_OCCURRENCE`).
- **Un tipo de geometría.** Un track sigue una etiqueta 2D en una imagen o un `cuboid_3d` en un
  escaneo; una etiqueta 3D calibrada con cámara en una imagen, o una `polyline_3d` en un escaneo, es
  `INVALID_ANNOTATION`. Todas las observaciones de un track tienen el mismo tipo de geometría (una
  caja rotada cuenta como caja), así que observar, editar o fusionar hacia una mezcla de cajas y
  polígonos, o de cualquier otra cosa, es `TRACK_GEOMETRY_MISMATCH`; un track que mezclaba tipos
  antes de la regla se juzga solo en una escritura que añada una observación o cambie el tipo de
  una. La lectura de un track declara qué categoría sigue como `geometry_kind` (`bbox` tanto para
  cajas como para cajas rotadas), `null` mientras no observe nada. Un cuboide se lee en el marco
  propio de su escaneo, el que declara su fuente de directorio de nubes de puntos, y ninguna
  observación lleva una pose ni calibración propia. `external_id` es una identidad importada, única
  por fuente (`TRACK_EXTERNAL_ID_TAKEN`), y ni él ni la clase pueden estar en blanco
  (`INVALID_NAME`).
- **La salida sin juzgar de un modelo no lleva track.** Observar una anotación en un activo
  `pre_labeled` es `ASSET_NOT_JUDGED`: una ejecución de preetiquetado de reemplazo elimina esas
  etiquetas sin preguntar, y la observación se iría con ellas. La edición o confirmación de una
  persona mueve el activo a `annotated`, después de lo cual la misma observación tiene éxito y
  ninguna ejecución de reemplazo, en ese lote o en otro, puede tocar el activo. El activo lo declara
  de antemano: no declara `observe`, y su `withheld_actions` nombra el código
  ([tareas](jobs.md#what-a-job-and-an-asset-say-they-allow)).
- **Iniciar un track desde un objeto es una sola escritura.** `TrackService.start`
  (`POST /jobs/{job_id}/tracks`) crea un track de la clase de la anotación en la fuente de la
  aparición y observa la anotación allí en una sola transacción, juzgando primero la observación en
  el orden de `observe` y luego la clase contra la versión fijada del lote (contra la que se
  escribió la anotación, como en un cambio de clase), así que ningún rechazo deja un track. REST, la
  CLI (`track start`) y MCP (`start_track`) lo ofrecen. Crear un track vacío sigue siendo su propia
  operación, juzgada contra la versión activa.
- **Cambiar una clase reescribe todas las anotaciones observadas, o nada.** La reescritura es un
  `update` ordinario contra la versión fijada del lote, en la misma transacción que el track, así
  que una clase que la versión no declara, o una que declara otra geometría, rechaza el cambio
  completo. Al ser una edición, mueve un activo `pre_labeled` a `annotated`, como cualquier edición.
  La clase de un track debe estar declarada (por la versión activa al crearlo, por la fijada en un
  cambio), y una edición mediante `update` no puede sacar una anotación observada de la clase o del
  tipo de geometría de su track.
- **Fusionar y dividir son una transacción cada una.** Fusionar necesita la misma fuente, clase y
  tipo de geometría (`TRACK_GEOMETRY_MISMATCH`) y apariciones disjuntas; el track que sobrevive
  conserva su ID externo, o toma el del track absorbido cuando no tiene uno; cuando ambos tienen
  uno, el del absorbido se elimina con él. Una división corta en una aparición de la fuente del
  track: esa posición y todas las posteriores pasan a un nuevo track de la misma clase y sin ID
  externo, y un corte que dejaría vacío cualquiera de los dos tracks es `TRACK_SPLIT_EMPTY`. Los
  huecos no necesitan nada: un track termina donde terminan sus observaciones y reaparece en la
  siguiente.
- **Eliminación.** Eliminar una anotación elimina su observación, y eliminar un track elimina solo
  sus observaciones. Eliminar también las anotaciones es su propia operación,
  `delete_with_annotations`, que las quita mediante `delete` y así mueve el progreso de la misma
  forma. Eliminar una fuente o una aparición elimina lo que la observa. Una ejecución de
  preetiquetado de reemplazo elimina solo etiquetas en un activo `pre_labeled`, así que dentro de un
  lote nunca llega a una etiqueta observada. Un lote posterior armado sobre un activo cuyas
  etiquetas son todas de un modelo lo vuelve a abrir como `pre_labeled`
  ([batches.md](batches.md#corrections-open-on-the-labels-that-are-already-there)), pero una
  ejecución de reemplazo allí deja el activo intacto mientras esté en el dataset o confirmado en
  otro lote ([preetiquetado](batches.md#pre-labeling)), así que una etiqueta observada en un
  fotograma confirmado sobrevive con su observación. Solo cuando ningún otro lote respalda el
  fotograma, una ejecución de reemplazo elimina una etiqueta observada y su observación, como
  elimina cualquier etiqueta de modelo.
- **Los tracks de un detector se proponen, y una persona los acepta.** Una ejecución de seguimiento
  enlaza las cajas de un detector a través de un rango de apariciones y no escribe nada
  ([seguimiento a través de una secuencia](inference.md#tracking-through-a-sequence)). Aceptar un
  track propuesto (`POST /jobs/{job_id}/track-proposals/accept`, `track accept-proposals`,
  `accept_track_proposals`) es una sola transacción. Escribe cada caja como una etiqueta de modelo
  revisada mediante `add`, una por aparición incluso cuando dos apariciones son un solo activo, y
  luego el track y sus observaciones, así que se aplican todas las reglas anteriores. Un fotograma
  que esté `pre_labeled` la rechaza con `ASSET_NOT_JUDGED`, como hace `observe`, y un fotograma
  resuelto la rechaza con `ASSET_NOT_WRITABLE`.
- **Las cajas dibujadas sin track quedan sin seguimiento hasta que una persona las enlace.** Una
  ejecución de seguimiento se detiene antes del primer fotograma que tenga alguna etiqueta, así que
  nunca enlaza una caja ya dibujada, y ninguna exportación inventa una identidad. `track start` en
  la primera caja de un objeto y `track observe` en cada una posterior las enlazan.
  [Releases](releases.md#from-boxes-drawn-without-a-track) recorre esto hasta una exportación MOT,
  incluido el caso en que el lote ya está completo.
- **Un pegado nunca se observa.** Copiar y pegar genera un ID de anotación nuevo
  ([abajo](#copy-and-paste-and-where-a-clipboard-lives)), así que la etiqueta pegada no pertenece a
  ningún track.

**Las escrituras siguen a la anotación.** Toda escritura de un track, salvo crear uno vacío, nombra
la tarea que actúa y pasa los controles anteriores: un lote abierto, una tarea abierta y, para cada
observación que la operación toca, un activo que esa tarea lleve con un progreso escribible (la
misma comprobación `require_writable` que hacen `add`, `update` y `delete`, que rechaza con
`ASSET_NOT_IN_JOB` o `ASSET_NOT_WRITABLE`). Fusionar, dividir, cambiar de clase y eliminar tocan
todas las observaciones de cada track que nombran, así que una tarea que contenga algunos de los
activos de un track (la de un lote de corrección, por ejemplo) no puede reestructurar el resto; aún
puede observar o dejar de observar los fotogramas que contiene. Dejar de observar varios fotogramas
a la vez (`TrackService.unobserve_many`, `POST /jobs/{id}/tracks/{id}/unobserve`) comprueba cada
fotograma antes de quitar ninguno, en una sola transacción: un rechazo en uno deja el track como
estaba, un fotograma repetido cuenta una vez y una lista vacía no quita nada. Un track sin
observaciones no toca ningún activo, así que cualquier tarea abierta de su proyecto puede
cambiarlo, fusionarlo o eliminarlo. Nunca se reabre para él un lote completado.

**El estado se deriva, nunca se guarda.** `TrackService.status(track, batch)` cuenta las
observaciones del track por el progreso que sus activos tienen en las tareas de ese lote, más
`outside` para las de activos que el lote no contiene; `settled` es verdadero cuando el lote
contiene todas las observaciones y cada una está en un activo en `SETTLED_PROGRESS`.
Resolver un activo no declara nada sobre otro del mismo track, y no se añadió ningún estado de
progreso.

### Fotogramas clave: una anotación juzgada en una aparición

Un fotograma clave es una referencia, no un segundo almacén de anotaciones: una anotación existente
leída en una aparición de fotograma de una fuente de secuencia, con la revisión de lo que se juzgó.
Se deriva en cada lectura y no se persiste nada, así que vive y muere con la anotación, y leer uno
nunca modifica la anotación, ni mueve un estado de progreso ni estampa `touched_at`.

`KeyframeService.resolve` y `list` nombran la tarea que actúa. Ninguna interfaz lista fotogramas
clave; una solicitud de propagación nombra sus semillas como `(occurrence_id, annotation_id)`, y
REST, la CLI y MCP leen cada una mediante `resolve`
([surfaces.md](surfaces.md#sequence-auto-labeling-over-rest)). El editor de anotaciones marca un
fotograma clave revisado en la línea de tiempo de la secuencia según la misma regla de progreso y lo
ofrece como semilla (consulta [el editor de anotaciones](ui/annotator.md)); el servidor lo vuelve a
leer cuando se pide la ejecución. Cada uno lee la tarea, su progreso y las anotaciones desde un solo
snapshot del almacén, así que una etiqueta que escriba una ejecución de preetiquetado o una edición
concurrente no puede emparejarse con un progreso leído antes. El progreso del activo en esta tarea
registra si una persona juzgó sus etiquetas, así que un fotograma clave se admite en exactamente
tres estados de progreso, `annotated`, `review_pending` y `accepted` (`KEYFRAME_WITHHOLDINGS`), y el
activo no necesita ser escribible: un fotograma ya enviado o aceptado puede servir de semilla a una
secuencia, cosa que la observación de un track, una escritura, no puede. La regla trata de ese
progreso en el momento de la lectura. Una persona que trabaje en otro lote abierto que contenga el
mismo activo aún puede editar, eliminar o añadir etiquetas después sin mover el progreso de esta
tarea, y una lectura nueva mediante esta tarea puede entonces devolver una etiqueta que nadie juzgó
aquí. Una ejecución de preetiquetado allí no vuelve a llenar el fotograma vaciado una vez que una
persona lo confirmó en esta tarea; sí puede cuando el `annotated` de esta tarea solo se asignó como
estado inicial en la aprobación ([preetiquetado](batches.md#pre-labeling)). Un consumidor que haya
guardado un fotograma clave detecta una etiqueta cambiada o reemplazada comparando el ID de
anotación y la `revision` que guardó con lo que lee ahora: la revisión sola no cubre un reemplazo
que lleve el mismo contenido. La comparación es en sí una lectura, así que estrecha esa ventana y no
la elimina. Una anotación se rechaza cuando:

- el lote de la tarea no está abierto para anotación (`BATCH_NOT_IN_ANNOTATION`) o la tarea está
  terminada (`JOB_FINISHED`);
- la aparición no está en el proyecto de la tarea (`FRAME_OCCURRENCE_NOT_FOUND`), o pertenece a
  otra fuente distinta de la nombrada (`KEYFRAME_SOURCE_MISMATCH`);
- la anotación está en otro activo que el que se decodificó de la aparición
  (`ANNOTATION_NOT_AT_OCCURRENCE`);
- la tarea no lleva el activo (`ASSET_NOT_IN_JOB`);
- el activo está `unannotated` o `pre_labeled` en esta tarea (`ASSET_NOT_JUDGED`): nadie ha juzgado
  sus etiquetas aquí, sin importar lo que otro lote haya escrito en el mismo activo. Editar o
  confirmar un activo `pre_labeled` lo resuelve;
- el activo está `skipped` (`ASSET_NOT_WRITABLE`), el rechazo que ya recibe un activo omitido;
- se nombró una clase y la anotación es de otra (`KEYFRAME_CLASS_MISMATCH`).

`list` devuelve los fotogramas clave de una fuente en orden de posición de aparición, omitiendo los
activos que la tarea no pudo resolver en lugar de rechazarlos, así que una fuente sin fotogramas
ordenados, un directorio de imágenes por ejemplo, no lista nada. Un fotograma clave se identifica por
su aparición y su anotación: un activo mostrado en dos apariciones produce dos fotogramas clave, y
cada uno necesita su propia anotación para ser una observación de un track.

`revision` es un digest hexadecimal sha256 de la clase, la versión del esquema, la geometría y los
atributos de la etiqueta. Deja fuera los ID, el activo, la procedencia, la referencia del modelo, la
confianza, el registro de inferencia y la tarea, así que cambia exactamente cuando cambia lo que
juzgó un revisor, y es el mismo en todos los procesos. Distingue `0.0` de `-0.0`. Es un digest de
contenido que sigue siendo comparable entre versiones solo mientras se mantengan los digests de
referencia de `tests/kernel/test_keyframe_service.py`, así que todo lo que guarde una revisión para
usarla después depende de esas pruebas. Un fotograma clave puede [servir de semilla a una ejecución
de seguimiento](#continuing-reviewed-boxes-with-a-detector).

### Interpolar entre dos fotogramas clave

`InterpolationService.propose(job_id, start, end)` (solo en el kernel; ninguna interfaz REST, CLI ni
MCP lo ofrece todavía) toma dos fotogramas clave tal como los leyó `KeyframeService` y propone una
geometría en cada aparición que la fuente contiene estrictamente entre ellos. No escribe nada, no
ejecuta ningún modelo y por tanto no consulta la admisión en el runtime. Vuelve a leer cada
fotograma clave, desde un snapshot con el progreso de la tarea, con todas las reglas de
[arriba](#keyframes-a-judged-annotation-at-an-occurrence), y rechaza uno cuya etiqueta cambió desde
que se leyó (`PROPOSAL_STALE`; vuelve a leerlo).

- **Solo cajas y puntos clave.** Una caja alineada a los ejes se interpola en una caja, y los puntos
  clave en puntos clave con la misma cantidad y la misma `visibility`. Cualquier otra cosa (una caja
  rotada, un polígono, una polilínea, una máscara, un cuboide o dos fotogramas clave de tipos
  distintos) es `KEYFRAMES_NOT_INTERPOLABLE`. No se interpola ni se aproxima ninguna máscara.
- **La regla es lineal y determinista.** Cada coordenada es `start + (end - start) * fraction`, así
  que los mismos fotogramas clave y apariciones dan siempre las mismas propuestas, en orden de
  posición de aparición. La propuesta lleva los atributos del fotograma clave inicial, sin cambios
  hasta el fotograma clave final.
- **Tiempo cuando cada fotograma lo declara, posición si no.** El `fraction` de una aparición se lee
  de las marcas de tiempo registradas de las apariciones cuando cada aparición desde el fotograma
  clave inicial hasta el final registra una y aumentan estrictamente con la posición, así que un
  clip muestreado a intervalos irregulares se interpola en el tiempo. Si no, se lee de las
  posiciones. El `timing` del origen (`timestamp` o `position`) declara cuál se usó.
- **Los huecos están ausentes, no se inventan.** Una posición que la fuente no contiene no recibe
  propuesta; solo amplía la distancia entre las apariciones a cada lado.
- **Apariciones, nunca activos.** Un activo en dos apariciones recibe una propuesta en cada una, dos
  etiquetas en un activo una vez aceptadas, como necesita un track. Una aparición decodificada al
  activo propio de un fotograma clave recibe una etiqueta junto a la del fotograma clave; la etiqueta
  del fotograma clave nunca se edita.
- **Solo fotogramas que una persona aún puede etiquetar.** Recibe una propuesta una aparición cuyo
  activo la tarea lleve `unannotated` o `annotated`. Una que esté `pre_labeled`, `review_pending`,
  `accepted`, `skipped` o no esté en la tarea se lista en `skipped` con su progreso, ya que un track
  se negaría a observar una etiqueta allí.
- **Se rechaza antes de proponer nada:** fotogramas clave de dos fuentes
  (`KEYFRAME_SOURCE_MISMATCH`) o de dos clases (`KEYFRAME_CLASS_MISMATCH`); un inicio que no está en
  una posición anterior al final, o un tramo de más de 300 apariciones (`INVALID_SEQUENCE_RANGE`).
  Los fotogramas clave adyacentes no proponen nada.

**Una propuesta se revisa, y luego se acepta o se deja.** Como la propuesta de un modelo, es un
valor que lleva su propia prueba: su `id` se deriva de lo que declara y del origen, que nombra la
tarea, la fuente, la versión fijada del esquema, la clase, ambos fotogramas clave (aparición,
anotación y revisión), el timing y el algoritmo (`linear_v1`). Dejar una propuesta no escribe nada.
`InterpolationService.accept(job_id, origin, proposals)` guarda las seleccionadas en una sola
transacción, todas o ninguna. Rechaza una propuesta editada o el origen de otra tarea
(`PROPOSAL_MISMATCH`), luego vuelve a derivar las propuestas dentro de la transacción y rechaza con
`PROPOSAL_STALE` salvo que cada seleccionada sea exactamente lo que dan ahora los mismos fotogramas
clave: un fotograma clave editado o eliminado, una versión fijada cambiada, una aparición que ya no
existe, un contenido de activo cambiado o un progreso de fotograma movido la vuelven obsoleta. Una
aceptación obsoleta se rechaza completa: no se escribe ninguna etiqueta y no se mueve ningún
progreso. Cada etiqueta se escribe mediante `add` bajo su ID de propuesta, con la clase, la versión
fijada, la geometría y los atributos de la propuesta, así que se aplican todas las reglas de la
escritura de una persona y su activo queda en `annotated`. Volver a aceptar la misma propuesta la
encuentra guardada y la cuenta en `already_accepted`. Nada guardado se reemplaza ni se elimina.

`InterpolationService.review(job_id, origin, proposals, rejected=())` (solo en el kernel, como
`propose`) lee, desde un snapshot y sin escribir, en qué estado está cada propuesta distinta, en
orden de entrada: `accepted` cuando hay una etiqueta guardada bajo su ID (esto prevalece sobre
cualquier otro estado, incluso un rechazo, y nunca se deshace), `stale` cuando derivar ahora los
mismos fotogramas clave da otro origen o no esa propuesta, `rejected` cuando su ID está en el
`rejected` que pasa quien llama, y `pending` en los demás casos. Un rechazo es de quien llama y no
se persiste, así que el resto no seleccionado de una aceptación parcial vuelve a estar `pending`
salvo que quien llama aún lo conserve como rechazado. Rechaza una propuesta editada o el origen de
otra tarea igual que `accept` (`PROPOSAL_MISMATCH`).

**Una propuesta pendiente depende de sus semillas.** Cada propuesta de interpolación depende de
ambos fotogramas clave de su origen, registrados con la forma que usa la derivación de una etiqueta
guardada: anotación, aparición y revisión. Editar o eliminar la anotación de un fotograma clave
vuelve `stale` exactamente las propuestas de los orígenes que lo nombran (un fotograma clave que
comparten dos tramos invalida ambos, y los tramos a cada lado de un extremo editado siguen
`pending`), y `review` reporta un fotograma clave eliminado como `stale`, no como una anotación
faltante. Nada guardado se mueve: una etiqueta ya aceptada sigue `accepted` y sin cambios, y
[`changed_seeds`](#an-accepted-proposal-says-what-it-was-derived-from) de su registro nombra la
semilla que se movió. La regla es del dominio: `stale_seeds(seeds, current)` compara las semillas con
las anotaciones tal como están ahora, `stale_dependents(dependencies, current)` nombra las propuestas
que dependen de una que se movió, y `proposal_status` ordena `accepted`, `stale`, `rejected`,
`pending`. Un tipo de propuesta cuyas semillas tengan otra forma asigna cada una a un
`DerivationSeed` (`keyframe_seed` para un fotograma clave) y consulta las mismas funciones. Las demás
dependencias se comprueban donde estaban: la versión fijada del esquema y el timing mediante el
origen, una aparición y el contenido de su activo mediante el ID de la propuesta, y la revisión de un
modelo por los servicios que ejecutan uno.

**Una interpolación aceptada es la etiqueta de una persona.** Se escribe con `provenance="human"` y
sin registro `inference`, porque una persona la aceptó y ningún modelo la creó. `Provenance` no
gana ningún valor para ella; su [registro de derivación](#an-accepted-proposal-says-what-it-was-derived-from)
declara que se interpoló, desde qué fotogramas clave y en qué revisiones. Enlazar las etiquetas a un
track es `TrackService.observe`, como para cualquier etiqueta.

### Continuar cajas revisadas con un detector

A una [ejecución de seguimiento](inference.md#tracking-through-a-sequence) se le pueden dar `seeds`:
fotogramas clave, tal como los leyó `KeyframeService`, cuyas cajas se continúan con las respuestas
del detector. La opción existe en el kernel y la capa de inferencia (`propose_tracks`,
`record_tracking_run`) y en el payload de la tarea en segundo plano `annotation.track_proposal`;
ninguna interfaz REST, CLI ni MCP la ofrece todavía, y sus formas de `origin` y de track descartan
la semilla, así que una propuesta con semillas reenviada a través de ellas es `PROPOSAL_MISMATCH`.
La ejecución pasa la misma admisión en el runtime que una sin semillas.

- **Una semilla se vuelve a leer.** `TrackService.seeds` aplica todas las
  [reglas de fotograma clave](#keyframes-a-judged-annotation-at-an-occurrence) desde un snapshot. El
  fotograma clave debe describir exactamente su etiqueta: otra clase distinta de la de la etiqueta, o
  una clase por la que la ejecución no consulta al detector, es `KEYFRAME_CLASS_MISMATCH`; una
  etiqueta cambiada desde que se leyó, o un fotograma clave que nombre otra posición, activo o tipo
  de geometría, es `PROPOSAL_STALE`. Rechaza una etiqueta que no sea una caja alineada a los ejes
  (`TRACK_GEOMETRY_MISMATCH`), una semilla de otra fuente (`KEYFRAME_SOURCE_MISMATCH`), una semilla
  fuera del rango o más de 32 semillas (`INVALID_SEQUENCE_RANGE`), y dos semillas que nombren una
  misma anotación o un mismo track, o una etiqueta que un track observa en otra aparición del mismo
  activo (`ANNOTATION_ALREADY_OBSERVED`). Una semilla que ningún track observa debe además ser una
  que un track nuevo pueda observar, como exige `start`.
- **Solo hacia adelante, después de la última semilla.** Cada semilla es un track abierto antes del
  primer fotograma, con su caja como la última, así que gana un empate frente a una detección nueva y
  continúa según la regla de asociación ordinaria, `max_gap` incluido. La ejecución cubre las
  apariciones posteriores a la posición de la última semilla, acotadas por el rango y detenidas por
  el primer fotograma en el que alguien trabajó, como cualquier ejecución. Una semilla a más de
  `max_gap` posiciones antes de ese primer fotograma no podría continuar nada, así que se rechaza
  (`INVALID_SEQUENCE_RANGE`) en lugar de descartarse: usa como semillas posiciones cercanas, o sigue
  las lejanas en ejecuciones separadas. Las detecciones que ninguna semilla continúa siguen iniciando
  tracks propios.
- **La semilla nunca se propone ni se escribe.** Una propuesta que continúa nombra su semilla
  (`seed`, el ID de anotación) y observa solo los fotogramas posteriores. El origen registra cada
  semilla (su fotograma clave, su caja y el track que la observa), así que cada ID se deriva de
  ellas; los ID de una ejecución sin semillas no cambian.
- **El track conserva su ID.** Aceptar la continuación de una semilla que un track observaba añade
  los fotogramas a ese track: no se crea ni se renumera ningún track, y una vez que observa todos
  los fotogramas la propuesta cuenta en `already_accepted`. Una semilla que nadie observaba inicia un
  track con el ID de la propuesta, que observa la semilla y luego los fotogramas. La etiqueta de la
  semilla no se edita en ninguno de los dos casos.
- **Se rechaza en la aceptación**, todas o ninguna: una semilla cuya etiqueta, aparición o track
  observador cambió desde la ejecución, cuyo track ahora la observa en otra aparición, o cuyo track
  observó desde entonces uno de los fotogramas (`PROPOSAL_STALE`); una semilla cuya etiqueta, o cuyo
  track, es de otra clase que la propuesta (`TRACK_CLASS_MISMATCH`); dos propuestas seleccionadas que
  continúan una misma semilla o una propuesta despojada de su semilla o a la que se dio otra clase
  (`PROPOSAL_MISMATCH`), y todos los rechazos de una aceptación sin semillas: un fotograma que ganó
  una etiqueta desde la ejecución es `PROPOSAL_STALE`.

### Propagar desde fotogramas clave

`visionset.inference.propose_propagation(workspace, job_id=, connection_id=, seeds=, sequence=,
direction=)` lleva un objeto desde uno o más fotogramas clave, tal como los leyó `KeyframeService`,
a través de un `SequenceRange` acotado de una fuente, usando la
[sesión de secuencia](architecture/backend/inference.md#a-sequence-session-carries-reviewed-seeds-through-frames)
de la conexión. REST, la CLI y MCP llegan a él mediante
[un solo contrato](#one-contract-for-every-operation), y el panel *Propagate from keyframes* del
editor de anotaciones mediante REST. No escribe nada.
`PropagationService.plan` vuelve a leer cada semilla con todas las reglas de fotograma clave y
rechaza antes de construir ningún runner; luego el runner se construye mediante el pool de
proveedores, así que se mantiene el control del runtime, y un modelo sin sesión de secuencia es
`SEQUENCE_SESSION_UNSUPPORTED`. Los checkpoints de SAM 2.1
[admitidos para propagación](architecture/backend/model-admission.md#sam-21-mask-propagation) abren
una; ningún otro modelo lo hace. El
[sustituto integrado](inference-model-reference.md#the-built-in-stand-in-and-what-it-is-for) abre una
en la revisión `sequence`, para comprobar una configuración; no sigue nada.

- **La dirección es explícita.** `forward` lleva cada semilla a posiciones posteriores, `backward` a
  anteriores, `bidirectional` en ambos sentidos. La aparición propia de una semilla nunca se propone,
  y un recorrido se detiene antes de la aparición de cualquier otra semilla o de cualquier aparición
  que se decodifique al activo de una semilla: un fotograma clave confirmado es un límite que ninguna
  semilla cruza para proponer.
  A la sesión solo se le consulta por las apariciones contiguas que las semillas alcanzan, dentro del
  rango.
- **El solapamiento se ordena por puesto, nunca se fusiona.** Donde dos semillas alcanzan una
  aparición, cada respuesta es su propia propuesta. El puesto `0` va a la semilla más cercana por
  posición, luego a la semilla anterior, luego al ID de anotación más bajo (`nearest_seed_v1`); las
  demás conservan el puesto `1` en adelante como sugerencias. Las mismas semillas, rango, dirección
  y respuestas dan las mismas propuestas e ID en cualquier orden de entrada.
- **La caja de una semilla se recorta a su fotograma.** Una semilla es una caja o una máscara de
  fotograma completo. A la sesión se le da una máscara sin cambios, y de una caja solo la parte que
  está en su fotograma, así que un objeto que entra o sale de la imagen puede servir de semilla a una
  ejecución; la etiqueta guardada conserva su caja como se dibujó. La propuesta lleva la clase y los
  atributos de la semilla. Una respuesta en una geometría que la clase fijada no admite, o fuera del
  fotograma, se cuenta en `discarded`.
- **Solo fotogramas que una persona aún puede etiquetar.** Como en la interpolación, una aparición
  cuyo activo esté `unannotated` o `annotated` recibe una propuesta junto a lo que ya haya; cualquier
  otro progreso se lista en `skipped` y el recorrido continúa más allá.
- **Se rechaza antes de construir un runner:** ninguna semilla, una semilla nombrada dos veces o una
  que no sea una caja ni una máscara (`INVALID_SEQUENCE_REQUEST`); más de 32 semillas
  (`SEQUENCE_LIMIT_EXCEEDED`); semillas de dos clases (`KEYFRAME_CLASS_MISMATCH`) o de otra fuente
  (`KEYFRAME_SOURCE_MISMATCH`); una semilla fuera del rango, un extremo que no es una posición
  contenida en la fuente o un rango de más de 300 apariciones (`INVALID_SEQUENCE_RANGE`); una caja
  de semilla sin área en su fotograma, como una que solo toca el borde
  (`PROMPT_POINT_OUT_OF_BOUNDS`); una semilla editada desde que se leyó (`PROPOSAL_STALE`); y los
  rechazos de tarea, lote y fuente que tiene una ejecución de seguimiento. Cuando ninguna semilla
  alcanza un fotograma, no se construye ningún runner.

El origen nombra la tarea, el rango, la dirección, la versión fijada, la clase, cada semilla
(aparición, anotación, revisión), la conexión, el modelo, la revisión, el `model_ref` y el driver;
el `id` de una propuesta se deriva de él y de lo que declara la propuesta.
`PropagationService.accept(job_id, origin, proposals)` guarda las seleccionadas en una sola
transacción, todas o ninguna, como máximo una por activo. Vuelve a calcular el alcance de las
semillas sobre el rango y la dirección del origen, y rechaza con `PROPOSAL_MISMATCH` una propuesta
fuera del alcance de su semilla (el fotograma de una semilla, fuera del rango, la dirección
equivocada) o con un puesto mejor que el que su semilla ocupa allí, así como una propuesta editada o
dos en un mismo activo. Rechaza con `PROPOSAL_STALE` cuando una semilla cambió, la versión fijada o
el modelo, revisión o driver de la conexión cambiaron, el rango ya no contiene las semillas, una
aparición o el contenido de su activo cambió, el progreso de un fotograma ya no admite una etiqueta,
o el activo ya contiene una etiqueta propagada desde alguna de las mismas semillas, sea cual sea la
ejecución que la creó. Cada etiqueta se escribe mediante `add` bajo su ID de propuesta con
`provenance="model"`, su registro `inference` y un [registro de
derivación](#an-accepted-proposal-says-what-it-was-derived-from) `propagation`, así que su activo
queda en `annotated`. Las semillas y todas las demás etiquetas guardadas nunca se editan, reemplazan
ni eliminan. `PropagationService.review(job_id, origin, proposals, rejected=())` lee `accepted`,
`stale`, `rejected` o `pending` como lo hace la revisión de la interpolación; una semilla eliminada,
movida o que ya no está juzgada se lee como `stale` en lugar de rechazar. Una propuesta ya guardada
bajo su ID cuenta en `already_accepted` y no se vuelve a escribir, así que aceptar dos veces la
misma selección escribe una vez; una propuesta no enviada no se toca, así que una aceptación parcial
deja el resto `pending` y un rechazo sigue siendo de quien llama. [El editor de
anotaciones](ui/annotator.md) revisa en bloque usando solo estas dos llamadas: su selección, su
lista de rechazos y su vista previa son del cliente, y cada estado que muestra es el de `review`.

#### Recalcular después de una corrección

`visionset.inference.refresh_propagation(workspace, job_id=, origin=, proposals=, seeds=)` vuelve a
ejecutar una propagación después de que una persona edita, elimina o añade uno de sus fotogramas
clave, y no escribe nada. `seeds` son los fotogramas clave del objeto tal como se leyeron después de
la corrección; `origin` y `proposals` son la ejecución que se corrige. Una etiqueta aceptada de esta
ejecución y editada desde entonces es un fotograma clave del mismo objeto, y el kernel la añade la
nombre o no `seeds`, mientras conserve la clase de la ejecución, esté en un fotograma juzgado y no
fuera una de las etiquetas `known` de la ejecución; cuando no puede servir de semilla, o hace que
las semillas superen el límite, la actualización se rechaza y no se traslada nada. Un fotograma
clave eliminado, reemplazado o dejado fuera de `seeds` se registra en `earlier_seeds` del nuevo
origen, así que una etiqueta aceptada a partir de él sigue siendo de este objeto en toda
actualización posterior: editarla es una corrección, y una sugerencia en su fotograma se lee como
`already_propagated`. Esto vale también para un fotograma clave dejado fuera porque era de otro
objeto: las etiquetas propagadas después a partir de él cuentan como de este objeto, así que vuelve
a proponer sin él en lugar de actualizar. La actualización devuelve un `PropagationRefresh`: un
conjunto de propuestas contra un nuevo origen, las apariciones `affected`, `carried` (el ID anterior
de cada propuesta conservada asignado a su nuevo ID) y `superseded`. Todas las interfaces lo piden
mediante `SequenceLabeling.refresh` ([un solo contrato](#one-contract-for-every-operation)): REST lo
encola, `sequence refresh` de la CLI y `refresh_sequence_proposals` de MCP lo ejecutan directamente,
y cada uno registra una ejecución `annotation.sequence_refresh` que `run(job_id, run_id)` lee con
sus cambios `refresh`. Una actualización nunca se inicia en lugar de la persona: se ejecuta solo
cuando quien llama la pide después de una corrección.

- **Solo se vuelve a ejecutar la ventana afectada.** Una aparición está afectada cuando las semillas
  que la alcanzan, en orden de puesto y en sus revisiones, difieren antes y después
  (`affected_occurrences`): el alcance de una semilla editada, el fotograma de una semilla eliminada
  y el alcance que ganan sus vecinas, el fotograma de un fotograma clave añadido y lo que este toma.
  Un fotograma clave que la corrección no toca es un límite que la ventana no cruza. A la sesión se
  le consulta solo desde las semillas que alcanzan una aparición afectada; cuando ninguna está
  afectada, no se construye ningún runner.
- **Todo lo demás se traslada sin cambios.** Una propuesta en una aparición no afectada que su
  semilla aún alcanza conserva su geometría, confianza y puesto bajo el ID del nuevo origen. Una
  propuesta ya aceptada no se traslada ni queda reemplazada, y ninguna etiqueta guardada se edita,
  reemplaza ni elimina. Una propuesta trasladada nunca toma el nombre de otro modelo: cuando el
  `model_ref` de la nueva ejecución no es el de la ejecución original y habría algo que trasladar,
  la actualización se rechaza con `PROPOSAL_STALE`; vuelve a proponer sobre todo el rango.
- **Se rechaza antes de construir un runner:** un origen de otra tarea o una propuesta editada
  (`PROPOSAL_MISMATCH`), semillas de otra clase (`KEYFRAME_CLASS_MISMATCH`), una versión fijada o un
  modelo, revisión o driver de conexión que cambiaron (`PROPOSAL_STALE`), y todos los rechazos de
  `plan`.
- **Una ejecución reemplazada no puede confirmar.** El origen registra `known`: las etiquetas
  confirmadas de su clase en el rango que no eran semillas cuando se planificó. Una etiqueta de la
  clase confirmada desde entonces (dibujada, o aceptada de esta ejecución y luego editada) se trata
  como un fotograma clave, y toda propuesta cuya aparición afecte es rechazada por `accept` con
  `PROPOSAL_STALE` y se lee como `stale` en `review`; lo mismo ocurre con toda propuesta aún no
  aceptada de la ejecución una vez que se edita una semilla. Una vez que se elimina una semilla, toda
  propuesta aún no aceptada se lee como `stale`, y `accept` es `ANNOTATION_NOT_FOUND`; una propuesta
  aceptada sigue `accepted`. Una actualización está sujeta a la misma regla: una corrección hecha
  después de que se planificó vuelve `stale` sus propuestas, incluidas las trasladadas, así que una
  actualización nunca sobrescribe una corrección más nueva. Toda ejecución, incluido
  `propose_propagation`, comprueba lo mismo entre respuestas y cancela su sesión con
  `PROPOSAL_STALE`. El kernel no puede distinguir un segundo objeto de la clase de una corrección
  cuando la etiqueta no se aceptó de la ejecución, así que una etiqueta nueva de otro objeto también
  se lee como una; una actualización que la deje fuera de `seeds` traslada las propuestas bajo un
  origen que la conoce.

#### Un solo contrato para cada operación

`visionset.inference.SequenceLabeling(workspace)` (lo consume REST, consulta
[surfaces.md](surfaces.md#sequence-auto-labeling-over-rest), y también la CLI y MCP, consulta
[surfaces.md](surfaces.md#sequence-auto-labeling-on-the-cli-and-mcp)) pide las cuatro operaciones de
la propagación en solicitudes tipadas de `visionset.kernel.domain`:
`propose(ProposeSequenceRequest)`, `refresh(RefreshSequenceRequest)`,
`review(ReviewSequenceRequest)` y `accept(AcceptSequenceRequest)`. Cada una acepta también un mapping
simple de los mismos campos. No añade ninguna regla propia: llama a los métodos de
`PropagationService` de arriba, así que toda lectura viene de un snapshot, no se escribe nada antes
de `accept`, y `accept` escribe todo o nada.

- **Un solo límite de validación.** Cada solicitud pasa por `sequence_request`: un campo faltante,
  desconocido o de tipo incorrecto, o la solicitud de otra operación, es `INVALID_SEQUENCE_REQUEST`
  antes de leer nada. `direction` (`forward`, `backward` o `bidirectional`) no tiene valor
  predeterminado. Un rango invertido sigue siendo `INVALID_SEQUENCE_RANGE`.
- **Rechazos tipados.** Cada rechazo es un error del kernel con un código estable: un modelo sin
  sesión de secuencia es `SEQUENCE_SESSION_UNSUPPORTED`; una semilla cambiada desde que se leyó, o
  una conexión que registra un driver distinto del `runtime` opcional de la solicitud, es
  `PROPOSAL_STALE`. `runtime` se compara después de los rechazos propios del plan y antes de
  construir ningún runner; una instancia construida sin validación se valida de nuevo.
- **Progreso y cancelación.** Una ejecución reporta `SequenceProgress(done, total)`; `done` nunca
  disminuye. `should_stop` cancela la sesión entre respuestas. El `outcome` del resultado es
  `completed` o `cancelled`: una ejecución cancelada conserva las propuestas de los fotogramas ya
  respondidos, que se pueden revisar y aceptar como cualquier otra, descarta el resto y las cuenta en
  `unanswered`. Una semilla que haya cambiado para cuando la ejecución se detiene la vuelve
  `PROPOSAL_STALE`, cancelada o no. Nada se confirma salvo con `accept`.
- **La revisión es una vista de estado.** `review` devuelve cada propuesta distinta con su estado
  `pending`, `accepted`, `rejected` o `stale`, en orden de entrada. Una `stale` lista las causas
  halladas en `reasons`, un vocabulario abierto que el cliente debe tolerar: `seed_edited`,
  `seed_deleted`, `seed_unjudged` (el fotograma de la semilla salió de la tarea, se omitió o ya no
  está juzgado), `schema_changed`, `model_changed` (la conexión ya no existe o su modelo, revisión o
  driver cambiaron), `range_changed` (el rango perdió un extremo o una semilla), `frame_changed` (la
  aparición ya no existe o su imagen cambió), `frame_settled` (el fotograma ya no admite una
  etiqueta), `overtaken` (una etiqueta de la clase confirmada desde entonces cambia qué semilla la
  alcanza) y `already_propagated` (el fotograma contiene una etiqueta propagada desde una de las
  semillas de la ejecución o `earlier_seeds`). Ningún otro estado tiene ninguna.
  La lista es lo que se encontró, no todas las causas que se cumplen: una semilla nombra solo la
  primera de sus reglas que incumple, y `overtaken` no se calcula una vez que se cumple
  `range_changed`.
- **Deshacer restaura una ejecución.** La revisión de una semilla es el contenido que juzgó una
  persona (clase, versión del esquema, geometría, atributos), no un contador de ediciones. Una semilla
  editada y luego restaurada exactamente, como la guarda el deshacer de un editor, se lee otra vez
  con su revisión anterior, y las propuestas que creó se leen como `pending` y se pueden aceptar; una
  semilla que difiera en cualquier cosa, por pequeña que sea, sigue en `seed_edited`.
- **Ejecuciones en cola.** `check(request)` rechaza una conexión que no esté preparada para
  ejecutarse aquí, luego valida y planifica una solicitud de propuesta como lo haría `propose`, y no
  ejecuta nada, para quien encole la ejecución como una tarea en segundo plano
  `annotation.sequence_proposal`; `run(job_id, run_id)` lee el `SequenceRun` de esa tarea: estado,
  progreso, código de rechazo y resultado. `cancel(job_id, run_id)` le pide que se detenga mediante
  la cancelación propia de la cola y la vuelve a leer.
  `visionset.inference.record_sequence_run(workspace, request)` ejecuta directamente una solicitud
  de propuesta sobre una fila del mismo tipo, escrita como `running` después de todos los rechazos
  de `check`, así que la CLI y MCP registran lo que ejecutan, y responde con el `SequenceRun` que
  resolvió a partir del resultado que contiene; `keyframe_propose_request` construye la solicitud a
  partir de semillas `(occurrence_id, annotation_id)` tal como las lee REST. `check_refresh`,
  `record_refresh_run` y `keyframe_refresh_request` hacen lo mismo para una actualización, sobre una
  fila `annotation.sequence_refresh`; `run` y `cancel` leen y detienen cualquiera de los dos tipos.

#### Ejemplo: proponer, revisar y aceptar en el SDK

`workspace` es un `WorkspaceService` abierto. `job_id` nombra una tarea abierta, `connection_id` una
conexión cuyo modelo abre una sesión de secuencia y `source_id` un video o una secuencia de imágenes.
`seed_occurrence_id` y `seed_annotation_id` nombran una caja que una persona confirmó en una posición
entre `start` y `end`. `tests/docs/test_executable_examples.py` ejecuta este bloque contra un clip
sintético con un modelo sustituto.

<!-- runnable-example: sequence-sdk -->
```python
from visionset.inference import SequenceLabeling
from visionset.kernel.services.keyframe_service import KeyframeService

seed = KeyframeService(workspace).resolve(job_id, seed_occurrence_id, seed_annotation_id)
labeling = SequenceLabeling(workspace)
result = labeling.propose(
    {
        "job_id": job_id,
        "connection_id": connection_id,
        "seeds": [seed],
        "sequence": {"source_id": source_id, "start": start, "end": end},
        "direction": "forward",
    }
)
held = {
    "job_id": job_id,
    "origin": result.proposals.origin,
    "proposals": result.proposals.proposals,
}

statuses = [state.status.value for state in labeling.review(held)]  # writes nothing
accepted = labeling.accept(held)  # all or none
repeated = labeling.accept(held)  # writes nothing, counts the repeats
assert repeated.already_accepted == len(accepted.written)
```

Un rechazo es un error del kernel con un código estable. Desde `accept`, `PROPOSAL_STALE` significa
que una semilla, la versión fijada, la conexión o un fotograma cambiaron desde la ejecución, y
`ANNOTATION_NOT_FOUND` que se eliminó una semilla; en ambos casos no se escribe nada, toda propuesta
aún no aceptada se lee como `stale` en `review`, y el remedio es volver a proponer.
Los [niveles de soporte](surfaces.md#support-tiers) declaran qué interfaces ofrecen este flujo.

### Asociación con controles: movimiento, apariencia y ambigüedad

`AssociationParameters.gating`, un `AssociationGating`, añade movimiento, apariencia y una regla de
ambigüedad a la [regla de solapamiento](inference.md#tracking-through-a-sequence). Existe en el
kernel y la capa de inferencia y en el payload de la tarea en segundo plano
`annotation.track_proposal`; ninguna interfaz REST, CLI ni MCP lo ofrece todavía, y sus formas de
`origin` lo descartan, así que una propuesta con controles reenviada a través de ellas es
`PROPOSAL_MISMATCH`. Si no está, la asociación es exactamente la regla de solapamiento: el payload,
el origen y todos los ID son los de una ejecución hecha antes de que existieran los controles.

- **Movimiento.** La siguiente caja de un track es su última caja movida a la velocidad constante de
  sus últimas `motion_window` observaciones (por defecto 2, como máximo 8; 1 no predice movimiento),
  a través de cualquier hueco.
  Un candidato lo continúa solo si su solapamiento con esa predicción es al menos `iou_threshold` y
  su centro está a no más de `max_centre_distance` (por defecto 1.0, como máximo 10) del centro
  predicho, en unidades de la raíz cuadrada del área de la caja predicha.
- **Apariencia.** Un candidato puede llevar un `embedding` que calculó quien llama; `propose_tracks`
  recibe un callable `appearance` que genera embeddings de las cajas conservadas de un activo, una
  vez por activo distinto, y el origen no registra qué modelo generó los embeddings. Cuando un
  candidato y la última caja de su track llevan ambos uno, su similitud coseno debe ser al menos
  `min_appearance_similarity` (por defecto 0.5), y el par puntúa
  `(1 - appearance_weight) * overlap + appearance_weight * similarity` (peso por defecto 0.5); de lo
  contrario puntúa su solapamiento, así que una ejecución sin embeddings es la regla de movimiento y
  solapamiento. Un embedding vacío, no finito o de longitud cero, o de una dimensión distinta de la
  de los demás de la ejecución, es un `ValueError`, se vaya a enlazar o no el candidato. Las semillas
  no llevan ninguno: hasta su primer enlace, el track de una semilla se puntúa solo por movimiento y
  solapamiento, incluso frente a rivales puntuados con apariencia.
- **Lo ambiguo queda sin enlazar.** Los pares se toman por puntaje descendente, luego por orden de
  creación del track, luego por orden de candidato, como antes. Un par que quede a no más de
  `ambiguity_margin` (por defecto 0.1) de un rival (otro candidato que su track podría tomar, u otro
  track al que su candidato podría unirse, ninguno enlazado todavía en este fotograma) no se enlaza:
  el track avanza por inercia, dentro de `max_gap`, y el candidato, salvo que otro par lo enlace, se
  retiene y no inicia ningún track, así que una detección duplicada de un auto estacionado deja
  intacto su único track. Cuenta en `detections_unlinked`. Un candidato que ningún track puntuó
  inicia un track como antes.
- **Se registra.** El `algorithm` del origen es `greedy_gated_v1` y sus parámetros llevan todos los
  valores de los controles, así que el ID de un track cambia con cualquiera de ellos; el ID de una
  caja no. Un origen que nombre `greedy_iou_v1` o `greedy_gated_v1` con parámetros que seleccionen
  la otra regla es `PROPOSAL_MISMATCH`.

El protocolo de evaluación es `tests/kernel/test_tracking_gating.py`: dos autos que se cruzan a
seis píxeles por fotograma, que la regla de solapamiento intercambia (dos cambios de identidad frente
a las identidades verdaderas) y los controles no; dos objetos parecidos y solapados que
intercambian lugares, distinguibles solo por sus embeddings; autos que nunca se cruzan, enlazados
igual por ambas reglas; una caja igual de cercana a dos tracks, o un track igual de cercano a dos
cajas, que los controles dejan sin enlazar; y un auto estacionado detectado dos veces en un
fotograma, que conserva un solo track. Los valores por defecto se fijan allí.

### Fotogramas ocluidos y faltantes dentro de un track

Una ejecución con controles con `AssociationGating.occlusion_coverage` fijado (una proporción en
`(0, 1]`) lista, junto a los `frames` de cada track propuesto, las apariciones en las que no se
enlazó con nada como `gaps`. Cada fotograma está en uno de tres estados:

- **visible**: una detección, es decir, una entrada de `frames`, con su `geometry` y `annotation_id`.
- **ocluido**: una entrada de `gaps` cuya caja `predicted` está donde el movimiento de velocidad
  constante del track la sitúa. Está ocluido solo cuando el track tiene una velocidad, al menos dos
  observaciones en su `motion_window` (una semilla cuenta como una), y una detección conservada allí
  (de cualquier clase consultada, dentro del activo, entre las `MAX_DETECTIONS_PER_FRAME` de mayor
  confianza del fotograma, después de fusionar los duplicados y no retenida como ambigua) cubre al
  menos `occlusion_coverage` de esa caja predicha.
- **faltante**: una entrada de `gaps` sin ninguna caja: nada explica la ausencia.

Las reglas:

- **Acotado y cerrado.** Un hueco se lista solo entre dos fotogramas visibles del mismo track, o
  entre su semilla y su primer fotograma, y solo cuando el track se volvió a enlazar dentro de
  `max_gap` posiciones. Un track que nunca reaparece no lista ningún hueco final; uno que reaparece
  más tarde que `max_gap` es un track nuevo, exactamente como sin la opción. Las posiciones que la
  fuente no contiene nunca se listan.
- **Nunca una etiqueta.** Un hueco no tiene `geometry` ni `annotation_id`. `accept_proposals` escribe
  y observa solo `frames`: ninguna anotación, observación ni marca de progreso para un fotograma de
  hueco, y `annotations_written` cuenta solo cajas. Una caja predicha nunca se guarda, exporta ni
  cuenta.
- **Parte de la propuesta.** Los huecos se integran en el ID del track, así que un hueco editado,
  añadido o quitado es `PROPOSAL_MISMATCH`, como lo es un hueco que los parámetros del origen no
  listan, un hueco más ancho que `max_gap`, o uno que caiga en los fotogramas visibles, después del último
  de ellos o (sin semillas) antes del primero. Un hueco cuyo estado y caja `predicted` no concuerden
  se rechaza al leer la propuesta.
- **Desactivado por defecto.** Sin la opción, el payload, el origen, las propuestas y todos los ID
  son los de una ejecución hecha antes de que existiera, y listar huecos nunca cambia un enlace.
- **Interfaces.** REST y MCP aún no transportan `gaps`: sus formas de propuesta prohíben claves
  desconocidas, así que una clave `gaps` enviada a ellas es un error de validación (un 422, o un
  error de herramienta MCP), y una propuesta enviada sin sus huecos es `PROPOSAL_MISMATCH`. La CLI
  lee un archivo de propuestas como el `TrackProposal` del kernel, así que transporta `gaps` y
  acepta una propuesta con huecos cuyo origen los liste.

Los fixtures son `tests/kernel/test_tracking_gaps.py` (un auto que pasa detrás de un camión
estacionado conserva su track, una semilla continuada a través de una oclusión, un hueco que supera
`max_gap`, un avance final por inercia) y `tests/inference/test_track_gaps.py` (la aceptación guarda
exactamente las cajas de la ejecución solo con fotogramas visibles).

### Reidentificar un objeto que reaparece

Un objeto oculto durante más de `max_gap` vuelve como un segundo track propuesto.
`reidentify(proposals, gates, *, appearance=None, reviewed=frozenset())` (solo en el kernel; todavía
ninguna interfaz REST, CLI o MCP lo ofrece) es un paso explícito que quien llama ejecuta sobre un
`TrackProposalSet`: indica, para un track que empieza más tarde, qué track anterior podría estar
continuando. Nada lo ejecuta de forma implícita, y el payload, el origen, las propuestas y los ID de
una ejecución son los mismos se llame o no.

- **Acotado y controlado.** Un track se pierde en su último fotograma y empieza en el primero, o en
  su semilla cuando continúa una; una semilla queda antes de todos los fotogramas de su ejecución,
  así que un track sembrado nunca es uno que reaparece, y su semilla cuenta para su velocidad cuando
  se pierde. Un candidato es un track anterior de la misma clase perdido como máximo
  `ReidentificationGates.max_gap` posiciones (30 por defecto, 300 como máximo) antes de que empiece
  el track posterior; `gap` son las posiciones intermedias, y `position` y `reappeared_at` son donde
  empieza el track posterior. La caja del track anterior se predice allí con la velocidad constante
  de sus últimas `motion_window` observaciones; la puntuación de movimiento es
  `1 - distance / (max_centre_distance * size)` (2.0 tamaños de caja por defecto), y un centro más
  lejano se rechaza. Cuando `appearance`, un mapa del `annotation_id` de un fotograma propuesto a un
  embedding, contiene el último fotograma del track anterior y el primero del posterior, su
  similitud coseno debe alcanzar `min_appearance_similarity` (0.7 por defecto) y la puntuación es
  `(1 - appearance_weight) * motion + appearance_weight * similarity`. Una puntuación menor que
  `min_score` (0.5 por defecto) no es candidata.
- **Se ofrece solo cuando gana con claridad.** Un par se ofrece solo cuando su puntuación supera la
  de todos sus rivales (otro par que comparte su track anterior o posterior, aparezca cuando
  aparezca el otro track de ese rival) por más de `margin` (0.1 por defecto; una diferencia a favor
  de exactamente el margen, o un empate exacto con margen 0, está dentro de él). Un par cuyos dos
  lados no tienen ambos un embedding, ni carecen ambos de él, nunca se ofrece, y su puntuación nunca
  se compara con la de otro: retiene para revisión a todos los rivales que tenga. El único rival
  dispensado es el mismo objeto perdido dos veces: un rival no se cuenta cuando se mantiene la
  oferta de su track como continuación, o predecesor, de este par, de modo que un objeto perdido dos
  veces se ofrece eslabón por eslabón, y se descarta una oferta que salte un track ofrecido entre
  sus dos. Cada track se ofrece como máximo una vez en cada sentido.
- **La ambigüedad se retiene, nunca se elude.** Un track posterior con un candidato
  cuyo track anterior no fue tomado por ninguna oferta es `ambiguous`, y enumera todos los
  candidatos, el mejor primero; un track anterior retenido así tampoco se ofrece a ningún track
  posterior.
- **Nunca una fusión.** Cada respuesta, una `Reidentification`, nombra el track posterior, su estado
  y sus candidatos, el ofrecido primero y el resto de mejor a peor, cada uno con la aparición en la
  que se perdió, el intervalo (gap) y sus puntuaciones de movimiento, apariencia y total. No cambia
  ninguna propuesta, track, anotación ni ID. `unambiguous` ofrece un candidato; `extends_reviewed`
  ofrece uno que extendería un track revisado (uno que continúa una semilla, o uno cuyo ID está en
  `reviewed`, las propuestas ya aceptadas), algo que solo hace una persona. Dos tracks revisados
  nunca son candidatos entre sí, y una oferta que uniría dos mediante una cadena de ofertas se
  retiene como `ambiguous`. `needs_review` es verdadero para todos los estados salvo `unambiguous`.
- **Rechazos.** Una propuesta que no se hizo contra el origen del conjunto es `PROPOSAL_MISMATCH`, y
  un conjunto de más de `MAX_REIDENTIFICATION_TRACKS` (1000) tracks es `INVALID_SEQUENCE_RANGE`. Un
  ID de `reviewed` que el conjunto no propone, o un embedding cuya clave no es un fotograma
  propuesto, o vacío, no finito, de longitud cero o de otra dimensión que los demás, es un
  `ValueError`.

El protocolo de evaluación es `tests/kernel/test_tracking_reidentification.py`.
`measure_reidentification(proposals, answers, truth)` puntúa las respuestas contra el objeto real de
cada propuesta, leyendo los tracks como lo hace `reidentify`: `reappearances` (tracks consecutivos
de un objeto, en los que el posterior empieza después de que se pierde el anterior), `recovered`
(ofertas que unen dos tracks de un mismo objeto), `false_merges` (ofertas que unen dos objetos) y
`held_for_review` (respuestas ambiguas), con `identity_recovery` como la razón entre las dos
primeras. Una verdad de referencia a la que le falta una propuesta, o una respuesta que nombra un
track que el conjunto no propone, es un `ValueError`. Los datos de prueba son un auto oculto durante
diez fotogramas, dos autos ocultos a la vez en carriles distintos, un auto que reaparece a medio
camino entre dos autos estacionados parecidos (retenido para revisión solo con el movimiento,
recuperado con embeddings) y un auto distinto que sale por donde se predice uno oculto, rechazado por
apariencia, retenido para revisión cuando solo el auto oculto tiene un embedding y contado como
fusión falsa solo con el movimiento, razón por la que vale la pena aportar evidencia de apariencia.

### Descubrir objetos nuevos y tracks perdidos

`discover(proposals, parameters, *, eligible=None, reviewed=frozenset(), reidentifications=(),
existing=(), frame_size=None)` (solo en el kernel; todavía ninguna interfaz REST, CLI o MCP lo
ofrece) es un paso explícito que quien llama ejecuta sobre un `TrackProposalSet`, en las posiciones
que designa como `eligible` (una colección de enteros, cada uno dentro del rango del origen, con las
repeticiones contadas una vez, como máximo `MAX_DISCOVERY_POSITIONS`, 300; `None` designa todas las
posiciones del rango, así que una fuente a la que le faltan posiciones designa las que contiene).
Solo se leen las posiciones que alcanzó la ejecución: un candidato empieza, y una pérdida se
detecta, antes de `stopped_at` o hasta el final del rango. Con `eligible=None`, todo objeto visible
al inicio del rango es candidato a objeto nuevo salvo que una semilla lo continúe o que su caja se
suministre en `existing`. Nada lo ejecuta de forma implícita, y el payload, el origen, las
propuestas y los ID de una ejecución son los mismos se llame o no. Su respuesta, un
`TrackDiscovery`, no cambia ninguna propuesta, track, anotación ni ID.

- **Candidatos a objeto nuevo.** Un track cuyo primer fotograma visible está en una posición
  elegible es candidato salvo que algo conocido lo explique: continúa una semilla, su ID está en
  `reviewed` (las propuestas ya aceptadas), o una respuesta de reidentificación de cualquier estado
  (incluidas las ambiguas) lo nombra como reaparición. Un candidato nombra su propuesta, la
  aparición y la posición de su primer fotograma, y la caja que el detector encontró allí. Su
  `identity` es `new_object_identity(source_id, label_class, first_annotation_id)`, un UUIDv5: el ID
  de anotación de una caja propuesta no depende del rango ni de los parámetros de asociación, así
  que dos ejecuciones de una misma tarea y modelo que ven por primera vez el objeto en la misma caja
  lo nombran igual, y nunca nombran igual a dos objetos. El ID de anotación se deriva de la tarea,
  la versión del esquema, la conexión, el modelo y el prompt, así que la identidad es estable solo
  dentro de una misma tarea y un mismo modelo; otra tarea u otro modelo nombran de nuevo al mismo
  objeto.
- **Los duplicados se controlan, nunca se descartan.** Un candidato cuya primera caja se superpone,
  en al menos `DiscoveryParameters.duplicate_iou` (0.7 por defecto), con una caja de la misma clase
  en la misma posición (una caja almacenada que quien llama nombra en `existing`, como máximo
  `MAX_DISCOVERY_EXISTING`, 10000; una en una posición donde no empieza ningún candidato, esté en el
  rango o no, se ignora; el fotograma visible de otro track propuesto; o un fotograma visible de un
  candidato conservado antes) se enumera en `duplicates` con la caja con la que más se superpone
  (`existing`, `track` o `candidate`, su ID y la superposición; el ID menor en caso de empate). Los
  candidatos se ordenan por posición, luego por el track más largo, el primer fotograma con mayor
  confianza y el ID de la propuesta, así que el orden del conjunto no cambia nada. Una semilla queda
  antes de todos los fotogramas de su ejecución, así que ningún candidato puede repetir una.
- **Tracks perdidos, nunca extendidos.** Un track está perdido cuando una posición elegible
  posterior a su último fotograma queda dentro de la ejecución (antes de `stopped_at`, o hasta el
  final del rango); `lost_position` es la primera. Su `reason` es, en este orden: `reidentified`
  cuando una respuesta ofrecida, no ambigua, de `reidentifications` lo nombra como el candidato
  perdido (`explained_by` el track posterior); `left_frame_edge` cuando se da `frame_size` y su
  última caja está a no más de `edge_margin` (0.02 del ancho o alto del fotograma por defecto) de un
  borde por el que su movimiento la estaba sacando (estrictamente hacia fuera: una caja quieta, o
  una que se mueve a lo largo del borde, no salió); `occluded` cuando un track de otra clase tiene
  en `lost_position` una caja visible que cubre `occlusion_coverage` (0.5 por defecto) del lugar
  donde la sitúa la velocidad constante de sus últimas `motion_window` (2 por defecto)
  observaciones, semilla incluida (`explained_by` el que más cubre, el de ID menor en caso de
  empate, sea cual sea el orden del conjunto); en otro caso, `unexplained`. Una caja de su propia
  clase en ese lugar no es un oclusor: es el objeto todavía a la vista bajo otro track, un cambio de
  identidad, y la pérdida sigue siendo `unexplained`. Un track perdido nombra su último fotograma
  visible y la posición en la que faltó, y no lleva ninguna caja, predicción ni ID de anotación para
  ella ni para nada posterior, así que no se puede aceptar nada más allá de una pérdida. Un track
  visto hasta la última posición de la ejecución, o sin ninguna posición elegible posterior, no está
  perdido.
- **Rechazos.** Una propuesta que no se hizo contra el origen del conjunto es `PROPOSAL_MISMATCH`.
  Un conjunto de más de `MAX_DISCOVERY_TRACKS` (1000) tracks o que propone dos veces un mismo ID de
  track, demasiadas cajas almacenadas, un `reviewed` que no es un set, o un `eligible` que no es una
  colección de enteros (un bool, float o string no lo es), está vacío, excede el tamaño o está fuera
  de rango es `INVALID_SEQUENCE_RANGE`. Un ID de `reviewed` o una reidentificación que nombra un
  track que el conjunto no propone, una reidentificación que nombra su propio track como el
  candidato perdido, o un `frame_size` que no es un ancho y alto positivos y finitos, es un
  `ValueError`.

El protocolo de evaluación es `tests/kernel/test_tracking_discovery.py`: dos autos que llegan juntos
(dos identidades, las mismas con otro rango y otros parámetros de asociación), un auto detectado dos
veces en una caja (controlado contra su track), dos candidatos de una caja (se conserva el más
largo, y después el de mayor confianza), una caja almacenada en la misma posición (controlada) y en
otra posición, clase o superposición (no), un auto oculto detrás de un muro (perdido como
`unexplained`, o `reidentified` cuando la reidentificación ofrece su continuación), un auto que sale
por cada uno de los cuatro bordes (`left_frame_edge`) pero no uno quieto en un borde o que se mueve
a lo largo de él, un auto que avanza hasta un camión estacionado (`occluded`, con el camión
nombrado sea cual sea el orden) pero no hasta un auto estacionado ni hasta un auto que aparece
donde se perdió (`unexplained`), una ejecución detenida antes de detecciones posteriores (no se lee
nada después de ella), el ordenamiento verificado en todos los órdenes de cuatro tracks, y cada caja
que nombra una respuesta comprobada contra las del detector.

### Evaluar la identidad del seguimiento

`score_tracking(truth, predicted)` (solo en el kernel; ninguna interfaz REST, CLI o MCP lo ofrece)
puntúa tracks predichos contra tracks de referencia (ground truth) sobre una secuencia y una clase
de cajas, siguiendo las definiciones de la implementación de referencia
[TrackEval](https://github.com/JonathonLuiten/TrackEval). Un track de cualquiera de los dos lados es
un `EvaluatedTrack`: un `id` de tipo string y sus `TrackedBox`es, con una `position` entera y una
caja alineada con los ejes, en orden ascendente de posición, una por posición.
`evaluated_tracks(proposals, label_class=...)` convierte los tracks de una clase de un
`TrackProposalSet` en tracks predichos, con el ID de la propuesta como clave y solo con los
fotogramas visibles: la caja predicha de un intervalo ocluido nunca se puntúa. `label_class` solo se
puede omitir cuando el conjunto contiene como máximo una clase; una clase que el conjunto no
contiene no da ningún track. La respuesta es un valor `TrackingScore`; no se lee ni se escribe nada
en un workspace.

- **Protocolo.** La similitud es el IoU de las cajas, calculado como lo hace TrackEval a partir de
  las esquinas de las cajas, así que se mantiene entre 0 y 1 y una caja comparada consigo misma
  puntúa exactamente 1; un IoU cuya unión no es mayor que el épsilon de máquina es 0. Solo se
  puntúan las posiciones que contiene algún track; una posición que no contiene ninguno de los dos
  lados no cambia nada, como en TrackEval. Las respuestas dependen solo de los ID y las cajas, nunca
  del orden en que se dan los tracks.
- **Cambios de identidad y fragmentaciones (CLEAR).** Cada posición se empareja con el método
  húngaro sobre pares con un IoU de al menos `MATCH_IOU_THRESHOLD` (0.5), prefiriendo el par que
  continúa el emparejamiento de la posición anterior. Un track real emparejado con un ID predicho
  distinto del de su último emparejamiento (por más antiguo que sea) es un cambio de identidad. Una
  fragmentación es un track real vuelto a emparejar después de una posición en la que quedó sin
  emparejar, contada después de su primer emparejamiento. Como en TrackEval, una posición en la que
  un lado no tiene ninguna caja no empareja ni interrumpe un emparejamiento. `mean_matched_iou` es
  el IoU medio de estos emparejamientos.
- **IDF1, IDP, IDR.** Los tracks completos se emparejan uno a uno para maximizar IDTP, las cajas que
  un par emparejado tiene en la misma posición con un IoU de al menos 0.5; IDFN e IDFP son las cajas
  reales y predichas que quedan fuera, e `IDF1 = IDTP / (IDTP + (IDFP + IDFN) / 2)`.
- **HOTA.** Cada posición se empareja una vez, maximizando el alineamiento global del par multiplicado
  por su IoU. En cada alpha de `HOTA_ALPHAS` (de 0.05 a 0.95 en pasos de 0.05), un emparejamiento
  cuenta cuando su IoU alcanza alpha: `DetA = TP / (TP + FN + FP)`, `AssA` es la media, sobre los
  emparejamientos, del `TPA / (TPA + FNA + FPA)` del par emparejado, `LocA` es el IoU medio de los
  emparejamientos, y `HOTA = sqrt(DetA * AssA)`. `by_alpha` contiene cada alpha; `hota`,
  `detection_accuracy`, `association_accuracy` y `localization_accuracy` son las medias sobre los
  alphas.
- **Por posición.** `frames` enumera cada posición puntuada: las cajas de cada lado, los
  emparejamientos CLEAR, los cambios allí y su IoU medio.
- **Lados vacíos.** Como en TrackEval, sin cajas en un lado, IDF1, IDP, IDR, HOTA, DetA y AssA son 0
  y LocA es 1, incluso cuando ambos lados están vacíos; los IoU medios son `None` donde nada se
  emparejó, donde el MOTP de TrackEval reportaría 0.
- **Rechazos.** Una caja que no es un rectángulo finito (un `bool` o un string en lugar de un
  número, una posición float, un valor no finito o un lado que no es positivo), un ID vacío o
  demasiado largo, un track vacío y cajas fuera de orden de posición son errores de validación. Dos
  tracks de un lado que comparten un ID son un `ValueError`. `INVALID_SEQUENCE_RANGE` rechaza una
  caja fuera del rango medible (una coordenada de esquina cuya magnitud supera `MAX_BOX_COORDINATE`
  (1e7 píxeles), o un lado, medido entre las esquinas, más corto que `MIN_BOX_SIDE` (1e-6 píxeles),
  de modo que una caja demasiado pequeña para sobrevivir a sus propias coordenadas termina por
  subdesbordamiento en un rechazo y no en un IoU cero o desbordado), más de `MAX_EVALUATED_TRACKS`
  (50) tracks por lado, lo que además limita cada lado a 50 cajas en una posición, y más de
  `MAX_TRACKING_OCCURRENCES` (300) posiciones entre ambos lados. `evaluated_tracks` rechaza con
  `INVALID_SEQUENCE_RANGE` un conjunto de varias clases sin `label_class`, dos propuestas que
  comparten un ID, y una caja o un track propuesto que la evaluación no puede admitir.

El protocolo de evaluación es `tests/kernel/test_tracking_metrics.py`. Cada medida se comprueba en
tracks de juguete con valores derivados a mano (seguimiento perfecto, un solo cambio,
fragmentación, un objeto no detectado, un track falso positivo, identidades intercambiadas en un
cruce, un intervalo de oclusión, reaparición con un ID nuevo, un objeto nuevo) y en escenas
aleatorias con semilla contra una reimplementación independiente del código de TrackEval que
empareja por fuerza bruta. Datos de prueba sintéticos con semilla para oclusión, cruce,
reaparición y un objeto nuevo fijan las puntuaciones de las líneas base de asociación por
superposición y con controles, y muestran que `reidentify` recupera la identidad que un intervalo
largo cambió.

Limitaciones y casos de fallo:

- **Solo sintéticos.** Los datos de prueba son cajas generadas con fluctuación (jitter) con semilla;
  ninguna puntuación de aquí afirma algo sobre un detector, un rastreador o un video real.
- **Empates.** Cuando varios emparejamientos puntúan exactamente igual, una regla fija sobre el
  orden de los ID de los tracks elige uno, mientras que TrackEval deja la elección a su solver: con
  entradas exactamente empatadas, como cajas idénticas, ambos pueden reportar emparejamientos
  distintos con la misma puntuación y, por tanto, distintos conteos de cambios.
- **Alcance.** Una clase y una secuencia a la vez, solo cajas: sin máscaras, sin promedios por clase
  ni entre varias secuencias, sin regiones de multitud o distractoras, y sin ningún preprocesamiento
  propio de un benchmark. Las puntuaciones de varias secuencias no se combinan.
- **Costo.** El emparejamiento es Python puro, cúbico en las cajas que empareja a la vez, y se
  divide en grupos independientes de cajas superpuestas. El límite de tracks acota el peor caso: con
  50 tracks por lado en 300 posiciones, una escena en la que cada caja se superpone con todas las
  demás en cada posición tardó en puntuarse entre 4.1 y 4.9 segundos, y una en la que las
  identidades se asignan al azar, unos 0.5 segundos, medidos en un equipo de escritorio x86-64 con
  CPython 3.13. Segundos, no milisegundos.

### Ejemplos positivos y negativos

`ExampleService.select(job_id, source_id, label_class, positives=None, negatives=())` (solo en el
kernel; todavía ninguna interfaz REST, CLI o MCP lo ofrece) devuelve los ejemplos de una clase en
una fuente de secuencia como un `ExampleSet`. Cada ejemplo lleva su polaridad, clase, geometría,
fuente, aparición, posición, activo, versión del esquema y `revision`. La llamada lee la tarea, su
progreso, las apariciones, las anotaciones y la versión fijada desde un mismo snapshot y no escribe
nada: no cambia ninguna etiqueta, progreso ni `touched_at`.

- **Un positivo es un fotograma clave de la clase.** Con `positives=None` el conjunto es exhaustivo:
  todas las anotaciones de la clase en una aparición que la tarea juzgó, según las
  [reglas de fotogramas clave](#keyframes-a-judged-annotation-at-an-occurrence); los fotogramas que
  la tarea no puede ofrecer se omiten. Los positivos nombrados
  (`PositiveExampleRef(occurrence_id, annotation_id)`), en cambio, se rechazan en lugar de omitirse,
  con los rechazos de fotograma clave, y con `KEYFRAME_CLASS_MISMATCH` para otra clase. Su revisión
  es la de la anotación.
- **Un negativo se declara, nunca se infiere.** Un fotograma sin etiquetas de la clase, incluido uno
  revisado y vacío, no es un negativo. Solo lo es un `NegativeExample(occurrence_id, geometry)` que
  quien llama nombre: una región en la que no está el objeto de la clase, o el fotograma completo
  cuando `geometry` es `None`. Debe estar en un fotograma que la tarea juzgó (`ASSET_NOT_JUDGED`,
  `ASSET_NOT_WRITABLE`, `ASSET_NOT_IN_JOB`), de la fuente nombrada (`KEYFRAME_SOURCE_MISMATCH`), con
  una geometría que la clase declare (`DISALLOWED_GEOMETRY`; un tag de clasificación es
  `INVALID_ANNOTATION`) que se superponga con su activo (`ANNOTATION_GEOMETRY_OUT_OF_BOUNDS`). Un
  negativo de fotograma completo en un activo que tiene una etiqueta de la clase, o una región igual
  a la geometría de una etiqueta así, es `NEGATIVE_EXAMPLE_CONTRADICTED`; una región que solo se
  superpone con una etiqueta no se juzga. Su revisión es un sha256 de la polaridad, la clase, la
  versión fijada y la geometría, así que nunca es igual a la de un positivo.
- **Determinista.** Los positivos y los negativos vienen cada uno en orden de posición, luego por
  aparición y clave (el ID de anotación para un positivo, la revisión para un negativo). Un ejemplo
  repetido cuenta una vez y el orden en que los nombró quien llama no importa, así que la misma
  evidencia siempre da el mismo conjunto y la misma `revision` del conjunto. Una clase que la
  versión fijada no declara es `LABEL_CLASS_NOT_IN_SCHEMA`.

**Las ediciones y eliminaciones se detectan, no se siguen.** `ExampleService.verify(examples)`
vuelve a leer la evidencia del conjunto que se tiene desde un mismo snapshot y devuelve un
`ExampleCheck` cuya lista `changes` contiene, en orden de posición, cada ejemplo que cambió;
`current` es verdadero cuando no hay ninguno:

| Tipo | Significado |
| --- | --- |
| `edited` | La anotación de un positivo tiene ahora otra revisión, cambio de clase incluido; la revisión de un negativo cambió con la versión fijada. |
| `deleted` | La anotación de un positivo, o la aparición de cualquiera de los dos tipos, ya no existe. |
| `withdrawn` | El fotograma ya no está juzgado en la tarea, o la versión fijada ya no admite la clase o la geometría del negativo. |
| `contradicted` | Una etiqueta de la clase cubre ahora un negativo de un modo que `select` rechazaría. |
| `added` | Una anotación juzgada de la clase que un conjunto exhaustivo no contenía. Un conjunto de positivos nombrados no reporta ninguna. |

Una etiqueta eliminada y dibujada de nuevo con el mismo contenido es `deleted` más, para un conjunto
exhaustivo, `added`: el ID de anotación es parte de la identidad de un positivo. `verify` reporta y
no cambia nada; rechazar o recalcular lo que se construyó a partir de un conjunto desactualizado le
corresponde a quien llama.

### Bancos de ejemplos por clase

`ExampleBankService` (solo SDK y kernel; todavía sin interfaz REST, CLI o MCP) conserva en el
workspace los ejemplos que una persona decidió conservar, un banco por cada
`(project, schema_version, class)`
([la decisión](architecture/decisions/a-class-example-bank-holds-references-never-copies.md)).
Un cambio de esquema nunca traslada entradas, y los bancos de otras clases, versiones y proyectos
nunca se mezclan.

- **Solo referencias.** Una entrada positiva tiene la forma de `PositiveExampleRef`: anotación,
  aparición y la revisión de la anotación, más el hash de contenido del activo y, cuando se da
  `embedding_model` y el almacén contiene uno, la clave y la identidad del modelo del embedding de
  la región. Un negativo es solo explícito, con la misma clave de arriba: aparición y revisión del
  negativo. Los vectores permanecen en el almacén de embeddings.
- **Elegibles.** El activo del fotograma debe ser uno que una persona confirmó y en el que nadie ha
  escrito desde entonces (la regla de embeddings); un fotograma que alguna tarea mantiene en
  `pre_labeled` queda excluido, igual que uno no juzgado u omitido: `EXAMPLE_NOT_ELIGIBLE`, que
  también cubre una anotación de otra clase o versión del esquema. Un negativo sigue las reglas de
  `select` de arriba.
- **Uno por anotación.** Una anotación ya incluida en el banco mediante otra aparición de su activo
  se omite, y una anotación con track se incluye solo en la aparición en la que su track la observa
  (`ANNOTATION_NOT_AT_OCCURRENCE` en caso contrario).
- **Límite conocido.** La contradicción de negativos es la de `select`: geometría exactamente igual,
  o cualquier etiqueta de la clase para un negativo de fotograma completo, sea cual sea su versión
  del esquema. Una caja desplazada por muy poco o contenida en un objeto etiquetado se acepta.
- **Límites.** `MAX_BANK_POSITIVES` y `MAX_BANK_NEGATIVES`, 50 de cada uno por clase. Una adición
  que superaría uno se rechaza entera con `CLASS_EXAMPLE_BANK_FULL`; no se desaloja nada. Un ejemplo
  que ya está se omite, así que añadirlo de nuevo conserva la revisión. Las comprobaciones y las
  escrituras ocurren bajo el bloqueo de escritura, así que dos adiciones en el límite no pueden
  tener éxito ambas.
- **Revisión.** Un sha256 sobre el ámbito y, por polaridad, la fuente, la aparición, el ID de
  anotación (vacío para un negativo), la revisión, el hash del activo y la clave del embedding de
  cada entrada, ordenadas por ID de fuente, posición, ID de aparición y luego ID de anotación o
  revisión del negativo. No interviene ningún reloj ni aleatoriedad.
- **Las ediciones se reportan, no se siguen.** `check` enumera cada entrada que está `edited`,
  `deleted`, `withdrawn` o `contradicted` (los tipos de arriba; un fotograma cuyo activo o hash de
  contenido cambió es `edited`, y la procedencia de una etiqueta por sí sola no cambia nada); `bank`
  devuelve las entradas tal como están almacenadas, desactualizadas o no; tanto él como `check` y
  `snapshot` rechazan un proyecto, versión del esquema o clase desconocidos. `snapshot` devuelve el
  `ExampleBank` congelado solo cuando ninguna está desactualizada y, en caso contrario, lanza
  `EXAMPLE_BANK_STALE`. `remove` es la única forma de que salga una entrada, y actualizar un
  positivo editado es un `remove` seguido de un `add`.

### Sugerir objetos a partir de ejemplos de clase

`ExampleSuggestionService.suggest` (solo SDK y kernel; todavía sin interfaz REST, CLI o MCP) puntúa
contra un banco de clase las regiones candidatas que un detector encontró en un activo
([la decisión](architecture/decisions/examples-re-rank-and-gate-a-detectors-candidates.md)). El
detector localiza; el banco decide qué candidatos se conservan y en qué orden. No se escribe nada:
la respuesta son valores, y una sugerencia se convierte en etiqueta solo mediante
`ProposalService.accept`.

- **La llamada.** El `origin` contra el que se hicieron los candidatos del detector (designa el
  activo y la versión del esquema, y los ID de las propuestas devueltas se derivan de él), un
  snapshot `ExampleBank` congelado, las geometrías candidatas, un `min_score` obligatorio, el
  `EmbeddingModel` y la `RegionExtraction` con los que se generaron los embeddings de los positivos
  del banco, y un `EmbeddingProvider`. Vuelve a leer el banco y lanza `EXAMPLE_BANK_STALE` cuando la
  evidencia de una entrada cambió o el banco ya no es el del snapshot.
- **El mismo modelo, la misma regla, o se rechaza.** El ID de modelo, la revisión y el hash de
  preprocesamiento registrados de cada positivo deben ser iguales a los de `model`, y su clave debe
  ser la que produce `extraction`; de lo contrario se lanza `EXAMPLE_MODEL_MISMATCH` antes de
  generar ningún embedding. Los vectores del banco nunca se regeneran. Un banco sin ningún positivo
  con embedding se rechaza con `EXAMPLE_BANK_NOT_EMBEDDED`.
- **Candidatos.** Como máximo `MAXIMUM_SUGGESTION_CANDIDATES` (100) por llamada; de lo contrario,
  `SUGGESTION_CANDIDATES_EXCEEDED`. Una geometría repetida, una forma que la clase no admite en el
  esquema fijado, una región fuera del activo y una sin píxeles que recortar se descartan y se
  cuentan. El resto se recorta con `region_crop` según `extraction` y se envía a generar embeddings
  en una sola solicitud; no se almacena nada.
- **La puntuación** es `max_positive_cosine_less_negative_excess`: `p` es la mayor similitud coseno
  con un positivo del banco y `n`, la mayor con un negativo del banco que tenga una región. La
  puntuación es `p` sin un negativo así; en otro caso, `p - max(0, n - p)`, limitada a `[0, 1]` y
  redondeada a seis decimales. **Es una similitud, no una probabilidad, y no está calibrada.** No
  hay umbral por defecto: un candidato que puntúa menos que `min_score` se descarta y se cuenta. Un
  negativo de fotograma completo no tiene región y se cuenta, pero no se usa.
- **El orden** es por puntuación descendente, luego por el borde superior e izquierdo de la ventana
  de recorte de la región y luego por el hash de su geometría. No se lee ningún reloj ni
  aleatoriedad, así que las mismas entradas dan el mismo orden.
- **Nunca sus propios ejemplos.** Una entrada del banco, de cualquier polaridad, que esté en el
  activo que se puntúa o cuyo activo tenga el hash de contenido del origen queda fuera de la
  comparación por construcción y se cuenta en `entries_excluded_same_asset`; de lo contrario, un
  activo etiquetado coincidiría con su propia etiqueta en aproximadamente 1.0. Cuando eso no deja
  ningún positivo, la llamada se rechaza con `EXAMPLE_BANK_NOT_EMBEDDED`. Los positivos sin
  embedding se omiten y se cuentan en `positives_without_embedding`.
- **Un banco comprobado.** El banco que se pasa debe llevar la revisión de su propio contenido, y el
  banco almacenado se vuelve a leer dentro de un snapshot de lectura y debe tener esa revisión; de
  lo contrario, `EXAMPLE_BANK_STALE`; el banco almacenado es el que se puntúa y se registra. El
  vector de un positivo se lee después, así que un vector que desaparezca en ese intervalo es
  `EMBEDDING_NOT_FOUND` o `WORKSPACE_CORRUPT`, nunca una omisión silenciosa. Un vector de otra
  dimensión que la del banco es `EXAMPLE_MODEL_MISMATCH`.
- **Solo la forma.** Un candidato se filtra por su forma contra la clase fijada. La cantidad de
  puntos clave, el esqueleto y los atributos no se comprueban, así que aceptar una sugerencia aún
  puede rechazarse.
- **Procedencia.** Una sugerencia aceptada es una etiqueta de modelo común cuya `confidence` es la
  puntuación del banco y cuyo origen es el del detector. Los mínimos del origen recortan
  las puntuaciones propias del detector, así que no se aplican a la del banco: cada sugerencia lleva
  `scoring` (la regla de la puntuación y `min_score`), que forma parte de su ID. `accept` le exige ese
  `min_score`, y la etiqueta lo registra como `inference.minimum_confidence` y en su `derivation`
  con el nombre de la regla. La revisión del banco y el modelo de embeddings están solo en el
  registro de la sugerencia, no en la etiqueta. Aceptar tanto la propuesta del propio detector como
  la sugerencia para la misma geometría escribe la caja dos veces, ya que la confianza forma parte
  del ID; quien llama elige una. Lo mismo ocurre con una aceptación `reviewed` de una sugerencia
  hecha de nuevo con otro `min_score`, igual que con una propuesta de detector hecha de nuevo con
  otro mínimo.
- **El registro** (`ExampleSuggestions`) contiene el nombre de la agregación, `min_score`, la
  revisión del banco, la identidad del modelo, el hash de extracción, los conteos (candidatos, cada
  descarte, con embedding, por debajo de `min_score`, conservados, positivos y negativos comparados)
  y, por sugerencia, la aparición, la anotación y el hash de contenido del activo del mejor
  positivo, con su similitud, y la mejor similitud negativa. La `Proposal` de cada sugerencia lleva
  la puntuación como `confidence`.

### Refinar sugerencias a partir de correcciones

`SuggestionRefinementService.refine` aplica a un banco de clase las decisiones de revisión
explícitas de una persona y reporta qué hicieron con las sugerencias de los activos que indiques. Es
solo de kernel y SDK, como el banco y la sugerencia sobre los que se construye.

- **Cuatro decisiones, nada inferido.** `confirmed` es un positivo que una persona confirmó,
  `negatives` un negativo explícito, y `withdrawn_positives` y `withdrawn_negatives` retiran uno u
  otro. Una sugerencia rechazada no es un negativo: descartar una propuesta no cambia nada, y una
  región se vuelve un negativo solo cuando quien llama la nombra como tal. La salida de un modelo
  nunca se convierte en evidencia, porque el banco solo admite fotogramas confirmados, y no se
  escribe, edita ni elimina ninguna anotación.
- **Una transacción.** Las decisiones se aplican juntas, los retiros primero, mediante
  `ExampleBankService.revise`, que se rechaza por completo si alguna decisión no es elegible, si se
  superaría un límite o si el banco ya no es el snapshot que tiene quien llama
  (`EXAMPLE_BANK_STALE`). Antes se genera el embedding de cada positivo confirmado con el modelo y la
  regla de región del banco, reutilizando un vector almacenado.
- **Antes y después.** Los candidatos se puntúan con el snapshot y de nuevo con el banco revisado.
  Por activo, el resultado enumera cada región que fue `gained`, `lost` o `rescored`, con las
  puntuaciones; las regiones sin cambios se omiten. Ambas puntuaciones son deterministas, así que el
  mismo banco, decisiones y candidatos dan el mismo refinamiento.
- **Una corrección mueve los otros activos.** Una entrada del activo que se puntúa queda fuera de su
  propia puntuación, así que una corrección cambia las sugerencias de los activos que pasas, no las
  del activo en el que se hizo.
- **Límites.** Como máximo `MAXIMUM_REFINEMENT_CANDIDATES` (500) candidatos entre todos los activos,
  y cada activo sujeto además al límite de sugerencias (`SUGGESTION_CANDIDATES_EXCEEDED`). Si se
  rechaza la segunda puntuación, las decisiones quedan aplicadas; vuelve a leer el banco.

## Por HTTP

La [API](api.md) son los cuatro métodos de este servicio, bajo la tarea que es dueña del trabajo.

```
GET    /jobs/{id}/assets/{asset_id}/annotations     → 200 AnnotationPage
POST   /jobs/{id}/annotations   [AnnotationCreate]  → 201 AnnotationPage
PATCH  /jobs/{id}/annotations   [AnnotationUpdate]  → 200 AnnotationPage
DELETE /jobs/{id}/annotations?id=&id=               → 204
```

La eliminación masiva recibe **parámetros de consulta `id` repetidos** en lugar de un ID por
solicitud, y ahí se ve la regla de todo o nada: tres DELETE serían tres transacciones, así que por
HTTP se podría llegar a un fallo parcial que el SDK se niega a permitir. Un cuerpo de solicitud en
DELETE es legal en OpenAPI 3.1 y suficientes proxies lo eliminan como para que sea mala idea
exigirlo.

`schema_version` no está en ninguno de los dos cuerpos de solicitud. La versión fijada se estampa en
lo que se envíe, así que un campo que un cliente pudiera definir y nunca observar sería una mentira;
vuelve en la respuesta. `asset_id` tampoco está en `AnnotationUpdate`: una anotación no puede pasar a
otro activo, y una solicitud que lo envíe se rechaza.

**Un rechazo que trata sobre un elemento lleva `detail.index`**, la posición en el array que envió el
cliente. No se escribió nada, y `LABEL_CLASS_NOT_IN_SCHEMA` por sí solo no puede decir a cuál de
cuarenta cajas se refería. Ese índice es `VisionSetError.index`, que este servicio define al salir de
su bucle por elemento y que publica la API: es un hecho sobre la llamada, así que vive en el kernel
en lugar de reconstruirse en la frontera.

Los modelos de la API pública vuelven a escribir las geometrías en lugar de publicar las del dominio,
y cada cuerpo de solicitud se convierte con `to_domain()` dentro de un **validador en tiempo de
parseo**. No es decoración: pydantic rechaza `provenance='model'` sin `model_ref`, una confianza
fuera de [0, 1] y una caja de área cero, y un `ValidationError` lanzado desde el cuerpo de una ruta no
es ni un `VisionSetError` ni un `RequestValidationError`: sin el validador llega al manejador
genérico y responde **500** a un payload claramente mal formado.

## En el editor de anotaciones

`@visionset/annotator` refleja este contrato en TypeScript, y lo refleja **exactamente**: campos en
`snake_case`, geometría anidada bajo su propia clave, puntos como pares `[x, y]`. No hay capa de
mapeo, a propósito: una segunda forma de escribir veinte campos es libre de desviarse, y un host
pagaría la conversión la escribiera quien la escribiera. Lo que devuelve
`GET /jobs/{id}/assets/{asset_id}/annotations` es lo que recibe el editor de anotaciones; lo que
emite el editor es lo que aceptan `POST`/`PATCH`.

El editor de anotaciones no puede leer los modelos de pydantic, y no debe depender en absoluto de
`@visionset/ui-core`: el contrato del editor es «sin HTTP, sin fetch», y `@visionset/ui-core` es la
capa de UI del dominio, que accede a los datos a través de un cliente que suministra su host.
Depender de ella para alcanzar un contrato cambiaría la independencia del editor por un tipo. Así
que el contrato viaja como bytes, como ya lo hace `openapi.json`.
`tests/fixtures/wire_annotations.json` lo escribe `scripts/export_wire_fixtures.py` a partir del
propio `AnnotationOut`, y dos controles independientes lo mantienen en su sitio: uno de pytest hace
que el archivo coincida con la aplicación, y uno de vitest hace que TypeScript siga pudiendo parsear
el archivo. El trabajo de CI del frontend no instala Python y lee solo lo que está confirmado en el
repositorio. Regenéralo con:

```
uv run python scripts/export_wire_fixtures.py
```

**Dos vocabularios, una unión, y el editor conserva ambos.** `GeometryType` nombra nueve geometrías
porque eso es lo que declara una `LabelClass` (consulta los [esquemas](schemas.md)); `Geometry` tiene
una variante para cada una que implementa el kernel, porque eso es lo que puede llevar una
anotación. Así que `parseGeometry` distingue una geometría declarada de un error tipográfico: una que
el kernel declara pero para la que el editor de esta compilación no tiene modelo se rechaza con las
palabras del propio kernel (`UNSUPPORTED_GEOMETRY`), y el remedio es esperar una variante en lugar de
corregir a quien llama. `polyline` era el ejemplo aquí hasta que #223 publicó su variante y #342 su
herramienta, y `mask` hasta que #1162 publicó su variante: la llegada del remedio, que es exactamente
lo que la separación predecía que ocurriría.

El parser es estricto con las claves desconocidas además de las que faltan. No es puntillosidad: el
editor devuelve lo que se le dio, así que una clave que descartara en silencio sería un campo que el
kernel escribió y el editor borró. **No** vuelve a comprobar límites: una caja de área cero y un
polígono de dos puntos los rechazan, más arriba, los modelos dueños de la regla, y una segunda copia
se desviaría.

## Límites que el editor mantiene a propósito

Este es el comportamiento estable, comprobado de extremo a extremo por
`frontend/app/cycle/annotation-conformance.spec.ts`; cambiar un límite es una decisión de producto,
no una corrección.

- **Teclado.** Una clase se elige con su dígito y `v` vuelve a la selección. La primera forma de un
  fotograma necesita el puntero, y una forma se mueve con el puntero; no hay forma de dibujar la
  primera con el teclado ni de desplazar una. Copiar, pegar, Delete, deshacer, rehacer y cambiar la
  clase desde el panel de objetos son accesibles desde el teclado. `←` / `→` pasan de un fotograma a
  otro, guardando antes, y `‹` / `›` en el encabezado del panel son botones que pueden recibir el
  foco y hacen lo mismo. Tab nunca queda atrapado: sale del canvas, llega a las filas de clases, a
  los controles de objetos, a deshacer, a la galería y al selector paso a paso con un indicador de
  foco visible, y regresa al inicio.
- **Eliminar una forma y excluir un fotograma son instantáneos.** Ninguno pide confirmación; ambos se
  pueden deshacer (una exclusión con Include again), que es la razón de que falte el diálogo.
  `delete` tampoco tiene `confirm=` en el SDK (arriba).
- **Ningún control del editor quita un activo.** La membresía se edita mientras el lote es un
  `draft`; después de la aprobación, `DELETE /batches/{id}/assets` es 409 `BATCH_NOT_EDITABLE`, y la
  forma de excluir un fotograma es Exclude en la revisión de la tarea (el movimiento `skip`).
  Eliminar un lote completo es un acto aparte y confirmado: `DELETE /batches/{id}` sin
  `?confirm=true` es 409 `CONFIRMATION_REQUIRED`, y el navegador pregunta antes.
- **Una pose se corrige articulación por articulación.** No hay movimiento, escalado ni reflejo de la
  persona entera, ni mapeo izquierda/derecha: el editor nunca intercambia una articulación izquierda
  por una derecha. Las máscaras se pintan y se borran, no se remodelan: no hay control para unir,
  dividir ni para regiones poligonales (consulta
  [la barra de herramientas](ui/annotator.md#the-tool-strip)).

## Las teclas se asignan en un solo lugar, y la tabla son datos

v1 ofrecía todo su teclado con una línea, `document.addEventListener("keydown", onKey)`, sobre una
cadena `if`/`else` de 210 líneas, y su botón de confirmar polígono hablaba con esa cadena llamando a
`document.dispatchEvent(new KeyboardEvent("keydown", …))`. `frontend/annotator/src/core/input/`
reemplaza ambos. Una combinación de teclas se resuelve en una **acción**, que son datos simples;
`runAction` es lo único que convierte una en una llamada al store.

| combinación | acción | origen |
| --- | --- | --- |
| `escape` | cancelar lo que esté en curso | v1 |
| `enter` | confirmar lo que esté en curso (cierra un polígono con ≥3 puntos); nada cuando no hay nada | v1 |
| `delete` | eliminar las anotaciones seleccionadas | v1 |
| `backspace` | quitar el último punto del polígono (mientras se dibuja; en otro caso no hace nada) | **#129**: v1 lo expresaba como un clic derecho |
| `mod+z` | deshacer | **nuevo**: v1 no tiene deshacer |
| `mod+shift+z` | rehacer | **nuevo** |
| `mod+a` | seleccionar todo | **nuevo** |
| `mod+c` | copiar la selección al portapapeles del editor de anotaciones | v1 |
| `mod+v` | pegarla en este fotograma, desplazada y seleccionada | v1 |
| `mod+0` | pedir al host que haga zoom al 100% | v1 |
| `?` | pedir al host la hoja de atajos | v1 |
| `h` | activar o desactivar la mano: activada, cualquier arrastre desplaza la vista | **#576** |
| `v` | modo de selección: ninguna clase activa | v1 |
| `1`-`9` | las primeras nueve clases del esquema, en el orden de autoría | **nuevo** |
| `c` | enfocar el filtro de clases | **nuevo** |
| `mod+s` | guardar ahora | **nuevo** |
| `arrowleft` / `arrowright` | pedir al host el fotograma anterior / siguiente (guardando antes) | **nuevo**: reemplazó a `x`, el Skip del editor |
| `r` | pedir al host la revisión de la tarea | **nuevo** |
| `t` | pedir al host los tags del fotograma | **nuevo** |
| `i` | pedir al host que abra o cierre la información del fotograma | **nuevo** |
| `s` | alternar Suggest, donde el host tiene una conexión de modelo | **nuevo** |
| `[` / `]` | sugerencia más gruesa o más fina, mientras se muestra una; si no, el tamaño del pincel, mientras se tiene el pincel | **nuevo** |
| `e` | alternar el pincel entre pintar y borrar, mientras se tiene el pincel | **#1505** |
| `n` | el siguiente trazo del pincel inicia una máscara nueva; con la herramienta de puntos clave, la siguiente pulsación inicia una persona nueva | **#1505**, **#1508** |
| `.` / `,` | seleccionar la articulación siguiente / anterior de la pose seleccionada, en el orden del esqueleto | **#1508** |
| `u` | pedir al host el siguiente fotograma sin resolver, dentro de los filtros de la galería (guardando antes; los fotogramas confirmados en bloque están resueltos y nunca se alcanzan); mientras las poses retienen el teclado, saltar la articulación que se está colocando o marcar la seleccionada como sin etiquetar y, sin articulación que saltar, el mismo paso de revisión | **#1514**, **#1508** |
| `l` | pedir al host el siguiente fotograma cuya puntuación del modelo esté por debajo del umbral de revisión (guardando antes) | **#1514** |
| `o` | cambiar la articulación seleccionada entre visible y ocluida | **#1508** |
| `arrowleft` / `arrowright` / `arrowup` / `arrowdown` | mientras hay una articulación seleccionada, desplazarla un píxel de la imagen; con `shift`, diez | **#1508** |
| `b` / `f` | mientras el fotograma está en una secuencia con tracks (`TRACK_BINDINGS`, una anulación del host): guardar e ir al fotograma anterior / siguiente del track seguido | **#1515** |
| `shift+b` / `shift+f` | lo mismo, al fotograma anterior / siguiente en el que falta el track seguido | **#1515** |
| `shift+m` / `m` | seguir el track anterior / siguiente de la secuencia | **#1515** |

Mientras se tiene el pincel o hay una máscara seleccionada, `MASK_BINDINGS` anula `mod+z`,
`mod+shift+z` y `delete` para que actúen sobre el historial y la selección del propio documento de
máscaras, no sobre los de la escena. Mientras se tiene la herramienta de puntos clave, o hay una pose
seleccionada con la herramienta de selección, `POSE_BINDINGS` hace lo mismo para el documento de poses
y además asigna `.`, `,`, `u`, `o`, `n`, `enter` (terminar la persona que se está colocando) y
`escape` (dejar de colocar, o soltar la persona seleccionada), ambas solo mientras hay algo que
terminar o soltar y no hay ninguna sugerencia abierta; las flechas desplazan una articulación
seleccionada en lugar de cambiar de fotograma.

La fusión en tres partes (valores por defecto, luego `classHotkeys(schema)` y luego las
anulaciones de un host) es **`defaultRegistry(schema, overrides)`**, exportada para que el adaptador
que resuelve una pulsación y la hoja de atajos del producto lean el mismo mapa (#189). Una hoja que
escribiera la fusión por su cuenta podría desviarse, que es lo que hacía por construcción el
`HelpModal.tsx` de v1, escrito a mano.

`mod` es ctrl **o** meta, unificados una sola vez, así que una tabla sirve para ambas plataformas. El
atajo de una clase `classification_tag` alterna el tag en lugar de volver activa la clase: pulsarlo
dos veces lo deshace. Antes de *activar* un tag, `runAction` consulta `InputHost.admitTag` del host;
un rechazo no cambia nada, y la regla y su frase siguen siendo del host (la revisión de etiqueta única
del editor lo usa). Para desactivar un tag nunca se pregunta. En cualquier otra clase, define la clase
activa, y emite un cambio de herramienta solo cuando la *herramienta derivada* cambió de verdad. Un
dígito que nombra una clase que el esquema ya no declara se rechaza y no hace nada, que es la misma
postura que adopta `tagCommand`: una asignación sobrevive a la clase que nombra, y perder una
pulsación es mejor que perder la sesión.

No están asignadas, cada una por una razón: `b`/`p`/`k` (las teclas de herramientas de v1; `l` ahora
avanza por la cola de revisión), porque aquí la herramienta se deriva de la clase, así que una tecla
de herramienta *es* una tecla de clase; y los atajos de atributos de carril, porque los atributos
pertenecen a un panel. **`Space` tampoco está aquí**, y eso es estructural más que una elección: es
la forma transitoria de la mano, que se mantiene presionada en lugar de pulsarse, y un `Keystroke` no
puede representar la liberación. Una fila aquí podría activar la mano y nunca volver a desactivarla.
En su lugar es una sustitución del adaptador, la categoría a la que ya pertenecen `enter` y `escape`.

### Copiar y pegar, y dónde vive un portapapeles

`mod+c`/`mod+v` fueron la cuarta entrada de esa lista hasta que #123 resolvió las cuatro preguntas que
había que responder antes de poder reclamarlas. Las cuatro viven en
`core/interaction/clipboard.ts`.

**El portapapeles no es del store.** Hay un `AnnotatorStore` por cada activo abierto (la página de
anotación lo hace estructural, al volver a montar su workspace por fotograma para que `mod+z` no pueda
entrar en las ediciones de la imagen anterior), así que un portapapeles dentro de uno moriría en cada
navegación. En cambio, es un objeto de sesión: una interfaz y un contenedor de cinco líneas en
`core/`, en manos de quien sobreviva al activo. La página de anotación tiene uno por **tarea**, que es
lo que hace funcionar *copiar el auto del fotograma 12 y pegarlo en el fotograma 13*.
`AnnotatorCanvas` crea el suyo cuando un host no suministra ninguno, así que la duplicación dentro
del fotograma no necesita ningún cableado.

**Nunca es el portapapeles del sistema.** `navigator.clipboard` es un global del DOM que `core/` no
puede nombrar, es asíncrono donde una pulsación no lo es, y está sujeto a permisos; pero la razón
decisiva es más pequeña: lo que se copia es una geometría en el sistema de píxeles de *este activo*,
sin sentido para cualquier otra aplicación y silenciosamente errónea si se pega en una.

**Pegar acuña de nuevo.** ID nuevo por anotación, `asset_id` y `schema_version` leídos del documento
en el que se pega, `provenance: "human"` fuera cual fuera el origen, y `job_id` / `model_ref` /
`confidence` en null: los campos que estampa un servicio. Deliberadamente no es `draftAnnotation`:
esa función siembra los *valores por defecto* declarados por la clase, lo que está bien para una
forma que alguien acaba de dibujar y mal para una copia, cuyo sentido es llevar lo que llevaba el
original.

**El desplazamiento es de 20 píxeles de pantalla**, el número de v1, dividido por el zoom en
`tolerance.ts`, el único módulo de `core/` autorizado a nombrar uno. Un desplazamiento fijo en
píxeles del activo sería invisible con un zoom ajustado en un fotograma grande y arrojaría la copia a
medio panel de distancia a 8×; «visiblemente distinta y que se pueda agarrar» es un hecho sobre una
pantalla. Pegar en un fotograma **más pequeño** limita igual que arrastrar contra el borde: la forma
se mueve tanto como puede, conserva su tamaño, y una más ancha que el fotograma se fija en 0 en lugar
de deformarse.

**Un segundo pegado avanza más.** La regla se expresa en términos del documento y no de un contador
(desplazar un delta; si cae sobre una anotación que este documento ya tiene con la misma clase y la
misma geometría, desplazar otra vez), así que un deshacer libera el lugar que ocupó y pegar en un
fotograma limpio empieza con un delta. Contra el borde del activo la búsqueda se queda sin espacio y
ahí las copias sí se apilan.

**Pegar un tag que el activo ya tiene no hace nada**, del mismo modo en que `tagCommand` hace
irrepresentable un segundo tag en lugar de rechazarlo. El kernel ahora rechaza directamente un
duplicado (`DUPLICATE_CLASSIFICATION_TAG`), lo que hace que la regla local importe más: sin ella,
pegar parecería haber funcionado y todo el guardado se rechazaría después, culpando a un índice.

Copiar es una **lectura** y funciona en modo de solo lectura: sacar una caja de un lote que ya no se
puede editar es como empieza una corrección. Pegar es una escritura y ahí la rechaza el propio motor.
Dentro de un campo de texto ambas combinaciones son del navegador, porque el adaptador comprueba
`isTextEntry` antes de ejecutar nada.

**Reasignar es una fusión.**
`registryOf([...DEFAULT_BINDINGS, ...classHotkeys(schema), ...overrides])`: gana la última, y una
anulación con acción `null` desasigna una combinación de teclas. Nada lanza un error ante un
duplicado, porque la fusión *es* la reasignación.

**Aquí nada está delimitado por un listener global, ni podría estarlo.** `src/core/` no puede nombrar
`document`, así que un adaptador conecta `onKeyDown` a la raíz enfocable propia del editor; la
delimitación es el burbujeo en el subárbol, sin ningún ciclo de vida de listeners. Dos booleanos hacen
trabajos distintos y no conviene fusionarlos: `resolve(...) !== null` responde *si esta pulsación es
nuestra*, que es lo que decide `preventDefault`, y `runAction(...).changed` responde *si hizo algo*.
El resto de lo que debe un adaptador (el control de entrada de texto, que Escape funcione a pesar de
él, el filtrado de IME, el tratamiento de `code` para dígitos en distribuciones donde la fila de
números va con shift) está enumerado en `core/input/index.ts`.

Continúa con la [referencia del editor de anotaciones](annotation-editor-reference.md).
