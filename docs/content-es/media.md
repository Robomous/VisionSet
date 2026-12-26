# Medios de comunicación

*VisionSet Medios de comunicación de sondas durante *ingest para grabar la anotación de información y necesidad de exportación.
El *`ImageProcessor` la interfaz lee imágenes quietas, informa sus dimensiones, y genera
*JPEG preestrenos. Punto-nube *ingest tiene su escáner propio para *PCD y limas de CHAPA.

```python
from visionset.kernel.services import WorkspaceService

with WorkspaceService.open("./road-signs") as workspace:
    with open("photos/IMG_0043.jpg", "rb") as handle:
        metadata = workspace.image_processor.probe(handle)  # ImageMetadata(width=..., ...)
        preview = workspace.image_processor.thumbnail(handle)  # opaque JPEG bytes
```

## El *kernel tiene un descodificador de imagen, y  es para *stills

*`ImageProcessor` Es la imagen portuaria *`WorkspaceService` compone, y  está nombrado para *stills
más que para medios de comunicación porque aquello es todo  nunca lee. Punto-escáners de nube tienen un puerto de su
propio junto a él - ver [Punto-nube *scans](#point-cloud-scans). El vídeo nunca logra este puerto como
clip.  Llega tan *JPEG marcos, cortados cualquiera por un cliente en su máquina propia o por el descodificador de
sistema opcional en el servidor ([*below](#video-the-browser-and-an-optional-system-decoder)), y de aquel
punto en cada uno es una imagen normal  - descodificado, *hashed y *thumbnailed por exactamente igual
*`ImageProcessor` un directorio de fotos pasa por. Ve [*ingest.*md](ingest.md) Para la sesión
que fases aquellos marcos, y [fuentes.*md](sources.md) Para qué una fuente de vídeo récords una vez
 aterrizan.

*`ImageProcessor` Toma una corriente binaria **abierta**, nunca una ruta: cada visita ya tiene uno, una
fuente está leída a través de un mango de lima y un *blob en el *blob la tienda está abierta la misma manera , así que
nada es perdió por no aceptando un *bare ruta.

## El *dataset controles dos formatos; *ingest lee lejos más

*`ImageFormat` Nombra todo un *dataset puede contener: ***JPEG y *PNG**, congelado. La aceptación es
intencionadamente más ancha. *`ImageProcessor.stills` Lee cualquier cosa la almohada descodifica - *WebP, *HEIC y *HEIF
(qué un iPhone escribe), *BMP, *TIFF, *GIF y el resto - y normaliza todo fuera del dos
a ellos en *ingest, así que un *dataset el consumidor nunca necesita un tercer descodificador.

|  Das *VisionSet | El *dataset controles |
| --- | --- |
| *JPG / *JPEG, *PNG | vuestros bytes exactos, *untouched |
| *WebP, *HEIC / *HEIF, *BMP, *TIFF, cualquier cosa más la almohada descodifica | un *JPEG, *re-codificado en *ingest |
| animado *GIF, animado *WebP | uno *PNG por marco, *`anim.gif#frame=3` |
| *MP4, *MOV, *AVI, *WebM, *MKV, o cualquier cosa un navegador puede *demux | uno *JPEG por marco extraído, cortado en el navegador o por el sistema *FFmpeg en el servidor |

Un convertido o descompuso todavía mantiene la ruta original en su *`uri`, tan *provenance estancias
*legible: una ventaja en *`photo.heic` cuyo *`format` lee *`jpeg` era *transcoded en el camino en, y
la lima original encima el disco es *untouched. *Transcoding Es *repeatable dentro una complexión de Almohada, no
a través de complexiones - igual *caveat el vídeo de un navegador *materializer lleva a través de sus versiones propias.

Fuera de alcance para esta distribución: formatos de cámara CRUDO (*CR2, *NEF, *DNG), *AVIF, y *JPEG XL. Una
Foto Viva es dos limas ; la foto *ingests como quieto, y su clip puede ser registrado como una
fuente de vídeo normal.

El congelado *enum es la promesa que asuntos: *VisionSet descodificará, *hash, *thumbnail y exportar
*JPEG y *PNG para mientras el *workspaces escrito hoy es legible. Qué puede ser *leído* puede
ir a la deriva con la Almohada instalada; qué un *dataset *los controles* pueden no.

*`MPO` Es un valor de caso especial que sabe aproximadamente y no **es** un tercer formato.  Es un
*multi-cuadro *JPEG envase - lo que los teléfonos escriben en retrato y modos de explosión - tan  es un
alias  en la mesa del descodificador, y su marco primario es lo que  cada espectáculos de espectador y lo que
*VisionSet lee. Dejándolo fuera habría rehusado una acción grande de salida de cámara real como
*unsupported.

**Los bytes deciden el formato, no el *filename.** Un *`.png` aguantando *JPEG los bytes informa *`jpeg`.
Un sufijo es una pista  para escoger qué limas para mirar en; qué una lima *es* proviene descodificar lo.

###  hay no *`VideoFormat`, a propósito

El lado de vídeo no ha comisariado lista en absoluto: *`VideoMetadata.codec` es un sencillo *`str` registro
cualquier cosa un cliente  descodificador leído del envase, no un miembro de un *enum esta distribución
mantiene.

La asimetría es la riña . **Una imagen es una ventaja ; un vídeo es una fuente .** Comisariando
*`ImageFormat` compra algo real, porque aquellos bytes exactos introducen el *dataset y la promesa
encima está hecha aproximadamente les. Los bytes de un vídeo nunca  -  dejan el descodificador como *JPEG marcos - así que una
lista cerrada de *codecs  puerta nada mientras yendo *stale cada vez un vendedor de cámara embarca un perfil
nuevo. *`codec` Por tanto *graba* qué estuvo leído en vez de *decidir* qué puede ser leído, el cual
es la misma ruptura  como *`DatasetChange.operation` siendo un *`str` mientras *`DatasetOperation` es el *enum
un escritor elige de.

## La orientación está aplicada, no informado

*`ImageMetadata.width` Y *`.height` es **tan mostrado**. Un 32×24 *JPEG llevando *EXIF orientación
6 sondas como 24×32, y su *thumbnail sale 24×32 para emparejar.

El alternativo - informar el almacenó dimensiones y pasar la etiqueta a lo largo de - empujones la rotación a
cada consumidor, y los consumidores son una tela de anotación , un exportador y un *bounding caja en
coordenadas de píxel. Uno de ellos olvidando es un *dataset cuyas #sello son noventa grados  fuera,
descubiertos por un modelo que no convergerá.  hay intencionadamente **ningún *`orientation_applied`
bandera**: una visita que podría rama encima  sería una visita  quién estuvo entregado el *un-caso normalizado
después de todo, y nada lo persiste.

Orientaciones 5 a través de 8 implica un turno de barrio e intercambio los bordes; 1 a través de 4 es identidad,
espejo y 180° y  no. Una imagen sin *EXIF en absoluto - cuál es más imágenes - informes su
almacenó dimensiones, y aquello es la ruta normal  más que un *fallback.

La póliza es **formato -independiente**. *PNG Lleva *EXIF en un *`eXIf` *chunk y está orientado encima
exactamente los mismos plazos como *JPEG, el cual es el caso  una mano-etiqueta rodada-274 lector coge mal.

 Es **modalidad -independiente** también, en el sentido que un marco de vídeo que llega aquí ha ya tuvo
el mismo problema solucionado antes de que nunca logró *`ImageProcessor`: un clip lleva su turno en una
matriz de exposición más que en un *EXIF etiqueta, un teléfono aguantó íntegro escribe una corriente de paisaje más un
turno de barrio, y el cliente que materializa el clip aplica que matricial antes de que nunca codifica un
marco a *JPEG. Qué tierras en la ventaja es el *swapped bordes, en los mismos plazos como *`VideoMetadata`
les informa - ver [fuentes.*md](sources.md).

## *Thumbnails: Uno codificando, clavó

Cada *`thumbnail()` regresos un ***JPEG**, como máximo 256 píxeles en su borde más largo a no ser que la visita
dice *otherwise, opaco, con la proporción de aspecto preservada y no *metadata de la fuente. El
*encoder las riñas están fijadas en uno *dict - calidad 85, 4:4:4 *chroma, ningún *Huffman optimización, ningún
escáner progresivo - y cada cual de aquellos es un @knob cuyo *default ha movido entre complexiones de biblioteca.

El formato está fijado por el *puerto*, no escogido por llamada, porque un *thumbnail está significado para ser
contenido-dirigió: los bytes son el *cache tono, así que un por-formato de llamada daría una imagen
muchos igualmente corrigen *hashes. Cambiando muy de estos valores invalida cada *thumbnail nunca
almacenados - cuál es seguro,  son un *cache - pero  es una decisión , no un editar, y una prueba hará
  lo haces a propósito.

Tres valor de comportamientos que declara francamente:

- **Lo Nunca amplía.** Una imagen ya dentro de la caja vuelve en su medida propia. Inventando
  píxeles para llenar un preestreno es una mentira  la galería  entonces tiene que exposición.
- **La transparencia es *composited a blanco**, no *flattened. *JPEG Tiene ningún canal de alfa, y
  *`convert("RGB")` mantiene cualquier color pasó para sentar *bajo* un píxel plenamente transparente - así que
  un píxel rojo transparente sale rojo, el cual es arbitrario y normalmente mal.
- **La salida está construida en una tela fresca.** Un ICC perfil o un *JFIF equitación de densidad a lo largo de en
  la fuente sería una segunda entrada  a bytes que está supuesto para depender encima nada pero los
  píxeles.

### Qué determinismo de hecho promesas

Bytes de fuente idéntica dan idénticos *thumbnail bytes, a través de carreras, a través de procesos y a través de
dos casos de procesador, **encima una máquina con uno Almohada instalada**. Nada en la ruta lee
un reloj, un *PID o una fuente aleatoria.

No aguanta **  a través de versiones de Almohada, *libjpeg complexiones o #programa - *resampling
coeficientes y *SIMD *kernels difiere, y el mismo cuadro legítimamente puede codificar a bytes
diferentes en el portátil de un colega. La consecuencia es la regla práctica : **afirma *repeatability,
nunca un *hardcoded *hash.**

Lo que sigue para cualquier cosa construyó arriba: un *thumbnail *hash es un ***cache tono, no una identidad**.
Dos máquinas *ingesting una imagen puede almacenar dos *thumbnail *blobs, el cual cuesta unos cuantos kilobytes y
nada más. Qué mosto no ser construido encima  es una emisión  manifiesta grabar un *thumbnail *hash, o
un pase de verificación *recomputing un - fuente-contentar *hashes es reproducible, derivado-artefacto
*hashes no es, y *conflating el dos es cómo una "emisión" verificada empieza fallar en una máquina
diferente.

*`asset.thumbnail_hash` Es donde aquello *cache el tono está grabado, y se aguanta a cada palabra de
este párrafo:  es ausente de *`Manifest`, *`ReleaseService.verify` no lo toca, y un
*NULL  hay un estado normal más que una falta. Ve [*ingest.*md](ingest.md).

## Negativas

Dos errores debajo uno *`MediaError` base, así que un *ingest puede coger el familiar una vez, récord el
fallo contra el elemento  leía, y llevar encima con la lima próxima.

| El error | Significa | Remedio |
| --- | --- | --- |
| *`UnsupportedMedia` | un vacío (0-byte) lima, no una imagen en absoluto, una imagen en un formato fuera de *`ImageFormat`, uno declarando más los píxeles que el descodificador tomarán, o - para un marco de vídeo escenificado - una cota de/ancho declarada que discrepa con qué los bytes descodifican para | filtrar la entrada, convertir la lima, o pedir el formato para ser aceptó |
| *`CorruptMedia` | un formato aceptado cuyos bytes no descodificarán | *re-*fetch, *re-exportación, o *re-materializar el marco |

Una **lima vacía** está rechazada con la razón *`the file is empty (0 bytes)` más que como una
imagen irreconocible, así que el informe no envía cualquiera buscando un problema de formato.  Es
*`UnsupportedMedia` porque ningún encabezamiento alega un formato aceptado, la misma respuesta el
punto-lector de nube da un escáner vacío, incluso aunque el remedio habitual es para copiar la lima otra vez.

Un **truncado** *JPEG o *PNG es rechazó *wherever las tierras de corte: dentro del encabezamiento, sólo al
dato de píxel comprimido, o en medio la lima. Un corte entre los marcadores del encabezamiento o *chunks puede
volver como cualquier error, según si bastante sobrevive para Almohada para identificar el
formato; un corte *anywhere en el dato de píxel es *`CorruptMedia`. Una lima rechazada acaece ninguna ventaja  y
deja no *blob. Uno corta no es rechazado: un *PNG perdiendo sólo su últimos pocos bytes (el *zlib y
*chunk *checksums y el *`IEND` trailer) todavía descodifica a cada píxel, y está almacenado como  es.

La ruptura es por **remedio**, el cual es la cosa única  una jerarquía de error tiene que rama encima. "Vuestra
carpeta de entrada contiene un *README" y "uno de vuestro *JPEGs está truncado" tiene respuestas opuestas, y
colapsándoles a un error da un *ingest resumen donde ruido de operador normal entierra pérdida
de dato real.

 Es intencionadamente no tres. Un *`ThumbnailFailed` tendría ninguna causa independiente - un *thumbnail
falla exactamente cuándo el descodificar falla. Y partiendo *`UnsupportedMedia` a "no una imagen" *versus
"*unaccepted el formato" pide el descodificador una cuestión no puede contestar: un *unidentifiable envase
y un exótico uno tanto volver tan *no sé lo que este es*.

La familia está nombrada para **medios de comunicación**, no imágenes, para una razón que *outlived el en-descodificador de
vídeo del proceso que primero lo justificó: *`VideoImportService` carreras cada *posted marco de vídeo a través de este
mismo *`ImageProcessor` antes de que  está escenificado, así que un *malformed marco de un navegador  *materializer
cria exactamente uno de estos dos, en los mismos plazos una lima mala encima disco . Ve
[*ingest.*md](ingest.md).

Una lima desaparecida es un *`FileNotFoundError`, y un *`max_edge < 1` pasado a *`thumbnail()` es un
*`ValueError` - ambos sientan fuera del familiares a propósito, porque tampoco es una hacienda de cualesquier
medios de comunicación.

### *`name` Y *`reason`

*`MediaError` Es el error único en el *kernel con un constructor, y  lleva dos atributos
de modo que un por-informe de lima es una mesa  más que una lista de frases:

```python
try:
    metadata = workspace.image_processor.probe(handle, name=str(path))
except MediaError as exc:
    report.append({"item": exc.name, "kind": type(exc).__name__, "reason": exc.reason})
```

- ***`reason` Nunca repite el nombre.** El nombre es una columna .
- ***`name` Está informando, nunca identidad.** Nada mira una lima  arriba por él. Una visita que ya
  sabe qué elemento  iteraba tener que tono su informe en aquel.
- Un explícito *`name=` gana; *otherwise la corriente  propio *filename está utilizado cuándo  tiene uno. *`None`
  Estancias una respuesta sincera más que un *fabricated un - un en-marco de memoria sinceramente tiene no
  *filename, y un mango del *blob la tienda tiene uno aquello es cierto e inútil.

## La validación es el descodificar

Nada aquí confía en un encabezamiento. Una lima está aceptada sólo una vez sus píxeles de hecho ha salido,
porque un *dataset aquello admite una ventaja en un encabezamiento de convencer es un *dataset aquello descubre la
verdad durante una carrera de formación. Aquello es por qué pagas perspicaces para un lleno descodificar por lima en vez de
husmear, y por qué *`Image.verify()` nunca es llamado -  anda *checksums sin producir
píxeles, y  deja la imagen en un estado donde un más tardío *`load()` cria *`AssertionError`, el cual
es tampoco un error de medios de comunicación ni *catchable como uno.

El adaptador también deja el proceso de la almohada-ancho *globals sólo. *`MAX_IMAGE_PIXELS` Estancias en su
*default, así que un encabezamiento que alega cuarenta mil píxeles un lado está rechazado para libre antes de unas carreras
descodificadoras; criando que el límite es el *embedding la llamada del programa, no una biblioteca es. Y
*`LOAD_TRUNCATED_IMAGES` estancias *`False` - poniendo  gira *esta lima es corrupta* a *aquí es
a medias una imagen y ningún error*, el cual es el fallo silencioso  estos puertos existen para impedir.

## Corrientes

Ambos métodos **leídos desde el principio** y **no cierra qué  estuvieron dados**. Aquella primera
regla es qué deja un *ingest *hash, sonda y *thumbnail uno mango abierto en cualquier orden sin
colocar *bookkeeping; sin él, *hashing una lima y entonces perspicaz el mismo mango informa un
perfectamente bien *JPEG como corrupto - un bug que carices exactamente como la característica que obra.

Un no-*seekable corriente (una pipa) obras, y sirve exactamente uno llama: no puede ser *rewound, así que la
segunda llamada ve nada. Una prueba dice tan, más que dejarlo para ser descubierto.

## Composición

*`ImageProcessor` Es el cuarto puerto en *`WorkspaceService`, logrado como *`workspace.image_processor`
y construido por un cero-riña *`image_processor_factory` en ambos *`init` y *`open` - la forma el
[caso *bus](events.md) usos, porque no es derivado del *workspace ruta. Uno por abierto
*workspace, nunca un módulo-nivelar *singleton, y nada para cerrar: el descodificador aguanta no estatal en absoluto
.

Un puerto nuevo está anexado **último** a *`WorkspaceService.__init__`, nunca insertó: ambos *classmethods
atar aquellas riñas *positionally, así que un parámetro añadido en el medio silenciosamente *re-ata cada un
después de que lo.

Ningún servicio bajo el punto de composición nunca nombra *`PillowImageProcessor`. Aquello es la regla
[*workspaces.*md](workspaces.md) Describe, y  es lo que  intercambio de marcas el descodificador un cambio a
dos funciones y a en ninguna parte más.

## Punto-escáners de nube

*`PointCloudProcessor` Lee punto solo-escáners de nube, la manera *`ImageProcessor` lee *stills, y
es un puerto separado porque un escáner no tiene ningún píxel: cada método de imagen sería uno  una implementación
de escáner criada de.  Está logrado como *`workspace.point_cloud_processor`, construido por un
cero-riña *`point_cloud_processor_factory`, anexado último en *`WorkspaceService`. El *default
adaptador, *`StdlibPointCloudProcessor`, utiliza la biblioteca estándar a *parse y Almohada para dibujar.

```python
from visionset.kernel.domain import ScanFrame

with open("scans/000042.pcd", "rb") as handle:
    metadata = workspace.point_cloud_processor.probe(
        handle
    )  # PointCloudMetadata(format="pcd", ...)
    preview = workspace.point_cloud_processor.thumbnail(handle, frame=ScanFrame.LIDAR_FLU)
```

**Los bytes deciden, nunca el sufijo**, en cuanto a imágenes: el encabezamiento está husmeado, así que un *`.bin` aguantando
un *PCD está leído como uno. *KITTI  *headerless *`.bin` no puede ser husmeado y es un formato *importer  trabajo:
el [*`kitti` *import](import.md#formats) almacena cada cual como binario *PCD de los mismos bytes, como el
*`nuscenes` la importación hace con *LIDAR_COPA  *`.pcd.bin`, el cual es *headerless demasiado a pesar de su nombre.

| Formato | *Encodings leído |
| --- | --- |
| *PCD | *`DATA ascii`, *`binary` y *`binary_compressed` (*LZF) |
| CHAPA | *`ascii`, *`binary_little_endian` y *`binary_big_endian`; el *`vertex` el elemento está leído, y caras, *tristrips y otros elementos son *skipped |

*`x`, *`y` y *`z` tiene que ser campos de flotador. *`intensity`, y color como cuatro-byte *PCD *`rgb` o *`rgba`
o CHAPA *`red`/*`green`/*`blue`, consta en *`fields` cuándo presente - un *PCD campo de color de otro
ancho no es, desde entonces nunca es leído como uno; cualquier cosa más está ignorada, incluyendo
*PCD acolchando (*`_`). Un punto con una coordenadanofinita - el píxel vacío de una nube organizada - está
caído y no contado.

*`probe` Descodifica cada punto antes de que  contesta, así que un escáner rechazado nunca deja un *blob o una ventaja
detrás.  Regresa *`PointCloudMetadata`: el *`format`, el *`point_count` mantenido, el axial-alineó
*`bounds` de aquellos puntos, y el *`fields`.

| Negativa | Cuando |
| --- | --- |
| *`UNSUPPORTED_MEDIA` | no un *PCD o encabezamiento de CHAPA; un codificando no leído; ningún flotador *`x`, *`y`, *`z`; más de 10 millones de puntos declararon, o más de 512 *MiB de dato de punto, contando lo que unos controles de CHAPA antes de sus vértices |
| *`CORRUPT_MEDIA` | un *recognisable encabezamiento cuyo dato está truncado o *malformed, un encabezamiento que se contradice (un *`SIZE` abajo 1, un negativo *`COUNT`, *`POINTS` otro que *`WIDTH` *x *`HEIGHT`, una hacienda de CHAPA nombró dos veces, un elemento antes de los vértices que declaran un *implausible cuenta), un *ascii fila encima 64 *KiB, un averiado *LZF corriente, o no punto finito en absoluto |

**Qué unos controles de CHAPA antes de sus vértices es acotados por sus vértices.** Tal un elemento es *skipped,
no descodificado, pero una fila que aguanta una lista tiene que ser andada uno a la vez. Así que un elemento allí puede
declarar como máximo ocho filas por vértice la lima declara, las filas que aguantan una lista (y cada *ascii
fila) como máximo dos por el vértice junto, y los bytes *skipped cuenta hacia el 512 *MiB; un encabezamiento
que declara más está rechazado antes de que cualquier cosa está andada. Un elemento de las listas vacías al frente de un
vértice está rechazada inmediatamente más que andados para medios un minuto.

**Los límites son *sized para uno escanea.** Diez millones de puntos es varias porras  de un 128-viga *lidar,
y mantiene el descodificó coordenadas - tres pliega un punto como máximo, tres flotadores para un escáner que
les almacena tan - bajo un barrio de un *gigabyte. Aquello *bounds las
coordenadas, no una muestra de espectador: medido encima una máquina, una muestra de un 10,000,escánerde000 puntos *peaked sobre
 429 *MiB ([actuación.*md](performance.md#large-scans)). Los
límites están comprobados contra el encabezamiento antes de que cualquier cosa está descodificada, y un *LZF la corriente puede ser ningún
más grande que *LZF puede hacer del dato el encabezamiento declara. Cualquier cosa más una lima hostil
provoca mientras  es *parsed está rechazado tan *`CORRUPT_MEDIA` contra aquella una lima: un *ingest la carrera
lo informa y lleva encima, y nada de él está almacenado.

*`read` Da ambas respuestas de una descodifican, y es lo que *ingest usos: el escáner es *parsed una vez, y
su *blob está escrito sólo después de que lo, junto con su preestreno.

**El *thumbnail es un pájaro es-vista de ojo**, dibujado de arriba a lo largo de la fuente está declarada marco  es arriba de
axial con adelante arriba del cuadro: cada píxel es el punto más alto  en él, sombreado de oscuro de encender
sobre la gama de cota del escáner, en negro.  Es un *JPEG como cada otro preestreno, *sized y clavó
la misma manera, así que el *thumbnail la ruta y la galería lo sirven sin cambios.

Un punto-ventaja de nube lleva *`modality: "point_cloud"` y su *`point_cloud` *metadata, y no
*`width`, *`height`, *`format` o calibración. Su contenido está servido como *`application/octet-stream`,
el *PCD o CHAPA como *ingested. Cualquier cosa lee los píxeles rechaza él con *`UNSUPPORTED_MEDIA` - una sugerencia
de punto, un *pre-procesando preestreno, *MCP  *`get_asset_image` con *`full` - y un *pre-etiquetar corrido
lo pasa encima. Un píxel-#sello espacial (*`bbox`, *`polygon`, *`polyline`) en un escáner está rechazado con
*`INVALID_ANNOTATION`; un *`classification_tag` y las 3#D geometrías están aceptadas.

### Adelgazó puntos a favor un espectador

*`sample(handle, budget=n)` Es el cuarto método, y el único uno aquello descodifica intensidad y
color así como *`x`, *`y` y *`z`.  Mantiene cada *`ceil(total / budget)`-*th de los
puntos finitos del escáner en orden de lima, así que uno escanea y un presupuesto siempre da los mismos puntos, y regresa un
*`PointSample` (en *`visionset.kernel.domain`): el *`total` antes de adelgazar, el *`stride`, y
el *`origin`, y poco-*endian *buffers de *float32 las #puesto relativas a aquel origen, *float32
intensidad y 8-mordió color, el último dos *`None` cuándo el escáner tiene no tal campo. Una intensidadnofinita
 lee como 0, y una #puesto todavía allende *float32  la gama está aguantada en su borde. El color es un cuatro -byte *PCD *`rgb` o *`rgba` desempaquetado
de su *`0x00RRGGBB`, o CHAPA *`red`, *`green` y *`blue` junto - *`uchar` como almacenado, *`ushort` *scaled abajo,
el flotador leído como 0 a 1; un escáner con único algunos de los tres canales tiene ningún color.  Rechaza
exactamente lo que *`probe` residuos.

*`IngestService.points(project_id, asset_id, max_points=500_000)` Lee un escáner almacenado a través de él,
y *`GET /projects/{project_id}/assets/{asset_id}/points?max_points=N` sirve
*`PointSample.encode()`:

| Contenido | de bytes |
| --- | --- |
| 0-15 | encabezamiento, poco-*endian: el mágico *`VSPC`, entonces *u32 versión (*`1`), *u32 cuenta, *u32 banderas (bit 0 intensidad, mordió 1 *rgb, mordió 2 origen) |
| luego 24, si mordió 2 | *f64 origen *`x, y, z` |
| luego *`12 x count` | *f32 *`x, y, z` por punto, pariente al origen |
| luego *`4 x count`, si mordió 0 | *f32 intensidad por señalar |
| luego *`3 x count`, si mordió 1 | *u8 *`r, g, b` por punto |

*`max_points` Es 1,000 a 2,000,000, *default 500,000; un valor fuera de aquella gama es 422
*`VALIDATION_ERROR` (un *`ValueError` a través del servicio), no *clamped. Una ventaja de imagen es 404
*`ASSET_NOT_FOUND`: no tiene ningún punto. La cuenta llena del escáner y *bounds no es en el *buffer -
 son la ventaja   *`point_cloud` *metadata.

**Las #puesto son relativas a un origen, tan *float32 mantiene la precisión de un escáner georreferenciado.** En un millón de
 metros *float32 está espaciando es seis centímetros. Un punto es *`origin + position`. Cada axial cuyo
*median mentiras de punto finito 8,192 o más de cero (*`POINT_ORIGIN_THRESHOLD`) es offset por aquel
*median, redondeado a una unidad entera; cada otro eje por cero. El *median está leído de un incluso zancada
de como máximo 4,096 de cada punto finito (*`POINT_ORIGIN_SUBSAMPLE`), no del *bounds, así que un regreso
perdido en el cero no puede estirar el origen del escáner, y  depende en el escáner sólo, nunca en el
presupuesto. Un escáner cercano el cero de su marco tiene un origen de cero y ningún bit 2, así que su *buffer está puesto fuera
como  era antes del origen existió; un lector que no sabe mordió 2 residuos un *buffer aquello lo
tiene, más que dibujarlo en el lugar equivocado. Las #sello no son movidas: un *cuboid o *polyline estancias en
el marco del escáner, y el espectador resta el origen, en pliega, sólo de qué  entrega el *GPU.

**Una muestra descodificada es *cached por *workspace, y un escáner está descodificado una vez cualquier cosa el presupuesto.** La
primera petición para un escáner descodifica el escáner entero a su zancada-1 muestra, el cual está mantenido en el abierto
*workspace  *`point_samples` *cache bajo la ventaja  *`content_hash` y *`MAX_POINT_CLOUD_POINTS`;
cada presupuesto está adelgazado de él (*`thinned` en *`visionset.kernel.domain`) y mantenido bajo el *hash
y que presupuesto. Cada punto está codificado en su propio y el origen depende en el escáner sólo, así que una
muestra adelgazada es byte  para byte qué muestreo el escáner en aquellas respuestas de presupuesto. El contenido que dirige
es qué mantiene una entrada de ir *stale: otros bytes tienen otro *hash, así que una entrada es sólo nunca
servido para los bytes  estuvo descodificado de. El *cache controles como máximo 128 *MiB de muestras y cae el
menos recientemente utilizado primero; una muestra más grande que aquello está servido y no mantenido, así que un escáner cuya muestra
entera pasa el atado (aproximadamente siete millones de puntos con ambos campos) está descodificado otra vez para un
presupuesto no todavía pidió. Peticiones concurrentes para uno *uncached el escáner comparte uno descodifica, cualquier cosa
sus presupuestos, y como máximo dos escáners están descodificados inmediatamente a través del *workspace; una negativa está criada
a cada petición de esperar y no mantenido. En 19 bytes un punto con ambos campos, una muestra es aproximadamente
9.5 MB en el *default presupuesto y 38 MB como máximo. La respuesta está aguantada en memoria también:
*`PointSample.encode()` une las secciones a uno nuevo *buffer en cada petición, *cached o no, así que
cada petición en vuelo aguanta uno más copia de su muestra.

**Un descodificar controles una copia de las columnas  lee.** Dato de punto binario está leído en acotado *chunks
y cada cual el campo querido reunido a su columna propia, nunca la totalidad de filas cruda junto a ellos; una
coordenada mantiene el ancho la lima almacenó él en. Un escáner sin coordenadanofinita no es
copiada otra vez, y uno con algunos está filtrado una columna a la vez.

## Coste medido

En el [grabado *baseline](performance.md#the-recorded-baseline), *ingest descodificado, *hashed y
*thumbnailed un 640*x480 *JPEG en aproximadamente 13 *ms, piso de 500 a 5,000 imágenes (65 *s para 5,000), y
almacenó aproximadamente 1.1 tiempo los bytes de fuente. Un 120,000-señalar binario *PCD el escáner cuesta aproximadamente 79 *ms a
*ingest (aproximadamente 46 *ms en un más tardío *re-corrido), y un frío *`points()` muestra de él en el *default presupuesto aproximadamente 13 *ms (0.3 *ms una vez
*cached). En el otro fin, [un escáner solo en el 10,000,000-señalar *cap](performance.md#large-scans)
tomó aproximadamente 2.8 *s a *ingest y 1.3 *s para un frío *default muestra, y una muestra de espectador de él *peaked sobre
 429 *MiB de memoria residente, por encima del barrio de un *gigabyte la nota del tapón describe para las
coordenadas sólo. Los límites encima son negativas; un encima-encabezamiento de límite está rechazado en bajo un
milisegundo antes de cualquier punto está leído. Aquellos *timings es medidas encima una máquina, y
[actuación.*md](performance.md#not-tested) Listas las medidas y formas nadie ha medido.

## Vídeo: el navegador, y un descodificador de sistema opcional

Esta página utilizó para describir un segundo puerto aquí, *`VideoProcessor`, reculado por un adaptador que peló
fuera a *ffmpeg y *streamed extraído *PNG marcos atrás. Aquel puerto está ido. Un cliente puede todavía *demux
y descodificar un clip en la máquina  sienta encima y poste el *JPEG marcos  produjo a través de la
sesión *`VideoImportService` dirige. Un servidor-lado *ingest es la segunda puerta: el *kernel
*`VideoDecoder` puerto, implementó sólo por un adaptador que carreras el sistema  *FFmpeg 6.1 o más nuevo como
*subprocess, encontrado en *`PATH` o a través de *`VISIONSET_FFMPEG` y *`VISIONSET_FFPROBE`, nunca *bundled o
instalado por *VisionSet.  Alimenta la misma sesión, y su complexión descodificadora está grabada como el
*`materializer`; ve [Servidor-vídeo de lado *ingest](ingest.md#server-side-video-ingest) y
[el *decision](architecture/decisions/a-server-decoder-is-an-optional-system-program.md). Ve [*ingest.*md](ingest.md) Para aquella sesión y [fuentes.*md](sources.md) Para qué una fuente
de vídeo récords sobre el cliente que produjo sus marcos.

Las razones un puerto de vídeo dedicado existió es todavía cierto del código que reemplazó él - un
descodificador aquello busca necesita un clip direccionable más que una corriente, y la verja de muestreo, la
rotación que maneja y la escala que redondea todo tuvo que ser clavado a algún lugar para dos lecturas
independientes de un clip para acordar en una cuenta de marco. El envase de navegador les cumple por *porting esto
*kernel  aritmética de verja propia a través de la frontera de lengua más que *re-derivándolo.

## Todo en esta página ahora tiene una visita

Dos cosas utilizaron para ser listados aquí como no construidos todavía, y tampoco es. *`Source` Salió la lista
con inscripción, el cual graba lo que un cliente  descodificador leído de un clip y la póliza
de extracción escogida para él, construido en *`VideoMetadata` exactamente tan anticipado - ver
[fuentes.*md](sources.md). El *`Asset` los campos salieron él con [*ingest](ingest.md): qué unos informes
de sonda está almacenado como *`asset.format`, y un marco de vídeo  ordinal y *timestamp tierra en la ventaja
como *`frame_index`/*`frame_timestamp` junto a la fuente  estuvo cortado de - ahora puesto en
*`VideoImportService.commit`, una vez cada marco una sesión espera ha llegado, más que en
tiempo de extracción.

El *thumbnail escribe lo salió demasiado. *`thumbnail()` Manos únicas quietas atrás que almacenan bytes les no
es el trabajo del puerto - pero aquellos bytes van al *blob la tienda como cada marco está escenificada, y el *hash
tierras en *`asset.thumbnail_hash`. El *cache-clave-no-regla de identidad encima es lo que aquella columna está
construida encima, y *`IngestService.backfill_thumbnails` es cómo una ventaja que *predates lo, o uno cuyo
preestreno  no *render, coge cogido arriba. Ve [*ingest.*md](ingest.md).

*`ImageProcessor` se apellida de dos sitios en este proceso ahora, *`IngestService` y
*`VideoImportService`, y ambos están nombrados encima - nunca de una ruta, una CLI orden o un *MCP
herramienta directamente, así que descodificación uno más amable de los bytes se ha quedado un cambio a un servicio, no al
portuario o a lo que llamadas él.
