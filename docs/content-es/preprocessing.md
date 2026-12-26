# *Pre-Procesando

Uso un *pre-procesando receta a *resize exportó imágenes o crear aumentó variantes de
entrenar imágenes. Salvar la receta en el proyecto, entonces seleccionar él por nombrar cuándo exportando
una emisión. Esto aplica la receta a las limas de exportación y preserva la emisión manifiesta.

```python
from visionset.kernel.domain import AugmentOp, AugmentStep, RecipeSpec, ResizeStep, ResizeStrategy
from visionset.kernel.services import PreprocessingRecipeService, ReleaseService
from visionset.preprocessing.registry import drivers

spec = RecipeSpec(
    target="yolo11",
    steps=(
        ResizeStep(strategy=ResizeStrategy.LETTERBOX, width=640, height=640),
        AugmentStep(op=AugmentOp.HFLIP),
        AugmentStep(op=AugmentOp.BRIGHTNESS_CONTRAST, amount=0.2),
    ),
    variants_per_asset=2,
)
recipe = PreprocessingRecipeService(workspace).create(project.id, "yolo-640", spec)
ReleaseService(workspace).export(
    release.id,
    exporter,
    dest,
    target=target,
    recipe=recipe.spec,
    recipe_name=recipe.name,
    drivers=drivers(),
)
```

## Una receta es un valor

*`RecipeSpec` Es lo que una exportación *snapshots: los pasos, en orden, y cuántos aumentaron variantes
cada imagen de formación coge. *`PreprocessingRecipe` Envuelve uno bajo un nombre así que un proyecto puede listar y
editarlo. Los dos son intencionadamente separados, porque **una exportación mantiene el *spec por valor**:
editando o eliminando una receta después de una exportación cambia nada sobre aquella exportación, y el informe
de exportación lleva el *spec lo corrió con, su *hash, y la versión de Almohada que produjo los bytes.

 hay no estatal en una receta y no *`allowed_actions` vocabulario. Nada depende en el valor
almacenado una vez una exportación ha corrido, así que cada operación es siempre ofrecida y cada escribir es
incondicional - el recurso aquí que un *schema el protocolo de revisión del borrador no aplica a.

*`recipe_hash(spec)` Es *`sha256` sobre el *spec  bytes canónicos, el mismo *encoder y digerir el
manifestar usos, así que dos exportaciones que llevan el mismo *spec llevar el mismo *hash cualquier cosa ordena los
campos estuvieron escritos en.

## Qué exportaciones corrieron una receta

Cada receta unos regresos de superficie lleva *`used_by`: cuántos tuvo éxito las exportaciones lo corrieron
(*`export_count`), y el más nuevos uno es *`release_id`, *`release_tag`, *`target` y *`format` -
*`target` es *null para una exportación que nombró un formato más que un objetivo. *`used_by` Es *null cuándo
ninguna exportación lo corrió. *`PreprocessingRecipeService.usage(project_id)` Lo lee una vez para el proyecto
entero, del *workspace está tenido éxito *`export.release` trabajos y las emisiones del proyecto, así que
su coste no crece con el número de recetas listó.

La relación existe sólo en el lado de trabajo, y  está **emparejado por nombre**: la receta del trabajo
*snapshot mantiene el nombre la receta tuvo cuándo la exportación estuvo pedida, y nada más
lo identifica. Tres consecuencias siguen, y todo tres es por diseño:

- Una receta rebautizada deja las exportaciones  corrió bajo su nombre viejo detrás;
- una receta nueva creada bajo el nombre de una receta eliminada hereda que las exportaciones de la receta;
- una receta está utilizada por cada *exportación* tenida éxito de uno de las emisiones del proyecto que lo aplicó,
  *whichever la puerta lo corrió: *`POST /releases/{id}/export` *queues un *`export.release` trabajo, y el CLI
  *`export` y *MCP  *`export_release`, los cuales corren *inline, récord cada cual exporta tan uno tal fila de
  su propio (ve [de fondo *jobs](background-jobs.md#inline-exports)). Un fallado, exportación anulada
  o rechazada no cuenta.

## La gramática

| Campos | de paso | Qué él  |
| --- | --- | --- |
| *`resize` | *`strategy` (*`letterbox`, *`stretch`, *`fill` o *`center_crop`), *`width`, *`height` (32 a 8192), *`pad_value` (0 a 255, *default 114) | Cada imagen exportada, base y variante, tierras en *`width × height`. *`stretch` Balanza cada eje en su propio; *`letterbox` mantiene el aspecto, balanza a apto, y acolcha el resto con *`pad_value` - el gris *YOLO entrenadores *letterbox con ellos. *`fill` Mantiene el aspecto, balanza por *`max(W'/W, H'/H)` así que la imagen cubre la tela, y cosechas el desbordamiento, centró. *`center_crop`  No escala:  corta un centrado *`width × height` ventana fuera de la fuente, y tampones con *`pad_value` a lo largo de un eje donde la fuente es más pequeña que la ventana. El dos *cropping las estrategias pueden cortar #sello abajo o fuera - ver [*Cropping](#cropping-what-survives-the-cut). |
| *`augment` | *`op` (Uno el [*registry](#the-augmentation-registry) controles), *`amount` (encima 0 y como máximo 0.5, *default 0.2), *`version` (*default 1), *`params` (*default ninguno) | Uno *augmentation aplicado cuándo generando variantes. *`amount` *bounds El brillo y factores de contraste y significa nada al otros. *`version` Nombres qué [registrados *version](#the-augmentation-registry) del *op carreras, y *`params` controles los parámetros que la versión declara allende *`amount` - *`rotate`  *`max_degrees` (0.01 a 45, *default 15), cada más tardío *op  propio (ve la mesa de parámetro del registro), y ninguno para *`hflip`, *`brightness_contrast`, *`rot90`, *`vflip` o *`grayscale`. Un parámetro dejó fuera toma su declarado *default, pero no es escrito al paso, así que un paso
que hojas él fuera y uno aquello deletrea el *default fuera de *hash como dos recetas. El ente de RESTO, *MCP  herramientas de receta y el CLI  *`--spec FILE` aceptar y validar ambos, y cada superficie está leída-posterior lleva ambos, así que una receta escrita con ellos lee atrás como  estuvo escrito. La CLI forma de bandera escribe versión 1 sin *params. |

Cross-reglas de campo, rechazados con la regla nombró: como máximo uno *`resize` paso, y  viene primero;
cada *`op` como máximo una vez; *`coarse_dropout` después de *`rotate`, *`translate`, *`zoom`, *`shear`,
*`random_crop`, *`random_resized_crop`, *`object_safe_crop` y *`perspective` cuándo unos controles de receta él con cualquier de ellos, porque lo que unos escondrijos
de agujero está juzgado una vez y un corte más tardío podría cortar fuera la parte dejó asomar; *`object_safe_crop`
antes de cada paso que movimientos una #sello - cada *op pero el fotométrico unos - porque  escoge su
ventana de las #sello donde el *resize les dejó; *`mosaic` primero entre el *`augment` pasos, siguió
sólo por pasos que movimiento ninguna #sello o por *`coarse_dropout`, porque  compone las imágenes donde
el *resize les dejó, y un holding de receta  toma no *`balance`; un *`augment` el paso necesita *`variants_per_asset` de al menos 1; y
*`variants_per_asset` (0 a 8) necesita al menos uno *`augment` paso. *`target` Récords las pistas de qué objetivo
de exportación la receta estuvo escrita de y es informativo - nada lo resuelve, y una
receta aplica a cualquier exportación. *`balance` Es opcional y planea cuántas variantes cada imagen
de formación coge en cambio - ver [Equilibrando *classes](#balancing-classes).

Un paso  *`version` tiene que ser uno los controles de registro para su *`op`, y cada tono en *`params` tiene que ser
un parámetro que la versión declara, de su tipo declarado y dentro de su gama; *`amount` es el campo propio del
paso y nunca un miembro de *`params`. Cada cual está rechazado con la razón nombró. *`version`
Y *`params` queda fuera de un almacenado o *hashed paso mientras  aguantan sus valores de legado -
versión 1, ningún *params - así que una receta escrita antes de que  existieron mantiene sus bytes canónicos y su
*`recipe_hash`, y así que  uno aquello deletrea *`"version": 1` fuera.

Las pistas provienen el objetivo: *`GET /export-targets`, *`visionset target list` y
*`list_export_targets` llevar *`recommended_size`, *`recommended_strategy`, *`trainer_resizes` y
*`augmentation_common` para cada, y una superficie *preselects de ellos. Cada *YOLO objetivo *resizes en
su propio, tan *pre-*resizing es una elección aproximadamente medida de archivo y cargando velocidad más que un
requisito.

## El *augmentation registro

Qué un *augmentation *es* está declarado una vez, en *`AUGMENT_OPERATIONS` (*`augment_operations()` listas
él en su orden estable: por *op, entonces versión), y nunca inferido del código que lo corre. Cada
*`AugmentOperation` es uno *`(op, version)` y declara:

| Campo | Qué  dice |
| --- | --- |
| *`parameters` | Cada parámetro el paso lleva, con su tipo (*`float`, *`int` o *`bool`), *default y gama. *`inert` Marca uno el paso valida pero la operación nunca lee: la operación es todavía aplicada, y *`recipe operations` huellas tal parámetro como "ningún efecto en esta operación". |
| *`family` | *`spatial` (Píxeles de movimientos, y tan #sello) o *`photometric` (píxel de cambios valora único). |
| *`modalities` | Lo que la operación puede correr encima. *`image` Sólo; un escáner está rechazado. |
| *`geometries` | Qué  puede transformar - leído de *`AUGMENT_GEOMETRIES`, la mesa la geometría transforma residuos por, nunca reafirmó. |
| *`tasks` | Las tareas de entrenador  puede servir. Una tarea no listada es *unsupported, no asumido. |
| *`semantics` | Qué  hace al significado de una #sello: *`preserves`, *`mirrors` (una clase nombrada para un lado ahora nombra el otro), *`reorients` (una clase ligó a arriba o abajo no puede sobrevivir), *`recolors` (una clase definida por su color no puede sobrevivir), *`occludes` (la parte de qué unas portadas de #sello puede ser escondida) o *`obscures` (una imagen-clase de nivel que nombra los tiempos o la visibilidad ya no pueden ser ciertos). |
| *`loss` | *`lossless` (Nunca corta una #sello  apoya) o *`lossy` (pide el mismo consentimiento explícito un *cropping *resize ). |
| *`drivers` | El construido-en #motor que lo aplica. |
| *`preview` | Si un preestreno  *`showcase` puede asomar él en su fuerza declarada. *`mosaic` Puede no:  compone otras imágenes de una emisión. |
| *`reads_donors` | Si  compone otras imágenes de tren de la emisión, sus donantes, así como la base. Único *`mosaic` hace; ve [Componiendo cuatro *images](#composing-four-images-what-survives-the-tiles). |
| *`reads_labels` | Si  escoge su sorteo de las #sello de la imagen así como la semilla. Único *`object_safe_crop` hace; ve [Escogiendo la ventana del *labels](#choosing-the-window-from-the-labels). |
| *`depth` | Qué  hace al mapa de profundidad de una imagen: *`unchanged`, *`resampled` más cercano-vecino con el cuadro, o *`dropped` de sus variantes. Leído de *`AUGMENT_DEPTH`; ve [mapas de Profundidad a través de un *recipe](#depth-maps-through-a-recipe). |

| *op | La versión | familiar | *`amount` | *semantics | tareas | de pérdida |
| --- | --- | --- | --- | --- | --- | --- |
| *`hflip` | 1 | espejos | inertes | espaciales | *lossless | detecta, segmento, clasifica, *obb, semántico |
| *`brightness_contrast` | 1 | fotométrico | *bounds ambos factores | preserva | *lossless | detecta, segmento, clasifica, pose, *obb, semántico |
| *`rot90` | 1 | espacial | inerte | reorienta | *lossless | detecta, segmento, clasifica, *obb, semántico |
| *`vflip` | 1 | espejos | inertes | espaciales | *lossless | detecta, segmento, clasifica, *obb, semántico |
| *`rotate` | 1 | espacial | inerte; *`max_degrees` *bounds el ángulo | reorienta | disipado | detecta, segmento, clasifica, *obb, semántico |
| *`rotate` | 2 | espacial | inerte; *`max_degrees` *bounds el ángulo, *`fill` colores las esquinas | reorienta | disipadas | detecta, segmento, clasifica, *obb, semántico |
| *`hue_saturation` | 1 | fotométrico | inerte | *recolors | *lossless | detecta, segmento, clasifica, pose, *obb, semántico |
| *`gamma` | 1 | #coto | inertes | fotométricas | *lossless | detecta, segmento, clasifica, pose, *obb, semántico |
| *`grayscale` | 1 | fotométrico | inerte | *recolors | *lossless | detecta, segmento, clasifica, pose, *obb, semántico |
| *`channel_shift` | 1 | fotométrico | inerte | *recolors | *lossless | detecta, segmento, clasifica, pose, *obb, semántico |
| *`autocontrast` | 1 | #coto | inertes | fotométricas | *lossless | detecta, segmento, clasifica, pose, *obb, semántico |
| *`gaussian_blur` | 1 | #coto | inertes | fotométricas | *lossless | detecta, segmento, clasifica, pose, *obb, semántico |
| *`motion_blur` | 1 | #coto | inertes | fotométricas | *lossless | detecta, segmento, clasifica, pose, *obb, semántico |
| *`noise` | 1 | #coto | inertes | fotométricas | *lossless | detecta, segmento, clasifica, pose, *obb, semántico |
| *`jpeg` | 1 | #coto | inertes | fotométricas | *lossless | detecta, segmento, clasifica, pose, *obb, semántico |
| *`downscale` | 1 | #coto | inertes | fotométricas | *lossless | detecta, segmento, clasifica, pose, *obb, semántico |
| *`coarse_dropout` | 1 | fotométrico | inerte | *occludes | disipado | detecta, pose, *obb |
| *`shadow` | 1 | #coto | inertes | fotométricas | *lossless | detecta, segmento, clasifica, pose, *obb, semántico |
| *`vignette` | 1 | #coto | inertes | fotométricas | *lossless | detecta, segmento, clasifica, pose, *obb, semántico |
| *`translate` | 1 | #coto | inertes | espaciales | disipadas | detecta, segmento, clasifica, pose, *obb, semántico |
| *`zoom` | 1 | #coto | inertes | espaciales | disipadas | detecta, segmento, clasifica, pose, *obb, semántico |
| *`shear` | 1 | #coto | inertes | espaciales | disipadas | detecta, segmento, clasifica, pose, *obb, semántico |
| *`random_crop` | 1 | #coto | inertes | espaciales | disipadas | detecta, segmento, pose, *obb, semántico |
| *`random_resized_crop` | 1 | #coto | inertes | espaciales | disipadas | detecta, segmento, pose, *obb, semántico |
| *`object_safe_crop` | 1 | #coto | inertes | espaciales | disipadas | detecta, segmento, pose, *obb, semántico |
| *`mosaic` | 1 | #coto | inertes | espaciales | disipadas | detectar |
| *`fog` | 1 | fotométrico | inerte | oculta | *lossless | detecta, segmento, clasifica, pose, *obb, semántico |
| *`perspective` | 1 | #coto | inertes | espaciales | segmento | disipado, clasifica, pose, semántico |
| *`chromatic_aberration` | 1 | #coto | inertes | fotométricas | *lossless | detecta, segmento, clasifica, pose, *obb, semántico |

Los parámetros *`rotate` y cada *op después de que  declara, cada uno en *`params`, cada sorteo acotado por ellos:

| *op | Parámetro (*default, gama) | Qué cada sorteos de variante |
| --- | --- | --- |
| *`rotate` *v1 | *`max_degrees` (15, 0.01 a 45 grados) | Un ángulo en *`[-max_degrees, max_degrees]`, nunca 0, sobre el centro; el *bare las esquinas son negras. |
| *`rotate` *v2 | *`max_degrees` (15, 0.01 a 45 grados), *`fill` (0, 0 a 255) | Como versión 1, con el *bare las esquinas llenaron con el grises *`fill`. |
| *`hue_saturation` | *`max_hue` (10, 0 a 180 grados), *`max_saturation` (0.3, 0 a 0.9) | Un *hue turno en *`[-max_hue, max_hue]` grados, entonces un factor de saturación en *`[1 - max_saturation, 1 + max_saturation]`. |
| *`gamma` | *`max_gamma` (1.5, 1.01 a 3) | Un *gamma registro-uniforme en *`[1 / max_gamma, max_gamma]`, aplicado a cada canal de color - una curva de exposición. |
| *`grayscale` | Ninguno | Nada: cada variante pierde su color, mantenido como tres canales iguales. |
| *`channel_shift` | *`max_shift` (0.1, 0.01 a 0.5) | Tres beneficios, rojo, verde y azul, cada cual en *`[1 - max_shift, 1 + max_shift]` - un errordesaldo blanco. |
| *`autocontrast` | *`cutoff` (1, 0 a 20 por ciento) | Nada: el más oscuro y más ligero *`cutoff` el porcentaje es *clipped y los tonos extendieron a la gama llena, manteniendo *hue. Almohada  *`ImageOps.autocontrast`; histograma *equalization y *CLAHE no es ofrecido. |
| *`gaussian_blur` | *`max_radius` (2, 0.1 a 10 píxeles) | Un radio Gaussiano en *`(0, max_radius]` píxeles. |
| *`motion_blur` | *`max_length` (9, 3 a 63 píxeles) | Un *smear #periodo en *`[3, max_length]` píxeles y un eje, horizontal o vertical; diagonal *smears no es ofrecido. |
| *`noise` | *`max_sigma` (10, 0.5 a 50 niveles grises) | Una desviación estándar en *`(0, max_sigma]` y un 32-mordió clave las muestras de ruido están derivadas de, independientemente por canal. |
| *`jpeg` | *`min_quality` (30, 5 a 95) | Un *JPEG calidad en *`[min_quality, 95]`. |
| *`downscale` | *`min_scale` (0.5, 0.1 a 0.9) | Un factor en *`[min_scale, 1)`: el cuadro está encogido por él y *scaled atrás a su medida propia. |
| *`coarse_dropout` | *`holes` (4, 1 a 8), *`max_size` (0.2, 0.02 a 0.5), *`fill` (0, 0 a 255) | *`holes` rectángulos, cada lado en *`(0, max_size]` del cuadro es, colocado *anywhere encima lo y llenado con el gris *`fill`.  Pueden *overlap. |
| *`shadow` | *`max_strength` (0.5, 0.05 a 0.8) | Un oscurecimiento en *`(0, max_strength]` en un lado del marco, apagándose *linearly a ninguno en el otro, a lo largo de una dirección dibujada de un turno lleno. |
| *`vignette` | *`max_strength` (0.4, 0.01 a 0.8) | Un oscurecimiento en *`(0, max_strength]` aquello crece de nada en el centro a su acción llena en los bordes, a lo largo de un radiales *falloff la almohada computa en enteros. Nada más está dibujado, y #ninguno movimientos de #sello. |
| *`translate` | *`max_translate` (0.1, 0.01 a 0.5), *`fill` (0, 0 a 255) | Una acción del ancho y una acción de la cota, cada cual en *`[-max_translate, max_translate]`, redondeado a píxeles enteros; la tela el cuadro deja *bare está llenado con el gris *`fill`. |
| *`zoom` | *`max_zoom` (0.2, 0.01 a 0.5), *`fill` (0, 0 a 255) | Un factor en *`[1 - max_zoom, 1 + max_zoom]`, nunca 1, sobre el centro: encima 1 cosechas los bordes fuera, abajo 1 les acolcha con *`fill`. |
| *`shear` | *`max_shear` (10, 0.01 a 30 grados), *`fill` (0, 0 a 255) | Un ángulo en *`[-max_shear, max_shear]`, nunca 0, y un eje, horizontal o vertical, sobre el centro; el *bare las esquinas están llenadas con *`fill`. |
| *`random_crop` | *`min_size` (0.6, 0.1 a 0.95) | Una ventana cuyo ancho y la cota son la misma acción del cuadro es, en *`[min_size, 1)`, colocado *anywhere encima lo. La variante es la ventana   medida. |
| *`random_resized_crop` | *`min_area` (0.5, 0.1 a 0.95), *`max_aspect` (1.33, 1 a 2) | Una ventana que cubre una acción del área en *`[min_area, 1)`, su ancho-a-registro de proporción de la cota-uniforme en *`[1 / max_aspect, max_aspect]` pariente al cuadro  propio, *scaled atrás a la medida del cuadro. Una ventana que  no cabido está dibujado otra vez, como máximo 10 tiempo; después que la ventana de la primera área en la proporción propia del cuadro está mantenida, centrado, y el sorteo dice *`fallback`. |
| *`object_safe_crop` | *`min_size` (0.6, 0.1 a 0.95) | Una ventana cuyo ancho y la cota son la misma acción del cuadro es, en *`[min_size, 1)`, y uno de los objetos de la imagen, colocados *anywhere que controles el objeto  *bounding totalidad de caja. Una ventana demasiado pequeño para el objeto dibujado con  está dibujado otra vez, como máximo 10 tiempo; después que el primero está ensanchado para aguantar el primer objeto, centró encima lo, y el sorteo dice *`fallback: widened`. Una imagen sin objetos mantiene la primera ventana, centrado, y el sorteo dice *`fallback: no_objects`. La variante es la ventana   medida. |
| *`mosaic` | *`min_visible` (0.25, encima 0 a 1) | Un centro en la mitad media de cada eje, el cual corta la tela a cuatro azulejos; la base y tres donantes, uno a un azulejo en un orden dibujado de la misma corriente; y de cada fuente la ventana que portadas su azulejo. Una caja mantiene al menos *`min_visible` de su área en su azulejo o está caído. Ve [Componiendo cuatro *images](#composing-four-images-what-survives-the-tiles). |
| *`fog` | *`max_density` (0.3, 0.01 a 0.7) | Una densidad en *`(0, max_density]`: cada píxel es *blended hacia una calima gris ligera uniforme, nivel 200 de 255, por aquella acción. |
| *`perspective` | *`max_distortion` (0.08, 0.01 a 0.25 del lado corto), *`fill` (0, 0 a 255) | Un offset para cada de las cuatro esquinas, sus dos componentes cada en *`[-max_distortion, max_distortion]` del lado corto del cuadro y estirado en al círculo de aquel radio cuándo  aterriza exterior lo; el cuadro es *warped por el *projective el mapa que toma sus esquinas al movidos unos, en una tela de su medida propia, el *bare la tela llenada con *`fill`. |
| *`chromatic_aberration` | *`max_shift` (0.002, 0.0005 a 0.005 del ancho) | Una acción del ancho en *`(0, max_shift]`, nunca más de 2 píxeles, y una dirección dibujada de un turno lleno: el canal rojo mueve que lejos a lo largo de él, el canal azul tan lejos la otra manera, y estancias verdes - color lateral *fringing. Ve [canales de color Emotivo *apart](#moving-colour-channels-apart). |

Todo veintiocho corrido en imágenes y está aplicado por el construido-en #motor de Almohada; todo pero *`mosaic` puede ser *previewed. *`pose` Es
ausente de los espejos y turnos porque ningún *keypoint la geometría todavía dice qué punto acaece cuál
bajo un espejo, y los turnos estuvieron registrados antes de aquella cuestión estuvo separada de él; un movimiento,
un zum, un *shear, las cosechas y un urdimbre de perspectiva ni espejo ni *re-axial el marco, así que cada
*keypoint mantiene su identidad y ellos sirven *`pose`. *`classify` Es ausente de las cosechas, porque una
ventana puede dejar fuera lo que una imagen-nombres de clase del nivel. *`detect` Y *`obb` es ausente de
*`perspective`, el cual rechaza ambas clases de cajas. *`depth` Es ausente de todo de ellos porque ninguna #sello el sistema lleva es un
mapa de profundidad y ningún objetivo entrena la tarea; qué un *op hace al mapa de profundidad de una imagen es su *`depth` regla. Diez *ops es *`lossy`: *`rotate`, de quién giró la tela ya no cubre las esquinas de
la fuente, así que una #sello cercana un borde puede ser cortado abajo o fuera - ver
[*Rotating: qué sobrevive el *turn](#rotating-what-survives-the-turn) - *`coarse_dropout`,
cuyos agujeros pueden esconder un pasado de #sello que mantiene - ver [Escondiendo: qué sobrevive el *holes](#hiding-what-survives-the-holes) - y
*`translate`, *`zoom`, *`shear`, *`random_crop`, *`random_resized_crop` y *`object_safe_crop`, cuyo mapa puede llevar parte del
 cuadro de la tela - ver [Emotivo, *zooming, cizallamiento y *cropping](#moving-zooming-shearing-and-cropping-what-survives-the-map) -
*`mosaic`, cuyos azulejos cortados cada fuente - ver [Componiendo cuatro *images](#composing-four-images-what-survives-the-tiles) -
y *`perspective`, cuyo urdimbre puede llevar una esquina del cuadro de la tela - ver
[*Warping el *perspective](#warping-the-perspective-what-survives-the-projective-map).
*`fog` Es *`lossless` y corta nada, pero  es el  *op aquello pide el mismo consentimiento sobre una
imagen-etiqueta de nivel - ver [Cambiando píxel *values](#changing-pixel-values-colour-tone-and-camera). Una versión registrada nunca es cambió: un diferente *default, el sorteo o el comportamiento es una
versión nueva  junto a él, así que una receta almacenada mantiene significar qué  significó. *`modalities`, *`geometries`,
*`tasks`, *`loss` y *`drivers` es lo que el [compatibilidad *resolver](#which-step-serves-which-label)
residuos una exportación por. Ve
[Un *augmentation es un registró *version](architecture/decisions/an-augmentation-is-a-registered-version.md)
para la regla y por qué  aguanta.

Cada superficie publica el registro como el *kernel *serializes lo, una fila por *`(op, version)` con
cada campo encima: *`GET /augmentation-operations`, *`visionset recipe operations` (*`--json` para el
documento) y el *MCP herramienta *`list_augmentation_operations`.  Es una hacienda  de la complexión, no de un
proyecto, y juzga nada; si una receta atropella las #sello de una emisión es el
[receta *assessment](#which-step-serves-which-label)  respuesta.

## Qué paso sirve qué #sello

Antes de una exportación transforma cualquier cosa, *`resolve_augmentation(recipe, carried, target_tasks=,
installed_step_kinds=)` jueces cada paso de la receta contra cada *`(class, geometry,
modality)` la exportación entregaría su *plugin, y contesta uno *`StepCompatibility` por par:
*`supported`, *`conditional` ( corre y pierde etiqueta las cuentas de informe de la exportación y portada de
mosto del consentimiento) o *`refused`, con cada razón que aplica y un mensajedeuna frases. *Pre-Vuelo
(*`check_export`, *`require_export_consent`) y la exportación él lo computa la misma manera, de
las mismas entradas, y *`ReleaseService.recipe_compatibility` lo regresa a un *SDK visita sin
rechazar cualquier cosa. Nada para en el primer problema: una emisión mixta coge una entrada  para cada
clase y geometría que falla, así que una negativa nombra todo de ellos.

*`ReleaseService.assess_recipe(release_id, exporter, recipe, target=, drivers=)` Respuestas la misma
 cuestión para un borrador, salvado o no, y nunca cria para la receta. Su
*`RecipeAssessment` controles la resolución, el objetivo  es para, y exactamente uno de *`counts` o
*`refusal`. *`refusal` Es el código y mensaje una exportación de la receta con *`allow_lossy` rechazaría
 él con, cogido del mismo transformar *pre-vuelo y carrera de exportación y del formato
él. El consentimiento no es separar de él: sin *`allow_lossy`, un formato disipado o un *cropping *resize está
rechazado para la pérdida primero, y el informe de compatibilidad dice si  será. *`counts` Es
lo que la exportación escribe, contó la manera la exportación les cuenta: el formato está entregado lo que  la
exportación lo entregaría y corrido a un directorio de arañazo, leyendo un estanddeun píxeles-en para cada
imagen, y cada imagen  lee está grabado. Tan *`source_files` y *`augmented_files` es las
imágenes el formato lee - *`classification-dir` hojas fuera de un *untagged cuadro, y *`mot` y
*`cvat-video` escribe sólo los marcos de una secuencia seguida - y *`train_images`, *`val_images` y
*`test_images` es aquellas limas por pliegue (*null sin una ruptura). *`dropped_labels` Y
*`clipped_labels` es lo que un *cropping *resize cortes fuera o abajo. Un formato que residuos el diseño
 está entregado, como una exportación de pose junto a cajas, está informado como la exportación lo criaría. Una
emisión desconocida o un averiado manifiesta todavía cria. La evaluación transforma la totalidad manifiesta
y corre el formato encima lo, así que su resultado es [*cached](#the-assessment-cache): un repetir de la misma
 emisión y la receta no corre el formato otra vez.

Qué la exportación lleva es *`carried_by(manifest, folds)` sobre el manifestar la exportación entrega su
*plugin - después de que el formato y el objetivo lo han angostado, así que una #sello las gotas de exportación nunca es
juzgó. Un *resize cumple cada #sello; un *augmentation cumple las #sello del pliegue de tren sólo,
porque no otro pliegue está aumentado, y una emisión sin una ruptura está juzgada contra cada #sello
y rechazado *`requires_split` además.

**Falla cerrado.** Un paso se mantiene para una #sello sólo dónde el registro lo declara: el *op
*`modalities`, *`geometries` y *`tasks` para un *augmentation, *`RESIZE_GEOMETRIES` para un *resize.
Cualquier cosa más está rechazada, *`unknown_combination` cuándo nada nombres más concretos por qué. Aquello es una
hacienda  del *resolver más que algo una exportación cumple hoy: una receta no puede nombrar un
*unregistered versión, desde el *spec residuos un cuándo  está escrito, y cada #sello unos controles
de emisión es de una geometría las reglas de registro encima.  Es qué mantiene una clase añadió más tarde - el *gated filas
abajo - rechazados hasta que alguien lo declara.

**El objetivo es la exportación  es, nunca la receta es.** Una receta  *`target` récords únicos donde sus
pistas provinieron. La tarea pone juzgada es que del objetivo la exportación está dirigida a; una exportación
dirigió a un formato, o a un objetivo cuya familia no tiene ningún entrenador (su conjunto de tarea es vacío), está
juzgado en el formato sólo, sin constreñimiento de tarea. Una #sello sirve las tareas de su geometría
que el objetivo acepta - *`bbox` alimenta *`detect`, *`polygon` *`segment` y *`detect`, *`mask`
*`segment` y *`semantic`, *`obb` *`obb`, *`keypoints` *`pose`, *`classification_tag` *`classify` - y
una #sello que sirve ninguno de ellos está juzgado contra cada tarea del objetivo, desde entonces cuál
 alimenta no es algo la exportación puede decir. Tan *`hflip` sobre una caja se mantiene para un objetivo que
también entrena pose, y rechazado sobre su *keypoints.

| Veredicto de | código de la razón | Cuando |
| --- | --- | --- |
| *`modality_unsupported` | rechazó | El paso lee imágenes y la #sello, o una ventaja, es en un escáner. |
| *`geometry_unsupported` | Rechazó | El paso no puede transformar la geometría - la mesa en [Dónde la geometría *moves](#where-the-geometry-moves-and-where-the-pixels-do). |
| *`task_unsupported` | Rechazó | El objetivo entrena la #sello para una tarea el *op no declara. |
| *`semantics_unrepresentable` | Rechazó | El *op  el efecto semántico cambiaría lo que la #sello significa, y nada en el modelo de dato puede decir qué. |
| *`format_unsupported` | Rechazó | El paso compone imágenes - *`mosaic` - y el formato de la exportación no declara *`writes_composites`. El construido-en *`ultralytics`, *`coco` y *`voc` los formatos hacen. |
| *`driver_unavailable` | Rechazó | No la #motor instalada aplica la clase del paso, o ninguno está declarado para el *op. Juzgado sólo cuándo la visita entrega las #motor instaladas; la exportación siempre hace. |
| *`loss_requires_consent` | Condicional | El paso puede cortar una #sello abajo o fuera: un *`fill` o *`center_crop` *resize, o un *`lossy` *op - *`rotate`, *`translate`, *`zoom`, *`shear`, *`random_crop`, *`random_resized_crop`, *`mosaic`, o *`coarse_dropout`, el cual esconde más que cortes - sobre cualquier geometría  apoya pero *`classification_tag`. La pérdida está contada en el informe de compatibilidad y consentido a con *`allow_lossy`. |
| *`requires_split` | Rechazó | La receta aumenta y la emisión no tiene ninguna ruptura. |
| *`unknown_combination` | Rechazó | Nada declara la combinación apoyada. |

La matriz para cada registrado *op, juzgó encima uno etiqueta de cada amable - generado del
*resolver por *`scripts/export_augmentation_matrix.py`, y aguantado a él por una prueba. **Alimenta** es las
tareas una #sello de la clase puede ser entrenada para. Una celda es el veredicto  sin un objetivo, entonces lo que las tareas de un
objetivo añaden: "cuándo entrenado para la pose" rechaza la celda cuándo el objetivo entrena que #sello
para pose, y "bajo una formación de objetivo ..." Es el fallar-regla cerrada encima - una #sello de quién alimentó
tareas el objetivo entrena ninguno de está juzgado contra cada tarea  entrena. Un camino o una 3D #sello
alimenta nada, así que una pose de formación del objetivo o la profundidad rechaza un espacial *op encima lo. *`depth` Está
rechazado por cada *op, porque ningún *op lo declara y ninguna #sello lo alimenta.
*`panoptic` Es *gated: ninguna geometría lo lleva todavía, y cada *op lo rechaza hasta que uno  - con
*`semantics_unrepresentable` además dónde el *op  el efecto cambiaría lo que un segmento significa, un agujero.
*`text` Es una #sello llevada por una clase que designa una transcripción, dibujado como cajas, un *rotated caja
o un polígono:  está juzgado como la caja en la mesa, y sobre la geometría la clase está llevada por en
una receta. Un *op que espejos, reorienta o *occludes, o aquello puede cortar una región (cada disipado *op: traduce,
zum, *shear, las cosechas, mosaico, perspectiva, y un *`fill` o *`center_crop` *resize), está rechazado
*`semantics_unrepresentable` para él, porque cada cual deja la región válida y su transcripción
falsa; cada *op aquello mantiene cada totalidad de región está juzgada en cuanto a la región sencilla, y
*`allow_lossy` nunca impulsos la negativa. Operaciones fotométricas que oscuros (niebla, empaña, *downscale)
está dejado encima regiones de texto y puede hacer una región más duro de leer mientras su *legibility estancias de #sello
como anotó: *legibility es el *annotator  juicio, y un *augmentation  no *re-juzgarlo. Una visita cuyo formato escribe una
geometría *como* un *gated amable - las máscaras escritas como *panoptic segmentos - pases
*`judged_as={GeometryType.MASK: LabelKind.PANOPTIC}`, y cada paso de la receta, un *resize
incluyó, es entonces rechazado sobre aquellas #sello con las razones el *gated la fila publica, antes de que
cualquier cosa está escrita. El *resolver lo ofrece; qué formatos pasan  es el formato  es para declarar.

*<!-- augmentation-matrix:begin — generated by scripts/export_augmentation_matrix.py; do not edit -->
| La #sello | Alimenta | *`hflip` *v1 | *`brightness_contrast` *v1 | *`rot90` *v1 | *`vflip` *v1 | *`rotate` *v1 | *`rotate` *v2 | *`hue_saturation` *v1 | *`gamma` *v1 | *`grayscale` *v1 | *`channel_shift` *v1 | *`autocontrast` *v1 | *`gaussian_blur` *v1 | *`motion_blur` *v1 | *`noise` *v1 | *`jpeg` *v1 | *`downscale` *v1 | *`coarse_dropout` *v1 | *`shadow` *v1 | *`vignette` *v1 | *`translate` *v1 | *`zoom` *v1 | *`shear` *v1 | *`random_crop` *v1 | *`random_resized_crop` *v1 | *`object_safe_crop` *v1 | *`mosaic` *v1 | *`fog` *v1 | *`perspective` *v1 | *`chromatic_aberration` *v1 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Clasificación (*`classification_tag` encima imagen) | clasifica | apoyado; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` cuándo entrenado para clasificar; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando segmento o semántico o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | apoyo
*ed; *`task_unsupported` Bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` cuándo entrenado para clasificar; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` cuándo entrenado para clasificar; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` cuándo entrenado para clasificar; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` cuándo entrenado para clasificar; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando segmento o pose o *obb o semánticos o la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo un Formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y la formación detecta o *obb o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de clasificar y entrenando la profundidad o el texto_reconocen |
| *bbox (*`bbox` Encima imagen) | detecta | apoyado; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la pose o la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la pose o la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando segmento o clasificar o semántico o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | condicionales: `pérdida_*re
*quires_*consent`; `task_*unsupported` under a target training none of detect and training depth or text_recognize | conditional: `loss_Requiere_*consent`; `task_*unsupported` under a target training none of detect and training depth or text_recognize | conditional: `loss_requiere_*consent`; `task_*unsupported` under a target training none of detect and training classify or depth or text_recognize | conditional: `loss_requiere_*consent`; `task_*unsupported` under a target training none of detect and training classify or depth or text_recognize | conditional: `loss_requiere_*consent`; `task_*unsupported` under a target training none of detect and training classify or depth or text_recognize | conditional: `loss_requiere_*consent`; `task_*unsupported` under a target training none of detect and training segment or classify or pose or obb or semantic or depth or text_recognize | supported; `task_*unsupported` under a target training none of detect and training depth or text_recognize | refused: `geometry_*unsupported`; `task_*unsupported` when trained for detect; `task_*unsupported` under a target training none of detect and training obb or depth or text_recognize | supported; `task_*unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen |
| *obb (*`obb` Encima imagen) | *obb | apoyado; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la pose o la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la pose o la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando segmento o clasificar o semántico o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno
De *obb y entrenando la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y la formación clasifica o la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y la formación clasifica o la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y la formación clasifica o la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` cuándo entrenado para *obb; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando segmento o clasificar o pose o semántico o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` cuándo entrenado para *obb; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y la formación detecta o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de *obb y entrenando la profundidad o el texto_reconocen |
| Polígono (*`polygon` encima imagen) | detecta, el segmento | apoyado; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la pose o la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la pose o la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` cuándo entrenado para segmento; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o el segmento y la formación clasifican o semánticos o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la profundidad o el texto_reconocen | apoyados; `tarea_*unsup
*ported` under a target training none of detect or segment and training depth or text_recognize | conditional: `loss_Requiere_*consent`; `task_*unsupported` under a target training none of detect or segment and training depth or text_recognize | conditional: `loss_requiere_*consent`; `task_*unsupported` under a target training none of detect or segment and training depth or text_recognize | conditional: `loss_requiere_*consent`; `task_*unsupported` under a target training none of detect or segment and training depth or text_recognize | conditional: `loss_requiere_*consent`; `task_*unsupported` under a target training none of detect or segment and training classify or depth or text_recognize | conditional: `loss_requiere_*consent`; `task_*unsupported` under a target training none of detect or segment and training classify or depth or text_recognize | conditional: `loss_requiere_*consent`; `task_*unsupported` under a target training none of detect or segment and training classify or depth or text_recognize | refused: `geometry_*unsupported`; `task_*unsupported` when trained for segment; `task_*unsupported` under a target training none of detect or segment and training classify or pose or obb or semantic or depth or text_recognize | supported; `task_*unsupported` under a target training none of detect or segment and training depth or text_recognize | conditional: `loss_requiere_*consent`; `task_*unsupported` when trained for detect; `task_*unsupported` under a target training none of detect or segment and training obb or depth or text_recognize | supported; `task_*unsupported` bajo una formación de objetivo ninguno de detectar o segmento y entrenando la profundidad o el texto_reconocen |
| Máscara (*`mask` encima imagen) | segmento, semántico | soportado; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la pose o la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la pose o la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` Bajo una formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo un Formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` cuándo entrenado para segmento, semántico; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y la formación clasifica o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando profundidad o texto_*reco
*gnize | Apoyado; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y la formación clasifica o la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y la formación clasifica o la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y la formación clasifica o la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` cuándo entrenado para segmento, semántico; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y la formación clasifica o pose o *obb o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y la formación detecta o *obb o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de segmento o semántico y entrenando la profundidad o el texto_reconocen |
| Camino (*`polyline` encima imagen) | nada | soportado; *`task_unsupported` bajo una pose de formación del objetivo o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una pose de formación del objetivo o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una pose de formación del objetivo o la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una pose de formación del objetivo o la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una pose de formación del objetivo o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo un segmento de formación del objetivo o clasificar o semántico o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo clasifica o la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo clasifica o la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo clasifica o la profundidad o el texto_reconocen
| Rechazado: *`geometry_unsupported`; *`task_unsupported` bajo un segmento de formación del objetivo o clasificar o pose o *obb o semántico o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo detecta o *obb o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen |
| *keypoints (*`keypoints` Encima imagen) | posa | apoyado; *`task_unsupported` cuándo entrenado para pose; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` cuándo entrenado para pose; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` cuándo entrenado para pose; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` cuándo entrenado para pose; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` cuándo entrenado para pose; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | condicionales: *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando segmento o clasificar o semántico o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen | condicionales: `*lo
*ss_Requiere_*consent`; `task_*unsupported` under a target training none of pose and training depth or text_recognize | conditional: `loss_requiere_*consent`; `task_*unsupported` under a target training none of pose and training depth or text_recognize | conditional: `loss_requiere_*consent`; `task_*unsupported` under a target training none of pose and training depth or text_recognize | conditional: `loss_requiere_*consent`; `task_*unsupported` under a target training none of pose and training classify or depth or text_recognize | conditional: `loss_requiere_*consent`; `task_*unsupported` under a target training none of pose and training classify or depth or text_recognize | conditional: `loss_requiere_*consent`; `task_*unsupported` under a target training none of pose and training classify or depth or text_recognize | refused: `geometry_*unsupported`; `task_*unsupported` when trained for pose; `task_*unsupported` under a target training none of pose and training segment or classify or obb or semantic or depth or text_recognize | supported; `task_*unsupported` under a target training none of pose and training depth or text_recognize | conditional: `loss_requiere_*consent`; `task_*unsupported` under a target training none of pose and training detect or obb or depth or text_recognize | supported; `task_*unsupported` bajo una formación de objetivo ninguno de pose y entrenando la profundidad o el texto_reconocen |
| Imagen_3*d (*`cuboid_3d` encima imagen) | nada | rechazó: *`geometry_unsupported`; *`task_unsupported` bajo una pose de formación del objetivo o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una pose de formación del objetivo o la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una pose de formación del objetivo o la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una pose de formación del objetivo o la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una pose de formación del objetivo o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo un segmento de formación del objetivo o clasificar o semántico o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una formación de objetivo clasifica o la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una formación de objetivo clasifica o la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una formación de objetivo clasifica o profundidad
O el texto_reconoce | rechazado: *`geometry_unsupported`; *`task_unsupported` bajo un segmento de formación del objetivo o clasificar o pose o *obb o semántico o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una formación de objetivo detecta o *obb o la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen |
| Escáner (*`cuboid_3d` encima nube_de punto) | nada | rechazó: *`modality_unsupported`, *`geometry_unsupported`; *`task_unsupported` bajo una pose de formación del objetivo o la profundidad o el texto_reconocen | rechazados: *`modality_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`modality_unsupported`, *`geometry_unsupported`; *`task_unsupported` bajo una pose de formación del objetivo o la profundidad o el texto_reconocen | rechazados: *`modality_unsupported`, *`geometry_unsupported`; *`task_unsupported` bajo una pose de formación del objetivo o la profundidad o el texto_reconocen | rechazados: *`modality_unsupported`, *`geometry_unsupported`; *`task_unsupported` bajo una pose de formación del objetivo o la profundidad o el texto_reconocen | rechazados: *`modality_unsupported`, *`geometry_unsupported`; *`task_unsupported` bajo una pose de formación del objetivo o la profundidad o el texto_reconocen | rechazados: *`modality_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`modality_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`modality_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`modality_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`modality_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`modality_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`modality_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`modality_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`modality_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`modality_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`modality_unsupported`, *`geometry_unsupported`; *`task_unsupported` bajo un segmento de formación del objetivo o clasificar o semántico o la profundidad o el texto_reconocen | rechazados: *`modality_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`modality_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`modality_unsupported`, *`geometry_unsupported`; *`task_unsupported` bajo una profundidad de formación del objetivo o el texto_reconocen | rechazados: *`modality_unsupported`, *`geometry_unsupported`; `tarea_*unsupp
*orted` under a target training depth or text_recognize | refused: `modality_*unsupported`, `geometry_*unsupported`; `task_*unsupported` under a target training depth or text_recognize | refused: `modality_*unsupported`, `geometry_*unsupported`; `task_*unsupported` under a target training classify or depth or text_recognize | refused: `modality_*unsupported`, `geometry_*unsupported`; `task_*unsupported` under a target training classify or depth or text_recognize | refused: `modality_*unsupported`, `geometry_*unsupported`; `task_*unsupported` under a target training classify or depth or text_recognize | refused: `modality_*unsupported`, `geometry_*unsupported`; `task_*unsupported` under a target training segment or classify or pose or obb or semantic or depth or text_recognize | refused: `modality_*unsupported`; `task_*unsupported` under a target training depth or text_recognize | refused: `modality_*unsupported`, `geometry_*unsupported`; `task_*unsupported` under a target training detect or obb or depth or text_recognize | refused: `modality_*unsupported`, `geometry_*unsupported`; `task_*unsupported` Bajo una profundidad de formación del objetivo o el texto_reconocen |
| Texto (*`bbox` encima imagen) | detecta | rechazado: *`semantics_unrepresentable`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | rechazados: *`semantics_unrepresentable`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la pose o la profundidad o el texto_reconocen | rechazados: *`semantics_unrepresentable`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la pose o la profundidad o el texto_reconocen | rechazados: *`semantics_unrepresentable`, *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la pose o la profundidad o el texto_reconocen | rechazados: *`semantics_unrepresentable`, *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la pose o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | rechazados: *`semantics_unrepresentable`, *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando segmento o clasificar o semántico o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen |
Rechazado: *`semantics_unrepresentable`, *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | rechazados: *`semantics_unrepresentable`, *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | rechazados: *`semantics_unrepresentable`, *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | rechazados: *`semantics_unrepresentable`, *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y la formación clasifica o la profundidad o el texto_reconocen | rechazados: *`semantics_unrepresentable`, *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y la formación clasifica o la profundidad o el texto_reconocen | rechazados: *`semantics_unrepresentable`, *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y la formación clasifica o la profundidad o el texto_reconocen | rechazados: *`semantics_unrepresentable`, *`loss_requires_consent`; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando segmento o clasificar o pose o *obb o semántico o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen | rechazados: *`geometry_unsupported`; *`task_unsupported` cuándo entrenado para detectar; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando *obb o la profundidad o el texto_reconocen | apoyados; *`task_unsupported` bajo una formación de objetivo ninguno de detectar y entrenando la profundidad o el texto_reconocen |
| *panoptic (*gated) | — | Soportado | soportado | soportado | soportado | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination`, *`semantics_unrepresentable` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` | rechazó: *`unknown_combination` |
*<!-- augmentation-matrix:end -->

Qué el modelo de dato no puede decir no es rechazado. Nada marca una clase como orientación-atado - un camino
cuyo significado es su lado de conducción , un signo cuyo significado es su dirección de lectura , una #sello definida
por un color - así que cada *op trata tal clase como cualquier otro de su geometría. El registro dice
cuál *ops puesto tal clase en arriesgar en cambio: *`hue_saturation`, *`grayscale` y *`channel_shift` es
*`recolors`, y el editor de receta dice tan junto a cada, así que un *dataset cuyas clases son colores  - una
luz de tráfico  estatal, una fruta madura - les tendría que dejar fuera. *`fog` Es *`obscures`, y  pide
más que único advierte: una imagen-clase de nivel que nombra el tiempo es no más marcado que una clase
de color, pero una etiqueta es la totalidad  de qué un *classifier aprende de una imagen, así que cada etiqueta *`fog` mantiene
es *`conditional` en *`allow_lossy`. *`hflip` Sobre *keypoints se mantiene cuándo ninguna pose de trenes del objetivo, como describió abajo:
ningún *metadata dice cuál señala espejo cada cual otro.

Una negativa mantiene la clase  ha siempre tuvo, y el orden una exportación siempre les cumplió en. Un escáner
es *`ExportSourceUnreadable`; entonces una ruptura desaparecida es *`AugmentationRequiresSplit`, una geometría un paso
no puede mover *`PreprocessingStepUnsupportedGeometry` y una medida de fuente el manifestar nunca grabó
*`ExportSourceUnreadable`, cada cual con su mensaje y primer infractor; entonces una #motor desaparecida es
*`PreprocessingDriverNotFound`. Cada otra negativa es *`AugmentationIncompatible`, el cual nunca
nombra una #motor desaparecida y lleva cada entrada rechazada como *`offenders` (*`detail.offenders` encima
RESTO, el CLI  *`--json` negativa y el *MCP *envelope); su mensaje nombra el primer cinco y
cuenta el resto. Un *`conditional` la entrada rechaza nada:
su pérdida es en el informe de compatibilidad y el consentimiento de existir decide.

## Dónde los movimientos de geometría, y donde los píxeles hacen

El *kernel posee cada coordenada una exportación escribe. *`transform_manifest` Mueve las anotaciones -
escala y offset para un *resize, un espejo para *`hflip` y *`vflip`, un turno de barrio para *`rot90`, un
turno sobre el centro para *`rotate`, nada para *`brightness_contrast` - y la #motor de píxel mueve
los bytes, y los dos acuerdan porque ambos leídos la misma aritmética: *`canvas_fit` es la ortografía
sola de donde *`letterbox`, *`fill` y *`center_crop` tierras de contenido - la escala, la medida
de contenido *`round(W·scale) × round(H·scale)`, y cada offset como el entero-*floored mitad de
*`target - content`, negativo donde los desbordamientos de contenido y es *cropped - y el por-sorteos
de variante provienen una semilla.

Un espacial *op aquello no es una permutacióndepíxel entero es un mapa afín  de
*`kernel/domain/affine.py`, leído por ambos lados. Las coordenadas son **píxel -borde**: *`(0, 0)` es el
superior-esquina izquierda del superior-píxel izquierdo, píxel *`(i, j)` portadas *`[i, i+1) × [j, j+1)` con su centro
en *`(i + 0.5, j + 0.5)`, y un *`W × H` el centro de la imagen es *`(W / 2, H / 2)` cualquier cosa la paridad. Un
contador de turnos de ángulo positivo-en el sentido de las agujas del reloj encima pantalla, el sentido *`rot90` turnos. La geometría transforma
#sello de movimientos a través del mapa; la #motor de píxel entrega el mapa  *inverse a Almohada  afín
transformar (su perspectiva transforma para *`perspective`  *projective mapa), el cual centros de píxel de salida de muestras en el mismo marco, y una máscara es *resampled
más cercano-vecino a través del mismo *inverse en el *kernel.

| Paso | *bbox | *obb | polígono | *polyline | máscara | *keypoints | *polyline_3*d, *cuboid_3*d | etiqueta_de clasificación |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| escala | de tramo *x, *y | **escala** | de | escala rechazada | *resampled escaladevecino | cercano | **rechazó** | sin cambios |
| *letterbox | escala entonces centro | de offset y lados *scaled, offset de centro, el ángulo mantuvo | mismo | mismo | *resampled más cercano-vecino, acolchando de fondo | mismo | **rechazado** | sin cambios |
| llena, escala_de | cosecha del centro entonces offset, *clipped a la tela | **rechazó** | misma, *clipped; la pieza más grande mantuvo | **rechazada** | *resampled más cercano-vecino; caído cuando bajo medio sus píxeles' estancia de centros | **rechazó** | **rechazada** | sin cambios |
| *hflip | *`x' = W - x - w` | *`cx' = W - cx`, *`angle' = -angle` | puntos de | espejo de puntos de espejo, el orden mantuvo | *mirrored, puntos | de espejo exacto, el orden y la visibilidad mantuvieron | **contraste** | de |
| brillo_sin cambios rechazado | sin cambios | sin cambios | sin cambios | sin cambios | sin cambios | sin cambios | sin cambios, la calibración mantuvo | sin cambios |
| *rot90 | *rotate esquinas, reconstruidos axiales-alineó | *`(cx, cy)' = (cy, W - cx)`, *`angle' = angle - pi/2` | *rotate los puntos | **rechazaron** | girados, exactos; *`size` intercambios | *rotate puntos, el orden y la visibilidad mantuvieron | **rechazados** | sin cambios |
| *vflip | *`y' = H - y - h` | *`cy' = H - cy`, *`angle' = -angle` | puntos de | espejo de puntos de espejo, el orden mantuvo | *mirrored, puntos | de espejo exacto, el orden y la visibilidad mantuvieron | **rechazados** | sin cambios |
| *rotate | esquinas de turno, *refit axiales-alineados, *clipped al centro | de tela giró, *`angle' = angle - θ`; caído si una esquina deja los puntos | de turno de la tela, *clipped; la pieza más grande mantuvo | **rechazada** | *resampled más cercano-vecino, acorrala puntos | de turno de fondo; caído si un punto etiquetado deja la tela | **rechazó** | sin cambios |
| cada fotométrico *op pero *`coarse_dropout` | sin cambios | sin cambios | sin cambios | sin cambios | sin cambios | sin cambios | sin cambios, la calibración mantuvo | sin cambios |
| tosco_*dropout | sin cambios; caído si los agujeros esconden más de la mitad de él | sin cambios; caído si los agujeros esconden más de la mitad de  | ** rechazó** | **rechazó** | **rechazado** | sin cambios; caído si un punto visible está escondido | **rechazó** | **rechazado** |
| Traduce, movimiento | de zum o esquinas de escala, exactos, *clipped al centro | de tela movió, lados *scaled, el ángulo mantuvo; caído si una esquina deja los puntos | de mapa de la tela, *clipped; la pieza más grande puntos | de mapa mantenido, el orden mantuvo; caído si un punto etiquetado deja la tela | *resampled más cercano-vecino, *bare tela puntos | de mapa de fondo, el orden y la visibilidad mantuvieron; caído si un punto etiquetado deja la tela | **rechazó** | sin cambios |
| *shear | esquinas flacas, *refit axiales-alineados, *clipped | **rechazados** | tan *`translate` | tan *`translate` | tan *`translate` | tan *`translate` | **rechazados** | la |
| cosecha_aleatoria sin cambios | movida a la ventana, *clipped | como *`translate`; la ventana es la tela  | como *`translate` | tan *`translate` | tan *`translate`; *`size` es la ventana es | tan *`translate` | **rechazó** | **rechazado** |
| aleatorio_*resized_ventana | de cosecha *scaled a la tela, *clipped | **rechazado** | tan *`translate` | tan *`translate` | tan *`translate` | tan *`translate` | **rechazó** | **objeto** |
| rechazado_cosecha_segura | como *`random_crop` | tan *`random_crop` | tan *`random_crop` | tan *`random_crop` | tan *`random_crop` | tan *`random_crop` | **rechazó** | **mosaico** |
| rechazado | *scaled a su azulejo exactamente como sus píxeles son, *clipped al azulejo; caído bajo *`min_visible` | **rechazó** | **rechazado** | **rechazó** | **rechazado** | **rechazó** | **rechazó** | **la** |
| perspectiva rechazada | **rechazó** | **puntos** | de mapa rechazado, exactos, *clipped; la pieza más grande mantuvo | tan *`translate` | tan *`translate` | tan *`translate` | **rechazado** | sin cambios |

*`hflip` Espejos un *keypoints las coordenadas de la #sello y nada más. Él  no intercambio los puntos una
clase  *spec los nombres dejados y derechos, porque ningún *metadata dice qué espejo de pares cada cual otro todavía - un
*`KeypointSpec` nombres de controles y un esqueleto, ningún par/derecho izquierdo - así que un *flipped *`left_eye` es todavía
señalar *`1` y ahora sienta en el derecho del cuadro. Un *dataset cuyo *keypoints está entregado (izquierdo y
derecho *limbs) no tendría que utilizar *`hflip` hasta que aquello existe. Una exportación a un objetivo que pose de trenes, el
*Ultralytics *YOLO objetivos entre ellos, rechaza *`hflip` y *`vflip` sobre *keypoints para aquella razón,
y la negativa dice tan; *`rot90` y *`rotate` está rechazado allí demasiado. *`translate`, *`zoom`, *`shear`,
las cosechas y *`perspective` servir pose: ninguno de ellos cambia qué lado un punto es encima.

Un paso declara qué  puede transformar, y una geometría  puede no es una **negativa escrita, nunca un
consentimiento**: *`PreprocessingStepUnsupportedGeometry` nombra el paso, la geometría y la primera ventaja
que lo lleva. Hoy aquello es *`rot90` y *`rotate` sobre un *polyline, cuyo orden de punto lleva significar
relativo a las hachas del marco; un *`fill` o *`center_crop` *resize sobre un *polyline, el cual una cosecha puede cortar a
piezas sin la regla para qué pieza es el camino - un *resize es logra depende en su estrategia; un
*rotated caja (*`obb`) bajo *`stretch`, el cual balanza las hachas aparte y gira un *rotated rectángulo
a un paralelograma, y bajo *`fill` o *`center_crop`, cuyo borde de tela corta uno a una forma
que es ya no un rectángulo - único *`letterbox` lo lleva, exactamente, desde su una escala mantiene
cada ángulo; un *`fill` o *`center_crop` *resize sobre
*`keypoints` (#1158), porque un *keypoint el corte fuera mantiene su #hueco en la lista y nada en una cosecha
puede decir si  acaecía *occluded o *unlabeled - así que ningún paso nunca mueve un punto fuera del marco y
un *keypoint  la visibilidad nunca es reescrita; y *`shear` y *`random_resized_crop` sobre un *rotated caja, el cual
 girarían a un paralelograma; *`perspective` sobre una caja o un *rotated caja, porque un
*projective el urdimbre tiene no caja fiel o *rotated-imagen de rectángulo; *`random_crop` y *`random_resized_crop` sobre un
*`classification_tag`, porque una ventana puede dejar fuera lo que una imagen-nombres de clase del nivel y manteniendo
la etiqueta lo alegaría sobrevivió; cada píxel-paso emotivo sobre una
3D #sello: un *resize cambios el
*intrinsics  está leído a través de, y un espejo o un turno de barrio cambia el marco  *handedness o
hachas, así que cada cual necesitaría una calibración nueva por variante. Sólo *`brightness_contrast` mantiene uno, y
cada variante lleva la calibración de su fuente. Una exportación que no escribe la 3D #sello - cada
formato instalado para una #sello en una imagen, con o sin un objetivo - gotas él antes cualesquier carreras
de paso, contados y detrás de consentimiento disipado, así que no puede hacer unos residuos de paso; sólo el preestreno, el cual
asoma cada #sello, y un formato que escribe 3D cumple la negativa. *`kitti`, el formato que
escribe 3D, escribe escáners, y una receta está rechazada para una exportación que escribe escáners. La rutadeconsentimiento disipado es para un formato que no puede *llevar* una #sello; una #sello
que no puede *seguir su imagen* no es algo para consentir a.

### *Cropping: Qué sobrevive el corte

*`fill` Y *`center_crop` es el único *resize pasos que pierde #sello; el *`lossy` *augmentations
es abajo. Cada #sello está colocada en la tela por la misma aritmética como los
píxeles y entonces cortados al rectángulo de tela:

- Una **caja** es *clipped a la tela;
- un **polígono** es *clipped a la tela. Cuándo el corte deja varias piezas separadas - una forma
  cóncava cuyo medio baja de punto el borde - único la pieza más grande por área está escrita; el otros
  no son unidos a él a lo largo del borde. Un corrido de los vértices a lo largo de un borde de tela está reducido a sus
  dos fines, así que un borde de fuente *lying en la línea de cosecha deja ninguna espigadecero anchos para extender una caja
  derivada de los puntos, y ninguna piezadecero áreas es nunca escrita. Las áreas son *unsigned, por pieza.
  Una red que se cruza es exterior lo que estas promesas: el *schema no rechaza uno, y
   puede volver tan uno *clipped red más que sus piezas separadas;
- una #sello dejó con **menos de medio** su área en la tela (*`CROP_KEEP_FRACTION`, un fijo 0.5
  medido contra la #sello como *scaled, antes del corte; para un polígono, la pieza mantenida) está
  **caído**, y así que es uno completamente fuera lo. Exactamente a medias está mantenido;
- una **máscara** es *resampled más cercano-vecino a la tela - cada píxel de salida toma el píxel
  de fuente bajo su centro, así que la máscara se queda los píxeles de una #sello y dos máscaras de una imagen nunca
  venida para compartir un - y juzgado por su *foreground píxeles' centros propios, como una máscara girada abajo:
  cortado cuándo uno aterriza de la tela, caído cuándo menos que estancia media encima lo. *`stretch` Y
  *`letterbox` *resample una máscara también y nunca cortado uno; un *letterbox está acolchando es de fondo;
- un *`classification_tag` tiene ninguna coordenada y siempre pases.

Una #sello corta abajo y mantenido es informó **degradado**; una #sello corta fuera es informó **caído**. El
*resize carreras antes de cada *augmentation, así que cada variante pierde exactamente las #sello su imagen de base
, y las cuentas son de las #sello propias de la emisión. Ambos van al
informe de compatibilidad de la exportación junto a qué el formato pierde - *`excluded_annotations` y *`degraded_annotations` - y
en filas de su propios: las #sello la cosecha corta fuera dejar su *`(class, geometry)` fila para un
*`dropped` fila, y los  cortó abajo para un *`degraded` fila, cada cual con *`cropped_by` nombrando la
estrategia y la cuenta de la cosecha en su *`reason`, mientras la clase es otras cuentas de fila  sólo lo que la
cosecha dejó sólo. *Summed Por estado, las filas entonces están de acuerdo con los totales, y una superficie puede decir la
receta cortada una #sello más que culpar el formato o el objetivo. Una gota pide *`allow_lossy`
como cualquier otra pérdida. La geometría transforma escribe nada, así que  corre antes de que el consentimiento está pedido:
*pre-vuelo (*`GET /releases/{id}/export-compatibility`, *`export --check`, *`check_export`) contesta
200 con la pérdida en el informe, y una exportación sin *`allow_lossy` está rechazado con
*`LossyExportNotConsented` **antes de que cualquier cosa está escrita**, llevando el mismo informe - la pérdida del
formato y la cosecha  junto, tan lo que unos consentimientos de persona a es lo que la exportación escribe.
Un corte-fuera la #sello es ninguna empresa  para una geometría solitaria: si la cosecha toma cada caja, un formato
que escribe etiquetas sólo cuándo  son sólo está informado escribiéndoles.

### *Rotating: Qué sobrevive el turno

*`rotate` Gira cada cual variante aumentada sobre el centro de imagen por un ángulo dibujado de
*`[-max_degrees, max_degrees]`, nunca 0, y mantiene la medida de tela: el turno de esquinas de la fuente de
la tela y el *uncovered las esquinas están llenadas - en los píxeles, *bilinear, con negros en versión 1
y el gris *`fill` en versión 2, opaco donde la imagen tiene alfa; fondo en una máscara y ninguna
distancia en un mapa de profundidad, ambos más cercano-vecino, cualquier *`fill` es. Un paso que nombres ninguna versión
es versión  1 y tiene no *`fill`, así que puso *`version` a 2 para  utilizarlo; el navegador añade un paso nuevo en
versión 2 y deja un salvado uno en su propio. Cada #sello está girada por el mismo mapa
y entonces juzgado contra la tela con las reglas de la cosecha y su *`CROP_KEEP_FRACTION`, medidos
contra la #sello girada:

- Una **caja** gira sus cuatro esquinas y es *refitted al axial-la caja alineada que les aguanta. Aquella caja
  es más suelta que el objeto siempre que el ángulo no es un turno de barrio - la operación está declarada
  coste , no contado como cortado.  Es entonces *clipped a la tela: cortado cuándo  deja la tela,
  caído cuando menos de medio de  queda;
- un ***rotated turnos** de caja exactamente - sus movimientos de centro y el turno está restado de su *`angle`
  - y está mantenido totalidad única. Uno con cualquier esquina de la tela está **caída**, porque un *rotated
  el rectángulo cortado por el borde de tela es ya no un rectángulo;
- un **polígono** gira sus vértices y es *clipped como clips de cosecha un: de varias piezas el
  más grandes está mantenido, y está caído cuándo aquella pieza es menos de medio el polígono girado;
- ***keypoints** turno exactamente y está mantenido totalidad única: un *keypoint llevado de la tela mantiene su
  #hueco, y nada en un turno puede decir si  acaecía *occluded o *unlabeled, así que la anotación está
  **caída** más que cualquier visibilidad reescrita. Un punto marcado *`unlabeled` (visibilidad 0) tiene
  ninguna #puesto para perder y nunca causa una gota;
- una **máscara** es *resampled más cercano-vecino, pero lo que el corte de turno está juzgado por su *foreground
  píxeles' centros propios, nunca por el *resampled área: está cortado cuándo uno está llevado de la tela
  y caído cuándo menos que medio de ellos estancia encima lo. *Resampling Sólo nunca gotas o corta una
  máscara; uno cuyo *resample enciende nada a pesar de que su estancia de centros en la tela - un píxel solitario
  entre dos puntos de muestra - está escrito como los píxeles bajo su llevó centros;
- un *`classification_tag` siempre pases. Un *polyline y cada 3D #sello está rechazada.

Cada coordenada mentiras escritas en la tela, así que ninguna caja, el polígono o el punto es nunca *emitted fuera lo o
sin área. A diferencia de una cosecha, las pérdidas de un turno difieren por variante, así que  están contados por **copia
de variante**: cada lima de variante graba lo que su corte de turno, y las filas de beneficios de informe de compatibilidad de
su propios - *`dropped` y *`degraded`, con *`augmented_by` nombrando el *op - contando las copias
cortadas, nunca las #sello propias de la emisión, el cual la imagen de base siempre escribe.  Cuentan hacia
*`excluded_annotations` y *`degraded_annotations`, así que una receta que aguanta *`rotate` pide
*`allow_lossy` siempre que un turno cortado cualquier cosa, antes de que cualquier cosa está escrita. El informe de exportación
*`preprocessing` lleva *`augment_dropped_annotations` y *`augment_clipped_annotations`, y una
evaluación de receta  *`counts` llevar *`augment_dropped_labels` y *`augment_clipped_labels`. Imágenes
de base y el *val y pliegues de prueba nunca son girados, así que sus bytes y las #sello son aquellos de la misma
 receta sin *`rotate`.

### Escondiendo: qué sobrevive los agujeros

*`coarse_dropout` Llena sus rectángulos en los píxeles y mueve ninguna #sello. Cada agujero está dibujado como
fracciones de la tela  aterriza encima y colocado en bordes de píxel entero por *`dropout_rects`, el cual la
geometría transforma los jueces etiqueta en contra y la #motor de píxel llena, así que una #sello y los píxeles
que lo esconden no puede discrepar por un redondeando. Cada #sello es entonces mantenida exactamente como  estuvo anotado, o
cayó:

- Una **caja** o ***rotated la caja** está caída cuándo el escondrijo de agujeros más de medio su área
  (*`CROP_KEEP_FRACTION`, la acción propia de la cosecha; exactamente a medias está mantenido), midió exactamente sobre la
  unión de los agujeros, así que dos *overlapping los agujeros nunca son contados dos veces, y contra la parte de
  la #sello en la tela, así que una caja mayoritariamente del cuadro está juzgado por qué los espectáculos de cuadro. Una caja el tacto de agujeros y
  no esconde pasado manteniendo está mantenido entero e informó **degradado**: nada en la #sello dice qué
  parte de él es todavía visible, y ninguna visibilidad o *amodal la bandera está escrita;
- ***keypoints** está mantenido sólo completamente visible: un punto juzgó visible, o uno sin visibilidad
  grabó, bajo un agujero ahora sería *occluded, y un paso nunca reescribe una visibilidad, así que la
  anotación está **caída**. Un punto ya *`occluded` o *`unlabeled` cambia nada;
- un **polígono** o **la máscara** está rechazado: mantenido sobre un agujero, todavía nombraría los píxeles escondidos como
  el objeto, y la segmentación aprendería el llenar como el objeto. Un ***polyline**, una
  **etiqueta de clasificación** y cada **3D #sello** están rechazadas demasiado - una ruta o una etiqueta tiene ninguna área para
  juzgar, y una etiquetadeimagen entera no puede decir si el agujero escondió qué  nombra. Así que el *op sirve
  *`detect`, *`obb` y *`pose` sólo, y una formación de objetivo *`segment`, *`semantic` o *`classify` de una
  emisión lo rechaza.

Qué el coste de agujeros está contado como un turno es, por copia de variante, en *`augmented_by` filas cuya razón
dice el *op *escondrijos* las copias más que cortes les, y  pide *`allow_lossy` siempre que
 escondió cualquier cosa. *Pre-Vuelo, la evaluación de receta y la cuenta de exportación él del mismo plan, así que
las cuentas unos consentimientos de persona a es las cuentas escritas. Un agujero está llenado opaco en un cuadro con
alfa, como turno  *uncovered las esquinas son.

### Emotivo, *zooming, cizallamiento y *cropping: qué sobrevive el mapa

*`translate`, *`zoom`, *`shear`, *`random_crop`, *`random_resized_crop` y *`object_safe_crop` es cada cual uno mapa afín de
la tela, *`spatial_map(draw, width, height)` en el *kernel: dónde  envía un punto, la tela
 aterriza encima, si  mueve píxeles enteros y el llenar. La geometría transforma mueve cada #sello
a través de él; la #motor de píxel *resamples a través de su *inverse a aquella tela - más cercano para
*`translate` y el dos cosechasdeventana sencilla, los cuales mueven píxeles enteros, así que la variante es una copia exacta  de los píxeles de la
fuente, y *bilinear para el resto. Una ventana de cosecha está dibujada como fracciones de la tela y
colocado en bordes de píxel entero por *`crop_rect`, la manera *`dropout_rects` coloca un agujero, así que una #sello y
los píxeles alrededor no puede discrepar por un redondeando. *`random_crop` Es y *`object_safe_crop`  la variante es la ventana   medida;
cada otro mapa mantiene la medida de tela, y la tela  deja *bare es el paso  *`fill` en los
píxeles y fondo en una máscara. Cada #sello es entonces juzgada por las reglas *`rotate` jueces por,
[*above](#rotating-what-survives-the-turn), con *`CROP_KEEP_FRACTION`:

- Unos **mapas** de caja sus esquinas y es *refitted, exactamente para un movimiento, un zum o una cosecha y más suelto para un
  *shear, entonces *clipped a la tela, corte o pasó por la acción dejó;
- un ***rotated la caja** mantiene su ángulo, su centro movido y sus lados *scaled por el factor de un zum, y
  está mantenido totalidad única. *`shear` Y *`random_resized_crop` residuos un: un *shear, o una ventana *scaled atrás
  a la tela a lo largo de dos hachas aparte, gira un *rotated rectángulo a un paralelograma;
- un **polígono** es *clipped, la pieza más grande mantuvo, caído bajo medio;
- ***keypoints** y un **camino** (*`polyline`) mapa cada punto en su orden propio, cada visibilidad
  llevada como  era, y está mantenido totalidad única: un punto con una #puesto llevada de la tela cae
  la anotación, porque nada en una cosecha puede decir si  acaecía *occluded o *unlabeled, o
  qué pieza de un camino de corte es el camino. Un punto marcado *`unlabeled` nunca cae uno. Ninguna regla
  de truncamiento nueva está presentada para un camino: uno los cortes de mapa está caído y contados, nunca *clipped;
- una **máscara** es *resampled más cercano-vecino a la tela de salida, y corte o pasó por sus
  píxeles' llevados centra; ningún valor pero la #sello  propio y el fondo es nunca escrito, y dos
  máscaras de una imagen nunca venida para compartir un píxel, así que un mapa de clase compuesto de ellos mantiene cada
  clase y caso *id. Una máscara cuyo *resample enciende nada está escrito como su llevó centros,
  como giró uno es, *minus cada píxel otra máscara de la imagen ya controles, y está caído
  cuándo ninguno queda (un *resize hace el mismo);
- una **etiqueta de clasificación** pasa un movimiento, un zum y un *shear, y está **rechazado** por cada cosecha,
  el cual por tanto sirve ningún *classifier.

Cada paso juzga la acción dejó contra la #sello  estuvo entregado, no el anotó, así que una
#sello cortada por varios pasos de una receta pueden ser mantenidos con menos de medios de su área original;
 está informado corte  por el último paso que cortado lo. Qué unos cortes de mapa está contado por copia de variante, exactamente como el turno es es, en *`augmented_by` filas, el
informe de exportación  *`augment_dropped_annotations` y *`augment_clipped_annotations` y una evaluación
de receta  *`augment_dropped_labels` y *`augment_clipped_labels`, y pide *`allow_lossy`
antes de que cualquier cosa está escrita.

### *Warping La perspectiva: qué sobrevive el *projective mapa

*`perspective` Mueve cada cual de las cuatro esquinas del cuadro por su offset propio, dibujado de la corriente del
 paso, y urdimbres el cuadro por el *projective mapa - un que toma homografía las esquinas de
la tela al movidos unos.  Extiende el mapa encima más que añadir un segundo mecanismo:
*`spatial_map` regresos le #gustar cualquiera otro, la geometría transforma mueve cada #sello a través de él, y
la #motor de píxel *resamples a través de su *inverse con la perspectiva de la almohada transforma, *bilinear, en una
tela de la medida propia del cuadro, el *bare tela el paso  *`fill`. Unos movimientos de esquina como máximo
*`max_distortion` del lado corto, y como máximo un barrio de él: dentro de aquel lograr el movido
acorrala siempre formar un cuadrilátero convexo cuyas estancias de horizonte de la tela tanto maneras, así que el
mapa y su *inverse es finito en cada punto cualesquier muestras de lado.

Un *projective el mapa mantiene directamente tacha directamente pero no paralelo unos paralelos, así que:

- Una **caja** y un ***rotated la caja** está **rechazada** con *`PreprocessingStepUnsupportedGeometry`: un
  *warped el rectángulo es un cuadrilátero general , el cual tampoco es, y una caja de encerrar sería una
  #sello más suelta  nadie pidió. *`perspective` Sirve tampoco *`detect` ni *`obb`, así que un polígono
  exportó a un objetivo de detección está rechazado también, más que boxeado después del urdimbre;
- unos **mapas** de polígono sus vértices, el cual es su imagen exacta  porque cada estancias de borde directamente,
  entonces es *clipped como clips de movimiento un;
- ***keypoints** y un **mapa** de camino cada punto exactamente, en su orden propio, cada visibilidad
  llevó, y está mantenido totalidad única;
- una **máscara** es *resampled más cercano-vecino a través del mismo *inverse, corte o pasó por sus píxeles'
  llevados centra;
- una **etiqueta de clasificación** pasa sin cambios; una **3D #sello** está rechazada, como por cada píxel-paso
  emotivo.

Qué los cortes de urdimbre está contado por copia de variante en *`augmented_by` filas y pide *`allow_lossy`,
exactamente como el movimiento es es.

### Escogiendo la ventana de las #sello

*`object_safe_crop` Es *`random_crop` con uno promete: los controles de ventana al menos uno de la totalidad de objetos de
la imagen.  Es el  registró *op que *`reads_labels`, y el
[enmendado *rule](architecture/decisions/an-augmentation-is-a-registered-version.md#amendment-operations-that-read-labels)
dice lo que aquellos costes:

- **Un *snapshot, leído una vez.** Para cada imagen de formación el *kernel lee un *`ObjectSnapshot` de
  la emisión está congelada manifiesta, angostado a las #sello la exportación lleva - su objetivo es, cuándo
   nombra uno: la medida de tela después del *resize, y cada #sello  *bounding caja
  encima él - una caja  propio, un *rotated las esquinas de la caja, un polígono es o los vértices del camino, cada *keypoint con una
  #puesto, una máscara  *foreground - ordenado, así que las #sello de orden estuvieron escritas en nunca cambia un
  sorteo. Una #sello sin #puesto, una imagen-etiqueta de nivel o un *keypoint conjunto completamente *`unlabeled`, no es un
  objeto, y tampoco es una #sello *lying en parte o completamente de la imagen, el cual ninguna totalidad de controles de la ventana;
  una imagen cuya mentira de #sello única fuera  toma el *`no_objects` *fallback. Las carreras de paso antes de cualquier paso que movimientos una #sello, el cual el control de reglas de la receta, así que las
  cajas son donde los cortes de ventana.
- **Un plan.** El plan es *sampled de la receta, el contenido *hash, el *snapshot y *`k`, y
  lleva el *snapshot. La geometría transforma, la #motor de píxel, el preestreno y la evaluación
  leída que plan; la #motor de píxel está entregada el sorteo  y nunca una #sello.
- **La ventana.** Cada intento lee cuatro palabras de la corriente del paso: la acción de la ventana en
  *`[min_size, 1)`, los cuales objetan, y donde las mentiras de ventana entre el enteros-el píxel coloca que
  control que la caja del objeto. Una ventana demasiado pequeño para su objeto está dibujado otra vez, como máximo 10 tiempo, y
  entonces el primero está ensanchado para aguantar el primer objeto, centró encima él según lo que la tela deja.
  El sorteo graba *`objects` (cuántos el *snapshot aguantados), *`target` (el aguantó, contando de 1
  en el *snapshot  orden) y *`fallback` cuándo el sorteo sólo no escogió: *`widened`, o
  *`no_objects` para una imagen sin cualquier, el cual mantiene la primera ventana, centró. El preestreno
  *sampled los valores asoman todo tres. Debajo *`showcase` la ventana es *`min_size`, ensanchado si necesidad ser y
  centrado en el primer objeto.
- **Qué  promete.** El objeto aguantado es dentro de la ventana al píxel, así que la cosecha nunca lo
  corta; cada otra #sello está juzgada tan *`random_crop` lo juzga, corte, caído y contado como la pérdida de
  cualquier cosecha y consentido a con *`allow_lossy`. Un paso después de que él - un corte más tardío, un turno, *`coarse_dropout`
  - puede todavía cortado o esconder el objeto aguantado, contado como la pérdida de aquel paso. Ninguna #sello está caída
  silenciosamente y no regla de truncamiento nuevo viene con él.
- **Identidad.** La semilla de variante es *`sha256(f"{recipe_hash}:{content_hash}:{digest}:{k}")`, el
  digerir el *sha256 del *snapshot  bytes canónicos bajo su etiqueta de ámbito propia, y el tono de
  la variante es *`<hash>-obj<digest>-aug<k>`. Dos ventajas que comparten una imagen bajo geometría de
  #sello diferente es dos variantes con dos limas; bajo la misma geometría - una clase rebautizó, decir -
   son uno , porque los píxeles son. Cada receta sin el paso mantiene *`<hash>-aug<k>`, su semilla,
  sus planes y su informe exactamente tan antes.
- **Negativas.** Una imagen-etiqueta de nivel está rechazada, y no *classifier está servido, como por cada cosecha; una
  3D #sello está rechazada tan por cada paso espacial; un paso que movimientos una #sello antes de que  está rechazado por
  la receta. El editor lo pone primero entre los pasos para aquella razón.

### Componiendo cuatro imágenes: qué sobrevive los azulejos

*`mosaic` *v1 Es el registró *op que *`reads_donors`: cada variante es cuatro imágenes de tren  enladrilló
a uno, la base y tres otros de la misma emisión.  Está embarcado para axial-alineó cajas
(*`bbox`, tarea *`detect`) y para el *`ultralytics`, *`coco` y *`voc` formatos, los cuales declaran
*`writes_composites` -  escriben las cajas de una imagen compuesta como los objetos sencillos  son, sin
secuencia o identidad de pista. Cada otra geometría, la tarea o el formato está rechazado, nunca aproximó.

- **La tela y los azulejos.** La tela es la base  es, como la receta  *resize lo dejó. Un centro
  *`(centre_x, centre_y)` está dibujado en píxeles enteros en la mitad media de cada eje, así que cada azulejo es
  no-vacío, y cortes él a cuatro cuadrantes. La base y los tres donantes están tratados a los
  cuadrantes por un sorteo sobre la corriente propia del paso, aritmética de entero sólo. Cada fuente - después de que el mismo
   *resize - es *scaled uniformemente para cubrir su azulejo y cortado en su centro. Los récords de sorteo, por
  azulejo, la fuente (0 es la base, 1 a 3 los donantes en el *snapshot  orden), el azulejo, el *scaled
  medida y el offset de cosecha, así que la #motor está entregada el *placement y nunca escoge uno.
- **Los donantes.** El grupo es cada contenido distinto  *hash del** pliegue de tren de **la misma emisión,
  imágenes de base sólo y nunca una variante, la base  propio *hash dejó fuera; una imagen aguantada bajo varias
  ventajas cuenta una vez, y sus #sello son aquellas  del primera tal ventaja en el manifestar es orden.
  *`select_donors` Ordena el grupo por contentar *hash, así que ningún conjunto u orden de mapa logra la elección, y
  toma los primeros tres sitios de un *Fisher-*Yates *shuffle cuyas palabras son las primeras palabras  de la corriente del
  paso, él sembrado de la semilla de variante. Validación e imágenes de prueba nunca son
  donantes, así que un modelo nunca trenes en un píxel de sus pliegues de evaluación propios.
- **Las cajas.** Una caja es *scaled a su azulejo por la misma aritmética como sus píxeles y *clipped al
   azulejo.  Está mantenido cuándo al menos *`min_visible` de su área, como *scaled a la tela, mentiras en
  el azulejo, y contó **clipped* cuándo el borde del azulejo tomó cualquiera de él; *otherwise  es **discarded*.
  Los dos están contados aparte: el informe  *`augment_clipped_annotations` y
  *`augment_dropped_annotations` aguantarles encima cada variante escrita, y la pérdida está consentida a
  con *`allow_lossy` siempre que una caja es *clipped o *discarded, antes de cualquier salida existe. Las cajas de
  un donante están juzgadas contra la medida propia del donante, así que la caja de un donante nunca es aguantado a la base es.
- **Anotación *ids.** La #sello de una variante compuesta es *`"{annotation id}-mos{k}-{base asset id}"`
  dónde la anotación *id es la fuente  propio, base o donante. Cada rastros de #sello al manifestar
  anotación  provino, la #sello de un donante colocado en dos bases' las variantes es dos #sello , y el
  *ids es igual en cada exportación.
- **Ordenando.** *`mosaic` Es el primer *`augment` paso, precedió sólo por el *resize. Después de que sólo da un paso
   que movimiento ninguna #sello y *`coarse_dropout` puede correr; cualquiera otro paso espacial está rechazado
  por la receta, desde entonces  movería #sello el mosaico ya ha colocado. Un holding de receta
   toma no *`balance`, el cual cuenta una variante como copia de las #sello de una imagen, y una variante de mosaico
  aguanta cuatro imágenes'.
- **Negativas.** Un pliegue de tren de menos que cuatro imágenes distintas - menos que tres junto a la base -
  es *`AugmentationDonorsInsufficient`; una imagen de tren que es un marco de una secuencia, la observación de
  una pista o la #puesto de marco de una fuente, es *`AugmentationTracksUnsupported`; ambos están criados en
  *pre-vuelo y otra vez en exportación, antes de que cualquier cosa está escrita. Un formato sin *`writes_composites`
  está rechazado tan *`format_unsupported`, una geometría otro que una caja como *`geometry_unsupported`, y un
  objetivo que entrena no *`detect` tarea como *`task_unsupported`. Un preestreno de una variante de un holding
  de receta  está rechazado con *`AugmentationPreviewUnsupported` (422): una ventaja no tiene ningún donante, tan
  sólo su variante de base *renders.
- ***Replay Y límites.** Un plan graba los donantes, por contentar *hash y medida, y el sorteo. Un
  *replay escoge los donantes otra vez de la semilla de la variante sobre las imágenes el nombre de planes - las
  imágenes de tren - menos la base, e informa un *`mismatch` para donantes otro que aquellos, en aquel
  orden, para uno ningún *`sources` récords de entrada, o para un *placement aquello no sigue del
  sorteo. No
  embarcado: polígono, máscara, *rotated-cajas, *keypoint, camino y #sello de etiqueta, una verja otro que 2×2, una
  escala aleatoria o aspecto *jitter por azulejo, y donantes de otra emisión o de un pliegue
  de validación.

#### Donante y contrato de apellido

Qué un más tarde *op aquello lee más de una imagen podría construir encima, y tiene que mantener, está declarado una vez de modo que
 un segundo tal *op no inventa su propio:

- Una variante puede depender en varias fuentes. Todo  estuvo hecho de es un ***snapshot** llevado por
  su plan - para *`mosaic` un *`MosaicSnapshot`: la medida de tela y el contenido de cada donante *hash y
  medida - nunca *recomputed del *workspace, así que un *replay necesidades sólo el informe.
- El *snapshot está escogido **río arriba** de muestreo, por una función pura sobre un grupo ordenado y la semilla propia de la
  variante, y entregado a *`sample_plan` como una entrada. El plan es entonces una función de la
  receta, la base, el *snapshot y *`k` sólo.
- El grupo es el pliegue de tren   imágenes de base de una liberan, *minus la base. Nada exterior  es
  un donante , y un grupo demasiado pequeño es una negativa escrita antes de cualquier escribir.
- El tono de contenido lleva el *snapshot es digiere, *`<hash>-mos<digest>-aug<k>`, así que dos bases que
  bytes de acción comparten una variante sólo mientras  comparten los donantes, y *`source_of_content_hash`
  todavía nombra la base.
- Cada #sello de salida mantiene el *id de la anotación  provino, ensanchado por la variante y la
  base, y un formato declara que  puede escribir una imagen compuesta antes de un paso puede componer uno.
- Una #motor que no puede tomar los donantes está rechazado para el *op con *`PreprocessingDriverNotFound`: el
  opcional *`donors` la palabra clave es *introspected tan *`draw` es.

Qué más tardío *multi-operaciones de imagen este contrato admite, y que lo  no, está decidido en
[el #1251 *amendment](architecture/decisions/an-augmentation-is-a-registered-version.md#amendment-mixup-cutmix-and-copy-paste).
Ninguno de ellos está registrado.

### Cambiando valores de píxel: color, tono y cámara

El *ops que valores de píxel del cambio mantienen cada píxel donde  es, así que cada
#sello - una 3D #sello y su calibración inclusivamente - está escrito exactamente como la imagen de base es, y ninguna
#sello es nunca perdió. *`fog` *blends Cada píxel hacia una calima gris ligera uniforme por una densidad dibujada
de una corriente, con Almohada  *`Image.blend`. La alfa está llevada *untouched, y un cambio de color (*`hue_saturation`,
*`channel_shift`, *`grayscale`) deja un cuadro gris como  es, porque  tiene ningún color para cambiar.
*`noise` Está derivado del sorteo sólo: cada muestra es el malo de cuatro bytes de SACUDIDA-256 salida
*keyed por el sorteo  *`key`, cercano a Gaussiano, así que el mismo plan añade el mismo ruido en cada
máquina sin una fuente aleatoria. *`jpeg` Comprime a través del *JPEG *codec en la calidad dibujada;
un *JPEG la fuente vuelve tan aquellos comprimieron bytes ellos más que ser codificados un segundo
tiempo en calidad 95, y cualquiera otra fuente está descodificada de ellos y escritos en su formato propio,
así que los artefactos sobreviven *losslessly. *`downscale` Encoge por cajas *averaging y balanza atrás
*bilinearly.

**El cámara *ops puede esconder cosas pequeñas.** Un empañar, un *smear, ruido, la compresión pesada o una resolución
baja pueden dejar un objeto pequeño o una línea del texto ilegible en una variante mientras su #sello es
todavía escrita, porque nada en los píxeles está juzgado. Mantener su *bounds modesto para *datasets de
objetos pequeños, y preestreno el encuadre más fuerte antes de exportador.

**La niebla pide antes de que él calimas una imagen-etiqueta de nivel.** Su efecto semántico es *`obscures`: una
imagen-clase de nivel puede nombrar el tiempo o visibilidad los cambios de calima - *`clear`, *`sunny`,
*`good_visibility` - y nada en un *schema dice qué clase hace. Así que cada imagen-etiqueta de nivel un
*fogged la variante mantiene está grabado como un *`AugmentLoss` mantenido, no caído: el *resolver jueces *`fog`
encima *`classification` *`conditional` con *`loss_requires_consent`, el informe de exportación da aquellos
copia un *`degraded` fila de su propio con *`augmented_by: fog`,  cuentan en
*`augment_clipped_annotations`, y las necesidades de exportación *`allow_lossy`. Cada otra #sello está escrita
como la imagen de base es, en cuanto a cualquier *op aquí, así que un *dataset de las cajas o las máscaras nunca es pidió. Un *dataset
cuyas etiquetas son tiempo o visibilidad  tendría que dejar *`fog` fuera más que consentimiento.

### Canales de color emotivo aparte

*`chromatic_aberration` Imita el color lateral de una lente *fringing: los movimientos de canal rojos por la
acción dibujada del ancho a lo largo de la dirección dibujada, el canal azul por tanto la otra manera, y
estancias verdes. El movimiento es *bilinear y *sub-píxel, la fila de borde o columna unas hojas de canal está
repetida más que llenados, y la alfa está llevada *untouched; un cuadro gris tiene ningún color para
separar y está mantenido como  es. El atado es doble: *`max_shift` es como máximo 0.5% del ancho, y
el movimiento es *capped en 2 píxeles cualquier el ancho, porque un canal movió más allá ya no sentaría
  bajo las #sello dibujadas encima lo. #Ninguno movimientos de coordenada, así que cada 2D #sello está escrita exactamente
como la imagen de base es y el *op es *lossless. Una 3D #sello está rechazada
(*`geometry_unsupported`): su calibración dice donde cada proyectos de punto, y dos canales de la
variante ya no sienta allí. Desde entonces no mueve ninguna #sello,  puede correr antes de *`object_safe_crop` y
después de que *`mosaic`, como el *ops que valores de píxel del cambio pueden.

Las #motor son *plugins en el *`PreprocessingDriver` puerto, descubierto sobre el
*`visionset.preprocessing` entrada-el punto agrupa los exportadores de manera son, y el *kernel toma casos
de #motor más que nombres. El construido-en Almohada de usos del par, la dependencia de imagen única: un *JPEG
vuelve un *JPEG en calidad 95 con su *chroma *subsampling mantenido, un *PNG un *lossless *PNG, y cualquiera
otro codificando un *PNG. Ningún *metadata viajes.

## Mapas de profundidad a través de una receta

Una imagen es [profundidad *map](architecture/decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md)
pasa por una receta junto a su cuadro, y cada paso dice qué pasa a él como regla declarada,
nunca infirió: un *op  *`depth` en el registro, y *`resampled` para cada *resize estrategia.

| La regla | Da un paso | Lo que el mapa acaece |
| --- | --- | --- |
| *`unchanged` | *`brightness_contrast`, *`hue_saturation`, *`gamma`, *`grayscale`, *`channel_shift`, *`autocontrast`, *`gaussian_blur`, *`motion_blur`, *`noise`, *`jpeg`, *`downscale`, *`coarse_dropout`, *`shadow`, *`vignette`, *`fog`, *`chromatic_aberration` | El mapa como  era. #Ninguno movimientos de píxel, o, para *`chromatic_aberration`, ninguna #sello hace; un *`coarse_dropout` el agujero esconde el cuadro, no la escena, así que la distancia debajo  es todavía midió. |
| *`resampled` | Cada *resize estrategia, *`hflip`, *`vflip`, *`rot90`, *`rotate`, *`translate`, *`zoom`, *`shear`, *`random_crop`, *`random_resized_crop`, *`object_safe_crop` | El mapa llevado a través del mapa propio del paso, más cercano-vecino. |
| *`dropped` | *`perspective`, *`mosaic` | Ningún mapa: las variantes del paso están escritas sin uno. |

**Más cercano-vecino, nunca un *blend.** Cada píxel de salida toma la muestra de fuente bajo *`floor` del
*inverse mapa en su centro, *`(x + 0.5, y + 0.5)`, como máscara , o aguanta ninguna medida (*NaN) dónde
aquel punto es de la fuente - un *letterbox  tampón, la tela un movimiento o unas hojas de turno *bare. Cada
distancia escrita es uno el mapa midió, copió mordió para mordió, y ninguna distancia medida es *blended
con otro o con un desaparecido un. Un espejo, un turno de barrio, un movimientodepíxel entero y una cosecha *permute
o píxeles de corte y es copias exactas; un zum, un turno, un *shear, un *resized cosecha y un *scaling *resize
repetir o *skip píxeles de fuente, así que una superficie más delgada que un píxel puede adelgazar o espesar, como la máscara es
puede. Cada paso *resamples en su propio, en el orden de la receta, como la #motor *resamples el cuadro.
El mapa utiliza la geometría transforma es mapa, así que dónde el filtro de la #motor lee el barrio de
un píxel el mapa puede sentar hasta medio un píxel de él; para un mapadepíxel entero los dos acuerdan
exactamente.

**Por qué un paso afín mantiene los metros.** Un valor es el *z-profundidad del punto un píxel ve, a lo largo del eje de delantero del
cámara. Un mapa afín del plano de imagen - un espejo, un turno, un movimiento, un zum, un
*shear, una cosecha, un *resize - hojas la tercera fila de la proyección como  era, así que el eje de delantero del cámara
no mueve y cada punto mantiene su *z: un zum hace un cariz de superficie más cercano y deja sus
metros donde  eran. Qué cambios es el *intrinsics la variante necesitaría ser *unprojected,
y ninguna variante lleva una calibración, así que ninguno está falsificado. Un *projective el urdimbre es una vista diferente
de la escena, cuyo *z-las profundidades difieren de los midieron, y un mosaico aguanta cuatro cámaras en un
cuadro, así que ambos son *`dropped`.

**Qué una exportación escribe.** Un mapa llevado está nombrado por el *sha256 de su almacenó bytes y salió
 otra vez de su mapa de fuente y el plan de la variante cuándo el formato lo lee, así que la misma receta
sobre la misma emisión escribe los mismos bytes. Sólo *augmentations caer un mapa, y  atropellan
variantes sólo, así que las imágenes de base mantienen el suyo cualquier cosa los controles de receta. Una emisión que aguanta un mapa
y una receta que aguanta un *`dropped` informes de paso *`depth` en *`uncarried`, y la exportación pide
consentimiento; una receta que lleva cada mapa pide nada y dice tan en *`format_notes`. Un *op unos registros
de versión más tardíos sin nombrar una regla cae el mapa: desconocido es *unsupported. La evaluación
de receta declara el mismo tan *`depth` - los mapas la exportación está entregada, si el formato les
escribe, y los pasos que *resample y caerles - y el editor de receta dice qué *ops gota un.
Un preestreno asoma ningún mapa de profundidad.

## Determinismo, y su alcance

Variante *`k` de una ventaja está sembrada por *`sha256(f"{recipe_hash}:{content_hash}:{k}")`, y cada
sorteo - el brillo y factores de contraste, cuántos turnos de barrio *`rot90` marcas - lee una #puesto
fija de aquel digerir: palabra de brillo 1, palabra de contraste 2, *`rot90` palabra 3. Los sorteos son
*sampled una vez a un **plan**, *`sample_plan(spec, content_hash=, variant=k)`: un congelado
*`VariantPlan` holding un sorteo por *augmentation paso en orden de receta.  Es una función  de la
receta, la imagen y *`k` sólo - y, para un holding de receta *`object_safe_crop`, de la imagen es
[#sello *snapshot](#choosing-the-window-from-the-labels), el cual entonces une la semilla, o para una receta que aguanta *`mosaic` de su
[donante *snapshot](#composing-four-images-what-survives-the-tiles), el cual  no - y ambos la
geometría transforma y la #motor de píxel lo leyó, tan tampoco sorteos para él. Una operación registrada después de estos tres lee su propios
*`StepStream` en cambio - un índice-la secuencia dirigida de palabras derivó de la semilla de variante y el
paso  *`(op, version)` bajo una etiqueta de ámbito - tan debajo una semilla de variante el sorteo de un paso nunca depende
en qué otros pasos los controles de receta: *`rotate` lee su magnitud de palabra 0 como
*`max_degrees · (w + 1) / 2^32` y su signo del abajo mordió de palabra 1, y *`vflip` y
*`grayscale` sorteo nada. Un ató dibujado tan *`(0, max]` lee su palabra como *`max · (w + 1) / 2^32`, así que
nunca es 0; *`coarse_dropout` lee cuatro palabras por agujero - ancho, cota, entonces dónde él mentiras.
La semilla digiere la receta *hash, así que cambiando los pasos
todavía cambia cada variante, como siempre tiene. Nada dibuja de una fuente aleatoria global. *`hflip` Dibuja nada y siempre espejos, para la razón *`rot90` nunca
dibuja cero turnos: una variante que salió idéntico a su fuente sería la imagen de base  bajo el nombre de una
variante. La misma receta sobre los mismos bytes
por tanto dibuja la misma variante en cualquier máquina, y la aritmética de geometría es exacta
en todas partes. Esto es la exportación   ruta; el preestreno  *`showcase` modo, describió abajo, es el
 coloca un sorteo está fijado más que sembró.

**Estabilidad de byte está prometida dentro un entorno sólo.** Los píxeles un *resize o unos
productos de trucaje dependen en el *codec y *resampling código que les produjo, así que dos
máquinas con complexiones de Almohada diferente pueden escribir bytes diferentes para la misma variante. Los récords
de informe *`pillow_version` para exactamente esta razón, y un digerir en el informe  *`mapping` es un
hecho aproximadamente uno corrido más que una promesa sobre el próximo.

**Un informe puede ser *replayed.** *`replay_export_report(report, environment)` En el *kernel *re-deriva
cada plan los récords de informe con *`sample_plan`, del informe  propio *spec, y compara él
con el grabado uno. Un plan depende en el *spec, la fuente *hash y *`k` sólo - y en la
#sello *snapshot una versión-4 récords de plan, y el donante *snapshot una versión-6 récords de plan, el cual el *replay lee atrás del plan él - así que un
plan que difiere, o un plan de una receta que lee etiqueta grabar ningún *snapshot, es un *`mismatch`
*wherever el *replay carreras, y así que es un *`recipe_hash` el *spec no produce
 o una variante fuera de *`1..variants_per_asset` - o, en una versión-3 informe de una receta
de equilibrar, fuera de *`1..n` para el *`variants` sus récords de fuente. Los planes también tienen que nombrar cada fila de variante
de *`mapping` exactamente una vez: un plan que pierde, repetido, o nombrando una lima la exportación no escribió es
un *`mismatch`, listado en *`missing_plans`, *`duplicate_plans` o *`unexpected_plans`. Aquello incluye un
vacío *`plans` junto a filas de variante en una versión-2 informe, el cual se contradice más que
registro nada; una receta que escribió ninguna variante *replays tan *`match` con nada comprobó. El *codec y las #motor deciden los bytes,
nunca el plan: cuándo cada partidos de plan pero *`pillow_version` o el nombre o la versión de una #motor
difiere del entorno el *replay carreras en (*`export_environment(drivers)`), el resultado es
*`environment_differs`, con cada diferencia listó, no un *mismatch. *Otherwise  Es *`match`. Una
versión-1 informe, o uno sin una receta, graba ningún plan, y su resultado es *`unrecorded`.
Un *replay planes de controles, no bytes: para comparar los bytes, exportación otra vez en el mismo entorno y
comparar *`mapping`. El sorteo de cada operación registrada es una entrada de plan como cualquier otro, así que los
movimientos, zums, cizalla, cosechas, color, cámara y operaciones de oclusión *replay exactamente como el
original tres , y un informe escrito antes de que les todavía lee y *replays.

*`visionset recipe replay PATH` Y el *MCP herramienta *`replay_export_report` *replay un informe contra
las #motor instaladas dónde  corren, sin inaugurales un *workspace: *`PATH` es el informe él
o el directorio la exportación escribió él a. Ambas respuesta el resultado y cada lista encima; las
#CLI salidas 1 en *`mismatch` sólo. El [*preview](#previewing-a-recipe) de variante *`k` de una imagen
de formación es que variante misma, dibujado del mismo plan, así que una variante grabada puede ser mirada en
otra vez sin exportador.

## *Presets

Un *preset es un listo-receta hecha para una tarea de entrenador común, para empezar un borrador de.  Es un
normal *`RecipeSpec` construido del [*registry](#the-augmentation-registry): escogiendo una copias
su *spec a un borrador, el cual está editado y salvado como cualquier receta, y nada recuerda cuál
*preset una receta salvada provino. Una prueba aguanta que cada *preset es un válido *spec y que el
[*resolver](#which-step-serves-which-label) apoyos cada paso sobre cada clase de #sello el *preset
reclamaciones, bajo cada tarea  alega.

| *Preset | Clases | de tareas | Da un paso | Variantes |
| --- | --- | --- | --- | --- |
| *`classification` | clasifica | clasificación | *`hflip`, *`rotate` *v2 (10°), *`zoom` (0.1), *`brightness_contrast`, *`gamma` | 2 |
| *`detection` | detectar | *bbox | *`hflip`, *`translate` (0.1), *`zoom` (0.2), *`brightness_contrast`, *`gamma`, *`coarse_dropout` (3 agujeros, 0.1) | 3 |
| *`segmentation` | segmento, polígono | semántico, máscara | *`hflip`, *`translate` (0.1), *`zoom` (0.15), *`brightness_contrast`, *`gamma` | 2 |
| *`oriented-detection` | *obb | *obb | *`hflip`, *`vflip`, *`rot90`, *`translate` (0.1), *`brightness_contrast`, *`gamma` | 3 |
| *`d4-rotations` | clasificar, detecta, segmento, semántico, *obb | clasificación, *bbox, *obb, polígono, máscara | *`rot90` | 2 |
| *`d4-reflections` | clasificar, detecta, segmento, semántico, *obb | clasificación, *bbox, *obb, polígono, máscara | *`hflip`, *`rot90` | 2 |
| *`pose` | pose | *keypoints | *`translate` (0.1), *`zoom` (0.15), *`brightness_contrast`, *`gamma`, *`coarse_dropout` (2 agujeros, 0.1) | 2 |
| *`lanes` | - | camino | *`translate` (0.03), *`zoom` (0.05), *`brightness_contrast`, *`gamma`, *`shadow` | 2 |
| *`camera` | cada tarea de imagen | cada 2D amable | *`motion_blur`, *`noise`, *`jpeg` | 2 |

Cada *preset  *`rotate`, *`translate` y *`zoom` conjunto *`fill` a 114, un *letterbox  *default *`pad_value`, así que el
área un movimiento *bares empareja el acolchando; un borrador con otro *`pad_value` necesidades *`fill` cambiados con él.

Qué el catalogar las hojas fuera es deliberadas. Ningún *preset controles un *`recolors` *op, porque una clase
definida por su color - una luz de tráfico  estatal - no sobreviviría uno. Ningún *preset cosechas: una cosecha
pone la medida de la variante y sirve no *classifier. *`coarse_dropout` Viene último, después de cada *op
que puede cortar, y nunca en una segmentación *preset, cuyos polígonos y máscaras  rechaza. *`pose`
Tampoco espejos ni turnos, porque ningún *keypoint *schema dice qué punto acaece qué. *`lanes`
Espejos nada, porque un camino está nombrado para su lado, y mantiene su movimiento y el zum pequeño, porque
un camino unos cortes de mapa está caído totalidad . *`detection` Y *`classification` espejo: una clase nombrada para un
lado - *`left_turn` - necesidades *`hflip` sacados. Un *preset que los cortes todavía necesita *`allow_lossy` en exportación
para qué  corta, como cualquier receta. Ningún *preset saldos.

*`d4-rotations` Y *`d4-reflections` dibujar las simetrías de una plaza, como *presets y no como una
operación, porque una receta aplica cada operación como máximo una vez y un *preset tiene no elección
aleatoria. *`rot90` Sorteos un, dos o tres turnos de barrio, nunca ninguno, tan *`d4-rotations` hace los
tres turnos. *`hflip` Siempre espejos y el *`rot90` después de que  gira uno a tres turnos de barrio,
tan *`d4-reflections` marcas tres de los cuatro espejos; el cuarto, un espejo sencillo, es lo que *`hflip`
sólo da, como en *`classification` y *`detection`. Tampoco dibuja la imagen él. Ambas reclamación
sólo las tareas y clases que acepta *`hflip` y *`rot90`: *`pose` rechaza ambos, *`rot90` rechaza un
camino, y el texto y *panoptic las clases no son alegadas.

*`GET /recipe-presets`, *`visionset recipe presets` (*`--json` para el documento) y el *MCP herramienta
*`list_recipe_presets` listar el catalogar; *`visionset recipe create NAME -p P --preset detection`
almacena una copia, el cual *`--resize`, *`--variants` y *`--balance` ajustar. El editor de receta ofrece
la misma lista.

## Equilibrando clases

Sin un *`balance`, cada imagen de formación coge *`variants_per_asset` variantes. Con uno, la
exportación planea una cuenta por entrenar imagen en cambio, así que una clase los controles de pliegue del tren pocas #sello de
beneficios más copias que uno  aguanta muchos de. Equilibrando carreras sólo cuándo una receta lo pide, y
sólo sobre el pliegue de tren, y sobre las anotaciones una exportación es [clase *selection](releases.md#class-selection) retiene, y un *`class_target` el saldo que nombra una clase la selección saca está rechazado con *`INVALID_CLASS_SELECTION`: validación e imágenes de prueba, la emisión y sus imágenes de fuente nunca
son tocadas, y cada variante está dibujada del mismo [*plan](#determinism-and-its-scope) lo
sería dibujado de sin un saldo.

```json
{
  "target": null,
  "steps": [ { "kind": "augment", "op": "hflip" } ],
  "variants_per_asset": 4,
  "balance": { "policy": "class_target", "targets": { "pedestrian": 400, "cyclist": 200 }, "max_variants": 5000 }
}
```

| Significado | de campo |
| --- | --- |
| *`policy` | *`uniform` cria cada clase hacia la clase más grande del pliegue de tren, contado en #sello. *`class_target` Cria las clases *`targets` nombres hacia las cuentas de #sello  nombra, y objetivos en ninguna otra clase. |
| *`targets` | *`class_target` Sólo: un nombre de clase y su cuenta de #sello del objetivo, al menos 1. Un *`uniform` el saldo nombra ninguno. |
| *`max_variants` | Opcional: el más variantes los sorteos de exportación enteros. |

*`variants_per_asset` Acaece el más variantes cualquiera la imagen coge, y tiene que ser al menos 1. El
plan es una función pura  del manifestar la exportación entrega su formato, los pliegues de la emisión y el
*spec, así que la misma emisión, formato, el objetivo y la receta siempre planean las mismas cuentas:

1. Las #sello de cada clase están contadas en las imágenes de base del pliegue de tren, sobre las #sello la exportación
   escribe: aquellos su objetivo lleva, o sin un objetivo aquellos su formato escribe entero o
   degradó. Una clase las gotas de exportación tampoco pone un objetivo ni dibuja una variante.
2. Cada imagen de formación está conducida por una clase: de las clases  aguanta aquello tiene un objetivo, el
    más lejano bajo su objetivo, como acción de él, liga roto por nombre. Una imagen que aguanta no
   tal clase coge ninguna variante .
3. En rondas, cada imagen cuya clase de conducción es todavía corta de su objetivo coge uno  más variante,
   en manifestar orden, hasta ninguna imagen capacita, *`variants_per_asset` las rondas han corrido, o
   *`max_variants` está logrado. Cada variante cuenta cada #sello los controles de imagen hacia su clase.

Una variante copia cada #sello en su imagen, así que una clase que comparte imágenes con unos aumentos de clase raros
con él: equilibrando **no puede** criar una clase sólo dónde #sello *co-ocurrir, y el plan dice tan
más que esconderlo. Una clase sin #sello en el pliegue de tren no puede obtener muy -  hay
nada para copiar - y estancias en 0 cualquier cosa su objetivo; un objetivo que nombra una clase el *schema no
aguanta, como un *misspelt un, está informado la misma manera más que rechazó. La última imagen concedió puede *overshoot un
objetivo por sus #sello propias, y un tapón puede dejar una clase corta.

El plan está informado, nunca asumió. Un [receta *assessment](#previewing-a-recipe) lleva
*`balance` - la póliza, *`variants`, *`images` (entrenando las imágenes dadas al menos una variante) y
por clase *`before`, *`after` y *`target` - si o no la exportación rechazaría, y los
récords de informe de la exportación igual bajo *`preprocessing.balance`. *`after` Cuenta las copias las
variantes previstas llevan, antes de cualquier pérdida unas causas de paso disipadas, el cual las cuentas junto a él informan.
El [exportación *budget](#the-export-budget), las cuentas de lima de la evaluación y las limas escritas toda
suma igual por-cuentas de imagen. Un [*preview](#previewing-a-recipe) espectáculos cualquier variante
*`1..variants_per_asset` de una imagen, dibujado bajo la receta equilibrada  propio *hash, si o no
el plan da que imagen tantos.

## El pliegue de tren, y nada más

Aumentó las variantes están generadas **para el pliegue de tren sólo**: un modelo nunca tiene que validar en una
variante de una imagen  entrenó encima. Los pliegues son la emisión   receta de ruptura propia sobre su congelado
manifestar - el mismo corte *`GET /releases/{id}/assignment` respuestas - así que unas tierras de variante exactamente
dónde su fuente hace. Una receta que aumenta por tanto requiere una emisión publicada con una
ruptura, y uno sin está rechazado con *`AugmentationRequiresSplit` en *pre-vuelo y otra vez en
exportación. Imágenes de base están escritas para cada ventaja cualquier cosa su pliegue, *resized cuándo la receta dice
tan.

El transformar las carreras **después de** la exportación está angostada a su objetivo. Una geometría el
conjunto de tarea del objetivo no acepta está caído primero, consentido a través de *`allow_lossy` como cada otra gota, así que
un *polyline unas cajas-el objetivo único nunca escribiría no puede hacer *`rot90` residuos. El transformar
carreras antes de que el consentimiento está pedido, así que el informe de la negativa incluye lo que un *cropping *resize cortes fuera;
una receta el transformar residuos francamente (*`AugmentationRequiresSplit`,
*`PreprocessingStepUnsupportedGeometry`, *`AugmentationIncompatible`, *`PreprocessingDriverNotFound`,
*`ExportSourceUnreadable`) todavía pierde a un *unconsented
pérdida de formato, así que una visita quién no ha aceptado que la pérdida está contestada aproximadamente él primero. Cualquier
negativa viene antes de cualquier salida existe.

## Nombrando, contando, y el informe

Una imagen de base mantiene su original-*hash-nombre derivado; variante *`k` es *`<hash>-aug<k>`, con su lima
de #sello nombró la misma manera junto a él - o *`<hash>-obj<digest>-aug<k>` bajo una receta cuyos planes
[leídos *labels](#choosing-the-window-from-the-labels), *`<digest>` el *snapshot  enteros digerir - o
*`<hash>-mos<digest>-aug<k>` debajo uno que [compone *images](#composing-four-images-what-survives-the-tiles),
*`<digest>` el donante *snapshot es. Dentro del *kernel que clave es lo que el
lector de contenido de la exportación resuelve: el *plugin ve uno manifiesta ventaja por archivar para escribir, la base bajo su fuente
*hash y cada variante bajo su *`-aug` tono, compartiendo la fuente  *`asset_id` así que el *plugin  pliegue
propio *lookup mantiene él con su fuente.

*`ExportResult` Separa lo que la emisión aguantada de qué la receta añadió: *`source_file_count`
y *`augmented_file_count` contar las imágenes el *plugin leídos y escribió, y el par de anotación
cuenta las #sello la misma manera; *`file_count` se queda el total de todo escrito, las #sello
y los descriptors incluyeron. *`visionset-export-report.json` Obtiene un *`preprocessing` bloque - *`null` para
una exportación que aplicó ninguna receta. *`dropped_annotations` Y *`clipped_annotations` contar las #sello de la
emisión un *cropping *resize cortados fuera, y cortados abajo y mantuvo; ambos son 0 para cualquier otra
receta. *`augment_dropped_annotations` Y *`augment_clipped_annotations` contar la variante copia un
disipado *augmentation - *`rotate`, o *`coarse_dropout` - cortado fuera o escondido pasado manteniendo, y cortado abajo o
escondido en parte, sobre cada variante escrita:

```json
{
  "preprocessing": {
    "recipe_name": "yolo-640",
    "spec": { "target": "yolo11", "steps": [ … ], "variants_per_asset": 2 },
    "recipe_hash": "…",
    "pillow_version": "12.0.0",
    "mapping": [
      { "file": "images/train/<hash>.jpg", "source_content_hash": "<hash>", "exported_sha256": "…", "variant": 0 },
      { "file": "images/train/<hash>-aug1.jpg", "source_content_hash": "<hash>", "exported_sha256": "…", "variant": 1 }
    ],
    "dropped_annotations": 0,
    "clipped_annotations": 0,
    "augment_dropped_annotations": 0,
    "augment_clipped_annotations": 0,
    "plans": [
      { "content_hash": "<hash>", "variant": 1, "draws": [ { "op": "hflip", "version": 1 } ] }
    ],
    "sources": [ { "content_hash": "<hash>", "asset_ids": [ "…" ] } ],
    "drivers": [
      { "step_kind": "augment", "name": "visionset.preprocessing.pillow.PillowAugmentDriver", "version": "…" },
      { "step_kind": "resize", "name": "visionset.preprocessing.pillow.PillowResizeDriver", "version": "…" }
    ],
    "steps": [
      { "index": 0, "kind": "resize", "name": "resize", "version": null, "applied": 2, "skipped": [] },
      { "index": 1, "kind": "augment", "name": "hflip", "version": 1, "applied": 1,
        "skipped": [ { "reason": "base_image", "images": 1 } ] }
    ]
  },
  "report_version": 3
}
```

Cada fila de *`mapping` rastros una imagen escrita al manifestar ventaja  provino; un *plugin que
nombres sus imágenes después del tono  les leyó debajo está emparejado por nombre, y uno aquello les nombra
su manera propia está emparejada por digerir.

El informe lleva *`report_version`, en su raíz junto al documento de compatibilidad. Un informe
sin el tono es versión 1 y controles sólo los campos encima. Versión 2 añade cuatro más listas a
*`preprocessing`, cada grabados de qué la exportación  propio transforma corrió, no salido otra vez
después:

| Campo | Qué  graba |
| --- | --- |
| *`plans` | El plan cada cual la variante escrita estuvo transformada por: su *`content_hash`, *`variant` y uno dibuja por *augmentation paso, en orden de receta. La receta *hash es el informe  propio *`recipe_hash`, así que un plan no lo repite. Ordenado por fuente *hash, entonces numéricamente por variante. |
| *`sources` | Cada fuente *hash las imágenes escritas estuvieron leídas de, con el *`asset_ids` del manifestar ventajas que control aquellos bytes. *Ids Sólo: una ventaja  *`uri` nunca es grabó. |
| *`drivers` | La #motor que aplicó cada clase de paso: su clase capacitada por módulo, y su *`version` cuándo la #motor declara uno. El construido-en las #motor declaran la versión de la distribución. |
| *`steps` | Por paso de receta, en orden: *`index`, *`kind`, *`name`, *`version` (*augmentations único), cuántos imágenes escritas  era *`applied` a, y cuántos él *`skipped`, por *`reason`. Hoy el razona es *`base_image`: un *augmentation atropella variantes *`1..n` sólo. |

Versión 3 añade lo que un [*balancing](#balancing-classes) la receta planeada, y nada para uno aquello
no equilibra: *`preprocessing.balance` aguanta la póliza, las variantes dibujadas, las imágenes
de formación dadas al menos uno y cada clase  *`before`, *`after` y *`target`, y cada *`sources`
beneficios de entrada *`variants`, la cuenta sus bytes estuvieron dados - la mayoría de cualquier ventaja aguantándoles cogía.
Ambos quedan fuera de la lima cuándo la receta no equilibra.

Versión 4 está escrito sólo por una exportación cuya receta aguanta un paso que lee #sello, si o no
 escribió una variante, y cada otra exportación todavía
escribe versión 3, byte para byte tan antes: cada cual tales beneficios de plan *`objects`, el *snapshot lo era
*sampled de, grabado entero así que un *replay *re-deriva el plan del informe sólo, y cada
fila de variante de *`mapping` beneficios *`objects`, que *snapshot es digiere. Los planes son entonces ordenados por fuente
*hash, digiere y variante, y un *replay los partidos planea a filas por todo tres.

Versión 6 está escrito sólo por una exportación cuya receta aguanta un paso que compone imágenes, y
toma precedencia encima versión 5 y 4: cada cual tales beneficios de plan *`mosaic`, el *snapshot de la tela y los
tres donantes, y su sorteo graba el centro y el cuatro azulejo *placements; cada fila de variante de
*`mapping` beneficios *`mosaic`, que *snapshot es digiere. Los planes están ordenados por fuente *hash, digiere y
variante, como en versión 4. Cada otra exportación escribe la versión siempre hizo, byte para byte.

*`read_export_report` En el *kernel lee un informe de cualquier versión a uno valor
escrito, con los campos más tardíos vacíos para un informe más temprano. Un informe que nombra un *`report_version` más nuevo que
la complexión lee está rechazado con *`EXPORT_REPORT_VERSION_UNSUPPORTED`, llevando *`report_version` y
*`supported_version` en su detalle; un documento que no es un informe está rechazado con
*`EXPORT_REPORT_UNREADABLE`, cuyo mensaje nombra cuántos problemas estuvieron encontrados y donde el primero
es, nunca el valor de ofender. *`visionset recipe replay` Y *MCP  *`replay_export_report` leído un
informe y contestar ambas negativas por código; el RESTO no tiene ninguna ruta que lee uno.

El CLI  *`--json` y *MCP  *`export_release` el resultado lleva *`sources`, *`drivers` y *`steps` tan
escrito, pero en sitio de *`plans` sólo *`plan_count`: un plan por variante es la parte más grande del
informe, y la lista llena es en la lima la exportación escribió.

## *Previewing Una receta

*`POST /projects/{id}/preprocessing-preview` Toma un *spec, una ventaja y un índice de variante y contesta
la imagen y sus anotaciones colocadas, *rendered en la exportación  propio *kernel ruta sobre un un-la ventaja
manifiesta con la ventaja en el pliegue de tren - así que cada variante un *spec declara puede ser mirado en
si o no una emisión existe. La geometría es *`transform_manifest` es y los píxeles
*`transformed_bytes`', ambos leyendo la variante' *`sample_plan`, así que ninguna operación tiene un preestreno de
su propio: variante *`k` de una imagen de formación, *previewed sin *`showcase` y bajo el tapón, es los mismos
 sorteos y los mismos bytes la exportación escribe para él. Sus #sello son la ventaja  es tan  están
ahora, colocados por el mismo plan, así que  emparejan la exportación  único mientras las #sello de la ventaja son todavía
los la emisión congeló y el objetivo de la exportación les mantiene todo. El ente  opcional *`target`
nombres el objetivo de exportación a preestreno para: las #sello son entonces angostadas a qué  lleva por la
función la exportación angosta por, así que un paso que [lee *labels](#choosing-the-window-from-the-labels)
escoge del mismo unos y el preestreno es que la variante de la exportación. Escogiendo la imagen y *`k`
por tanto escoge uno de las semillas deterministas propias de la exportación. La imagen es *capped a 512 píxeles en su lado más largo, #sello
*scaled para emparejar - un *rotated caja por la una proporción del tapón en ambas hachas, así que  se queda un rectángulo y
puede sentar bajo medio un píxel fuera en el eje corto, donde el *capped la medida estuvo redondeada, y una
máscara es *resampled más cercano-vecino al *capped medida, el cual es disipado y un preestreno-único
*resampling - y la
respuesta nunca es *cached: el *spec es la petición  propio. *`width` Y
*`height` es el *rendered medida; *`original_width` y *`original_height` es la medida la ventaja
grabó, y *`frame_index` y *`source_name` decir donde la muestra provino - el marco de un
clip, y el nombre de la fuente  era *ingested de. Cada cual es *null cuándo la ventaja grabó ninguno.
*`export_width` Y *`export_height` es la medida la exportación escribe, y *`downsampled` es cierto cuándo
el tapón encogió la imagen, así que sus bytes no son la exportación es.

La respuesta también dice lo que la variante dibujó y perdió. *`content_hash`, *`recipe_hash` y
*`variant` es el clave el [*report](#naming-counting-and-the-report) récords el plan de la variante
debajo, y *`draws` es que plan: una entrada por *augmentation paso, en orden de receta, con el
paso  *`op`, *`version` y *sampled *`values` - un *nested el valor nombrado por su ruta, una cosecha
*`window.x` o el segundo agujero  *`holes.2.width` - y vacío para la imagen de base. *`losses` Nombra
cada #sello un paso corta fuera (*`dropped`) o cortado abajo y continuó la imagen asomada, con su
*`label_class` y el *`step`: *`resize` para un *cropping *resize, el cual cada imagen de la ventaja
pierde igualmente, o el *op que cortado esta variante sólo; uno etiqueta puede tener una entrada para cada. Bajo
las mismas dos afecciones, las entradas un *op hechos, *summed sobre las imágenes de formación de una emisión y
variantes, es el informe  *`augment_dropped_annotations` y *`augment_clipped_annotations`.
Porque las #sello están tomadas antes del objetivo de una exportación les angosta, una #sello el objetivo caería
 en todo caso todavía puede ser listado; si el objetivo acepta la receta en absoluto es la respuesta de la
evaluación de receta, el cual los espectáculos de navegador junto al preestreno.

El ente también toma *`showcase`, falso por *default. Con él cierto los sorteos de la variante están fijados en
cada paso está declarado fuerza  - *`hflip` y *`vflip` espejo, *`rot90` hace uno acuartela turno,
*`rotate` turnos *`max_degrees` contador-en el sentido de las agujas del reloj, el brillo y el contraste utilizan el llenos *`amount`, y
cada más tardíos *op toma su atado: el más grande *hue turno, *gamma, empaña, *smear, ruido, sombra, *vignette y densidad de niebla, el
más bajo *JPEG calidad y escala, tres beneficios de canal de *`1 + max_shift`, *`1` y *`1 - max_shift`, una
sombra en el borde izquierdo, el rojo movió derecho y azul dejado por *`max_shift` del ancho (como máximo 2 píxeles), *`holes` rectángulos de *`max_size` a lo largo de la diagonal, un movimiento de
*`max_translate` derecho y abajo, un zum en por *`1 + max_zoom`, un horizontal *shear de *`max_shear`, un *keystone cuyas esquinas superiores cada movimiento
*`max_distortion` del lado corto *inward, y
la ventana centrada de *`min_size` o de *`min_area` en la proporción propia del cuadro - así que el cuadro asoma lo que un paso *hace* más que uno sorteo
sembrado de él. Aquello es un preestreno   preocupación sólo: una exportación siempre toma la ruta sembrada encima, y
el *kernel olas los sorteos fijos como uno *sentinel semilla (*`SHOWCASE_SEED`) que cada sorteo
reconoce, *sampled a un plan con *`showcase` conjunto, así que la #motor de píxel y la geometría
transforman todavía acordar a través del mismo código. La respuesta  *`showcase` es cierto sólo para tal
plan, nunca para la imagen de base: un cuadro de escaparate es una ilustración , y ninguna exportación lo escribe.

## Coste medido

En el [grabado *baseline](performance.md#the-recorded-baseline), exportando una emisiónde5,000 imágenes
con *`letterbox` 640*x640, *`hflip` y *`brightness_contrast` en dos variantes escribieron 12,000 imágenes en
93 *s, aproximadamente 31 *ms por imagen de fuente y piso de 500 a 5,000. Con la cremallera la exportación de fondo
añade,  tomó 153 *s y *peaked en 4.1 *GiB de disco extra para una 594 emisión de MB. Una exportación de receta está
aguantada a un [*budget](#the-export-budget) aquello está comprobado antes de que cualquier cosa está escrita. Una evaluación de receta de la misma emisión
tomó 1.7 *s en aquel *baseline, el cual *predates el [evaluación *cache](#the-assessment-cache).

Un *`mosaic` la variante no es encima que *baseline. Cada cual uno lee, descodifica y *resizes sus tres donantes
otra vez, sin *cache compartidos entre variantes, así que  cuesta aproximadamente cuatro imágenes de fuente' obra más que
 uno.

## La evaluación *cache

Evaluando una receta corre el formato, así que  es el diálogo   llamada repetida más lenta. Medido a través de
*`assess_recipe` sobre un real *workspace encima uno *desktop núcleo, una emisión de 20,000 ventajas en el tapón de
ocho variantes tomó 18.8 a 19.6 *s frío, y un repetir de la misma evaluación toma 1.06 a 1.64
*s. El repetir no es gratis:  lee y *parses el manifestar otra vez, juzga las negativas abajo,
construye el clave y *stats cada fuente *blob una vez. Qué él *skips es el transformar y la carrera seca del
 formato, los cuales son casi todos del tiempo frío. Las cuentas son los  la llamada fría produjo, así que
se quedan exactos e iguales a una exportación es.

**Qué está mantenido.** El resultado del transformar y la carrera seca del formato: cualquiera la negativa de receta
 crió, o las cuentas (limas, pliegues, caídos y *clipped #sello) y, para cada imagen distinta
el formato leído, su contenido *hash y cuántas limas  estuvo leído para. Nada más está mantenido, y
el transformado manifiesta no es.

**Qué está contestado en cada llamada.** Las negativas que leídos las #motor instaladas, el
[exportación *budget](#the-export-budget) o *blob medidas: una #motor desaparecida, un paso incompatible, un
escáner en la exportación, una exportación sobre el presupuesto, y un *blob cuya medida no puede ser leída.  Corren
antes del *cache está consultado, así que cambiando las #motor o el presupuesto toma efecto inmediatamente.
*`estimated_bytes` Es *summed del *blob tienda cada vez, así que un *blob aquello va perder después de unas
marcas de evaluación él *null más que repetir su medida vieja. Cada *blob es *stat-*ed una vez por llamada.
Una receta que uno de estos residuos está rechazado *afresh cada vez, y para una negativa de resolución que
incluye correr el transformar primero, porque  tiene que informar el mismo primer infractor una exportación
; un repitió la evaluación rechazada de una emisión muy grande es por tanto no barato.

**El tono.** La emisión *id, su manifestar *hash y receta partida, la receta  canónico *hash
(*`recipe_hash`), el nombre de formato, la clase del exportador y la geometría y la modalidad pone la
exportación entrega su *plugin está leído de, y la definición de objetivo entera más que su nombre. Una
emisión es inmutable y una receta está nombrada por su contenido, así que una entrada sólo contesta las entradas
 estuvo hecho de. Las #motor y el presupuesto no son separar del clave porque nada mantuvo depende encima
les;  están juzgados primero, tan encima.

**Propiedad.** Uno *cache por abierto *workspace, aguantado por *`WorkspaceService.recipe_assessments`. El
servidor de RESTO abre uno *workspace para la aplicación entera y construye un *`ReleaseService` por petición, así que
cada petición comparte el *cache. *MCP Abre un fresco *workspace para cada llamada de herramienta y el CLI para
cada orden, tan tampoco nunca lo pega: su repite corrido el formato otra vez. El *cache vidas en
memoria sólo y es vacío después de un retomar.

**Límites.** Como máximo 256 entradas y un estimados 64 *MiB, menos recientemente utilizados fuera primero. Una entrada
está estimada en 1 *KiB plus 192 bytes para cada imagen distinta el formato leído, así que el casode20,000
imágenes es aproximadamente 3.7 *MiB. Una entrada más grande que el atado está contestado y no mantenido.

**Rutas de fallo.** Las peticiones idénticas concurrentes corren el formato una vez; el otros esperan y compartir
su respuesta. Una negativa de receta del transformar o el formato está mantenido, porque  sigue del
 tono. Cualquiera otro error, como un averiado manifiesta o un formato que accidentes, nunca es mantuvo:
 logra cada visita de esperar y las carreras de llamada próximas otra vez. Un formato instalado bajo un nombre y
clase ya tuvo, con comportamiento diferente, en un proceso de correr no es detectado; retomar el
servidor.

## El presupuesto de exportación

Una receta es donde una exportación multiplica: cada imagen de tren está escrita otra vez para cada variante, hasta
ocho. Una exportación que carreras una receta es por tanto aguantada a un presupuesto, y una exportación sin uno no
es. El *defaults es 100,000 limas y 64 *GiB. La cuenta de lima es el número  de limas distintas la
exportación entrega su formato: uno por ventaja, plus uno más por variante cada tren-ventaja de pliegue coge -
*`variants_per_asset`, o la cuenta un [*balance](#balancing-classes) planes para él -
con ventajas que acción un contenido *hash contado una vez. Un formato que hojas una imagen fuera escribe menos,
así que  es un superior atado, y la negativa dice "hasta". La medida es una estimación  sobre las mismas limas:
cada cual está contado en la medida de la fuente *blob  está hecho de, una variante en su fuente es, leído
del *workspace  *blob tienda porque una emisión manifiesta graba ninguna medida. Un *resize o un
*augmentation *re-codifica, así que las limas escritas puede ser más grande o más pequeño. La evaluación
*`estimated_bytes` sumas las mismas medidas sobre las limas el formato de hecho leído, así que  es la
negativa   cifra menos cualquier cosa las hojas de formato fuera.  Es *null cuándo una fuente *blob falta; el
presupuesto entonces residuos quietos si las medidas sabidas sólo son sobre el límite de byte, y *otherwise los
residuos de exportación en el desaparecidos *blob cuándo  corre.

Sobre cualquier límite la exportación está rechazada con *`ExportBudgetExceeded` (*`EXPORT_BUDGET_EXCEEDED`, 409)
antes de que cualquier cosa está escrita. El mensaje da la cuenta de lima, la estimación y ambos límites, y
nombra el remedio: menos *`variants_per_asset`, o un presupuesto más grande, y para una receta de equilibrar su
*`max_variants` también. El control sienta en el transformar
cada acciones de punto de la entrada, así que el *SDK, RESTO, el CLI y *MCP acuerda, y una evaluación de receta lo
informa como su *`refusal` con el mismo código y frase.

Un servidor, el CLI y *MCP leído *`VISIONSET_EXPORT_MAX_FILES` y *`VISIONSET_EXPORT_MAX_BYTES`, cada cual
un entero positivo; un valor vacío es el mismo tan *unset. El *kernel lee ningún entorno, así que un *SDK
la visita pasa *`ReleaseService(workspace, ExportBudget(max_files=..., max_bytes=...))`. El trabajador
que carreras el trabajo de exportación lee las mismas variables como la ruta que *pre-vuelos él, así que los dos
residuos igualmente. Un servidor no empieza en un valor que no es un entero positivo, y el CLI y
*MCP residuos con *`EXPORT_BUDGET_INVALID` nombrando la variable. A diferencia de los encuadres del ejecutor, estos
no son listados por *`GET /settings`.

Una exportación rechazada No deja ninguna salida: el presupuesto y cada negativa de receta están contestados antes de *`dest`
está creado. Un *plugin o escribir fallo después de que aquello saca, esfuerzo mejor, lo que la llamada añadió a
*`dest`: el directorio él cuando la llamada lo creó, *otherwise rutas únicas que no fue allí
antes de que. Una lima que era allí y que el *plugin *overwrote mantiene su contenido nuevo, archiva logrado
a través de un *symlinked el subdirectorio no es sacado, y directorios de padre crearon para *`dest` estancia.
Una ruta que no puede ser sacado es *logged y no reemplaza el fallo original. Un trabajo
de exportación está anulado entre imágenes: el *kernel llamadas un opcionales *`checkpoint(done, total)` antes de cada
imagen el formato lee, y el punto de asistencia del trabajo cria para parar, el cual saca la salida como cualquier
otro fallo. Memoria mientras exportando no crece con medida de imagen, porque cada imagen está
transformada y escrito antes del próximo está leído;  crece con el número de limas, a través del
manifestar el formato está entregado y el récord mantenido de cada lima para el informe, el cual es *metadata
y no píxeles. *`done` Cuentas las limas distintas leídas y *`total` es el superior atado las cuentas de presupuesto. Un *plugin aquello coge cada excepción tragaría la parón, así que un formato lo deja pase.

## Negativas

| Error | Cuando |
| --- | --- |
| *`PreprocessingRecipeNotFound` | El proyecto no tiene ninguna receta bajo aquel nombre. 404. |
| *`PreprocessingRecipeNameTaken` | Otra receta del proyecto lleva que nombre, o un rebautizar tierras encima uno. Comprobado antes de escribir y rechazado por un índice único, el *`ReleaseTagTaken` forma. 409. |
| *`InvalidName` | El nombre no es una babosa: *lowercase letras, dígitos, puntos, guiones y *underscores, empezando con una letra o dígito, como máximo 64 caracteres. 422. |
| *`VALIDATION_ERROR` | El *spec pausas la gramática: dos *resize pasos, un *resize después de un *augmentation, un *augmentation repetidos, *augmentation pasos con *`variants_per_asset` 0, variantes sin *augmentation paso, un desconocido *`op`, un *`version` el registro no aguanta para él, o un *`params` tono la versión no declara o un valor del tipo incorrecto o fuera de su gama; un *`mosaic` aquello no es el primer *augmentation, está seguido por un paso espacial o comparte una receta con un *`balance`; un *`balance` con *`variants_per_asset` 0, un *`uniform` el saldo que nombra objetivos, un *`class_target` el saldo que nombra ninguno, un nombre de clase vacío, o un objetivo o *`max_variants` abajo 1. La regla que estuvo roto es el mensaje, en las palabras encima. Rechazado por el *spec modelo él, así que cada superficie dice la misma cosa. 422. |
| *`AugmentationRequiresSplit` | La receta aumenta y la emisión estuvo publicada sin una receta de ruptura. Criado en *pre-vuelo y en exportación. 409. |
| *`AugmentationDonorsInsufficient` | La receta aguanta *`mosaic` y los controles de pliegue del tren de la emisión menos que cuatro imágenes distintas. Criado en *pre-vuelo y en exportación, antes de que cualquier cosa está escrita. 409. |
| *`AugmentationPreviewUnsupported` | Un preestreno pidió una variante aumentada de una receta que aguanta *`mosaic`, el cual compone otras imágenes de tren una ventaja no aguanta; su variante de base todavía *renders. 422. |
| *`AugmentationTracksUnsupported` | La receta aguanta *`mosaic` y una imagen de tren es un marco  de una secuencia, una observación de pista o una ocurrencia de fuente. Criado en *pre-vuelo y en exportación, antes de que cualquier cosa está escrita. 409. |
| *`AugmentationIncompatible` | El [compatibilidad *resolver](#which-step-serves-which-label) residuos un paso para una #sello la exportación lleva, para una razón ninguno de las negativas alrededor  nombra. Hoy aquello es uno  causa: el objetivo de la exportación entrena la #sello para una tarea el *op no sirve - un espacial *op sobre *keypoints unos trenes de objetivo para pose, o cualquier *op bajo un objetivo que profundidad de trenes. Lleva cada entrada rechazada como *`offenders`. Criado en *pre-vuelo y en exportación. 409. |
| *`PreprocessingStepUnsupportedGeometry` | Un paso cumplió una geometría fuera del puesto  lo declara puede transformar - cada paso declara *`supported_geometries` la manera un exportador , y hoy las exclusiones son aquellas  la mesa por encima de marcas rechazó: un *`stretch` *resize sobre un *rotated caja, cada *resize sobre una máscara, un *`fill` o *`center_crop` *resize sobre un *rotated caja, un *polyline o *keypoints, *`rot90` o *`rotate` sobre un *polyline, y cada paso que movimientos una #sello sobre una 3D #sello (un paso que cambios valores de píxel único pasa uno a través de sin cambios). Lleva *`step`, *`geometry` y el primer *`asset_id`. 409. |
| *`LossyExportNotConsented` | Un *`fill` o *`center_crop` *resize cortes una #sello abajo o fuera, o un *`rotate`, o un *`mosaic` azulejo, cortes o *discards la copia de una variante de uno, y *`allow_lossy` es falso - la misma negativa, y el mismo informe, como formato que no puede llevar una #sello. Criado por *`POST /releases/{id}/export` (antes del trabajo es *queued), el CLI  *`export` y *MCP  *`export_release`, antes de que cualquier cosa está escrita; *`GET /releases/{id}/export-compatibility` y *`--check` respuesta 200 con el informe en cambio. 409. |
| *`ExportSourceUnreadable` | Un paso necesita la medida de píxel de la fuente y el manifestar nunca grabó un, o los bytes de la ventaja están idos. 409. |
| *`ExportBudgetExceeded` | La exportación de receta entregaría su formato más limas, o una medida estimada, que el [exportación *budget](#the-export-budget) deja. Criado en *pre-vuelo y en exportación, antes de que cualquier cosa está escrita; lleva las cuentas y límites. 409. |
| *`PreprocessingDriverNotFound` | Ninguna #motor instalada aplica una clase de paso los controles de receta. Criado en *pre-vuelo cuándo la superficie entrega sus #motor - RESTO, el CLI y *MCP todo  - y en exportar antes de que cualquier cosa está escrita. Un hecho sobre la instalación, no la petición. 500. |

## En cada superficie

| | |
| --- | --- |
| *UI | En la** sección de Exportación de **una emisión, escoger una receta salvada o crear uno de la **lista** de Receta, empezando de un *preset si te gusta; turno encima la clase que equilibra en el editor para ver las #sello de cada clase antes de que y después de que. El diálogo asoma el nombre, modelo, *resize, y *augmentation controles encima una página. Cuándo una imagen de formación es disponible, los espectáculos de preestreno cómo la receta lo transforma y estima las cuentas de salida para cada pliegue: escoge uno de las primeras imágenes de formación y una variante para ver exactamente lo que los sorteos de exportación para él, con el *sampled valores y cualesquier #sello cortadas, o cambio a fuerza llena para una ilustración ninguna exportación escribe. Selecciona **Crea receta** o **Salvar cambios** para mantener el borrador. El uso **Edita** o **Eliminar** junto a la receta seleccionada para dirigirlo. Ve [exportando en el *browser](ui.md#the-dataset-its-releases-and-getting-the-data-out). |
| Resto | *`GET /recipe-presets`; *`POST`/*`GET /projects/{id}/preprocessing-recipes`, *`GET`/*`PUT`/*`DELETE /projects/{id}/preprocessing-recipes/{name}`, *`POST /projects/{id}/preprocessing-preview`; *`recipe=` en *`POST /releases/{id}/export` y *`GET /releases/{id}/export-compatibility`; *`POST /releases/{id}/recipe-assessment` jueces un borrador *spec. El trabajo lleva la receta como *snapshot. |
| #Cli | *`visionset recipe create NAME -p P --spec FILE` o *`--resize letterbox:640x640 --augment hflip,brightness_contrast --variants 2 --target yolo11`; *`--preset detection`, *`--balance uniform` o *`--balance class_target:car=500`, *`--max-variants N`; *`recipe presets`, *`recipe list`, *`show`, *`update`, *`delete`; *`recipe assess`; *`export --recipe NAME`; *`recipe replay PATH` *replays el informe de una exportación. Ve [*cli.*md](cli.md#visionset-release-and-visionset-export). |
| *MCP | *`list_recipe_presets`, *`create_preprocessing_recipe`, *`list_preprocessing_recipes`, *`get_preprocessing_recipe`, *`update_preprocessing_recipe`, *`delete_preprocessing_recipe` (sólo con *`--allow-destructive`); *`assess_recipe` para un borrador; *`recipe` en *`export_release` y *`check_export`; *`replay_export_report` *replays el informe de una exportación. Ve [*mcp.*md](mcp.md#datasets-releases-and-export). |

La mitad de exportación está descrita con el resto de exportador en [emisiones.*md](releases.md#exporting).
