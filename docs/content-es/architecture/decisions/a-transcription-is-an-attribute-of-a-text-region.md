# Una transcripción es un atributo  de una región de texto

Estado: **aceptado** ([#1699*](https://github.com/Robomous/VisionSet/issues/1699), bajo el
diseño-rastreador de puerta [#1487*](https://github.com/Robomous/VisionSet/issues/1487)) y
**implementado** en [#1713*](https://github.com/Robomous/VisionSet/issues/1713); ve
[*Implementation](#implementation-1713) para qué estuvo construido. Regiones de texto del marcaje se mantiene.
Ningún punto de asistencia de reconocimiento está admitido, así que modelo-la transcripción asistida está definida e inutilizable.

## La regla

**Una región de texto es un existiendo 2D geometría, y su transcripción es un por-atributo
de serie de la anotación. El texto no es una clase de geometría de su propio.** Tres consecuencias aguantan juntas:

- **La región es *`bbox`, *`obb` o *`polygon`.** Cuál es el *schema  elección por clase:
  una caja orientada para *rotated palabras, un polígono para texto torcido. Ningún *`GeometryType` el miembro está
  añadido para texto, así que cada despacho sobre *`Geometry` estancias como exhaustivos como  es hoy.
- **La transcripción es un *`attributes` entrada en la anotación**, validado contra el
  clavó *schema como cualquier otro atributo.  Es un atributo de serie , porque el *`Annotation`
  tiene no otra #hueco escrita: ningún libre-formar *metadata, *`extra` o campo de etiqueta existe, y ninguno está
  añadido para llevar texto.
- **Un *schema designa qué atributo es la transcripción .** Un atributo de serie que sólo
  pasa para apellidarse *`text` es una convención, y una convención no puede ser leída por un exportador,
  una oferta de modelo o el *augmentation puerta. El señalamiento pertenece al *schema, así que  está
  clavado con el *schema versión y visible a cada superficie. El *schema campo que lleva
   es *`LabelClass.text`.

Leyendo orden, lengua y *legibility es atributos más lejanos de la misma región (un *`select`
o *`boolean`, no un *sentinel serie). Un ilegible o ignorar-en-entrenando la región es una región
cuyo *legibility el atributo dice tan, nunca una transcripción vacía: una serie vacía es una lectura
válida  y los dos no tienen que ser *confusable.

## Qué esto prohíbe

- Un nuevo *`GeometryType` para texto, o un *`polyline` o *`bbox` variante que lleva un campo de serie
  luego a sus coordenadas;
- una clase por palabra o por serie. Una transcripción es un valor de caso ; como clase  sería
  *unbounded, y el clavado *schema cambiaría con cada imagen;
- una transcripción almacenada en una clase-campo de nivel, en *`provenance`, en *`model_ref` o en cualquier
  campo que no es *`attributes`;
- un exportador que escribe una región de texto sin su transcripción e informa ninguna pérdida. Un formato
  que no puede llevar  es disipado para él, y la exportación de existir residuos de control él sin consentimiento
  (*`ExportCompatibility`, *`LossyExportNotConsented`). Sólo *`icdar2015` lleva una
  transcripción, así que cada otra exportación de tal #sello está rechazada o consentido como disipado;
- tratando el *`text_detect` puntual como reconocimiento. Aquella clase puntual pide un detector para encontrar
  las regiones nombraron por palabras;  regresa regiones de un *schema clase y nunca lee una serie;
- levantamiento el *`TEXT` puerta en el *augmentation *resolver mientras un espejo, un reorientando
  transforma o una oclusión todavía sería aplicada a una región cuya transcripción
   falsifican. La puerta es *lifted sólo para operaciones que puede no.

## Por qué

Reconocimiento de texto tiene dos salidas, un sitio y una serie, y el sitio es ya *modelled.
Una geometría nueva duplicaría *`bbox`, *`obb` y *`polygon` y forzar cada consumidor para aprender
una cuarta manera para dibujar la misma forma, mientras la 3D decisión asoma lo que unos costes de geometría nuevos
([las #sello Tridimensionales están calibradas imagen  *labels](three-dimensional-labels-are-calibrated-image-labels.md)).
Una serie por caso es exactamente lo que *`attributes` es para, y ya persiste, valida
contra un clavado *schema y ronda-viajes a través del cable. Qué falta es sólo el marcador
que dice *qué* atributo es el texto , y aquello es un *schema hacienda, no una anotación un.

Un modelo que produciría tal #sello está ofrecida como *tuple como cualquier otro
([Un modelo está ofrecido como *tuples, nunca tan *sets](a-model-is-offered-as-tuples-never-as-sets.md)):
su salida es una región  más una transcripción, así que  necesita una tarea y un puntual amable aquello dice tan
antes de que  está listado. Admisión de punto de asistencia es separada y sin cambios.

## Implementación (#1713)

Grabado 2026-12-11. Las cuestiones abiertas la decisión a la izquierda está resuelta como sigue.

- **El señalamiento es *`LabelClass.text`**, un *`TextSpec` nombrando el
  atributo de transcripción de la clase (un *`string`), un opcional *legibility atributo y una lectura opcional-atributo de orden
  (un *`number`).  Está clavado con el *schema versión, *serializes sólo cuándo puesto, y una emisión cuyas
  clases designan el texto es manifiesta versión 18. Una clase que lleva *`text` puede aceptar sólo *`bbox`,
  *`obb` y *`polygon`. Una clase designa una transcripción: un imprimido y una lectura manuscrita
  es dos clases .
- ***Legibility Es un atributo booleano**, *`false` para un ilegible o ignorar-en-entrenando región. Un
  *`select` está rechazado, porque no puede decir qué opción significa ilegible. El *kernel
  *`read_text_region` es la lectura sola: *unread (*`None`), leído como vacío (*`""`) e ilegible es
  tres estados diferentes.
- ***`icdar2015` Es el primer formato que lleva una transcripción.**  Lee y escribe *ICDAR 2015
  incidental-escena-verdad de tierra del texto en píxeles enteros con *`###` para una región ilegible.  Es
  disipado y pide consentimiento; una transcripción de exactamente *`###` y uno aguantando una pausa de línea está
  rechazada. Cada otro exportador informa *`transcription` como *uncarried y pide consentimiento antes de
  caer un.
- ***Augmentation Impulsos la puerta sólo para operaciones que no puede falsificar una lectura.** Un espejo, un
  reorientando transforma, una oclusión y cualquier operación que puede cortar una región está rechazada sobre una
  clase de texto con *`semantics_unrepresentable`, y *`allow_lossy`  no impulso él.
- **El editor** tiene un campo de transcripción, un *cambio* ilegible y unas *Necesidades una marca*
  de transcripción para una región que carece de una lectura. Resto, el CLI y *MCP leído y escribir los mismos atributos
  sin operación de su propio.
- **El reconocimiento es una tarea  sin punto de asistencia admitido.** *`text_recognize` Y su clase puntual está
  definida, distinto de *`text_detect`, y una carrera de reconocimiento escribe al atributo
  designado; ningún punto de asistencia está admitido, así que ninguna conexión está ofrecida lo.

Todavía no construido: una tarea de entrenador y objetivo de exportación para reconocimiento, un corrido del *ICDAR guiones
de evaluación contra una exportación, y un control de editor para designar o sacar un señalamiento (un *schema
lima  ambos).
