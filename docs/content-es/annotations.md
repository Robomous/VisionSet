# Anotaciones

Una anotación etiqueta un activo. Registra una clase, geometría, atributos y procedencia.
Para crear o editar etiquetas, utilice un trabajo de anotación abierto. `AnnotationService` comprueba que el lote,
El progreso del trabajo y del activo permite la escritura y luego valida cada etiqueta con respecto a las etiquetas fijadas del lote.
[esquema](schemas.md).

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

## Las violaciones de esquema son un rechazo total, en el momento de la escritura, en el kernel

Ni una advertencia, ni la buena fe de una superficie, ni un informe nocturno. Cada escritura es validada.
antes de que se almacene algo, y toda la llamada se revierte ante el primer rechazo.

| Rechazo | Cuando |
| --- | --- |
| `LabelClassNotInSchema` | La clase no está en la versión fijada. Coincide con el nombre **exacto**. |
| `DisallowedGeometry` | La geometría no es una que la clase acepte. |
| `MissingRequiredAttribute` | Un atributo VSPACEHOLDER3END no tiene valor. Un `default` *no* está completado. |
| `UnknownAttribute` | La anotación lleva un atributo que la clase no declara. |
| `InvalidAttributeValue` | Tipo incorrecto para el tipo o fuera de las opciones de `select`. |
| `DuplicateClassificationTag` | Una segunda etiqueta de activo completo de una clase que el activo ya posee (ver más abajo). |
| `KeypointCountMismatch` | Una etiqueta de puntos clave cuyos puntos no son las especificaciones de la clase en recuento y orden (`KEYPOINT_COUNT_MISMATCH`). |
| `AnnotationGeometryOutOfBounds` | Una forma que no se superpone en absoluto con el marco de su recurso o una máscara que no tiene el tamaño del recurso (`ANNOTATION_GEOMETRY_OUT_OF_BOUNDS`). Una forma que se extiende a ambos lados del borde se almacena tal como se dibujó; el recorte es trabajo del exportador. Una etiqueta no tiene ningún marco del cual caer. |

Todos comparten `InvalidAnnotation`, por lo que una superficie de entrega responde 422 sin enumerar
ellos. Atrapar la base es seguro aquí, pero atrapar `DestructiveSchemaChange` no lo es: no
flag anula cualquiera de estos, por lo que no hay nada que volver a intentar en un bucle. El remedio es arreglar
la anotación, o escribir una versión de esquema que la describa.

La regla de geometría es **por clase**, no por versión: `LabelClass` declara un conjunto de
`geometries` y esta es la membresía en *ese* conjunto. `SchemaService.allowed_geometries` es el
unión entre las clases de una versión: la respuesta correcta a "¿qué puede atraer este proyecto?" y el
herramienta incorrecta aquí, donde dejaría pasar un polígono bajo una clase de solo cuadros.

Una clase que acepta más de una forma es ordinaria, no un caso de esquina: el mismo signo vale
boxeo a distancia y que vale la pena describir de cerca, y es una clase en cualquier caso. que forma
una determinada etiqueta es asunto propio de la anotación. Consulte [schemas.md](schemas.md).

## La versión es del lote, no del proyecto.

```python
schemas.create_version(project.id, [...])  # the project is now on version 2
annotations.add(job.id, [...])  # still judged by version 1
```

El trabajo se juzga según `Batch.schema_version`, se fija en el momento de la aprobación y se mueve solo mediante una orden explícita.
`repin` ([batches.md](batches.md)). Ese es el
El punto central de la fijación: un esquema que evolucionó a mitad del lote cambiaría las reglas en funcionamiento.
ya en vuelo. Consulte [batches.md](batches.md).

El servicio **sella** esa versión en lo que almacena, de la misma manera que permite que `id` se genere a sí mismo:
lo que sea que la persona que llama puso en `schema_version` se reemplaza, porque el pin es un hecho sobre el
lote en lugar de una opinión del escritor. `update` hace lo mismo con `asset_id`: el contenido almacenado
uno gana, porque mover una etiqueta de un activo a otro es eliminar y agregar, no editar.

`Annotation.schema_version` sigue siendo un campo obligatorio con `ge=1`, por lo que quien llama debe escribir
*algún* número allí y también podría ser `1`. El modelo no puede establecerlo por defecto: un `Annotation`
no sabe en qué lote está a punto de escribirse, que es la misma razón por la que el modelo
Tampoco puede validar la clase, la geometría ni los atributos.

## Cada llamada es de todo o nada

`add`, `update`, `delete`, `enter_unreviewed` y `add_imported` toman cada uno una secuencia y se ejecutan en una
transacción.
Una carga útil con una caja defectuosa no almacena nada en absoluto: un activo medio etiquetado no es un estado que llama
puede alcanzar.

`add` sobre una secuencia vacía no es operativo, lo mismo en el SDK, REST (`[]`, un 201 con `total: 0`),
la CLI (archivo `[]`) y MCP: el trabajo aún debe existir y su lote debe ser `in_annotation`, por lo que
Se rechaza un trabajo desconocido o un lote cerrado como para cualquier escritura, pero no se almacena nada, no se genera ningún evento.
publicado y ningún trabajo, lote o activo cambia de estado: el inicio automático de MCP tampoco se ejecuta.
`update` y `delete` aún rechazan una lista vacía en CLI y MCP.

Por eso también cada uno publica exactamente un [`AnnotationsWritten`](events.md) después de la confirmación,
nombrar su operación: una por llamada, no una por casilla, porque la llamada es lo que
sucedió. `enter_unreviewed` nombra su operación `add`, igual que el propio `add`; ambos son nuevos
filas aterrizando, y el evento no transmite qué progreso dejó la escritura.
`add_imported` no publica ninguno: escribe en un borrador, que no tiene ningún trabajo que nombrar, y el
[`BatchApproved`](events.md) que sigue a la importación es el evento que dice que el trabajo existe.

## Los atributos se codifican por nombre exacto

```python
attributes = {"occluded": False, "weather": "wet"}
```

Las claves son exactamente `Attribute.name`, razón por la cual ese campo se almacena eliminado: un final
el espacio sería un segundo atributo que nadie puede ver. El mismo nombre exacto que coincide con el cambio.
usos del clasificador, por la misma razón (consulte [schemas.md](schemas.md)).

Si un valor es aceptable es `Attribute.rejects`, el único método que lo responde, y el
mismo que se compara con el propio `default` de un atributo. Un valor y un valor predeterminado nunca pueden ser
sujetos a estándares diferentes.

## Las etiquetas de activos completos no llevan coordenadas y hay como máximo una por clase

Una clase ``classification_tag`` produce una anotación cuya geometría tiene **cero
campos**. Dice algo sobre el activo, no sobre un lugar en él: "este marco es
por la noche", por lo que no tiene nada que mover, nada que cambiar de tamaño ni vértices.

Es también por eso que **un activo lleva como máximo una etiqueta de una clase determinada**. dos cajas
bajo una clase hay dos hechos, porque cada uno lleva sus propias coordenadas; dos etiquetas de
una clase son la *misma declaración hecha dos veces*. Desde el n.° 121, el kernel lo aplica:

- un **índice único parcial** en `(asset_id, label_class)`, restringido a la etiqueta
  geometría, por lo que la segunda no se puede almacenar;
- `AnnotationService.add` y `.update` se niegan primero, con
  `DuplicateClassificationTag`: el sexto rechazo de `InvalidAnnotation` en la tabla
  arriba: para que la persona que llama cumpla con una oración y un `index` en lugar de una restricción sin formato
  fracaso;
- la verificación se ejecuta **dentro de una llamada** así como contra la tienda, porque `add` es
  todo o nada y el índice de lo contrario se negaría en el momento de la confirmación, donde el
  La posición culpable no se puede reconstruir.

Pertenece a la familia `InvalidAnnotation` aunque es el único de ellos.
eso lee la tienda, porque el *remedio* es de la familia: arreglar la anotación. allí
No hay ningún indicador que lo anule ni ningún estado que cambiar primero: la etiqueta ya está allí.
El estado es **422 y no 409** por el mismo motivo: 409 significa "cambiar el estado
y volver a enviar", y eliminar la etiqueta existente para agregar una idéntica no es una solución
cualquiera quiere.

`AnnotationService.update` aún puede *mover* una etiqueta a otra clase y una opción no operativa
la actualización de una etiqueta no es un duplicado: la fila que se reemplaza abandona la comparación
antes de que se juzgue su reemplazo.

**Una migración colapsó los espacios de trabajo duplicados que ya existían**, porque estaban
legal antes de que existiera el índice y negarse a abrir habría dejado al propietario con una
remedio que no pueden aplicar: este producto no incluye consola SQL. Sobrevive sólo como
historia: toda la cadena previa al lanzamiento se colapsó en la línea de base, por lo que
`uq_annotation_asset_classification` se declara en `_tables.py` y una base de datos nueva
se crea con él. Vale la pena dejar constancia de la norma que aplicó: el superviviente era
el `id` lexicográficamente más pequeño, un desempate arbitrario por construcción: las filas
son una declaración, elegida por ser determinista, por lo que dos máquinas migran la misma
Copia de un espacio de trabajo acordado. Podría descartar un mapa `attributes` diferente en el país perdedor.
fila, que estaba declarada en lugar de ocultada. Ver
[persistencia.md](persistence.md#migrations-and-format_version).

La regla propia del anotador (`core/interaction/tags.ts`) no ha cambiado y ahora es una
espejo en lugar de una compensación: `tagCommand` en una clase ya etiquetada devuelve un
comando que no cambia nada, por lo que nunca se *solicita* una segunda etiqueta, y `untagCommand`
todavía elimina todas las etiquetas de la clase.

**Revisar las etiquetas de un modelo no escribe nada nuevo.** El editor enumera cada etiqueta con su procedencia y,
para la etiqueta de un modelo, su `confidence`: una puntuación de similitud bruta del clasificador, no una puntuación calibrada.
probabilidad. *Rechazar* elimina esa anotación de modelo por su id, que se puede deshacer; la etiqueta de una persona nunca es
tocado, cualquiera que sea su clase. *Aceptar* es una marca que mantiene la sesión del editor: no se almacena,
no cambia la procedencia (una actualización lo rechaza, arriba) y no avanza; el propio activo
*Confirmar etiquetas* (`pre_labeled → annotated`) es lo que registra la reseña. Una revisión puede contener la
marco a una etiqueta (*etiqueta única*); Esa es la elección del editor durante la revisión, no una regla.
del kernel, que permite una etiqueta por clase y cualquier número de clases. Comienza la etiqueta múltiple en
cada trabajo, porque el `label_policy` de la ejecución no se almacena. En etiqueta única, activar una etiqueta:
por chip o por dígito: se retiene mientras permanece la etiqueta aceptada o de otra persona, *Confirmar etiquetas*
se rechaza mientras haya más de una etiqueta en el marco y no se elimina nada para la persona. Consulte [el anotador ](ui/annotator.md#reviewing-model-labels).

## Una polilínea puede decir cuáles de sus vértices son visibles

`PolylineGeometry.visibility` son datos opcionales por vértice: un `VertexVisibility` por punto, en
orden de puntos. Los tres estados son visibilidad de puntos clave de COCO, con los números enteros de COCO en el cable:

| Valor | Estado | Medios |
| --- | --- | --- |
| `0` | `unlabeled` | nadie juzgó este vértice |
| `1` | `occluded` | juzgado y escondido |
| `2` | `visible` | juzgado y visto |

**Solo esos números enteros.** Se acepta un estado solo como el entero JSON `0`, `1` o `2`: `true`,
`"2"` y `2.0` se rechazan en lugar de ser coaccionados; de lo contrario, un booleano se leería como `1`, almacenando
`occluded` para un cliente que significaba "visible". Se rechaza un `null` explícito para toda la lista
también; desconocida es la clave ausente. La misma regla se aplica a REST (422 `VALIDATION_ERROR`), a través de MCP y
en el propio modelo del núcleo.

**Ausente es su propia respuesta.** Una polilínea sin `visibility` significa que nadie dijo - no "cada vértice
visible" - y la clave se **omite** de cada respuesta, fila almacenada y manifiesto de lanzamiento en lugar
que escrito como `null`. Eso es lo que mantiene una polilínea sin que tenga un byte idéntico al almacenado
antes de que existiera el campo, por lo que no se movió ningún hash manifiesto (ver
[lanza ](releases.md#the-manifests-own-format-version)).

**La longitud debe coincidir con `points`.** Una lista que nombra más o menos estados que puntos hay
rechazado cuando se construye la geometría - un 422 `VALIDATION_ERROR` sobre REST, un error de entrada sobre MCP -
y nunca acolchado ni truncado para adaptarse. Una actualización reemplaza toda la geometría, por lo que es de la persona que llama.
para enviar ambas listas juntas: una actualización que mueve un punto mantiene cualquier `visibility` que envíe, una
se rechaza la actualización que agrega un punto sin extender `visibility` y una actualización que omite
`visibility` lo borra. **Para conservarlo, reenvíelo** - copiado de la anotación almacenada y ajustado
con los puntos. Nada en la respuesta de una actualización advierte que se eliminó, por lo que el MCP
La descripción de `update_annotations` y el recurso `visionset://annotation-geometry` lo dicen.
frente, como lo hace el esquema REST `PolylineBody`.

El preprocesamiento lo mantiene alineado: un cambio de tamaño o un giro mueve los puntos y lleva la lista
sin cambios, ya que ninguno reordena los vértices. Un turno nunca se encuentra con uno: `rot90` y `rotate`
Rechace las polilíneas por completo (consulte [preprocesamiento](preprocessing.md)). De los formatos de exportación únicamente
`openlane-2d` tiene una ranura por vértice y su importador la vuelve a leer; ver
[lanza ](releases.md#the-lane-formats).

## Una caja rotada es un centro, un tamaño y un ángulo.

`obb` (#1160) es un rectángulo girado en el plano de la imagen, en los **píxeles** del recurso (x derecha, y
abajo): su propia variante, no un `bbox` con un ángulo, por lo que ningún código que lea un cuadro alineado con el eje puede
alcanzarlo. Lleva cinco campos:

| Campo | Significado |
| --- | --- |
| `cx`, `cy` | el centro del rectángulo |
| `width`, `height` | las longitudes de sus lados, cada una finita y estrictamente superior a cero |
| `angle` | radianes: el lado ancho corre a lo largo de `(cos angle, sin angle)` y el lado alto a lo largo de `(-sin angle, cos angle)`. Con y hacia abajo, un ángulo positivo gira en el sentido de las agujas del reloj en la pantalla |

Las cuatro esquinas, en orden, son `c - w/2·u - h/2·v`, `c + w/2·u - h/2·v`, `c + w/2·u + h/2·v`.
y `c - w/2·u + h/2·v`, con `u` y `v` en las dos direcciones anteriores; en `angle` 0 es decir
arriba a la izquierda, arriba a la derecha, abajo a la derecha, abajo a la izquierda, un orden de timbre de `bbox`.

**Un rectángulo, una ortografía.** Agregar `pi` al ángulo o intercambiar los lados y agregar
`pi/2`, dibuja los mismos píxeles, por lo que cada cuadro se almacena canónico y una lectura puede deletrear un cuadro
diferente de la escritura que lo hizo:

1. cuando `width < height` los lados se intercambian y `angle` gana `pi/2`, por lo que `width >= height` siempre;
2. `angle` se reduce el módulo `pi` a `[-pi/2, pi/2)`; el propio `pi/2` se almacena como `-pi/2`;
3. un cuadrado (`width == height` exactamente) lo reduce aún más, módulo `pi/2`, a `[-pi/4, pi/4)`;
4. `-0.0` se almacena como `0.0`.

La reducción es IEEE `remainder`, que es exacta, por lo que una caja canónica es un punto fijo y
serializa en los mismos bytes sin importar la frecuencia con la que se lee y escribe. Dos grafías de una casilla
aceptar el último bit cuando sus ángulos difieren en una cantidad exactamente representable; de lo contrario el
El redondeo flotante del ángulo enviado puede dejarlos separados por un ulp. Una caja con un lado cero o negativo,
un campo NaN o infinito, o esquinas que desbordan un flotador se rechazan con la redacción del núcleo:
un 422 sobre REST, un error de entrada sobre MCP.

**Convirtiéndolo.** Las cuatro esquinas son exactamente el rectángulo, por lo que `obb_polygon` convierte una en un
`polygon` de cuatro vértices sin perder nada, y `obb_from_corners` lee cuatro esquinas ordenadas hacia atrás
en una caja - en cualquier sentido, desde cualquier principio - rechazando todo lo que no sea un rectángulo
dentro de `OBB_CORNER_TOLERANCE` (un `1e-6` relativo): el número incorrecto de puntos, un no finito
coordenada, un área cero, un paralelogramo o un trapezoide. `obb_enclosing_box`, el eje alineado
cuadro alrededor de las esquinas, tiene **pérdida** siempre que el ángulo no sea un múltiplo de `pi/2`, y solo un
el exportador que declara `obb` en `degraded_geometries` lo escribe; ver
[lanza ](releases.md#dropped-is-not-degraded-and-one-word-for-both-was-a-lie). `yolo-obb` y
`dota` escribe un cuadro rotado en sus cuatro esquinas y lee uno nuevamente a través de `obb_from_corners`; ver
[los formatos de cuadro rotado](releases.md#the-rotated-box-formats). `cvat-images` y `cvat-video` escriben
uno como CVAT `<box>` y su `rotation` y leerlo de la misma manera; ver
[los formatos CVAT XML](releases.md#the-cvat-xml-formats). Nada proyecta una caja rotada sobre una
uno alineado con el eje en silencio.

**Contra el marco**, un cuadro girado se juzga por el rectángulo en sí, no por el cuadro que lo rodea:
puede colgar más allá de los bordes, pero se rechaza uno cuyo rectángulo no coincida con el marco en absoluto.
como cualquier otra etiqueta, totalmente fuera de su activo, incluso cuando la caja que la encierra llega hasta dentro.

## Una máscara son píxeles codificados en toda la longitud del recurso

`mask` (#1162) es un ráster binario sobre la cuadrícula de píxeles completa del activo, almacenado en línea como
[COCO](https://cocodataset.org/#format-data) codificación de longitud de ejecución comprimida. lleva tres
campos:

```json
{ "type": "mask", "size": [height, width], "counts": "<string>" }
```

| Campo | Significado |
| --- | --- |
| `size` | `[height, width]` en píxeles, orden de COCO. Debe ser igual al tamaño de píxel del recurso; cualquier otro tamaño se rechaza con `ANNOTATION_GEOMETRY_OUT_OF_BOUNDS` (422) |
| `counts` | la cadena RLE comprimida |

**Límites.** Cada lado es de 1 a 32768, el área tiene como máximo 100.000.000 de píxeles y `counts` está en
la mayoría de 1.048.576 caracteres. Se rechaza una máscara fuera de ellos, o mal formada - un 422
`VALIDATION_ERROR` sobre REST, un error de entrada sobre MCP.

**El diseño.** Los píxeles se leen en la columna principal: hacia abajo en la primera columna, luego hacia abajo en la siguiente, por lo que el píxel
`(x, y)` está en el índice `x * height + y`. La cadena codifica ejecuciones alternas, la primera contando
fondo, luego primer plano (`1`), luego fondo nuevamente; la primera ejecución es `0` cuando la máscara
comienza con el primer plano. Las ejecuciones deben sumar exactamente `height * width`. Una máscara para todo el fondo es
válido.

**La decodificación está limitada por el tamaño declarado, no por la cadena.** La longitud de la cadena y cada
El ancho del valor se verifica primero y se rechaza un total acumulado posterior a `height * width` en el momento
lo pasa, por lo que una cadena corta que reclama un área enorme no asigna nada proporcional a esa área.

**Una máscara, una ortografía.** Una máscara se vuelve a codificar cuando se construye, por lo que siempre hay máscaras iguales
tienen igual `counts`, y una lectura puede escribir `counts` de manera diferente a la escritura que la realizó.
Las listas de ejecución sin comprimir nunca se aceptan en la conexión; sólo un adaptador de importación puede leer uno, a través de
el `canonical_runs` del kernel.

**Los agujeros y las regiones separadas son solo píxeles** y sobreviven exactamente. Las tiendas de geometría solo se ejecutan,
nunca bytes de imagen.

**Una máscara es una instancia de una clase.** Un mapa de ID de clase semántico se convierte en una anotación `mask` por
clase presente, y un índice que no es una clase (fondo, ignorar, vacío) no produce ninguno.
`split_class_map` hace la división y `compose_class_map` lo contrario; redactar informes de los píxeles
reclamado por más de una clase y mantiene la identificación de clase más baja en ellos.

**Convirtiéndolo.** `rasterize_polygon` y `rasterize_rings` iluminan los píxeles cuyos centros caen
dentro de la forma (par-impar), por lo que se pierden detalles de subpíxeles y un polígono completamente fuera del marco da
una máscara vacía. `trace_mask` va en sentido contrario a lo largo de los bordes de los píxeles, en las esquinas de números enteros: regresa
el anillo exterior de cada región de 4 conexiones y sus orificios, y rasterizar el resultado devuelve la máscara
exactamente. Un `polygon` no tiene agujeros, por lo que si se conservan solo los anillos exteriores, se perderán.

Las máscaras COCO RLE son importadas y exportadas por `coco`, mapas PNG de índice de clase por `segmentation-png`
y mapas de segmentos panópticos COCO por `coco-panoptic` (ver [import](import.md#formats),
[lanza ](releases.md#the-segmentation-png-format) y
[lanza ](releases.md#the-coco-panoptic-format)); el
El anotador los pinta, los borra y los revisa con su pincel (ver
[la herramienta strip](ui/annotator.md#the-tool-strip)), y nunca convierte uno en un polígono. Consulte [lanzamientos](releases.md#the-manifests-own-format-version) para conocer
manifest y [pre-processing](preprocessing.md) para saber cómo se trata un paso.

## Los puntos clave son una lista ordenada de posiciones nombradas

`keypoints` (#1158) es un conjunto de al menos un punto `[x, y]` en **píxeles de activo**, nunca normalizado,
y la **posición en la lista es la identidad de cada punto clave**:

```json
{ "type": "keypoints", "points": [[412.0, 96.5], [430.0, 140.0], [398.5, 141.0]], "visibility": [2, 2, 1] }
```

| Campo | Significado |
| --- | --- |
| `points` | al menos un `[x, y]`, cada coordenada finita |
| `visibility` | opcional, un estado por punto, en orden de puntos; ausente cuando se desconoce, nunca `null` |

**Orden es significado.** El punto `i` es el mismo punto de referencia en todas las anotaciones de la clase, por lo que nada
Siempre ordena, deduplica, rellena o trunca la lista, y dos puntos clave pueden compartir un píxel. cual
El punto de referencia de cada posición proviene de la especificación del punto clave de la clase, cuando declara una; ver
[esquemas](schemas.md#a-keypoints-class-may-name-its-points-and-join-them).

**Los puntos clave se crean en el navegador.** Con una clase que declara un esqueleto con nombre, el
La herramienta de puntos clave coloca a una persona junta por junta en el orden del esquema, cada pulsación toma la siguiente
articulación sin etiquetar; Luego se puede arrastrar una articulación, empujarla, omitirla, marcarla como ocluida o no etiquetarla, y
se deshace y la persona se elimina en su totalidad. Una clase sin puntos clave con nombre se rechaza con el
motivo, y una pose almacenada cuyo recuento de puntos no es el de la especificación se muestra bloqueada y se mantiene como almacenada.
Las poses de un modelo o de una importación se revisan en el panel: corrige las uniones que conservas, descarta las
descansar. Consulte [el anotador ](ui/annotator.md#the-tool-strip).

**Visibilidad** es el campo de la polilínea bajo el mismo validador: un `VertexVisibility` por punto,
`0` sin etiquetar, `1` ocluido, `2` visible, solo como enteros JSON estrictos (consulte
[arriba de ](#a-polyline-may-say-which-of-its-vertices-are-visible)). Un punto clave que nadie colocó mantiene su lugar
y lo dice con VSPACEHOLDER4END; nunca queda fuera de la lista.

**Recuento.** Sin una especificación, se acepta cualquier recuento de al menos uno. Con uno, la anotación debe llevar
exactamente tantos puntos como nombres tiene la especificación, en ese orden, o se rechaza con
`KEYPOINT_COUNT_MISMATCH` (422).

**Contra el marco**, una etiqueta de puntos clave debe tener al menos un punto dentro del marco del recurso, bordes
incluido, cuando se conozca el tamaño del bien; de lo contrario se rechaza con
`ANNOTATION_GEOMETRY_OUT_OF_BOUNDS` (422). Cualquier punto cuenta, sea cual sea su visibilidad: una etiqueta
cuyo único punto dentro del marco no está etiquetado (`0`) pasa. Otros puntos pueden quedar fuera, como
mayo de polilínea. es
una forma 2D: un escaneo de nube de puntos la rechaza como cualquier otra forma de píxel.

`coco` escribe puntos clave como filas de puntos clave y `ultralytics` como un conjunto de datos de pose; cualquier otra exportación
informa que cada uno de ellos se eliminó (consulte [lanzamientos](releases.md#the-manifests-own-format-version)). `hflip` refleja solo las coordenadas y
no intercambia puntos clave con nombres izquierdo y derecho, porque ningún metadato dice qué pares reflejan cada uno
otro; consulte [preprocesamiento](preprocessing.md).

## Se lee una polilínea 3D frente a una calibración

`polyline_3d` es un camino abierto de al menos dos puntos `[x, y, z]`, en orden, en **metros en el
marco del sensor de la cámara** (OpenCV: x derecha, y abajo, z adelante): nunca píxeles. es propio
variante, no un `polyline` con una coordenada z, por lo que ningún código que lea puntos 2D puede alcanzarlo, y
mantiene las reglas de la polilínea exactamente: una ruta cuyos puntos son todos un punto se rechaza, y
`visibility` es el mismo campo opcional por vértice bajo el mismo validador. Sin marco de imagen
se aplica la verificación de límites; un punto fuera del encuadre, o detrás de la cámara, es una etiqueta legal. Ver
[Las etiquetas tridimensionales son etiquetas de imágenes calibradas](architecture/decisions/three-dimensional-labels-are-calibrated-image-labels.md).

**Cada escritura necesita una calibración que se ajuste.** La calibración efectiva del activo: su propia
anular, de lo contrario su fuente (ver [fuentes](sources.md#camera-calibration)) - debe existir, o el
La escritura es `CALIBRATION_MISSING` (409) y debe haberse medido en el tamaño del activo, o es
`CALIBRATION_RESOLUTION_MISMATCH` (422). El cheque se encuentra en el único embudo al que se envía cada escritura.
a través, por lo que `add`, `update`, la puerta de importación y la puerta de preetiquetado lo sostienen, en cada
superficie. Una importación rechaza una etiqueta 3D en una imagen antes de escribir algo: crea su
recursos y un nuevo recurso de imagen aún no tiene calibración. Un escaneo no necesita nada, por lo que `kitti` y
Los importadores de `nuscenes` escriben etiquetas `cuboid_3d` en los escaneos que importan (consulte [import.md](import.md)).

En una imagen no existe ninguna herramienta de dibujo para ella. El navegador analiza uno, lo mantiene fuera de escena y lo deja
A partir de lo que se compara un guardado, por lo que se carga un trabajo que contiene una etiqueta 3D y se guardan todas las demás etiquetas.
alrededor intacto. La página de anotaciones la dibuja en modo de solo lectura, proyectada a través del contenido del recurso.
calibración efectiva; consulte [ui](ui.md#3d-labels-are-drawn-not-edited). En un escaneo se dibuja
y editado; consulte [a continuación ](#on-a-point-cloud-scan-3d-labels-are-read-in-the-sources-frame) y
[el editor de escaneo ](ui/annotator.md#editing-cuboids-and-polylines-on-a-scan). Sólo `kitti` exporta una etiqueta 3D, una
`cuboid_3d` en un escaneo; consulte [lanzamientos](releases.md#a-3d-label-travels-with-its-calibration).

## Un cuboide 3D es un centro, un tamaño y una orientación.

`cuboid_3d` es una caja en el mismo marco del sensor, en metros, sujeta a todas las reglas anteriores: su propia
variante, sin verificación de límites de marco de imagen y una escritura, importación, publicación o vista previa que necesita una
calibración que se ajuste (`CALIBRATION_MISSING`, `CALIBRATION_RESOLUTION_MISMATCH`). lleva
tres campos y nada más:

| Campo | Significado |
| --- | --- |
| `center` | `[x, y, z]`, el centro geométrico de la caja (no el de la cara inferior) |
| `size` | `[length, width, height]`, cada uno finito y estrictamente por encima de cero. `length` corre a lo largo del encabezado, `width` a través de él, `height` a lo largo del eje y del sensor |
| `yaw` | radianes, un giro hacia la derecha alrededor del eje +y (abajo) del sensor. En `0` el encabezado es sensor +x; en general es `(cos yaw, 0, -sin yaw)` y el eje de ancho `(sin yaw, 0, cos yaw)` - Convención `rotation_y` de KITTI |

**`yaw` tiene un rango verificado, no está normalizado.** Debe estar en `[-pi, pi]`, ambos extremos incluidos (son
son el mismo turno); un valor externo se rechaza en lugar de ajustarse, por lo que lo que se almacena es el
número que se envió, como flotante, y un viaje de ida y vuelta nunca lo cambia. Cada campo rechaza NaN y el infinito.

El balanceo y el cabeceo no están modelados: la caja está en posición vertical en el marco de la cámara. Una rotación completa
sería una extensión de esta forma, no una alternativa a ella. No hay `visibility`: hay un cuadro
no es una ruta ordenada y la clave se rechaza. Al igual que `polyline_3d`, no tiene herramienta de dibujo en un
imagen; la página de anotaciones dibuja sus doce bordes como de solo lectura, bajo las mismas reglas (ver
[ui](ui.md#3d-labels-are-drawn-not-edited)). En un escaneo se dibuja y edita; ver
[debajo de ](#on-a-point-cloud-scan-3d-labels-are-read-in-the-sources-frame) y
[el editor de escaneo ](ui/annotator.md#editing-cuboids-and-polylines-on-a-scan).

## En un escaneo de nube de puntos, las etiquetas 3D se leen en el marco de la fuente

Un `polyline_3d` o `cuboid_3d` en un recurso `point_cloud` está en el **marco propio del escaneo**, el que
su fuente declara (ver [fuentes](sources.md#point-cloud-directories-and-their-frame)), en ese
unidades de escaneo y no necesita calibración: el embudo de escritura verifica el marco declarado,
y un escaneo sin ninguno es `CALIBRATION_MISSING` (409). Para un cuboide, `length` corre a lo largo del
rumbo, `width` a través de él y `height` a lo largo del eje **arriba** del marco; en `yaw` 0 el título es
eje delantero del marco, y `yaw` lo gira hacia la derecha hacia arriba, en sentido antihorario visto desde
arriba. En `lidar_flu` esa es la convención lidar de KITTI, encabezado `(cos yaw, sin yaw, 0)`; en `lidar_rfu`
es `(-sin yaw, cos yaw, 0)`.

Un escaneo no tiene píxeles, por lo que `bbox`, `obb`, `polygon`, `polyline` o `mask` en uno se rechaza con
`INVALID_ANNOTATION` (422); Se acepta un `classification_tag`.

## Un número es finito, en cualquier superficie.

Una coordenada, un ángulo, un tamaño, un punto de clic y un atributo con valor numérico rechazan `NaN`,
`Infinity` y `-Infinity` cuando se genera el valor, en cada geometría. JSON no puede transportarlos, por lo que
almacenar uno se volvería a leer como `null`. La negativa es propia del kernel, por lo que el SDK, REST, MCP y
los importadores responden de la misma manera: un 422 `VALIDATION_ERROR` sobre REST (lo mismo para los puntos de
`/inference/suggest`) y un error de entrada sobre MCP, sin nada escrito. No hay nada fijado ni
reemplazado. Una importación cuyos números finitos se desbordan hasta el infinito una vez escalados rechaza su fuente con
`IMPORT_SOURCE_UNREADABLE`, y un espacio de trabajo que almacenó dicho valor antes de que esta regla lo elimine cuando
se abre; consulte [persistence.md](persistence.md#migrations-and-format_version).

## La procedencia es la regla del propio modelo, no del servicio.

No hay `InvalidProvenance`. `provenance="model"` requiere `model_ref` y `confidence`
Dentro de `[0, 1]`, hay validadores en el propio `Annotation`. Una anotación que se rompa tampoco puede
construirse, por lo que nunca llega a un servicio que debe informarse. esa es la division
[schemas.md](schemas.md) ya dibuja: la validez por valor es de Pydantic, validez que necesita
otro objeto es el del servicio.

**Una edición mantiene quién hizo la etiqueta.** `update` toma un `AnnotationReplacement`, no un
`Annotation`: un reemplazo cuyo `provenance`, `model_ref` o `confidence` difiere del almacenado
uno es rechazado con `InvalidAnnotation` (422 `INVALID_ANNOTATION`, `detail.index` nombrándolo), y un
el reemplazo que deja fuera `model_ref` o `confidence` mantiene el almacenado, por lo que la etiqueta de un modelo
se puede editar sin reenviar su `model_ref`. `update` sella los tres del almacenado
anotación, la forma en que mantiene el `asset_id` almacenado: una caja que una persona movió sigue siendo la caja de un modelo, y la caja de una persona no se puede volver a sellar como de modelo (#952). Una edición cambia lo que
La etiqueta dice, nunca quién lo hizo, que es lo que permite que un lote posterior lea un activo cuyas etiquetas están
todos fabricados en modelo como `pre_labeled`.

La compensación es deliberada: una caja modelo que una persona corrige permanece `model`, por lo que cuando un lote posterior
se corta sobre ese activo, abre `pre_labeled` nuevamente. Todavía hay una tirada de preetiqueta de reemplazo en ese lote.
deja la corrección sola mientras el marco se confirma en otro lote: una persona lo movió a
`annotated`, `review_pending` o `accepted` allí, o ese lote completado con su liquidación así, y
el marco está fuera del conjunto de datos sólo entonces; una corrección que ya nadie respalda (su lote
se saltó el marco) se puede reemplazar. Consulte [pre-labeling](batches.md#pre-labeling) para conocer la regla.

Una anotación aceptada desde la herramienta de sugerencias del editor se escribe de esta manera y no de otra: una
`add` ordinario que lleva `provenance="model"`, `model_ref` la sugerencia nombrada, su
`confidence` y `suggested_by` nombrando la conexión que respondió y el tipo de mensaje que era
preguntó con. No existe una ruta separada para ello, ni una validación relajada, ni un vínculo de regreso al
conexión: la identidad del modelo se **copia** en el momento de la escritura, por lo que se elimina la conexión más tarde
deja el registro intacto. El gesto está en [ui.md](ui.md); lo que propone está en
[inferencia.md](inference.md).

**Una etiqueta creada por un modelo también puede decir cómo se hizo.** `inference` en una anotación es un registro
de la identificación del modelo de la conexión y la revisión exacta, el `task` cuya oferta produjo la etiqueta
forma, el tipo `prompt` con el que se solicitó y el controlador que lo ejecutó (`runtime`: `sam`,
`grounding-dino`, `http`, ...). Una tirada previa a la etiqueta y una propuesta aceptada la escriben, en el mismo
transacción como etiqueta, y también lo hace `add` para una etiqueta que nombra la conexión que sugirió
eso.

**Un cliente nombra la conexión, nunca el modelo.** `suggested_by` en una nueva etiqueta: el mismo campo
sobre REST, CLI y MCP: lleva un tipo `connection_id`, un tipo `prompt` y un `task` opcional.
Dentro de la transacción de escritura, el servicio lee la conexión almacenada y registra *su* identificación del modelo,
revisión y conductor; un cliente no puede proporcionar ninguno de los tres y ninguna entrada lleva un `inference`
campo. Se verifica si el reclamo es el origen de una propuesta aceptada, versus cuál es la conexión.
ahora: la etiqueta debe ser `provenance="model"`, su `model_ref` debe ser el de la conexión
`model_id@model_revision` (una conexión redirigida ya que la sugerencia es rechazada, no se registra
como modelo que nunca vio la imagen), la conexión debe solicitarse con ese tipo de aviso, y un
La tarea nombrada debe ser una que responda en la forma de la etiqueta. Cualquier señorita rechaza toda la llamada con
`INVALID_ANNOTATION` y `index` del elemento. Sin una tarea con nombre, el registro toma una tarea
cuyas ofertas bajo ese mensaje producen la forma, o ninguna, la regla previa a la etiqueta. La admisión no es
consultado: un veredicto decide lo que se ofrece, no lo que puedan decir las etiquetas de una conexión existente.
Una etiqueta escrita sin `suggested_by` ni `suggested_in_browser` dice `inference: null`.

**Un modelo ejecutado en el navegador es un reclamo del cliente.** No existe conexión con el nombre, por lo que se puede crear un nuevo
La etiqueta `provenance="model"` lleva `suggested_in_browser` en su lugar, a través de REST, la CLI y MCP: a
tipo `prompt` y `task` o `null`. El servidor **no puede verificar** nada de esto. Se graba
`model_ref` se dividió en su último `@` como la identificación del modelo y la revisión (`model_ref` en sí no ha cambiado),
la tarea y el mensaje como enviado, `runtime: "browser"` y no `components`. Un `model_ref` sin ambos
piezas, una etiqueta que no es de un modelo, o ambas afirmaciones en una etiqueta rechazan toda la llamada con
`INVALID_ANNOTATION` y `index` del elemento. `browser` está reservado: ningún controlador de inferencia puede
toma esa identificación.

**La etiqueta de una tubería reclama cada etapa.** `suggested_by` también puede llevar `components`: a
etapas de la tubería compuesta en orden de ejecución, exactamente como `origin.components` de la propuesta aceptada
los nombró: cada uno es `connection_id` y `role` de la etapa, identificación del modelo, revisión, tarea, tipo de mensaje,
driver y `parameters` - con el último ejecutado por el propio `connection_id` del reclamo. Cada etapa es
La etapa marcada como etapa de una propuesta pendiente es: su conexión aún debe existir y aún ejecutarse.
modelo, revisión y controlador, o se rechaza toda la llamada con `INVALID_ANNOTATION` nombrando el
función de la etapa, por lo que una canalización nunca se registra con una etapa que no se ejecutó. El registro entonces
lleva esas etapas como su `components`. Los roles, el orden y la última etapa siguen el compuesto.
reglas de registro a continuación; un reclamo que los infringe se rechaza antes de que se lea algo. Así es como
el editor vuelve a escribir una etiqueta aceptada cuando una eliminación deshecha la devuelve
([ui/annotator.md](ui/annotator.md#reviewing-model-proposals)).
`null` en todo el registro o en un campo significa *no registrado*, nunca "ninguno": cada etiqueta anterior
que [migración 33](persistence.md#migrations-and-format_version) es uno, se ofrece una forma dos
Las tareas que ambas producen no tienen `task`, y una conexión que nunca registró su controlador no tiene
`runtime`. No se repone nada desde `model_ref`, porque una tarea o mensaje se infiere de un modelo
El nombre sería inventado. Lo que *dijo* el mensaje (las frases, los puntos) nunca se almacena. Sólo un
La anotación `provenance="model"` puede llevar un registro, y una edición mantiene el almacenado, ya que mantiene
`model_ref`. El registro se almacena una vez por valor distinto y se comparte con cada etiqueta que describe.
([persistencia](persistence.md#migrations-and-format_version)); no es parte de un
[manifiesto de lanzamiento](releases.md), por lo que no hay cambios de verificación o hash de la versión publicada.

**Una ejecución previa a la etiqueta y una aceptación de propuesta registran el piso en el que se aprobó la etiqueta.**
`minimum_confidence` es la puntuación mínima vigente para la clase de etiqueta cuando se preguntó al modelo:
el propio piso de la clase si la solicitud estableció uno, de lo contrario, el de todo el recorrido (el detector de una tubería). eso
es un recorte en la puntuación no calibrada del modelo, no una probabilidad, y borrarlo no acepta nada:
una etiqueta previa sigue siendo `pre_labeled` y una propuesta se almacenó solo porque fue aceptada. `null`
no se registra, como ocurre con todas las etiquetas anteriores, una etiqueta aceptada de un origen elaborado antes de los pisos
fueron grabados, y cada etiqueta que se escribió en una ejecución de seguimiento
([por clase](batches.md#confidence-floors-by-class)). Para una etiqueta aceptada de un
[sugerencia de ejemplo](#suggesting-objects-from-class-examples) es el `min_score` de la sugerencia, en
la misma escala de similitud que `confidence` de la etiqueta, nunca el piso del detector.

**Una etiqueta compuesta registra cada etapa.** Cuando una tubería hizo la etiqueta: una caja de detector
solicitando un segmentador, digamos: el registro lleva `components`: las etapas en el orden en que se ejecutaron,
cada uno con su `role` (`detector` o `segmenter`), identificación y revisión del modelo, tarea, tipo de mensaje,
controlador y `parameters`. La última etapa produjo el sello, por lo que debe coincidir con el propio disco.
`model_id` y `model_revision`; un registro compuesto nombra al menos dos etapas y cada rol una vez.
`parameters` solo contiene valores reproducibles (un umbral, un límite) bajo nombres que no son un
mensaje, una credencial o texto libre, y sus valores de cadena son tokens cortos. un vacío
`components` es un modelo único y es el que tienen todas las etiquetas anteriores. Ver
[una etiqueta compuesta registra cada etapa](architecture/decisions/a-composite-label-records-every-stage.md).

**Una segunda puerta escribe la misma procedencia desatendida.** `AnnotationService.enter_unreviewed` es
la única otra forma en que una anotación `provenance="model"` ingresa a un espacio de trabajo y las dos puertas difieren
en ambos extremos. `add` acepta un activo que es `unannotated`, `annotated` o `pre_labeled` y
de cualquier procedencia y consigue nuevas etiquetas en `annotated`, asumiendo el control de un activo de `pre_labeled` el
de la misma manera etiqueta a uno intacto; `enter_unreviewed` acepta solo un activo `unannotated` o,
se le solicita reemplazar, un `pre_labeled` uno cuyas etiquetas de modelo reemplaza en la misma transacción:
y solo `provenance="model"`, y coloca sus etiquetas en `pre_labeled`, porque nada ha juzgado
lo que escribió. El gesto detrás de esto es una acción a nivel de lote, no por activo; consulte
[batches.md](batches.md).

**Las etiquetas importadas entran por una puerta propia, antes de su aprobación.**
`AnnotationService.add_imported` es solo para el kernel y es la forma en que `ImportService` escribe un archivo externo.
etiquetas del conjunto de datos: solo `provenance="import"`, con `job_id=None`, en un lote que todavía es un
`draft`. Un borrador no tiene una versión fijada, por lo que estas etiquetas se comparan con ellas y se sellan con ellas.
La versión activa del proyecto, la que está aprobada, se fija. Se niega una vez pasado el lote.
`draft` (`BatchNotEditable`), un activo que el lote no contiene (`AssetNotInBatch`) y un activo
que está en el baúl o retenido por cualquier otro lote (`AssetNotWritable`), porque una etiqueta cuelga
su activo y, de lo contrario, aparecería en ese trabajo sin ser revisado. Aprobación y luego semillas, cada una etiquetada.
activo `annotated`, exactamente como genera un lote de corrección, y una persona revisa y promueve
ellos. Consulte [una importación es un lote etiquetado ](architecture/decisions/an-import-is-a-labeled-batch.md).

### Una propuesta aceptada dice de qué se derivó

`derivation` en una anotación (solo kernel; ninguna superficie REST, CLI o MCP la lee todavía) registra cómo un
se derivó la etiqueta aceptada de una propuesta. Está escrito en la misma transacción que la etiqueta, por
las cuatro aceptaciones y nada más; `add`, `enter_unreviewed` y una importación rechazan una etiqueta
que trae su propio `derivation` con `INVALID_ANNOTATION` y su `index`, y una edición ignora
uno:

| `kind` | Escrito por | `occurrence_id` | `seeds` | `algorithm` y `parameters` |
| --- | --- | --- | --- | --- |
| `model_proposal` | `ProposalService.accept` | `null` | ninguno | ninguno; para ver una sugerencia de ejemplo, `max_positive_cosine_less_negative_excess` y su `min_score` |
| `track_proposal` | `TrackService.accept_proposals` | aparición de la caja | ninguno | la regla de ejecución (`greedy_iou_v1`), sus parámetros de asociación, `mode` y `minimum_confidence` |
| `interpolation` | `InterpolationService.accept` | aparición de la etiqueta | ambos fotogramas clave | `linear_v1`, `timing` y `fraction` de la etiqueta |
| `propagation` | `PropagationService.accept` | aparición de la etiqueta | cada semilla de la carrera | `nearest_seed_v1`, `direction` y `rank` de la propuesta |

Cada registro también nombra el `proposal_id` desde el cual fue aceptado; para un cuadro de seguimiento, el propuesto
ID de la pista, que no es el propio de la caja, y su propio `revision`: el de la etiqueta.
[`annotation_revision`](#keyframes-a-judged-annotation-at-an-occurrence) tal como está almacenado. nombres de semillas
la anotación, la ocurrencia en la que fue leída y la revisión que tuvo en ese momento. La revisión del modelo y
tiempo de ejecución no se repiten: un registro `model_proposal`, `track_proposal` o `propagation` no puede existir sin el
registro `inference` de la etiqueta, que los contiene por valor. `parameters` sigue el patrón de un componente de canalización
reglas: valores reproducibles bajo nombres que no son un mensaje, una credencial o texto libre.

**El historial se lee, nunca se reescribe.** Una edición mantiene el registro almacenado, ya que mantiene `inference`, por lo que
una etiqueta movida después de la aceptación todavía dice de qué se derivó y `edited_since_derived`
le dice que cambió comparando su revisión actual con la registrada. Un fotograma clave editado o eliminado
después no toca las etiquetas que de él se deriven; `changed_seeds(record, current)` nombra el
semillas cuya anotación ha desaparecido o en otra revisión. Una conexión eliminada o redireccionada sale
Ambos discos tal como estaban. Una importación no lleva ningún registro y toda etiqueta anterior a
[migración 38](persistence.md#migrations-and-format_version), o no aceptada de una propuesta, ha
`derivation: None`; nada se repone. El registro no forma parte de un [manifiesto de publicación](releases.md).

## `delete` no tiene `confirm=`

La única excepción a la regla en [projects.md](projects.md) y [batches.md](batches.md).
Eliminar un cuadro es el ciclo de edición normal del anotador: dibujarlo, mirarlo, quitarlo nuevamente.
no la destrucción de una entidad del ciclo de vida como lo es la eliminación de un proyecto o un lote. el
Las puertas del ciclo de vida son la guardia: una vez que se cierra el trabajo (el lote, o solo este trabajo),
nada aquí puede tocarlo en absoluto.

## El progreso sigue las anotaciones: seis aristas

| Actual | Tiene anotaciones | se convierte |
| --- | --- | --- |
| `unannotated` | sí, juzgado (`add`) | `annotated` |
| `unannotated` | sí, sin juzgar (`enter_unreviewed`) | `pre_labeled` |
| `annotated` | no | `unannotated` |
| `annotated` o `unannotated`, después de una aceptación en un marco `pre_labeled` | exactamente las etiquetas que tenía antes | `pre_labeled` |
| `pre_labeled` | si, editado por una persona (`add`/`update`) o confirmado (`confirm`) | `annotated` |
| `pre_labeled` | no | `unannotated` |
| cualquier otra cosa | ya sea | *sin cambios* |

`skipped` y `accepted` son decisiones de las personas, no consecuencias de una fila existente, por lo que
las anotaciones nunca las mueven: `JobService.mark` es la única puerta para acceder a cualquiera de las dos. `review_pending` es
Lo mismo: una persona llega a él solo enviando a través de `mark`, sin verse afectado por ninguno de los bordes.
arriba: la escritura desatendida de un modelo llega a `pre_labeled`, no allí. Consulte [jobs.md](jobs.md) para
el lado de decisión y el párrafo anterior para el lado de escritura.

La regla es `progress_after_annotating` en `kernel/domain/task.py`: pura, por lo que una prueba puede realizar un barrido.
contra `ASSET_PROGRESS_TRANSITIONS` en lugar de contra la prosa, y `AnnotationService`
lo aplica dentro de su propia transacción, por lo que las etiquetas y el progreso se comprometen juntos. nunca llama
`JobService.mark`, que abriría una segunda sesión y escribiría desde ella mientras la primera está
todavía abierto.

### Al deshacer una aceptación se devuelve el marco para revisar

Al aceptar las formas de un modelo en un marco `pre_labeled`, se resuelve: `annotated`. El marco es anterior.
Las etiquetas nunca fueron juzgadas por sí solas, por lo que eliminar lo que se aceptó lo revierte. la escritura que
agrega solo etiquetas `provenance="model"` a registros de marco `pre_labeled`, en la fila del trabajo para ese
activo, un resumen de las etiquetas que encontró. Si bien solo `add`, `update` y `delete` tocan el marco, el
escribir que deja exactamente esas etiquetas lo devuelve a `pre_labeled`, incluso cuando las eliminaciones anteriores
Dejó el marco sin ninguno, y al aceptar nuevamente lo resuelve nuevamente. Esto se lee de las etiquetas almacenadas, no se solicita: ningún parámetro lo solicita y se mantiene.
para Deshacer del editor, una eliminación manual y en cualquier otra superficie por igual.

El marco permanece `annotated` cuando:

- ya era `annotated` antes de la aceptación, mediante una confirmación, una edición o una etiqueta dibujada a mano;
- alguna etiqueta que tenía todavía está cambiada o falta, o se agregó alguna etiqueta. Una etiqueta aceptada de un
  La propuesta se cuenta desde una idéntica al marco que ya tiene su `derivation`. una etiqueta escrita
  por un `add` simple, que son una respuesta sugerida y una aceptación rehecha, no tiene ninguno: si es idéntico
  a una etiqueta que contenía el fotograma, al eliminarla se devuelve el fotograma para revisar. Por la misma razón, un
  la etiqueta que tenía un `derivation` y fue eliminada y recuperada cuenta como modificada;
- su progreso fue establecido desde entonces, por `mark` (marcarlo `annotated` nuevamente cuenta), o sus pistas fueron editadas, ya que cualquiera de las dos es de una persona
  actuar sobre el marco. Un fotograma con una etiqueta observada nunca regresa a `pre_labeled`, donde
  reemplazar la ejecución de la etiqueta previa podría eliminarla.

Deshacer una etiqueta dibujada a mano, o una edición, en un marco `pre_labeled` que no ha sido tocado por ninguna aceptación
No devolverlo: esa obra se apoderó del marco. Un marco aceptado en formato anterior al 45 no tiene resumen y permanece `annotated`.

## Se puede revisar un marco y no contener nada

Una muestra negativa (un marco examinado y que no contiene nada que etiquetar) es un `annotated`
activo sin anotaciones, y se registra marcando el activo, no escribiendo una etiqueta:

```
PUT /jobs/{job_id}/assets/{asset_id}/progress   {"progress": "annotated"}
```

(`JobService.mark` en el SDK). El editor no tiene control sobre ello; omitir es una decisión diferente, por lo que un marco
lo que queda sin etiqueta permanece `unannotated`, lo que impide que se complete el trabajo. Los dos estados significan cosas diferentes aguas abajo. Un vacío revisado
frame resuelve el trabajo, ingresa al conjunto de datos sobre la promoción y es liberado como miembro sin etiquetas
(un archivo de etiqueta vacío en una exportación YOLO); un marco `skipped` resuelve el trabajo pero nunca se promueve.
Escribir una etiqueta en el marco y eliminarla nuevamente es el `annotated → unannotated` derivado.
borde arriba, así que márquelo nuevamente después.

## El trabajo solo ocurre dentro de un lote abierto y dentro de un trabajo abierto

Cada escritura requiere que el lote del trabajo sea `in_annotation`; de lo contrario, `BatchNotInAnnotation`, **y
el trabajo en sí debe estar abierto** - `OPEN_JOB_STATES`, de lo contrario `JobFinished` - los mismos dos errores
`JobService` aumenta, alcanzadas a través de las mismas tres búsquedas (`require_job`,
`require_open_batch`, `require_open_job`) en lugar de una segunda copia de la escalera.

La segunda puerta no está implícita en la primera y llegó la última, en el número 439. `JobService.complete`
no completa el lote, por lo que un trabajo terminado normalmente se encuentra dentro de uno que todavía está
`in_annotation`: la puerta del lote no tenía nada que decir y un trabajo cuyo trabajo había terminado continuó
aceptar etiquetas. Consulte [jobs.md](jobs.md) para conocer el conjunto y el razonamiento.

Las puertas se disparan **antes** de que se mire la carga útil. Una escritura en un trabajo cerrado es un error ya sea
o no, la anotación también es incorrecta, y escucharla solo a veces la ocultaría.

Las lecturas no están cerradas: `get` y `for_asset` funcionan mucho después de que se cerró el lote o el trabajo.
terminado, porque una etiqueta sobrevive al trabajo que la produjo.

## Una pista observa anotaciones; una anotación no sabe nada de pistas

Una pista sigue un objeto a través de una fuente de secuencia: un vídeo, una secuencia de imágenes o
secuencia de nube de puntos que escribió un [import](import.md) - ver
[la decisión](architecture/decisions/a-track-observes-frame-occurrences.md). es
`Track(id, source_id, label_class, external_id?)` y un conjunto de observaciones, cada una
`(track_id, occurrence_id, annotation_id)`: una [aparición de fotograma ](ingest.md) de la fuente de la pista y
una anotación ordinaria sobre el activo al que se decodificó el suceso. `Annotation` no tiene campo de seguimiento, por lo que
todo lo anterior (validación del esquema, procedencia, progreso) no se ve afectado por el seguimiento y
`TrackService` es el único escritor de pistas.

- **Una observación por ocurrencia, una por anotación.** Un track observa una ocurrencia como máximo
  una vez, y una anotación se observa como máximo una vez en cualquier lugar. Dos sucesos que decodificaron al
  Los mismos bytes son un activo, por lo que rastrear un objeto en ambos necesita dos anotaciones en él.
  (`OCCURRENCE_ALREADY_OBSERVED`, `ANNOTATION_ALREADY_OBSERVED`).
- **Un activo, varias fuentes.** Los bytes idénticos importados en dos secuencias son un activo en
  ocurrencias de ambos, y cada fuente mantiene sus propias pistas. `GET
  /projects/{id}/assets/{id}/occurrences` (`track occurrences --asset`, `list_asset_occurrences`)
  enumera las apariciones de un activo en cada fuente, por registro de fuente y luego por posición.
- **Una fuente, una clase.** Observar la aparición de otra fuente o fusionar pistas de dos
  fuentes, es `TRACK_SOURCE_MISMATCH`; una pista se crea sólo en un vídeo, secuencia de imágenes o
  fuente de secuencia de nube de puntos (`SOURCE_NOT_SEQUENCE`). Una anotación observada lleva el nombre de la pista.
  clase (`TRACK_CLASS_MISMATCH`) y se encuentra en el activo de la ocurrencia (`ANNOTATION_NOT_AT_OCCURRENCE`).
- **Un tipo de geometría.** Una pista sigue una etiqueta 2D en una imagen o un `cuboid_3d` en un escaneo; a
La etiqueta 3D calibrada por cámara en una imagen, o `polyline_3d` en un escaneo, es `INVALID_ANNOTATION`.
  Cada observación de una pista tiene el mismo tipo de geometría, un cuadro girado cuenta como un cuadro, por lo que
  observar, editar o fusionar en una mezcla de cuadros y polígonos, o cualquier otra cosa, es
  `TRACK_GEOMETRY_MISMATCH`; una pista que mezcla tipos antes de que la regla se juzgue solo en una escritura
  que agrega una observación o cambia el tipo de persona. Una lectura de pista dice qué tipo sigue como
  `geometry_kind` (`bbox` para cajas y cajas rotadas por igual), `null` mientras no observa nada. Un cuboide es
  leer en el propio marco de su escaneo, el que declara su fuente de directorio de nube de puntos, y no
  la observación conlleva una pose o calibración propia. `external_id` es un importado
  identidad, única por fuente (`TRACK_EXTERNAL_ID_TAKEN`), y ni ella ni la clase pueden ser
  en blanco (`INVALID_NAME`).
- **La salida no evaluada de un modelo no tiene seguimiento.** Observar una anotación en un activo `pre_labeled`
  es `ASSET_NOT_JUDGED`: una ejecución de preetiqueta de reemplazo elimina esas etiquetas sin preguntar, y el
  la observación iría con ellos. La edición o confirmación de una persona mueve el activo a `annotated`, después
que la misma observación tiene éxito y ninguna ejecución de reemplazo, en ese lote u otro, puede tocar el
  activo. el activo
  lo dice de antemano: no declara `observe`, y su `withheld_actions` nombra el código
  ([trabajos](jobs.md#what-a-job-and-an-asset-say-they-allow)).
- **Iniciar una pista desde un objeto es una escritura.** `TrackService.start` (`POST /jobs/{job_id}/tracks`)
  crea un seguimiento de la clase de la anotación en la fuente de la ocurrencia y observa la anotación
  allí en una transacción, juzgando la observación primero en el orden de `observe` y luego la clase
  contra la versión fijada del lote: contra qué se escribió la anotación, como un cambio de clase
  es, por lo que cualquier negativa no deja huellas. REST, CLI (`track start`) y MCP (`start_track`)
  todos lo ofrecen. La creación de una pista vacía sigue siendo una operación propia, comparada con la versión activa.
- **Cambiar una clase reescribe cada anotación observada, o nada.** La reescritura es una acción ordinaria.
  `update` contra la versión fijada del lote, en la misma transacción que la pista, por lo que una clase
  Una versión que no declara, o una que declara otra geometría, rechaza todo el cambio. ser un
editar, mueve un activo `pre_labeled` a `annotated`, como lo hace cualquier edición. La clase de una pista debe ser
  declarado - por la versión activa en la creación, por la fijada en un cambio - y una edición a través
  `update` no puede eliminar una anotación observada de la clase o tipo de geometría de su pista.
- **Fusionar y dividir son una transacción cada uno.** Fusionar necesita la misma fuente, clase y geometría
  tipo (`TRACK_GEOMETRY_MISMATCH`) y disjunto
  sucesos; la pista superviviente mantiene su identificación externa, o toma la de la pista absorbida cuando tiene
  ninguno; cuando ambos llevan uno, la pista absorbida se cae con él. Una división corta en una ocurrencia de la fuente de la pista: esa posición y cada movimiento posterior.
  a una nueva pista de la misma clase y sin identificación externa, y un corte que dejaría cualquiera de las pistas vacías es
  `TRACK_SPLIT_EMPTY`. Los huecos no necesitan nada: una pista termina donde terminan sus observaciones y reaparece en
  el siguiente.
- **Eliminación.** Eliminar una anotación elimina su observación y eliminar una pista elimina su
  observaciones únicamente. Eliminar las anotaciones también es su propia operación,
  `delete_with_annotations`, que los elimina a través de `delete` y así mueve el progreso de la misma manera.
Al eliminar una fuente o una ocurrencia, se elimina lo que la observa. Se elimina una ejecución de preetiqueta de reemplazo
  solo etiquetas en un activo `pre_labeled`, por lo que dentro de un lote nunca llega a una etiqueta observada. un
  el corte por lotes posterior sobre un activo cuyas etiquetas son todas de un modelo lo abre `pre_labeled` nuevamente
  ([batches.md](batches.md#corrections-open-on-the-labels-that-are-already-there)), pero un
  reemplazar la ejecución allí deja el activo solo mientras está en el conjunto de datos o confirmado en otro
  lote ([pre-labeling](batches.md#pre-labeling)), por lo que una etiqueta observada en un marco confirmado
  sobrevive con su observación. Sólo cuando no hay ningún otro lote detrás del marco se
  reemplazando ejecutar elimina una etiqueta observada y su observación, ya que elimina cualquier etiqueta del modelo.
- **Se proponen las huellas de un detector y una persona las acepta.** Un recorrido de seguimiento vincula un
  cajas del detector a través de una variedad de sucesos y no escribe nada
  ([seguimiento a través de una secuencia](inference.md#tracking-through-a-sequence)). Aceptar una propuesta
  pista (`POST /jobs/{job_id}/track-proposals/accept`, `track accept-proposals`,
  `accept_track_proposals`) es una transacción. Escribe cada cuadro como una etiqueta de modelo revisado.
a través de `add`, uno por ocurrencia, incluso cuando dos ocurrencias son un activo, luego el seguimiento y
  sus observaciones, por lo que se aplican todas las reglas anteriores. Un marco que es `pre_labeled` lo rechaza con
  `ASSET_NOT_JUDGED`, como lo hace `observe`, y un marco establecido lo rechaza con `ASSET_NOT_WRITABLE`.
- **Las casillas dibujadas sin seguimiento no se rastrean hasta que una persona las vincule.** Se detiene el seguimiento
  antes del primer cuadro que lleva alguna etiqueta, por lo que nunca vincula un cuadro ya dibujado, y no
  La exportación inventa una identidad. `track start` en el primer cuadro de un objeto y `track observe` en cada uno
  después se los vincula. [Versiones ](releases.md#from-boxes-drawn-without-a-track) recorre
  esto hasta una exportación MOT, incluido el caso en que el lote ya esté completo.
- **Nunca se observa un pegado.** Copiar y pegar genera una nueva identificación de anotación
  ([debajo de ](#copy-and-paste-and-where-a-clipboard-lives)), por lo que la etiqueta pegada no pertenece a ninguna pista.

**Las escrituras siguen la anotación.** Cada escritura de pista, excepto la creación de una pista vacía, nombra el trabajo.
actuando y pasa las puertas de arriba: un lote abierto, un trabajo abierto, y por cada observación el
La operación toca un activo que el trabajo lleva en un progreso de escritura: el mismo `require_writable`
marque `add`, `update` y `delete`, negándose con `ASSET_NOT_IN_JOB` o `ASSET_NOT_WRITABLE`.
Fusionar, dividir, un cambio de clase y la eliminación afectan cada observación de cada pista que nombran, por lo que una
un trabajo que conserva algunos de los activos de una pista (por ejemplo, un lote de corrección) no puede reestructurar el resto; eso
todavía puede observar o no observar los marcos que contiene. Dejar de observar varios fotogramas a la vez
(`TrackService.unobserve_many`, `POST /jobs/{id}/tracks/{id}/unobserve`) comprueba cada fotograma antes de
elimina cualquiera, en una transacción: un rechazo en uno deja la pista como estaba, un fotograma repetido cuenta
una vez, y una lista vacía no elimina nada. Un track sin observaciones no toca ningún activo, por lo que cualquier
El trabajo abierto de su proyecto puede cambiarlo, fusionarlo o eliminarlo. Un lote completado nunca se vuelve a abrir.

**El estado se deriva, nunca se almacena.** `TrackService.status(track, batch)` cuenta el estado de la pista.
observaciones por el progreso que tienen sus activos en los trabajos de ese lote, más `outside` para aquellos en
activos que el lote no posee; `settled` es verdadero cuando el lote contiene todas las observaciones y cada
se encuentra en un activo en `SETTLED_PROGRESS`.
La liquidación de un activo no dice nada sobre otro en la misma pista y no se agregó ningún estado de progreso.

### Fotogramas clave: una anotación juzgada en una ocurrencia

Un fotograma clave es una referencia, no un segundo almacén de anotaciones: una anotación existente leída en uno
ocurrencia del cuadro de una secuencia fuente, con la revisión de lo juzgado. Se deriva de
cada lectura y nada persiste, por lo que vive y muere con la anotación, y la lectura de una
nunca modifica la anotación, mueve un estado de progreso ni marca `touched_at`.

`KeyframeService.resolve` y `list` nombran el trabajo que actúa. Ninguna superficie enumera fotogramas clave; un
La solicitud de propagación nombra sus semillas como `(occurrence_id, annotation_id)` y REST, la CLI y MCP.
lea cada uno a través de `resolve` ([surfaces.md](surfaces.md#sequence-auto-labeling-over-rest)). el
El anotador marca un fotograma clave revisado en la línea de tiempo de la secuencia a partir de la misma regla de progreso y ofrece
como una semilla (ver [el anotador ](ui/annotator.md)); el servidor lo lee nuevamente cuando se solicita la ejecución. Cada uno lee el trabajo, su progreso y las anotaciones de una instantánea de
la tienda, por lo que una etiqueta, una ejecución simultánea de preetiqueta o escrituras de edición no se pueden emparejar con el progreso
leer antes. El progreso del activo en este trabajo registra si una persona juzgó sus etiquetas, por lo que un
El fotograma clave se admite en exactamente tres estados de progreso, `annotated`, `review_pending` y
`accepted` (`KEYFRAME_WITHHOLDINGS`), y no es necesario que se pueda escribir en el recurso: ya hay un marco
enviado o aceptado puede generar una secuencia, lo que la observación de una pista, una escritura, no puede. la regla
Se trata de ese progreso en el momento de la lectura. Una persona trabajando en otro lote abierto.
que contiene el mismo recurso aún puede editar, eliminar o agregar etiquetas posteriormente sin moverlo
El progreso del trabajo, y una nueva lectura de este trabajo puede devolver una etiqueta que nadie juzgó aquí. un
la ejecución de la etiqueta previa allí no rellena el marco vacío una vez que una persona lo confirmó en este trabajo; eso
todavía puede donde el `annotated` de este trabajo solo se sembró en el momento de la aprobación
([pre-etiquetado](batches.md#pre-labeling)). Un consumidor que almacenó un fotograma clave detecta una etiqueta cambiada o reemplazada por
comparando la identificación de la anotación y el `revision` que almacenó con lo que lee ahora: la revisión
por sí solo no cubre un reemplazo que tenga el mismo contenido. La comparación es en sí misma una lectura, por lo que
estrecha esa ventana y no la elimina. Se rechaza una anotación cuando:

- el lote del trabajo no está abierto para anotaciones (`BATCH_NOT_IN_ANNOTATION`) o el trabajo está terminado
  (`JOB_FINISHED`);
- la ocurrencia no está en el proyecto del trabajo (`FRAME_OCCURRENCE_NOT_FOUND`), o pertenece a otro
  fuente que la nombrada (`KEYFRAME_SOURCE_MISMATCH`);
- la anotación se encuentra en otro activo distinto al de la ocurrencia decodificada
  (`ANNOTATION_NOT_AT_OCCURRENCE`);
- el trabajo no lleva el activo (`ASSET_NOT_IN_JOB`);
- el activo es `unannotated` o `pre_labeled` en este trabajo (`ASSET_NOT_JUDGED`): nadie ha juzgado
  sus etiquetas aquí, cualquier cosa que otro lote haya escrito en el mismo activo. Editar o confirmar una
  El activo `pre_labeled` soluciona esto;
- el activo es `skipped` (`ASSET_NOT_WRITABLE`), el rechazo de un activo omitido ya lo recibe;
- se nombró una clase y la anotación es otra (`KEYFRAME_CLASS_MISMATCH`).

`list` devuelve los fotogramas clave de una fuente en el orden de posición de aparición, omitiendo los recursos
El trabajo no podía resolverlos en lugar de rechazarlos, por lo que una fuente sin fotogramas ordenados, una imagen
directorio para uno, no muestra nada. Un fotograma clave está determinado por su aparición y su anotación: un
El activo mostrado en dos apariciones produce dos fotogramas clave, y cada uno necesita su propia anotación para ser un
observación de una pista.

`revision` es un resumen hexadecimal sha256 de la clase, la versión del esquema, la geometría y los atributos de la etiqueta.
Omite los identificadores, el activo, la procedencia, la referencia del modelo, la confianza y el registro de inferencia.
y el trabajo, por lo que cambia exactamente cuando cambia lo que un revisor juzga, y es el mismo en todos
proceso. Le dice a `0.0` desde `-0.0`. Es un resumen de contenido que se mantiene comparable en todas partes.
se libera solo mientras los resúmenes dorados en `tests/kernel/test_keyframe_service.py` permanecen, por lo que
todo lo que almacene una revisión posterior se basa en esas pruebas. Un fotograma clave puede
[iniciar una ejecución de seguimiento](#continuing-reviewed-boxes-with-a-detector).

### Interpolando entre dos fotogramas clave

`InterpolationService.propose(job_id, start, end)` (solo kernel; sin superficie REST, CLI o MCP
lo lleva todavía) toma dos fotogramas clave mientras `KeyframeService` los lee y propone una geometría en
cada acontecimiento celebrado estrictamente entre ellos. No escribe nada, no ejecuta ningún modelo y, por lo tanto, no consulta.
admisión en tiempo de ejecución. Lee cada fotograma clave nuevamente, a partir de una instantánea con el progreso del trabajo, en
cada regla [arriba](#keyframes-a-judged-annotation-at-an-occurrence), y rechaza aquella cuya etiqueta
cambiado desde que se leyó (`PROPOSAL_STALE`; léalo de nuevo).

- **Solo cuadros y puntos clave.** Un cuadro alineado con el eje se interpola en un cuadro y los puntos clave en
  puntos clave del mismo recuento y el mismo `visibility`. Cualquier otra cosa: un cuadro girado, un polígono,
  una polilínea, una máscara, un cuboide o dos fotogramas clave de diferentes tipos - es
  `KEYFRAMES_NOT_INTERPOLABLE`. Ninguna máscara se interpola ni se aproxima.
- **La regla es lineal y determinista.** Cada coordenada es `start + (end - start) * fraction`,
  por lo que los mismos fotogramas clave y ocurrencias siempre dan las mismas propuestas, en la posición de ocurrencia
  orden. La propuesta incluye los atributos del fotograma clave inicial, que se mantienen sin cambios hasta el fotograma clave final.
- **Hora en la que lo dice cada fotograma, posición en caso contrario.** Se lee el `fraction` de una ocurrencia.
  de las marcas de tiempo registradas de las ocurrencias cuando cada ocurrencia desde el fotograma clave inicial hasta el
  El fotograma clave final registra uno y se elevan estrictamente con la posición, por lo que un clip dibujado en posiciones desiguales
  intervalos se interpola en el tiempo. En caso contrario se lee desde las posiciones. `timing` del origen
  (`timestamp` o `position`) dice cuál se utilizó.
- **Las lagunas están ausentes, no inventadas.** Un puesto que la fuente no ocupa no recibe propuesta; es solo
amplía la distancia entre las ocurrencias en cada lado.
- **Ocurrencias, nunca activos.** Un activo en dos ocurrencias recibe una propuesta en cada una, dos etiquetas en
  un activo una vez aceptado, según lo necesite una pista. Una ocurrencia decodificada en el propio activo de un fotograma clave obtiene un
  etiqueta al lado del fotograma clave; La etiqueta del fotograma clave nunca se edita.
- **Solo los marcos que una persona aún puede etiquetar.** Un suceso cuyo activo conlleva el trabajo.
  `unannotated` o `annotated` recibe una propuesta. Uno que sea `pre_labeled`, `review_pending`, `accepted`,
  `skipped` o no en el trabajo aparece en `skipped` con su progreso, ya que una pista se negaría a observar una etiqueta allí.
- **Rechazado antes de proponer algo:** fotogramas clave de dos fuentes (`KEYFRAME_SOURCE_MISMATCH`)
  o dos clases (`KEYFRAME_CLASS_MISMATCH`); una salida que no esté en una posición anterior a la
  final, o un lapso de más de 300 apariciones (`INVALID_SEQUENCE_RANGE`). Fotogramas clave adyacentes
  proponer nada.

**Una propuesta se revisa, luego se acepta o se abandona.** Como es la propuesta de un modelo, es un valor que
lleva su propia prueba: su `id` se deriva de lo que dice y del origen, que nombra el
trabajo, la fuente, la versión del esquema fijado, la clase, ambos fotogramas clave (ocurrencia, anotación y
revisión), el tiempo y el algoritmo (`linear_v1`). Dejar una propuesta no escribe nada.
`InterpolationService.accept(job_id, origin, proposals)` almacena los seleccionados en uno
transacción, todo o nada. Rechaza una propuesta editada o el origen de otro trabajo.
(`PROPOSAL_MISMATCH`), luego deriva las propuestas nuevamente dentro de la transacción y las rechaza con
`PROPOSAL_STALE` a menos que cada uno seleccionado sea exactamente lo que dan los mismos fotogramas clave ahora: un fotograma clave
editado o eliminado, una versión fijada cambió, una ocurrencia desapareció, el contenido de un recurso cambió o un
El progreso del cuadro movido lo hace obsoleto. Una aceptación obsoleta se rechaza íntegramente: no se escribe ninguna etiqueta
y no hay movimientos de progreso. Cada etiqueta se escribe a través de `add` bajo su ID de propuesta, con
la clase, la versión fijada, la geometría y los atributos de la propuesta, por lo que cada regla de una persona
Se aplica la escritura y su activo aterriza en `annotated`. Al aceptar nuevamente la misma propuesta la encuentra almacenada
y lo cuenta en `already_accepted`. Nada de lo almacenado se reemplaza ni se elimina.

`InterpolationService.review(job_id, origin, proposals, rejected=())` (solo kernel, como `propose`)
lee, a partir de una instantánea y sin escribir, dónde se encuentra cada propuesta distinta, en orden de entrada:
`accepted` cuando una etiqueta se almacena bajo su ID (esto prevalece sobre cualquier otro estado, incluso un
rechazo y nunca se deshace), `stale` al derivar los mismos fotogramas clave ahora da otro origen
o no esa propuesta, `rejected` cuando su id está en `rejected` el llamador pasa, en caso contrario
`pending`. Un rechazo es de la persona que llama y no persiste, por lo que el resto no seleccionado de un
la aceptación parcial es `pending` nuevamente a menos que la persona que llama todavía la considere rechazada. Rechaza un
propuesta editada u otro origen de trabajo como lo hace `accept` (`PROPOSAL_MISMATCH`).

**Una propuesta pendiente depende de sus semillas.** Cada propuesta de interpolación depende de ambos fotogramas clave.
de su origen, registrado en la forma que utiliza la derivación de una etiqueta almacenada: anotación, ocurrencia y
revisión. Editar o eliminar la anotación de un fotograma clave hace que `stale` sea exactamente las propuestas del
orígenes que lo nombran: un fotograma clave compartido por dos tramos invalida ambos, y los tramos a cada lado
de un final editado permanece `pending` - y `review` informa un fotograma clave eliminado como `stale`, no como un
anotación faltante. Nada almacenado se mueve: una etiqueta ya aceptada permanece `accepted` y sin cambios,
y el nombre de su registro [`changed_seeds`](#an-accepted-proposal-says-what-it-was-derived-from)
semilla que se movió. La regla es del dominio: `stale_seeds(seeds, current)` compara las semillas con el
anotaciones como están ahora, `stale_dependents(dependencies, current)` nombra las propuestas que
dependen de uno que se movió, y `proposal_status` ordena `accepted`, `stale`, `rejected`, `pending`.
Un tipo de propuesta cuyas semillas tienen otra forma se asigna cada una a `DerivationSeed` (`keyframe_seed` para
un fotograma clave) y solicita las mismas funciones. Las demás dependencias se revisan donde estaban: la
versión del esquema anclado y el tiempo a través del origen, una ocurrencia y el contenido de su activo
a través del id de la propuesta, y una revisión del modelo por parte de los servicios que la ejecutan.

**Una interpolación aceptada es la etiqueta de una persona.** Se escribe con `provenance="human"` y no
registro `inference`, porque una persona lo aceptó y ningún modelo lo realizó. `Provenance` no gana valor
por ello; su [registro de derivación ](#an-accepted-proposal-says-what-it-was-derived-from) dice que fue
interpolados, a partir de qué fotogramas clave y en qué revisiones. Vincular las etiquetas a una pista es
`TrackService.observe`, como para cualquier etiqueta.

### Continuación de cajas revisadas con detector.

Se puede proporcionar una [ejecución de seguimiento ](inference.md#tracking-through-a-sequence) `seeds`: fotogramas clave, como
`KeyframeService` los lee, en cuyas casillas continúan las respuestas del detector. La opción existe en
el núcleo y la capa de inferencia (`propose_tracks`, `record_tracking_run`) y en el
Carga útil del trabajo `annotation.track_proposal`; ninguna superficie REST, CLI o MCP lo lleva todavía, y sus
`origin` y las formas de seguimiento eliminan la semilla, por lo que se envía una propuesta sembrada a través de ellas.
`PROPOSAL_MISMATCH`. La ejecución pasa la misma admisión de tiempo de ejecución que una no sembrada.

- **Se vuelve a leer una semilla.** `TrackService.seeds` se aplica cada
  [regla de fotogramas clave](#keyframes-a-judged-annotation-at-an-occurrence) de una instantánea. El fotograma clave
  debe describir su etiqueta exactamente: otra clase que no sea la de la etiqueta, o una clase que la ejecución no
  pregunte al detector, es `KEYFRAME_CLASS_MISMATCH`; una etiqueta ha cambiado desde que fue leída, o una
  El fotograma clave que nombra otra posición, activo o tipo de geometría es `PROPOSAL_STALE`. Rechaza un
  etiqueta que no es un cuadro alineado con el eje (`TRACK_GEOMETRY_MISMATCH`), una semilla de otra fuente
  (`KEYFRAME_SOURCE_MISMATCH`), una semilla fuera del rango o más de 32 semillas
  (`INVALID_SEQUENCE_RANGE`) y dos semillas que nombran una anotación o una pista, o una etiqueta de una pista
  observa en otra aparición del mismo activo (`ANNOTATION_ALREADY_OBSERVED`). Una semilla sin rastro
  Las observaciones también deben ser una que pueda observar una nueva pista, como lo requiere `start`.
- **Solo hacia adelante, después de la última semilla.** Cada semilla es una pista abierta antes del primer fotograma, con
  su casilla como la última, por lo que gana un empate contra una nueva detección y continúa bajo el
  regla de asociación ordinaria, incluida `max_gap`. La ejecución cubre los sucesos posteriores a la última
posición de la semilla, delimitada por el rango y detenida por el primer fotograma que alguien trabajó, como cualquier carrera
  es. Una semilla con más de posiciones `max_gap` antes de ese primer cuadro no podría continuar nada, por lo que
  se rechaza (`INVALID_SEQUENCE_RANGE`) en lugar de descartarse: sembrar posiciones cercanas o realizar un seguimiento lejano
  separados en carreras separadas. Las detecciones de que no hay semillas continúan y aún así inician sus propias huellas.
- **La semilla nunca se propone ni se escribe.** Una propuesta continua nombra su semilla (`seed`, el
  ID de anotación) y observa solo los fotogramas posteriores. El origen registra cada semilla - su
  fotograma clave, su cuadro y la pista que lo observa, por lo que cada identificación se deriva de ellos; un sin semillas
  Los identificadores de ejecución no cambian.
- **El track mantiene su id.** Al aceptar una continuación de una semilla, un track observado agrega el
  fotogramas a esa pista: no se crea ni se renumera ninguna pista, y una vez que observa cada fotograma,
  la propuesta cuenta en `already_accepted`. Una semilla que nadie observó inicia una pista bajo el
  id de la propuesta, observando la semilla y luego los frames. La etiqueta de la semilla no se edita de ninguna manera.
- **Rechazado en la aceptación**, todo o nada: una semilla cuya etiqueta, ocurrencia o rastro de observación
cambiado desde la ejecución, cuyo rastro ahora lo observa en otra ocurrencia, o cuyo rastro ha
  observó uno de los fotogramas desde (`PROPOSAL_STALE`); una semilla cuya etiqueta, o cuya huella, es de
  otra clase que la propuesta (`TRACK_CLASS_MISMATCH`); dos propuestas seleccionadas que continúan con una semilla o una propuesta
  despojado de su semilla o dado otra clase (`PROPOSAL_MISMATCH`), y cada rechazo de una
  Aceptación no sembrada: un fotograma que obtuvo una etiqueta ya que la ejecución es `PROPOSAL_STALE`.

### Propagar desde fotogramas clave

`visionset.inference.propose_propagation(workspace, job_id=, connection_id=, seeds=, sequence=,
direction=)` transporta un objeto de uno o más fotogramas clave, mientras `KeyframeService` los lee,
a través de un `SequenceRange` limitado de una fuente, utilizando la conexión
[secuencia de sesión](architecture/backend/inference.md#a-sequence-session-carries-reviewed-seeds-through-frames).
REST, CLI y MCP lo alcanzan a través de [un contrato](#one-contract-for-every-operation), y el
panel *Propagar desde fotogramas clave* del anotador a través de REST. No escribe nada.
`PropagationService.plan` lee cada semilla nuevamente bajo cada regla de fotograma clave y se niega antes de cualquier
el corredor está construido; Luego, el corredor se construye a través del grupo de proveedores, por lo que el
La puerta de tiempo de ejecución se mantiene y un modelo sin una sesión de secuencia es `SEQUENCE_SESSION_UNSUPPORTED`. el
Puntos de control SAM 2.1 [admitidos para propagación](architecture/backend/model-admission.md#sam-21-mask-propagation)
abrir uno; ningún otro modelo lo hace. El [suplente incorporado](inference.md#the-built-in-stand-in-and-what-it-is-for)
abre uno en la revisión `sequence`, para verificar una configuración; no rastrea nada.

- **La dirección es explícita.** `forward` lleva cada semilla a posiciones posteriores, `backward` a posiciones anteriores
  unos, `bidirectional` en ambos sentidos. Nunca se propone la aparición propia de una semilla, y un paseo se detiene.
  antes de que ocurra cualquier otra semilla o cualquier ocurrencia que se decodifique en el activo de una semilla: un confirmado
  El fotograma clave es un límite que ninguna semilla propone cruzar.
  A la sesión se le pregunta únicamente sobre las ocurrencias contiguas que alcanzan las semillas, dentro del rango.
- **La superposición se clasifica, nunca se fusiona.** Cuando dos semillas llegan a una ocurrencia, cada respuesta es propia
  propuesta. El rango `0` va a la semilla más cercana por posición, luego a la semilla anterior, luego a la inferior
  ID de anotación (`nearest_seed_v1`); el resto mantiene el rango `1` en adelante como sugerencias. Las mismas semillas
  rango, dirección y respuestas dan las mismas propuestas e identificaciones en cualquier orden de entrada.
- **Una caja de semillas está recortada a su marco.** Una semilla es una caja o una máscara de fotograma completo. La sesión se da
  una máscara sin cambios, y de una caja sólo la parte de su marco, por lo que un objeto que entra o sale de la
  la imagen puede iniciar una carrera; la etiqueta almacenada mantiene su caja tal como se dibujó. La propuesta lleva la clase y los atributos de la semilla. Una respuesta en una geometría la
La clase fijada no admite, o está fuera del marco, se cuenta en `discarded`.
- **Solo los cuadros que una persona aún puede etiquetar.** En cuanto a la interpolación, una ocurrencia cuyo activo es
  `unannotated` o `annotated` obtiene una propuesta al lado de lo que esté allí; cualquier otro progreso es
  aparece en `skipped` y la caminata continúa más allá de él.
- **Rechazado antes de que se construya un corredor:** sin semilla, una semilla nombrada dos veces o una que no es una caja o un
  máscara (`INVALID_SEQUENCE_REQUEST`); más de 32 semillas (`SEQUENCE_LIMIT_EXCEEDED`); semillas de dos
  clases (`KEYFRAME_CLASS_MISMATCH`) u otra fuente (`KEYFRAME_SOURCE_MISMATCH`); una semilla afuera
  el rango, un final que no es una posición mantenida o un rango de más de 300 ocurrencias
  (`INVALID_SEQUENCE_RANGE`); una caja de semillas sin área en su marco, como una que solo toca
  el borde (`PROMPT_POINT_OUT_OF_BOUNDS`); una semilla editada desde que fue leída (`PROPOSAL_STALE`); y el trabajo,
  rechazos de lotes y fuentes que tiene una ejecución de seguimiento. Cuando ninguna semilla llega a un marco, no se construye ningún corredor.

El origen nombra el trabajo, rango, dirección, versión fijada, clase, cada semilla (ocurrencia,
anotación, revisión), la conexión, modelo, revisión, `model_ref` y controlador; `id` de una propuesta
se deriva de ella y de lo que dice la propuesta. `PropagationService.accept(job_id, origin,
proposals)` almacena los seleccionados en una transacción, todos o ninguno, como máximo uno por activo. eso
trabaja el alcance de las semillas nuevamente sobre el rango y la dirección del origen, y se niega con
`PROPOSAL_MISMATCH` una propuesta fuera del alcance de su semilla (el marco de una semilla, fuera del rango, el error
dirección) o clasificado mejor que el lugar de su semilla allí, así como una propuesta editada o dos en
un activo. Se niega con `PROPOSAL_STALE` cuando una semilla cambió, la versión fijada o la
El modelo, la revisión o el controlador de la conexión se movieron, el rango ya no contiene las semillas, una ocurrencia
o el contenido de su recurso cambió, el progreso de un fotograma ya no lleva una etiqueta, o el recurso ya
tiene una etiqueta propagada a partir de cualquiera de las mismas semillas, cualquiera que sea la ejecución que la haya generado. Cada etiqueta está escrita a través
`add` bajo su ID de propuesta con `provenance="model"`, su registro `inference` y `propagation`
[registro de derivación](#an-accepted-proposal-says-what-it-was-derived-from), por lo que su activo aterriza
`annotated`. Las semillas y cualquier otra etiqueta almacenada nunca se editan, reemplazan ni eliminan.
`PropagationService.review(job_id, origin, proposals, rejected=())` lee `accepted`, `stale`,
`rejected` o `pending` como lo hace la revisión de interpolación; una semilla eliminada, movida o ya no juzgada
lee VSPACEHOLDER6END en lugar de negarse.
Una propuesta ya almacenada bajo su ID cuenta en `already_accepted` y no se vuelve a escribir, por lo que
aceptar la misma selección dos veces escribe una vez; una propuesta no enviada no se modifica, por lo que una propuesta parcial
la aceptación deja el resto `pending` y un rechazo permanece en la persona que llama. [El
annotator](ui/annotator.md) revisa en masa solo estas dos llamadas: su selección, su rechazo
list y su vista previa son del cliente, y cada estado que muestra es de `review`.

#### Recalcular después de una corrección

`visionset.inference.refresh_propagation(workspace, job_id=, origin=, proposals=, seeds=)` reposiciones
una propagación después de que una persona edita, elimina o agrega uno de sus fotogramas clave y no escribe nada.
`seeds` son los fotogramas clave del objeto leídos después de la corrección; `origin` y `proposals` son los
ejecución siendo corregida. Una etiqueta aceptada de esta ejecución y editada ya que es un fotograma clave de la misma
objeto, y el kernel lo agrega independientemente de que `seeds` lo nombre o no, mientras mantiene la clase de ejecución, se sienta
en un fotograma juzgado y no era una de las etiquetas `known` de la ejecución; cuando no puede sembrar, o toma la
las semillas superan el límite, se rechaza la actualización y no se lleva nada. Un fotograma clave eliminado, reemplazado o
dejado fuera de `seeds` se registra en `earlier_seeds` del nuevo origen, por lo que una etiqueta aceptada de él es
todavía este objeto está en cada actualización posterior: editarlo es una corrección y una sugerencia sobre su
el marco dice `already_propagated`. Esto es válido para un fotograma clave omitido porque era de otro objeto.
también: las etiquetas que luego se propagan desde él cuentan como de este objeto, así que propóngalo nuevamente sin él en lugar de
refrescante. La actualización devuelve un `PropagationRefresh`: una propuesta establecida con un nuevo origen, las ocurrencias de `affected`, `carried` (la identificación anterior de cada propuesta conservada se asigna a la nueva).
y `superseded`. Cada superficie lo solicita a través de `SequenceLabeling.refresh`
([un contrato](#one-contract-for-every-operation)): REST lo pone en cola, `sequence refresh` de la CLI
y `refresh_sequence_proposals` de MCP lo ejecutan en línea, y cada uno registra un
Ejecución de `annotation.sequence_refresh` que `run(job_id, run_id)` lee con sus cambios de `refresh`.
Nunca se inicia una actualización para la persona: solo se ejecuta cuando una persona que llama solicita una corrección.

- **Solo se vuelve a ejecutar la ventana afectada.** Una ocurrencia se ve afectada cuando las semillas llegan a ella, en
  orden de clasificación y en sus revisiones, difieren antes y después (`affected_occurrences`): un editado
  el alcance de la semilla, el fotograma de una semilla eliminada y el alcance que obtienen sus vecinos, el fotograma de un fotograma clave añadido
  y lo que se hace cargo. Un fotograma clave que la corrección no toca es un límite que la ventana sí toca.
  no cruzar. La sesión se solicita únicamente a partir de las semillas que llegan a una ocurrencia afectada; cuando ninguno
  se ve afectado no se construye ningún corredor.
- **Todo lo demás se mantiene sin cambios.** Una propuesta en un evento no afectado que su semilla
  aún alcanza a mantener su geometría, confianza y rango bajo la identidad del nuevo origen. una propuesta
  ya aceptado no se conserva ni se reemplaza, y ninguna etiqueta almacenada se edita, reemplaza o
  eliminado. Una propuesta llevada nunca toma el nombre de otro modelo: cuando `model_ref` de la repetición es
  no se llevaría la ejecución ni nada, la actualización se rechaza con `PROPOSAL_STALE`;
  proponer nuevamente en todo el rango.
- **Rechazado antes de que se cree un corredor:** un origen de otro trabajo o una propuesta editada
(`PROPOSAL_MISMATCH`), semillas de otra clase (`KEYFRAME_CLASS_MISMATCH`), una versión fijada o una
  modelo de conexión, revisión o controlador que se movió (`PROPOSAL_STALE`), y cada rechazo de `plan`.
- **Una ejecución reemplazada no puede confirmarse.** Los registros de origen `known`: las etiquetas confirmadas de su
  clase de la gama que no eran semillas cuando se planificó. Una etiqueta de la clase confirmada desde
  (dibujado o aceptado de esta ejecución y luego editado) se trata como un fotograma clave, y cada
  propuesta cuya ocurrencia afecta es rechazada por `accept` con `PROPOSAL_STALE` y lee
  `stale` en `review`; lo mismo ocurre con todas las propuestas de la serie que aún no han sido aceptadas una vez que se ha obtenido una semilla.
  editado. Una vez que se elimina una semilla, todas las propuestas aún no aceptadas dicen `stale` y `accept` es
  `ANNOTATION_NOT_FOUND`; una propuesta aceptada permanece `accepted`. Una actualización se mantiene igual
  regla: una corrección realizada después de lo planeado hace sus propuestas, incluidas las llevadas, `stale`,
  por lo que una actualización nunca sobrescribe una corrección más reciente. Cada carrera,
  `propose_propagation` incluido, verifica lo mismo entre respuestas y cancela su sesión con
`PROPOSAL_STALE`. El núcleo no puede distinguir un segundo objeto de la clase de una corrección cuando
  la etiqueta no fue aceptada de la ejecución, por lo que una nueva etiqueta de otro objeto también se lee como tal; un
  La actualización que lo deja fuera de `seeds` lleva las propuestas bajo un origen que lo conoce.

#### Un contrato para cada operación

`visionset.inference.SequenceLabeling(workspace)` (REST lo consume, consulte
[surfaces.md](surfaces.md#sequence-auto-labeling-over-rest), al igual que CLI y MCP, consulte
[surfaces.md](surfaces.md#sequence-auto-labeling-on-the-cli-and-mcp)) solicita las cuatro operaciones de propagación en solicitudes escritas desde
`visionset.kernel.domain`: `propose(ProposeSequenceRequest)`, `refresh(RefreshSequenceRequest)`,
`review(ReviewSequenceRequest)` y `accept(AcceptSequenceRequest)`. Cada uno también toma un simple
mapeo de los mismos campos. No agrega ninguna regla propia: llama a los métodos `PropagationService`
arriba, por lo que cada lectura proviene de una instantánea, no se escribe nada antes de `accept` y `accept`
escribe todo o nada.

- **Un límite de validación.** Cada solicitud pasa por `sequence_request`: falta un campo,
  desconocido o del tipo incorrecto, o la solicitud de otra operación, es `INVALID_SEQUENCE_REQUEST`
  antes de leer algo. `direction` (`forward`, `backward` o `bidirectional`) no tiene ningún valor predeterminado.
  Un rango invertido permanece `INVALID_SEQUENCE_RANGE`.
- **Rechazos escritos.** Cada rechazo es un error del núcleo con un código estable: un modelo sin
  la sesión de secuencia es VSPACEHOLDER7END; una semilla cambió desde que fue leída, o una
  conexión que registra otro controlador que no sea el `runtime` opcional de la solicitud, es
  `PROPOSAL_STALE`. `runtime` se compara después de los propios rechazos del plan y antes de que cualquier corredor sea
  construido; una instancia creada sin validación se valida nuevamente.
- **Progreso y cancelación.** Una ejecución informa `SequenceProgress(done, total)`; `done` nunca
  disminuye. `should_stop` cancela la sesión entre respuestas. El `outcome` del resultado es
  `completed` o `cancelled`: una ejecución cancelada mantiene las propuestas de los frames ya respondidos,
  revisable y aceptable como cualquier otro, descarta el resto y los cuenta en `unanswered`.
Una semilla que cambió en el momento en que se detiene la ejecución la convierte en `PROPOSAL_STALE`, cancelada o no.
  No se confirma nada excepto por `accept`.
- **La revisión es una vista de estado.** `review` devuelve cada propuesta distinta con su `pending`,
  Estado `accepted`, `rejected` o `stale`, en orden de entrada. Un `stale` enumera las causas encontradas en
  `reasons`, un vocabulario abierto que un cliente debe tolerar: `seed_edited`, `seed_deleted`,
  `seed_unjudged` (el marco de la semilla dejó el trabajo, se omitió o ya no se juzga),
  `schema_changed`, `model_changed` (la conexión desapareció o su modelo, revisión o controlador
  movido), `range_changed` (el rango perdió un final o una semilla), `frame_changed` (la ocurrencia es
  desaparecido o su imagen cambió), `frame_settled` (el marco ya no acepta una etiqueta), `overtaken`
  (una etiqueta de la clase confirmada desde que cambia qué semilla llega a ella) y `already_propagated`
  (el marco contiene una etiqueta propagada desde una de las semillas de la ejecución o `earlier_seeds`). Todos los demás estados no tienen ninguno.
  La lista es lo que se encontró, no todas las causas que se cumplen: una semilla nombra sólo la primera de sus
  reglas, falla y `overtaken` no se resuelve una vez que `range_changed` se mantiene.
- **Deshacer restaura una ejecución.** La revisión de una semilla es el contenido que una persona juzgó (clase, esquema
  versión, geometría, atributos), no un contador de edición. Una semilla editada y luego restaurada exactamente,
  como deshacer por parte de un editor lo guarda, lee su revisión anterior nuevamente y las propuestas que hizo se leen
  `pending` y son aceptables; una semilla que difiere en cualquier cosa, por pequeña que sea, permanece
  `seed_edited`.
- **Ejecuciones en cola.** `check(request)` rechaza una conexión que no está configurada para ejecutarse aquí, luego
  valida y planifica una solicitud de propuesta como lo haría `propose`, y no ejecuta nada, para un llamador que pone en cola la ejecución como un trabajo `annotation.sequence_proposal`;
  `run(job_id, run_id)` lee el `SequenceRun` de ese trabajo: estado, progreso, código de rechazo y resultado.
  `cancel(job_id, run_id)` le pide que se detenga mediante la cancelación de la cola y la lee nuevamente.
  `visionset.inference.record_sequence_run(workspace, request)` ejecuta una solicitud de propuesta en línea en
  una fila del mismo tipo, escrita `running` después de cada rechazo de `check`, por lo que la CLI y MCP
  registra lo que ejecutan y responde el `SequenceRun` que resolvió a partir del resultado que contiene; `keyframe_propose_request` genera la solicitud desde
`(occurrence_id, annotation_id)` semillas mientras REST las lee. `check_refresh`,
  `record_refresh_run` y `keyframe_refresh_request` hacen lo mismo para una actualización, en un
  `annotation.sequence_refresh` fila; `run` y `cancel` leen y detienen cualquier tipo.

#### Ejemplo: proponer, revisar y aceptar en el SDK

`workspace` es un `WorkspaceService` abierto. `job_id` nombra un trabajo abierto, `connection_id` un
conexión cuyo modelo abre una sesión de secuencia, y `source_id` una secuencia de vídeo o imagen.
`seed_occurrence_id` y `seed_annotation_id` nombran una casilla una persona confirmada en una posición
entre `start` y `end`. `tests/docs/test_executable_examples.py` ejecuta este bloque contra un
clip sintético con modelo suplente.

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

Un rechazo es un error del kernel con un código estable. De `accept`, `PROPOSAL_STALE` significa una semilla, la
pin, la conexión o un marco movido desde la ejecución, y `ANNOTATION_NOT_FOUND` que una semilla fue
eliminado; de cualquier manera no hay nada escrito, cada propuesta aún no aceptada lee `stale` en `review`,
y el remedio es volver a proponer.
Los [niveles de soporte](surfaces.md#support-tiers) indican qué superficies llevan este flujo de trabajo.

### Asociación cerrada: movimiento, apariencia y ambigüedad

`AssociationParameters.gating`, un `AssociationGating`, agrega movimiento, apariencia y ambigüedad
regla a la [regla de superposición ](inference.md#tracking-through-a-sequence). Existe en el núcleo y
capa de inferencia y en la carga útil del trabajo `annotation.track_proposal`; sin superficie REST, CLI o MCP
lo lleva todavía, y sus formas `origin` lo eliminan, por lo que una propuesta cerrada enviada de regreso a través de ellos es
`PROPOSAL_MISMATCH`. Ausente, la asociación es exactamente la regla de superposición: la carga útil, el origen y
Cada identificación es la de una ejecución realizada antes de que existiera la puerta.

- **Movimiento.** El siguiente cuadro de una pista es el último cuadro movido a la velocidad constante de su último
  Observaciones `motion_window` (predeterminado 2, como máximo 8; 1 predice que no hay movimiento), en cualquier espacio.
  Un candidato continúa solo si su superposición con esa predicción es al menos `iou_threshold`
  y su centro se encuentra dentro de `max_centre_distance` (predeterminado 1.0, como máximo 10) del valor previsto
  centro, en unidades de la raíz cuadrada del área de la caja prevista.
- **Apariencia.** Un candidato puede llevar un `embedding` calculado por la persona que llama; `propose_tracks`
  toma un `appearance` invocable que incorpora las cajas guardadas de un activo, una vez por activo distinto, y
  el origen no registra qué modelo incrustado. Cuando un candidato y el último cuadro de su pista
  ambos llevan uno, su similitud de coseno debe ser al menos `min_appearance_similarity` (predeterminado
  0,5), y el par puntúa `(1 - appearance_weight) * overlap + appearance_weight * similarity`
  (peso predeterminado 0,5); de lo contrario, puntúa su superposición, por lo que una ejecución sin incrustaciones es la
  regla de movimiento y superposición. Una incrustación vacía, no finita o de longitud cero, o una de otra
  dimensión que los demás de la carrera, es un `ValueError`, ya sea que el candidato sea o no
vinculado. Las semillas no llevan ninguno: hasta su primer enlace, la pista de una semilla se marca por el movimiento y la superposición.
  en solitario, incluso ante rivales marcados con apariencia.
- **La ambigüedad no se confirma.** Los pares se toman mediante puntuación descendente y luego se realiza un seguimiento de la creación.
  orden, luego orden candidata, como antes. Un par dentro de `ambiguity_margin` (predeterminado 0.1) de un
  rival: otro candidato que su candidato podría seguir, u otro candidato al que podría unirse,
  ni vinculado todavía en este cuadro - no está vinculado: la pista se mueve por inercia, dentro de `max_gap`, y el
  candidato, a menos que otro par lo vincule, se retiene y no comienza ninguna pista, por lo que un doble
  La detección de un coche aparcado deja intacta su única pista. Cuenta en `detections_unlinked`. un
  El candidato que no tiene ninguna pista puntuada comienza una pista como antes.
- **Grabado.** El `algorithm` del origen es `greedy_gated_v1` y sus parámetros llevan todos
  valor de puerta, por lo que la identificación de una pista cambia con cualquiera de ellos; la identificación de una caja no. Un nombre de origen
  `greedy_iou_v1` o `greedy_gated_v1` contra parámetros que seleccionan la otra regla es
  `PROPOSAL_MISMATCH`.

El protocolo de evaluación es `tests/kernel/test_tracking_gating.py`: dos coches cruzando a seis píxeles
un marco, que la regla de superposición intercambia (dos cambios de identidad contra las identidades verdaderas) y
la puerta no; dos parecidos superpuestos que intercambian lugares, diferenciados sólo por sus
incrustaciones; coches que nunca se cruzan, unidos por igual por ambas reglas; y una caja igualmente cerca de dos
pistas, o una pista igualmente cerca de dos cajas, que la puerta deja sin vincular; y un auto estacionado
detectado dos veces en un cuadro, lo que mantiene una pista. Los valores predeterminados
están clavados allí.

### Cuadros ocluidos y faltantes dentro de una pista

Una ejecución cerrada con listas `AssociationGating.occlusion_coverage` configuradas (un recurso compartido en `(0, 1]`), al lado
`frames` de cada pista propuesta, las apariciones en las que no estaba vinculado a nada como `gaps`. Cada cuadro
se encuentra en uno de tres estados:

- **visible** - una detección: una entrada `frames`, con su `geometry` y `annotation_id`.
- **ocluido**: una entrada `gaps` cuyo cuadro `predicted` es donde se produce el movimiento de velocidad constante de la pista.
  lo coloca. Se ocluye sólo cuando la pista lleva una velocidad, al menos dos observaciones en
  su `motion_window` (una semilla cuenta como una), y se mantiene allí una detección, de cualquier clase solicitada,
  dentro del activo, entre los `MAX_DETECTIONS_PER_FRAME` del marco más seguros, después de duplicados
  se fusionan y no se retienen como ambiguos: cubre al menos `occlusion_coverage` de ese
  cuadro previsto.
- **faltante** - una entrada `gaps` sin ningún cuadro: nada explica la ausencia.

Las reglas:

- **Delimitado y cerrado.** Se enumera un espacio solo entre dos fotogramas visibles de la misma pista, o
  entre su semilla y su primer cuadro, y solo cuando la pista se vinculó nuevamente dentro de `max_gap`
  posiciones. Una pista que nunca reaparece no muestra ningún espacio al final; uno que reaparece más tarde que
  `max_gap` es una pista nueva, exactamente como sin la opción. Las posiciones que la fuente no ocupa son
  nunca listado.
- **Nunca una etiqueta.** Un espacio no tiene `geometry` ni `annotation_id`. `accept_proposals` escribe y
  observa solo `frames`: sin anotaciones, observaciones o marcas de progreso para un marco de espacio, y
  `annotations_written` solo cuenta cajas. Un cuadro previsto nunca se almacena, exporta ni cuenta.
- **Parte de la propuesta.** Los espacios se pliegan en el id de la pista, por lo que una edición, agregada o
  la brecha eliminada es `PROPOSAL_MISMATCH`, al igual que una brecha que los parámetros del origen no enumeran, una brecha
  más ancho que `max_gap`, o uno en, después del último de, o (sin sembrar) antes del primero de los visibles
  marcos. Un espacio cuyo estado y cuadro `predicted` no estén de acuerdo se rechaza cuando se lee la propuesta.
- **Desactivado de forma predeterminada.** Sin la opción, la carga útil, el origen, las propuestas y cada identificación son
los de una ejecución realizada antes de que existiera, y enumerar los espacios vacíos nunca cambia un vínculo.
- **Superficies.** REST y MCP aún no llevan `gaps`: sus formas propuestas prohíben claves desconocidas.
  por lo que una clave `gaps` que se les envía es un error de validación (un 422 o un error de herramienta MCP) y una propuesta
  enviado sin sus espacios es `PROPOSAL_MISMATCH`. La CLI lee un archivo de propuestas como el núcleo.
  `TrackProposal`, por lo que lleva `gaps` y acepta una propuesta con espacios cuyo origen los enumera.

Los accesorios son `tests/kernel/test_tracking_gaps.py` (un automóvil que pasa detrás de un camión estacionado mantiene
su rastro, una semilla continuó a través de una oclusión, una brecha más allá de `max_gap`, una costa trasera) y
`tests/inference/test_track_gaps.py` (la aceptación almacena exactamente los cuadros de ejecución solo visibles).

### Reidentificar un objeto que reaparece

Un objeto oculto durante más de `max_gap` regresa como una segunda pista propuesta.
`reidentify(proposals, gates, *, appearance=None, reviewed=frozenset())` (solo kernel; sin REST,
La superficie CLI o MCP todavía lo lleva) es un paso explícito que una persona que llama ejecuta sobre un `TrackProposalSet`:
dice, para una pista que comienza más tarde, qué pista anterior puede continuar. Nada lo ejecuta
implícitamente, y la carga útil, el origen, las propuestas y los identificadores de una ejecución son los mismos, ya sea que se realice o no.
llamado.

- **Delimitado y cerrado.** Una pista se pierde en su último fotograma y comienza en el primero, o en su
  semilla cuando continúa una; una semilla se encuentra antes de cada cuadro de su ejecución, por lo que una pista sembrada es
  nunca reaparece, y su semilla cuenta para su velocidad cuando se pierde. un candidato
  es una pista anterior de la misma clase perdida en la mayoría de las posiciones `ReidentificationGates.max_gap`
  (30 por defecto, como máximo 300) antes de que comience la pista posterior; `gap` son las posiciones entre y
  `position` y `reappeared_at` son donde comienza la pista posterior. El cuadro de la pista anterior es
  predicho allí a la velocidad constante de sus últimas observaciones `motion_window`; el movimiento
  La puntuación es `1 - distance / (max_centre_distance * size)` (tamaños de caja predeterminados 2.0), y más
  el centro es rechazado. Cuando `appearance`, un mapa desde `annotation_id` de un marco propuesto a un
  incrustación, mantiene el último fotograma de la pista anterior y el primero de la última, su coseno
  la similitud debe alcanzar VSPACEHOLDER8END (predeterminado 0.7) y la puntuación es
  `(1 - appearance_weight) * motion + appearance_weight * similarity`. Una puntuación inferior a `min_score`
  (predeterminado 0,5) no es candidato.
- **Se ofrece sólo cuando gana claramente.** Un par se ofrece sólo cuando su puntuación supera cada
  rival: otro par que comparte su trayectoria anterior o posterior, siempre que el otro par de ese rival
  Se produce un seguimiento, por más de `margin` (predeterminado 0,1; un avance de exactamente el margen, o un avance exacto).
  empate en el margen 0, está dentro del mismo). Un par cuyos dos lados no llevan ambos un incrustado, o ambos
  falta uno, nunca se ofrece, y su puntaje nunca se compara con el de otro: tiene todos los
  rival que tiene para revisión. El rival excusado es el mismo objeto perdido dos veces: un rival no es
  cuenta cuando se mantiene la oferta de su tema como continuación o predecesor de este par, por lo que un
  un objeto perdido dos veces se ofrece enlace por enlace, y una oferta que se salta una pista ofrecida entre sus
  dos se caen. Cada pista se ofrece como máximo una vez en cada sentido.
- **La ambigüedad se mantiene, nunca se resuelve.** Una pista posterior con un candidato cuyo anterior
  el seguimiento de ninguna oferta recibida es `ambiguous` y enumera a todos los candidatos, los mejores primero; una pista anterior
  mantenido de esa manera tampoco se ofrece a ningún seguimiento posterior.
- **Nunca una combinación.** Cada respuesta, un `Reidentification`, nombra la pista posterior, su estado y
sus candidatos, el ofrecido primero y el resto mejor primero, cada uno con la ocurrencia que fue
  perdido en, la brecha, y su movimiento, apariencia y puntajes totales. No cambia ninguna propuesta, pista,
  anotación o identificación. `unambiguous` ofrece un candidato; `extends_reviewed` ofrece uno que
  extender una pista revisada, una que continúa una semilla o una cuya identificación está en `reviewed`, la
  propuestas ya aceptadas, cosa que sólo hace una persona. Dos pistas revisadas nunca son
  candidatos entre sí, y se realiza una oferta que uniría a dos a través de una cadena de ofertas.
  como `ambiguous`. `needs_review` es verdadero para todos los estados excepto para `unambiguous`.
- **Rechazada.** Una propuesta no propuesta contra el origen del conjunto es `PROPOSAL_MISMATCH`, y un conjunto
  de más de `MAX_REIDENTIFICATION_TRACKS` (1000) pistas es `INVALID_SEQUENCE_RANGE`. un
  `reviewed` ID que el conjunto no propone, o una incrustación codificada por ningún marco propuesto, o vacío,
  no finito, de longitud cero o de otra dimensión que los demás, es un `ValueError`.

El protocolo de evaluación es `tests/kernel/test_tracking_reidentification.py`.
`measure_reidentification(proposals, answers, truth)` califica las respuestas según la verdad de cada propuesta
objeto, leyendo pistas como lo hace `reidentify`: `reappearances` (pistas consecutivas de un objeto,
el último que comienza después de que se pierde el anterior), `recovered` (ofrece unir dos pistas de una
objeto), `false_merges` (ofrece unir dos objetos) y `held_for_review` (respuestas ambiguas),
con `identity_recovery` la proporción de los dos primeros. La verdad falta una propuesta, o una respuesta.
nombrar una pista que el conjunto no propone es `ValueError`. Los fijos son un coche escondido durante diez
marcos, dos autos escondidos juntos en carriles separados, un auto reapareciendo a medio camino entre dos estacionados
dobles (retenidos para revisión solo por movimiento, recuperados con incrustaciones) y un automóvil diferente
conducir donde se predice uno oculto, rechazado en apariencia, retenido para revisión cuando solo
el automóvil oculto lleva una incrustación y cuenta como una fusión falsa solo por movimiento, razón por la cual
Vale la pena proporcionar evidencia de apariencia.

### Descubriendo nuevos objetos y pistas perdidas

`discover(proposals, parameters, *, eligible=None, reviewed=frozenset(), reidentifications=(),
existing=(), frame_size=None)` (solo kernel; ninguna superficie REST, CLI o MCP lo incluye todavía) es un
Paso explícito: una persona que llama ejecuta un `TrackProposalSet`, en las posiciones que denomina `eligible`
(una colección de números enteros, cada uno en el rango del origen, se repite contadas una vez, como máximo
`MAX_DISCOVERY_POSITIONS`, 300; `None` nombra cada posición del rango, por lo que una fuente con
las posiciones que faltan nombra las que ocupa). Sólo se leen las posiciones alcanzadas por la carrera: a
El candidato comienza y se encuentra una pérdida, antes de `stopped_at` o hasta el final del rango. con
`eligible=None`, cada objeto visible al inicio del rango es un candidato a nuevo objeto a menos que
La semilla lo continúa o su caja se suministra en `existing`. Nada lo ejecuta implícitamente, y la carga útil, el origen, las propuestas y los identificadores de una ejecución son los mismos, ya sea que se realice o no.
llamado. Su respuesta, `TrackDiscovery`, no cambia ninguna propuesta, pista, anotación o identificación.

- **Candidatos a nuevos objetos.** Una pista cuyo primer fotograma visible esté en una posición elegible es una
  candidato a menos que algo conocido lo explique: continúa una semilla, su id está en `reviewed`
  (las propuestas ya aceptadas), o una respuesta de reidentificación de cualquier estado, ambiguas
  incluido: lo nombra como reapareciendo. Un candidato nombra su propuesta, su primer fotograma
  ocurrencia y posición, y la caja que el detector encontró allí. Su `identity` es
  `new_object_identity(source_id, label_class, first_annotation_id)`, un UUIDv5: una caja propuesta
  La identificación de la anotación no depende del rango o de los parámetros de asociación, por lo que dos ejecuciones de una
  trabajo y modelo primero ven el objeto en el mismo cuadro y lo nombran igual, y dos objetos nunca
  por igual. La identificación de la anotación se deriva del trabajo, la versión del esquema, la conexión, el modelo y el mensaje, por lo que
  la identidad es estable dentro de un solo trabajo y modelo; otro trabajo o modelo nombra el mismo objeto de nuevo.
- **Los duplicados se bloquean, nunca se descartan.** Un candidato cuya primera casilla se superponga, al menos
  `DiscoveryParameters.duplicate_iou` (predeterminado 0.7), una caja de la misma clase al mismo
posición: un cuadro almacenado con los nombres de la persona que llama en `existing` (como máximo `MAX_DISCOVERY_EXISTING`,
  10000; uno en una posición en la que ningún candidato comienza, dentro del rango o no, se ignora), otro
  fotograma visible de la pista propuesta, o un fotograma visible de un candidato mantenido ante ella, es
  listado en `duplicates` con el cuadro que más se superpone (`existing`, `track` o `candidate`, su
  id y la superposición; la identificación inferior en una corbata). Los candidatos se clasifican por posición, luego por el recorrido más largo,
  el primer cuadro más seguro y la identificación de la propuesta, por lo que el orden del conjunto no cambia nada. un
  La semilla se encuentra antes de cada cuadro de su ejecución, por lo que ningún candidato puede repetir uno.
- **Pistas perdidas, nunca extendidas.** Una pista se pierde cuando una posición elegible después de su último fotograma
  se encuentra dentro de la ejecución (antes de `stopped_at`, o hasta el final del rango); `lost_position` es el
  primero. Su `reason` es, en este orden: `reidentified` cuando se ofrece una respuesta, no ambigua, en
  `reidentifications` lo nombra como candidato perdido (`explained_by` la pista posterior);
  `left_frame_edge` cuando se proporciona `frame_size` y su último cuadro se encuentra dentro de `edge_margin`
(por defecto 0,02 del ancho o alto del marco) de un borde a través del cual se realizaba su movimiento
  (estrictamente hacia afuera: una caja quieta o que se mueve a lo largo del borde no salió);
  `occluded` cuando una pista de otra clase tiene un cuadro visible en `lost_position` cubriendo
  `occlusion_coverage` (predeterminado 0.5) de donde la velocidad constante de su último `motion_window`
  (predeterminado 2) observaciones, una semilla incluida, la coloca (`explained_by` la que cubre más, la
  menor id en un empate, cualquiera que sea el orden del conjunto); de lo contrario `unexplained`. Una caja de su propia clase allí.
  No hay ningún oclusor: es el objeto todavía a la vista bajo otra pista, un cambio de identidad y el
  la pérdida permanece `unexplained`. Una pista perdida nombra su
  último fotograma visible y la posición en la que se perdió, y no lleva ningún cuadro, predicción o
  identificación de anotación para él o cualquier cosa posterior, por lo que no se puede aceptar nada más allá de una pérdida. Una pista vista
  hasta que no se pierda la última posición de la carrera, o sin ninguna posición elegible después de ella.
- **Rechazada.** Una propuesta no propuesta contra el origen del conjunto es `PROPOSAL_MISMATCH`. un conjunto de
  más de `MAX_DISCOVERY_TRACKS` (1000) pistas o proponer una identificación de pista dos veces, demasiadas almacenadas
cuadros, un `reviewed` que no es un conjunto, o un `eligible` que no es una colección de números enteros
  (un bool, float o string no lo es), está vacío, sobredimensionado o fuera de rango.
  `INVALID_SEQUENCE_RANGE`. Una identificación `reviewed` o una reidentificación que nombra una pista que hace el conjunto
  no proponer, una reidentificación nombrando su propia pista como la candidata perdida, o un `frame_size`
  que no es un ancho y alto positivos finitos, es un `ValueError`.

El protocolo de evaluación es `tests/kernel/test_tracking_discovery.py`: dos autos llegan juntos
(dos identidades, la misma en otro rango y otros parámetros de asociación), se detectó un automóvil
dos veces en una casilla (cerrada contra su pista), dos candidatos de una casilla (cuanto más larga, más
confiado, mantenido), una caja almacenada en la misma posición (cerrada) y en otra posición, clase o
superposición (no), un automóvil escondido detrás de una pared (perdido como `unexplained` o `reidentified` cuando
reidentificación ofrece su continuación), un automóvil que sale de cada uno de los cuatro bordes
(`left_frame_edge`) pero ninguno está quieto o moviéndose a lo largo de un borde, un automóvil que ingresa a un estacionamiento estacionado
camión (`occluded`, el camión llamado cualquiera que sea el pedido) pero no en un automóvil estacionado o en un automóvil que
aparece donde se perdió (`unexplained`), una ejecución se detuvo antes de detecciones posteriores (no se leyó nada)
pasado), la clasificación se verificó en cada orden de cuatro pistas, y cada casilla tiene un nombre de respuesta
comparado con el del detector.

### Evaluación de la identidad de seguimiento

`score_tracking(truth, predicted)` (solo kernel; ninguna superficie REST, CLI o MCP lo incluye) puntuaciones
pistas predichas contra pistas reales sobre una secuencia y una clase de cajas, siguiendo
las definiciones de la referencia [TrackEval](https://github.com/JonathonLuiten/TrackEval)
implementación. Una pista a cada lado es un `EvaluatedTrack`: una cadena `id` y su
`TrackedBox`es, un número entero `position` y un cuadro alineado con el eje, ascendente por posición, uno por
posición. `evaluated_tracks(proposals, label_class=...)` convierte las pistas de una clase de un
`TrackProposalSet` en pistas previstas, codificadas por ID de propuesta y que contienen solo fotogramas visibles: un
El cuadro previsto de la brecha ocluida nunca se puntúa. `label_class` puede omitirse solo cuando el conjunto
tiene como máximo una clase; una clase que el conjunto no contiene no proporciona pistas. La respuesta es una
Valor `TrackingScore`; no se lee ni se escribe nada en un espacio de trabajo.

- **Protocolo.** La similitud es el IoU del cuadro, calculado como lo hace TrackEval desde las esquinas de los cuadros, por lo que
  permanece entre 0 y 1 y una casilla que coincide consigo misma obtiene exactamente 1; un pagaré cuya unión no es
  mayor que el épsilon de la máquina es 0. Sólo se puntúan las posiciones en algunas posiciones de la pista; una posición tampoco
  El lado sostiene no cambia nada, como en TrackEval. Las respuestas dependen sólo de identificadores y casillas, nunca del
  El orden en que se dan las pistas.
- **Cambios de identidad y fragmentaciones (CLEAR).** Cada posición es igualada por el húngaro
  método sobre pares con IoU al menos `MATCH_IOU_THRESHOLD` (0.5), prefiriendo el par que
  continúa el partido de la posición anterior. Una pista verdadera que coincide con otra identificación prevista distinta a la suya.
  El último partido, aunque haya sido hace mucho tiempo, es un cambio de identidad. Una fragmentación es una verdadera pista igualada.
  nuevamente tras una posición en la que quedó inigualable, contabilizada tras su primer partido. Como en TrackEval,
  una posición en la que un lado no tiene ninguna caja ni coincide ni interrumpe un partido.
  `mean_matched_iou` es el IoU medio de estas coincidencias.
- **IDF1, IDP, IDR.** Las pistas completas coinciden una a una para maximizar IDTP, las casillas coinciden
el par se mantiene en la misma posición con un IoU de al menos 0,5; IDFN e IDFP son lo verdadero y lo predicho
  cajas fuera de él, y `IDF1 = IDTP / (IDTP + (IDFP + IDFN) / 2)`.
- **HOTA.** Cada posición coincide una vez, maximizando la alineación global del par multiplicada por su IoU.
  En cada alfa en `HOTA_ALPHAS` (0,05 a 0,95 en pasos de 0,05), una coincidencia cuenta cuando su IoU
  alcanza alfa: `DetA = TP / (TP + FN + FP)`, `AssA` la media sobre coincidencias del par coincidente
  `TPA / (TPA + FNA + FPA)`, `LocA` el IoU medio de las coincidencias y `HOTA = sqrt(DetA * AssA)`.
  `by_alpha` contiene cada alfa; `hota`, `detection_accuracy`, `association_accuracy` y
  `localization_accuracy` son los medios sobre alfa.
- **Por posición.** `frames` enumera cada posición puntuada: las casillas de cada lado, CLEAR
  coincidencias, los interruptores allí y su IoU medio.
- **Lados vacíos.** Como en TrackEval, sin casillas en un lado IDF1, IDP, IDR, HOTA, DetA y AssA
  son 0 y LocA es 1, incluso cuando ambos lados están vacíos; los IoU medios son `None` donde nada
  coincidentes, donde el MOTP de TrackEval informaría 0.
- **Rechazado.** Un cuadro que no es un rectángulo finito: un `bool` o una cadena para un número, un flotante
posición, un valor no finito o un lado que no es positivo: una identificación vacía o demasiado larga, una
  la pista vacía y las casillas fuera de posición son errores de validación. Dos pistas de un lado
  compartir una identificación es `ValueError`. `INVALID_SEQUENCE_RANGE` rechaza una casilla más allá de lo medible
  rango: una coordenada de esquina cuya magnitud excede `MAX_BOX_COORDINATE` (1e7 píxeles), o un lado,
  medido entre las esquinas, más corto que `MIN_BOX_SIDE` (1e-6 píxeles), por lo que un cuadro demasiado pequeño para
  sobrevivir a sus propias coordenadas se desborda hacia un rechazo en lugar de un IoU cero o desbordado - más
  que `MAX_EVALUATED_TRACKS` (50) rastrea un lado, que también limita un lado a 50 cajas a la vez
  posición y más de `MAX_TRACKING_OCCURRENCES` (300) posiciones en ambos lados.
  `evaluated_tracks` rechaza con `INVALID_SEQUENCE_RANGE` un conjunto de varias clases sin
  `label_class`, dos propuestas que comparten una identificación y un cuadro propuesto o seguimiento de la evaluación no pueden
  tomar.

El protocolo de evaluación es `tests/kernel/test_tracking_metrics.py`. Cada medida se comprueba
pistas de juguete con valores derivados manualmente: seguimiento perfecto, un solo interruptor, fragmentación, un error
objeto, una pista falsa positiva, identidades intercambiadas en un cruce, una brecha de oclusión, reaparición
bajo una nueva identificación, un nuevo objeto, y en escenas aleatorias sembradas contra un independiente
Reimplementación del código de TrackEval que coincide por fuerza bruta. Accesorios sintéticos sembrados para
Oclusión, cruce, reaparición y un nuevo objeto fijan las puntuaciones de la superposición y la puerta.
líneas de base de asociación y muestran que `reidentify` recupera la identidad tras un largo intervalo de cambio.

Limitaciones y casos de fallo:

- **Sólo sintético.** Los aparatos son cajas generadas con jitter sembrado; no hay puntaje aquí es un
  reclamo sobre cualquier detector, rastreador o video real.
- **Empates.** Cuando varias coincidencias obtienen exactamente el mismo puntaje, se establece una regla fija sobre el orden de identificación de las pistas.
  elige uno, donde TrackEval deja la elección a su solucionador: en entradas exactamente vinculadas, como
  casillas idénticas, las dos pueden informar partidos diferentes, con la misma puntuación y, por lo tanto, cambios diferentes
  cuenta.
- **Alcance.** Una clase y una secuencia a la vez, solo cuadros: sin máscaras, sin reconocimiento de clase o
  Promedio de secuencias múltiples, sin multitudes ni regiones distractoras, y ninguno de los propios puntos de referencia.
  preprocesamiento. Las puntuaciones de varias secuencias no se combinan.
- **Costo.** La coincidencia es Python puro, cúbica en las casillas que coincide a la vez y se divide en
  grupos independientes de cajas superpuestas. La tapa de pista presenta el peor de los casos: con 50 pistas por día
  lado en más de 300 posiciones, una escena donde cada cuadro se superpone entre sí en cada posición puntuada
  en 4,1 a 4,9 segundos y uno donde las identidades se asignan al azar en aproximadamente 0,5 segundos,
  medido en un escritorio x86-64 con CPython 3.13. Segundos, no milisegundos.

### Ejemplos positivos y negativos

`ExampleService.select(job_id, source_id, label_class, positives=None, negatives=())` (núcleo
solamente; ninguna superficie REST, CLI o MCP lo incluye todavía) devuelve los ejemplos de una clase en una
fuente de secuencia como `ExampleSet`. Cada ejemplo lleva su polaridad, clase, geometría, fuente,
ocurrencia, posición, activo, versión del esquema y `revision`. La llamada lee el trabajo, su
progreso, las ocurrencias, las anotaciones y la versión fijada de una instantánea y
no escribe nada: no hay etiqueta, progreso o movimientos `touched_at`.

- **Un positivo es un fotograma clave de la clase.** Con `positives=None` el conjunto es exhaustivo: cada
  anotación de la clase en una ocurrencia que el trabajo juzga, por el
  [reglas de fotogramas clave](#keyframes-a-judged-annotation-at-an-occurrence); marcos que el trabajo no puede ofrecer
  se omiten. Los positivos nombrados (`PositiveExampleRef(occurrence_id, annotation_id)`) se rechazan
  en lugar de omitirlo, con los rechazos de fotogramas clave, y `KEYFRAME_CLASS_MISMATCH` para otra clase.
  Su revisión es la de la anotación.
- **Un negativo se afirma, nunca se infiere.** Un marco sin etiqueta de la clase, un revisado-vacío
  Marco incluido, no es negativo. Sólo un `NegativeExample(occurrence_id, geometry)` la persona que llama
  Los nombres son uno: una región en la que no se encuentra el objeto de la clase, o el marco completo cuando `geometry` es
  `None`. Debe estar en un marco que el trabajo juzgó (`ASSET_NOT_JUDGED`, `ASSET_NOT_WRITABLE`,
  `ASSET_NOT_IN_JOB`), de la fuente denominada (`KEYFRAME_SOURCE_MISMATCH`), con una geometría la
  la clase declara (`DISALLOWED_GEOMETRY`; una etiqueta de clasificación es `INVALID_ANNOTATION`) que
  se superpone a su activo (`ANNOTATION_GEOMETRY_OUT_OF_BOUNDS`). Un negativo completo sobre un activo
llevar una etiqueta de la clase, o una región igual a la geometría de dicha etiqueta, es
  `NEGATIVE_EXAMPLE_CONTRADICTED`; una región que solo se superpone a una etiqueta no se juzga. su
  La revisión es un sha256 de la polaridad, clase, versión fijada y geometría, por lo que nunca es igual
  un positivo.
- **Determinista.** Los aspectos positivos y negativos vienen en orden de posición, luego por ocurrencia y
  clave (la identificación de la anotación para un positivo, la revisión para un negativo). Un ejemplo repetido cuenta
  una vez y el orden en que la persona que llamó los nombró no importa, por lo que la misma evidencia siempre da
  el mismo conjunto y el mismo conjunto `revision`. Una clase que la versión fijada no declara es
  `LABEL_CLASS_NOT_IN_SCHEMA`.

**Las ediciones y eliminaciones se detectan, no se siguen.** `ExampleService.verify(examples)` lee el
retuvo la evidencia del conjunto nuevamente a partir de una instantánea y devuelve un `ExampleCheck` cuya lista `changes`,
en orden de posición, cada ejemplar que se movió; `current` es verdadero cuando no hay ninguno:

| Amable | Significado |
| --- | --- |
| `edited` | La anotación de un positivo ahora tiene otra revisión, incluido un cambio de clase; La revisión de un negativo cambió con la versión fijada. |
| `deleted` | La anotación positiva, o cualquier ocurrencia de cualquier tipo, desaparece. |
| `withdrawn` | El marco ya no se juzga en el trabajo, o la versión fijada ya no admite la clase o la geometría del negativo. |
| `contradicted` | Una etiqueta de la clase ahora cubre un negativo ya que `select` lo rechazaría. |
| `added` | Una anotación juzgada de la clase no se cumplió en un conjunto exhaustivo. Un conjunto de positivos nombrados no informa ninguno. |

Una etiqueta eliminada y dibujada nuevamente con el mismo contenido es `deleted` más, para un conjunto exhaustivo,
`added`: la identificación de la anotación es parte de la identidad de un positivo. `verify` informes y cambios
nada; rechazar o recalcular lo que se construyó a partir de un conjunto obsoleto es de quien llama.

### Bancos de ejemplo de clase

`ExampleBankService` (solo SDK y kernel; aún no hay superficie REST, CLI o MCP) mantiene los ejemplos
La persona eligió mantener un banco por `(project, schema_version, class)` en el espacio de trabajo.
([la decisión](architecture/decisions/a-class-example-bank-holds-references-never-copies.md)).
Un cambio de esquema nunca transfiere entradas y los bancos de otras clases, versiones y proyectos
nunca mezclar.

- **Solo referencias.** Una entrada positiva tiene forma de `PositiveExampleRef`: anotación, ocurrencia y
  la revisión de la anotación, más el hash del contenido del activo y, cuando se proporciona `embedding_model` y
  la tienda posee una, la clave y el modelo de identidad de la inserción de la región. Una negativa es explícita.
  únicamente, codificado como arriba por ocurrencia y revisión negativa. Los vectores permanecen en el almacén de incrustación.
- **Elegible.** El activo del marco debe ser uno que haya sido confirmado por una persona y a quien nadie haya escrito desde (el
  regla de incrustación); se excluye un marco que contiene cualquier trabajo `pre_labeled`, al igual que un marco no evaluado u omitido
  uno: `EXAMPLE_NOT_ELIGIBLE`, que también cubre una anotación de otra clase o versión de esquema.
  Un negativo sigue las reglas `select` anteriores.
- **Uno por anotación.** Una anotación ya acumulada a través de otra ocurrencia de su activo se considera
  omitida, y una anotación rastreada se acumula solo en el momento en que su pista la observa en
  (`ANNOTATION_NOT_AT_OCCURRENCE` en caso contrario).
- **Límite conocido.** La contradicción negativa es la de `select`: geometría exactamente igual, o cualquier etiqueta de
  la clase para un negativo de fotograma completo, cualquiera que sea su versión de esquema. Una caja movida por un pelo o
Se acepta lo contenido en un objeto etiquetado.
- **Límites.** `MAX_BANK_POSITIVES` y `MAX_BANK_NEGATIVES`, 50 cada uno por clase. Un complemento que
  el pase uno se rechaza por completo con `CLASS_EXAMPLE_BANK_FULL`; no se desaloja nada. Un ejemplo ya
  retenido se omite, por lo que agregarlo nuevamente mantiene la revisión. Las comprobaciones y escrituras ocurren bajo la escritura.
  lock, por lo que dos adiciones en el límite no pueden tener éxito.
- **Revisión.** Un sha256 sobre el alcance y, por polaridad, la fuente de cada entrada, ocurrencia,
  ID de anotación (vacío para un negativo), revisión, hash de activo y clave de incrustación, ordenados por ID de fuente,
  posición, identificación de ocurrencia, luego identificación de anotación o revisión negativa. No hay ningún reloj ni aleatoriedad en él.
- **Las ediciones se informan, no se siguen.** `check` enumera cada entrada que es `edited`, `deleted`,
  `withdrawn` o `contradicted` (los tipos anteriores; un marco cuyo hash de activo o contenido cambió es
  `edited`, y la procedencia de una etiqueta por sí sola no cambia nada); `bank` devuelve las entradas como almacenadas, obsoletas o
  no; it, `check` y `snapshot` rechazan un proyecto, versión de esquema o clase desconocidos. `snapshot` devuelve el `ExampleBank` congelado solo cuando ninguno está obsoleto y, de lo contrario, genera
`EXAMPLE_BANK_STALE`. `remove` es la única forma en que sale una entrada y actualizar un positivo editado
  es un `remove` y luego un `add`.

### Sugerir objetos a partir de ejemplos de clases.

Puntajes de `ExampleSuggestionService.suggest` (solo SDK y kernel; aún no hay superficie REST, CLI o MCP)
el candidato coloca un detector encontrado en un activo contra un banco de clase
([la decisión](architecture/decisions/examples-re-rank-and-gate-a-detectors-candidates.md)). el
detector localiza; el banco decide qué candidatos se conservan y en qué orden. Nada es
escrito: la respuesta son valores y una sugerencia se convierte en una etiqueta solo a través de `ProposalService.accept`.

- **La llamada.** El `origin` contra el que se realizaron los candidatos del detector (nombra el activo y el
  versión del esquema y los identificadores de las propuestas devueltas se derivan de ella), un `ExampleBank` congelado
  instantánea, las geometrías candidatas, un `min_score` requerido, el `EmbeddingModel` y
  `RegionExtraction` los aspectos positivos del banco estaban integrados y un `EmbeddingProvider`. eso
  relee el banco y genera `EXAMPLE_BANK_STALE` cuando se mueve la evidencia de una entrada o el banco es
  Ya no es la de la instantánea.
- **Mismo modelo, misma regla o rechazado.** La identificación del modelo registrado de cada positivo, la revisión y
  el hash de preprocesamiento debe ser igual a `model` y su clave debe ser la que produce `extraction`;
  de lo contrario, `EXAMPLE_MODEL_MISMATCH` se genera antes de incrustar algo. Los vectores bancarios nunca son
  reintegrado. Un banco que no tiene una participación positiva se niega a
  `EXAMPLE_BANK_NOT_EMBEDDED`.
- **Candidatos.** Como máximo `MAXIMUM_SUGGESTION_CANDIDATES` (100) por llamada, de lo contrario
  `SUGGESTION_CANDIDATES_EXCEEDED`. Una geometría repetida, una forma que la clase no admite en el
  esquema fijado, una región fuera del activo y una sin píxeles para recortar se descartan y
contado. El resto lo recorta `region_crop` en `extraction` y lo incrusta en una solicitud;
  no se almacena nada.
- **La puntuación** es `max_positive_cosine_less_negative_excess`: `p` es el coseno mayor
  similitud con un positivo bancarizado y `n` la mayor con un negativo bancarizado que tenga una región. el
  la puntuación es `p` sin tal negativo; de lo contrario, `p - max(0, n - p)`, sujeta a `[0, 1]` y redondeada a
  seis decimales. **Es una similitud, no una probabilidad, y no está calibrada.** No hay
  Umbral predeterminado: un candidato con una puntuación inferior a `min_score` se descarta y se cuenta. Un cuadro completo
  negativo no tiene región y se cuenta, no se usa.
- **Clasificación** es la puntuación descendente, luego la parte superior e izquierda de la ventana de recorte de la región, luego la
  hash de su geometría. No se lee ningún reloj ni aleatoriedad, por lo que las mismas entradas dan el mismo orden.
- **Nunca sus propios ejemplos.** Un asiento bancario, de cualquier polaridad, sobre el activo que se califica o cuyo
  El activo tiene el contenido del origen. El hash se mantiene fuera de la comparación por construcción y se cuenta en
  `entries_excluded_same_asset`; de lo contrario, un activo etiquetado coincidiría con su propia etiqueta en aproximadamente 1,0.
Cuando eso no deja ningún resultado positivo, la llamada se rechaza con `EXAMPLE_BANK_NOT_EMBEDDED`. Positivos sin
  La incrustación se omite y se cuenta en `positives_without_embedding`.
- **Un banco verificado.** El banco aprobado debe llevar la revisión de su propio contenido, y el almacenado
  El banco se lee nuevamente dentro de una instantánea leída y debe tener esa revisión, de lo contrario
  `EXAMPLE_BANK_STALE`; el banco almacenado es lo que se puntúa y registra. El vector de un positivo es
  lea después, por lo que un vector que desaparece en esa ventana es `EMBEDDING_NOT_FOUND` o
  `WORKSPACE_CORRUPT`, nunca un salto silencioso. Un vector de otra dimensión distinta a la del banco es
  `EXAMPLE_MODEL_MISMATCH`.
- **Solo forma.** Un candidato se filtra por su forma en comparación con la clase fijada. recuento de puntos clave,
  El esqueleto y los atributos no están verificados, por lo que aún se puede rechazar la aceptación de una sugerencia.
- **Procedencia.** Se acepta como sugerencia una etiqueta de modelo ordinario cuyo `confidence` es el banco
  puntuación y cuyo origen es el del detector. Los pisos del origen reducen los puntajes del propio detector, por lo que
  no se le aplican: cada sugerencia lleva `scoring` (la regla de puntuación y `min_score`),
que es parte de su identificación. `accept` lo guarda en ese `min_score` y la etiqueta lo registra como
  `inference.minimum_confidence` y en su `derivation` con el nombre de la regla. La revisión bancaria y
  El modelo de incrustación se encuentra únicamente en el registro de sugerencias, no en la etiqueta. Aceptando tanto el
  la propia propuesta del detector y la sugerencia para la misma geometría escribe el cuadro dos veces, ya que la confianza es parte del id; el
  la persona que llama elige uno. Lo mismo ocurre con la aceptación de `reviewed` de una sugerencia hecha nuevamente bajo otra
  `min_score`, en cuanto a la propuesta de un detector hecha nuevamente debajo de otro piso.
- **El registro** (`ExampleSuggestions`) contiene el nombre de la agregación, `min_score`, la revisión del banco,
  la identidad del modelo, el hash de extracción, los recuentos (candidatos, cada descarte, incrustados, a continuación
  `min_score`, mantenido, positivos y negativos comparados) y, por sugerencia, los mejores positivos
  hash de ocurrencia, anotación y contenido de activos con su similitud y el mejor valor negativo
  similitud. `Proposal` de cada sugerencia lleva la puntuación como `confidence`.

### Refinar sugerencias a partir de correcciones

`SuggestionRefinementService.refine` aplica las decisiones de revisión explícitas de una persona a un banco de clase
e informa lo que hicieron con las sugerencias de los activos que usted nombre. Es solo kernel y SDK,
como el banco y la sugerencia sobre la que se basa.

- **Cuatro decisiones, nada inferido.** `confirmed` es un positivo confirmado por una persona, `negatives`
  un negativo explícito, y `withdrawn_positives` y `withdrawn_negatives` retiran cualquiera de ellos. un
  sugerencia rechazada no es negativa: descartar una propuesta no cambia nada, y una región
  se vuelve negativo solo cuando la persona que llama lo nombra como tal. La salida de un modelo nunca llega a ser
  evidencia, porque el banco sólo toma fotogramas confirmados, y no se escribe, edita ni anota ninguna anotación.
  eliminado.
- **Una transacción.** Las decisiones se aplican juntas, los retiros primero, por
  `ExampleBankService.revise`, que se rechaza en su totalidad si alguna decisión no es elegible, un límite
  se aprobaría, o el banco ya no es la instantánea que tiene la persona que llama (`EXAMPLE_BANK_STALE`).
  Cada positivo confirmado se integra primero según la regla de modelo y región del banco, reutilizando un
  vector almacenado.
- **Antes y después.** Los candidatos se califican según la instantánea y nuevamente según la versión revisada.
  banco. Por activo, el resultado enumera cada región que era `gained`, `lost` o `rescored`, con el
  puntuaciones; Se omiten las regiones sin cambios. Ambas puntuaciones son deterministas, por lo que el mismo banco,
Las decisiones y los candidatos dan el mismo refinamiento.
- **Una corrección mueve los otros activos.** Una entrada sobre el activo que se califica se mantiene fuera de su
  propia puntuación, por lo que una corrección cambia las sugerencias de los activos que pasa, no del activo que
  fue hecho en.
- **Límites.** Como máximo `MAXIMUM_REFINEMENT_CANDIDATES` (500) candidatos sobre todos los activos, cada activo
  también se mantiene en el límite de sugerencias (`SUGGESTION_CANDIDATES_EXCEEDED`). Si la segunda puntuación es
  rechazada, las decisiones siguen aplicándose; Lee el banco de nuevo.

## A través de HTTP

[API](api.md) son los cuatro métodos de este servicio, en el trabajo propietario del trabajo.

```
GET    /jobs/{id}/assets/{asset_id}/annotations     → 200 AnnotationPage
POST   /jobs/{id}/annotations   [AnnotationCreate]  → 201 AnnotationPage
PATCH  /jobs/{id}/annotations   [AnnotationUpdate]  → 200 AnnotationPage
DELETE /jobs/{id}/annotations?id=&id=               → 204
```

La eliminación masiva requiere **parámetros de consulta `id` repetidos** en lugar de una identificación por solicitud, y eso es
la regla del todo o nada que se muestra: tres BORRACIONES serían tres transacciones, por lo que una eliminación parcial
Se podría acceder al error a través de HTTP que el SDK se niega a permitir. Un cuerpo de solicitud en DELETE es
legal en OpenAPI 3.1 y eliminado por suficientes proxies como para que sea malo exigirlo.

`schema_version` no se encuentra en ningún cuerpo de solicitud. La versión fijada está estampada en cualquier cosa que esté
enviado, por lo que un campo que un cliente podría establecer y nunca observar sería una mentira; vuelve a la
respuesta. `asset_id` tampoco está presente en `AnnotationUpdate`: una anotación no puede pasar a otra
activo, y una solicitud que lo envía es rechazada.

**Un rechazo que se refiere a un elemento lleva `detail.index`**, la posición en la matriz que
cliente enviado. No se escribió nada y `LABEL_CLASS_NOT_IN_SCHEMA` por sí solo no puede decir cuál
de cuarenta cajas lo decía en serio. Ese índice es `VisionSetError.index`, establecido por este servicio en el camino.
fuera de su bucle por elemento y publicado por la API: es un hecho sobre la llamada, por lo que vive en
el núcleo en lugar de ser reconstruido en el límite.

Los modelos de cable vuelven a deletrear las geometrías en lugar de publicar las del dominio, y cada solicitud
El cuerpo se convierte a través de `to_domain()` dentro de un **validador de tiempo de análisis**. Eso no es decoración:
`provenance='model'` sin `model_ref`, una confianza fuera de [0, 1] y un cuadro de área cero son
rechazado por pydantic, y un `ValidationError` generado desde un cuerpo de ruta no es un
`VisionSetError` ni `RequestValidationError`: sin el validador, llega al comodín
controlador y responde **500** a una carga útil claramente mal formada.

## En el editor

`@visionset/annotator` refleja este contrato en TypeScript y lo refleja **exactamente**:
Campos `snake_case`, geometría anidada bajo su propia clave, puntos como pares `[x, y]`. no hay
capa de mapeo, deliberadamente: una segunda ortografía de veinte campos puede variar libremente, y un host
Pagaría la conversión quien la escribiera. ¿Qué vuelve de
`GET /jobs/{id}/assets/{asset_id}/annotations` es lo que toma el editor; lo que emite el editor es
qué aceptan `POST`/`PATCH`.

El anotador no puede leer los modelos pydantic y no debe depender de `@visionset/ui-core` en
todos: el contrato del editor es "sin HTTP, sin recuperación" y `@visionset/ui-core` es la interfaz de usuario del dominio
capa, que llega a los datos a través de un cliente que su host proporciona. Dependiendo de ello para llegar a un contrato
cambiaría la independencia del anotador por un tipo. Entonces el contrato viaja en bytes, la forma
`openapi.json` ya lo hace.
`tests/fixtures/wire_annotations.json` está escrito por `scripts/export_wire_fixtures.py` de
`AnnotationOut` en sí mismo, y dos puertas independientes lo mantienen en su lugar: una pytest mantiene el archivo
que coincide con la aplicación, y uno vitest mantiene TypeScript analizando el archivo. La interfaz de usuario (CI) frontal
El trabajo no instala Python y solo lee lo que está confirmado. Regenerar con:

```
uv run python scripts/export_wire_fixtures.py
```

**Dos vocabularios, una unión, y el editor conserva ambos.** `GeometryType` nombra nueve
geometrías porque eso es lo que declara `LabelClass` (ver [schemas](schemas.md)); `Geometry`
tiene una variante para cada una de las implementaciones del kernel, porque eso es lo que puede llevar una anotación. entonces
`parseGeometry` distingue una geometría declarada aparte de un error tipográfico: uno que el núcleo declara pero este
El editor de compilación no tiene ningún modelo para se rechaza en las propias palabras del núcleo (`UNSUPPORTED_GEOMETRY`), y el
El remedio es esperar una variante en lugar de arreglar a la persona que llama. `polyline` fue el ejemplo aquí hasta
#223 envió su variante y #342 su herramienta, y `mask` hasta que #1162 envió su variante: llegó el remedio, que es exactamente lo que la división predijo que sucedería.

El analizador es estricto con las claves desconocidas y con las que faltan. Eso no es quisquilloso: el editor
devuelve lo que se le dio, por lo que una clave que soltó silenciosamente sería un campo que el núcleo escribió y
el editor borró. **No** vuelve a verificar los límites: un cuadro de área cero y un polígono de dos puntos son
rechazado anteriormente, por los modelos que poseen la regla, y una segunda copia quedaría a la deriva.

## Límites que el editor mantiene a propósito

Éste es el comportamiento estable, comprobado de extremo a extremo por
`frontend/app/cycle/annotation-conformance.spec.ts`; cambiar uno es una decisión de producto, no una solución.

- **Teclado.** Se elige una clase con su dígito y `v` vuelve a seleccionar. La primera forma de un
  el marco necesita el puntero y una forma se mueve con el puntero; no hay forma de teclado para dibujar
  el primero o empujar a uno. Copiar, pegar, eliminar, deshacer, rehacer y reclasificar el objeto
  Todos los paneles son accesibles desde el teclado. `←` / `→` paso entre fotogramas, guardando primero y
  Los `‹` / `›` del cabezal del panel son botones enfocables que hacen lo mismo. Tab nunca queda atrapado: sale
  el lienzo, llega a las filas de clases, controles de objetos, deshacer, la galería y el paso a paso con un
  indicador de enfoque visible y vuelve a girar.
- **Eliminar una forma y excluir un marco son instantáneos.** Ninguno solicita confirmación; ambos son
  deshacer (una exclusión por Incluir nuevamente), que es la razón por la que falta el cuadro de diálogo. `delete` no tiene
  `confirm=` en el SDK (arriba).
- **Ningún control de anotador elimina un activo.** La membresía se edita mientras el lote es `draft`;
  después de la aprobación, `DELETE /batches/{id}/assets` es 409 `BATCH_NOT_EDITABLE`, y la forma de excluir
  un marco es la exclusión de la revisión del trabajo (el movimiento `skip`). Eliminar un lote completo es un acto independiente y confirmado: `DELETE /batches/{id}`
sin `?confirm=true` es 409 `CONFIRMATION_REQUIRED` y el navegador pregunta primero.
- **Una postura se corrige articulación por articulación.** No hay movimiento, escala o espejo de toda la persona, y no
  Mapeo izquierda/derecha: el editor nunca cambia una articulación izquierda por una derecha. Las máscaras están pintadas y
  borrado, no remodelado: no hay control de fusión, división o región poligonal (ver
  [la tira de herramientas ](ui/annotator.md#the-tool-strip)).

## Las claves están vinculadas en un solo lugar y la tabla son datos

v1 entregó todo su teclado con una línea - `document.addEventListener("keydown", onKey)` -
sobre una cadena `if`/`else` de 210 líneas, y su botón de confirmación de polígono habló con esa cadena llamando
`document.dispatchEvent(new KeyboardEvent("keydown", …))`. `frontend/annotator/src/core/input/`
reemplaza a ambos. Un acorde se resuelve en una **acción**, que son datos simples; `runAction` es el único
cosa que convierte a uno en una llamada a la tienda.

| acorde | acción | linaje |
| --- | --- | --- |
| `escape` | cancelar lo que esté en vuelo | v1 |
| `enter` | cometer lo que esté en vuelo (cierra un polígono en ≥3 puntos); nada cuando no hay nada | v1 |
| `delete` | eliminar las anotaciones seleccionadas | v1 |
| `backspace` | recuperar el último punto del polígono (mientras se dibuja; en caso contrario, en silencio) | **#129** - v1 lo deletrea como un clic derecho |
| `mod+z` | deshacer | **nuevo** - v1 no tiene ningún deshacer |
| `mod+shift+z` | rehacer | **nuevo** |
| `mod+a` | seleccionar todo | **nuevo** |
| `mod+c` | copiar la selección al portapapeles del anotador | v1 |
| `mod+v` | pégalo en este marco, desplazado y seleccionado | v1 |
| `mod+0` | pedirle al anfitrión que haga zoom al 100% | v1 |
| `?` | pídale al anfitrión la hoja de accesos directos | v1 |
| `h` | encender o apagar la mano - con ella encendida, cualquier arrastre | **#576** |
| `v` | seleccionar modo - no hay clase activa | v1 |
| `1`-`9` | las primeras nueve clases del esquema, en orden de autor | **nuevo** |
| `c` | enfocar el filtro de clase | **nuevo** |
| `mod+s` | guardar ahora | **nuevo** |
| `arrowleft` / `arrowright` | pedir al anfitrión el fotograma anterior/siguiente (guardar primero) | **nuevo** - reemplazado `x`, el salto del editor |
| `r` | pide al anfitrión la reseña del trabajo | **nuevo** |
| `t` | pregunta al anfitrión por las etiquetas del marco | **nuevo** |
| `i` | pedirle al anfitrión que abra o cierre la información del marco | **nuevo** |
| `s` | alternar Sugerir, donde el host tiene una conexión modelo | **nuevo** |
| `[` / `]` | sugerencia más burda o más fina, mientras uno está mostrando; en caso contrario, el tamaño del pincel, mientras el pincel está en la mano | **nuevo** |
| `e` | alternar el pincel entre pintar y borrar, mientras el pincel está en la mano | **#1505** |
| `n` | el siguiente trazo del pincel inicia una nueva máscara; con la herramienta de puntos clave, la siguiente pulsación inicia una nueva persona | **#1505**, **#1508** |
| `.` / `,` | seleccione la articulación siguiente/anterior de la pose seleccionada, en el orden del esqueleto | **#1508** |
| `u` | pedirle al anfitrión el siguiente fotograma no resuelto, dentro de los filtros de la galería (se guarda primero; los fotogramas confirmados en masa se solucionan y nunca se alcanzan); mientras las poses sostienen el teclado, omiten la articulación que se está colocando o marcan la articulación seleccionada sin etiquetar y sin ninguna articulación que omitir, el mismo paso de revisión | **#1514**, **#1508** |
| `l` | solicitar al anfitrión el siguiente cuadro cuya puntuación del modelo esté por debajo del umbral de revisión (guardar primero) | **#1514** |
| `o` | cambiar la articulación seleccionada entre visible y ocluida | **#1508** |
| `arrowleft` / `arrowright` / `arrowup` / `arrowdown` | mientras se selecciona una articulación, empújela un píxel de la imagen; con `shift`, diez | **#1508** |
| `b` / `f` | mientras el fotograma se encuentra en una secuencia con pistas (`TRACK_BINDINGS`, una anulación del host): guarde y vaya al fotograma anterior/siguiente de la pista seguida | **#1515** |
| `shift+b` / `shift+f` | lo mismo, al fotograma anterior/siguiente se pierde la pista seguida | **#1515** |
| `shift+m` / `m` | seguir la pista anterior/siguiente de la secuencia | **#1515** |

Mientras el pincel está en la mano o se selecciona una máscara, `MASK_BINDINGS` anula `mod+z`,
`mod+shift+z` y `delete` para que actúen sobre el propio historial y selección del documento de máscara, no sobre el
la escena. Mientras la herramienta de puntos clave está en la mano, o se selecciona una pose en la herramienta de selección, `POSE_BINDINGS` hace lo mismo
para el documento de pose y también vincula `.`, `,`, `u`, `o`, `n`, `enter` (termina la persona que está siendo
colocado) y `escape` (dejar de colocar o soltar a la persona seleccionada), ambos solo mientras haya
algo que terminar o dejar ir y no hay ninguna sugerencia abierta; las flechas empujan un seleccionado
juntas en lugar de marcos escalonados.

El pliegue de tres partes (valores predeterminados, luego `classHotkeys(schema)` y luego anulaciones de un host) es
**`defaultRegistry(schema, overrides)`**, exportado para que el adaptador que resuelve una pulsación de tecla y
La hoja de acceso directo del producto lee el mismo mapa (#189). Una hoja que deletreara el pliegue mismo
sea libre de desviarse, que es lo que hizo `HelpModal.tsx` escrito a mano en v1 por construcción.

`mod` es ctrl **o** meta, se pliega una vez, por lo que una tabla sirve para ambas plataformas. Una tecla de acceso rápido de clase en un
La clase `classification_tag` alterna la etiqueta en lugar de activar la clase: presionándola dos veces
lo deshace. Antes de activar una etiqueta *on*, `runAction` pregunta al `InputHost.admitTag` del host; una negativa
no cambia nada, y la regla y su oración siguen siendo del anfitrión (la revisión de etiqueta única del editor
lo utiliza). Nunca se solicita desactivar una etiqueta. En cualquier otra clase establece la clase activa, emitiendo un cambio de herramienta sólo cuando la
*herramienta derivada* realmente se movió. Un dígito que nombra una clase que el esquema ya no declara rechaza y
no hace nada, que es la misma postura que toma `tagCommand`: un enlace sobrevive a la clase que nombra,
y perder una pulsación de tecla es mejor que perder la sesión.

No vinculado, cada uno por una razón: `b`/`p`/`k` (claves de herramientas de v1; `l` ahora pasa a la cola de revisión),
debido a que la herramienta se deriva de la clase aquí, una clave de herramienta *es* una clave de clase; y las teclas de acceso rápido de atributos de carril, porque los atributos pertenecen a un panel.
**`Space` tampoco está aquí**, y ese es estructural más que una elección: es la mano
ortografía transitoria, mantenida en lugar de presionada, y un `Keystroke` no tiene forma para una liberación. una fila
aquí podría encender la mano y no volver a apagarla nunca más. En cambio, es una sustitución de adaptador, la clase
`enter` y `escape` ya pertenecen.

### Copiar y pegar, y dónde se encuentra el portapapeles

`mod+c`/`mod+v` fueron la cuarta entrada en esa lista hasta que el número 123 resolvió las cuatro preguntas que
Tenían que ser respondidas antes de poder reclamarlas. Los cuatro viven en
`core/interaction/clipboard.ts`.

**Un portapapeles no es de la tienda.** Hay un `AnnotatorStore` por recurso abierto: la anotación
La página hace que eso sea estructural, remontando su espacio de trabajo por cuadro para que `mod+z` no pueda entrar al
ediciones de imágenes anteriores, por lo que un portapapeles dentro de una moriría en cada navegación. es un
objeto de sesión en su lugar: una interfaz y un titular de cinco líneas en `core/`, en poder de quien sobreviva
el activo. La página de anotaciones contiene una por **trabajo**, que es lo que hace *copiar el auto en el marco
12, pégalo en el marco 13*. `AnnotatorCanvas` crea el suyo propio cuando un host no proporciona ninguno, por lo que
La duplicación en el marco no necesita ningún cableado.

**Nunca es el portapapeles del sistema.** `navigator.clipboard` es un DOM global que `core/` no puede nombrar,
es asincrónico donde una pulsación de tecla no lo es, y está controlado por permisos, pero la razón decisiva es
más pequeño: lo que se copia es una geometría en el marco de píxeles de *este recurso*, sin sentido para ningún otro
aplicación y silenciosamente incorrecta si se pega en una.

**Una pasta vuelve a acuñar.** ID nueva por anotación, `asset_id` y `schema_version` leen el
documento que se pega *en*, `provenance: "human"` cualquiera que sea la fuente, y `job_id` /
`model_ref` / `confidence` dejó nulo: los campos que un servicio marca. No es deliberadamente
`draftAnnotation`: que genera los *valores predeterminados* declarados de la clase, lo cual es adecuado para una forma de alguien
simplemente dibujado y equivocado para una copia, cuyo punto es que lleva lo que llevaba el original.

**El desplazamiento es de 20 píxeles de pantalla**, el número de v1, dividido por el zoom en `tolerance.ts` - el
El módulo en `core/` permite nombrar uno. Un desplazamiento de píxeles de activo fijo sería invisible en un televisor equipado.
amplíe un marco grande y tire la copia a medio panel de distancia a 8×; "visiblemente distinto y fácil de capturar"
Es un hecho sobre una pantalla. Pegar en un marco **más pequeño** sujeta la forma en que se arrastra hacia el borde
lo hace: la forma cambia lo más que puede, mantiene su tamaño y una más ancha que los pines del marco en 0
en lugar de deformarse.

**Un segundo pegado avanza más.** La regla se establece en términos del documento en lugar de un
contador - compensado por un delta; si eso aterriza en una anotación que este documento ya lleva consigo
la misma clase y la misma geometría, compensada nuevamente, por lo que deshacer libera la ranura que tomó y un
pegar en un marco nuevo comienza en un delta. Contra el borde del activo la búsqueda se agota
habitación y las copias se apilan allí.

**Pegar una etiqueta que el activo ya lleva no hace nada**, de la misma manera que `tagCommand` crea una segunda etiqueta
irrepresentable en lugar de rechazarlo. El kernel rechaza un duplicado de inmediato
(`DUPLICATE_CLASSIFICATION_TAG`), lo que hace que la regla local importe más: sin ella, una pasta
Parecía que funcionó y todo el guardado se negaría más tarde, culpando a un índice.

La copia es de **lectura** y se ejecuta en modo de solo lectura: saca una caja de un lote que ya no puede
editar es cómo comienza una corrección. Pegar es una escritura y el propio motor lo rechaza allí.
Dentro de un campo de texto ambos acordes son del navegador, porque el adaptador verifica `isTextEntry` antes
ejecuta cualquier cosa.

**La reasignación es un pliegue.** `registryOf([...DEFAULT_BINDINGS, ...classHotkeys(schema), ...overrides])`
 - el último gana y una anulación con una acción `null` desvincula un acorde. Nada arroja un duplicado,
porque el pliegue *es* la reasignación.

**Nada aquí tiene como alcance un oyente global y no podría serlo.** `src/core/` no puede nombrar
`document`, por lo que un adaptador conecta `onKeyDown` a la raíz enfocable del anotador; el alcance es
subárbol burbujeante, sin ningún ciclo de vida del oyente. Dos booleanos hacen trabajos diferentes y no deberían
fusionarse: `resolve(...) !== null` responde *esta pulsación de tecla es nuestra*, que es lo que decide
`preventDefault` y `runAction(...).changed` responden *hizo algo*. El resto de lo que
el adaptador debe: la protección de entrada de texto, Escape para sobrevivir, filtrado de IME, `code`-para-dígitos
costura en diseños donde se desplaza la fila de dígitos: aparece en `core/input/index.ts`.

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

**Sin HTTP, sin enrutamiento, sin recuperación y sin Chrome.** La paleta de clases, los botones de deshacer, la etiqueta
El panel y la hoja de acceso directo en `frontend/app/src/demo/` están todos *fuera* del paquete. Eso es
lo que hace que el lienzo sea incrustable en lugar de una pequeña aplicación: un producto cambia su propio estilo
paleta y nunca bifurca al anotador para hacerlo.

La **tienda es un accesorio**, no algo que el lienzo construye, por lo que los controles de un host leen exactamente la
Indique los dibujos del lienzo. Tampoco hay deliberadamente ningún accesorio `asset` o `schema`: un
`AnnotationDocument` ya incluye ambos, y una segunda copia es una segunda ortografía libre de desviarse.
Lo que no lleva el documento son los píxeles, que es precisamente para lo que sirve `imageSrc`.

**La imagen se presenta según el ancho y alto del descriptor, nunca en su propio `naturalWidth`.**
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
`translate(pan) scale(zoom)`, por lo que **una unidad de usuario SVG es un píxel de activo** y no hay nada en la pintura
La ruta convierte cualquier cosa. El corolario es la trampa: un trazo de 2 píxeles escrito como `2` son dos *activos*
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

La primera fila sirve para cuatro dispositivos, porque **`ctrlKey` en un evento de rueda es la forma en que un navegador informa un
Pellizco del trackpad**: tanto en macOS como en un panel táctil de precisión de Windows, sin API de gestos
involucrado, y `Ctrl`/`Cmd`+rueda es la convención para hacer zoom con el mouse. llegan los dos
de manera idéntica, por lo que se responden de manera idéntica.

**Un evento simple es respondido por dispositivo, y esa es la segunda pregunta.** Los dos dispositivos quieren
cosas opuestas del mismo evento: un desplazamiento con dos dedos es cómo alguien se mueve alrededor de un lienzo, y
una muesca de rueda es la forma en que cualquiera hace zoom. #576 le dio todo el evento al trackpad, que es lo que hizo
un trackpad funcional en lugar de una sutileza en la parte superior, y que eliminó el zoom del mouse. el
La prueba del dispositivo devuelve la muesca y deja el desplazamiento en paz.

`isMouseWheel` es esa prueba y es la única heurística en el modelo de navegación, porque **no
El navegador dice qué dispositivo envió un evento de rueda**. Lee tres señales y ninguna de ellas es
`deltaY`, que acelera el sistema operativo y que se superpone completamente entre ambos:

- un `deltaMode` que no sea píxeles es una rueda discreta y nada más informa líneas o páginas -
  este es el mouse de Firefox;
- cualquier cosa que esté de lado es una voluta, porque una rueda tiene un eje;
- en caso contrario, un número entero de muescas `wheelDelta`. Chrome cuantifica una rueda discreta en unidades de
  120 por mucho que aceleró `deltaY` y calcula un dispositivo preciso como `-3 * deltaY`,
  que aterriza en un múltiplo de 120 sólo cuando el pergamino viajó un múltiplo exacto de
  40 píxeles.

**Cada caso incierto responde "trackpad".** Un trackpad que hace zoom cuando se le pide que se desplace es
Se solucionó el error #576, mientras que un mouse esto disminuye (un Magic Mouse informa como un dispositivo preciso)
todavía hace zoom con el modificador, con `-`/`+` del widget y con `mod+0` para reajustar. El costo de
equivocarse es una muesca perdida dentro de un movimiento duro, nunca un dispositivo sin ningún gesto.

### La clase de dispositivo que ningún evento puede nombrar y cómo se rompe el empate

Hay una clase entera que disminuye permanentemente y no marginalmente, y el costo allí es
No es un notch perdido: es un ratón sin zoom. Una **rueda de alta resolución**: cada Logitech MX
Master, las ruedas de Microsoft y una proporción cada vez mayor de todo lo demás: informa una *fracción* de un
retén por evento en lugar de uno completo. Nunca llega un múltiplo de 120, por lo que la tercera señal tiene
ningún caso que se dispare alguna vez, y la rueda gira para siempre.

La solución tentadora es una cuarta señal del evento, y no existe tal señal. propio de linux
La especificación para el eje sobre el que estos dispositivos informan disminuye para limitar la fracción - *"la API no
No especifique la fracción más pequeña que admite una rueda"* - y no es necesario alinear un valor acumulado
con múltiplo de 120 tampoco. Un trackpad informa fracciones del mismo tamaño, sobre el mismo eje,
en el mismo `deltaMode`. **En el nivel que los describe un evento de una sola rueda, los dos son iguales.
evento.**

Entonces el modelo deja de interrogar el evento y pregunta qué dispositivo está sobre el escritorio. **Se supone un
ratón y hace que el trackpad demuestre su valía**, en lo único que ninguna rueda puede falsificar: **viajar en ambos
ejes a la vez**. `isPreciseDevice` es esa evidencia, y "de inmediato" es la regla completa. una vertical
la rueda informa `deltaX === 0` siempre; uno horizontal: una rueda de inclinación o la rueda de pulgar cada MX
El maestro lleva como `REL_HWHEEL`: informa `deltaY === 0` siempre. Cada uno es un eje a la vez, porque
cada uno es una rueda física. Dos dedos no lo son, y un gesto a la deriva pone un componente en ambos.
ejes en el mismo evento. Leer solo `deltaX` condenaría a un mouse por un empujón con su propio pulgar
rueda y quitarle el zoom para siempre.

Cuando se le pregunta sobre un evento, la evidencia es débil: el evento individual de un trackpad bien puede ser totalmente vertical.
pero sólo apunta en una dirección, por lo que verlo una vez es concluyente y nunca verlo es lo que
parece el ratón.

**La carga de la prueba se sitúa de esta manera porque los dos errores no son del mismo tamaño.** Adivina
"mouse" incorrectamente y un trackpad hace zoom para realizar el único gesto necesario para desviarse, después de lo cual se
correcto para siempre. Adivina mal "trackpad" y un mouse *nunca hace zoom*, porque una rueda no emite
evidencia que alguna vez podría revertir la suposición: ese es el defecto que se está solucionando aquí, y es
ilimitado. Un error recuperable supera a uno irrecuperable, por lo que se toma el recuperable.

El avistamiento se escribe más que se vuelve a derivar: el lienzo lo informa a través de
`onPreciseDevice` y el host lo almacena en `visionset.prefs.annotator.precise-device`; esto
navegador, no el espacio de trabajo, porque describe el hardware del escritorio. Un trackpad por lo tanto
gasta como máximo un gesto haciendo zoom, una vez, siempre.

Se pregunta `isMouseWheel` **primero** y supera el avistamiento, que es lo que sirve para llevar una computadora portátil
ambos: una vez que se ha visto su trackpad, un mouse externo que informa muescas completas todavía hace zoom. un
El mouse de *alta resolución* al lado de un trackpad es el único arreglo que nada aquí separa, porque
ese es precisamente el caso en el que los dos dispositivos envían el mismo evento.

Deliberadamente **no hay configuración**. Un borrador anterior de esto incluía uno: un control de tres vías en
el widget de zoom - y fue superficial para un caso que la inferencia ya cubre: existió sólo mientras
el valor predeterminado era incorrecto.

Lo que `ctrlKey` ya no puede hacer es distinguir un pellizco de la rueda del mouse, ya que ahora lo configuran ambas.
`wheelZoomFactor` los diferencia por **magnitud**: una muesca es un valor cuantificado grande -
120 píxeles, tres líneas, una página, y un pellizco es un flujo de pequeñas líneas continuas, por lo que un
El umbral de 40 años se sitúa en una brecha más que en una distribución. Equivocarse cuesta un gesto
que se acerca demasiado rápidamente, nunca una respuesta incorrecta. La suavidad en el lado de la rueda se deriva más bien
que elegido - `120 / ln(1.25)` es aproximadamente 538 - pero mantiene esa identidad sólo cuando hay un retén
también 120 *píxeles* de ancho, lo cual es cierto para una rueda de baja resolución en algunos sistemas y de nada
más. **En su lugar, una rueda desnuda se cuenta en los retenes**, porque `wheelDeltaY` lleva la que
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

**La división se realiza solo cuando la pregunta es real.** Existe porque se mantiene `ctrl`/`cmd`
hace un pellizco y una rueda llega idéntica, y entonces lo único que queda es el tamaño. Un evento *desnudo* es
nunca en esa posición - alcanza un zoom solo una vez que el dispositivo ha sido juzgado como un mouse -
entonces `wheelZoomFactor` toma `mayBePinch` y el camino desnudo pasa por `false`. Poniendo un evento desnudo
De todos modos, a través de la división había un defecto mesurado más que de orden: una rueda de alta resolución
envía fracciones de 6 a 13 píxeles de un retén, cada una cae por debajo del umbral de 40 píxeles y todo
El gesto se amplía en la curva de pellizco. Medido en un navegador con una suavidad de **103** donde era 538
previsto: **5,4 veces** la tasa diseñada, que es lo que se siente.

El resto del modelo son más grafías de los mismos dos verbos.

- **`Space` retenido** es la mano mientras esté abajo. No puede ser una fila del registro: una
  La pulsación de tecla es presionar y esto es mantener presionado, por lo que es una sustitución del adaptador y se borra
  desenfoque y al presionar tecla, porque su lanzamiento aterriza en lo que sea que tomó el foco y nunca aquí.
- **La herramienta manual**, `h`, es la persistente. No es un quinto `Tool`: `tool.ts` deriva la herramienta
  de la clase activa y no almacena nada, por lo que el modo es del host y llega como `panTool`,
  cuál es el arreglo que la herramienta de sugerencia ya estableció. **Mientras está puesto, el lienzo
  no ofrece nada más**: `pointing` es `hover` con la mano pasada sobre él, y ambos lectores de un
  pase el cursor (las guías de posibilidades y de dibujo) a través de él, de modo que no se encienda ninguna empuñadura y no
  se dibuja la mira. Eso no es orden. `handlePointerDown` responde a la siguiente pulsación con un paneo
  antes de que la máquina o la rama sugerida lo escuche, por lo que se ofrece un agarre iluminado y una mira
  esa prensa no puede mantener. Aplicando el modo solo al *cursor*, que es donde comenzó,
  lo convirtió en un cursor en lugar de un modo, y dejó dos sitios de renderizado para recordarlo, que son dos
  más de lo que debería tener un modo.
- **Dos punteros táctiles** son un gesto independientemente de la herramienta que esté armada. `pinchBetween` responde una escala
  sobre un centroide viajero: un gesto y no dos, porque un pellizco que también se desplaza es uno
  cosa y responderla como un zoom seguido de una panorámica hace que la imagen salte entre ellos. el
  El gesto sobrevive a sus dos contactos y se borra cuando se levanta el **último** dedo, que es lo que
  evita que el superviviente de cada pellizco sea ascendido a un lastre que nadie pidió.

**La bandeja no primaria está intacta y sigue siendo incondicional**, por el motivo que se explica a continuación: a
La panorámica condicional es impredecible y en macOS Ctrl-clic *es* una pulsación secundaria. La mano es una
segunda rama al lado, tomada en una prensa primaria, y se encuentra **antes** de la selección de solo lectura -
alguien que navega por un lote que quizás no edite es quien más necesita realizar una panorámica.

Toda la aritmética está en `adapters/viewport.ts` al lado de la transformación, por lo que se prueba unitariamente.
sin navegador: `normalizedWheel` pliega `deltaMode`, `wheelZoomFactor` lleva la suavidad
dividido, `isMouseWheel` responde al dispositivo, `pinchBetween` responde al caso de dos dedos y
`zoomAbout` y `panBy` ya estaban allí. `AnnotatorCanvas` contiene solo las ramas. que ninguna unidad
prueba puede alcanzar - que un navegador realmente entrega estos eventos - es `e2e/touch.spec.ts` y la rueda
escenarios, que impulsan las propias aportaciones de Chromium en lugar de construir eventos.

Esta división es especialmente pesada para la prueba del dispositivo, ya que un paquete de navegador sólo puede
llegar a la mitad: **La rueda sintética de CDP informa que `wheelDeltaY` es ±120, independientemente de lo que diga `deltaY`** -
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

Medido en la página de demostración con doce cuadros, arrastrando uno a través de treinta movimientos de puntero: **1 DOM
mutación en la capa comprometida y 601 en la capa transitoria**, más una más en la capa comprometida
capa en el lanzamiento. La capa comprometida muta dos veces por gesto: una vez cuando la forma arrastrada
lo deja, una vez cuando regresa, y nada en el medio.

React Compiler no está instalado en ninguna parte de este repositorio y el anotador se envía como salida `tsc`
que un paso del compilador en una aplicación consumidora nunca podría alcanzar, por lo que esas llamadas `memo`/`useMemo` son
soporte de carga en lugar de decoración.

### Nada dibujado es un objetivo de impacto, y eso no es una elección de estilo.

`resolveTarget` es la única prueba de acierto y no se puede detectar nada entre la superficie de entrada y los píxeles.
presionado. Sin esa regla, todo el teclado deja de funcionar silenciosamente después de que se cierra un polígono.
al hacer clic en su primer vértice: la forma es el objetivo del golpe de la prensa, React 19 arroja eventos discretos
sincrónicamente para que la confirmación lo elimine *durante* el evento, y la corrección del propio enfoque del navegador para
`mousedown` luego resuelve un nodo desconectado, no encuentra nada y mueve el foco a `<body>`. No
El error se informa en cualquier lugar.

v1 no podría haber tenido esta solución: sus formas llevaban los controladores de puntero, por lo que hubo que golpearlos
objetivos. Una prueba de impacto sin cabeza es lo que hace posible una capa de renderizado inerte en primer lugar.

### La superficie de entrada es el panel, no la imagen

Los controladores de puntero solían ubicarse en `<svg>`, que está dispuesto en `asset.width ×
asset.height`, por lo que `<svg>` *era* el rectángulo de la imagen y la región comprobable era exactamente
el activo. Todo alrededor de la imagen estaba muerto (#186): no se podía controlar el límite.
agarrado, no se pudo seleccionar una forma por la parte que sobresale, y al presionar el
el sonido envolvente no borró la selección como lo hace una prensa sobre un lienzo vacío.

Eso nunca fue un problema de geometría. `screenToImage` no tiene abrazadera, `resolveTarget` funciona en negativo
coordenadas, y la conversión ya lee el rectángulo del **panel**, por lo que mover los controladores hacia arriba
El elemento no cambió ninguna aritmética en absoluto. El panel también abarca toda la ventana gráfica y es un `<div>` no
commit se separa, lo que lo convierte en un host estrictamente más seguro para la regla de enfoque que `<svg>`.

La *geometría* del `<svg>` no se modifica deliberadamente: `e2e/_frame.ts` lee su `boundingBox()` como
el recurso recto en la pantalla, plegando el zoom, la panorámica, el panel recto y el margen del cuerpo en uno
medición, y cada escenario de la suite convierte coordenadas a través de ella.

**Se midió qué declaración evita que una forma sea un objetivo de impacto, y no es lo obvio.
one.** `pointer-events` se hereda, por lo que el elemento inerte superior debajo del panel decide
todo lo que aparece a continuación: el **contenedor de transformación**. Contra `e2e/surround.spec.ts`: eliminando el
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

**`pnpm --filter @visionset/annotator test`**: más de novecientos casos vitest en todo
treinta y tantos archivos y no necesitan DOM porque el motor no puede tener uno. la suite
se ejecuta en **mucho menos de un segundo**, lo cual es una propiedad del límite en lugar de
del número de pruebas: no hay jsdom para construir, ni archivo de instalación, ni configuración de vitest en
todos. Las cosas que terminarían con eso son agregar un entorno de navegador, agregar jsdom o
agregar un archivo de configuración, no agregar más pruebas. Si alguna vez es necesario aumentar el presupuesto, diga cuál
de los tres lo compró.

**`pnpm --filter @visionset/app e2e`**: un par de cientos de escenarios de Dramaturgo en uno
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
| `polygon-tool.spec.ts` | 233 | **Portado**, los siete escenarios, uno de ellos invertido, ver más abajo |
| `annotation-redesign.spec.ts` | 129 | **Uno de los seis portados.** Los otros cinco son el enrutamiento v1 y Chrome: una lista por lotes, un enlace `Annotate`, una barra lateral, un selector de imágenes y un botón Atrás. La demostración no tiene enrutador ni backend; estos describen la superficie de un producto que construye M5, no un comportamiento que se mueve |
| `polyline-tool.spec.ts` | 257 | **Portado por #342**, como `e2e/polyline.spec.ts`. Estaba fuera de alcance en el n.° 48 porque `polyline` no tenía una variante de `Geometry`, y fuera de alcance nuevamente después del n.° 223 por una razón más específica: controla una *herramienta de dibujo* y no había ninguna. #342 envió la herramienta. Puerto de seis de sus siete escenarios; el séptimo afirma una barra de recuento de puntos flotantes que este producto no tiene, y el recuento de puntos se encuentra en el panel Anotaciones |
| `lane-export.spec.ts` | 206 | **Reemplazado en lugar de portado.** #223 obtuvo los formatos de carril como complementos `visionset.formats`, y se prueban donde están los otros exportadores: `tests/formats/test_lanes.py` porta las 53 pruebas unitarias de v1, y `test_report_agreement.py` verifica el informe de cada uno con los bytes que escribió. La especificación de v1 impulsó puntos finales de exportación HTTP por elemento que no tienen contraparte aquí |

La **sexta** clase de la demostración, `pose`, es ese estado que se hace visible: se declara `keypoints`,
`toolFor` responde `select` y un escenario afirma que activarlo no genera nada. El núcleo y el
Desde entonces, el anotador ha adquirido la geometría y su herramienta; la clase de demostración permanece porque el lienzo de exhibición no tiene ninguna capa de pose.
`centerline` mantuvo el rol dos veces y lo perdió dos veces: #223 lo convirtió en una geometría transportable con
sin herramienta de dibujo, y el n.° 342 le dio la herramienta. El papel pasó a una clase genuinamente todavía en
esa posición en lugar de ser eliminado junto con el caso, porque un esquema realmente puede ser
en él y la demostración existe para mostrar los estados.

### El único lugar donde el puerto afirma lo contrario de v1

v1: *al hacer clic en un vértice y presionar Eliminar se elimina ese vértice, y dado que 3 − 1 = 2 es
por debajo del mínimo, todo el triángulo desaparece.* #44 respondió la misma pregunta que el otro
manera - `removePolygonVertex` devuelve `null` en `MIN_POLYGON_POINTS`, `deleteVertex` lo hace
nada y el polígono sobrevive. Destruyendo una forma en la que alguien colocó tres clics
porque apuntaron a un vértice es un castigo por un error tipográfico, y `Delete` en la selección
está a una llave de distancia. Dos escenarios lo sostienen: el rechazo en un triángulo y la eliminación en un
cuadrilátero - porque una negativa sin ningún hermano que trabaje es indistinguible de una
ruta de código muerto.

### Dos comportamientos del motor no tienen ruta de adaptador y el punto 129 resolvió qué hacer

Encontrado escribiendo el puerto. `AnnotatorCanvas.handlePointerDown` responde **todos**
prensa no primaria con un plato y regresa antes de que se le indique a la máquina, cuál es el
adaptador que cumple con el contrato de `state.ts` de que una bandeja no reenvía nada. dos
Por lo tanto, las filas de la tabla de interacción son inaccesibles mediante ese gesto en un navegador.

**El plato se queda.** La alternativa: avanzar la prensa y el plato sólo cuando la máquina
no lo consumió - pierde dos veces. Una panorámica condicional es impredecible: arrastre hacia la derecha
se desplazaría sobre un lienzo vacío y no sobre un vértice, por lo que si el gesto funciona
Depende de dónde estén los vértices. Y en macOS **ctrl-clic *es* un
presione secundaria **, por lo que enrutarlo haría que un clic de Ctrl aumentara ambas grafías de
la eliminación del vértice: el error propio de la v1, que #44 cerró deliberadamente y
`machine.test.ts` todavía protege.

El número 576 no debilitó esto. La mano es una *segunda* rama junto a la incondicional,
tomado en una pulsación principal mientras el modo está activado, por lo que ambos no reenvían nada y
ninguno de los dos está condicionado a lo que habría hecho la máquina. Lo que cambia es sólo
que ahora se puede tragar una prensa por una razón que la persona eligió - que es la
diferencia entre un gesto que funciona en todas partes y uno que funciona donde el
los vértices no lo son.

Entonces, lo que cuesta cada capacidad es diferente:

- La eliminación del vértice no cuesta **nada**. El modificador de alternancia llega a la misma llamada;
  sólo el gesto de v1 desapareció.
- La recuperación del polígono **no tenía ninguna otra ortografía** y `mod+z` no puede publicarse.
  porque un polígono pendiente no está en el registro de comandos. Entonces obtuvo uno: **`Backspace`**
  ahora genera una intención `take-back-point`, que solo responde `drawing-polygon`.

Eso liberó un acorde en lugar de inventarlo: `delete` y `backspace` solían significar
lo mismo, y la división es la convencional: `Delete` elimina una *cosa*,
`Backspace` recupera lo *último que hiciste*. Cuesta sinonimo y quita
sin capacidad. `adapter-gaps.spec.ts` todavía fija la sartén; `keyboard.spec.ts` mantiene
la división y la devolución.

### Las dos capas de renderizado protegían mitades diferentes, hasta que la superficie se movió

#47 solucionó un error por el cual cerrar un polígono en su primer vértice movía el foco a `<body>` y
Eliminó silenciosamente todos los atajos y colocó `pointer-events: none` en ambas capas `<g>`.
Medido mientras escribía esta suite: no eran redundantes. Restaurando el atributo en
`TransientLayer` por sí solo reprodujo exactamente el error original y falló en **un** escenario:
el vértice presionado pertenece al polígono que aún se está dibujando. Restaurarlo en
`AnnotationLayer` solo dejó ese verde y falló en **cinco** otros, cada uno de
que presiona sobre una forma comprometida.

**#186 eliminó la condición previa en lugar del hallazgo.** Con la superficie de entrada movida
fuera de `<svg>` y el contenedor de transformación inerte, la herencia `pointer-events` cubre la
subárbol completo, y ninguna restauración reproduce nada - remedido contra el
conjunto completo, cada uno deja **90 de 90** verde. La conclusión anterior no está refutada; eso
describió un diseño que ya no existe. Las capas mantienen sus atributos porque
son los que aún se mantendrían si se eliminaran los envoltorios, pero el escenario que falla
cuando el guardia va es el de `surround.spec.ts`, y lo que nombra es el contenedor.

### Ningún escenario espera un reloj

Las especificaciones de v1 se basan en `waitForTimeout` entre gestos, porque no hay nada en su página.
expuso un estado asentado. Esta demostración publica `counts` y `wire`, y descargas de React 19
eventos discretos de forma sincrónica, por lo que cada aserción es web-first o `expect.poll`.
`tests/scripts/e2e_discipline.test.mjs` lo mantiene, sobre `e2e/` **y** `bench/`. cuando un
dormir parece necesario, la demostración ha dejado de exponer el estado que necesita el escenario y
la solución es `data-testid`.

### Ejecutándolo

```
pnpm --filter @visionset/app e2e
```

La configuración inicia su propio servidor: en **5273** en la caja principal y en CI, y en un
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
lo midió. La respuesta es **sí, con aproximadamente diez veces más espacio libre para un arrastre** - y
un gesto, el zoom, que es O(anotaciones) por construcción y es donde el techo
aparecerá primero.

### La escena

`?scene=bench` en la página de demostración. `src/demo/benchScene.ts` compila **200 bboxes y 20
polígonos de 32 vértices (220 anotaciones y 640 vértices) en un recurso de 3840x2160**,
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
| `e2e/perf.spec.ts` | si | cada solicitud de extracción | **DOM escribe por gesto** - determinista, independiente del hardware |
| `bench/annotator.bench.ts` | sólo un suelo suelto | `pnpm --filter @visionset/app bench` y envío de CI manual | **tiempos de fotograma**: la afirmación de 60 fps y cuánto espacio libre queda |

La división es el precedente del número 48: una afirmación de un reloj de pared sobre un corredor compartido falla por
razones que nadie eligió, y la frontera entre ellas se midió en lugar de asumirse.
Se introdujeron deliberadamente tres regresiones y se comparó el escenario de arrastre con cada una de ellas:

| roto a propósito | el escenario de arrastre | atrapado |
| --- | --- | --- |
| `memo(AnnotationLayer, () => false)` | 3 registros, sin cambios | no |
| `committed={snapshot.rendered}` | 3 registros, sin cambios | no |
| `skipId={null}` | 2 registros | si |
| los dos últimos juntos | **80** registros en todos los movimientos | si |

Los dos primeros cuestan volver a renderizar 220 formas en cada movimiento del puntero y escribir *nada*,
porque la salida de `paintDocument` no cambia y la diferencia de React no encuentra trabajo que hacer. entonces
el mostrador no puede ver un render desperdiciado, y no pretende hacerlo: su garantía es que el
La **salida** de la capa comprometida es constante a través de un gesto, que es la regresión que
cuesta marcos. El precio de un render que no cambia nada es una cuestión de tiempo.
El tercero es captado por el conteo que va *hacia abajo* - sin nada omitido, la vista previa nunca
toma la forma, por lo que la eliminación nunca ocurre, razón por la cual se afirma el total
con igualdad y no como un techo.

### Qué se afirma en cada solicitud de extracción

| reclamo | número |
| --- | --- |
| la capa comprometida es un `<g>` por anotación | 220 grupos, 440 elementos: 200 `rect`, 20 `polygon`, no `text`: los nombres son etiquetas, en su propia capa HTML |
| los movimientos de un arrastre no le cuestan nada a la capa comprometida | **0** mutaciones entre los movimientos, a los 4 movimientos y a los 60 |
| ...y todo el gesto es una constante | **3** registros: eliminación, reinserción, relleno al pasar el mouse |
| una panorámica no toca ninguna capa de renderizado | **0** y **0**; un estilo de escritura por movimiento en el escenario `<div>` |
| la muesca de una rueda no toca ninguna anotación | **0** discos y **4** en el escenario |
| dibujar un cuadro llega a la capa comprometida una vez | **1** |

Esa fila de ruedas decía **880** (cuatro atributos en cada una de las 220 formas) hasta el número 131. cada
El ancho del trazo, el tamaño de la etiqueta y la elevación de la etiqueta pasaron por `screenPx(…, zoom)`, de modo que un
El trazo de 2 píxeles son dos píxeles de *pantalla* en cada zoom (hallazgo de tolerancia del n.º 41, apuntado a
renderizado); Por lo tanto, `zoom` fue una entrada para cada forma, `memo` de `AnnotationLayer`.
No se pudo rescatar correctamente y todo el documento se reescribió en cada muesca.

Esos tamaños ahora son propiedades personalizadas de CSS publicadas una vez por etapa.
(`stageScreenSizes` en `Shapes.tsx`), que heredan, por lo que los atributos por forma ya no
mencione el zoom y una muesca cuesta cuatro escrituras de estilo en un elemento en lugar de `4 × n`: el
transformar, los dos anchos de trazo y `--vs-tag-scale`, que dibuja la etiqueta de cada forma en
tamaño de pantalla a partir de un ancla de activo-píxel. El *diseño* de las etiquetas depende del zoom, por lo que es
ejecutar con el zoom redondeado hacia abajo a un paso de √2 (`layoutZoom` en `tagLayout.ts`): una muesca
dentro de un paso no escribe nada en las etiquetas, y un paso cruzado reescribe solo las etiquetas cuyas
la ubicación cambió: 17 a 33 registros en la escena del banquillo más allá de 1 ×, 740 a 810 en la concurrida
primeros pasos para salir del ataque. Desplazar y arrastrar son O(1) en el documento.

**`vector-effect="non-scaling-stroke"`, que propuso el n.° 131, no hace nada aquí**, y eso
fue medido en lugar de razonado. Compensa transformaciones hasta *SVG
ventana gráfica*, mientras que esta etapa escala un HTML **antepasado** de `<svg>` con un CSS
transformar. Dos rectos idénticos, uno que lleva el atributo y otro que no, pintan lo mismo
ancho en cada zoom: 2,05 px en el zoom 1, 4,05 en 2, 8,05 en 4.

### El 880 era real, y no era lo que costaban los marcos

Esta es la parte que vale la pena leer dos veces, porque la inferencia obvia de la tabla anterior
está mal. Al eliminar las 880 escrituras **no se movió ni un solo cuadro de tiempo**: el zoom aún
se rompe entre 4x y 10x, al mismo p95 y el mismo recuento de pérdidas.

Tres mediciones, cada una eliminando a un candidato:

| eliminado | zoom p95 @ 10x | puestos |
| --- | --- | --- |
| nada (la compilación enviada) | 83,3 | 68 |
| el renderizado de React (`memo` dado un comparador que ignora `zoom`) | 83,3 | 74 |
| la imagen 4K (`display: none` en `<img>`) | 83,3 | 72 |
| las 220 formas (`display: none` en la capa comprometida) | 66,7 | 65 |
| - el mismo gesto en la pequeña escena de demostración | **16,8** | **1** |

Entonces, ni el DOM escribe, ni el renderizado de React de 220 componentes, ni la imagen 4K son los
costo; y al ocultar cada forma se recupera sólo aproximadamente una quinta parte de ella, sin dejar de perderse la
presupuesto cuatro veces. Lo que queda es el propio ráster del navegador y la composición de una imagen escalada.
etapa, que no funciona con este código base y no funciona con `vector-effect` o un sin escalar
La capa de agarre habría evitado cualquiera de las dos cosas.

La dependencia del tamaño del documento es real: la escena pequeña se acerca perfectamente al mismo tiempo.
acelerador, pero es un costo ráster, no uno de React. El diagnóstico del número 131 nombró las escrituras;
Las escrituras desaparecieron y el techo no se movió.

### El techo es rasterizado, por lo que es un límite más que un error (#228)

Ahí se detuvo la medición y se tomó una decisión: **el zoom infinito sirve
nada, por lo que el zoom está limitado**. Las tres partes están en
`adapters/viewport.ts`, y cada uno responde una mitad diferente de "¿qué encuentra una persona?"
en la parte inferior del rango".

| | | |
| --- | --- | --- |
| `MAX_ZOOM` | **8** | un píxel de activo como un bloque de ocho píxeles |
| `PIXELATED_ABOVE_ZOOM` | **4** | más allá de esto, la capa de imagen representa `image-rendering: pixelated` |
| `atZoomCeiling` / `atZoomFloor` | - | para que los controles de un host se puedan desactivar *con el motivo* |

**8x es la profundidad más allá de la cual la imagen no tiene nada que mostrar.** Un píxel de recurso es
ya hay un bloque de ocho píxeles; ampliar aún más produce bloques más grandes del mismo
datos, y ninguna arquitectura de renderizado cambia eso: es la propia cuadrícula de muestreo de la imagen. eso
el ráster del navegador también tiene problemas para entonces es una segunda razón para el mismo número,
no el primario.

**Por encima de 4x la imagen se dibuja como píxeles en lugar de suavizarse**, y sólo la imagen: el
SVG Chrome no se ve afectado por la regla. El suavizado bilineal está justo donde está la cuadrícula de muestreo.
no es el sujeto, y está mal una vez que alguien ha hecho zoom *para mirar* píxeles individuales -
inventa gradientes entre ellos, por lo que una ampliación borrosa se lee como una imagen suave donde
blocky uno lee como lo que es. `imageRenderingAt` está estrictamente por encima del umbral, por lo que 4x
Todavía se suaviza.

**Ambos límites se indican en la interfaz de usuario, nunca son silenciosos.** `−`/`+` de `AnnotationPage` eran simples
botones que permanecían habilitados en los extremos del rango y no hacían nada cuando se presionaban; ellos
ahora lleva `aria-disabled` y una información sobre herramientas que nombra el límite, y la lectura se detiene exactamente en
`800%`. `aria-disabled` y no el atributo nativo, por el motivo de `ToolPalette`: a
`<button>` deshabilitado no toma eventos de puntero, por lo que su información sobre herramientas nunca se abre y el motivo
no se puede leer. Los límites provienen de `@visionset/annotator` en lugar de números en
la página, porque `clampZoom` es lo único que los decide.

**La representación vectorial del cromo de anotación se difiere** a la órbita de la herramienta de dibujo.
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

**Se cumple el criterio de aceptación 1**: panorámica y arrastre manteniendo 60 fps con 220 anotaciones en 4K
activo, sin puestos en absoluto.

Las filas debajo de `full` son las razones por las que vale la pena leer la tabla. Un intervalo de cuadros sin límites
está fijado en la pantalla: informa 16,7 ms si el trabajo utiliza una décima parte del presupuesto
o todo, por lo que por sí solo no puede distinguir una constitución saludable de una que está a punto de fallar,
y una regresión que redujera el margen a la mitad dejaría todos los números idénticos. estrangulamiento
el hilo principal lo convierte en algo que el mismo instrumento puede leer:

- **un arrastre todavía mantiene 60 fps a 10 veces más lento** y se rompe entre 10x y 20x, por lo que tiene
  aproximadamente un orden de magnitud de espacio libre en esta máquina;
- **el zoom se rompe entre 4x y 10x** - el primer gesto en desaparecer. Esta línea de base fue
  grabado antes del #131 y se deja como estaba; #131 eliminó las 880 escrituras por muesca y
  **estos números no se movieron**, que es el hallazgo escrito anteriormente. El techo es
  el ráster del navegador de un escenario escalado, y todavía está donde estaba: el n.° 228 lo aceptó
  como límite y limitó el zoom a 8x en lugar de perseguirlo más.

Primero se creó una métrica de **latencia** de entrada a fotograma y se descartó: con una entrada por
marco mide en qué parte del marco aterrizó la entrada y reporta debidamente un p95
de 16,3 ms para cada gesto, incluido el control de una anotación.

### Ejecutándolo

```
pnpm --filter @visionset/app bench     # about a minute, one worker, no retries
```

Tres cosas acerca de ese comando son deliberadas y fáciles de equivocar:

- **sirve una compilación de producción.** `vite dev` ejecuta la compilación de desarrollo de React y
  `StrictMode` invoca dos veces cada renderizado; Los números de allí son de dos a cinco veces.
  pesimista y describe una construcción que nadie envía. `vite preview` soluciona ambos.
- **pasa `--base /app/` manualmente.** `vite.config.ts` establece la base desde `command`, y
  `vite preview` informa `command` como `"serve"`, por lo que sin él el servidor de vista previa
  responde en `/` mientras que la compilación tiene `/app/assets/…` integrado en su HTML, el respaldo SPA
  devuelve **200 con `index.html`** para el script que falta y todos los escenarios fallan
  buscando un lienzo en una página en blanco. Nada de errores.
- **nunca reutiliza un servidor existente**, en un puerto propio - 5373 en el principal
  checkout, derivado de la ruta del árbol de trabajo en uno vinculado (#346). La construcción es parte de
  lo que se está midiendo.

Y una trampa dentro del arnés, ya que se querrá volver a tener la misma forma: **un CDP
`detach()` de la sesión revierte silenciosamente `Emulation.setCPUThrottlingRate`.**
El bucle de 8 millones de iteraciones en la página tardó 14,8 ms en reposo, **13,4 ms** después de un
acelerar y luego desconectar y **292,4 ms** con la sesión abierta. La primera versión de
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
| la tira de herramientas flotante | las herramientas que *este esquema* puede alcanzar y la herramienta derivada que es actualmente |
| la lectura del zoom | escala propia del escenario, reportada a través de `onViewChange` |
| Clases | la tecla de acceso rápido, el color de la clase y la geometría de cada clase declarada |
| Historia | `undoLabel` / `redoLabel` y botones que impulsan el mismo registro que los acordes |
| Etiquetas | la herramienta de clasificación, que es un panel y nunca el lienzo |
| Estado + Qué se salvaría | el documento y la carga útil exacta de `AnnotationCreate` que un host POST |

Cada uno de ellos está **fuera** de `@visionset/annotator`. El lienzo necesita una tienda, un
imagen y una clase activa y devuelve devoluciones de llamadas; no recupera nada, no encamina nada,
y no posee ninguna interfaz de usuario que un producto quisiera cambiar de estilo. Ese es el contrato incorporable, y el
La demostración es lo que lo mantiene honesto: un control que el paquete tuviera que poseer tendría que ser
Se construiría aquí primero y no encajaría.

### Una tira de herramientas sobre una herramienta que no existe

`core/interaction/tool.ts` es enfático: la herramienta **deriva de la clase activa y
nunca almacenado**. v1 almacenó ambos y utilizó dos mecanismos para evitar que estuvieran en desacuerdo. entonces
la tira no selecciona una herramienta, informa la derivada y una prensa mueve la
clase activa a una que deriva la herramienta solicitada. Dos consecuencias, ambas deliberadas:

- Una prensa cuya herramienta **ya está activa no es operativa.** El esquema de demostración declara dos bbox
  clases; con `pedestrian` presionado, el botón del cuadro ya está iluminado y se vuelve a señalar la clase
  en `vehicle` cambiaría silenciosamente la etiqueta de la siguiente forma.
- La tira enumera **un botón por geometría dibujable distinta**, creada a partir de
  `drawableGeometry`. Un `classification_tag` responde a `null` y la tira de demostración omite
  `mask` y `keypoints` porque su lienzo no tiene ninguna capa, por lo que las omisiones son
  visible más que teórica. `polyline` fue uno de estos hasta que el n.° 342 le dio una herramienta.

### `onViewChange`, y el único lugar predeterminado es una mentira

La lectura necesitaba la escala del escenario y el adaptador no tenía forma de entregársela. el nuevo
prop es de solo lectura y se llama **en el montaje**, a diferencia de `onAnnotationsChange` y
`onSelectionChange`, que deliberadamente no lo son.

La asimetría es el punto. Se entrega un documento *en*, por lo que el anfitrión ya conoce la inicial
uno. Una ventana gráfica no lo es: el ajuste se calcula en `useLayoutEffect` solo contra un panel recto
el componente puede medir, por lo que un host al que nunca se le informó tendría que mostrar `1` - y
100% es el único número que se garantiza que no será adecuado. `showcase.spec.ts` afirma la
lectura en comparación con la escala medida exactamente por esa razón; sin jsdom en esto
repositorio, un navegador es el único lugar donde se puede observar una llamada en tiempo de montaje.

Los **controles** de zoom (un par `−`/`+` que conduce el escenario desde afuera) necesitan un imperativo
manejar el adaptador todavía no se publica. Aterrizan en la barra superior que tiene algún lugar donde
ponlos (#56). Hasta entonces, los informes de lectura y la rueda, el pellizco y el accionamiento `mod+0`.

### La única salida deliberada del contrato visual

**El lienzo está oscuro.** Todo alrededor de la imagen sigue exactamente el contrato.
tarjetas blancas, bordes `#d0d7de`, naranja Robomous estrictamente como acento, escala de un tipo, pero
el entorno en el que se encuentra la imagen no. Un marco brillante alrededor de una fotografía cambia su
contraste aparente, razón por la cual cada herramienta de imagen incluye un tapete oscuro. Es una colchoneta y no una
segundo tema: lo único interactivo dibujado en él es la barra de herramientas, que es `muted`
panel de la paleta de luces.

`frontend/app/src/demo/theme.ts` contiene los tokens y registra esa excepción una vez, en lugar de
de seis componentes cada uno lo compone. **#128 reemplaza ese archivo** con `@visionset/ui-core`
real `tokens.css`: hoy un marcador de posición reemplazado cuyas superficies oscuras y acento azul
contradice el contrato. Los componentes encima no cambian cuando lo hace, porque
ya nombra intenciones en lugar de colores.

La página de referencia mantiene el antiguo cromo oscuro a propósito. Es un instrumento, los números del #49.
se grabaron contra él tal como está, y rediseñarlo cambiaría los tiempos de su marco
medida sin ningún motivo que nadie haya pedido.


## El panel lateral

`AnnotatorPanel` de `@visionset/ui-core` es la columna al lado del lienzo: **tres
regiones apiladas, sin pestañas**: clases, etiquetas, anotaciones, leídas de arriba a abajo como tres
respuestas sobre un cuadro (*qué puedo dibujar*, *qué es cierto para el cuadro completo*,
*qué he dibujado*). Está controlado completamente por `AnnotatorStore` la página que ya
retiene y no agrega una segunda puerta al documento: cada escritura es un comando que ya
existía, y la selección es una `Selection` vista dos veces en lugar de dos seguidas.

**Una etiqueta no es un objeto.** La lista de Anotaciones solo contiene formas dibujadas, filtradas por
`isTagAnnotation`. Solía contener todo el contenido del documento, por lo que cada etiqueta era un chip.
*y* una fila numerada: contada en `N objects` en ambos sitios de conteo y ofrecida una
botón ocultar que no oculta nada. Las etiquetas se asignan en su propia región, como
chips de selección múltiple: una etiqueta por clase y tantas clases como declare el esquema,
que es la regla del kernel (`DuplicateClassificationTag` tiene clave
`(asset, label_class)`) en lugar de uno que invente el panel.

Una región que no tiene nada que mostrar no se renderiza y su divisor va con ella, no
clase dibujable o sin clase de etiqueta. Las anotaciones son la excepción: un marco vacío es el
estado normal de uno nuevo, y lo dice con palabras.

**Las formas de una fila de clase son fichas y cada una es un objetivo de presión.** En una fila desarmada, una
chip arma a la clase *con esa forma*; en la fila armada cambia la forma y
nunca la clase. Sólo aparecen geometrías dibujables, por lo que nunca aparece una etiqueta. Una fila cuyo
nombre y chips no encajan envuelve los chips en una segunda línea en lugar de truncar una
controlar.

**Ocultar es una decisión de vista.** El documento principal no tiene ningún indicador `hidden` y no debe
hacer crecer uno: la ocultación es por espectador y por sesión, y un campo viajaría a la API
y cambiar un hash de lanzamiento. `AnnotatorCanvas` toma un accesorio `hiddenIds` en su lugar y
filtra tanto lo que dibuja ** como ** el documento con el que la máquina prueba,
porque una forma que no puedes ver no debe tragarse una prensa. `withoutHidden` devuelve el
*mismo objeto* cuando no hay nada oculto, que es lo que mantiene la capa comprometida
`memo` se retira durante un arrastre.

Mantenga ese conjunto en estado. Un `Set` recién asignado en cada renderizado anula la nota
antes de consultarlo: hallazgo `skipId` del n.° 49, un accesorio más.


## La página de anotaciones

`AnnotationPage` de `@visionset/ui-core` es toda la superficie de anotación del navegador,
y vale la pena conocer tres de sus decisiones antes de cambiarlo:

- **El esquema es la versión fijada del lote**, obtenida por número. el proyecto
  El esquema activo es una pregunta diferente que a menudo tiene una respuesta diferente.
- **El navegador es la lista de activos del lote filtrada al trabajo**, no
  `next_pending_assets`: esa ruta reparte activos *pendientes*, por lo que se reduce a medida que
  El trabajo está hecho y no se puede volver atrás.
- **Las ediciones se guardan automáticamente.** El cronómetro espera un fotograma inactivo y la navegación se guarda.
  ediciones pendientes antes de continuar. Utilice <kbd>Ctrl/⌘ S</kbd> para guardar inmediatamente. La barra de herramientas
  informa el estado de guardado y el navegador advierte antes de cerrar una página con ediciones no guardadas.

Los controles de zoom llegan al identificador `viewRef` de `AnnotatorCanvas`, cuyo `fit()` es el mismo
implementación `mod+0` se ejecuta: un comportamiento, dos puertas, razón por la cual el acorde es
todavía interceptado por el adaptador en lugar de reenviado.


## La paleta de herramientas

`ToolPalette` de `@visionset/ui-core` es la franja flotante a la izquierda del lienzo.
borde. Es una **segunda** implementación de la misma regla que la del showcase.
`demo/ToolStrip.tsx`, deliberadamente: toda la afirmación del escaparate es que el motor
se envía sin cabeza, sin Tailwind, sin fichas, sin cromo, por lo que es un escaparate de importación
La interfaz de usuario del producto demostraría lo contrario. Lo que los dos comparten es la regla.
a continuación, no un archivo.

**La tira informa la herramienta; no contiene uno.** `toolFor` deriva la herramienta
de la clase activa y nada lo almacena (`core/interaction/tool.ts`), por lo que un
Al presionar se mueve la *clase* a una que derive la herramienta solicitada. Dos consecuencias
se caen y ambos soportan carga:

- Una prensa cuya herramienta **ya está activa no es operativa**. Dos clases de bbox son una
  herramienta bbox, y volver a señalar la clase cambiaría silenciosamente cuál es la siguiente forma
  etiquetado sin mover la herramienta. Elegir *qué* clase es el trabajo de la pestaña Etiquetas.
- La tira enumera un botón por **geometría dibujable** distinta, desde
  `drawableGeometry`: nunca uno por clase y nunca una lista codificada. un
  `classification_tag` responde `null` y no obtiene ninguna herramienta de lienzo; `polyline` lo hizo hasta el n.° 342,
  y `keypoints` hasta la herramienta de pose.

**Sin él, la página se abría en un modo en el que arrastrar no hacía nada** (#198). el
la página comienza sin una clase activa, por lo que `toolFor` responde `select`; la capacidad era
accesible desde la pestaña Etiquetas y la fila de dígitos, pero ninguno es detectable desde
el lienzo, y ninguno es una herramienta. #145 registró la misma ausencia que la ergonomía,
lo cual fue demasiado generoso.

**Una pulsación de paleta llega a la máquina un tic más tarde que un dígito.** El clic
establece el estado de React y el efecto de `AnnotatorCanvas` distribuye `tool-changed` en el
siguiente renderizado, donde VSPACEHOLDER2END se envía de forma sincrónica. Cualquier cosa que impulse el
La paleta en una prueba espera en el propio `data-active` del botón en lugar de en un temporizador.

**Los botones rechazan el foco.** `AnnotatorCanvas` lee el teclado por sí solo
raíz, por lo que una pulsación de herramienta que tomara el foco dejaría cada acorde muerto hasta que el
El usuario volvió a hacer clic en la imagen: el error silencioso número 47 se encontró con el otro.
dirección. `mousedown` es donde un navegador mueve el foco, así que ahí es donde está
se negó.

El acceso directo en cada información sobre herramientas son las respuestas de **dígito** `hotkeyForClass`, no las de v1.
`B`/`P`: esta compilación vincula clases a la fila de dígitos
(#46), e imprimir una clave que no hace nada sería peor que no imprimir nada.


## La ventana gráfica mínima

La página de anotaciones tiene un piso, y decirlo es la característica. Abajo
**`ANNOTATOR_MIN_VIEWPORT_PX` (768, un iPad estándar en vertical y Tailwind's
`md`)** muestra una explicación en lugar del editor: cuál es el mínimo, por qué
hay uno y un camino de regreso al lote (#184).

El número es 768 en lugar de algo medido con los once controles de la barra superior.
porque tiene que estar de acuerdo con el punto de interrupción en el que ya se acumulan todas las demás pantallas.
Un segundo número haría que el anotador desapareciera en un ancho donde nada más
cambiado, lo cual es un límite que nadie puede predecir desde fuera.

**Sigue la ventana gráfica, nunca el dispositivo.** `matchMedia`, no es un agente de usuario
leer: rotar una tableta, arrastrar una ventana del escritorio para estrecharla y abrir todas las herramientas de desarrollo
cruzar este límite sin cambiar el dispositivo, y un olfateo llamaría a 1400px
iPad Pro, un teléfono y una ventana de escritorio de 700 px, una estación de trabajo. Es una *suscripción*
a través de `useSyncExternalStore` en lugar de una lectura en el montaje, por lo que no hay ventana
en el que la página cree una respuesta obsoleta.

**No hay nada montado ni oculto.** El cheque se encuentra en el archivo exportado.
`AnnotationPage` y todo el cuerpo anterior se movió a `JobScreen`, por lo que bajo
En el piso no hay tienda, ni lona ni motor, porque `AnnotatorCanvas`
mide su panel para obtener el zoom de ajuste, y un lienzo dispuesto dentro de un
El ancestro `display: none` mide **cero**. Un tratamiento sólo con CSS dejaría al
editor sosteniendo un zoom, nadie eligió el momento en que alguien amplió la ventana.

La explicación ejecuta exactamente dos lecturas (trabajo → lote), por lo que puede ofrecer la forma
fuera y nada más. En un teléfono no hay ningún riel al lado de esta página y, en un
pestaña nueva, sin historia detrás, por lo que una explicación sin salida sería la muerte
El final n.° 199 se eliminó en todos los demás lugares.

**Nada más en el producto gana terreno.** Las listas y formularios son
utilizable en un teléfono y permanecer así; `e2e/viewport.spec.ts` los conduce a 390px
y lo afirma.
