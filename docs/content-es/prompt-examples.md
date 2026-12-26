# Ejemplos puntuales: de un vídeo a un *YOLO *dataset

Tres apunta para un agente de codificación con el [*VisionSet *plugin](../../agent-plugins/README.md) o el
[*MCP *server](mcp.md), cada tomando un vídeo a un *YOLO *dataset.  Difieren sólo en qué parte del
 clip es *sampled y qué. Reemplazar las rutas, nombres de clase y números con vuestro propios.

Un vídeo está descodificado en la máquina que carreras *VisionSet por el *FFmpeg instalados allí (ve
[servidor-vídeo de lado *ingest](ingest.md#server-side-video-ingest)). El agente  *`ingest` la herramienta y el
CLI toman las mismas opciones de muestreo:

| Muestreo | CLI | *MCP *`ingest` riña |
| --- | --- | --- |
| Marcos por segundo | *`--fps 2` | *`fps` |
| Una ventana del clip | *`--start-seconds 30 --end-seconds 60` | *`start_seconds`, *`end_seconds` |
| Varios clips de un vídeo | *`--range 10:25 --range 80:95` | *`ranges` |
| Un número exacto de marcos | *`--count 200`, o *`--range 10:25@40` | *`sample_count`, o una cuenta en cada gama |
| más Pequeña almacenado enmarca | *`--scale 50` | *`scale` |

Cada marco mantiene su #puesto y *timestamp en el vídeo, el cual es lo que  marcas la ruptura en
escenario 3 posible.

## Antes de que  empiezas

Carrera *`visionset init` una vez así que un *workspace existe, y puesto arriba de una conexión de inferencia a un
texto-modelo capaz si el agente tiene que *pre-#sello (ve [modelo-asistió *labeling](inference.md)).
*Pre-Las #sello son salida de modelo : el apunta abajo parón para vuestra reseña antes de que cualquier cosa está liberada.

## Escenario 1: el vídeo lleno en una tasa de marco escogida

Lo utiliza cuándo los asuntos de clip enteros y los marcos vecinos son cercanos a duplicados, así que una tasa baja
es bastante.

> Uso *VisionSet para construir un *YOLO *dataset de *`/data/videos/street.mp4`. Crear un proyecto nuevo
> *`street-traffic` con el *bbox coche de clases, motocicleta, camión, autobús y peatón. *Ingest El
> vídeo entero en 2 marcos por segundo, entonces *pre-etiquetar cada marco con un texto-modelo de detección.
> Parón allí y decirme cuántos marcos y cajas  cogías, y empezar la aplicación web así que  les puedo
> revisar. Cuándo  confirmo, completa el lote, publica emisión *`v1` ruptura 70/15/15, y exportación él para
> *YOLO11 a *`/data/exports/street-yolo11`.

El CLI equivalente del *ingest paso:

```bash
visionset ingest /data/videos/street.mp4 --project street-traffic --fps 2 --start
```

Un 48-segundo clip en 2 *fps acaece 96 marcos. Una ruptura aleatoria puede poner cercana-marcos consecutivos
idénticos en pliegues diferentes, así que marcadores de validación miran mejores que  son. Escenario 3 evita aquello.

## Escenario 2: sólo algunos clips del vídeo

Lo utiliza cuándo la mayoría del vídeo es carretera vacía, o  quieres etiquetar casos concretos. Dar el agente
las gamas de tiempo en segundos.

> Uso *VisionSet para construir un *YOLO *dataset de *`/data/videos/street.mp4`, utilizando sólo los tramos
> 12 a 25 segundos y 80 a 95 segundos. Muestra 3 marcos por segundo dentro de aquellos tramos y
> nada exterior les. Crear un proyecto nuevo *`street-events` con el *bbox coche de clases, camión, autobús
> y peatón, *ingest los clips como un lote, y *pre-etiquetarles. Parón y dejado me reseña las
> cajas en la aplicación web. Después publicar emisión *`v1` y exportación él para *YOLO11.

El CLI equivalente del *ingest paso:

```bash
visionset ingest /data/videos/street.mp4 --project street-events \
  --fps 3 --range 12:25 --range 80:95 --start
```

Para uno extiende, *`--start-seconds 12 --end-seconds 25` hace igual.

## Escenario 3: un número exacto de marcos, partidos sin escape

Lo utiliza cuándo  quieres un presupuesto de marcaje fijo, y números de validación sincera de un vídeo solo.

> Uso *VisionSet para construir un *YOLO *dataset de *`/data/videos/street.mp4`. Crear un proyecto nuevo
> *`street-budget` con el *bbox coche de clases, motocicleta, camión, autobús y peatón. *Ingest Exactamente
> 200 marcos extendidos equitativamente sobre el vídeo entero, *scaled a 50 por ciento, y *pre-etiquetarles. Parón y
> dejado me reseña en la aplicación web. Cuándo  confirmo, publica emisión *`v1` ruptura 70/15/15 agrupado por
> secuencia con una medida de bloque de 8, marcos tan vecinos la estancia en una pliega, y leído me el informe
> de ruptura antes de exportador para *YOLO11.

El CLI equivalente:

```bash
visionset ingest /data/videos/street.mp4 --project street-budget --count 200 --scale 50 --start
visionset release publish --tag v1 --project street-budget \
  --split 0.7,0.15,0.15 --group-by sequence --block-size 8
```

*`--group-by sequence` Necesidades *`--block-size`; sin él la emisión está rechazada. El informe de ruptura
lista los bloques por pliegue, las fronteras de bloque que caída entre pliegues, y cualquier clase que pierde de
un pliegue. En clip a escaso una clase rara puede faltar de validación o prueba, así que leídos lo antes de que
 entrenas. Escoger la medida de bloque tan uno bloquea portadas unos cuantos segundos de vídeo en vuestra tasa de marco.

## Qué el agente hace en cada escenario

El *plugin  las destrezas corren los mismos pasos cada vez, así que el puntuales no necesita para nombrar herramientas:

1. *`ingest`: Crear el proyecto y *schema, y *ingest el vídeo con el muestreo  describiste.
2. *`annotate`: Aprueba y empezar el lote, *pre-#sello, y parón para vuestra reseña.
3. *`release`: Confirmar el *pre-*labeled trabajos, llegada el lote con ascenso, y publicar la ruptura.
4. *`export`: Escribir la emisión como *YOLO. Por-confianza de cajas y *provenance tiene no *YOLO campo, así que la
   exportación nombra la pérdida y necesita vuestro consentimiento (*`--allow-lossy` en el CLI). Dice en el puntual que
   la pérdida es aceptable si  quieres el agente para proceder sin pedir.

El *`yolo11` y *`yolo26` los objetivos leídos el mismo *Ultralytics formato, así que uno exporta sirve ambos.

## Puntas para escribir el puntual

- Nombrar las clases y su forma (*bbox) en el puntual; el agente crea el *schema de ellos.
- Decir dónde para parar. Un agente que no es dicho para parar después de *pre-el marcaje llevará encima y la emisión
  etiqueta nadie ha revisado.
- Dar tiempo en segundos del clip, y decir si  son gamas  o una ventana sola.
- Pedir las cuentas después de cada paso.  Son el control más barato  que el muestreo  qué  significaste.
- Para la lista de herramienta llena, ver el [herramienta *reference](mcp-tools.md) y el
  [*MCP *walkthrough](mcp-walkthrough.md).
