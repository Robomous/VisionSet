# Tu primer dataset

Parte de una carpeta de fotos, etiquétalas en el navegador y exporta un dataset en formato YOLO
a partir de una release versionada. Este tutorial usa la versión actual del repositorio de VisionSet.
Las releases anteriores pueden tener otro flujo de inicio de sesión o menos comandos. Consulta la
[guía de instalación](install.md).

Para seguir un flujo similar en Python, usa el [ejemplo ejecutable del SDK](../../examples/thirty_minute_flow.py).

## 1. Crear un workspace

```bash
visionset init ~/datasets/road-signs
cd ~/datasets/road-signs
```

El workspace guarda los metadatos en `visionset.db` y los archivos multimedia en `blobs/`.
Usa un directorio vacío o una ruta que todavía no exista. Ejecuta el resto de los comandos desde
el directorio del workspace.

## 2. Crear un proyecto y definir el esquema de anotación

```bash
visionset project create road-signs
```

Cada proyecto tiene un dataset principal llamado `trunk`. Las releases son snapshots de ese dataset.
Antes de etiquetar, define las clases y la geometría que admite cada una. Guarda este ejemplo como
`schema.json` en el workspace:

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

El comando publica la versión 1 del esquema. Cada versión es inmutable. Puedes ampliar el esquema
en versiones posteriores y conservar las versiones a las que hacen referencia las anotaciones y
releases anteriores. Consulta los [esquemas de anotación](schemas.md).

## 3. Importar una carpeta de imágenes

Guarda las fotos en el directorio `photos/` del workspace o usa la ruta absoluta de tu carpeta:

```bash
BATCH=$(visionset ingest ./photos --project road-signs)
```

VisionSet registra la carpeta como fuente y revisa su primer nivel. Reporta los archivos que no
puede leer y crea un lote en borrador con las imágenes que sí pudo importar. Dentro de un proyecto,
dos archivos con los mismos bytes corresponden al mismo activo. Si vuelves a ejecutar el comando
en una carpeta sin activos nuevos, no se imprime ningún ID de lote.

Si empiezas con un video, ejecuta `visionset server`, abre la vista general del proyecto y
selecciona el clip en Añadir imágenes (Add images). El navegador lo decodifica localmente.
También puedes instalar FFmpeg 6.1 o posterior y ejecutar
`visionset ingest ./drive.mp4 --project road-signs`, que imprime el ID del lote. Para encontrar
el ID de un lote creado desde el navegador, ejecuta `visionset batch list --project road-signs`.
Asigna ese ID a `BATCH` para el siguiente paso. Consulta la
[ingesta de video en el servidor](ingest.md#server-side-video-ingest).

## 4. Abrir el lote para anotación

```bash
visionset batch approve "$BATCH" --jobs-of 100 --start
```

Al aprobar el lote, VisionSet fija la versión activa del esquema del proyecto y lo divide en
tareas de hasta 100 activos. Cada activo pertenece a una sola tarea y esa asignación queda fija
al aprobar el lote. Usa Omitir (Skip) para excluir un activo durante la anotación.

La opción `--start` abre el lote aprobado para anotación. Si prefieres revisar las tareas antes
de empezar, ejecuta `batch approve` sin esa opción y luego `visionset batch start "$BATCH"`.
El lote valida las etiquetas con la versión asignada del esquema. Consulta
[cómo se aplican las actualizaciones compatibles del esquema a los lotes abiertos](batches.md#the-pin-follows-a-widening-version-on-its-own).

## 5. Dibujar las cajas delimitadoras

Inicia el servidor desde el workspace:

```bash
visionset server
```

Abre la [aplicación web local](http://127.0.0.1:8000/app). El servidor inicia sesión
automáticamente en el navegador desde el que se abre la aplicación. Consulta la
[sesión del navegador](auth.md#the-browser-session).

Abre Projects → road-signs, selecciona el lote y abre una tarea. Selecciona `vehicle` o `sign`
en Classes y arrastra el cursor para dibujar una caja alrededor del objeto. Repite el proceso
para cada objeto de la imagen.

| Acción | Control |
| --- | --- |
| Seleccionar una clase | Classes o las teclas numéricas |
| Mover o cambiar el tamaño de una caja | Arrastra la caja o uno de sus controles |
| Eliminar la caja seleccionada | <kbd>Delete</kbd> |
| Deshacer o rehacer | <kbd>Ctrl/⌘ Z</kbd> o <kbd>Ctrl/⌘ ⇧ Z</kbd> |
| Ajustar la imagen a la vista | <kbd>Ctrl/⌘ 0</kbd> |
| Pasar al siguiente activo | Next |

Los cambios se guardan después de una pausa breve. Al cambiar de imagen, la aplicación guarda
primero los cambios pendientes. Para guardarlos de inmediato, presiona <kbd>Ctrl/⌘ S</kbd>.
Revisa el estado de guardado en la barra de herramientas antes de cerrar la página. Usa Skip
para excluir del dataset las imágenes que no quieras incluir. Consulta los
[atajos del editor](annotations.md#keys-are-bound-in-one-place-and-the-table-is-data).

## 6. Cerrar el lote e incorporar los activos al dataset

Cuando todos los activos de cada tarea estén anotados, omitidos o aceptados, vuelve a la terminal:

```bash
visionset batch finish "$BATCH" --promote
```

`finish` completa las tareas pendientes y cierra el lote en una sola transacción. La opción
`--promote` incorpora después al `trunk` los activos anotados y aceptados. Si repites la promoción,
solo se agregan los activos elegibles que todavía no están en el `trunk`. Consulta
[lotes](batches.md#finishing-closes-the-jobs-and-the-batch-together) y [datasets](datasets.md).

## 7. Publicar una release

```bash
visionset release publish --tag v1.0 --project road-signs \
  --split 0.7,0.15,0.15 --seed 42
```

El manifiesto fija los hashes de los archivos multimedia y las etiquetas del `trunk`.
La configuración de la partición indica las proporciones de entrenamiento, validación y prueba,
además de una semilla. VisionSet calcula las asignaciones con el manifiesto. Para una misma semilla,
cada hash de contenido queda en la misma partición, incluidas todas las copias de una imagen.
`visionset release split-report` muestra el resultado.

```bash
visionset release verify v1.0 --project road-signs
```

La verificación vuelve a leer los archivos del manifiesto y calcula sus hashes.
Si la verificación falla, el comando termina con código de salida 1.

## 8. Exportar el dataset

Ejecuta `visionset target list` para ver los formatos de entrenamiento disponibles en tu
entorno. El destino `yolo11` exporta en formato Ultralytics. Revisa el informe de compatibilidad
antes de escribir los archivos. El comando muestra los resultados y termina con código 1 si
la exportación requiere que aceptes la pérdida de información.

```bash
visionset export --project road-signs --release v1.0 --target yolo11 --check
```

Cada línea de etiquetas de Ultralytics contiene el índice de la clase y la geometría.
El formato descarta información como los atributos, la confianza y la procedencia.
Si aceptas esa pérdida, exporta el dataset:

```bash
visionset export --project road-signs --release v1.0 --target yolo11 --out ../road-signs-yolo --allow-lossy
```

Exporta a un directorio fuera del workspace. La salida incluye `data.yaml`, los directorios
de cada partición dentro de `images/` y `labels/`, y `visionset-export-report.json`.
Comprueba que cada partición tenga suficientes imágenes para entrenamiento y evaluación.
El descriptor usa rutas relativas. Puedes mover o renombrar el directorio exportado e iniciar
el entrenamiento desde cualquier directorio pasando la ruta absoluta del descriptor, por ejemplo
`yolo detect train data=/path/to/road-signs-yolo/data.yaml`.

Para conocer otros destinos y estructuras de salida, o aplicar cambios de tamaño y augmentations
durante la exportación, consulta [exportación](releases.md#exporting) y [preprocesamiento](preprocessing.md).

## Siguientes pasos

| Guía | Contenido |
| --- | --- |
| [CLI](cli.md) | Todos los comandos, la opción `--json` para scripts y los tres códigos de salida |
| [MCP](mcp.md) | Cómo conectar un agente al workspace para seguir el mismo flujo y consultar su estado |
| [API REST](api.md) | La interfaz REST y por qué los clientes toman decisiones a partir de `code` |
| [Releases](releases.md) | Manifiestos, particiones y qué información admite cada formato de exportación |
| [Ejemplos](examples.md) | Seis ejemplos ejecutables, incluido este flujo con sus verificaciones |
