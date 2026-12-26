# Esquemas de anotación

El esquema de anotación de un proyecto define las clases que puedes etiquetar, las geometrías que
admite cada clase y los atributos que puede llevar una etiqueta. Un proyecto empieza sin esquema.
Usa `SchemaService` para publicar la versión 1 y las versiones posteriores. Cada versión publicada
es inmutable.

```python
from visionset.kernel.domain import Attribute, GeometryType, LabelClass
from visionset.kernel.services import ProjectService, SchemaService, WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    project = ProjectService(workspace).create("Speed limits")
    schemas = SchemaService(workspace)

    sign = LabelClass(
        name="sign",
        # A set: the same sign is worth boxing at the end of the street and
        # worth outlining close up, and it is one class either way.
        geometries=(GeometryType.BBOX, GeometryType.POLYGON),
        attributes=[
            Attribute(name="occluded", kind="boolean", default=False),
            Attribute(name="weather", kind="select", options=["dry", "wet"]),
        ],
    )
    lane = LabelClass(name="lane", geometries=(GeometryType.POLYGON,))

    published = schemas.create_version(project.id, [sign, lane])
    published.published.version  # 1
    published.advanced_batches  # the open batches this version took with it

    schemas.get_active(project.id)  # the highest version
    schemas.get(project.id, 1)  # any version, forever
    schemas.list_versions(project.id)  # oldest first
    schemas.allowed_geometries(project.id)  # {BBOX, POLYGON} — the union, not the test
```

**Por HTTP:** `POST`/`GET /projects/{project_id}/schema/versions`,
`GET /projects/{project_id}/schema/versions/{version}` y `GET /projects/{project_id}/schema` para la
versión vigente. Restringir requiere `?allow_destructive=true`, igual que `allow_destructive=` aquí.
`compare` también tiene una: `GET /projects/{project_id}/schema/compare?from={n}&to={m}` devuelve la
clasificación de abajo, que es lo que muestra un historial de versiones y lo que un cliente lee
antes de decidir si necesita la opción. `allowed_geometries` todavía no tiene ruta:
la tendrá cuando una interfaz la
necesite. Consulta [api.md](api.md).

**Por MCP:** `get_schema`, `create_schema_version`, `compare_schema_versions` y
`preview_schema_change`. El penúltimo es lo que un agente lee antes de `repin_batch`
([batches.md](batches.md)); el último es el primer uso de `preview` en cualquier parte: planificar
antes de aplicar importa sobre todo en la interfaz que no puede ver las consecuencias de un cambio
hasta haberlo hecho, así que un agente obtiene el diff antes de decidir si necesita
`allow_destructive`. Consulta [mcp.md](mcp.md).

## Las versiones van de 1 a N y ninguna cambia

La siguiente versión es una más que la mayor almacenada, así que los números no tienen huecos ni
se reutilizan. `create_version` siempre **inserta** (este servicio no tiene `update` ni `delete`)
y los modelos de dominio están congelados, así que una versión rehidratada no se puede editar ni
por accidente:

```python
schema = schemas.get(project.id, 1)
schema.version = 2  # ValidationError
schema.classes[0].name = "x"  # ValidationError
```

Ese es el sentido de todo el diseño. Cada `Annotation` registra la `schema_version` con la que se
creó, así que una versión leída dentro de tres hitos sigue diciendo exactamente lo que decía
cuando se creó la etiqueta. Una versión editable convertiría ese registro en una suposición.

Las filas de esquema solo se eliminan como parte de la eliminación de su proyecto, por el
`ON DELETE CASCADE` de la base de datos: consulta [projects.md](projects.md).

## Publicar el contrato ya vigente no escribe nada

`create_version` compara las clases que recibe con las de la versión activa y, cuando son
idénticas, devuelve esa versión y no inserta ninguna fila:

```python
first = schemas.create_version(project.id, [SIGN])
again = schemas.create_version(project.id, [SIGN])
assert again == first  # one version, not two
```

No es un rechazo: la llamada tiene éxito, y la versión que quien llama tiene después es la
vigente, que es lo único que pidió. Por HTTP la respuesta es `201` en ambos casos: la API declara
una sola respuesta 2xx por operación, y un cliente que se bifurcara según «¿tuvo éxito?» no vería
diferencia en ningún caso.

**Idénticas significa que las clases resultan iguales al compararlas**: nombres, geometrías,
colores, atributos y orden. A propósito, *no* es la misma pregunta que un diff vacío:
[aditivo frente a destructivo](#additive-versus-destructive) clasifica si las anotaciones
existentes sobreviven e ignora `color` deliberadamente, así que condicionar esto al diff
respondería «guardado» a alguien que cambió una muestra de color y luego descartaría el color. La
igualdad implica un diff vacío y nunca al revés, así que el diff sigue siendo la única definición
de *cambió de una forma que importa*.

Solo se compara la versión **activa**. Volver a publicar las clases de una versión anterior es un
cambio real (es lo que es una reversión), y responder con esa versión antigua dejaría vigente la
más nueva.

`description` y `provenance` no forman parte de la comparación, porque no forman parte del
contrato. Un guardado que solo cambia el mensaje de commit no hace nada, y el mensaje no se
registra: no hay versión que describir.

## Una versión dice por qué existe y cuándo

```python
schemas.create_version(project.id, classes, description="split 'vehicle' into car and truck")
```

`description` es el **mensaje de commit** de la versión, y el servicio asigna `created_at` al
publicar. Juntos permiten leer un historial de versiones como una historia y no como un montón de
listas de clases.

**La descripción se escribe una vez y nunca se puede editar.** No es una función que falte: es la
regla de inmutabilidad de toda esta página, aplicada a un campo más. No hay `update` en
`SchemaService`, no hay ruta `PATCH` y el modelo está congelado, así que las tres puertas necesarias
no existen, a propósito:

```python
version = schemas.get(project.id, 1)
version.description = "second thoughts"  # ValidationError
```

Una discusión continua y editable *sobre* una versión es una función distinta y no corresponde a
un artefacto congelado. Escribe la descripción como escribirías un mensaje de commit: para quien
la lea más tarde, no para ti esta tarde.

Una descripción en blanco es válida y se almacena como `None` (un mensaje de commit vacío es algo
común de publicar), así que esto no es
[`normalize_name`](../../src/visionset/kernel/domain/names.py) y no rechaza. Lo que *sí* toma de esa
regla es la limpieza: normalizada con NFC y sin espacios sobrantes, en un validador del modelo de
dominio, para que ninguna puerta pueda escribir una sin limpiar.

**`description` es `None` cuando nadie escribió una, y nada la inventa.** `SchemaService` asigna
`created_at` en la publicación, el único momento en que puede responderse con honestidad:
una marca de tiempo tomada en cualquier otro lugar indica cuándo alguien ejecutó algo, no cuándo
se escribió la versión, y una marca errónea pero verosímil es peor que un vacío reconocido porque
nada posterior puede saber que está mal. `Asset.ingested_at` tomó la misma decisión por la misma
razón.

## Una versión también dice qué tipo de trabajo la publicó

```python
schemas.create_version(project.id, classes, provenance=SchemaProvenance.CURATED)
```

`provenance` es `curated`, `annotation` o está ausente. Existe porque, de lo contrario, un
historial de versiones se vuelve ilegible: un proyecto anotado durante una semana acumula una
versión por cada clase que alguien resultó necesitar, y esas sepultan las pocas que una persona
realmente se sentó a diseñar. Una interfaz que lee el historial colapsa las versiones
`annotation` consecutivas en una fila y muestra cada una de las demás por separado.

**Lo que hace incidental a una versión es la interfaz de la que vino, nunca el tamaño del
cambio.** Un guardado de una sola clase en el editor de esquemas es `curated`; un guardado de una
sola clase desde el diálogo de añadir clases del editor de anotaciones es `annotation`. Así que
cada escritor declara su propia respuesta y el kernel la almacena tal cual:

| Escritor | Registra |
| --- | --- |
| La sección Classes del navegador | `curated` |
| `visionset schema apply` | `curated`, salvo que quien llama pase `--provenance` |
| `create_schema_version` por MCP | `curated`, salvo que quien llama pase `provenance` |
| El diálogo de añadir clases del editor de anotaciones | `annotation` |
| Una llamada al SDK que no dice nada | ausente |

Nada lo infiere, porque nada más puede hacerlo: lo único que sabe qué tipo de trabajo se está
haciendo es la interfaz que la persona está usando. No es un control, no aparece en un
[diff](#additive-versus-destructive), y dos versiones que solo difieren en la procedencia son el
mismo contrato.

**Ausente no es un tercer tipo: significa que nadie lo dijo**, y quien lee la agrupa con
`curated`. Toda versión publicada antes de que existiera este campo está ausente y nada las
completa retroactivamente: ninguna compilación registró jamás qué interfaz publicó una versión,
así que la alternativa es adivinar, y un historial que agrupa según una suposición se equivoca con
total confianza justo en los hitos que alguien lo abrió para encontrar. Mostrar una versión que merecía
colapsarse es el error menor.

> **Dos cosas distintas se llaman procedencia**, y se refieren a entidades distintas.
> Esta está en una **versión del esquema** y dice si la *versión* se diseñó o surgió del
> etiquetado. [`Annotation.provenance`](annotations.md) está en una **etiqueta** y dice si la
> *caja* la dibujó una persona, la produjo un modelo o se importó. Comparten una palabra y nada
> más; ninguna se puede derivar de la otra.

## La versión activa se deriva, no se almacena

`get_active` devuelve la versión más alta. No hay columna `active`, porque los números de versión
ya contienen ese dato y una segunda copia sería algo más que mantener sincronizado. Un proyecto
que aún no tiene esquema lanza `SchemaNotFound`: es el estado inicial normal, no un daño.

## Geometrías que puede usar una clase

**Una clase acepta un conjunto, no una sola.** `LabelClass.geometries` no está vacío, no tiene
duplicados y se guarda siempre en el mismo orden; una anotación lleva **una** de ellas, y
`AnnotationService` comprueba la pertenencia al conjunto de *esa clase*. Esto reemplaza el dividir
`car` en `car` y `car_polygon` para etiquetar el mismo objeto de dos maneras: dos clases que
significan una sola cosa, que luego cada consumidor posterior tiene que volver a unificar.

A propósito, ese orden resulta de ordenar y no lo define el autor. `release.canonical_bytes` vuelca
las geometrías directamente en el documento cuyo hash calcula, así que un conjunto cuyo orden dependiera de cómo
lo escribió quien llama haría que dos esquemas idénticos produjeran dos hashes de release
distintos. El orden de las *clases* lo define el autor y se conserva; el orden de las geometrías
no tiene significado y nadie puede atribuirle uno.

`GeometryType` nombra nueve geometrías, y cada una tiene un modelo en la unión `Geometry`: `bbox`,
`obb`, `polygon`, `polyline`, `mask`, `keypoints`, `polyline_3d`, `cuboid_3d` y
`classification_tag`. `IMPLEMENTED_GEOMETRIES` se lee *a partir de* la unión, así que publicar una
variante la amplía sin una segunda edición, y `create_version` rechaza con `UnsupportedGeometry` una
clase que nombre algo fuera de ella. Hoy ese conjunto es todo `GeometryType`, así que ninguna clase
puede llegar al rechazo; se mantiene para el próximo miembro que se añada al enum antes de que su
modelo se incorpore a la unión.

`GET /geometries` publica el mismo conjunto, así que un cliente que ofrece formas lo lee en vez de
mantener una copia: el selector del editor de esquemas no tiene una lista propia.

Un documento escrito antes de que esto fuera plural escribe el campo como `geometry`, en
singular. `LabelClass` lee uno y lo convierte en un conjunto de un elemento, por eso #584 **no
necesitó ninguna migración**: las clases del esquema viven en una columna JSON y los manifiestos
de release las contienen tal cual, así que cada versión almacenada y cada release publicada sigue
cargando. El cuerpo REST deliberadamente *no* acepta la clave antigua: al cliente que la envía se
le informa, en vez de reinterpretarla en silencio.

Declarar una clase cuya geometría no tiene implementación crearía una clase que nadie podría
etiquetar jamás. Rechazarla en el esquema es mejor que descubrirlo con la primera anotación.

### Una clase de puntos clave puede nombrar sus puntos y unirlos

**`keypoints` (#1158) es un conjunto ordenado de puntos en píxeles, opcionalmente descrito por una
especificación.** Una clase que lo acepte puede llevar `keypoints`, una especificación opcional de
dos campos:

```json
{ "name": "person", "geometries": ["keypoints"],
  "keypoints": { "names": ["nose", "left_eye", "right_eye"], "skeleton": [[0, 1], [0, 2]] } }
```

| Campo | Regla |
| --- | --- |
| `names` | los puntos en orden; al menos uno; cada uno sin espacios sobrantes y no en blanco; únicos sin distinguir mayúsculas |
| `skeleton` | aristas no dirigidas como pares de índices `[i, j]` sobre `names`; enteros estrictos dentro de rango, sin autoenlaces, sin pares repetidos en ningún orden. Indica cómo se dibujan los puntos y no restringe ninguna coordenada |

Una especificación en una clase cuyas geometrías no incluyen `keypoints` se rechaza, y una
especificación no válida es un 422 `VALIDATION_ERROR`. Un borrador del esquema contiene la
especificación sin exigencias estrictas y la valida al publicarse. Se almacena en la versión del
esquema, así que queda fijada con ella, y se omite cuando no está definida, de modo que un esquema
o manifiesto escrito antes de ella conserva sus bytes y su hash.

**La regla de cantidad.** Con una especificación, una anotación de puntos clave debe llevar
exactamente `len(names)` puntos, donde el punto `i` es `names[i]`, o se rechaza con
`KEYPOINT_COUNT_MISMATCH` (422); el control de release vuelve a comprobar la cantidad contra el
esquema activo. Sin especificación se acepta cualquier cantidad de al menos uno. El editor de
anotaciones coloca y corrige poses solo contra una clase que declara nombres, en ese orden; una
clase sin ellos se rechaza indicando el motivo, y una pose almacenada cuya cantidad no sea la de
la especificación se muestra bloqueada y se conserva tal como está almacenada.
Consulta [anotaciones](annotations.md#keypoints-are-an-ordered-list-of-named-positions).

**Evolución.** La posición es la identidad, así que cambiar lo que significa una posición es
destructivo para las anotaciones de puntos clave de la clase y está protegido por la misma
comprobación de huérfanas que eliminar una geometría:

| Cambio en una clase que aceptaba `keypoints` | Tipo |
| --- | --- |
| se añade una especificación | destructivo |
| cambia `names`: renombrados, añadidos, eliminados o reordenados | destructivo |
| solo cambia `skeleton` | aditivo |
| se elimina la especificación | aditivo |
| se añade la geometría `keypoints` junto con una especificación | aditivo |

La protección considera la clase y la geometría, no la cantidad de puntos: no pregunta si una
etiqueta existente ya lleva tantos puntos como nombra la nueva especificación. Así, añadir una
especificación a una clase, o renombrar, añadir, eliminar o reordenar sus `names`, se rechaza con
`SCHEMA_CHANGE_WOULD_ORPHAN` mientras exista **cualquier** etiqueta `keypoints` de esa clase,
incluso una cuya cantidad encajaría, y `allow_destructive` no lo levanta. Una vez que no queda
ninguna etiqueta así, el cambio es una restricción normal que solo necesita `allow_destructive`.
Primero elimina o vuelve a dibujar esas etiquetas; un proyecto sin ninguna cambia la
especificación libremente.

**`mask` (#1162): un raster codificado por longitud de secuencias (RLE) sobre todo el activo.**
Una clase puede declararla, y `GET /geometries` la lista, ya que lee la unión; la CLI y MCP no
tienen un listado de geometrías propio, pero ambos la aceptan dondequiera que una clase nombre sus
formas. Una anotación `mask` es una instancia de una clase; consulta
[anotaciones](annotations.md#a-mask-is-run-length-encoded-pixels-over-the-whole-asset). Es una
forma 2D: un escaneo la rechaza, y el editor de anotaciones pinta, borra y revisa máscaras con su
pincel.

**`obb` (#1160) es una caja rotada en píxeles**, un centro, dos longitudes de lado y un ángulo,
almacenada en una única forma canónica (consulta
[anotaciones](annotations.md#a-rotated-box-is-a-centre-a-size-and-an-angle)). Es una forma 2D como
`bbox`, nunca una 3D: el navegador la dibuja, mueve, redimensiona y rota sobre una imagen, y un
escaneo la rechaza. No es una `bbox` alineada a los ejes con un campo extra: una clase que declara
`bbox` no acepta una `obb`, y ninguna interfaz convierte una en la otra sin decirlo.

**`polyline_3d` (#1038) y `cuboid_3d` (#1045) se dibujan solo en escaneos.** Cada una es una clase
como cualquier otra para el SDK, REST, MCP y la CLI. En un escaneo de nube de puntos el navegador
dibuja, edita y guarda ambas (consulta [el editor de
escaneos](ui/annotator.md#editing-cuboids-and-polylines-on-a-scan)); en una imagen no tiene
herramienta para ninguna, y carga una tarea que contenga una y la guarda intacta. Los importadores
`kitti` y `nuscenes` escriben etiquetas `cuboid_3d` en los escaneos que importan, y un proyecto sin
esquema obtiene sus clases del dataset (consulta [import.md](import.md)). El editor de esquemas
ofrece ambas como **3D box** y **3D polyline** bajo *Drawn as* (consulta [el editor de
esquemas](browser-workflows.md#the-schema-editor-and-the-three-409s)), junto a las formas de imagen:
una clase puede declarar geometrías 2D y 3D a la vez, y cuáles puede tomar una etiqueta se decide
por activo al escribirla. Consulta
[anotaciones](annotations.md#a-3d-polyline-is-read-against-a-calibration) y [los campos del
cuboide](annotations.md#a-3d-cuboid-is-a-center-a-size-and-a-yaw).

**`polyline` está completa de extremo a extremo.** Se incorporó a la unión en #223 para que
funcionen los datasets de carriles (el SDK, la API REST y MCP aceptan una, y
`visionset.formats.lanes` exporta cinco formatos de carriles a partir de ella), y su herramienta de
dibujo interactivo llegó en #342, así que un carril se dibuja, se selecciona y se edita en el lienzo
como cualquier otra forma. Una clase de polilínea es una clase común sin importar cómo se complete: a
mano, con un script o con un agente y una persona que revisa. Una polilínea también puede registrar
la visibilidad por vértice (#352): el esquema no declara nada adicional para ello; consulta
[anotaciones](annotations.md#a-polyline-may-say-which-of-its-vertices-are-visible).

**`classification_tag` ahora también tiene una vía de exportación.** Siempre se pudo declarar y
etiquetar, pero hasta que existió `visionset.formats.classification` no tenía adónde ir en la
exportación: todos los demás formatos instalados tienen una rama que descarta directamente un
tag de clasificación, al no tener dónde poner una etiqueta sin ubicación. El nuevo
plugin lo escribe como un
CSV multietiqueta, una fila por anotación de tag de clasificación, con `classes.txt` que
nombra la porción del esquema que admite tags de clasificación.

### Regiones de texto

**Una región de texto es una geometría 2D existente, y una clase puede decir cuál de sus
atributos es el texto (#1713).** Una clase dibujada solo como `bbox`, `obb` o `polygon` puede
llevar `text`, una designación que nombra atributos que la misma clase declara:

```json
{ "name": "word", "geometries": ["obb"],
  "attributes": [{ "name": "text", "kind": "string" },
                 { "name": "legible", "kind": "boolean" },
                 { "name": "order", "kind": "number" }],
  "text": { "transcription": "text", "legibility": "legible", "reading_order": "order" } }
```

- `transcription` (obligatorio) nombra un atributo `string`. Una cadena vacía es una lectura válida.
- `legibility` (opcional) nombra un atributo `boolean`: `true` es legible y `false` es una región
  ilegible o que se ignora en el entrenamiento, nunca una transcripción vacía. Un `select` no
  puede decir qué opción significa ilegible, así que una legibilidad de tipo select se rechaza.
- `reading_order` (opcional) nombra un atributo `number`.
- Los tres nombres son atributos distintos, y cada uno debe existir en la clase con el tipo que
  requiere.
- Una clase que también acepta `mask`, `keypoints` o cualquier otra geometría no puede llevar `text`.

Todo esto se rechaza como error de validación al construir la clase, con la redacción del kernel.
La designación queda fijada con la versión del esquema como cualquier otro campo de la clase, y una
clase sin ella se serializa exactamente como antes, así que las versiones y los manifiestos de
release existentes conservan sus bytes. Una release cuyas clases designan texto usa la versión 18
del manifiesto.

**Cómo se lee la designación.** `read_text_region` del kernel es la única lectura de los atributos
de una región: una transcripción es `None` cuando no se ha leído y `""` cuando se leyó como vacía,
una región es ilegible solo cuando su atributo booleano de legibilidad es `false`, y una región
espera una lectura cuando no se ha leído y no es ilegible. Una región marcada como ilegible no
está obligada a llevar una transcripción, salvo que el propio esquema haga ese atributo
`required`. REST, la CLI y MCP leen y escriben todo mediante los `attributes` habituales de una
anotación, sin ninguna operación propia, y el editor del navegador añade un campo de
transcripción, un interruptor de ilegible y una marca *Needs a transcription*
([el editor de anotaciones](ui/annotator.md)).

**Los exportadores la leen.** Un exportador que declara `writes_text` lleva la transcripción, y
todos los demás formatos reportan `transcription` como no incluida y piden consentimiento siempre
que una etiqueta que escribirían sea de una clase así
([releases](releases.md#the-icdar-2015-format)); `icdar2015` es el que la lleva, y también la vuelve
a leer. El aumento de datos rechaza las operaciones que falsearían una transcripción
([preprocessing](preprocessing.md)), y una ejecución de reconocimiento de texto escribe en el
atributo designado
([inference](architecture/backend/inference.md#a-recognizers-texts-are-written-into-a-text-class)),
aunque no se admite ningún checkpoint para ello, así que ningún modelo sugiere una transcripción.
Consulta [una transcripción es un atributo de una región de
texto](architecture/decisions/a-transcription-is-an-attribute-of-a-text-region.md).

**Evolución.** Todo cambio a una designación es aditivo: obtener una, añadir un rol, quitarlo o
moverlo a otro atributo. Los atributos conservan sus valores y nada almacenado queda huérfano, así
que no se aplica ninguna protección y los lotes fijados a la versión anterior avanzan como con
cualquier cambio aditivo. Eliminar o cambiar el tipo de un atributo designado se rechaza, salvo que
la designación cambie o se elimine en la misma versión.

### Las categorías con las que un selector las agrupa

Las nueve se dividen en dos familias, y la agrupación es **solo de presentación**: el kernel no
tiene el concepto de categoría y no recibe ninguno (#375). "Basic Computer Vision" contiene las
geometrías que produce una tarea de imagen común: `bbox`, `obb`, `polygon`, `mask`, `keypoints` y
`classification_tag`. "Robotics and AD" contiene las que describen una escena que la cámara por sí
sola no te da: `polyline` para carriles, `polyline_3d` (#1038) y `cuboid_3d` (#1045).

El mapa vive en `frontend/ui-core/src/data/geometryCategory.ts`, declarado total sobre la unión
`GeometryType` generada, así que un décimo miembro hace fallar la compilación del frontend hasta
que alguien lo categorice. Nada en la API pública lleva una categoría, y la declaración de
capacidades de un exportador nunca nombra una: `supported_geometries` es por geometría, porque un
exportador de carriles admite `polyline` y no ha dicho nada sobre `cuboid_3d`.

`allowed_geometries` es la otra cara, derivada de la misma manera: la **unión** entre las clases de
una versión. Responde a *¿qué puede dibujar este proyecto?* y deliberadamente **no** es la
comprobación por la que pasa una escritura: una anotación se juzga contra los `geometries` de su
propia clase, frente a los cuales la unión es más amplia en cuanto dos clases aceptan formas
distintas. Los valores discriminadores de la unión *son* miembros de `GeometryType`, así que nada
traduce entre ellos.

## Publicar pone al día los lotes abiertos

Un lote se juzga contra la versión que fijó al aprobarse, y esa versión fijada antes solo se movía
cuando alguien lo pedía. **Ahora una versión que solo amplía el contrato se lleva consigo todos los
lotes abiertos**, en la misma transacción que la publica (#381), y `create_version` responde con
los lotes que movió para que una interfaz pueda decirlo en vez de dejar que se descubra.

Todo el argumento de seguridad es la sección de abajo: aditivo significa que toda anotación válida
bajo la versión anterior es válida bajo la nueva, así que un contrato más amplio no puede invalidar
nada ya dibujado. Una versión que **restringe** no mueve nada, con o sin `allow_destructive`: esa
opción dice *publica esto*, nunca *y arrastra todos los lotes abiertos con ello*, y cruzar una es
`BatchService.repin`, juzgado contra las etiquetas propias de un solo lote. Consulta
[batches.md](batches.md).

Publicar el contrato ya vigente no escribe nada y, por tanto, no mueve nada: una operación que no
escribe nada no puede tener efecto.

## Aditivo frente a destructivo

Una sola pregunta traza la línea, y es la misma en la que se apoya el párrafo anterior: **¿una
anotación que era válida bajo la versión anterior sigue siendo válida bajo esta?**

| Cambio | Tipo |
| --- | --- |
| Clase añadida | aditivo |
| Clase eliminada | **destructivo** |
| Clase renombrada | **destructivo** (una eliminación) más una adición |
| Clase con otras mayúsculas (`car` → `Car`) | **destructivo**: un cambio de nombre, y el diff lo dice |
| Geometría añadida a una clase | aditivo |
| Geometría eliminada de una clase | **destructivo** |
| Color de clase cambiado | no es un cambio en absoluto |
| Atributo opcional añadido | aditivo |
| Atributo obligatorio añadido | **destructivo** |
| Atributo eliminado | **destructivo** |
| El atributo pasó a ser obligatorio | **destructivo** |
| El atributo pasó a ser opcional | aditivo |
| Tipo de atributo cambiado | **destructivo** |
| Opción de `select` añadida | aditivo |
| Opción de `select` eliminada | **destructivo** |
| Valor predeterminado de atributo cambiado | aditivo |
| Atributos reordenados | no es un cambio en absoluto |

Las clases y los atributos se emparejan por **nombre exacto**, por eso un cambio de nombre se lee
como una eliminación más una adición. Parece con pérdida hasta que recuerdas que
`Annotation.label_class` también se compara como cadena exacta: un cambio de nombre realmente deja
huérfana cada anotación bajo el nombre antiguo. El kernel no puede ver la intención, y adivinarla
sería adivinar con las etiquetas de alguien.

Una versión publicada necesita al menos una clase: una vacía (normalmente un `[]` por error) se
rechaza como `InvalidSchema`. Un borrador puede seguir vacío; solo se rechaza la publicación.

Dentro de una versión, los nombres de clase deben ser únicos sin distinguir mayúsculas, por la
misma razón: `Car` junto a `car` son dos clases que se leen como una para todos excepto el código.
Esa regla también es lo que hace que un cambio de mayúsculas sea el único cambio de nombre cuya
intención no es una suposición: una versión no puede contener ambas, así que `car` saliendo cuando
llega `Car` solo puede ser un cambio de nombre. El veredicto no cambia (las etiquetas siguen
llevando `car`), pero el `detail` del cambio nombra el cambio de mayúsculas y su costo, así que una
interfaz lo explica en vez de reportar una eliminación que nadie hizo. Un cambio de mayúsculas
con etiquetas bajo el nombre antiguo se rechaza como cualquier eliminación; cambia las mayúsculas
antes de etiquetar o conserva la forma original.

El clasificador vive en `kernel/domain/schema_diff.py` y es puro: entran dos secuencias, sale un
veredicto. `preview` lo ejecuta contra la versión activa sin escribir, y añade la mitad que el
clasificador no puede saber (qué clases descartadas ya tienen etiquetas), para que una interfaz
advierta antes de pedirlo:

```python
preview = schemas.preview(project.id, proposed)
preview.diff.is_destructive  # True   - needs allow_destructive
preview.diff.destructive_classes  # frozenset({'lane'})
preview.is_refused  # False  - and no flag would change that if True
preview.blockers  # () - or (ClassCount(label_class='lane', ...),)
```

**`is_destructive` e `is_refused` son preguntas distintas**, y confundirlas es el bucle que
`SchemaChangeWouldOrphan`, al quedar fuera de la jerarquía de `DestructiveSchemaChange`, existe
para evitar: la primera se responde pasando una opción, la segunda con nada en absoluto.
`blockers` es la misma estructura que `SCHEMA_CHANGE_WOULD_ORPHAN` pone en su `detail`, así que un
solo renderizador sirve la advertencia y el rechazo.

La vista previa es orientativa: nada se bloquea, así que una etiqueta escrita entre la vista previa
y la publicación hace que la publicación rechace, y ese rechazo es el que manda. Lo que elimina es
la ida y vuelta que estaba condenada antes de enviarse.

`compare(project_id, from_version, to_version)` hace lo mismo entre dos versiones almacenadas, en
cualquier dirección.

## Dos controles para restringir el contrato

```python
schemas.create_version(project.id, narrower)  # DestructiveSchemaChange
schemas.create_version(project.id, narrower, allow_destructive=True)  # → next version
```

La opción es `allow_destructive`, **no** `confirm`. Protegen cosas distintas y no deberían
capturarse con un solo `except`: `confirm` está antes de destruir datos (consulta
`ProjectService.delete`), y esta está antes de restringir un contrato, cuyo remedio habitual es
«escribe una versión más amplia», no «di que sí con más fuerza».

Un lote abierto conserva la versión que fijó, así que una versión destructiva se puede publicar
antes de que ese lote escriba otra anotación. Su anotación posterior es válida bajo la versión
fijada del lote, no bajo el esquema activo más reciente. Si ese contenido se promueve, la
publicación de la release lo valida contra el esquema activo y rechaza la release con los conteos
por clase afectada hasta reconciliar el contenido.

El segundo control no tiene ninguna opción cuando el cambio propuesto dejaría huérfanas
anotaciones que la vía de publicación de esquemas debe conservar:

```python
# annotations already exist under 'lane'
schemas.create_version(project.id, without_lane, allow_destructive=True)
# → SchemaChangeWouldOrphan: annotations already exist under 'lane' (37)
```

Aún no existe la migración de anotaciones a una versión nueva y, hasta entonces,
el kernel rechaza en vez de dejar etiquetas apuntando a una clase que el contrato ya no
describe. `SchemaChangeWouldOrphan` deliberadamente **no** es una subclase de
`DestructiveSchemaChange`: quien llama, si capturara la clase base y reintentara con la opción,
entraría en un bucle infinito.

El orden importa: las etiquetas se cuentan antes de reportar la opción faltante. A un rechazo que
pide `allow_destructive` nunca le sigue un `SchemaChangeWouldOrphan` seguro una vez pasada la
opción: cuando ya hay etiquetas que dependen de lo que el cambio descarta, el primer rechazo es el
de huérfanas y no ofrece ninguna opción. La protección dentro de la escritura sigue siendo la
comprobación que manda, así que una etiqueta escrita entre las dos llamadas igualmente hace que se
rechace el reintento. Solo se comprueban las clases nombradas por un cambio *destructivo*, así que las
etiquetas de una clase que la versión solo amplió nunca bloquean nada, ni tampoco las etiquetas
de otro proyecto.

**La comprobación tiene la granularidad del propio cambio, no la del nombre de la clase.** Cada
cambio destructivo dice exactamente qué anotaciones dejaría varadas (un `OrphanGuard` en el
`SchemaChange`) y solo esas lo bloquean, así que una clase con etiquetas sigue siendo editable
mientras la edición deje válidas esas etiquetas:

| Cambio destructivo | Anotaciones que lo bloquean |
| --- | --- |
| Clase eliminada | todas las anotaciones de la clase |
| Geometría eliminada de una clase | las anotaciones de la clase dibujadas con esa forma |
| Atributo obligatorio añadido | todas las anotaciones de la clase: ninguna podría llevar una clave que la versión bajo la que se escribió no declaraba |
| Atributo eliminado, o cambio de su tipo | las anotaciones que asignaron el atributo |
| El atributo pasó a ser obligatorio | las anotaciones que **no** lo asignaron |
| Opción de `select` eliminada | las anotaciones cuyo valor del atributo es esa opción |

Eliminar un atributo opcional que nadie asignó, o una opción que nadie eligió, es por tanto una
restricción normal: necesita la opción destructiva y nada más. El `INSERT` protegido evalúa en SQL el mismo
predicado que los conteos evalúan en Python, así que el rechazo y su conteo responden a una sola
pregunta.

Contar esas etiquetas recorre los activos del proyecto y lee las anotaciones de cada uno, porque el
puerto de persistencia no tiene consultas entre tablas: `Repository.list` toma un solo `parent_id`,
y el padre de una anotación es su activo. Son N + 1 lecturas, y es deliberado a la escala en que
esto se ejecuta; cuando empiece a costar, la solución es un método en el puerto, nunca una
importación de SQLAlchemy en un servicio.

## Atributos

Un atributo es `string`, `number`, `boolean` o `select` (la hoja de ruta a veces llama «enum» al
último). `required` indica que una anotación debe llevar un valor; `default` indica qué valor debe
ofrecer una interfaz cuando no lo lleva. Son independientes: un atributo obligatorio con un valor
predeterminado es algo común y útil.

La validez de cada valor es del modelo, aplicada en `kernel/domain/schema.py`, así que un atributo
mal formado no se puede construir y nunca llega a un servicio:

- un `select` necesita al menos una opción, sin repeticiones; nada más puede llevar opciones;
- un `default` debe coincidir con su propio tipo, y el valor predeterminado de un `select` debe ser
  una de sus opciones;
- los nombres van sin espacios sobrantes y nunca en blanco, y una clase no puede tener dos atributos
  cuyos nombres solo difieran en mayúsculas.

Las reglas que necesitan la versión *entera* (nombres de clase duplicados, una geometría sin
implementar) son de `SchemaService`, y ambas lanzan `InvalidSchema` (`UnsupportedGeometry` es una
subclase, así que un solo `except` cubre todas las formas en que una versión puede estar mal
formada).

El `color` de una clase es un valor hexadecimal (`#rgb`, `#rgba`, `#rrggbb` o `#rrggbbaa`) o está
ausente. `SchemaService` lo comprueba al publicar una versión, no `LabelClass`, y un color que una
clase ya tiene en la versión activa pasa sin cambios: así, una versión almacenada antes de la regla
sigue cargando y todavía se puede ampliar. La exención depende del par formado por el nombre de la
clase y el color, así que renombrar una clase vuelve a comprobar su color. Cualquier otro color se
rechaza con `InvalidSchema`.

Lo que se valida aquí son las **definiciones** de atributos. Los **valores** de atributos se validan
en otro lugar y en otro momento: al escribir la anotación, por `AnnotationService`, contra la versión
que el lote de la anotación fijó al aprobarse, no contra la versión activa del proyecto. El criterio
en sí se comparte en vez de reimplementarse: `Attribute.rejects` es el único método que responde
«¿este atributo admite este valor?», y tanto un valor predeterminado como una etiqueta pasan por
él. Consulta [annotations.md](annotations.md).

## En la terminal

```bash
visionset schema apply schema.json --project road-signs
visionset schema list --project road-signs
```

Para clases simples hay una forma en línea, sin archivo. Repite `--class NAME[:GEOMETRY[,GEOMETRY]]`:

```bash
visionset schema apply --project traffic --class car --class truck:bbox --class pedestrian:bbox
visionset schema apply --project traffic --class "vehicle:bbox,obb" --class "traffic light:polygon"
```

- Una clase sin `:GEOMETRY` es una `bbox`; `car` y `car:bbox` son la misma clase.
- Las geometrías van después de los **últimos** dos puntos, separadas por comas, y son los nombres en
  minúsculas que usa el archivo (`bbox`, `obb`, `polygon`, ...). Un nombre que contiene `:` necesita
  la forma de archivo.
- Se ignoran los espacios alrededor del nombre y de cada geometría; los espacios dentro de un nombre
  se conservan, así que ponlo entre comillas para el shell.
- Una especificación mal formada (sin nombre, una geometría vacía, una geometría desconocida) sale
  con 2 y no publica nada; un nombre duplicado (sin distinguir mayúsculas) es el mismo rechazo de
  dominio que recibe el archivo, salida 1.
- Indica un archivo **o** `--class`, nunca ambos; no indicar ninguno sale con 2.
- Los colores, atributos, especificaciones de puntos clave y designaciones de texto no se pueden
  escribir en línea y nunca se inventan: una clase `keypoints` aplicada así no tiene especificación
  de puntos clave. Usa el archivo para eso.

Todo lo demás se comparte con la forma de archivo: la misma validación, la reaplicación idempotente,
`--description`, `--provenance`, `--allow-destructive` y el rechazo a dejar anotaciones huérfanas.

El archivo es **JSON**, y es byte por byte el mismo documento que acepta
`POST /projects/{id}/schema/versions`:

```json
{
  "classes": [
    {
      "name": "sign",
      "geometries": ["bbox"],
      "color": "#ff0000",
      "attributes": [
        {"name": "occluded", "kind": "boolean", "required": false, "default": false}
      ]
    }
  ]
}
```

Esa es una afirmación probada y no una promesa: `tests/cli/test_json_contract.py` verifica que las
proyecciones `label_class` y `attribute` de `visionset.wire` tienen exactamente los campos de
`LabelClassBody` y `AttributeBody`, y
`tests/cli/test_schema_commands.py::test_the_same_document_is_a_valid_request_body` valida un
documento de esquema (el ejemplo sin su campo `required`) como cuerpo de solicitud.

**JSON y no YAML.** Un segundo formato significa una dependencia de ejecución en cada wheel, un
segundo analizador que mantener honesto y dos formas que pueden discrepar, mientras que la interfaz
con la que un archivo de esquema tiene que interoperar ya habla JSON.
`yq . schema.yaml | visionset schema apply /dev/stdin` está a una tubería de distancia para quien lo
quiera.

**El documento se analiza mediante los propios modelos de dominio**, así que los validadores de
`LabelClass` y `Attribute` hacen el rechazo y la CLI no repite ninguna regla. Esos rechazos son
**salida 2**, no 1: un `ValidationError` de pydantic no es un `VisionSetError`, y un archivo mal
formado es un error de uso en el mismo sentido en que un cuerpo de solicitud mal formado es un 422.
El mensaje lleva las palabras del propio dominio y la ruta al campo problemático
(`classes.0.name`).

`--allow-destructive` es la opción para el primero de los dos controles de arriba. El segundo (un
cambio que dejaría anotaciones huérfanas) no tiene opción, ni aquí ni en ningún lado.

## Concurrencia

El siguiente número de versión se calcula a partir de las versiones ya almacenadas, así que dos
escritores pueden coincidir en él. El índice único en `(project_id, version)` rechaza al segundo, y
el servicio lo traduce a `SchemaVersionConflict`. El remedio es reintentar, lo que vuelve a leer el
máximo y llega a la versión siguiente.

La traducción ocurre **fuera** del bloque `unit_of_work`: una violación de restricción termina su
transacción, así que no se puede capturar ni recuperar desde dentro de una. Cualquier otra
restricción se propaga sin cambios: no le corresponde a este servicio reinterpretarla. Consulta
[persistence.md](persistence.md).

Esa es la historia de concurrencia de una **versión**: dos escritores que compiten por publicar. Un
**borrador** compite de otra manera, porque nada en él es de solo anexado: consulta
[Borradores](#drafts) abajo, y su propio `STALE_WRITE`.

## En el navegador

El editor de esquemas de `@visionset/ui-core` es la interfaz sobre todo lo anterior, y las dos reglas
que existe para respetar son las dos de esta página: una versión es **inmutable**, así que el editor
hace borradores y publica N+1 en vez de guardar en el sitio; y los dos rechazos son **ambos 409**
con un solo modo de anulación entre ellos, así que se bifurca según el `code` y muestra «Save
anyway» para `DESTRUCTIVE_SCHEMA_CHANGE` y solo «Close» para `SCHEMA_CHANGE_WOULD_ORPHAN`.

La sección Classes es una tabla, una fila por clase en orden de atajo de teclado (su color, nombre,
las formas con las que se puede dibujar, sus atributos, cuánto se ha dibujado con ella, en cuántas
imágenes y su atajo), y una fila abre esa única clase en una hoja en el borde de la página,
dispuesta como un inspector: una fila por propiedad, y cada atributo un grupo que se abre en sus
propias filas. La hoja edita una copia y la escribe en el borrador una vez, con Save; Cancel deja el
borrador como estaba. Las teclas de flecha (y J/K) se mueven entre filas. La posición de una clase
es su atajo, elegido en la hoja como su tecla rápida, así que un movimiento es un cambio sin guardar
como cualquier otro. Cuando el borrador difiere de la versión vigente, una barra de confirmación se
eleva como una isla sobre el pie de la tabla con lo que publicaría guardar, Discard y Save.
**History**, en la franja de la sección, abre todas las versiones publicadas, de la más nueva a la
más antigua, una línea cada una sobre un grafo de carriles: el contrato curado en el carril
principal, y una serie de versiones publicadas al anotar en una rama propia. Al pulsar una se abre
en solo lectura en la misma tabla, marcada respecto de la versión anterior: cada clase nueva,
cambiada o eliminada lo indica junto a su nombre (una eliminada conserva su lugar, tachada), las
celdas que se movieron muestran lo añadido y lo eliminado, y una clase que la comparación dice que
restringe el contrato lleva una advertencia. Sus filas se abren a la clase completa (sus formas y
sus atributos), sin nada que editar. El encabezado de la versión tiene el camino de vuelta al
borrador, un control para pasar a las versiones más antiguas y más nuevas (y a todas las versiones,
con búsqueda) y una forma de restaurarla. Una restauración convierte las clases de esa versión en el
borrador y no publica nada hasta Save, como la siguiente versión: el historial nunca se reescribe.
Nada de eso es parte del contrato: el borrador, la vista previa y la publicación de abajo ven la
misma lista de clases sin importar qué la presente. Consulta
[ui.md](browser-workflows.md#the-schema-editor-and-the-three-409s).

`POST /projects/{id}/schema/preview` dirige a `SchemaService.preview`, así que un cliente puede
hacer ambas preguntas sobre un *borrador* antes de publicarlo; el Review de la barra de confirmación
lista los cambios de la vista previa con las propias palabras del kernel, y `compare` sigue siendo
la pregunta sobre dos versiones *publicadas*, que es lo que una versión abierta desde History
pregunta sobre la versión anterior: las celdas de la tabla muestran qué se movió, y solo `compare`
dice si algo de eso restringe. `POST /projects/{id}/schema/blocking-assets` dirige a
`SchemaService.blocking_assets`, que es el listado detrás de los conteos. Aparece como **«frames in
the way»**, en el único diálogo que abre un rechazo (se llega desde la insignia que muestra la barra
de confirmación cuando la vista previa rechaza el borrador, desde un Save que la vista previa
rechaza y desde una eliminación de clase que rechaza), en vez de como una sección de la página. Cada
fila enlaza a todos los lotes que contienen su fotograma (una anotación no nombra ningún lote, así
que no hay uno solo al que enviar a alguien), y el diálogo muestra los primeros doce e indica el
total. Ambas lecturas recorren el proyecto una vez, de la misma manera, así que conteo y filas nunca
discrepan. Consulta [ui.md](browser-workflows.md#frames-in-the-way),
[api.md](api.md#asking-before-you-are-refused) y [api.md](api.md#reaching-what-is-in-the-way).

## Borradores

El `draft` de `SchemaEditor.tsx` de arriba y la `session` de `AddClassDialog` son ambos estado
**local**: mueren con una recarga, al navegar a otra página y en la máquina donde se escribieron.
`SchemaDraftService` es la entidad del lado del servidor que sobrevive a las tres cosas, y a
propósito no es un método de `SchemaService`: ese servicio declara como doctrina que no tiene
`update` ni `delete`, y un borrador necesita ambos.

**Un borrador por proyecto por `kind`, y nada más específico.** `kind` es un `SchemaProvenance`:
`curated` para la sección Classes, `annotation` para el diálogo de añadir clases del editor de
anotaciones. Un proyecto tiene como máximo un borrador de cada uno, un singleton que el almacén
garantiza con un índice único en `(project_id, kind)`. No hay nombre, ni historial, ni noción de
quién escribió uno.

**Compartido, sin autor, porque el workspace no tiene identidades.** `Token` es una credencial con
nombre y no una persona, y nada más aquí pretende serlo. Por lo tanto, un borrador pertenece al
proyecto y a todos los que tengan una credencial para él, no a quien escribió por última vez; por
eso también que dos personas editen el mismo tipo de borrador es el caso común que este diseño tiene
que resolver, no un caso límite.

**El almacenamiento es permisivo; la publicación es donde se valida.** `DraftLabelClass` refleja
`LabelClass` con todos los campos opcionales y sin comprobar ninguna regla entre campos: una clase
todavía sin nombre, un select todavía sin opciones, un atributo cuyo tipo nadie ha escrito. La
validación no se debilita por eso; se traslada al único momento en que realmente puede ejecutarse.
`publish` convierte cada clase del borrador en la real y llama a `create_version` exactamente como
lo haría cualquier otro cliente, así que todo rechazo que puede dar una versión (`InvalidSchema`,
`UnsupportedGeometry`, `DestructiveSchemaChange`, `SchemaChangeWouldOrphan`) todavía lo puede dar un
borrador, sobre la versión en la que está por convertirse. Una clase que no se puede convertir se
rechaza como `InvalidSchema`, identificada por su posición (`classes.3`), el localizador de una
clase mal formada en cualquier otra puerta.

**`revision` cuenta escrituras, y una escritura decidida contra una obsoleta se rechaza, no se
fusiona.** Cada escritura en un borrador existente nombra la revisión que leyó; omitir la revisión
pide *crear*, lo que se rechaza si ya existe un borrador: un escritor que nunca leyó el borrador, por
definición, no ha visto lo que está por sobrescribir. Una escritura que nombra una revisión que el
borrador ya superó lanza `StaleWrite`: la escritura de otra persona llegó primero, y aplicar esta
encima la descartaría en silencio. `publish` ejecuta la misma comprobación contra su propia
`expected_revision`, así que tampoco se puede publicar un borrador sin que se entere la persona que
está por guardarlo. A propósito, ninguna opción escribe o publica de todos modos:
volver a leer y decidir de nuevo es la única forma de superarlo, la misma regla que
[Concurrencia](#concurrency) declara arriba para la carrera propia de una versión. Todas las
interfaces requieren esa revisión para publicar: el cuerpo de REST, `publish_schema_draft` de MCP y
`visionset schema draft publish --revision N` por igual.

**`based_on` sobrevive a una escritura que no lo menciona.** Es la versión a partir de la cual se
inicializó el borrador, y un borrador cuyo `based_on` está por detrás de la versión activa se escribió
contra un contrato que ya cambió. Las clases y la nota se reemplazan enteras en cada escritura, pero
un `based_on` omitido conserva el valor almacenado (el campo omitido de REST, el parámetro omitido de
`set_schema_draft` de MCP y el `--based-on` omitido de la CLI por igual), así que una reescritura no
puede borrar en silencio esa señal. Borrarlo es explícito: `null` en el cuerpo REST, `clear_based_on`
en MCP, `--clear-based-on` en la CLI.

**Publicar consume el borrador.** Un `publish` exitoso descarta la fila tanto si realmente se
escribió una versión nueva como si no: un borrador que proponía el contrato ya vigente no tiene nada
más que decir una vez respondida esa pregunta. Después, `get` no encuentra ninguno, y el siguiente
`save` inicia un borrador nuevo en la revisión 1, inicializado con lo que ahora esté activo. Publicar
no es una sola transacción con el descarte que le sigue: `create_version` abre la suya propia, así
que un fallo entre ambas puede dejar un borrador consumido cuyo `based_on` está por detrás de la
versión que acaba de ayudar a crear. No es un modo de fallo nuevo: cada interfaz aquí ya anuncia que
un borrador se mueve debajo de un lector, y este es el mismo estado por otra puerta.

## El flujo de rescate, cuando una clase ya existe

Crear una clase cuyo nombre ya declara la versión publicada **no** se responde con un error. Se
responde con una oferta: el diálogo de añadir clases del editor de anotaciones dice qué acepta hoy
esa clase y qué le añadiría publicar, y su botón principal dice `Add polygon to "sign"`. Quien escribe
un nombre que existe casi siempre quiere dibujar esa clase como una forma que todavía no tiene, y el
producto simplemente puede hacerlo.

La ampliación lleva el color y los atributos de la clase **existente**, no los del formulario: el
diálogo se abrió para crear una clase nueva, así que publicar su color en blanco borraría en silencio
lo que la clase ya declaraba. Solo se mueven las geometrías. Sale por la vía ordinaria de
`create_version`, así que es un cambio de esquema ordinario: aditivo, sin necesidad de ninguna
opción, y produce la siguiente versión como cualquier otro.

Dos colisiones, y solo una es una oferta. Un nombre escrito dos veces en **una sola sesión** sigue
siendo un rechazo: ambas entradas se están escribiendo ahora, así que fusionarlas sería adivinar a
cuál de las dos se refería.

Los nombres de clase siguen siendo únicos dentro de una versión, sin distinguir mayúsculas. Lo que
cambió es lo que hace la interfaz al respecto.

## Quitar una geometría pregunta por la forma, no por la clase

Eliminar una de las geometrías de una clase es destructivo (el contrato se restringe), así que
necesita `allow_destructive`. Si se *rechaza de plano* es otra cuestión, y se pregunta con la
granularidad que una anotación realmente tiene: una anotación lleva una clase **y una forma**, así
que ese par es lo que lo decide.

Un `car` que acepta `bbox · polygon` cuyas etiquetas son todas cajas no pierde nada cuando se va
`polygon`, y la publicación se realiza. El mismo cambio se rechaza, con el rechazo que ninguna
opción anula, en el momento en que existe un polígono `car`; y el conteo de ese rechazo es el
número de anotaciones que realmente quedarían huérfanas, no el de las que tiene la clase.

Hay tres tipos de restricción, y solo difieren en cuánto de una clase condenan:

| El cambio | Qué puede dejar huérfano |
| --- | --- |
| una geometría eliminada de una clase | las anotaciones de esa clase que llevan **esa forma** |
| la clase eliminada | todas sus anotaciones, cualquiera que sea la forma |
| un atributo añadido como obligatorio, eliminado o restringido | todas sus anotaciones, cualquiera que sea la forma |

Los dos últimos enumeran todas las formas que la clase *declaraba*, lo cual es completo porque una
anotación se validó contra esa declaración cuando se escribió.

`preview` responde con el mismo conjunto con el que coincidirá la publicación, así que la
advertencia que un cliente muestra antes de pedirlo y el rechazo que puede recibir no pueden
discrepar.

## La exportación no cambia

Un formato declara qué geometrías puede llevar y cuáles lleva reducidas, y cada exportador se
bifurca según la geometría que tiene **una anotación**, nunca según su clase. Así que una clase que
acepta dos formas no requiere ningún cambio en los exportadores: YOLO escribe sus cajas completas y
escribe sus polígonos como cajas delimitadoras, COCO lleva ambas, y el reporte previo a la
exportación nombra todo antes de escribir nada. Consulta [releases.md](releases.md).

Lo único que sí cambió es la forma del reporte. Ahora es una fila por `(class, geometry)` en vez de
por clase, porque una clase que contiene cajas y polígonos son *dos* respuestas bajo un formato que
solo admite cajas, y una sola fila solo podía llevar una de ellas, describiendo mal la mitad de su
propia salida, fuera cual fuera la que eligiera.
