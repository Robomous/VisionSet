# Análisis de conjuntos de datos

Analytics responde "¿qué hay en este conjunto de datos y qué elementos componen ese número?" una consulta
El contrato sirve a todas las métricas, a través del tronco de un conjunto de datos tal como está o a través de una versión publicada.
Cada respuesta dice qué se midió, sobre qué evidencia y mediante qué algoritmo, y devuelve una
token que resuelve las ocurrencias exactas detrás de cada conteo.

Análisis sólo lectura. Una consulta nunca escribe, nunca ejecuta un modelo y nunca cambia una versión.

## Rutas

| Ruta | Qué hace |
| --- | --- |
| `GET /datasets/{dataset_id}/analytics/metrics` | El catálogo de métricas: unidad, agrupaciones y si esta compilación calcula cada métrica |
| `POST /datasets/{dataset_id}/analytics/query` | Una métrica sobre el tronco del conjunto de datos |
| `POST /releases/{release_id}/analytics/query` | Una métrica sobre los contenidos congelados de un lanzamiento |
| `POST /analytics/compare` | Una métrica para dos lados de un proyecto y en qué se diferencian |
| `GET /analytics/selections/{token}/occurrences` | Las ocurrencias detrás de un token de selección, paginadas con `limit` y `offset` |

Una consulta es `POST` porque sus filtros son un documento. Todavía es de sólo lectura. El SDK es
`AnalyticsService` (`list_metrics`, `query`, `compare`, `resolve_selection`).

## CLI y MCP

Ambos son clientes ligeros de `AnalyticsService` y responden a los mismos documentos: `--json` y un MCP.
Los resultados son clave para los cuerpos REST clave. Un proyecto nombra su conjunto de datos; `--release TAG` (CLI) o
`tag` (MCP) nombra una versión en su lugar.

```text
visionset analytics metrics --project road-signs
visionset analytics query --project road-signs --metric class_counts --group-by geometry_kind
visionset analytics query --project road-signs --release v1 --metric class_counts --split train
visionset analytics query --project road-signs --metric diversity --model curated
visionset analytics query --project road-signs --metric image_quality_distribution --mode compute --group-by brightness
visionset analytics query --project road-signs --metric embedding_score_distribution --group-by uniqueness --model curated
visionset analytics compare --project road-signs --metric class_counts --baseline-release v1
visionset analytics occurrences TOKEN --limit 20 --offset 20
visionset analytics correct TOKEN --name "fix small signs" --dry-run
```

Sin `--json`, `query` imprime el estado, revisión de evidencia, unidad, denominador, cobertura y el
cubos (un histograma como `BIN` y su `RANGE` exacto), luego el token de selección para todo
contado y el siguiente cursor. Un no disponible
la métrica imprime su motivo y sale 0. `analytics metrics` también toma `--release` y
`list_analytics_metrics` a `tag`; REST no tiene una ruta de catálogo para una versión.

Las herramientas MCP son `list_analytics_metrics`, `query_analytics`, `compare_analytics`,
`list_selection_occurrences`, `get_selection_correction_plan` y `create_selection_corrections`.
Un rechazo es el resultado habitual de `{"error": {"code", "message", "retry_with", "hint"}}` con
`isError` falso.

Los límites y los rechazos son los que están debajo en cada superficie. Se rechazan dos tipos de mal valor en
diferentes puntos:

- Un tipo de geometría o división `metric`, `mode`, `embedding_model` desconocido se rechaza antes de la llamada: haciendo clic en
  salida 2 (`USAGE_ERROR` en `--json`) y por el esquema del argumento MCP (`isError` verdadero). DESCANSO
  respuestas 422 `VALIDATION_ERROR`.
- Todo lo demás lo juzga el SDK: `bins`, `limit`, `offset`, el filtro de clase, una incógnita.
  `group_by` (cualquier valor de la fila `group_by` debajo que la métrica no enumera), y tokens y
  cursores. Su negativa es `VALIDATION_ERROR` o un
  código de análisis, en la salida CLI 1 o en el resultado del error de MCP.

## Una consulta

| Campo | Significado | Límites |
| --- | --- | --- |
| `metric` | Un nombre de catálogo, por ejemplo `class_counts` | |
| `filters` | `classes`, `geometry_kinds`, `splits`; una lista vacía no filtra | Como máximo 16 clases de 1 a 255 caracteres |
| `group_by` | Uno de `class`, `geometry_kind`, `split`, `width`, `height`, `aspect_ratio`, `issue`, `split_pair`, `similarity`, `provenance`, `sharpness`, `brightness`, `contrast`, `clipped_fraction`, `short_edge`, `uniqueness`, `representativeness`, `outlier_score`, como enumera el catálogo por métrica | Como máximo uno; la primera agrupación de la métrica cuando se omite. Una métrica que no muestra ninguno toma ninguno |
| `bins` | Contenedores de histograma o celdas de cuadrícula por lado para `spatial_distribution` | 2 a 64, predeterminado 20 |
| `limit` | Cubos por página | 1 a 200, predeterminado 50 |
| `cursor` | `next_cursor` | de la página anterior |
| `mode` | `read` utiliza únicamente evidencia almacenada; `compute` puede derivar de evidencia almacenada | Predeterminado `read` |
| `embedding_model` | Cuyos vectores almacenados `diversity`, `embedding_score_distribution` y `split_leakage` se comparan: `curated`, el modelo [incrustación de evidencia ](quality.md#embedding-evidence) jueces (`--model` en la CLI). Cualquier otra métrica la ignora y responde como si estuviera omitida | Omitido, no se lee ningún vector |

Ninguno de los modos ejecuta inferencias ni escribe nada. Un valor fuera de límites es 422 `VALIDATION_ERROR`.

Cada consulta y cada página de selección lee el alcance completo: el tronco de un conjunto de datos, una anotación
leído por miembro, o manifiesto de un lanzamiento. `limit` y `offset` vincularon la respuesta, no la lectura,
por lo tanto, al hojear un conjunto de datos grande se lee una vez por página.

Nada se almacena en caché y nada se actualiza por sí solo: para ver evidencia de cambios, vuelva a consultar. un
token o cursor acuñado antes de que se rechace el cambio como `ANALYTICS_SELECTION_STALE`. Que consulta,
un desglose y un costo de comparación de 500 a 5000 imágenes, en una máquina, está en
[Rendimiento](performance.md#analytics).

## Un resultado

Un resultado lleva `schema_version`, `scope` con su `evidence_revision` y `computed_at`,
`status`, `unit`, `denominator`, `denominators` cuando una métrica tiene más de una (la primera es
`denominator`), `coverage` (`total`, `measured`, `missing`, `stale`), `provenance` (`algorithm`,
`version`, `params_hash`, `thresholds` una métrica juzgada por y `embedding_model` cuyo
vectores que comparó, cada uno nulo cuando no tiene ninguno), `buckets` en el orden de la métrica, un opcional
`histogram`, `next_cursor` y `selection` para todo lo contado. Un depósito tiene un `key`, un
`value`, el `assets` distintivo detrás de él, un `per_asset` significa donde la métrica define uno (nulo
cuando su población está vacía), un `facet` (una segunda clave por la que algunas métricas dividen un depósito, nula
de lo contrario) y su propio `selection`, que resuelve exactamente esos activos.
Un resultado disponible aún puede llevar un `reason`: indica lo que cuenta `coverage.missing`.

`coverage` cuenta activos para la mayoría de las métricas, anotaciones para `spatial_distribution` y etiquetas de modelo.
para `confidence_distribution` y vectores para `diversity`, `embedding_score_distribution` y
`split_leakage` con un modelo, independientemente del `unit` de la métrica.

`status` es `available`, `unavailable` o `stale`. Una métrica que esta compilación aún no calcula, una
dividir agrupación o filtrar sobre un alcance sin pliegues divididos, `quality_issue_counts` o
`image_quality_distribution` en modo `read` o sobre más imágenes de las que decodifica una consulta, `diversity`
o `embedding_score_distribution` sin `embedding_model`, o una comparación de más vectores
que una consulta compara las respuestas `unavailable` con `reason`. Ese es un resultado normal, no un error.

## Métricas

Un objeto es una anotación sobre un activo. Una pista nunca es una unidad: un objeto rastreado visto en
Tres cuadros son tres objetos en tres activos.

| Métrica | Agrupar por | `value` | `assets` | Denominadores | La cobertura cuenta |
| --- | --- | --- | --- | --- | --- |
| `class_counts` | `class`, `geometry_kind`, `split` | Anotaciones | Activos que los llevan | Anotaciones | Activos |
| `class_distribution` | `class` | Anotaciones de la clase | Activos con al menos uno | Anotaciones, luego activos | Activos |
| `split_breakdown` | `split` | Anotaciones en el pliegue | Cada activo en el redil | Anotaciones, luego activos | Activos |
| `image_dimensions` | `width`, `height`, `aspect_ratio` | Activos en la papelera | Los mismos activos | Activos medidos | Activos |
| `object_count_histogram` | ninguno | Activos con tantas anotaciones | Los mismos activos | Activos | Activos |
| `spatial_distribution` | ninguno | Anotaciones centradas en la celda | Activos que los llevan | Anotaciones colocadas | Anotaciones |
| `quality_issue_counts` | `issue` | Imágenes con la señal o hashes de contenido compartido | Activos detrás de ellos | Activos que mantienen los filtros | Activos |
| `split_leakage` | `split_pair` | Grupos compartidos en los dos pliegues, por hash de contenido o, con un modelo, por vector | Sus activos en esos pliegues | Hashes de contenido distintos | Activos o vectores con modelo |
| `diversity` | `similarity` | Grupos casi duplicados o singletons | Sus activos | Vectores comparados | Vectores |
| `image_quality_distribution` | `sharpness`, `brightness`, `contrast`, `clipped_fraction`, `short_edge` | Imágenes cuya medida está en la papelera | Los mismos activos | Imágenes medidas | Activos |
| `embedding_score_distribution` | `uniqueness`, `representativeness`, `outlier_score` | Activos cuya puntuación del vector está en el contenedor | Los mismos activos | Vectores puntuados | Vectores |
| `label_verification` | `class`, `provenance` | Etiquetas, con `facet` `verified` o `unreviewed` | Activos que los llevan | Etiquetas | Activos |
| `confidence_distribution` | ninguno | Etiquetas de modelos cuya confianza reportada está en el contenedor | Activos que los llevan | Etiquetas de modelo rayadas | Etiquetas de modelo |
| `review_queue` | ninguno | La puntuación de la entrada | El activo del sello | Etiquetas en cola | Activos |
| `review_status_breakdown` | ninguno | Activos en estado de revisión | Los mismos activos | Activos | Activos |
| `reviewed_negatives` | ninguno | Activos sin etiquetas, revisados ​​o no | Los mismos activos | Activos sin etiquetas, luego activos | Activos |

`class_counts` está de acuerdo con `GET /datasets/{dataset_id}/stats` sobre un conjunto de datos.

`class_distribution` informa objetos e imágenes uno al lado del otro y nunca los mezcla: `value` es
sobre el denominador de anotaciones y `assets` sobre el denominador de activos, cada activo dentro del alcance.
`per_asset` son las anotaciones de la clase divididas por el denominador de ese activo.

`split_breakdown` enumera `train`, `val` y `test` en ese orden, incluidos los pliegues vacíos, para un
comunicado publicado con una receta dividida. El `assets` de un pliegue también cuenta sus activos no anotados, y
`per_asset` son las anotaciones del pliegue por activo, nulas para un pliegue vacío. Con una clase o geometría
El filtro, el `assets` de un pliegue y su selección son solo los activos que llevan una anotación coincidente.
Sobre un conjunto de datos o una versión sin una receta dividida, es `unavailable`.

`image_dimensions` agrupa el ancho, alto o ancho registrado de cada activo dividido por alto. con
`bins` = n, los n + 1 `histogram.edges` tienen el mismo ancho desde el valor medido más pequeño hasta el
el más grande, `edge[i] = min + (max - min) * i / n`, con ambos extremos exactos. Si cada valor es igual
el rango es `[v, v + 1]`. Un valor `x` cae en el contenedor `i` cuando `edge[i] <= x < edge[i + 1]`, y el
el valor más grande cae en el último contenedor. Las claves de depósito son los índices de contenedor `0` a `n - 1`, cada contenedor
enumerados, y VSPACEHOLDER10END tiene los mismos valores. Una imagen sin tamaño grabado o una
activo de nube de puntos, nunca se adivina: `coverage.missing` lo cuenta y `reason` dice cuál. con un
filtro de clase o geometría, solo se agrupan los activos que llevan una anotación coincidente.

Las claves `object_count_histogram` son recuentos de anotaciones en orden numérico. `0` significa que no se almacena
anotación que coincide con los filtros. No es una afirmación revisada negativa: si alguien revisó
un activo y no encontró nada es lo que responde `reviewed_negatives`, solo sobre un conjunto de datos.

`spatial_distribution` coloca el centro de cada anotación, la mitad de su extensión alineada con el eje,
dividido por el ancho y alto del activo, en una cuadrícula de n por n. La celda `i` abarca `[i / n, (i + 1) / n)`
en cada eje, la última celda cerrada; la celda se calcula en aritmética exacta, por lo que un centro en una
El límite aterriza en la celda que abre. Las claves son índices de celda `x,y` desde la parte superior izquierda, ordenados por fila
luego columna, y solo se enumeran las celdas que no están vacías. La extensión es exacta para `bbox`, `obb`,
`polygon`, `polyline` y `keypoints` (se excluyen los vértices sin etiquetar) y es un envolvente de `mask`
caja. Estos nunca se colocan y aterrizan en `coverage.missing` con `reason` nombrándolos:
`classification_tag`, `cuboid_3d` y `polyline_3d`, que no tienen extensión en la imagen; cualquier cosa
sobre un activo sin tamaño registrado; una máscara vacía o un esqueleto sin vértice etiquetado; una mascara
cuyo tamaño no sea el del activo; y un centro fuera de la imagen.

`review_status_breakdown` enumera `labeled`, `reviewed_empty` y `unreviewed` en ese orden, vacío
depósitos incluidos, sobre el [estado de revisión de cada activo](#verified-and-unreviewed-labels). el
El denominador son los activos que mantienen los filtros. Un filtro de clase o geometría mantiene los activos que transportan
una etiqueta coincidente; El estado de cada activo todavía se juzga a partir de todas sus etiquetas.

`reviewed_negatives` solo analiza los activos sin etiqueta almacenada y enumera `reviewed_empty` y
`unreviewed_empty`, cubos vacíos incluidos. Sus denominadores son `assets without labels`, entonces
`assets`, todos los activos que conservan los filtros. Un activo que contiene solo etiquetas de modelo no revisadas tiene etiquetas,
entonces no está en ninguno de los cubos. Un filtro de clase o geometría mantiene solo activos etiquetados, por lo que ambos depósitos
son 0 y `reason` dice por qué: no es una afirmación de que no hay aspectos negativos.

Ambos responden `unavailable` sobre un comunicado, que no registra quién juzgó sus activos.

`quality_issue_counts` (agrupado por `issue`) cuenta las [señales de imagen](quality.md#image-signals) por
código sobre las imágenes del alcance y agrega un depósito `DUPLICATE_CONTENT` cuyo valor es el número de
el contenido comparte dos o más activos mediante hash; tres copias de una imagen son un grupo. No puntúa nada
propio: las señales son el informe de señal de imagen del conjunto de datos, medido según el valor predeterminado
umbrales y sin su límite de evidencia. `provenance.thresholds` enumera los umbrales y
`provenance.version` es la versión del algoritmo de señal de imagen. Ambos están vinculados a VSPACEHOLDER5END y
en cada token de selección, por lo que un cursor acuñado bajo otros umbrales u otra versión es
`ANALYTICS_TOKEN_INVALID` y un token es `ANALYTICS_SELECTION_STALE`.

Decodifica imágenes, por lo que necesita `mode=compute`; `read` responde `unavailable`. Una ficha acuñada por un
La consulta `compute`, o creada manualmente, resuelve exactamente lo que mostraría una consulta `compute`.
`coverage.total` son todos los activos en el alcance, independientemente de los filtros, como para `class_counts`.
`coverage.measured` cuenta las imágenes decodificadas entre los activos que mantienen los filtros y
`coverage.missing` las imágenes allí cuyos medios faltan o no se decodifican, que también son
`IMAGE_UNMEASURABLE` cucharón. Los activos que no son imágenes no están en ninguno de los dos. Un token resuelto después de los medios.
desaparecido devuelve el conjunto `IMAGE_UNMEASURABLE` actual en ese momento. El denominador son los activos que
Los filtros mantienen: un filtro de clase o geometría mantiene los activos que llevan una etiqueta coincidente y una división.
filtrar los activos en esos pliegues. Una señal nunca es un defecto y no se elimina nada.

`DUPLICATE_CONTENT` es solo bytes exactos, y en el troncal de un conjunto de datos siempre es cero, porque un
El proyecto tiene un activo por hash de contenido. Se activa solo en una versión cuyo manifiesto se creó a mano.
o importado. Un cero significa que no se encontró ninguna mediante hash, no que no haya dos imágenes iguales.

**Costo.** Cada página de consulta y cada página de desglose de un depósito de señales decodifica cada imagen dentro del alcance.
nuevamente, uno a la vez, y no se almacena nada en caché. `limit` limita los depósitos devueltos, no las imágenes
decodificado. Lo que limita la decodificación es `ANALYTICS_MAX_DECODED_IMAGES`, 1000 imágenes, contadas después
los filtros de clase, geometría y división y sobre los recursos de imagen únicamente. Una consulta sobre más respuestas.
`unavailable` sin decodificar nada, con el motivo `scope too large: N images exceed the 1000
an analytics query decodes; narrow it with class, geometry or split filters`. Un cubo de señales
el desglose de más se rechaza como 422 `ANALYTICS_TOKEN_INVALID` con la misma oración; una ficha
acuñado antes de que un conjunto de datos supere el límite se rechaza como `ANALYTICS_SELECTION_STALE` primero,
porque su revisión de evidencia se movió. El valor `DUPLICATE_CONTENT` y su desglose, y
`split_leakage`, lee solo hashes de contenido, no decodifica ninguna imagen y no está limitado de esta manera.

`split_leakage` (agrupado por `split_pair`) responde sobre un comunicado publicado con una receta dividida; un
El tronco del conjunto de datos o una versión sin uno es `unavailable`. Un depósito como `train:test` cuenta el
hash de contenido que comparten los activos en ambos pliegues, y su selección se resuelve en esos activos; un
El activo en ningún pliegue no se cuenta. El denominador es cada hash de contenido distinto en los pliegues.
juzgados, incluidos los solteros. Un grupo que abarca los tres pliegues cuenta una vez en cada uno de sus tres
pares, por lo que los cubos pueden sumar más que los grupos que tienen fugas.

Esta es una verificación invariante de hash exacto. La receta dividida siempre coloca bytes idénticos en un solo pliegue,
por lo que cualquier comunicado que corte lee cero; un cero significa que se verificó el invariante, no que los pliegues se mantengan
No hay imágenes similares. Un cubo significa que los pliegues de un comunicado rompen esa garantía. No se reasigna nada ni
eliminado.

Con `embedding_model`, `split_leakage` también cuenta grupos casi duplicados de vectores almacenados, como
`diversity` los encuentra a continuación, cuyos activos se encuentran en más de un pliegue. Sus cubos tienen llave
`similar:train:test` y así sucesivamente, además de los de hash exacto, y resuelve los activos de esos
grupos en los dos pliegues. Una copia con bytes idénticos tiene un vector idéntico, por lo que un hash exacto
grupo cuyas copias contienen un vector actual también es casi duplicado: el exacto y
Los depósitos de `similar:` se superponen y al sumarlos se cuenta la misma fuga dos veces. `coverage.measured`,
`missing` y `stale` luego cuentan los vectores y se aplica el vector vinculado a continuación. sin modelo
nada cambia. Sobre el límite vectorial, la consulta vinculada al modelo es `unavailable` en su conjunto, exacta
cubos incluidos, y su razón lo dice; la misma consulta sin `embedding_model` dice no
vector y aún responde a los depósitos de hash exacto.

`diversity` (agrupado por `similarity`) responde solo cuando la consulta nombra un `embedding_model`;
sin uno es `unavailable` con un motivo que dice nombrar uno. Compara el activo total
vectores de ese modelo almacenados para los activos que mantienen los filtros; los vectores de región no se comparan. un
El vector del activo es actual cuando se almacena bajo la clave, su contenido y el modelo dan ahora, el
juicio [incorporar evidencia ](quality.md#embedding-evidence) hace. Sólo una tenencia de activos
vectores de otro modelo o revisión, o de otro contenido, cuentan en `coverage.stale`, y uno
no manteniendo ninguno en VSPACEHOLDER5END; ninguno se compara y nada se calcula ni se elimina.
La partición es por vector de activos totales, a diferencia de la incorporación de evidencia, que cuenta los activos y
regiones separadas: un activo cuyo único vector actual es un vector de región cuenta como faltante, y uno
mantener el vector de activos de otro modelo junto a un vector de región actual se considera obsoleto. una corriente
vector que no se puede comparar, todo cero o de otra dimensión que la mayoría de los alcances, también
cuenta como faltante en lugar de fallar en la consulta. `coverage.measured` son los vectores comparados,
que también es el denominador.

Dos activos están casi duplicados cuando el coseno de sus vectores es al menos 0,95
(`ANALYTICS_NEAR_DUPLICATE_COSINE`), y un grupo une todos los activos accesibles a través de dichos pares,
por lo que dos miembros de un grupo pueden estar más separados que eso. El depósito `near_duplicate` cuenta
los grupos y resuelve sobre sus bienes; `singleton` no cuenta los activos comparados en ningún grupo. ambos
son valores de la unidad `groups`: un singleton es un grupo de uno. `provenance.thresholds` lleva
`min_cosine`, `provenance.embedding_model` el modelo y su revisión, y ambos están vinculados a
`params_hash` y cada token. Un casi duplicado es un hallazgo que una persona debe revisar: no hay nada
eliminado, fusionado o movido a otro pliegue. La unicidad, la representatividad y las puntuaciones atípicas son
agrupado por `embedding_score_distribution` a continuación; los vectores, clusters y medoides marcados son los
separado [incrustación-informe atípico ](quality.md#embedding-outliers) y
[informe de unicidad y representatividad](quality.md#embedding-uniqueness-and-representativeness),
un [subconjunto diverso](quality.md#embedding-subsets) es una vista previa separada, y un
[La proyección bidimensional ](quality.md#embedding-projection) es una imagen separada, que el
El navegador dibuja como [incrustar map](#the-embedding-map).

**Vector vinculado.** Cada par de vectores se compara en Python puro, por lo que el tiempo crece con el
cuadrado de su número: 500 vectores de 768 dimensiones tardan unos 3 segundos en una computadora portátil, por
página de consulta y por página de desglose, sin nada almacenado en caché. `ANALYTICS_MAX_COMPARED_VECTORS` es 500,
se cuenta después de los filtros sobre los vectores actuales únicamente, antes de leer cualquier vector. una consulta al respecto
responde `unavailable` con `scope too large: N vectors exceed the 500 an analytics query compares;
narrow it with class, geometry or split filters`, y se desglosa
`ANALYTICS_TOKEN_INVALID` con la misma frase. Buckets `split_leakage` de hash exacto y sus
los desgloses no leen ningún vector. Los propios miembros del ámbito todavía se leen completos, una anotación
leído por miembro como para cada métrica y mantenido en la memoria para la consulta; esa lectura no está limitada.

### Distribuciones de puntuación

`image_quality_distribution` y `embedding_score_distribution` agrupan una puntuación por activo, por lo que se muestra un gráfico
puede mostrar dónde cae un umbral entre los activos del alcance en lugar de solo cuántos lo cruzaron.
Su agrupación nombra la partitura; el primero en la lista es el predeterminado. Los contenedores, bordes y llaves son como para
`image_dimensions`: `bins` contenedores de igual ancho desde el valor más pequeño hasta el más grande, cada contenedor
enumerados en orden numérico y `histogram.counts` con los mismos valores. La selección de cada contenedor.
resuelve exactamente los activos que contiene, y al resolver uno se mide cada activo nuevamente, porque una ventaja
Depende de cada valor. Ninguno puntúa nada propio, ni tiene un umbral propio,
y nada se marca, elimina o mueve a otro pliegue en una partitura.

`image_quality_distribution` mide cada imagen como el [informe de señal de imagen](quality.md#what-is-measured)
lo hace, redondeado a 4 lugares como su evidencia es: `sharpness` (variación del laplaciano, desenfoque),
`brightness` (valor de gris medio, exposición), `contrast` (desviación estándar de gris),
`clipped_fraction` (cuota de píxeles en 0-2 o 253-255) y `short_edge` (el borde más corto en píxeles,
resolución). `provenance.thresholds` lleva los umbrales de señal predeterminados, como `min_sharpness`
y `max_brightness`, por lo que un gráfico puede marcar dónde comienza una señal, y `provenance.version` el
versión de señal de imagen; ambos están vinculados a `params_hash` y a cada token. Decodifica imágenes, por lo que
necesita `mode=compute`, y se mantiene en el mismo límite `ANALYTICS_MAX_DECODED_IMAGES`, marcado
antes de decodificar cualquier imagen, como `quality_issue_counts`. `coverage` es como `quality_issue_counts`;
las imágenes cuyos medios faltan o no se decodifican, y los recursos filtrados que no son imágenes,
nunca se agrupan, y `reason` indica cuántos de cada uno.

`embedding_score_distribution` lee los mismos vectores de activos completos actuales del modelo nombrado que
`diversity`, con el mismo `coverage.stale` y `coverage.missing` (un vector todo cero, o uno de un
dimensión minoritaria, cuenta como faltante), el mismo límite de vector verificado antes de leer cualquier vector, el
mismo `+` en la revisión de evidencia, y el mismo rechazo sin modelo. Los califica como un solo grupo.
bajo los parámetros predeterminados de los informes:

- `uniqueness` es la distancia media del coseno de un vector a su `k` otros más cercanos, 0 a 2, siendo mayor
  más raro, como en el [informe de singularidad y representatividad](quality.md#embedding-uniqueness-and-representativeness).
- `representativeness` es `1 - d / 2` para `d` la distancia del coseno del vector a su propio grupo.
  medoide, 0 a 1, siendo 1 el medoide, de las k-medias predefinidas de ese informe. Es una puntuación por vector, por lo que
  está desechado como los demás; los propios grupos son los del informe.
- `outlier_score` es el factor atípico local del vector, la puntuación
  [incrustación de indicadores de informe atípico ](quality.md#embedding-outliers) de forma predeterminada, cerca de 1 para un típico
  vector.

`provenance.thresholds` lleva los parámetros numéricos: `k`, `min_group_size`, `coverage_radius`
y `seed` para los dos primeros, `k`, `max_lof` y `max_knn_distance` para `outlier_score`, donde
`max_lof` es donde el informe comienza a marcar. `provenance.version` es la versión de ese informe y
`provenance.embedding_model` el modelo y su revisión; todos ellos están vinculados a `params_hash`
y cada ficha. Menos vectores comparables de los que necesita un grupo (6 según los valores predeterminados) no puntúan nada:
la respuesta es `available` sin contenedores, `coverage.measured` 0 y `reason` que dice cuántos hay
necesario. Estas puntuaciones son señales: un vector raro no es defectuoso.

Una puntuación de incrustación es relativa a los vectores entre los que se puntúa, y esos son los valores actuales.
vectores del alcance que lee la consulta, después de sus filtros. Los informes califican todo el baúl, por lo que un
La puntuación del vector aquí es igual a la del informe sólo para una consulta sin filtrar en el tronco: en un
liberar, bajo una clase, geometría o filtro dividido, o dentro del token de un lado de comparación, el mismo
El vector puede obtener puntuaciones diferentes porque sus vecinos y grupos difieren. Una medida de imagen
Depende únicamente de su imagen y nunca difiere de esta manera.

El token de selección de un contenedor también lleva un resumen de cada imagen medida y su valor para
`image_quality_distribution`, ya que un contenedor de incrustación lleva los vectores que lee. Medios que desaparecieron
o ahora mide de manera diferente, ya que la consulta hace que el token `ANALYTICS_SELECTION_STALE` en lugar
que resolver sobre otros activos; consulta nuevamente.

`label_verification`, `review_queue`, `review_status_breakdown` y `reviewed_negatives` responden
`unavailable` sobre un lanzamiento. Las métricas de revisión a continuación leen únicamente las etiquetas almacenadas y el progreso del trabajo:
no hacen predicciones y nunca ejecutan un modelo.

Todas las demás métricas catalogadas que no figuran en la lista anterior responden a `unavailable` en esta compilación.

### Etiquetas verificadas y no revisadas

Una etiqueta se **verifica** cuando una persona la juzga: su trabajo mantiene su activo en un progreso juzgado,
o no tiene trabajo y no es de modelo (etiqueta de persona o de importación). Cualquier otra etiqueta es
**sin revisar**. Ésta es la regla que utiliza el informe de anotación de sospechosos. Etiquetas de modelo en un
Los activos preetiquetados, sin anotaciones o omitidos no se revisan hasta que alguien los revise.

Un activo tiene un estado de revisión, la regla de la
[informe de anotación faltante](quality.md#missing-annotations):

- `labeled`: al menos una de sus etiquetas está verificada;
- `reviewed_empty`: no tiene etiqueta y un trabajo lo resolvió como `annotated` o `accepted`. cuando un
  el activo se encuentra en varios puestos de trabajo, cualquiera de ellos para resolverlo es suficiente; un activo omitido no es
  asentado;
- `unreviewed`: ninguno, incluido un activo cuyas únicas etiquetas no están revisadas.

`label_verification` coloca cada clase (o cada procedencia: `human`, `model`, `import`) en dos
cubos, con `facet` `verified` o `unreviewed`. `value` de un depósito cuenta etiquetas (objetos)
y su `assets` cuenta los distintos activos (imágenes) que los llevan. El `denominator` es
cada etiqueta contaba. Un lanzamiento no registra quién juzgó a sus sellos, por lo que esta métrica y
`review_queue` responde `unavailable` sobre un lanzamiento.

### Confianza reportada

`confidence_distribution` es un histograma de la confianza que informó un modelo en sus propias etiquetas.
(`provenance` `model`). Es la puntuación informada por el modelo, **no una probabilidad calibrada**. humano
y las etiquetas importadas nunca se cuentan. Una etiqueta de modelo sin puntuación se cuenta en
`coverage.missing`, no en un contenedor, por lo que `coverage` cuenta aquí las etiquetas de modelo, no los activos.

A diferencia de `image_dimensions`, el rango es fijo: los contenedores `bins` se dividen [0, 1] uniformemente, con
`edge[i] = i / bins`. Cada contenedor incluye su borde inferior y excluye su borde superior, excepto el
último contenedor, que incluye 1. Las claves de depósito son los índices de contenedor `0` a `bins - 1`, cada contenedor enumerado,
y `histogram.counts` tiene los mismos valores.

### Cola de revisión

`review_queue` clasifica las etiquetas que vale la pena ver, únicamente a partir de señales almacenadas. Cada entrada es un cubo: su
`key` es el ID de la anotación, `facet` es el motivo, `value` es la puntuación y su selección.
se resuelve en las apariciones de recursos y marcos de la etiqueta.

| Razón | ¿Qué etiquetas | Puntuación |
| --- | --- | --- |
| `duplicate` | Cada una de las dos etiquetas de la misma clase en un activo cuyos cuadros delimitadores se superponen en IoU 0,8 o más; otras geometrías no se comparan | 2 + pagaré |
| `low_confidence` | Una etiqueta de modelo no revisada que informa una confianza inferior a 0,5 | 2 - confianza |
| `unreviewed_model` | Cualquier otra etiqueta de modelo no revisada | 1 - confianza, o 1 sin puntuación |

El umbral `duplicate` y la medida de superposición son del informe de anotación sospechosa, pero la cola
pesa cada etiqueta almacenada, revisada o no. Se juzgan los hallazgos sospechosos del informe de calidad
Solo etiquetas, por lo que los dos pueden enumerar diferentes duplicados.

Los rangos no se superponen, por lo que un duplicado siempre ocupa el primer lugar. Una etiqueta puede aparecer una vez por
razón. Las entradas están ordenadas por puntuación, la más alta primero, luego por ID de anotación, luego por motivo,
y son paginados por `limit` y `next_cursor` como cualquier otro depósito. Cada página y cada selección.
resolve vuelve a leer el alcance y reclasifica toda la cola: la paginación limita la respuesta, no la
leer. Leer la cola no cambia nada: nunca acepta, edita o elimina una etiqueta. una cola de
Los candidatos que usted proporciona, clasificados por incertidumbre, diversidad y cobertura, es el
[cola de revisión ](quality.md#review-queues).

### Métricas que necesitan predicciones

`disagreement` (etiquetas que las predicciones de un modelo sugieren que faltan o son incorrectas),
`class_confusion` y `precision_recall` comparan etiquetas con predicciones. VisionSet no almacena
predicciones para un conjunto de datos o una publicación; provienen sólo de una evaluación explícita que nombra
un trabajo y les suministra. Estas métricas siempre responden a `unavailable` por ese motivo.
## Comparando dos lados

`POST /analytics/compare` (`AnalyticsService.compare`, `analytics compare`, `compare_analytics`)
mide una métrica sobre un lado `baseline` y `proposed` y dice en qué se diferencian. solo
lee. Un lado es exactamente uno de:

- `scope`: troncal o versión de un conjunto de datos, por ID (en CLI y MCP, un lado sin etiqueta de versión)
  y ninguna selección es el tronco del proyecto);
- un `selection`: cualquier token de selección, incluido uno de comparación acuñado. El lado es el de la ficha.
  propio alcance limitado a los activos a los que se resuelve el token, leído exactamente como
  `GET /analytics/selections/{token}/occurrences` lo lee.

Ambos lados comparten `metric`, `filters`, `group_by`, `bins`, `mode` y `embedding_model`. hay
no `limit` o `cursor`: el resultado de cada lado se lleva a cada segmento.

```json
{
  "baseline": {"scope": {"kind": "release", "id": "…"}},
  "proposed": {"selection": "eyJ…"},
  "metric": "class_counts"
}
```

La respuesta lleva:

- `baseline` y `proposed`: el resultado de cada lado, exactamente lo que responde una consulta sobre ese lado, con
  cada depósito y VSPACEHOLDER2END nulo. Sobre un lado de selección, `coverage.total` y cada conteo son
  los activos restringidos, y cada token que lleva se resuelve dentro de ese lado.
- `compatible` y `incompatibilities`: todos los motivos por los que los dos resultados no se pueden leer en el depósito
  depósito, cada uno de ellos un `field` con el valor `baseline` y `proposed` representado como texto. ellos son
  `metric` (para `review_queue`, cuyos valores clasifican las etiquetas para su revisión en lugar de contar nada,
  por lo que ningún delta entre dos colas significa algo), `status` (cualquier lado no es `available`), `schema_version` y `classes` (la versión está congelada
  esquema, o el activo del proyecto para un tronco), `folds` (pliegues divididos en un solo lado,
  reportado solo cuando la métrica, la agrupación o los filtros usan pliegues),
  `provenance.params_hash`, `provenance.version`, `provenance.thresholds`,
  `provenance.embedding_model`, `denominators` (sus nombres), `histogram.edges` y `coverage`
  (`measured/total`, cuando cualquiera de los lados midió menos que su alcance total). `compatible` es verdadero
exactamente cuando la lista está vacía. `field` es texto sin formato, no una enumeración: una compilación posterior puede agregar una.
- `deltas`: una fila por depósito `key` y `facet` en cada lado (la faceta es nula para una métrica
  sin uno, y un estado de revisión para `label_verification`), claves que son números enteros primero en
  orden numérico y el resto por texto, luego por faceta. Una fila tiene los valores `baseline` y `proposed`, nulos en un lado
  sin esa clave, y `delta`, línea de base menos propuesta. `delta` es nulo cuando un lado carece de la
  clave, y en cada fila cuando los lados no son compatibles. Una clave faltante no se lee como cero.
- `overlap`: `shared`, `only_baseline` y `only_proposed`, cada uno una selección con su recuento de activos
  y un token, por ID de activo sobre toda la membresía de cada lado (su alcance, limitado por su token),
  cualesquiera que sean los filtros. Resolverlos en la ruta de ocurrencia; `shared` y `only_baseline` son
  acuñado contra la línea de base, `only_proposed` contra el lado propuesto.

Nada está reconciliado. Los histogramas con diferentes bordes no se vuelven a agrupar, dos esquemas no se
mapeados entre sí, y un depósito faltante no se completa: se informa la diferencia y el
los deltas están retenidos.

En CLI y MCP, los lados deben pertenecer al proyecto nombrado por `--project` o `project`, incluso
cuando ambas son selecciones: un proyecto desconocido es `PROJECT_NOT_FOUND` y lados de otro proyecto
son `ANALYTICS_COMPARISON_REFUSED`. REST no requiere ningún proyecto; sus lados sólo necesitan compartir uno.

**Límites.** `ANALYTICS_MAX_DECODED_IMAGES` y `ANALYTICS_MAX_COMPARED_VECTORS` están vinculados cada uno
medición, no la llamada. Responder a un lado es una medida, y resolver el lado de una selección
token es uno más por cada token de selección que anida, excepto los tokens superpuestos, que miden
nada ellos mismos. Un token de selección anida como máximo 3 tokens (`ANALYTICS_MAX_SELECTION_DEPTH`),
sí mismo incluido, y el token del lado de comparación como máximo 2, por lo que los tokens que la comparación acuña
alrededor todavía se resuelve. Por lo tanto, una comparación mide como máximo 6 veces: con `mode=compute`,
`quality_issue_counts` y dos lados de selección, cada uno de los cuales anida un token de depósito de señales, hasta 6000
Se decodifican imágenes o se comparan 3.000 vectores bajo el límite del vector. Resolver un token en el
La ruta de ocurrencias mide como máximo 4 veces. Un lado sobre un límite es `unavailable`, que entonces es un
incompatibilidad. Cada lado lee todo su alcance como lo hace una consulta.

Las fichas que acuña una comparación anidan las fichas de sus lados, por lo que cada anidación aumenta una ficha en un tercio, y
una ficha superpuesta lleva ambos. Antes de medir algo, se rechaza una comparación como
`ANALYTICS_TOKEN_INVALID` cuando la ficha de un lado se anida demasiado profundamente, o cuando una ficha superpuesta, o el
La ficha de cubo más corta que un lado podría acuñar superaría los 8192 caracteres. Una ficha de cubo de más de
esa forma más corta, por su clave de cubo y los resúmenes que lleva, sólo se rechaza una vez que se
acuñado, después de medir.

| Rechazo | Cuando |
| --- | --- |
| 422 `ANALYTICS_COMPARISON_REFUSED` | Las dos partes pertenecen a proyectos diferentes, o no al proyecto que la CLI o MCP llaman |
| 409 `ANALYTICS_SELECTION_STALE` | La ficha de un bando está obsoleta, en cuanto a la ruta de sucesos. Un lado obsoleto falla en todo el llamado; no hay media respuesta |
| 422 `ANALYTICS_TOKEN_INVALID` | La ficha de un lado no es válida, en cuanto a la ruta de ocurrencias, o se anida demasiado profundamente, o una ficha que la comparación generaría es demasiado larga |
| 422 `ANALYTICS_SCOPE_UNSUPPORTED` | Un lado nombra un `view` |
| 422 `VALIDATION_ERROR` | Un lado nombra ambos o ninguno de un alcance y una selección, o una perilla está fuera de límites |
| 404 `DATASET_NOT_FOUND`, `RELEASE_NOT_FOUND` | El alcance de un lado no existe |

## Revisiones de evidencia y tokens de selección

La revisión de evidencia de una publicación es su propia identificación, porque una publicación nunca cambia. Un conjunto de datos es un
resumen de sus miembros, sus hashes de contenido, tamaños y modalidades registrados, sus etiquetas y sus
ocurrencias de cuadros, por lo que se mueve cada vez que lo hace el tronco, o se importa un clip o secuencia de escaneo que
muestra un miembro. Una consulta que comparó vectores almacenados agrega `+` y un resumen
de qué vectores eran actuales, por lo que almacenar o reemplazar uno mueve la revisión incluso de una versión;
una consulta que no lee ningún vector mantiene la revisión simple.
Cubre la procedencia de cada etiqueta, su confianza y si una persona la juzgó, y cada
estado de revisión del activo, por lo que una edición de confianza, una revisión retirada o un activo sin etiquetar marcado
revisado también lo mueve. Desde esta versión, los cubre por cada
métrica, por lo que un token de conjunto de datos o cursor creado por una versión anterior se rechaza como obsoleto: consulta nuevamente.

Un token de selección no tiene estado: codifica el alcance, la revisión de la evidencia, la métrica, el
agrupación, el depósito, los filtros y, para `class_distribution`, `split_breakdown`,
`image_dimensions`, `object_count_histogram`, `spatial_distribution`, las cinco revisiones
métricas y las dos distribuciones de puntuación, los contenedores, más un resumen
de los umbrales, parámetros y versión del algoritmo para `quality_issue_counts` y la puntuación
distribuciones y para una consulta que compara
vectores el modelo y un resumen de los cuales los vectores almacenados estaban actualizados, con un resumen sobre ellos, y
tiene como máximo 8192 caracteres. Un vector almacenado o reemplazado desde entonces crea un token que compara
vectores y un cursor de dicha consulta, `ANALYTICS_SELECTION_STALE`; un cursor debajo de otro modelo
es `ANALYTICS_TOKEN_INVALID`, marcado incluso cuando la respuesta es `unavailable`. Una ficha no es una
autorización, y no es secreto: cualquiera que lo tenga puede leer lo que codifica y el modelo
Se confía en los nombres para su resolución dentro del proyecto al que pertenece su alcance.
Resolverlo enumera ocurrencias, cada una con su `asset_id`, `occurrence_id`, `source_id` y `position`.
en esa fuente, ordenados por fuente, en orden de registro, luego posición. Un activo visto a las dos
Las posiciones de un clip, o en dos clips, aparecen una vez por aparición. Aparece un recurso fuera de cualquier clip
una vez, después de los demás y por ID de activo, siendo los últimos tres nulos. `total` cuenta las ocurrencias y
`assets` los activos que muestran.

Un token también puede ser [enviado a corrección](batches.md#correcting-an-analytics-selection): el
Lo que se hace con una selección que escribe y crea solo lotes de borradores.

| Rechazo | Cuando |
| --- | --- |
| 409 `ANALYTICS_SELECTION_STALE` | La revisión de evidencia del alcance no es la del token o del cursor, los umbrales de un token o la versión del algoritmo no son los actuales, los vectores almacenados que comparó cambiaron, se verificaron antes del límite del vector, o las imágenes que midió un contenedor de medición de imágenes, o sus valores, cambiaron. Ejecute la consulta nuevamente |
| 422 `ANALYTICS_TOKEN_INVALID` | El token o cursor está mal formado, es demasiado largo, está alterado, anida más de 3 tokens de otra consulta, o nombra una métrica, agrupa o divide su alcance y no puede responder, un depósito de medición de señales o imágenes sobre más imágenes de las que decodifica una consulta, un depósito de vectores sobre más vectores de los que compara una consulta, o un `diversity` o una selección de puntuación de incrustación que no nombra ningún modelo |
| 422 `ANALYTICS_SCOPE_UNSUPPORTED` | El tipo de alcance es `view`, que está reservado |
| 404 `DATASET_NOT_FOUND`, `RELEASE_NOT_FOUND` | El alcance no existe |

Una ficha acuñada por el lado de selección de una comparación también lleva la propia ficha de ese lado y se resuelve solo
dentro de él. Un token de superposición lleva el alcance, la revisión de evidencia y el token de cada lado, y es
`ANALYTICS_SELECTION_STALE` una vez que la evidencia de cualquiera de las partes se mueve.

Un token acuñado para un conjunto de datos nunca se resuelve frente a otro: cambiar el alcance al que nombra se rompe
su compendio o su revisión de evidencia.

## La vista del navegador

La vista **Análisis** de la sección Conjunto de datos (`screens/dataset/analytics/`) mide la versión abierta
junto a las apariciones detrás de cada número, sobre las rutas anteriores. Un interruptor al final de la pared.
la banda se mueve entre *Images* y *Analytics*; donde se sienta es
[navigation.md](ui/navigation.md#inside-a-project)'s. La banda de la vista lleva el filtro compartido.
(clase, forma y división en un lanzamiento publicado con uno), una línea debajo nombra los filtros aplicados
como chips removibles y dice, en una región cortésmente en vivo, qué se selecciona y cuántos activos posee,
con *Borrar selección* y *Restablecer*. Se elige una métrica a la vez y su agrupación donde
el catálogo enumera más de uno; una métrica que esta compilación no puede calcular permanece en la lista, deshabilitada con
su razón. Su respuesta es una lista de barras, un cuadro de lista donde las flechas caminan y Enter selecciona, con su
estatus como chip, su cobertura, con qué cuenta, el algoritmo y la revisión de evidencia.
La vista solicita 200 depósitos, el máximo que contiene una página. Cuando hay más, el título dice solo el
Primero se muestran, una línea debajo dice que una barra que no se muestra puede ser más larga, y *Mostrar más* dice lo siguiente
página. `spatial_distribution` nunca se muestra en parte: cada página se lee y luego se dibuja como la imagen cortada
en celdas de 20 por 20 (`SpatialGrid.tsx`), incluidas las vacías, sombreadas por sus etiquetas con una leyenda,
y caminó siguiendo las flechas en ambas direcciones.
Una respuesta con `histogram` se dibuja como una (`ScoreHistogram.tsx`): una columna por contenedor en
orden numérico, cada uno sosteniendo su borde inferior pero no el superior y el último sosteniendo ambos, el
bordes bin en el eje con una precisión que mantiene distintos los bordes vecinos, y una línea discontinua donde se muestra un valor `provenance.thresholds` en
el propio eje de esa puntuación cae (*borroso por debajo de 25*, *valor atípico por encima de 1,5*), con una leyenda que lo dice en
palabras; las columnas son el mismo cuadro de lista, y una línea debajo de ellas lee el valor y los activos del
columna enfocada, o de la seleccionada. `split_leakage` de `split_pair` es una mesa plegable a pliegue
(`SplitPairMatrix.tsx`), uno para bytes idénticos y otro para vectores casi duplicados cuando un modelo
los comparó, cada par contado una celda que selecciona su cubo y un par no listado un 0, sobre los pliegues el
la receta dividida del lanzamiento se mantiene; claves que
No nombre dos pliegues, quédese en una lista de pares. *Acerca de esta puntuación* (`ScoreAbout.tsx`) dobla la medida
definición, que son las propias palabras de la vista porque el cable no lleva nada, aparte de los umbrales,
versión del algoritmo y modelar los nombres de procedencia. La evidencia faltante y obsoleta se dice al lado de la
tanto en el gráfico como en la cobertura, y las medidas de curación dicen que una puntuación, una señal o un mensaje compartido
El grupo es para que lo revise una persona, nunca un veredicto: una imagen rara puede ser el caso que el conjunto de datos necesita.
El navegador pregunta `split_leakage` sin `embedding_model`, por lo que muestra la tabla hash exacta.
Sólo y dice que un cero no hay ninguna afirmación de que los pliegues no contengan imágenes similares. Una barra seleccionada llena la galería a su lado con las ocurrencias a las que se resuelve su token de selección, y
sin ninguna barra seleccionada, la galería contiene todo lo que cuenta la respuesta. Un mosaico nombra su ocurrencia.
fuente y marco, y las fuentes de un nombre están numeradas en orden de registro (*drive.webm (2), marco
12*). El responsable de la galería cuenta los bienes y, cuando difiere, con qué frecuencia fueron vistos: *58 bienes,
visto 146 veces*. Un suceso recogido en el
La galería marca las barras cuyos tokens contienen su activo, leídos del servidor, nunca derivados. Cada uno de esos
La búsqueda lee todo el alcance, por lo que la vista pregunta alrededor de 50 barras a la vez, aquellas con más activos.
primero, y *Marca 50 más* continúa; hasta que cada barra esté cargada y verificada, dice *en al menos 2
barras*, *no en las barras marcadas* o *no en las barras mostradas*, nunca un conteo simple. una respuesta
el servidor no puede decir por qué en una oración (*Las etiquetas por división no se pueden medir aquí*), un mensaje obsoleto
uno ofrece *Medir de nuevo*, y una selección que el conjunto de datos ha superado lo dice en palabras y medidas
otra vez. Analytics solo lee, pero para dos acciones. La acción *Eliminar del conjunto de datos* de la copia de trabajo actúa sobre el
activo elegido, a través del propio diálogo y servicio del muro. *Selección correcta*, en la cabecera de la galería,
envía todo lo que muestra la galería a [corrección](batches.md#correcting-an-analytics-selection), desde
la copia de trabajo o una autorización.

Su diálogo sugiere un nombre y muestra el plan del servidor para ello: cada lote a crear con su final
nombre, el lote que corrige y sus activos, y lo que deja de lado la razón. Al escribir se pregunta una vez el nombre
está quieto; hasta que llegue su plan, el anterior estará atenuado y no se puede confirmar. El diálogo se mantiene
la selección para la que fue abierto. Luego enumera lo que se creó y se omitió, con un enlace a
cada lote. La acción queda inhabilitada, con su motivo, mientras se mide una respuesta, cuando el
la respuesta no tiene selección y en el mapa de incrustación, cuyo informe no tiene token de selección.

### Comparando en el navegador

*Comparar*, en la banda de la vista, pregunta [`POST /analytics/compare`](#comparing-two-sides) en lugar de
abra la consulta propia de la versión (`ComparePane.tsx`). Con una barra seleccionada, compara los activos de esa barra con
la versión completa en la que se encuentran; de lo contrario, compara la versión abierta con la versión anterior, o
con cualquier otra versión cuando no la haya. Sin ninguno, la herramienta lo dice y no hace nada.

- **Lados.** *Línea de base* y *Propuesta* cada uno elige la copia de trabajo, una versión o una barra guardada del
  versión abierta; No se puede elegir el mismo bando dos veces. Una barra se mantiene comparándola, por lo que dos barras
  comparar una vez que cada uno ha sido. Al abrir otra versión finaliza la comparación y se eliminan las barras mantenidas.
  La medida, su agrupación y los filtros aplican para ambos lados.
- **La respuesta.** El estado, la cobertura, los denominadores y el algoritmo de cada lado están uno al lado del otro, luego el
  activos en ambos lados o en uno, luego una tabla con una fila por delta. La vista no calcula nada de eso. un
  un valor que un bando no tiene y un cambio que el servidor retiene, son un guión y nunca un cero.
- **Lados que no se comparan.** La vista dice que no se dan cambios y enumera todas las incompatibilidades.
  con los valores de ambas partes; un `field` para el que no tiene palabras está escrito. Los valores todavía se muestran.
- **Detrás de un valor.** Un valor o un recuento de superposición selecciona los activos de su token en la galería. mientras
  Al comparar, no se puede eliminar nada del conjunto de datos, enviarlo a corrección o guardarlo como una vista, y el
  No se ofrece incrustar mapa.
- **Una selección que el conjunto de datos pasó.** El token de la barra conservada está obsoleto para siempre, por lo que la vista ofrece
  elija otro lado o suelte las barras guardadas y compare versiones completas.

### El mapa de incrustación

*Incrustar mapa* en la lista *Medidas* es una vista, no una métrica: no se solicita ninguna consulta de análisis mientras
está abierto. Dibuja `GET /datasets/{id}/projection` con los valores predeterminados del servidor.
([proyección de incrustación](quality.md#embedding-projection)), una marca por vector almacenado, cada una en pie
para una imagen completa o para una etiqueta confirmada (`EmbeddingMap.tsx`, `EmbeddingScatter.tsx`).

- **Una selección.** Los puntos seleccionados llenan la misma galería, cada vez que ocurre una vez, desde el
  `asset_id` y `occurrence_id` les da el informe; sin ninguno seleccionado, contiene todo en el
  mapa. El vector de una imagen completa no nombra ninguna ocurrencia, por lo que se cuentan como activos. Un activo que el mapa tiene en
  varias ocurrencias tiene la fuente y el marco de cada una en sus mosaicos. Un azulejo recogido
  la galería marca cada punto de su activo. *Borrar selección* y *Restablecer* funcionan como para una barra.
- **Puntero y teclado.** Un clic selecciona un punto y un arrastre selecciona un cuadro. Mayús+clic agrega o
  elimina un punto y Mayús+arrastrar agrega un cuadro.
  Al presionar nuevamente donde los puntos se superponen, se pasa al siguiente. El avión es una tabulación: las flechas van
  al punto más cercano de esa manera, Inicio y Fin hasta los extremos, Re Pág y Av Pág a través de cada punto
  de izquierda a derecha, Intro o Espacio selecciona y Escape borra.
- **Los filtros solo atenúan y lo dicen.** El filtro de clase atenúa las etiquetas de otras clases y las cuenta.
  ese partido, manteniendo la selección. No se aplica a imágenes completas, ni a la forma ni a la división.
  los filtros no se aplican al mapa; la vista lo dice cuando se configura una.
- **Lo que vale la imagen.** La vista siempre dice que una distancia en ella no es una similitud.
  puntuación. Indica qué tan bien se mantienen los vecindarios, qué parte de la varianza de los vectores se muestra, una
  plano que no convergió, una muestra sembrada (*500 de 1240*), clases que no estaban seguras de un lugar en ella,
  y los vectores que están desactualizados, faltantes o no comparables.
- **Cuando el conjunto de datos se mueve.** Una marca que muestra otro `digest`, `parameters` o `runtime` dice
  que el conjunto de datos cambió y el mapa se dibujó nuevamente y borra la selección. Mientras se ejecuta un cheque,
  o después de que uno falló, el mapa dice que puede estar desactualizado; *Comprueba de nuevo* pide uno.
- **Cuando no hay ninguno.** No hay vectores almacenados, muy pocos y los vectores que no difieren son tres
  explicaciones sobre cómo se crean los vectores: el navegador no incrusta. Un lanzamiento no tiene mapa, porque
  la proyección cubre el conjunto de datos tal como está.

## Compatibilidad

`schema_version` es 1. En 0.x, una versión menor puede agregar campos, métricas, agrupaciones y alcance.
tipos, y los existentes mantienen su significado. La métrica, agrupación, tipo de alcance y estado.
Los vocabularios son enumeraciones cerradas en `openapi.json`, por lo que un cliente generado a partir de un contrato anterior
rechaza un valor que no conoce: regenerarlo o tratar esos valores como abiertos al leer un
respuesta.
