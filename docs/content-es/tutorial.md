# Vuestro primer *dataset

Inicio con una carpeta de fotografías, les etiqueta en el navegador, y exportar un *YOLO *dataset de un
*versioned emisión. Estos usos preceptorales la versión de repositorio actual de *VisionSet. Las
emisiones más tempranas pueden tener un signo de navegador diferente-en flujo o menos órdenes. Ver el
[instalación *guide](install.md).

Para seguir el mismo general *workflow en Pitón, ve
[el *runnable *SDK *example](../../examples/thirty_minute_flow.py).

## 1. Un *workspace

```bash
visionset init ~/datasets/road-signs
cd ~/datasets/road-signs
```

El *workspace tiendas *metadata en *`visionset.db` y medios de comunicación en *`blobs/`. Uso un directorio vacío
o una ruta que no existe todavía. Corrido las órdenes restantes del *workspace directorio.

## 2. Un proyecto y un contrato de etiquetar

```bash
visionset project create road-signs
```

Un proyecto tiene uno *dataset, llamó su *tronco*. Las emisiones son *snapshots de aquel comisariados *dataset.
Antes de que marcaje, definir las clases y la geometría dejada para cada clase. Salvar este ejemplo
como *`schema.json` en el *workspace:

```json
{
  "classes": [
    { "name": "vehicle", "geometries": ["bbox"],    "color": "#eb5a47" },
    { "name": "sign",    "geometries": ["bbox"],    "color": "#2a9d8f" }
  ]
}
```

```bash
visionset schema apply schema.json --project road-signs
```

Esto publica *schema versión 1. Cada versión es inmutable. Las versiones más tardías pueden extender el
*schema mientras preservando las versiones que emisiones y anotaciones más tempranas remisión.
Ve [anotación *schemas](schemas.md).

## 3. Punto él en una carpeta de imágenes

Sitio vuestras fotografías en un *`photos/` directorio en el *workspace, o sustituir una ruta absoluta
a vuestro directorio de imagen:

```bash
BATCH=$(visionset ingest ./photos --project road-signs)
```

*VisionSet Registros la carpeta como fuente y escanea su nivel superior.  Informa entradas
ilegibles y crea un lote de borrador para el exitosamente *ingested imágenes. Dentro de un proyecto,
los bytes idénticos identifican la misma ventaja. Corriendo la orden otra vez en una carpeta sin cambios sin
 ventajas nuevas imprime ningún lote ID.

Si  estás empezando de un vídeo, tampoco correr *`visionset server`, abre la visión general de proyecto en el
navegador, y escoger el clip en **Añadir imágenes** (el navegador lo descodifica localmente), o, con *FFmpeg 6.1
o más nuevo instalado, pase la lima a *`visionset ingest ./drive.mp4 --project road-signs`, el cual
imprime el lote ID. Carrera *`visionset batch list --project road-signs` para encontrar un lote ID del
navegador, entonces poner *`BATCH` a aquel ID para el paso próximo. Ve [*ingest](ingest.md#server-side-video-ingest).

## 4. Abierto el lote para anotación

```bash
visionset batch approve "$BATCH" --jobs-of 100 --start
```

La aprobación clava el proyecto  activo *schema versión y particiones el lote a trabajos de hasta
100 ventajas. Cada ventaja pertenece a exactamente un trabajo. La afiliación se queda fijada después de que aprobación.
Uso ***Skip** si una ventaja tendría que ser excluida durante anotación.

El *`--start` la bandera abre el lote aprobado para anotación. Para inspeccionar los trabajos primero, carrera
*`batch approve` sin la bandera, entonces correr *`visionset batch start "$BATCH"`. El lote utiliza su
clavó *schema para validar #sello. Ve [cómo los lotes abiertos siguen compatibles *schema *updates](batches.md#the-pin-follows-a-widening-version-on-its-own).

## 5. Sorteo las cajas

Inicio el servidor del *workspace:

```bash
visionset server
```

Abierto el lugareño [navegador *app](http://127.0.0.1:8000/app). Los signos de servidor en el navegador
 sirve automáticamente. Ve [el navegador *session](auth.md#the-browser-session).

Carretera **de → Proyectos abiertos-signos**, seleccionar el lote, y abrir un trabajo. Escoge **vehículo** o **signo**
de **Clases**, entonces arrastrar una caja alrededor del objeto. Repite para cada objeto en la imagen.

| Control | de acción |
| --- | --- |
| Seleccionar unas Clases | **de clase**, o el Movimiento de |
| tonos del número o *resize una caja | Arrastra la caja o uno de sus mangos |
| Elimina la caja seleccionada | *<kbd>Delete</kbd> |
| Deshacer o rehacer | *<kbd>Ctrl/⌘ *Z</kbd> o *<kbd>Ctrl/⌘ ⇧ *Z</kbd> |
| Cabido la imagen | *<kbd>Ctrl/⌘ 0*</kbd> |
| Movimiento a la ventaja próxima | **Luego** |

Edita salvar después de pausa a escasa. La navegación salva pendiente edita primero, y *<kbd>Ctrl/⌘ *S</kbd>
salva inmediatamente. Control el salvar estado en el *toolbar antes de cerrar la página. Uso ***Skip**
para cualquier imagen  pretendes excluir del *dataset. Ver el [editor *shortcuts](annotations.md#keys-are-bound-in-one-place-and-the-table-is-data).

## 6. Cercano la obra y promoverlo

Una vez cada ventaja en cada trabajo está anotada, *skipped, o aceptado, regreso a vuestro terminal y corrido:

```bash
visionset batch finish "$BATCH" --promote
```

*`finish` Completa los trabajos restantes y el lote en una transacción. El opcional
*`--promote` el paso entonces añade anotado y aceptó ventajas al tronco. Un ascenso repetido
añade sólo ventajas elegibles que falta del tronco. Ve [*batches](batches.md#finishing-closes-the-jobs-and-the-batch-together)
y [*datasets](datasets.md).

## 7. Publicar una emisión

```bash
visionset release publish --tag v1.0 --project road-signs \
  --split 0.7,0.15,0.15 --seed 42
```

El manifestar congelaciones los medios de comunicación *hashes y #sello en el tronco. La receta de ruptura especifica
tren, validación, y proporciones de prueba y una semilla. *VisionSet Computa la tarea del
manifestar, así que una imagen con el mismo contenido *hash siempre va al mismo pliegue para aquella semilla,
y dos copias de una imagen siempre comparte un pliegue. *`visionset release split-report` Espectáculos lo que el
corte vino a.

```bash
visionset release verify v1.0 --project road-signs
```

Verificación *re-lee y *hashes los medios de comunicación nombrados en el manifestar. Unas salidas de verificación falladas
con estado 1.

## 8. Lo exporta

Uso *`visionset target list` para ver el entrenador apunta instalado en vuestro entorno. El
*`yolo11` el objetivo escribe el *Ultralytics formato. Preestreno su informe de compatibilidad antes de
escribir limas. El control imprime sus hallazgos y salidas con estado 1 cuándo la exportación
requiere consentimiento de pérdida.

```bash
visionset export --project road-signs --release v1.0 --target yolo11 --check
```

*Ultralytics Filas de #sello llevan índices de clase y geometría. Exportador a este formato requiere
consentimiento porque información como atributos, confianza, y *provenance está perdido. Si aquella
pérdida es aceptable, exportación:

```bash
visionset export --project road-signs --release v1.0 --target yolo11 --out ../road-signs-yolo --allow-lossy
```

Exportación a un directorio fuera del *workspace. La salida contiene *`data.yaml`, directorios de pliegue
bajo *`images/` y *`labels/`, y *`visionset-export-report.json`. Control que cada pliegue tiene
bastantes imágenes para entrenar y evaluación. El descriptor aguanta no ruta absoluta, así que  puedes entrenar
de cualquier directorio por pasar su ruta absoluta, por ejemplo
*`yolo detect train data=/path/to/road-signs-yolo/data.yaml`, y movimiento o rebautizar la exportación libremente.

Para otros objetivos, diseños, y exportación opcional-cronometrar *resizing o *augmentation, ve
[*exporting](releases.md#exporting) y [*pre-*processing](preprocessing.md).

## Qué para leer luego

| | |
| --- | --- |
| [*cli.*md](cli.md) | Cada orden, *`--json` para *scripting, y los tres códigos de salida |
| [*mcp.*md](mcp.md) | Señalando un agente en el *workspace - el mismo ciclo, con las herramientas para *mirar* |
| [*api.*md](api.md) | La superficie de RESTO, y por qué rama de clientes en *`code` más que en el estado |
| [emisiones.*md](releases.md) | Manifiesta, rupturas, y lo que cada lata de formato de la exportación y no puede llevar |
| [ejemplos.*md](examples.md) | Seis *runnable ejemplos, incluyendo este flujo con sus aserciones |
