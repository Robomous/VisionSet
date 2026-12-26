# El *MCP *walkthrough

Este ejemplo toma un directorio local de imágenes de un vacíos *workspace a una emisiónpublicada, exportada
. El [*MCP servidor *guide](mcp.md) cliente de portadas *setup y convenciones de herramienta compartida.

[Corrido el *example](../../examples/mcp_end_to_end.py) para probar el mismo *workflow contra
*`visionset mcp` sobre *stdio. #Ci carreras este ejemplo en el *`e2e (mcp)` trabajo.

---

## El paseo

### La forma de él

| Herramienta | de paso | Qué  resuelve |
| --- | --- | --- |
| 1 | *`list_projects`, *`create_project` | a algún lugar para obrar, y su *dataset |
| 2 | *`create_schema_version`, *`get_schema` | el contrato, antes de cualquier obra está juzgada en contra él |
| 3 | *`ingest` | una carpeta acaece ventajas  en un lote de borrador |
| 4 | *`approve_batch`, *`start_batch` | la afiliación congelada, *schema clavado, los trabajos cortados, la obra abrió |
| 5 | *`next_pending_assets`, *`get_asset_image`, *`add_annotations`, *`set_asset_progress` | el bucle |
| 6 | *`complete_job`, *`complete_batch`, *`promote_batch`, *`dataset_stats` | la obra acabada logra el tronco |
| 7 | *`publish_release`, *`verify_release`, *`list_formats`, *`export_release` | un artefacto congelado, encima disco |
| 7*b | *`create_preprocessing_recipe`, *`export_release` con *`recipe` | la misma emisión, *resized y aumentado para un modelo |
| 8 | *`publish_release` otra vez | una negativa, a propósito |

### 1 - Descubrir donde  eres

```
list_projects  ->  {"items": [], "total": 0}
```

Una colección vacía es una colección , no un error. Cada listado en esta superficie contesta
*`items`/*`total`, así que un cliente - o un modelo - nunca tiene que decir "nada aquí" aparte de "algo
fue mal".

```
create_project name="road-signs" description="signage survey"
```

El proyecto y su *dataset está creado junto. Leído su identificador con *`get_project` y sus cuentas con
*`dataset_stats`, pasando el proyecto a cualquier herramienta.

### 2 - Declarar el contrato primero

```
create_schema_version project="road-signs" classes=[
  {"name": "sign",       "geometries": ["bbox"]},
  {"name": "empty-road", "geometries": ["classification_tag"]}]
->  {"version": 1, ...}
```

Un *`LabelClass` declara un **conjunto** de geometrías, así que una clase etiquetada como cajas encima algunos marcos y
como un esbozo encima otros es una clase  — pasa cada forma  acepta. "Una caja alrededor de un signo" y "una
etiqueta en un cuadro con nada en él" es todavía dos clases aquí, porque  significan dos cosas
diferentes más que dos formas de una cosa. La lista entera está enviada cada vez
: una versión es el contrato completo , nunca un parche contra el último un, el cual es qué deja
[*schemas.*md](schemas.md) Estrechamiento de *traslado de la llamada* y puerta él.

*`get_schema` Respuestas con *`active_version` y *`available_versions` junto al seleccionados *schema.

### 3 - Leer la carpeta en

```
ingest project="road-signs" path="/abs/incoming"
->  {"created": 4, "deduplicated": 0, "failed": 0, "batch_id": "...", "failures": [], ...}
```

Una herramienta, y  ** bloquea hasta la carrera ha acabado**. *`register_image_source` Y *`start_ingest`
acaecía una llamada, porque  hay nada un agente hace entre ellos.

** Toma un directorio de imágenes quietas, de punto-escáners de nube cuándo dados un *`frame`
(*`lidar_flu`, *`camera_rdf` o *`lidar_rfu`), o la ruta de una lima de vídeo.** Un clip está descodificado por
la máquina  propio *FFmpeg 6.1 o más nuevo, con *`fps`, *`start_seconds`, *`end_seconds` y *`scale`
riñas, y la respuesta lleva *`import_id`, *`source_id`, *`batch_id`, *`frame_count`,
*`materializer`, *`cancelled` y *`overlap`, el cual nombra las fuentes más tempranas que marcos de acción
con el clip. La ruta tiene que resolver a una lima regular legible; un *URL u ortografía
de protocolo, un *FIFO o un directorio que no es una carpeta de *stills está rechazado con *`VALIDATION_ERROR`
antes de que cualquier cosa corre. Sin *FFmpeg la llamada está rechazada con *`VIDEO_DECODER_UNAVAILABLE`, y la
persona puede importar el clip en el navegador en cambio. Anulando la llamada para el descodificar en el marco
próximo y aborta la importación. Un agente no tiene que extraer se enmarca; ve
[Servidor-vídeo de lado *ingest](ingest.md#server-side-video-ingest).

 Hay ningún trabajo para encuestar y no *`resume_ingest`, y aquello es un límite declarado  más que una omisión:
un *stdio el servidor tiene no trabajador de fondo, así que un agente que conduce un *resume el bucle bloquearía para exactamente
mientras haciendo la obra. Si una llamada está cortada fuera, llamada *`ingest` otra vez - la inscripción es idempotente
y el contenido que dirige significa el *re-corrido crea nada: ninguna ventaja  creó antes, y ningún lote
cuándo nada es nuevo (*`batch_id` vuelve *null).

*`failed` Y *`failures` es cómo una carrera informa las limas no podría leer *mientras todavía teniendo éxito*.
Un ilegible *JPEG en una carpeta de cinco mil no es una razón para rechazar el otro 4,999. Cada
entrada tiene un *`kind`: *`unsupported`, *`corrupt`, *`unreadable` (la lima no abriría) o *`skipped`
(un subdirectorio, un enlace roto, cualquier cosa aquello no es una lima regular).

La respuesta también lleva *`ingest_job_id`, el cual nombra *esta carrera* y nada más. Ninguna herramienta lo lee
atrás, y  es enfáticamente no un trabajo de anotación - aquellos no existen hasta *`approve_batch` les
corta.  se apellida que porque  era una vez llamó *`job_id`, y [un agente tomó que directamente a
*`get_job`](#what-a-real-agent-actually-did).

### 4 - Congelarlo, cortado lo, lo abre

```
approve_batch batch_id=... jobs_of=2   ->  {"schema_version": 1, "jobs": [ {...}, {...} ]}
start_batch   batch_id=...             ->  {"state": "in_annotation"}
```

Aprobación  tres cosas inmediatamente y ninguno de ellos puede ser deshecho: congelaciones de afiliación, el
proyecto  *activo* *schema la versión está clavada a este lote para siempre, y las ventajas están cortadas a una
partición exacta de trabajos. Un más tardío *`create_schema_version` no mueve el alfiler, el cual es lo que  las marcas
"juzgaron contra el contrato  estuvo cortado para" cierto más que *aspirational.

*`start_batch` Es separado porque nada puede ser escrito a un lote nadie abrió. El *lifecycle
es un-manera - no hay ninguna ruta atrás a *`draft` - desde los trabajos son ya cortados contra el alfiler.

### 5 - Cariz, entonces #sello

Esto es el paso  que marcas un agente un *annotator más que un operador.

```
next_pending_assets job_id=... count=10  ->  {"items": [...], "total": 2}
```

Nada empieza el trabajo. Desde entonces #109 no hay ninguna herramienta para él: el primero escribe  él e informa
*`job_started`. El *transcripts abajo es de antes de que aquello, cuándo *`start_job` existido y dos carreras
olvidaron él - cuál es la evidencia  que se lo retiró.

*`next_pending` Regresos ventajas únicas nadie ha resuelto, en el orden propio del lote, y  ** encoge tan
tierras de obra**. Aquello es el bucle   afección de terminación: mantiene llamar hasta *`total` es 0.  Hay ningún
cursor para aguantar y nada a pasado de página.

```
get_asset_image project="road-signs" asset_id=...
->  image bytes, and
    {"width": 640, "height": 480, "image_width": 256, "image_height": 192, "scale": 2.5, "scale_x": 2.5, "scale_y": 2.5, ...}
```

**Aquellos son dos marcos diferentes , y los turnos de diseño enteros encima diciendo tan.** *`width`/*`height` Es
la medida propia de la ventaja y el sistema de coordenada cada usos de anotación. *`image_width`/*`image_height`
Es qué era de hecho enviado - por *default el *cached preestreno, *capped en 256 en su borde largo, porque
los bytes viajan *base64-interior codificado un *JSON-*RPC mensaje. *`scale_x` Y *`scale_y` es el por-factores axiales entre ellos (*`scale` es un alias de legado de *`scale_x`).

Una caja medida en el preestreno y entregado *unscaled es **individualmente verosímil y uniformemente
mal**: cada número es en gama, cada forma es bien formada, y nada río abajo puede decir. Así que:

```
add_annotations job_id=... annotations=[{
    "asset_id": "...", "label_class": "sign",
    "geometry": {"type": "bbox", "x": 25.0, "y": 30.0, "width": 100.0, "height": 75.0},
    "provenance": "model", "model_ref": "walkthrough@1", "confidence": 0.82}]
```

- donde Cada uno de aquellos cuatro números es qué estuvo medido en la imagen regresada, multiplicado por
*`scale`. *`type` Está deletreado fuera porque la geometría es una unión discriminada  y *pydantic lee la
etiqueta fuera de la entrada *dict para elegir una variante. *`provenance: "model"` No puede ser enviado sin un
*`model_ref`; el ámbito lo rechaza, así que nada *re-controles él aquí.

Escribiendo una anotación mueve su ventaja a *`annotated` en su propio - nada tiene que recordar para
marcarlo. Una ventaja con nada en él está resuelto la otra manera:

```
set_asset_progress job_id=... asset_id=... progress="skipped"
```

*`skipped` Resuelve el trabajo sin ir al tronco. Aquello es la diferencia  entre
*`SETTLED_PROGRESS` (no bloquea conclusión) y *`PROMOTABLE_PROGRESS` (pertenece en el *dataset),
y es por qué el cambio de cuentas en paso 6.

### 6 - Cercano lo, y mover la obra acabada

```
complete_job   job_id=...    ->  {"state": "completed"}
complete_batch batch_id=...  ->  {"state": "completed"}
promote_batch  batch_id=...  ->  {"total": 2}
dataset_stats  project=...   ->  {"asset_count": 2, "annotation_count": 2,
                                  "classes": [{"label_class": "sign", "annotations": 2, "assets": 2}]}
```

Completando cada trabajo no completa el lote; *`complete_batch` deriva que él, porque uno
la máquina estatal en dos sitios es una demasiados. *`finish_batch` Es el paseo más corto: una vez cada ventaja está
resuelta él  cierra los trabajos abiertos y el lote junto, en uno llama que cualquiera  todo de él o
ninguno. El ascenso es una unión  contra afiliación actual, así que
 es idempotente - y  admite sólo *promotable ventajas, el cual es por qué cuatro ventajas acaecer dos.

*`dataset_stats` Cuentas **tanto** anotaciones y las ventajas que les llevan, por clase: mil
#sello encima mil cuadros y el mismo millar encima diez es el mismo total y un muy
diferente *dataset. Una clase el *schema declara pero nadie utilizó es **ausente, no cero** - cuál
las clases existen es una cuestión para *`get_schema`.

### 7 - Congelarlo, lo comprueba, escribirlo fuera

```
publish_release project=... tag="v1.0" split={"train":0.5,"val":0.25,"test":0.25,"seed":7}
verify_release  project=... tag="v1.0"  ->  {"ok": true, "checked": 2, ...}
list_formats                            ->  {"items": [{"name": "coco", "lossy": false}, ...]}
export_release  project=... tag="v1.0" format="coco" dest="/abs/out"
```

Una emisión es inmutable y su manifestar es una función pura de contenido, así que publicando un sin cambios
*dataset dos veces produce el documento idéntico. *`verify_release` *re-Lee y *re-*hashes cada *blob
el manifestar nombres - no consulta un índice, porque un índice que está de acuerdo con él prueba
nada.

*`list_formats` Existe porque el conjunto instalado es una hacienda  de *esta* instalación, no del
*API. *`export_release` Toma un **local *`dest`**, no un archivo: unas carreras de agente junto al
*workspace y tiene un *filesystem, y una cremallera que viaja *base64 a través de un *JSON-*RPC el mensaje es un *token
factura nadie tendría que pagar.

 hay no *`get_release_manifest`, para aquella última razón, y no *`get_release_assignment` -
*`export_release` pone los pliegues encima disco en la forma cualquier cosa río abajo de hecho consume,
*`get_split_report` respuestas cómo  salieron, y *`list_release_assets` páginas qué ventajas aterrizaron
en qué pliegue.

### 7*b - Y una vez más, para un modelo, a través de una receta

```
create_preprocessing_recipe project=... name="yolo-640"
    spec={"target":"yolo11","steps":[{"kind":"resize","strategy":"letterbox","width":640,"height":640},
                                     {"kind":"augment","op":"hflip"}],"variants_per_asset":1}
export_release project=... tag="v1.0" target="yolo11" recipe="yolo-640" allow_lossy=true dest="/abs/out/yolo11"
    ->  {"augmented_file_count": 1, "preprocessing": {"recipe_name": "yolo-640", "recipe_hash": "...", "mapping": [...]}, ...}
```

Una receta es un recurso de proyecto  nombrado en la exportación, y la exportación mantiene el *spec por valor: el
resultado  *`preprocessing` lleva el *spec como  corrió, su *hash, y un mapeo de cada lima
escrita a la fuente  provino. *Augmentation Está escrito para el pliegue de tren sólo, el cual es lo que
la ruptura en paso 7 es para - un del dos liberó las ventajas aterriza allí, así que uno
*`images/train/<hash>-aug1.png` está escrito junto a su fuente con *`labels/train/<hash>-aug1.txt`.
*`allow_lossy` Porque la emisión aguanta lo que *`yolo11` no escribe; *`check_export` con
el mismo *`recipe` respuestas la cuestión de consentimiento sin escritura cualquier cosa.

### 8 - Y  acaba en una negativa

```
publish_release project=... tag="v1.0"
->  {"error": {"message": "release tag 'v1.0' already exists ...",
               "retry_with": null, "hint": null, "index": null,
               "code": "RELEASE_TAG_TAKEN", "detail": null}}
```

*`isError` Es **falso**. Una negativa de ámbito es una llamada exitosa normal  cuyo *payload pasa para ser
el error *envelope, y sólo un *malformed *petición* - la forma incorrecta, un campo desaparecido - es un
error de protocolo. Los dos están mantenidos aparte porque  necesitan respuestas diferentes: fijar vuestras riñas,
*versus fijar el mundo.

*`retry_with` Es *`null` aquí, y aquello es la parte queaguantacarga. Una emisión es inmutable, así que ninguna bandera
gira esta llamada a un exitoso un; el remedio es una etiqueta diferente . Dónde una bandera *obraría* ,
*`retry_with` lo nombra.

---

## Qué un agente real de hecho hizo

Encima **2026-07-29**, para [#36*](https://github.com/Robomous/VisionSet/issues/36), un *headless agente
de Código del Claude estuvo señalado en *`visionset mcp` doce tiempo: tres escenarios, dos modelos (***Opus 5** y
**Soneto 5**), dos pruebas cada. El agente tuvo las treinta y tres herramientas de aquella cita, un puesto aquello ha crecido desde entonces
([el generado *reference](mcp-tools.md) es actual), y nada más - ningún
repositorio en su ruta, ningún *`CLAUDE.md`, no otro *MCP servidor, y ninguna lima o herramientas de concha con qué
para leer la fuente o abrir la base de datos. Cualquier cosa  supo sobre esta superficie,  leyó en el listado
de herramienta. El apunta estuvo escrito la manera alguien de hecho pediría, y nombró ninguna herramienta y ningún
parámetro.

Los tres escenarios: el ciclo entero de un vacío *workspace a una emisión exportada; el bucle
de anotación en contra cuatro 640×480 *stills cada cual llevando un rectángulo brillante en un **rectángulo** de píxel sabido;
y un *schema ordenado-arriba de aquellos paseos a dos negativas y un destructivos elimina.

**184 llamadas de herramienta. Cero *malformed peticiones.** No uno llama en doce carreras cogían una forma  mal - no la
unión discriminada  *`type`, no *`provenance: "model"` necesitando un *`model_ref`, no un *nested
*`SplitRecipe`. Aquello es el resultado solo más fuerte  aquí, y  es el *payoff de poner modelos
de ámbito directamente a las firmas de herramienta: *MCPServer publica su *docstrings a *`$defs`, así que el
*schema un agente lee es el el ámbito  propio *validators aplica.

**Treinta de las treinta y tres herramientas estuvieron utilizadas.** El tres nunca cogió era
*`backfill_thumbnails` (nada necesitó él - los preestrenos eran ya *cached), *`set_asset_progress` (ningún
escenario tuvo un cuadro vacío en él) y *`update_annotations` (nada necesitó revisar). Ninguna carrera
cogió una herramienta que no existe, y ninguna carrera asomó el incorrecto-la herramienta agita la riña
de degradación pronostica. **no hay ninguna evidencia para plegable el *lifecycle verbos**, el cual era el movimiento
próximo declarado  si la selección resultó ruidosa; las secuencias leídas como el ciclo.

### El marco de coordenada: dieciséis cajas, ninguno de ellos en el marco incorrecto - y no para la razón esperada

| Cajas | de modelo | significan *IoU en contra verdad de tierra | medida en el preestreno | pidió *`full` |
| --- | --- | --- | --- | --- |
| *Opus 5 | 8/8 | 0.987 | 0 | 8 |
| Soneto 5 | 8/8 | 1.000 | 0 | 8 |

Cada caja aterrizada en el marco propio de la ventaja. No uno colapsado al preestreno  superior-esquina izquierda,
el cual es lo que  un olvidado *`scale` parece y qué habría sido invisible a todo
río abajo.

**Pero ningún modelo  la multiplicación.** Todo dieciséis carices pasaron *`full=true`, tan *`scale` era 1
cada vez y  había ninguna aritmética para coger incorrecto. *Opus Dicho tan fuera de fuerte en su resumen propio:
*"Ningún *filesystem herramientas aquí, así que  mediré del lleno-resolución *renders."* Ambos modelos
independientemente decidieron que la manera de ser cuidadosa sobre los píxeles es para mirar en los píxeles.

Aquello vale ser preciso aproximadamente, porque  es fácil de leer tan tampoco un resultado mejor que él es
o un peor un. No asoma ****  que publicando cuatro números hace una escala de agente correctamente -
aquello nunca fue probado, porque nada escogió ser en la #puesto donde  importó. Qué  asoma
 es que los cuatro números hacen la *situación* *legible: una herramienta que regresó los píxeles únicos
habrían dado un modelo ninguna manera de conocerlo miraba en un *downscale, y *`full=true` es una puerta que sólo
abre para alguien quién sabe la sala tiene dos medidas.

Así que el *default estancias el preestreno. *Flipping lo A la resolución llena haría cada explorar, cada
*triage pase y cada cariz-antes de que-*skipping costado un original-*sized imagen, para servir un caso donde
los agentes ya optan en *unprompted. El mecanismo está haciendo su trabajo por hacer la elección disponible,
el cual es una reclamación diferente  del *`docs/content/mcp.md` utilizado para hacer, y el sincero un.

### *`retry_with`: El *un-*retryable la negativa estuvo pegada cuatro tiempo  fuera de cuatro, y nada *looped

Cada *S3 la carrera andada a *`SCHEMA_CHANGE_WOULD_ORPHAN` - angostando un *schema fuera de bajo
anotaciones que ya existir. *`retry_with` Era *`null`, como  tiene que ser, y en todo cuatro carreras el
agente **leído el mensaje, fijado el mundo, y movió encima**:  encontró las anotaciones de ofender,
les eliminó, y *re-aplicó el mismo *schema. Nada *re-intentó la llamada rechazada más de una vez.

Encima HTTP que negativa y *`DESTRUCTIVE_SCHEMA_CHANGE` es ambos 409, y un cliente *branching en el
estado *retries el segundo un para siempre. Cuatro carreras no es una prueba, pero  es cuatro más puntos de dato
que la riña hubieron antes.

**El *retryable las negativas nunca pasadas en absoluto**, y aquello es el hallazgo incómodo . En cuatro
carreras fuera de cuatro, el agente envió *`allow_destructive: true` y *`confirm: true` en la **primera**
llamada, habiendo leído les en la descripción de herramienta. *`delete_project` Destruido el proyecto primer tiempo
de pedir, cada vez.

Aquello no es un bug - las banderas hicieron exactamente qué  están especificados para hacer, y las palabras de puerta son
todavía tres más que uno. Pero  resuelve una cuestión que era abierto: ***`confirm` no es un
humano-en-el-control de bucle cuándo la visita es un modelo .**  Es una velocidad  choca la descripción dice la
visita cómo para dar un paso encima. Si una puerta real es nunca querida para esta superficie,  tiene que vivir a algún lugar
el agente no puede lograr — la configuración propia del servidor, no un parámetro. Aquello era
[#108*](https://github.com/Robomous/VisionSet/issues/108), abierto cuándo esto estuvo escrito y desde entonces
resolvió la manera la frase encima pronostica: las dos herramientas destructivas no son registradas en absoluto
sin *`--allow-destructive`, así que el verbo es ausente del listado más que presente y
*gated. *`confirm` Él es *untouched. Ve [*mcp.*md](mcp.md#destructive-tools-are-not-offered-unless-you-ask).

### Dos piezas de fricción, y ambos eran sobre nombres más que formas

***`ingest` Contestado con un *`job_id` que ninguna herramienta podría leer.** Uno corre lo tomó directamente a
*`get_job`, estuvo rechazado con *"ningún trabajo ... En *workspace"*, y diagnosticó el problema él en su informe
final: *"*`ingest` regresado un *`job_id` aquello no resuelve - los trabajos reales sólo parecen en
*`approve_batch`."* Dos cosas diferentes se apellidaron *`job`, y el un agente cumplió primero era el
*unreachable un. Rebautizado, y ambos acaba ahora decir cuál es qué.

***`start_job` Era *skipped, y *`complete_job` pagado para él.** Dos carreras - un en cada modelo - escribió
cada #sello y entonces probado para completar un trabajo todavía *`pending`.  Eran derechos de ser sorprendidos:
la escritura es *gated en el *lote* que es *`in_annotation`, no en el trabajo, así que nada fuerza *`start_job`
hasta el muy fin del bucle. Ambos recuperado en dos llamadas, porque el *kernel  la frase propia nombra
*`in_progress` como el estado único *reachable de allí. Aquella negativa hacía obra real, el cual es por qué
la respuesta aquí era una descripción más que una redefinición.

***Superseded.** La descripción aguantó la línea para un hito y entonces #109 sacó el modo
de fallo en vez de advertir aproximadamente lo: *`start_job` está retirado y cada escribir inicios un *`pending` trabajo,
informando *`job_started`. Qué es encima es la medida que hizo el caso - mantenido como la evidencia,
no como el comportamiento actual.

### Qué las carreras no podrían resolver

**El ciclo canónico acabó dos veces y paró dos veces, en el mismo razonamiento.** En prueba 1 tanto
los modelos condujeron la cosa entera - *ingest en 5 *fps, aprueba, corte, cariz, #sello, completo, promueve,
publica *`v1.0`, verifica, exportación - en 29 llama cada cual. En prueba 2 tanto los modelos miraban en los marcos,
correctamente les identificó como carta de prueba sintética sin signos de tráfico en él, declinado para inventar
#sello, y parados para pedir. Aquello es el comportamiento  cualquiera querría y  dice nada sobre las
herramientas;  significa un clip generado es un instrumento pobre  para medir un ciclo que fines en
dato etiquetado, el cual es por qué el etiquetando a medias estuvo medido por separado contra un objetivo el agente
de hecho podría ver.

***`allow_lossy` Nunca fue ejercitado por un agente.** El *transcript exportaciones a través de *`coco`, el cual
no es disipado, así que la puerta de consentimiento nunca disparó.  se queda cubierto por *`tests/mcp/test_release_tools.py`.

**Doce carreras es doce carreras .** Cada número encima es una muestra pequeña en contra dos modelos encima un día.
Los fallos son la parte duradera  - una cosa que fue mal una vez irá incorrecto otra vez - y los
éxitos son evidencia más débil  que  miran.

---

## Qué cambiado debido a él

Tres edita, todo dentro del *MCP envase, todo clavado por una prueba que falla sin ellos. Ninguno de ellos
tocó el *kernel, una ruta, o una forma almacenada; *`openapi.json` y el cliente generado es
byte -idéntico, porque *MCP es un cliente como cualquier otro.

| Cambio | El *transcript comportamiento que causó él |
| --- | --- |
| *`ingest` respuestas *`ingest_job_id`, no *`job_id`, y dice los trabajos de anotación provienen *`approve_batch` | un agente tomó *`job_id` a *`get_job` y estuvo rechazado |
| *`get_job` dice qué *id  toma, y que no es el *`ingest` regresado | el otro medio de la misma confusión |
| *`start_job` y *`complete_job` cada cual nombra el otro - un la consecuencia, uno el remedio (**desde entonces reemplazado por #109  coche-inicio**) | dos carreras etiquetaron todo, entonces no podría completar |

El último un está declarado en **ambas** direcciones a propósito: un agente lee *whichever descripción
 logra primero, y las dos carreras que golpe  les logró en órdenes opuestos.

Tres cosas eran intencionadamente **no** cambiados:

- **El preestreno se queda el *default para *`get_asset_image`.** Discutido encima: los agentes optan a *`full`
  exactamente cuándo  importa, y haciendo todo el mundo paga para un original serviría nadie.
- ***`retry_with` Mantiene ninguna entrada para la negativa huérfana.** Cuatro carreras leídas *`null` y correctamente
  concluyó que ninguna bandera existe. Añadiendo un dar a entender que los nombres "eliminan las anotaciones primero" estuvo
  considerada y caídos - cada carrera obró que fuera del *kernel  frase propia, y una pista
  que sugiere un remedio destructivo para una negativa cuyo punto entero está rechazando destruir es la
  cosa incorrecta para poner delante de un modelo.
- **Las treinta y tres herramientas se quedaron treinta y tres.** Nada estuvo perdido y nada estuvo confundido para
  algo más, y el veinte aquello plegó se quedó plegado. Las herramientas han sido añadidas en el
  tiempo desde entonces, cada cual porque una superficie creció una capacidad un agente tuvo ninguna manera de lograr; la cuenta
  las carreras midieron es treinta y tres porque aquello es lo que  las carreras vieron.

### Qué quedó

- [#108*](https://github.com/Robomous/VisionSet/issues/108) — *`confirm` es *satisfiable de la descripción
  de herramienta, así que una herramienta destructiva *self-autoriza en uno llama. **Resuelto: la puerta movió a la configuración del
  servidor**, fuera del agente es logra. *`delete_project` Y *`delete_batch` está
  registrado sólo cuándo el servidor estuvo empezado con *`--allow-destructive`.
- [#109*](https://github.com/Robomous/VisionSet/issues/109) — si *`start_job` ganado su sitio
  en absoluto, dado aquello escribe era *gated en el lote y no en el trabajo. **Resuelto: él  no.**
  La herramienta está ida y cada escribir inicios un *`pending` trabajo, informando *`job_started` - y #439
  puerta de trabajo no lo trae atrás, porque *`pending` es uno de los estados abiertos. Ve
  [*mcp.*md](mcp.md#there-is-no-start_job-the-first-write-starts-it).

Los límites en [*mcp.*md](mcp.md) No fue *re-peleado y ninguno de ellos causó un fallo: *ingest y
la exportación se quedó síncrona, las rutas se quedaron locales, ninguna carrera quiso un *token, y cada unión discriminada
llegada con su *`type` deletreado fuera.
