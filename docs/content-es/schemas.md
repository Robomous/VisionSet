# Anotación *schemas

La anotación de un proyecto *schema define las clases  puedes etiquetar, las geometrías cada clase
deja, y los atributos una #sello puede llevar. Unos inicios de proyecto sin un *schema. Uso
*`SchemaService` para publicar versión 1 y cualesquier versiones más tardías. Cada cual la versión publicada es inmutable.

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

**Encima HTTP:** *`POST`/*`GET /projects/{project_id}/schema/versions`,
*`GET /projects/{project_id}/schema/versions/{version}`, y *`GET /projects/{project_id}/schema`
para la versión en vigor. Angostando necesidades *`?allow_destructive=true`, exactamente tan
*`allow_destructive=` hace aquí. *`compare` Tiene uno también:
*`GET /projects/{project_id}/schema/compare?from={n}&to={m}` regresos la clasificación abajo,
el cual es lo que  una historia de versión *renders y lo que un cliente lee antes decidiendo si  necesita
la bandera. *`allowed_geometries` Todavía tiene ninguna ruta -  coge un cuándo una superficie lo necesita. Ve
[*api.*md](api.md).

**Sobre *MCP:** *`get_schema`, *`create_schema_version`, *`compare_schema_versions` y
*`preview_schema_change`. El segundo-a-último es lo que un agente lee antes de *`repin_batch`
([lotes.*md](batches.md)); El último es
*`preview`  primera visita *anywhere: plan-antes de que-aplicar asuntos la mayoría de para la superficie que no puede ver
las consecuencias de un cambio hasta que  ha hecho uno, así que un agente coge el *diff antes de que  decide
si  necesita *`allow_destructive`. Ve [*mcp.*md](mcp.md).

## Las versiones son 1..*N, y ninguno de ellos cambios

La versión próxima es una  pasado el más alto almacenado, así que los números no tienen ningún vacío y ninguna reutilización.
*`create_version` Siempre **inserta** -  hay no *`update` y no *`delete` en este servicio -
y los modelos de ámbito están congelados, así que un *rehydrated la versión no puede ser editada incluso por
accidente:

```python
schema = schemas.get(project.id, 1)
schema.version = 2  # ValidationError
schema.classes[0].name = "x"  # ValidationError
```

Aquello es el punto  del diseño entero. Cada *`Annotation` récords el *`schema_version` lo
estuvo creado debajo, así que una versión leyó tres hitos de ahora todavía dice exactamente qué
 dijo cuándo la #sello estuvo hecha. Una versión que podría ser editado haría que récord una
suposición.

*Schema Las filas están eliminadas sólo tan parte de eliminar su proyecto, a través de la base de datos
*`ON DELETE CASCADE` - ver [proyectos.*md](projects.md).

## Publicando el contrato ya en vigor escribe nada

*`create_version` Compara las clases  está dado contra la versión activa, y cuándo
 son idénticos  regresa que versión e inserta ninguna fila:

```python
first = schemas.create_version(project.id, [SIGN])
again = schemas.create_version(project.id, [SIGN])
assert again == first  # one version, not two
```

No es una negativa - la llamada tiene éxito, y la versión los controles de visita después es el
 en vigor, el cual es la cosa única   pidió. Encima HTTP la respuesta es *`201` cualquier
manera: el *API declara uno 2*xx respuesta por operación, y un cliente que *branched encima "
esto tiene éxito" vería ninguna diferencia de todas formas.

**Idéntico significa las clases comparan iguales** - nombres, geometrías, colores, atributos y
orden. Aquello es intencionadamente *no* la misma cuestión como un vacío *diff:
[aditivo *versus *destructive](#additive-versus-destructive) clasifica si existiendo
las anotaciones sobreviven e ignora *`color` a propósito, tan *gating esto en el *diff contestaría
"salvado" a alguien quién cambió un *swatch y entonces echar el *swatch fuera. La igualdad implica un
vacío *diff y nunca el revés, así que el *diff se queda el definición de *cambiado en una manera
que asuntos*.

Sólo la **versión** activa está comparada. *Re-Editorial las clases de una versión más vieja es un cambio
real -  es lo que  un *revert es - y contestando él con aquella versión vieja dejaría el
más nuevo uno en vigor.

*`description` Y *`provenance` no es separar de la comparación, porque no son separar del
 contrato. Un salvar que cambios sólo el cometer el mensaje es un no-*op, y el mensaje no es
grabado: no hay ninguna versión para él para describir.

## Una versión dice por qué  existe, y cuando

```python
schemas.create_version(project.id, classes, description="split 'vehicle' into car and truck")
```

*`description` Es la versión es **comete mensaje**, y *`created_at` está estampado por el
servicio en publicar. Junto  son lo que  marcas una historia de versión legible como historia
más que como pila de listas de clase.

**La descripción está escrita una vez y nunca puede ser editado.** Aquello no es una característica desaparecida -
 es el *immutability regla esta página entera es aproximadamente, aplicado a uno más campo.  hay no
*`update` en *`SchemaService`, ningún *`PATCH` ruta, y el modelo está congelado, así que las tres puertas
que tendría que existir todo intencionadamente  no:

```python
version = schemas.get(project.id, 1)
version.description = "second thoughts"  # ValidationError
```

Discusión actual , editable *sobre* una versión es una característica diferente y no pertenece en
un artefacto congelado. Escribir la descripción la manera  escribirías un cometer mensaje: para
quienquiera lo lee más tarde, no para tú esta tarde.

Una descripción de espacio es legal y almacenada como *`None` - un vacío comete el mensaje es una cosa
normal para publicar , así que esto no es [*`normalize_name`](../../src/visionset/kernel/domain/names.py)
y no rechaza. Qué  * toma prestado*  de aquella regla es el *tidying: *NFC-normalizado
y desnudado, en un *validator en el modelo de ámbito, así que ninguna puerta puede escribir un *untidied un.

***`description` Es *`None` cuándo nadie escribió un, y nada inventa uno.** *`created_at` Está
estampado por *`SchemaService` en publicación, el cual es el momento único  que lo puede contestar
honestamente - un *timestamp tomado *anywhere más nombra cuándo alguien corrió algo, no cuando la
versión estuvo escrita, y un quemiraverosímil incorrecto *timestamp es peor que un vacío admitido
porque nada río abajo puede decir  es mal. *`Asset.ingested_at` Hecho igual pedir
la misma razón.

## Una versión también dice qué clase de obrar publicado lo

```python
schemas.create_version(project.id, classes, provenance=SchemaProvenance.CURATED)
```

*`provenance` Es *`curated`, *`annotation`, o ausente.  Existe porque una historia de versión
acaece ilegible *otherwise: un proyecto anotado para una semana acumula una versión para cada
clase alguien resultó para necesitar, y aquellos entierran el *handful una persona de hecho sentada y
diseñó. Una superficie que lee la historia colapsa consecutiva *`annotation` las versiones a una
reman y *renders cada otra versión individualmente.

**Qué marcas una versión incidental es la superficie  provino, nunca la medida del
cambio.** Un un-la clase salva en el *schema el editor es *`curated`; un un-la clase salva del
*annotator es añadir-diálogo de clase es *`annotation`. Así que cada escritor declara su respuesta propia y el
*kernel tiendas él *verbatim:

| Récords | de escritor |
| --- | --- |
| la sección de Clases del navegador | *`curated` |
| *`visionset schema apply` | *`curated`, a no ser que la visita pasa *`--provenance` |
| *MCP *`create_schema_version` | *`curated`, a no ser que la visita pasa *`provenance` |
| El *annotator es añadir-diálogo de clase | *`annotation` |
| Un *SDK llamada que dice nada | ausente |

Nada lo infiere, porque nada más puede: la cosa única que sabe qué clase de obra está
pasando es la superficie la persona está utilizando. No es una puerta, no parece en un
[*diff](#additive-versus-destructive), y dos versiones que difieren sólo en *provenance es el mismo
 contrato.

**Ausente no es un tercer amable -  significa nadie dijo**, y unos grupos de lector él con *`curated`.
Cada versión publicada antes de este campo existió es ausente y nada *backfills les: ninguna
complexión nunca grabó qué superficie publicó una versión, así que la alternativa es una suposición , y una
historia que los grupos en una suposición es confiadamente mal aproximadamente exactamente los hitos alguien
lo abrió para encontrar. Asomando una versión que mereció colapsar es el error más pequeño.

> **Dos cosas diferentes se apellidan *provenance**, y  son sobre entidades diferentes.
> Esto uno es en un ***schema versión** y dice si la *versión* estuvo diseñada o cayó
> fuera de marcaje. [*`Annotation.provenance`](annotations.md) Es en una **#sello** y dice
> si la *caja* estuvo dibujada por una persona, producido por un modelo, o importó.  Comparten una
> palabra y nada más; tampoco es derivable del otro.

## La versión activa está derivada, no almacenado

*`get_active` Regresos la versión más alta.  hay no *`active` columna, porque los números
de versión ya llevan aquel hecho y una segunda copia de él es una más cosa para mantener en *sync.
Un proyecto sin *schema todavía cria *`SchemaNotFound` - aquello es el normal empezando estado,
no averiar.

## Geometrías una clase puede utilizar

**Una clase acepta un conjunto, no uno.** *`LabelClass.geometries` Es no-vacío, *deduplicated, y
mantenido en uno orden ordenado; una anotación lleva **uno** de ellos, y *`AnnotationService`
afiliación de pruebas en *el conjunto de* aquella clase. Partiendo *`car` a *`car` y *`car_polygon` para etiquetar
el mismo objeto dos maneras es lo que  este reemplaza - dos clases que malos una cosa, el cual cada
consumidor río abajo entonces tiene que *re-unificar.

El orden está ordenado más que *authored a propósito. *`release.canonical_bytes` Vertederos estos
rectos al documento él *hashes, así que un conjunto cuyo orden dependió encima cómo una visita lo escribió
haría dos idéntico *schemas producto dos emisión diferente *hashes. Orden *de clase* es
*authored y preservó; orden de geometría no lleva ningún significado y nadie puede leer uno a él.

*`GeometryType` Nombres nueve geometrías, y cada uno tiene un modelo en el *`Geometry` unión -
*`bbox`, *`obb`, *`polygon`, *`polyline`, *`mask`, *`keypoints`, *`polyline_3d`, *`cuboid_3d` y
*`classification_tag`.
*`IMPLEMENTED_GEOMETRIES` Está leído *de* la unión, así que embarcando una variante ensancha él sin
segundo editar, y *`create_version` residuos una clase que nombra cualquier cosa exterior él con
*`UnsupportedGeometry`. Hoy que el conjunto es todo  de *`GeometryType`, así que ninguna clase puede lograr la
negativa;  se queda para el miembro próximo añadió al *enum antes de su modelo une la unión.

*`GET /geometries` Publica el mismo conjunto, así que un cliente que ofrece las formas lee él más que
mantener una copia: el *schema editor  *picker tiene ninguna lista de su propio.

Un documento escrito antes de que esto era olas plurales  el campo *`geometry` y singular.
*`LabelClass` Lee uno e impulsos él a un conjunto de uno, el cual es por qué #584 necesitó **ninguna
migración**: *schema las clases viven en un *JSON la columna y la emisión manifiesta llevar estos
*verbatim, así que cada versión almacenada y cada emisión publicada cargas quietas. El ente de RESTO
intencionadamente no *acepta*  el viejo clave - un envío de cliente  está dicho tan más que
silenciosamente *reinterpreted.

Declarando una clase cuya geometría no tiene ninguna implementación crearía una clase nadie podría
nunca #sello. Rechazando en el *schema es mejor que descubriendo él en la primera anotación.

### Un *keypoints la clase puede nombrar sus puntos y unirles

***`keypoints` (#1158) es un conjunto ordenado de puntos de píxel, opcionalmente descritos por un *spec.** Una clase
que lo acepta puede llevar *`keypoints`, un opcional *spec de dos campos:

```json
{ "name": "person", "geometries": ["keypoints"],
  "keypoints": { "names": ["nose", "left_eye", "right_eye"], "skeleton": [[0, 1], [0, 2]] } }
```

| Regla | de campo |
| --- | --- |
| *`names` | los puntos en orden; al menos uno; cada cual desnudado y no-espacio; único ignorando caso |
| *`skeleton` | *undirected bordes como *`[i, j]` pares de índice a *`names`; enteros estrictos en gama, ningún *self-bucle, ningún par dos veces en cualquier orden.  Dice cómo los puntos están dibujados y apremia ninguna coordenada |

Un *spec en una clase cuyas geometrías no incluyen *`keypoints` está rechazado, y un nulo *spec es un
422 *`VALIDATION_ERROR`. Un *schema el borrador lleva el *spec *loosely y lo valida cuándo  está
publicado.  Está almacenado en el *schema versión, así que  está clavado con él, y  está omitido cuándo
*unset, así que un *schema o manifestar escrito antes de que  mantiene sus bytes y *hash.

**La regla de cuenta.** Con un *spec, un *keypoints la anotación tiene que llevar exactamente *`len(names)` puntos,
punto *`i` ser *`names[i]`, o  está rechazado con *`KEYPOINT_COUNT_MISMATCH` (422); la puerta de emisión
*re-controles la cuenta contra el activo *schema. Sin un *spec cualquier cuenta de al menos uno está aceptado. El *annotator sitios y corrige poses sólo contra una clase que
declara nombres, en aquel orden; una clase sin ellos está rechazada con la razón, y una pose almacenada cuya
cuenta no es el *spec es está asomado cerrado y mantenido como almacenó.
Ve [*annotations](annotations.md#keypoints-are-an-ordered-list-of-named-positions).

**Evolución.** La #puesto es identidad , así que cambiando lo que una #puesto significa es destructivo para la
clase  *keypoints anotaciones y es *guarded por el mismo control huérfano como sacando una geometría:

| Cambio a una clase que aceptó *`keypoints` | Amable |
| --- | --- |
| un *spec añadido | destructivo |
| *`names` cambiado - rebautizado, añadido, sacado o *reordered | destructivo |
| único *`skeleton` aditivo | cambiado |
| el *spec aditivo | sacado |
| el *`keypoints` la geometría añadida junto con un *spec | aditivo |

El guardia es la clase  y la geometría, no la cuenta de punto: no pide si una #sello
de existir ya lleva tan muchos puntos como el nuevos *spec nombres. Así que añadiendo un *spec a una clase, o
rebautizando, añadiendo, sacando o *reordering su *`names`, está rechazado con *`SCHEMA_CHANGE_WOULD_ORPHAN`
mientras **cualquier** *`keypoints` la #sello de aquella clase existe, incluso uno cuya cuenta  apta, y
*`allow_destructive`  no impulso él. Una vez #ninguno tales restos de #sello, el cambio es un normal
angostando que necesidades *`allow_destructive` y nada más. Elimina o *re-dibujar aquellos etiqueta primero;
un proyecto con ninguno cambia el *spec libremente.

***`mask` (#1162): una carrera-la #periodo codificó *raster sobre la ventaja entera.** Una clase lo
puede declarar, y *`GET /geometries` lo lista, desde entonces  lee la unión; el CLI y *MCP tener ningún
listado de geometría de su propio, pero ambos lo aceptan *wherever una clase nombra sus formas. Uno *`mask`
la anotación es un caso  de una clase; ve
[*annotations](annotations.md#a-mask-is-run-length-encoded-pixels-over-the-whole-asset).  Es una 2D
forma : un escáner lo rechaza, y el *annotator pinturas, borra y máscaras de reseñas con su pincel.

***`obb` (#1160) es un *rotated caja en píxeles**, un centro, dos #periodo de lado y un
ángulo, almacenado en uno ortografía canónica (ve
[*annotations](annotations.md#a-rotated-box-is-a-centre-a-size-and-an-angle)).  Es una 2D forma
como *`bbox`, nunca un 3D un: los sorteos de navegador, movimientos, *resizes y *rotates lo encima una imagen, y un
escáner lo rechaza. No es un axial-alineó *`bbox` con un campo extra: una clase que declara *`bbox`
no acepta un *`obb`, y ninguna superficie gira uno al otro sin decir tan.

***`polyline_3d` (#1038) y *`cuboid_3d` (#1045) está dibujado en escáners sólo.** Cada cual es una clase  como cualquier otro al *SDK, RESTO, *MCP y el CLI. En un punto-la nube
escanea los sorteos de navegador, edita y salva ambos (ve
[el escáner *editor](ui/annotator.md#editing-cuboids-and-polylines-on-a-scan)); en una imagen no tiene
ninguna herramienta para cualquier, y carga un holding de trabajo un y lo salva *untouched. El *`kitti` y
*`nuscenes` *importers escribe *`cuboid_3d` #sello en los escáners  importan, y un proyecto sin
*schema coge sus clases del *dataset (ve [importación.*md](import.md)). El *schema ofertas de editor
tanto como **3D caja** y **3D *polyline** debajo *Dibujado como* (ve
[el *schema *editor](ui.md#the-schema-editor-and-the-three-409s)), junto a las formas de imagen: una
clase puede declarar 2D y 3#D geometrías juntas, y cuál de ellos una #sello puede tomar está decidido
por ventaja cuándo  está escrito. Ve
[*annotations](annotations.md#a-3d-polyline-is-read-against-a-calibration) y [el *cuboid  *fields](annotations.md#a-3d-cuboid-is-a-center-a-size-and-a-yaw).

***`polyline` Es fin completo para acabar.**  Unió la
unión en #223 de modo que camino *datasets obra — el *SDK, el RESTO *API y *MCP todos aceptan uno, y
*`visionset.formats.lanes` exportaciones cinco formatos de camino de él — y su herramienta de
dibujo interactiva seguida en #342, así que un camino está dibujado, golpe-probado y editado en la tela como cualquier otra
forma. Un *polyline la clase es una clase normal  *whichever manera  está llenado en: a mano, por un
guión, o por un agente con una persona que comprueba. Un *polyline poder también récord por-visibilidad
de vértice (#352) - el *schema declara nada extra para él; ve
[*annotations](annotations.md#a-polyline-may-say-which-of-its-vertices-are-visible).

***`classification_tag` Ahora tiene una ruta de exportación también.** Siempre podría ser declarado y etiquetado,
pero hasta *`visionset.formats.classification` existido  había en ninguna parte para él para ir en exportar —
cada otro formato instalado tiene una rama que gotas una etiqueta francamente, habiendo en ninguna parte para poner una
#sello sin ubicación. El nuevo *plugin escribe él como *multi-etiquetar *CSV, una fila por anotación
de etiqueta, con *`classes.txt` nombrando la etiqueta-trozo capaz del *schema.

### Regiones de texto

**Una región de texto es un existiendo 2D geometría, y una clase puede decir cuál de sus atributos es el
texto (#1713).** Una clase dibujada sólo tan *`bbox`, *`obb` o *`polygon` puede llevar *`text`, un señalamiento
que nombra atributos la misma clase declara:

```json
{ "name": "word", "geometries": ["obb"],
  "attributes": [{ "name": "text", "kind": "string" },
                 { "name": "legible", "kind": "boolean" },
                 { "name": "order", "kind": "number" }],
  "text": { "transcription": "text", "legibility": "legible", "reading_order": "order" } }
```

- *`transcription` (Requerido) nombra un *`string` atributo. Una serie vacía es una lectura válida .
- *`legibility` (Opcional) nombra un *`boolean` atributo: *`true` es *legible y *`false` es un
  ilegible o ignorar-en-entrenando región, nunca una transcripción vacía. Un *`select` no puede decir
  qué opción significa ilegible, así que un seleccionar *legibility está rechazado.
- *`reading_order` (Opcional) nombra un *`number` atributo.
- Los tres nombres son atributos diferentes , y cada cual tiene que existir en la clase con la clase  necesita.
- Una clase que también acepta *`mask`, *`keypoints` o cualquiera otra geometría no puede llevar *`text`.

Todo de él está rechazado como error de validación cuándo la clase está construida, en el *kernel  *wording. El
señalamiento está clavado con el *schema versión como cada otro campo de clase, y una clase sin
uno *serializes exactamente tan antes, así que existiendo las versiones y la emisión manifiesta mantener sus bytes. Una
emisión cuyas clases designan el texto es manifiesta versión 18.

**Cómo el señalamiento está leído.** El *kernel  *`read_text_region` es el leyendo de los atributos de una
región: una transcripción es *`None` cuándo *unread y *`""` cuándo leído como vacío, una región es
ilegible sólo cuándo su booleano *legibility el atributo es *`false`, y una región aguarda una lectura
cuándo  es *unread y no ilegible. Una región marcada ilegible no es forzado para llevar una transcripción a no ser que el
*schema él hace que atributo *`required`. Resto, el CLI y *MCP leído y escribir todo de él
a través del normal *`attributes` de una anotación, sin operación de su propio, y el editor
de navegador añade un campo de transcripción, un cambio ilegible y unas *Necesidades una marca* de transcripción
([el *annotator](ui/annotator.md)).

**Los exportadores lo leyeron.** Un exportador que declara *`writes_text` lleva la transcripción, y cada
otro formato informa *`transcription` *uncarried y pide consentimiento siempre que una #sello  escribiría es
de tal clase ([*releases](releases.md#the-icdar-2015-format)); *`icdar2015` es el aquello ,
y  lee uno atrás. *Augmentation Residuos las operaciones que falsificaría una transcripción
([*preprocessing](preprocessing.md)), y un texto-carrera de reconocimiento escribe al atributo
designado ([*inference](architecture/backend/inference.md#a-recognizers-texts-are-written-into-a-text-class)), aunque ningún punto de asistencia está admitido para uno, así que ningún modelo sugiere una
transcripción. Ve
[una transcripción es un atributo  de un texto *region](architecture/decisions/a-transcription-is-an-attribute-of-a-text-region.md).

**Evolución.** Cada cambio a un señalamiento es aditivo: obteniendo un, añadiendo una función, sacando una
función o moviéndolo a otro atributo. Los atributos mantienen sus valores y nada almacenaron es
*orphaned, así que ningún guardia aplica y los lotes clavaron al avance de versión más temprano como  hacen para cualquier
cambio aditivo. Eliminando o *retyping un atributo designado está rechazado a no ser que el señalamiento está
cambiado o sacado en la misma versión.

### Las categorías un *picker les agrupa por

La nueve caída a dos familias, y la agrupación es **presentación  sólo** - el *kernel tiene
ningún concepto de categoría y toma ninguno (#375). "Visión de Ordenador básico" aguanta las geometrías unos
productos de tarea de imagen normales: *`bbox`, *`obb`, *`polygon`, *`mask`, *`keypoints` y
*`classification_tag`. "La robótica y EL ANUNCIO" aguanta los que describen una escena el cámara
sólo no da tú - *`polyline` para caminos, *`polyline_3d` (#1038) y *`cuboid_3d` (#1045).

Las vidas de mapa en *`frontend/ui-core/src/data/geometryCategory.ts`, total declarado sobre el
generado *`GeometryType` unión así que un décimo miembro falla el *frontend complexión hasta que alguien
*categorises lo. Nada en el cable lleva una categoría, y la capacidad de un exportador
*declaration nunca nombra uno: *`supported_geometries` es por geometría, porque un exportador de camino
apoya *`polyline` y ha dicho nada en absoluto sobre *`cuboid_3d`.

*`allowed_geometries` Es el lado de dedo, derivó la misma manera: la **unión** a través de las clases de
una versión.  Contesta *qué puede esto proyecta sorteo?* Y  es intencionadamente **no** la prueba un
escribir pasa por - una anotación está juzgada contra su clase propia  *`geometries`, el cual la
unión es más ancha que apenas dos clases aceptan formas diferentes. La unión  *discriminator
los valores *son* *`GeometryType` miembros, así que nada traduce en entre.

## Editorial coge los lotes abiertos arriba

Un lote está juzgado contra la versión  clavó en aprobación, y que el alfiler utilizó para mover sólo
cuándo alguien pidió. **Una versión que sólo ensancha el contrato ahora toma cada lote abierto con
él**, en la misma transacción que lo publica (#381), y *`create_version` respuestas con los
lotes  movió así que una superficie puede decir tan más que dejarlo para ser descubierto.

La riña de seguridad entera es la sección  abajo: aditivo significa cada anotación válida bajo la
versión vieja es válida bajo el nuevo un, así que un contrato más ancho no puede invalidar cualquier cosa ya
dibujado. Una **versión** de estrechamiento mueve nada, *`allow_destructive` o no — que la bandera dice
*publicar esto*, nunca *y arrastrar cada lote abierto a través de él* — y cruce uno es
*`BatchService.repin`, juzgado contra las #sello propias de un lote solo. Ve
[lotes.*md](batches.md).

Publicando el contrato ya en vigor escribe nada y por tanto mueve nada: una
operación que escribe nada no puede tener un efecto.

## Aditivo *versus destructivo

Uno cuestiona dibuja la línea, y  es la misma cuestión  el párrafo por encima de restos encima: **hace una
anotación que era válido bajo la estancia de versión anterior válida bajo este un?**

| Clase | de cambio |
| --- | --- |
| la clase añadió | la |
| clase aditiva sacó | **la** |
| clase destructiva rebautizó | **destructiva** (un traslado) más una Clase |
| de adición *re-*cased (*`car` → *`Car`) | **destructivo** — un rebautizar, y el *diff dice tan |
| la geometría añadió a una clase | la |
| geometría aditiva sacada de una clase | **color** |
| de Clase destructiva cambió | no un cambio en absoluto |
| el atributo Opcional añadió | el |
| atributo Requerido aditivo añadió | **el** |
| atributo destructivo sacó | **el** |
| atributo destructivo acaeció requerido | **Atributo** |
| destructivo  acaecía clase | de |
| Atributo aditiva opcional cambió | **destructiva** |
| *`select` la opción añadió | aditiva |
| *`select` la opción sacó | **Atributo** |
| destructivo *default Atributos | aditivos |
| cambiados *reordered | no un cambio en absoluto |

Las clases y los atributos están emparejados por **nombre exacto**, el cual es por qué un rebautizar lee como
traslado más una adición. Aquello mira disipado hasta que  recuerdas que *`Annotation.label_class`
está emparejado por serie exacta también: un rebautizar realmente hace huérfano cada anotación bajo el nombre
viejo. El *kernel no puede ver *intent, y adivinando en él  sería adivinar con alguien es
#sello .

Unas necesidades de versión publicadas al menos una clase: un vacío un (normalmente un equivocado *`[]`) está rechazado como
*`InvalidSchema`. Un borrador todavía puede ser vacío; sólo publicando está rechazado.

Dentro una versión, nombres de clase tienen que ser únicos ignorando caso, para la misma razón: *`Car`
junto a *`car` es dos clases que leídos como uno a todo el mundo excepto el código. Aquella regla es también
lo que marcas un *re-*casing el rebautiza de quién *intent no es una suposición: una versión no puede aguantar ambos,
tan *`car` dejando tan *`Car` llega sólo puede ser un rebautizar. El veredicto no mueve — las #sello
todavía llevan *`car` — pero el cambio  *`detail` nombres el *re-*casing y su coste, así que una superficie
explica él en vez de informar un traslado nadie hizo. Un *re-*casing con las #sello bajo el nombre
viejo está rechazada como cualquier traslado; *re-caso él antes marcaje, o mantener el *casing.

El *classifier vidas en *`kernel/domain/schema_diff.py` y es puro - dos secuencias en, un
veredicto fuera. *`preview` Carreras él contra la versión activa sin escribir, y añade el medio el
*classifier no puede saber - cuál de las clases que son caídos ya llevar #sello - así que una superficie puede
advertir antes de que  pide:

```python
preview = schemas.preview(project.id, proposed)
preview.diff.is_destructive  # True   - needs allow_destructive
preview.diff.destructive_classes  # frozenset({'lane'})
preview.is_refused  # False  - and no flag would change that if True
preview.blockers  # () - or (ClassCount(label_class='lane', ...),)
```

***`is_destructive` Y *`is_refused` es cuestiones diferentes**, y *conflating les es el bucle
*`SchemaChangeWouldOrphan` sienta fuera de *`DestructiveSchemaChange`  jerarquía para impedir: el primero
está contestado por pasar una bandera, el segundo por nada en absoluto. *`blockers` Es la misma estructura
*`SCHEMA_CHANGE_WOULD_ORPHAN` pone en su *`detail`, así que uno *renderer sirve el aviso y la
negativa.

El preestreno es aconsejable: nada está cerrado, así que una #sello escrita entre el preestreno y el publicar
marcas el publicar residuos, y que la negativa es el autoritario un. Qué  saca es la ronda
tropieza aquello estuvo condenado antes de que  estuvo enviado.

*`compare(project_id, from_version, to_version)` Hace igual entre dos almacenó versiones,
en cualquier dirección.

## Dos puertas encima angostando el contrato

```python
schemas.create_version(project.id, narrower)  # DestructiveSchemaChange
schemas.create_version(project.id, narrower, allow_destructive=True)  # → next version
```

La bandera es *`allow_destructive`, **no** *`confirm`. El dos guardia cosas diferentes y
no tendría que ser cogido por uno *`except`: *`confirm` estands delante de destruir dato (ve
*`ProjectService.delete`), y estos estands delante de angostar un contrato, cuyo remedio
habitual es "escribir una versión más ancha", no "decir sí más duro".

Un lote abierto mantiene la versión  clavó, así que una versión destructiva puede ser publicada antes de aquel
lote escribe otra anotación. Su anotación más tardía es válida bajo el alfiler de aquel lote, no bajo
el más nuevo activo *schema. Si aquel contenido está promovido, publicación de emisión lo valida en contra el
activo *schema y rechaza la emisión con cuentas de clase afectada hasta el contenido está reconciliada.

La segunda puerta No tiene ninguna bandera en absoluto cuándo el cambio propuesto  anotaciones huérfanas el *schema
#coto de mosto de ruta de publicación:

```python
# annotations already exist under 'lane'
schemas.create_version(project.id, without_lane, allow_destructive=True)
# → SchemaChangeWouldOrphan: annotations already exist under 'lane' (37)
```

Emigrando existiendo anotaciones a una versión nueva no existe todavía, y hasta que él  el
*kernel residuos más que dejar las #sello que señalan en una clase el contrato ya no
describe. *`SchemaChangeWouldOrphan` Es intencionadamente **no** una subclase de
*`DestructiveSchemaChange`: una visita que cogió la clase de base y *retried con la bandera
 bucle para siempre.

Los asuntos de orden - las #sello están contadas antes de la bandera desaparecida está informada. Una negativa
que pide *`allow_destructive` nunca es seguido por un seguro *`SchemaChangeWouldOrphan`
una vez la bandera está pasada: cuándo las #sello ya dependen encima lo que las gotas de cambio, la primera
negativa es la huérfana  un, y no ofrece ninguna bandera. El guardia dentro del escribir estancias el
control autoritario, así que una #sello escrita entre las dos llamadas todavía rechaza el *retry.
Las clases únicas nombraron por un *cambio* destructivo está comprobado, tan #sello bajo una clase la
versión meramente ensanchada nunca bloquear cualquier cosa, y tampoco hacer #sello en otro proyecto.

**El control es en el grano propio del cambio, no el nombre de clase.** Cada cambio destructivo dice
exactamente qué anotaciones él  hebra — un *`OrphanGuard` en el *`SchemaChange` — y
sólo aquellos lo bloquean, así que una clase que lleva las #sello se queda editables mientras el editar deja
aquellos etiqueta válidos:

| Anotaciones de | cambio destructivo que bloque él |
| --- | --- |
| la clase sacó | cada anotación de la Geometría |
| de clase sacada de una clase | las anotaciones de la clase dibujados como aquella forma |
| el atributo Requerido añadió | cada anotación de la clase — ninguno podría llevar un clave la versión  estuvo escrito debajo no declaró |
| el atributo sacó, o su clase cambió | las anotaciones que puestos el Atributo |
| de atributo acaeció requerido | las anotaciones  que no **lo** puso |
| *`select` la opción sacó | las anotaciones cuyo valor del atributo es que opción |

Sacando un atributo opcional nadie nunca puesto, o una opción nadie nunca escogió, es por tanto un
estrechamiento normal:  necesita la bandera y nada más. El *guarded *`INSERT` evalúa el mismo
predicado en SQL que las cuentas evalúan en Pitón, así que la negativa y su cuenta son respuestas a
una cuestión.

Contando aquellas #sello anda las ventajas del proyecto y lee cada cual uno es anotaciones , porque
el puerto de persistencia no tiene ninguna cruz-consulta de mesa: *`Repository.list` toma un solo *`parent_id`,
y el padre de una anotación es su ventaja. Aquello es *N + 1 lee, e intencionadamente tan en la
escala estas carreras en — cuándo  empieza para costar, el fijar es un método en el puerto, nunca un
*SQLAlchemy importación en un servicio.

## Atributos

Un atributo es *`string`, *`number`, *`boolean` o *`select` (el *roadmap a veces llama el
último un "*enum"). *`required` Dice una anotación tiene que llevar un valor; *`default` dice cuáles
valoran una superficie tendría que ofrecer cuándo él  no.  Son independientes - un atributo requerido
con un *default es una cosanormal, útil.

Por-validez de valor es el modelo  es, aplicado en *`kernel/domain/schema.py`, así que un *malformed
el atributo no puede ser construido en absoluto y nunca logra un servicio:

- Un *`select` necesidades al menos una opción, sin repite; nada más puede llevar opciones;
- un *`default` el mosto empareja su clase propia, y un *`select` *default tiene que ser uno de sus opciones;
- los nombres están desnudados y nunca espacio, y una clase no puede llevar dos atributos cuyos nombres
  difieren sólo por caso.

Reglas que necesidad la *versión* entera - nombres de clase duplicada, un *unimplemented geometría -
es *`SchemaService` es, y ambos crian *`InvalidSchema` (*`UnsupportedGeometry` es una subclase,
así que uno *`except` portadas cada manera una versión puede ser *malformed).

Una clase *`color` es un *hex valor - *`#rgb`, *`#rgba`, *`#rrggbb` o *`#rrggbbaa` - o ausente.  Está
comprobado por *`SchemaService` cuándo una versión está publicada, no por *`LabelClass`, y un color
una clase ya lleva en la versión activa pasa sin cambios - así que una versión almacenada antes de
la regla cargas quietas y todavía puede ser ensanchado. La exención es *keyed en el par de nombre de clase
y color, así que rebautizando una clase comprueba su color otra vez. Cualquiera otro color está rechazado con
*`InvalidSchema`.

Qué está validado aquí es definiciones **de atributo**. Valores **de atributo** están validados
a algún lugar más y en un tiempo diferente: en la anotación escribe tiempo, por *`AnnotationService`,
contra la versión el lote de la anotación clavado en aprobación - no contra la versión activa del
 proyecto. El juicio él está compartido más que *reimplemented: *`Attribute.rejects`
es el método que las respuestas "hace este atributo toma este valor", y ambos un *default y
una #sello lo pasa por. Ve [anotaciones.*md](annotations.md).

## En una terminal

```bash
visionset schema apply schema.json --project road-signs
visionset schema list --project road-signs
```

Para las clases sencillas allí es un *inline forma, sin lima. Repite *`--class NAME[:GEOMETRY[,GEOMETRY]]`:

```bash
visionset schema apply --project traffic --class car --class truck:bbox --class pedestrian:bbox
visionset schema apply --project traffic --class "vehicle:bbox,obb" --class "traffic light:polygon"
```

- Una clase sin *`:GEOMETRY` es un *`bbox`; *`car` y *`car:bbox` es la misma clase.
- Las geometrías venidas después del **último** colon, coma-separado, y es el *lowercase nombres los usos
  de lima (*`bbox`, *`obb`, *`polygon`, ...). Un nombre que contiene *`:` necesidades la forma de lima.
- *Whitespace Alrededor del nombre y cada geometría está ignorado; *whitespace dentro de un nombre está mantenido, así que
  cita él para la concha.
- Un *malformed *spec (ningún nombre, una geometría vacía, una geometría desconocida) sale 2 y publica
  nada; un nombre duplicado (caso-insensible) es la misma negativa de ámbito la lima coge, salida 1.
- Dar una lima **o** *`--class`, nunca ambos; dando tampoco sale 2.
- Colores, atributos, *keypoint *specs y señalamientos de texto no pueden ser escritos *inline y nunca es
  inventó: un *`keypoints` la clase aplicó de este modo tiene no *keypoint *spec. Uso la lima para aquellos.

Todo más está compartido con la forma de lima: la misma validación, idempotente *re-aplicación,
*`--description`, *`--provenance`, *`--allow-destructive`, y la negativa a anotaciones huérfanas.

La lima es ***JSON**, y  es byte -para-byte el mismo documento
*`POST /projects/{id}/schema/versions` toma:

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

Aquello es una reclamación probada  más que una promesa: *`tests/cli/test_json_contract.py` afirma que
*`visionset.wire`  *`label_class` y *`attribute` proyecciones haber exactamente *`LabelClassBody` es y
*`AttributeBody`  campos, y *`tests/cli/test_schema_commands.py::test_the_same_document_is_a_valid_request_body` valida un *schema documento (el ejemplo sin su *`required` campo) como ente de petición.

***JSON Y no *YAML.** Un segundo formato significa un *runtime dependencia en cada rueda, un segundo *parser
para mantener sincero, y dos formas que puede discrepar - mientras la superficie un *schema la lima tiene que
*interoperate con habla *JSON ya. *`yq . schema.yaml | visionset schema apply /dev/stdin` Es uno
canaliza fuera para quienquiera quiere uno.

**El documento *parses a través de los modelos de ámbito ellos**, tan *`LabelClass` es y *`Attribute`
propio *validators hacer el rechazando y ninguna regla aquí está reafirmada en el CLI. Aquellas negativas son **salida
2**, no 1: un *pydantic *`ValidationError` no es un *`VisionSetError`, y un *malformed la lima es un error
de uso  en el mismo sentido un *malformed ente de petición es un 422 . El mensaje lleva las
palabras propias del ámbito y la ruta al campo de ofender (*`classes.0.name`).

*`--allow-destructive` Es la bandera para el primer de las dos puertas encima. El segundo - un cambio que
 anotaciones huérfanas - tiene ninguna bandera, aquí tan en todas partes.

## *Concurrency

El número de versión próximo está computado de las versiones ya almacenadas, así que dos escritores pueden
acordar encima lo. El índice único en *`(project_id, version)` residuos el segundo, y el servicio
traduce que a *`SchemaVersionConflict`. El remedio es a *retry, el cual *re-lee el
máximo y tierras en la versión después de que.

La traducción pasa **fuera de** el *`unit_of_work` bloque: una vulneración de constreñimiento acaba
su transacción, así que no puede ser cogido y recuperado de interior un. Cualquiera otros viajes
de constreñimiento en sin cambios - no es este servicio es a *reinterpret. Ve
[persistencia.*md](persistence.md).

Aquello es el *concurrency historia para una **versión** - dos escritores que corren para publicar. Unas **razas**
de borrador de manera diferente, porque nada aproximadamente  es anexar-único: ve
[*Drafts](#drafts) abajo, y su propio *`STALE_WRITE`.

## En el navegador

*`@visionset/ui-core`  *schema el editor es la superficie  encima todo encima, y las
dos reglas  existe al honor es el dos  en esta página: una versión es **inmutable**,
así que los borradores de editor y publica *N+1 más que salvar en sitio; y las dos
negativas son **ambas 409 ** con únicos uno *override entre ellos, así que él ramas en el
*`code` y los espectáculos "Salvan en todo caso" para *`DESTRUCTIVE_SCHEMA_CHANGE` y nada pero
"Cerrar" para *`SCHEMA_CHANGE_WOULD_ORPHAN`.

La sección de Clases es una mesa , una fila por clase en *hotkey orden - su color, nombre, las formas
 puede ser dibujado con, sus atributos, cuánto ha sido dibujado con él, en cuántas imágenes, y su
*hotkey - y una fila abre que una clase en una capa en el borde de la página, puso fuera como un inspector: una
fila por hacienda, y cada cual atribuye un grupo que abre a sus filas propias. La capa edita una copia
y lo escribe al borrador una vez, encima Salvar; Anula deja el borrador como  era. Los tonos de flecha (y
*J/*K) movimiento entre filas. La #puesto de una clase es su *hotkey, elegido en la capa como su atajo, así que un
movimiento es un *unsaved cambio como cualquier otro. Una vez el borrador difiere de la versión en vigor, un
cometer aumentos de barra como una isla sobre el pie de la mesa con qué ahorro publicaría, *Discard
y Salvar. **Historia** en la banda de la sección abre cada versión publicada, más nuevo primero,
uno tacha cada cual en un *graph de caminos - el contrato comisariado en el camino principal, un corrido de las versiones
publicaron mientras anotando en una rama de su propio. Prensado uno lo abre leído-único en la misma
mesa, marcado contra la versión antes de que lo: cada nuevo, clase cambiada o sacada dice tan junto a
su nombre (un sacado uno mantiene su sitio, atacado a través de), las celdas que espectáculo movido qué estuvo
añadido y sacado, y una clase la comparación dice angosta el contrato lleva un aviso. Sus
filas abren a la clase en lleno - sus formas y sus atributos - con nada para editar. La jefa de la
versión tiene la manera atrás al borrador, un explorador a las versiones más viejas y más nuevas (y
cada versión, *searchable), y una manera de restaurarlo. Un restaurar marcas el borrador que las clases de la versión y
publica nada hasta que Salva, como la versión próxima: la historia nunca es reescrita. Ninguno de aquel es parte del contrato: el borrador, el preestreno y el publicar abajo ver
la misma clase lista cualquier cosa lo presenta. Ve [*ui.*md](ui.md#the-schema-editor-and-the-three-409s).

*`POST /projects/{id}/schema/preview` Rutas *`SchemaService.preview`, así que un cliente puede pedir
ambas cuestiones sobre un *borrador* antes de que  publica; el cometer la reseña de la barra lista los cambios del
 preestreno en el *kernel  palabras propias, y *`compare` restos la cuestión aproximadamente dos *publicó*
versiones, el cual es lo que  una versión abierta de la historia pide de la versión antes de que él - las celdas de la
mesa asoman qué movidos, y *`compare` sólo dice si cualquiera de él angosta.
*`POST /projects/{id}/schema/blocking-assets` Rutas *`SchemaService.blocking_assets`, el cual es el
listado  detrás de las cuentas.  Emerge tan **"marcos en la manera"**, en el diálogo una negativa
abre - logrado de la placa el cometer espectáculos de barra una vez el preestreno rechaza el borrador, de un Salvar los
residuos de preestreno, y de un traslado de clase  rechaza - más que como sección de la página.
Cada enlaces de fila a cada lote que aguanta su marco - una anotación no nombra ningún lote, tan  hay no
solo uno para enviar cualquiera a - y el diálogo asoma el primer doce y declara el total. Ambas
lecturas andan el proyecto una vez, la misma manera, así que la cuenta y las filas nunca discrepan. Ve
[*ui.*md](ui.md#frames-in-the-way),
[*api.*md](api.md#asking-before-you-are-refused) Y
[*api.*md](api.md#reaching-what-is-in-the-way).

## Borradores

*`SchemaEditor.tsx`  *`draft` encima y *`AddClassDialog`  *`session` es ambos **local** estatal -
 mueren en un *reload, en *navigating fuera, y en la máquina  estuvieron escritos encima.
*`SchemaDraftService` Es el servidor-entidad de lado que sobrevive todo tres, y  es intencionadamente
no un método añadió a *`SchemaService`: aquel servicio declara tan doctrina que  tiene no *`update`
y no *`delete`, y un borrador necesita ambos.

**Uno recluta por proyecto por *`kind`, y nada más concreto.** *`kind` Es un *`SchemaProvenance`
- *`curated` para la sección de Clases, *`annotation` para el *annotator es añadir-un-diálogo de clase - y unos
controles de proyecto como máximo uno recluta de cada, un *singleton la tienda aplica con un índice único en
*`(project_id, kind)`. no hay ningún nombre, ninguna historia y ninguna idea de quién escribió uno.

**Compartido, sin autor, porque el *workspace tiene ninguna identidad.** *`Token` Es un nombró
*credential más que una persona, y nada más aquí alega para ser uno. Un borrador por tanto
pertenece al proyecto y a todo el mundo aguantando un *credential a él - no a quienquiera escribió
último - cuál es también por qué dos personas que editan la misma clase de borradora es el caso normal este
diseño tiene que respuesta para, no un caso de borde.

**El almacenamiento es *permissive; editorial es donde  está validado.** *`DraftLabelClass` Espejos
*`LabelClass` con cada campo opcional y ninguna cruz-regla de campo comprobada - una clase sin nombrar
todavía, un seleccionar sin opciones todavía, un atributo nadie ha escrito una clase para. La validación no es
debilitada por aquel;  mueve al momento puede de hecho corrido. *`publish` Convierte cada clase
de borrador a la cosa real y llama *`create_version` exactamente como cualquier otra visita , así que cada
negativa una versión puede dar - *`InvalidSchema`, *`UnsupportedGeometry`, *`DestructiveSchemaChange`,
*`SchemaChangeWouldOrphan` - un borrador todavía puede dar, en la versión  está a punto de acaecido. Una clase
que no convertirá está rechazado como *`InvalidSchema`, nombrado por su #puesto (*`classes.3`), el mismo
 *locator un *malformed la clase coge a través de cada otra puerta.

***`revision` Las cuentas escribe, y un escribir decidido contra un *stale uno está rechazado, no fusionado.**
Cada escribir a un borrador de existir nombra la revisión  leyó; omitiendo la revisión pide para
*crear*, el cual está rechazado si un borrador ya existe - un escritor que nunca leído el borrador tiene,
por definición, no visto qué  está a punto de *overwrite. Un escribir nombrando una revisión el borrador desde entonces
ha movido el pasado cria *`StaleWrite`: alguien más es escribir aterrizado primero, y aplicando este uno
arriba  silenciosamente *discard lo. *`publish` Carreras el control idéntico contra su propio
*`expected_revision`, así que un borrador no puede ser publicado fuera de bajo la persona aproximadamente para  salvarlo
tampoco.  hay intencionadamente ninguna bandera que escribe o publica en todo caso - *re-leyendo y decidiendo
otra vez es la manera única pasada lo, la misma regla [*Concurrency](#concurrency) por encima de estados para la raza propia de una
versión. Cada superficie requiere que revisión para publicar: el ente del RESTO, *MCP
*`publish_schema_draft` y *`visionset schema draft publish --revision N` igualmente.

***`based_on` Sobrevive un escribir aquello no lo menciona.**  Es la versión  el borrador estuvo sembrado
de, y un borrador cuyo *`based_on` es detrás de la versión activa estuvo escrita contra un contrato
aquello ha desde entonces movió. Las clases y la nota están reemplazadas totalidad  en cada escribir, pero un omitido
*`based_on` mantiene el valor almacenado - el RESTO está omitido campo , *MCP *`set_schema_draft` está omitido
el parámetro y el CLI es omitió *`--based-on` igualmente - así que un reescribe puede no silenciosamente borrar aquella
señal. Aclarando  es explícito: *`null` en el ente de RESTO, *`clear_based_on` en *MCP,
*`--clear-based-on` en el CLI.

**Editorial pasa el borrador.** Un exitoso *`publish` *discards la fila si o no una versión
nueva era de hecho escrita - un borrador que propuso el contrato ya en vigor tiene nada
dejó para decir una vez que la cuestión está contestada. *`get` Después encuentra ninguno, y el próximo *`save`
inicios un borrador fresco en revisión 1, sembrado de cualquier es ahora activo. Editorial no es una
transacción con el *discard aquello lo sigue: *`create_version` abre su propio, así que un accidente entre
el dos puede dejar un borrador pasado cuyo *`based_on` es detrás de la versión él sólo ayudado crea.
Aquello no es un modo de fallo nuevo - cada superficie aquí ya anuncia un borrador que mueve debajo
un lector, y esto es el mismo estatal logrado por una puerta diferente.

## El flujo de rescate, cuándo una clase ya existe

Creando una clase cuyo nombre la versión publicada ya declara no **es** contestado con
un error.  Está contestado con una oferta: el *annotator es añadir-un-diálogo de clase dice lo que aquella
clase acepta hoy y qué publicando añadiría a él, y su botón primario lee
*`Add polygon to "sign"`. Alguien escribiendo un nombre que existe casi siempre quiere dibujar aquella
clase como forma él  no haber todavía, y el producto puede sencillamente  que.

El ensanchando lleva el color y los atributos de la **clase** de existir, no la forma es: el
diálogo estuvo abierto para hacer una clase nueva, así que publicando su color de espacio tranquilamente secaría lo que
la clase ya declaró. Sólo el movimiento de geometrías.  Sale a través del normal
*`create_version` ruta, así que  es un normal *schema cambio - aditivo, necesitando ninguna bandera, y
produciendo la versión próxima como cualquier otro.

Dos colisiones, y sólo uno de ellos es una oferta. Un nombre escribió dos veces en **uno sentando** estancias
una negativa: ambas entradas están siendo escritas ahora, así que fusionándoles  sería adivinar cuál del
dos estuvo significado.

Nombres de clase son todavía únicos dentro de una versión, ignorando caso. Qué cambiado es lo que la
interfaz hace aproximadamente lo.

## Tomando una geometría fuera pide sobre la forma, no la clase

Sacando un de las geometrías de una clase es destructivas — el contrato angosta — tan  necesita
*`allow_destructive`. Si  está *rechazado francamente* es una cuestión separada, y  está pedido en
el grano una anotación de hecho tiene: una anotación lleva una clase **y una forma**, de modo que
el par es qué lo decide.

Un *`car` aceptando *`bbox · polygon` cuyas #sello son todas las  cajas  pierde nada cuando *`polygon` va,
y el publicar pasa por. El mismo cambio está rechazado, por la negativa ninguna bandera *overrides, el
momento un *`car` el polígono existe — y la cuenta en aquella negativa es el número de anotaciones
que de hecho sería *orphaned, no el número los controles de clase.

Tres clases de angostar, y  difieren sólo en cuánto de una clase  condenan:

| El cambiar | Qué  puede huérfano |
| --- | --- |
| una geometría sacada de unas anotaciones | de clase de aquella clase que lleva **que forma** |
| la clase sacó | cada anotación de él, cualquier forma |
| un atributo añadió tan requerido, sacado, o angostó | cada anotación de él, cualquier forma |

El últimos dos enumeran cada forma la clase *utilizó para* declarar, el cual es completo porque una
anotación estuvo validada contra aquel *declaration cuándo  estuvo escrito.

*`preview` Respuestas con el mismo puestos el publica emparejará encima, así que el advirtiendo unos espectáculos de cliente
antes de que  pide y la negativa  puede volver no puede discrepar.

## La exportación es sin cambios

Un formato declara qué geometrías  puede llevar y cuál  lleva reducido, y cada
ramas de exportador en la geometría **unos controles** de anotación - nunca en su clase. Así que una clase
que acepta dos formas necesita ningún cambio de exportador: *YOLO escribe su totalidad de cajas y escribe sus
polígonos como *bounding cajas, COCO lleva ambos, y el *pre-informe de exportación nombra todo de él
antes de que cualquier cosa está escrita. Ve [emisiones.*md](releases.md).

El cosa que hizo el movimiento es el informe   forma. Es ahora uno rema por *`(class, geometry)`
más que por clase, porque una clase que aguanta las cajas y los polígonos es *dos* respuestas  bajo unas
cajas-el formato único y una fila sola sólo podrían llevar uno de ellos - describiendo a medias su salida
propia erróneamente *whichever lo eligió.
