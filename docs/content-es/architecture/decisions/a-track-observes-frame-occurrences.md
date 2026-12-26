# Una pista observa ocurrencias de marco

Estado: **aceptado** (#364). La dirección estuvo aprobada encima 2026-11-26: mantiene contenido-medios de comunicación
dirigidos, modelo ocurrencias de marco ordenado por separado, y dar secuencia persistente-*scoped pistas
observaciones explícitas. Esta página resuelve los detalles que la aprobación dejó abierta. Trozo 1, el
modelo de ocurrencia, migración y *importer escribe, trozo 2, la pista y observación *kernel
encima RESTO, el CLI y *MCP, trozo 3, leyendo pistas y observando y *unobserving en el navegador,
y trozo 4, las pistas en la emisión manifiestan en versión 7, está implementado - ver
[*annotations](../../annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks),
[la anotación *workspace](../../ui/annotator.md#the-side-panel)
y [*releases](../../releases.md#the-manifests-own-format-version). Así que es
[#1170*](https://github.com/Robomous/VisionSet/issues/1170), *MOTChallenge secuencias en y fuera con
2#D cajas encima imagen-fuentes de secuencia - ver [*import](../../import.md#formats) y
[*releases](../../releases.md#the-motchallenge-format); *MOTS, el cual sigue máscaras, no es apoyado. Así que es
[#1171*](https://github.com/Robomous/VisionSet/issues/1171), *CVAT XML 1.1 en y fuera como dos nombró
dialectos, *CVAT para las pistas del vídeo encima imagen-fuentes de secuencia con interpolación dejaron *unexpanded -
ver [*import](../../import.md#formats) y [*releases](../../releases.md#the-cvat-xml-formats). Así que es
[#1199*](https://github.com/Robomous/VisionSet/issues/1199), manifiesta versión 9, el cual lista cada cual
imagen liberada-las ocurrencias de fuente de secuencia tan aquellos dos exportadores escriben cada marco aguantado, y
deja un *timestamp ser desconocido - ver [*releases](../../releases.md#the-manifests-own-format-version).
El resto no es.

**Enmendado para trozo 5 encima 2026-11-26.** Identidad importada tampoco tuvo cualquier cosa para aterrizar encima: *OpenLane
los marcos son *stills sin fuente, y *nuScenes *keyframes es punto-escáners de nube con 3#D cajas. La
enmienda añade una imagen ordenada-fuente de secuencia que un *importer escribe, tan *OpenLane  *`track_id`
tierras como pista.  Mantuvo seguir 2D, dejando *nuScenes' *`instance_token` una pérdida de importación declarada,
hasta la enmienda próxima.

**Enmendado para [#1189*](https://github.com/Robomous/VisionSet/issues/1189) encima 2026-11-27.** Una pista
también puede seguir un *`cuboid_3d` a través de los escáners de un punto-secuencia de nube, una fuente ordenada un
*importer escribe tan  escribe una secuencia de imagen, tan *nuScenes' *`instance_token` tierras como pista. La acción de observaciones de una
pista un tipo de geometría. Cámara-calibró 3#D #sello en imágenes, y
*`polyline_3d` en escáners, es todavía nunca observó.  Está implementado - ver
[*import](../../import.md#formats), [*annotations](../../annotations.md#a-track-observes-annotations-an-annotation-knows-nothing-of-tracks)
y [*releases](../../releases.md#the-manifests-own-format-version), en manifestar versión 11.

**Aplicado, no enmendado, para [#1585*](https://github.com/Robomous/VisionSet/issues/1585) encima
2026-12-07.** Automático siguiendo mantiene cada regla aquí. Las cajas de un detector están enlazadas sobre una gama
de ocurrencias a *propuso* pistas, y nada está almacenado hasta una persona les acepta. Aquella
aceptación escribe revisó #sello, uno por ocurrencia, entonces la pista y sus observaciones. Tan
*`pre_labeled` salida de modelo todavía lleva ninguna pista - ver
[*inference](../backend/inference.md#a-sequence-is-tracked-by-linking-per-frame-detections).

## La regla

**Una ventaja es bytes . Una ocurrencia de marco es una #puesto  en una fuente. Una pista es un conjunto  de
observaciones, cada nombrando una ocurrencia y una anotación de existir.** El tres nunca
sustituto para uno otro.

- **Ocurrencia.** Un *`FrameOccurrence` es *`(source_id, position, timestamp, asset_id)`, único en
  *`(source_id, position)`. *`position` Es la fuente-ordinal local de la verja de extracción, el mismo
   ordinal el vídeo *importer ya escribe a la ventaja *URI. Vacíos y seleccionó las gamas son
  sencillamente #puesto ausentes. Dos #puesto que descodifica a los bytes idénticos son dos ocurrencias  de
  una ventaja; *`store_assets` mantiene colapsar los bytes y la ocurrencia mantiene la #puesto.
- **Alcance de secuencia.** Una secuencia es un *`Source` de amable *`video`, *`image_sequence` o
  *`point_cloud_sequence` y sus ocurrencias. Cada importación de vídeo es una fuente nueva , así que dos importaciones de un clip son dos secuencias. Una
  pista pertenece a exactamente una fuente y nunca abarca dos.
- **Secuencias de imagen.** Un *`image_sequence` la fuente está escrita sólo por una importación, para *stills el
  *dataset él ordena, como uno *OpenLane segmento. Cada importación escribe su propio, así que dos importaciones
  de un segmento son dos secuencias e iguales externos *ids en ellos nunca fusionan. *`position` Es el ordinal del
  marco en el *dataset  orden y *`timestamp` su tiempo desde el primer marco de la secuencia,
o *`null` cuándo el *dataset récords no cronometrar (nunca *`0` en su sitio);
  un marco el *dataset nombres pero no aguanta es una #puesto ausente, y un marco cuyos bytes repiten
  otro es una ocurrencia  de aquella ventaja. No es un directorio este proceso lee, así que nada
  *ingests de él, y no lleva ningún vídeo *provenance y ningún marco de escáner.
- **Punto-secuencias de nube.** Un *`point_cloud_sequence` la fuente es igual para escáners: escrito sólo por
  una importación, para escáners el *dataset órdenes, como uno *nuScenes escena, bajo las mismas reglas para
  #puesto, cronometrando, #puesto ausentes, repitió bytes y repitió importaciones. *`position` Es el ordinal del
  escáner en el *dataset  orden propio (para *nuScenes, la cadena de la escena de muestras), así que una
  muestra sin escáner es una #puesto ausente.  Declara ningún marco de escáner de su propio: el marco de
  cada escáner es el su punto-fuente de directorio de la nube declara, y una importación nunca lee las #sello de
  un escáner en otro marco, así que cada *cuboid de uno sigue está leído en uno enmarca y ninguna observación
  lleva o comprueba una calibración.
- **Pista.** *`Track(id, source_id, label_class, external_id?)`. *`external_id` Lleva una identidad
  importada (*`instance_token`, *`track_id`) y es único por fuente. Una pista ha como máximo uno
Observación por ocurrencia.
- **Observación.** *`(track_id, occurrence_id, annotation_id)`. La anotación se queda una anotación
  de ventaja normal: geometría nativa, *schema-validación de versión y *provenance es *untouched, y
  *`Annotation` beneficios ningún campo de pista. Una anotación está observada por como máximo una observación, así que una
  ventaja que parece en dos ocurrencias necesita una anotación por ocurrencia  está seguido en.
- **Lo que una pista observa.** En una ocurrencia de imagen, una 2D #sello; en una ocurrencia de escáner, un
  *`cuboid_3d`. Un cámara-calibró 3D #sello en una imagen y un *`polyline_3d` en un escáner está rechazado.
  Cada observación de una sigue tiene el mismo tipo de geometría, un *rotated la caja que cuenta como cajas
  (#1209), así que una pista nunca mezcla cajas y polígonos, o cajas y *cuboids
  (*`TRACK_GEOMETRY_MISMATCH`); una importación mantiene una #sello que les mezclaría *untracked y lo
  informa. Una pista que los tipos mixtos antes de la regla les mantiene: sólo añadiendo una observación, o cambiando
  un  tipo, está juzgado.
- **Consistencia de clase.** La clase de anotación de una observación *equals la clase de la pista. Cambiando una
  clase es una operación de pista  que reescribe cada observación *atomically o residuos.
- **Vacíos y *reappearance.** Unos fines de pista donde su fin de observaciones y reaparece *wherever una
  observación más tardía existe.  Hay fin almacenado no marcador y no *`occluded` observación.
- **Fusionar y ruptura.** Fusiona requiere la misma fuente y ocurrencias disjuntas. Cortes de ruptura en una
  ocurrencia y mueve las observaciones más tardías a una pista nueva. Ambos son una transacción .
- ***Deletion.** Eliminando una anotación elimina su observación. Eliminando una pista elimina sólo sus
  observaciones; eliminando las anotaciones también es una operaciónseparada, explícita.
- ***Untracked Las anotaciones** quedan el caso normal. Copia y mentas de paté una anotación fresca *id,
  así que un *pasted la anotación nunca es observada ([*annotations](../../annotations.md)).

## Migración

Una migración añade *`frame_occurrence`, *`track` y *`track_observation`. Él *backfills ocurrencias
de ventajas de *`video` fuentes cuyo *`source_id` y *`frame_index` está puesto. Imagen-animaciones
de directorio están excluidas porque dos acción de limas marco 0. Aquello es el primer-origen visto sólo: los
orígenes *`store_assets` *discarded no es recuperable, y la migración no les inventa. Una
fuente histórica por tanto puede tener menos ocurrencias que marcos  estuvo extraído con, y una
pista sólo puede observar una ocurrencia que existe. Importaciones de vídeo nuevo escriben cada ocurrencia.
*`batch_asset` La afiliación es sin cambios y ventaja de estancias-basó. Imagen-secuencia y punto-nube-fuentes
de secuencia necesitan no *backfill: ninguno existido antes de las enmiendas que les añadió.

## Obra, corrección y reseña

- **No estado de progreso nuevo.** El seis por-estados de ventaja y el-lote de manera y trabajo *lifecycle es
  sin cambios. Estado de pista está derivado del observó ventajas' progreso y nunca almacenó.
- **Resolviendo nunca propaga.** Aceptando, *skipping o promoviendo una ventaja dice nada sobre
  otra ventaja en la misma pista. *`pre_labeled` Salida de modelo No lleva ninguna pista. Un marco un
  lote completado resolvió *`annotated` o *`accepted` puede reabrir *`pre_labeled` en un lote más tardío con
  sus observaciones intactas, porque sembrando lee *provenance sólo; un *pre-etiquetar corrido nunca reemplaza
  etiqueta otro lote confirmó, abierto o completado, así que aquellas observaciones sobreviven, y observando
  de nuevo allí esperas para el marco para ser confirmado otra vez.
- **Escribe seguir la anotación.** Una observación está editada a través del trabajo y lote que puede
  escribir su anotación. Una operación estructural (fusiona, ruptura, cambio de clase, *relink) está rechazado
  a no ser que cada observación  toca sienta en una ventaja el actor puede escribir, así que un lote de corrección
  que aguanta algunas observaciones no pueden reestructurar el resto. Un lote resuelto nunca es reabrió.
- **Emisiones.** Un publicado manifiesta es inmutable y pistas de beneficios en el próximos *`MANIFEST_VERSION`.
   Lista las observaciones de una pista sólo para ventajas la emisión contiene, ordenado por secuencia
  de fuente y #puesto, nunca por base de datos *id, así que el *hash las estancias deterministas. De versión 9 lo
  también lista cada imagen-las ocurrencias de fuente de secuencia de las ventajas  contiene, observado o no,
  y de versión 11 cada punto-secuencia de nube es, el cual sólo un holding de emisión uno está escrito en.

## Interpolación y modalidad

- **La interpolación es *deferred** de los primeros trozos. Cuándo  llega  es un preestreno  que
  persiste nada; confirmando  escribe anotaciones normales con un explícitos *provenance el valor
  añadido para el propósito. Nunca es clasificado como *`human` o *`model` por omisión, y el paté nunca
  lo provoca.
- **2#D #sello en imágenes, *cuboids en escáners.** Un *nuScenes *`instance_token` sigue un *`cuboid_3d`
  a través de una escena  *lidar *keyframes y tierras como pista sobre un punto-secuencia de nube, el cual la
  anotación *workspace lee y edita tan él  una secuencia de imagen es (#1233). Siguiendo un
  cámara-calibró 3D #sello a través de imágenes, o un *`polyline_3d` a través de escáners, es *deferred. Un
  *`group_label` no es un ordenando, un *timestamp o un *ego pose, y ninguna observación lleva un *ego
  pose: una secuencia de escáner  *cuboids es cada cual en el marco de sensor de su escáner propio.

## Superficies

El *kernel posee las entidades, los puertos y un servicio de pista. Resto, CLI, *MCP y el navegador leído
y escribir a través de él y añadir ninguna regla de su propio. Descodificando estancias en el navegador: esta obra
no presenta ningún servidor-descodificador de vídeo del lado.

## Trozos

1. Modelo de ocurrencia, migración y *importer escribe.
2. Pista y observación *kernel, RESTO, CLI y *MCP.
3. El navegador leído y editar de pistas.
4. La emisión manifiesta golpe.
5. *OpenLane La identidad que aterriza encima imagen-fuentes de secuencia. Entonces #1170 y #1171.
6. *nuScenes La identidad que aterriza encima punto-secuencias de nube (#1189).

Cada pruebas de necesidades del trozo para marcosdecontenido duplicado, perdiendo marcos, *multi-importaciones de fuente,
paté y copia independientes, *id colisiones, lotes de corrección parcial, importación y emisiones
estables pérdida.

## Qué esto prohíbe

- Un *`previous_id` o campo de pista en *`Annotation`;
- utilizando *`(asset_id, frame_index)` como seguir tono;
- una pista que abarca fuentes, o un estado de pista almacenado;
- una operación de pista de la reestructuración que tactos una ventaja el actor no puede escribir;
- un servidor-descodificador de vídeo del lado;
- un *`image_sequence` o *`point_cloud_sequence` la fuente escrita por cualquier cosa pero una importación;
- una pista cuyas observaciones difieren en clase de geometría (un *rotated cuentas de caja como cajas); pistas que
  clases mixtas antes de que #1189 está mantenido;
- un manifestar que forma de cambios sin un *`MANIFEST_VERSION` golpe.

## Por qué

El *importer derrumbamientos marcos idénticos a una ventaja, así que una ventaja no puede decir donde en un clip
 ocurrió. Anotación-enlaces de nivel rompen encima repitió marcos, vacíos e importó *ids. Manteniendo la
ventaja de anotación-*scoped hojas el modelo de progreso, *schema alfileres y emisiones sólo.
