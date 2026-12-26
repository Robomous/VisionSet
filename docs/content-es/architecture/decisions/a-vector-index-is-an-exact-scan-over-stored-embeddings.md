# Un índice de vector es un exacto *cosine el escáner encima almacenó *embeddings

Estado: **aceptado** ([#1770*](https://github.com/Robomous/VisionSet/issues/1770), parte de
[#1723*](https://github.com/Robomous/VisionSet/issues/1723)). El *kernel la mitad está vigente: el
ámbito (*`vector_index.py`), el *`VectorIndex` puerto, el en-adaptador de memoria y
*`VectorIndexService`. Su una operación servida es
[semejanza *search](../../quality.md#similarity-search)
([#1771*](https://github.com/Robomous/VisionSet/issues/1771)): *`VectorIndexService.search` encima
RESTO, el CLI y *MCP, el cual construye un índice para cada llamada y filas por esta regla.

Encontrando el almacenó los vectores más cercanos a un vector está contestado por puntuar cada uno de ellos. Ningún
aproximado más cercano-vecino (ANN) el índice está embarcado, y ninguno es una dependencia .

## La regla

- **El índice está derivado.**  Está construido de los descriptors y *blobs
  [*dataset *embeddings](dataset-embeddings-are-server-side-vectors-keyed-by-content.md) almacenados, y
   almacena nada: ninguna mesa, ninguna migración, ninguna lima. Edificio, reconstruyendo o *querying uno escribe,
  cambios y elimina nada.
- ** Aguanta vectores actuales sólo.** Un índice aguanta los vectores de un modelo y uno clase @subject
  (ventajas enteras, o regiones debajo una regla de extracción) de quién tono es el  su ventaja o
  la anotación cogerían ahora. Un *stale el vector se queda almacenado y nunca es *indexed; los vectores de
  una ventaja eliminada fueron con él. Una moneda de jueces de la consulta otra vez, así que una entrada que fue *stale después de la complexión
  nunca es regresada, y está contado en *`stale`.
- **El marcador es exacto y reproducible.** El *cosine del almacenado *`float32` valores, en precisión
  doble: el producto de punto y cada cual la norma cuadrada es *`math.fsum` sobre productos que es exacto en
  un doble, así que cada cual es la suma exacta  correctamente redondeado y no *summation orden u orden de entrada pueden
  cambiar un marcador.  Es *clamped a *`[-1, 1]`. Los valores están mantenidos tan almacenados, en un *`array` de
  *`float32`, cuatro bytes un valor, más que tan normalizado pliega.
- **Los lazos están rotos por @subject.** El marcador que desciende, entonces ventaja *id, anotación *id y ocurrencia *id
  ascendente (un ausente *id primero), entonces el tono. Orden de llegada nunca decide.
- **La identidad es *versioned.** La identidad de un índice es el *SHA-256 de su *spec (modelo *id,
  revisión, *preprocessing *hash, clase @subject, regla de extracción, métrico *`cosine`,
  *`VECTOR_INDEX_VERSION` 1, parámetros y semilla) y de cada entrada  aguanta, como su tono, ventaja *id, anotación *id, ocurrencia *id y *blob *hash.
  La ventaja es en él porque un tono de ventaja depende encima contenido y modelo sólo: una ventaja eliminada
  y sus bytes *ingested otra vez es el mismo tono bajo una ventaja nueva *id, y otro índice. La
  búsqueda exacta No lee ningún parámetro y dibuja nada de la semilla (ambos son vacíos y 0);  son en
  la identidad así que un índice construyó cualquiera otra manera nunca puede compartir uno.
- **Un reconstruir es un *diff.** *`rebuild` Gotas cada entrada #ninguno partidos de vector actuales en claves, ventaja,
  anotación, ocurrencia y *blob, lee sólo el *blobs de los vectores actuales no aguanta
  tan, y su resultado tiene la identidad y las respuestas de una complexión fresca. Una consulta juzga una corriente
  de entrada por el mismo cinco.
- **Las negativas son *`EMBEDDING_INVALID`.** Vectores de dos modelos o dos dimensiones en un índice, un clave
  dado dos veces, un todo-cero vector, una consulta de otro modelo o dimensión, una consulta de cero y *`k`
  abajo uno. Un índice vacío no es un error: no contesta ningún golpe.
- **Filtrando es la visita es.** Una consulta toma un conjunto opcional de ventajas de miembro (un *dataset es, una
  clase es, una ruptura es), así que una superficie más tardía angosta sin un segundo índice.

## El vector de cero

El *analytics *`diversity` y *`split_leakage` *metrics cuenta un todo-cero vector como *desaparecido* e
ir en. Un índice lo rechaza en cambio: un *cosine con un vector de cero es *undefined, y un índice que
silenciosamente aguantado menos vectores que es la corriente contestaría como si uno no fue almacenado. Los dos
lectores sirven cuestiones diferentes, una cuenta sobre un alcance y un *ranking, y la diferencia es
deliberada.

## Por qué no un índice aproximado

Una ANN índice (*HNSW, *IVF, *LSH) los comercios retiran para tiempo de consulta, y necesita una biblioteca, parámetros, una
semilla y normalmente una lima que tiene que ser mantenido en paso con la tienda. Ninguno es un *VisionSet dependencia,
y ninguno era *importable en el entorno de desarrollo, así que ninguno estuvo medido: la evaluación es
los números exactos  abajo y este razonamiento, no un retirar comparación. En las medidas midieron unas
respuestas de escáner exactas en segundos en peores, su respuesta es el oráculo  cualquier ANN sería juzgada en contra,
y  tiene ningún retirar para perder. Adoptando una ANN es una decisión más tardía , para ser hecho contra estos
números y con recall@k medidos contra este escáner exacto.

## Medido

*`scripts/bench_vector_index.py` Encima una máquina (grabado con el anfitrión en
[*performance](../../performance.md#vector-index)), 768 dimensiones, *`k` 10, 20 consultas. El
en-filas de memoria cronometran *`InMemoryVectorIndex` él; *la carga* lee cada vector a través del comprobado
*blob leído de uno lima local, no uno *blob lima por vector, y lee no *workspace:

| Los vectores | Cargan *s | Complexión *s | Consulta *p50 *ms | Consulta *p95 *ms | RSS de Cumbre *MiB |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 0.053 | 0.002 | 21.5 | 22.1 | 104.9 |
| 10,000 | 0.538 | 0.023 | 220.2 | 253.2 | 138.9 |
| 100,000 | 5.303 | 0.265 | 2,379.1 | 2,438.1 | 516.2 |

A través de *`VectorIndexService` sobre un real *workspace de aquellas muchas ventajas (el descriptor lee, uno *blob
lima por vector, y en cada consulta el leído de los tonos actuales del proyecto):

| Complexión | de Servicio de los vectores *s | consulta de Servicio *p50 *ms | consulta de Servicio *p95 *ms | RSS de Cumbre *MiB |
| ---: | ---: | ---: | ---: | ---: |
| 1,000 | 0.096 | 51.3 | 52.0 | 112.4 |
| 10,000 | 0.968 | 557.4 | 588.9 | 211.0 |

Carga y tiempo de consulta crecen *linearly, aproximadamente 24 microsegundos por vector por en-consulta de memoria. La complexión
creció sobre *elevenfold para cada *tenfold paso, desde entonces  ordena las entradas y *hashes una línea por
entrada. RSS de cumbre está dominado por el intérprete e importaciones (aproximadamente 100 *MiB) hasta 10,000 vectores
y crece por aproximadamente 4 *KiB por vector de 768 valores por encima de aquel. Una consulta de servicio tomó aproximadamente 2.4
a 2.5 tiempo un en-memoria uno en ambas medidas midió, la diferencia siendo la moneda  leyó. Nada está
escrito a disco. Un índice de región añade una anotación leída por la ventaja que aguanta un vector del modelo
y una observación leída por 2D anotación, a su complexión y a cada consulta; aquello no fue medido.

## Limitaciones

- **Lo Balanza *linearly.** Cada consulta puntúa cada entrada, y cada complexión lee cada *blob. En
  100,000 vectores de 768 valores un en-consulta de memoria tomó aproximadamente 2.4 *s en la máquina midió, y
  una consulta de servicio añade la moneda leída arriba, así que una superficie interactiva sobre un proyecto grande
  necesita un alcance más estrecho o una ANN más tardía decisión.
- **Cargando domina un en-complexión de memoria, no una consulta.** Medido en memoria, unos costes de complexión llenos
  aproximadamente tanto como dos o tres consultas. Aquella proporción es para el en-índice de memoria sólo: una complexión
  de servicio también lee descriptors y un *blob lima por vector, y una consulta de servicio también lee los tonos actuales del
  proyecto. Un incremental reconstruye lee sólo el nuevo *blobs.
- ** Vive en memoria.** Aproximadamente cuatro bytes un plus de valor por-la entrada elevada; nada persiste, así que unas
  complexiones de proceso nuevas otra vez.
- **Leyendo la tienda.** Una complexión, un reconstruir y cada consulta de servicio leída las ventajas del proyecto y
  un lote de descriptor por 500 ventajas; para un índice de región, una anotación leída por la ventaja que aguanta un
  vector del modelo y una observación leída por 2D anotación de él. Una complexión lee uno comprobó
  *blob por vector, un reconstruir sólo el nuevo unos.

## Qué  gobierna fuera

Un índice escrito al *workspace o mantenido como *cache junto a él; una ANN biblioteca añadió al *kernel;
un marcador que depende en los vectores de orden estuvieron almacenados o *summed; un *stale vector, o un vector de
otro modelo, regresado por una consulta; un índice que gotas un vector de cero silenciosamente.
