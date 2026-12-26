# Las #sello tridimensionales están calibradas #sello de imagen

Estado: **aceptado** ([#1033*](https://github.com/Robomous/VisionSet/issues/1033)). Las reglas abajo están vigente; el formato obra los nombres de página es sólo en parte implementados (ningún *OpenLane 3D formato existe, y *`nuscenes` es importación-único).

*`GeometryType` Reservado *`cuboid_3d` y *`polyline_3d` mientras *`Asset.modality` admitido sólo
*`image`. Esta página fija lo que aquellas reservas malas, así que la primera implementación no resuelve
 él por accidente; *`point_cloud` ha desde entonces unió *`image` como modalidad, bajo las reglas abajo.

## La regla

Una 3D #sello en una **ventaja de imagen** está expresada en el marco de sensor de **aquella imagen**.
 Es interpretable sólo junto con la calibración de la fuente la imagen provino.
Una 3D #sello en un punto-escáner de nube sigue la última regla abajo en cambio.

- **La calibración es por fuente**, con un opcional por-ventaja *override. Los marcos de uno aparejan
  acción *intrinsics y *extrinsics, así que la fuente es donde  están almacenados.
- ***`polyline_3d` Es su tipo de geometría propio**, no un *`polyline` con un *z coordenada.  Mantiene
  el vértice *semantics de *`polyline`: por-visibilidad de vértice es *`VertexVisibility`, comprobado por
  el mismo *validator, no un campo paralelo.
- ***`cuboid_3d` Es un centro, una medida y un *yaw**, en metros, en el marco de sensor. Una rotación
  llena es una prórroga  de aquella forma, no un alternativo a él.
- **Una nube de punto no es una imagen.** Un punto-ventaja de nube es una modalidad nueva  aguantando un escáner
  solo, y  llega con un manifestar que modalidad de récords (el próximo *`MANIFEST_VERSION`).
  Un *multi-marco de sensor no es una ventaja.
- **Las #sello de un escáner viven en el marco propio del escáner, no una imagen es.** Un escáner tiene no
  *intrinsics, así que una 3D #sello en un punto-ventaja de nube necesita ninguna calibración de imagen. Su marco es
  el sensor  es, y la **fuente declara qué marco que es** (por ejemplo un *lidar con *x
  delantero, *y a la izquierda, *z arriba). *`yaw` En tal #sello es una rotación  sobre aquel marco es arriba de axial,
  y nada está normalizado en *ingest, así que una coordenada nunca es silenciosamente *re-expresó.

## Qué esto prohíbe

- Una 3D geometría que está leído sin la calibración o marco declarado  depende encima, o
  que coordenadas de píxel de las tiendas en un 3D campo;
- ensanchando *`Asset.modality` como efecto de lado de añadir una geometría: una 3D #sello en una imagen no
  lo necesita;
- una emisión manifiesta que forma de cambios sin un *`MANIFEST_VERSION` golpe;
- un sensor-pose o *ego-modelo de moción, y un *`video` modalidad, como parte de esta obra;
- una geometría nueva que logra código asumiendo 2D *`.points` antes de cada despacho sobre
  *`Geometry` es exhaustivo.

## Por qué

Sin un marco, una 3D coordenada es un *bare terna de número que dos exportadores leerán dos maneras.
Sin un tipo separado, *`polyline` llevaría un campo que es sin sentido para medio sus
visitas. Ensanchando la modalidad es el cambio caro  en esta área (*ingest, *thumbnails, el
manifestar, el espectador), y  es *separable de marcaje una imagen en 3D.

Formatos que lleva 3#D #sello (*KITTI, *nuScenes, *OpenLane 3D) es importación y obra de exportación bajo
el formato de existir asuntos;  siguen [Una importación es un *labeled *batch](an-import-is-a-labeled-batch.md).
