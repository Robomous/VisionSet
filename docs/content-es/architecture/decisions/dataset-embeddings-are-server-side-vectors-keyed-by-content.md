# *Dataset *embeddings Es servidor-vectores de lado *keyed por contenido

Estado: **aceptado** ([#1769*](https://github.com/Robomous/VisionSet/issues/1769), enmendado por
[#1747*](https://github.com/Robomous/VisionSet/issues/1747)). El *kernel la mitad está vigente: el
ámbito, el puerto, la mesa y el servicio, el *SigLIP 2 #motor, el
*`visionset embed` órdenes, tres rutas de RESTO y tres *MCP herramientas. El cable sirve descriptors
sólo, y computa dentro de la petición: uno pide nombres o resuelve como máximo
*`MAX_EMBEDDING_SUBJECTS` temas, un proceso-ancho *embedder del punto de asistencia comisariado sirve
RESTO y *MCP, y una cerradura deja uno uso corrido él a la vez, peticiones tan concurrentes *queue más que
cada cargando los pesos. Los grupos de una petición están almacenados como cada cual completa, así que una manera
de parte del fallo puede dejar los grupos más tempranos almacenaron. Nunca descarga pesos.

El servidor puede persistir un vector de flotador para una ventaja de imagen, o para una región de él, y mantener él
junto a la ventaja. Un vector es un valor derivado , nunca una #sello:  está almacenado, nunca editado, y
nada aquello escribe uno puede cambiar una anotación, una ventaja o un vector almacenado.

## La frontera con el tensor de navegador

[La imagen *embedding estancias en el *worker](the-image-embedding-stays-in-the-worker.md) prohíbe SAM de* el
*navegador *encoder tensor de cruzar la frontera de trabajador o *outliving el trabajador  acotado *cache de preparó imágenes.
Aquella regla es sobre un interactivo, por-el clic intermedio aquello es 4 *MiB, válido para una imagen en un
tabulador, y *worthless una vez la imagen próxima está preparada.  Dice nada sobre el servidor. Un *dataset
*embedding es un objeto diferente: el descriptor de un modelo de una ventaja o región, computado en lote,
*reused a través de sesiones, y mantenidos así que la misma entrada nunca es *embedded dos veces. Tampoco la regla relaja
el otro: el tensor del trabajador es todavía nunca regresado a una visita, y un *dataset el vector es todavía
nunca enviado a un trabajador de navegador o derivado de uno.

## La regla

- **El tono es la identidad .** Un vector está dirigido por un *SHA-256 encima ámbito-bytes canónicos
  separados de la clase @subject, el contenido de la ventaja *hash, para una región la anotación *id, la
  ocurrencia y un *hash de la geometría, y el modelo  *id, revisión y *preprocessing *hash. Una
  ventaja cambiada, revisión de modelo, *preprocessing o geometría de región es un tono diferente , tan sólo el
  afectó los temas son *recomputed.
- **Los alfileres de revisión.** Una revisión de modelo es una 40 -dígito *lowercase *hex cometer o un 64-dígito
  *lowercase *hex *SHA-256, la regla propia del repositorio para nombrar pesos; *`main`, *`latest` o una etiqueta está
  rechazada con *`EmbeddingInvalid`, porque  nombraría pesos diferentes bajo el mismo tono.
- **Una región es *keyed en su anotación y su ocurrencia.** Una anotación una pista observa es
  *keyed en la ocurrencia de aquella observación, derivado cuándo la petición nombra ninguno; nombrando cualquier otra
  ocurrencia es *`AnnotationNotAtOccurrence`, y una anotación en ninguna pista toma ninguno. Un más tardío
  por-característica de ocurrencia puede construir en el tono sin cambiarlo.
- **Los píxeles únicos son *embedded.** Un tema tiene que ser en una ventaja de imagen, y una región no tiene que ser una 3D
  geometría (un *cuboid o un 3D *polyline), el cual no tiene ninguna región de píxeles sin una calibración.
- **Un vector es acotado y comprobó dos veces.** Como máximo 16,384 valores, como máximo 10,000 temas en una
  petición, y una dimensión por modelo dentro de una petición. Las variedades del proveedor están copiadas y
  validó otra vez antes de que cualquier cosa está escrita, así que un vector cambiado después de que  estuvo construido no puede almacenar un
  valornofinito. Una excepción de proveedor que no es un *`VisionSetError` propaga, con nada
  escrito.
- ***Stale No es eliminado.** Un vector cuyo clave ya no empareja cualquier cosa se queda, listado con el
  resto, y va sólo cuándo su ventaja hace. no hay ninguna actualización y ningún eliminar en el repositorio.
- **El vector es un *blob; la fila es el descriptor .** Los bytes son el *self-describiendo
  poco-*endian *`float32` codificando en
  [*`embedding.py`](../../../../src/visionset/kernel/domain/embedding.py), almacenados en el
  contenido-dirigido *blob tienda, vectores tan iguales comparten uno *blob, y leído atrás con un *hash control.
  La mesa es *`asset_embedding`, añadido por migración 39
  ([*persistence](../../persistence.md)).
- **Un proveedor nunca escribe.** El *`EmbeddingProvider` el puerto toma una petición que nombres cada ventaja
Una vez con las regiones quisieron de él, y cede un vector por entrada pedida en orden de petición.
   Es su puerto propio , no una variante de *`predict`: qué vuelve es un vector, no una #sello.
- **El *kernel tiene no *numpy.** Los valores están aguantados en un *stdlib *`array` de *`float32`.
- **La fila es *`(key, asset_id)`.** Dentro uno proyecta el contenido de una ventaja *hash es único, así que dos
  ventajas comparten un claves sólo a través de proyectos, y cada cual mantiene su descriptor propio.

## Región *embeddings de confirmó #sello (#1747)

- **La regla de extracción está declarada y *keyed.** Un *`RegionExtraction` dice cómo una región acaece
  entrada de modelo : *`context_margin` (una acción del ancho y la cota de la región añadidos en cada lado,
  *default 0.1), *`min_side` (píxeles, *default 32), *`square` (*default ciertos) y *`mask_outside`
  (*default falsos). Su canónico *hash está plegado al *preprocessing identidad del tono de una región,
  así que una regla cambiada es un tono nuevo  y nada almacenó está reescrito. Tonos de ventaja son no afectados.
- **La cosecha está computada una vez, en el *kernel.** *`region_crop` Es puro y determinista. El
  alcance de la geometría crece por el margen, entonces a *`min_side`, entonces a una plaza, cada vez
  alrededor de su centro; aquello giró es redondeó *outwards a píxeles enteros, y la ventana es entonces *slid
  *inward para sentar dentro de la ventaja (encogido sólo cuándo la ventaja es más pequeña), los cuales pueden mover el
  redondeó bordes. *`RegionTarget.crop` Manos el proveedor que ventana y, cuándo *`mask_outside` está
  puesto, el interior de píxeles de la geometría él tan columna-carreras importantes (primero corridos de fondo). *Keypoints Y
  *polylines encerrar ninguna área y llevar ninguna máscara, y su *unlabeled vértices (visibilidad 0) no es
  separar del alcance. Una etiqueta, una máscara vacía, una máscara de otra medida que su ventaja, una ruta sin
  *labeled vértice y una ventaja sin medida grabada está rechazada con *`EmbeddingInvalid`. *Resizing
  Y normalizando estancia la #motor es y está declarado por el modelo  *`preprocessing_hash`.
- **Único confirmó las #sello son *embedded.** Una región es *embedded sólo cuándo una persona confirmó la
  ventaja  está dibujado encima y nadie ha escrito a él desde entonces. Una confirmación es un trabajo  aguantando la
  ventaja en un *`CONFIRMED_PROGRESS` estado (*`annotated`, *`review_pending`, *`accepted`) que una persona
  lo movió a (el movimiento está estampado) o que la conclusión de su lote resolvió. La ventaja está excluida
  cuándo cualquier trabajo lo aguanta *`pre_labeled`, o cuándo otro trabajo está estampado movimiento  es al menos tan nuevo como
  cada confirmación (un *unstamped cuentas de confirmación como más viejos), el mismo ordenando
  *`confirmed_elsewhere` aplica con su *`_written_after`. *`skipped`, *`unannotated` y un estatal
  sembrado en aprobación y nunca movido no es confirmaciones. La regla es sobre la ventaja, no cada
  #sello  *provenance: la #sello de un modelo en una ventaja una persona confirmada y nadie escribió a desde entonces es
  elegible.  Hereda el *unsettled vacíos del *dataset-*lifecycle-destreza de seguridad: anotaciones
Lleva no *timestamps, así que una #sello añadida o editado en un lote sin emotivo el progreso de la ventaja
  es invisible, y un sembrado *`annotated` el estado en un lote completado cuenta tan confirmado, como
   hace en *`confirmed_elsewhere`. Cualquiera otra región es informó *`excluded` con razonar
  *`not_confirmed`, nunca logra el proveedor y almacena nada, así que un *bulk la petición puede mezclar ambos.
  Un temadeventaja entera No lee ninguna #sello y no es someter a él. *`EmbeddingService.embed_confirmed`
  *embeds Cada región elegible de nombró ventajas o de un lote, en turnos de como máximo 10,000; una
  región sin los píxeles a cosecha es informó *`excluded` con razonar *`no_pixels` y no para
  el resto.
- **La invalidación es observable.** *`listing` Marcas cada vector almacenado de una ventaja *`current` o
  *stale contra un modelo y una regla de extracción: actual significa su tono es uno  la ventaja o uno de
  sus anotaciones cogería ahora. Una caja movida, una imagen cambiada, otro modelo o regla y una anotación
  eliminada todo deja el vector viejo *stale;  se queda almacenado.
- **La tolerancia está declarada.** Las entradas idénticas reproducen un vector dentro de *`EMBEDDING_TOLERANCE`
  (1*e-5), aplicado como un absoluto y un pariente ató inmediatamente, *`|a - b| <= tol + tol * |b|`, tan
  los vectores no son asumidos para ser normalizados. El plazo absoluto es el repetir-la paridad ató el uso de guiones del
  repositorio. *`embeddings_within_tolerance` Compara dos vectores. El servicio
  se queda exacto: un tono almacenado es *reused, nunca *recomputed y comparó.

## El *SigLIP 2 #motor

*`SiglipEmbedder` (*`visionset.inference`) Implementa el puerto para el comisarió, punto de asistencia
admitido, *`google/siglip2-base-patch16-224` en su clavado comete. Cualquiera otro *id o revisión, o una
entrada cuya admisión no es *`admitted`, está rechazado antes de una lima está leída.  Carga a través del mismo
 local-*cache-ruta única como clasificación, pesos tan desaparecidos son el habituales no-puestos-arriba la negativa
y nada es nunca descargó.

- **El vector es el crudo *pooled característica de imagen**, *`get_image_features(...).pooler_output` en
  *float32, no *L2-normalizó: el valor almacenado es el modelo   salida propia, *cosine la semejanza no
  depende en su #periodo, y un consumidor que quiere vectores de unidad divide por la norma. Las carreras de modelo
  en *`eval` modo bajo *`torch.inference_mode`, nunca por la mitad precisión, en el aparato pidió.
- **Lo que el modelo ve.** La imagen está descodificada, girado íntegro por su *EXIF orientación y
  convertido a *RGB. Un 16-mordió *greyscale *PNG es primero *scaled a 8 bits sobre su gama llena,
  *`round(v / 257)`, así que 65535 es blanco y una oscuridad de estancias de imagen oscura; nada es *clipped, y
   hay no por-tramo de contraste de la imagen, así que el vector depende en los píxeles sólo. Un 16-mordió *RGB o
  *RGBA *PNG está convertido por Almohada él, el cual cae el byte bajo. Bytes que descodifica a modo
  de Almohada *`I` o *`F` no ha definido blanco y está rechazado con *`UNSUPPORTED_MEDIA`, y la
  petición almacena nada; ninguna ventaja almacenada descodifica que manera, así que esto es un *safeguard. Una región es exactamente *`RegionTarget.crop`, cortado de aquel mismo 8-mordió imagen: dónde la
  cosecha lleva la máscara corre los píxeles fuera de la región acaecida *mid gris (128), y una ventana que
  no es cuadrado está acolchado a una plaza con el mismo gris, centró. El
  procesador de imagen del punto de asistencia entonces *resizes a 224 *px y normaliza. Una ventaja entera logra el procesador como  es.
  Una ventana fuera de la imagen, una máscara de otra medida que su ventana y bytes que no descodifica
   es negativas, no accidentes.
- **El *preprocessing *hash** es el *SHA-256 del canónico *JSON de las reglas encima (con un
  *`scheme` versión) y del *SHA-256 el comisariado manifestar alfileres para el punto de asistencia
  *`preprocessor_config.json`. No necesita ningún peso, tan *`embed list` obras en una máquina sin
  ellos, y una regla cambiada o configuración de procesador es un tono nuevo. *Scaling 16-mordió *greyscale
  en vez de *clipping  es esquema  *`visionset.siglip-embedder.v2`; un vector almacenado bajo *v1 es
  bajo otro tono, así que una petición bajo *v2 nunca reutilizaciones él y computa el vector otra vez.
- **El aparato no es separar del tono (#1845).** *`EMBEDDING_TOLERANCE` Es el repetir atado:
  la misma petición en el mismo aparato da los mismos bytes. Otro aparato, o el mismo
  tema en otro lote encima uno *GPU, da un vector dentro de una cruz más suelta-el aparato ató,
*cosine Distancia como máximo 1*e-4 y *`|a - b| / |b|` como máximo 1*e-2, aquel
  *`scripts/verify_real_embedding.py` medidas en el punto de asistencia real y fotografías reales.
  El drift es *PyTorch  *default *TF32 para *cuDNN *convolutions, el cual el *embedder no cambia
  :  logra el parche *embedding para algún *GPUs y formas de lote y no otros, así que un
  aparato en el tono no lo separaría, y  es tres órdenes  de magnitud bajo la
  distancia entre dos temas diferentes. Vectores de otra versión de biblioteca no es
  comparada.

## Drift de aparato, medido (#1845)

Encima 2026-12-12, *`scripts/verify_real_embedding.py` *embedded doce marcos de un 854 *x 480 vídeo
como 36 temas (cada totalidad de marco, una región de caja bajo el *default regla, una región de polígono bajo
una regla de enmascaramiento) en el *CPU, un *RTX 4070 (*`cuda:0`) y un *RTX 5070 *Ti (*`cuda:1`): linterna
2.15.0+*cu132, *CUDA 13.2, *cuDNN 9.26, transformadores 5.26.0, Pitón 3.13, *float32, *matmul
precisión *`highest` (ningún *matmul *TF32), *cuDNN *TF32 encima (*PyTorch  *default), *`cudnn.benchmark`
fuera. Cada cifra es el más grande sobre los 36 vectores de 768 valores; **tol utilizado* es la acción
más grande de *`EMBEDDING_TOLERANCE` unos usos de componente bajo su regla, y norma-relativo es
*`|a - b| / |b|` sobre el vector entero.

| Max | comparado *abs | Max norma-Max | relativo *cosine distancia | *Tol utilizado |
| --- | --- | --- | --- | --- |
| un repetir encima cualquiera aparato | 0 | 0 | 2.2*e-16 (redondeando) | 0 |
| una imagen sólo *vs en el lote, *CPU | 5.3*e-6 | 7.7*e-7 | 2.3*e-13 | 0.18 |
| una imagen sólo *vs en el lote, *`cuda:0` | 4.0*e-3 | 2.8*e-3 | 3.8*e-6 | 348 |
| una imagen sólo *vs en el lote, *`cuda:1` | 1.2*e-5 | 5.8*e-6 | 1.6*e-11 | 0.72 |
| *CPU *vs *`cuda:0` | 1.8*e-5 | 7.0*e-6 | 2.3*e-11 | 0.84 |
| *CPU *vs *`cuda:1` | 4.0*e-3 | 2.8*e-3 | 3.8*e-6 | 349 |
| *`cuda:0` *vs *`cuda:1` | 4.0*e-3 | 2.8*e-3 | 3.8*e-6 | 350 |

Los dos temas diferentes más cercanos eran 8.3*e-3 aparte en *cosine distancia, y el vecino más cercano de
cada vector por otro lado de cada comparación se era. Con
*`--cudnn-tf32 off` cada estancias de fila abajo 1.9*e-5 absolutos y 1*e-10 en *cosine distancia, como máximo
1.53 tiempo la tolerancia, el cual nombra *TF32 *convolution como la causa. El *embedder mantiene *PyTorch  *default y no gira *cuDNN *TF32 fuera: aquello cambiaría los
vectores nuevos *GPU producto de carreras bajo tonos sin cambios, así que  necesitaría un *preprocessing golpe de esquema
y *stale cada vector almacenado, y la bandera es global al proceso, así que también cambiaría
cada otro modelo que corre en él. El optar-en probar
*`tests/inference/test_siglip_embedder_real.py` carreras el mismo control encima cuatro marcos cuándo
*`VISIONSET_REAL_WEIGHTS_CACHE` y *`VISIONSET_EMBEDDING_FRAMES` está puesto.

## Aceptó límites

El cero negativo está escrito tan cero y una carrera equivalente-la #periodo que codifica de una máscara es una geometría
diferente  *hash, así que un vector es *recomputed para cualquier; ambos son baratos y tampoco es mal.

Sólo un 16-mordió *greyscale *PNG logra el *embedder con sus 16 bits: *ingest mantiene *PNG y *JPEG como
 son y convierte cada otro formato a *JPEG, el cual clips un 16-mordió *TIFF, *PGM o *JPEG 2000 en
*ingest. Cambiando que la conversión es fuera de alcance aquí. Clasificación, los otros proveedores y
galería *thumbnails clip quieto 16-mordió *greyscale, tan *embedding y la clasificación puede ver
píxeles diferentes del mismo 16-mordió *PNG.

## Qué  gobierna fuera

Un vector escrito a los atributos de una anotación o cualquier mesa de #sello; un vector *cached para un
navegador; un servicio que elimina o vectores de traslados cuándo una ventaja o cambios de #sello; un clave aquello
omite la revisión de modelo o el *preprocessing *hash, el cual serviría un vector el modelo actual
no produciría.

## Las tierras de valor de la capacidad con el cable

*`ModelCapability` Es un cerró *enum que el *OpenAPI documento y el cliente generado tanto llevar.
Añadiendo un *embedding la capacidad a él cambia aquellos generaron artefactos, así que no es añadido aquí.
Ninguna ruta lo necesitó: el cable no toma ningún modelo, desde único el punto de asistencia comisariado es *embedded, así que
el valor es todavía no añadido.
