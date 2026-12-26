# Actuación

Esta página graba lo que *VisionSet  *SDK los servicios costados en *datasets de una medida sabida, encima uno
máquina nombrada, y los umbrales derivaron de aquellas medidas. Cada número aquí estuvo
medido por *`scripts/bench_baseline.py`, el [grande-*scan](#large-scans) números por
*`scripts/bench_point_clouds.py`, y el [vector *index](#vector-index) números por
*`scripts/bench_vector_index.py`. Nada en esta página alega cualquier cosa sobre una medida que
no fue corrido: el [soportado *envelope](#the-supported-envelope) es el más grande de cada amable aquello
estuvo medido, y cualquier cosa más grande es [no *tested](#not-tested).

## El soportado *envelope

| Forma medida | más Grande | amable |
| --- | --- | --- |
| colección de Imagen | **5,000 imágenes**, 594 MB | 640*x480 *JPEG (*q85, aproximadamente 119 *KB cada cual), 3 cajas por imagen (15,000 #sello), importados como COCO y *ingested como directorio sencillo |
| secuencia Larga | **3,000 marcos**, 276 MB | Un *MOTChallenge secuencia, 640*x360 *JPEG, 12 presente de pistas en cada marco (36,000 siguió cajas) |
| Punto-conjunto de escáner de la nube | **60 escáners**, 115 MB | Binario *PCD, *`x y z intensity` *float32, 120,000 puntos por escanear |
| escáner grande Solo | **10,000,000 puntos**, 160 MB | El mismo *PCD diseño, uno escanea a la vez ([Grande *scans](#large-scans)) |
| *Pre-procesando | **12,000 imágenes escritas** de 5,000 fuentes, 7,000 de ellos variantes | *`letterbox` 640*x640, *`hflip`, *`brightness_contrast`, 2 variantes por ventaja de tren |

Los umbrales abajo aplican a aquellas medidas en aquel hardware. No son una garantía para un
más grande *dataset o una máquina más lenta. El por-el elemento costado de más las operaciones se quedaron planas a través de
500, 2,000 y 5,000 imágenes (ve [*Scaling](#scaling)), así que una estimación áspera para otra medida es
razonable, pero  es una estimación  y no un límite probado.

## Cómo  está medido

```mermaid
flowchart LR
    G["generate data<br/>PIL JPEGs, COCO JSON,<br/>MOT gt.txt, binary PCD"] --> P["parent process<br/>one child per scenario"]
    P -->|"spawn python bench_baseline.py --child"| C["child process<br/>opens the workspace"]
    C --> M["Meter<br/>perf_counter wall time<br/>disk sampler thread"]
    M --> S["kernel services<br/>IngestService, ImportService,<br/>ReleaseService, ..."]
    S --> W[("workspace<br/>visionset.db + blobs/")]
    C -->|"peak RSS, wall, disk, details"| R["result JSON"]
    R --> P
    P --> O["report.json<br/>report.md"]
    P -.->|"SIGKILL halfway"| K["crash child<br/>claimed ingest job"]
    K --> W
```

- **Los datos está generado en tiempo corrido** a un directorio de obra, nunca cometido: *textured *JPEGs con
  grano sembrado (Almohada), una lima de casos de la COCO, un *MOT secuencia con *`seqinfo.ini` y
  *`gt/gt.txt`, y binario *PCD escáners. Cada generador está sembrado, así que dos carreras producen los mismos
  bytes y los mismos pliegues de ruptura.
- **Los servicios reales, no el CLI.** Cada escenario llama el *kernel servicio una ruta de RESTO, CLI
  orden o *MCP llamadas de herramienta, con las mismas riñas unos pases de superficie. La importación es
  *`ImportService.inspect` y entonces *`commit`. La exportación es *`ReleaseService.export` seguido por el
  *`shutil.make_archive` que el *`export.release` carreras de trabajo de fondo, así que su cumbre de disco
  incluye el directorio y la cremallera junta.
- **Un proceso fresco por escenario.** RSS de cumbre es que niño  marcadeagua alta propia
  (*`VmHWM` en *`/proc/self/status`, *`ru_maxrss` donde *`/proc` es ausente), leído después de *`exec`.
  *`ru_maxrss` Sólo llevaría la cumbre del padre a través de *`fork`, así que no es utilizado encima Linux.
   Cubre un escenario y no todo antes de que lo, e incluye inicio de intérprete-arriba e
  importaciones: RSS de un niño antes de que él  cualquier obra es aproximadamente 21 *MiB. La mesa abajo estuvo
  grabada cuándo el niño lee *`ru_maxrss`, el cual pisos cada cifra en la cumbre del padre de
  aproximadamente 44 *MiB en hueva; cada cifra en él es por encima de aquel.
- **Tiempo de #muro cubre la operación sólo.** Abriendo el *workspace y poste-los controles son fuera de
  la región cronometrada (en *`recovery` también: abierto está grabado como *`open_s` y no es en el tiempo de #muro).
  Abriendo un 5,000-ventaja *workspace tomó 8 *ms.
- **Cumbre el disco extra** es el crecimiento más grande  del *workspace más el
  directorio de arañazo del escenario sobre su medida de empezar. Un hilo de dechado anda el árbol cada 250 *ms, reculando fuera
  a veinte tiempo la duración de su último paseo propio así que no puede tomar más de aproximadamente 5% del
   intérprete de la obra cronometrada. Una cumbre más corta que un intervalo puede ser perdido.
- **Cada escenario comprueba su resultado propio** (las ventajas crearon, etiqueta escrito, pliega *summing a
  la emisión, archiva exportado) y la carrera falla si cualquier control falla. Una respuesta incorrecta rápida no
  es grabada.

| Escenario | Lo que carreras |
| --- | --- |
| *`ingest` | *`SourceService.register_images` (o *`register_point_clouds`) entonces *`IngestService.ingest` a un nuevos *workspace |
| *`import` | *`ImportService.inspect` y *`commit`: COCO para imágenes, *MOT para la secuencia |
| *`curate` | Inicio el lote importado y su trabajo, les completa, y *`DatasetService.promote`. Para imágenes, 50 solos-cajas *`AnnotationService.add` las llamadas están cronometradas individualmente primer |
| *`browse` | *`DatasetService.asset_page` con 100 ventajas por página, en hasta 50 offsets extendidos sobre el tronco |
| *`publish` | *`ReleaseService.publish` con un 0.7/0.2/0.1 ruptura |
| *`verify` | *`ReleaseService.verify` (*re-*hash cada *blob) y *`ReleaseService.assignment` (los pliegues de ruptura) |
| *`analytics` | Ver [*Analytics](#analytics) |
| *`assess` | *`ReleaseService.assess_recipe` para *`ultralytics`, frío cronometrado, entonces repetido |
| *`export` | *`ReleaseService.export` como *`ultralytics` (imágenes) o *`mot` (secuencia), entonces cremallera |
| *`export-recipe` | La misma exportación con la receta por encima de |
| *`points` | *`IngestService.points` en el *default presupuestode500,000 puntos para cada frío de escáner, entonces uno escanea 20 tiempo *cached |
| *`recovery` | Ver [Accidente *recovery](#crash-recovery) |

## El grabado *baseline

```
VisionSet 0.0.1b4, every scenario above except analytics, run 2026-11-29
12th Gen Intel Core i7-12700K, 20 logical CPUs, 61.3 GiB RAM
Linux 7.0.0-44-generic x86_64, CPython 3.13.12, work directory on btrfs (NVMe SSD)
uv run python scripts/bench_baseline.py --profile baseline --workdir workspace-data/bench
total 777 s, data generation included
```

La máquina es un compartido *desktop y no fue *otherwise *idle; ve [*Variance](#variance).

| *Dataset | #Muro | de | Escenario de los elementos (*s) | *ms / RSS | de Cumbre del elemento (*MiB) | Cumbre disco extra (*MiB) | Latencia |
| --- | ---: | --- | ---: | ---: | ---: | ---: | --- |
| imágenes-pequeños | 500 | *ingest | 7.58 | 15.2 | 86 | 66 | |
| imágenes-pequeños | 500 | importación | 4.84 | 9.7 | 102 | 65 | |
| imágenes-pequeños | 500 | comisaría | 0.79 | 1.6 | 82 | 1 | anota escribe *p50 2.4 / *p95 2.5 *ms |
| imágenes-pequeños | 500 | explora | 0.16 | 0.3 | 81 | 0 | ventaja página *p50 30.8 / *p95 35.5 *ms |
| imágenes-pequeños | 500 | publica | 0.28 | 0.6 | 87 | 0 | |
| imágenes-pequeños | 500 | verifica | 0.06 | 0.1 | 85 | 0 | |
| imágenes-pequeños | 500 | evalúa | 0.13 | 0.3 | 103 | 0 | |
| imágenes-pequeños | 500 | exportación | 1.27 | 2.5 | 89 | 113 | |
| imágenes-pequeños | 500 | exportación-receta | 17.06 | 34.1 | 113 | 416 | |
| imágenes-medio | 2,000 | *ingest | 26.66 | 13.3 | 100 | 259 | |
| imágenes-medio | 2,000 | importación | 18.59 | 9.3 | 153 | 263 | |
| imágenes-medio | 2,000 | comisaría | 1.63 | 0.8 | 87 | 2 | anota escribe *p50 2.4 / *p95 2.7 *ms |
| imágenes-medio | 2,000 | explora | 0.94 | 0.5 | 86 | 0 | ventaja página *p50 43.1 / *p95 56.9 *ms |
| imágenes-medio | 2,000 | publica | 1.09 | 0.5 | 111 | 2 | |
| imágenes-medio | 2,000 | verifica | 0.27 | 0.1 | 106 | 0 | |
| imágenes-medio | 2,000 | evalúa | 0.63 | 0.3 | 166 | 0 | |
| imágenes-medio | 2,000 | exportación | 5.09 | 2.5 | 108 | 451 | |
| imágenes-medio | 2,000 | exportación-receta | 64.52 | 32.3 | 194 | 1,662 | |
| imágenes-grandes | 5,000 | *ingest | 65.49 | 13.1 | 123 | 645 | |
| imágenes-grandes | 5,000 | importación | 45.68 | 9.1 | 244 | 656 | |
| imágenes-grandes | 5,000 | comisaría | 3.37 | 0.7 | 100 | 3 | anota escribe *p50 2.4 / *p95 2.6 *ms |
| imágenes-grandes | 5,000 | explora | 3.48 | 0.7 | 94 | 0 | ventaja página *p50 60.5 / *p95 88.3 *ms |
| imágenes-grandes | 5,000 | publica | 2.69 | 0.5 | 156 | 5 | |
| imágenes-grandes | 5,000 | verifica | 0.69 | 0.1 | 148 | 0 | |
| imágenes-grandes | 5,000 | evalúa | 1.72 | 0.3 | 281 | 0 | |
| imágenes-grandes | 5,000 | exportación | 12.90 | 2.6 | 146 | 1,128 | |
| imágenes-grandes | 5,000 | exportación-receta | 153.13 | 30.6 | 357 | 4,156 | |
| imágenes-grandes | 5,000 | recuperación | 153.20 | 30.6 | 129 | 324 | |
| secuencia | 3,000 | importación | 61.86 | 20.6 | 401 | 357 | |
| secuencia | 3,000 | comisaría | 1.20 | 0.4 | 89 | 1 | |
| secuencia | 3,000 | publica | 9.52 | 3.2 | 272 | 14 | |
| secuencia | 3,000 | verifica | 0.95 | 0.3 | 269 | 0 | |
| secuencia | 3,000 | exportación | 6.42 | 2.1 | 263 | 525 | |
| Escáners | 60 | *ingest | 4.72 | 78.6 | 85 | 111 | |
| escáners | 60 | puntos | 0.77 | 12.8 | 150 | 0 | fríos *p50 12.7 / *p95 13.3 *ms; *cached *p50 0.3 / *p95 0.4 *ms |
| escáners | 60 | comisaría | 1.08 | 17.9 | 80 | 0 | |
| escáners | 60 | publica | 0.05 | 0.9 | 79 | 0 | |
| escáners | 60 | verifica | 0.07 | 1.1 | 82 | 0 | |

Dentro algunas filas, el tiempo divide como sigue:

- **Importación** en 5,000 imágenes: *`inspect` 7.3 *s y *`commit` 38.4 *s. Para la secuencia: *`inspect`
  4.2 *s y *`commit` 57.7 *s. Unos costes de marco de la secuencia aproximadamente dos veces una COCO imagen porque  lleva
  cuatro tiempo las #sello más la pista y filas de ocurrencia.
- **Exportación** en 5,000 imágenes: el *plugin escribió en 1.7 *s y la cremallera tomó 11.2 *s. Con la
  receta: 93.0 *s escritura y 60.2 *s *zipping.
- **La ruptura** (*`assignment`) tomó 0.11 *s en 5,000 ventajas y 0.38 *s para la secuencia. Verifica
  *re-*hashed 5,000 *blobs (594 MB) en 0.58 *s.
- **La evaluación repetida** en 5,000 ventajas tomaron 1.51 *s en contra 1.72 *s frío en esta carrera, el cual
  *predates el [evaluación *cache](preprocessing.md#the-assessment-cache)
  ([#1293*](https://github.com/Robomous/VisionSet/issues/1293)); con él un repetir *skips el
  formato (20,000 ventajas en 8 variantes a través de *`assess_recipe`: 18.8 a 19.6 *s frío, 1.06 a
  1.64 *s repetido).

### Varianza

La misma máquina, dos carreras de *`--images 5000 --scenarios ingest,recovery` después del *baseline:

| Corrido | *ingest (*s) | recuperación: *re-*ingest (*s) | niño de accidente elemento logrado 2,500 después de que (*s) |
| --- | ---: | ---: | ---: |
| *baseline | 65.5 | 153.2 | 35.8 |
| repite | 68.4 | 64.1 | 88.4 |
| *`--images 2000` | 26.3 | 29.1 | 13.8 |

El *baseline  153 *s la recuperación es un *outlier. En el repetir, *re-*ingesting después del accidente cuesta igual
 como fresco *ingest, y la carrerade2,000 imágenes acuerda. El paso propio del niño de accidente variado por
2.5*x entre carreras que hizo obra idéntica. Aquella propagación en un *desktop aquello no fue *idle es por qué
los umbrales abajo tienen 3*x *headroom y no menos.

### *Re-Verificó

*Re-Corrido encima 2026-11-30 en cometer *`9aaed686`, la misma máquina, la misma orden y el mismo directorio
de obra *filesystem, como uno corrido. Aparte de tres filas, cada *baseline la fila es dentro 10% de la mesa encima en tiempo
de #muro (filas debajo 0.1 *s aparte) y cada RSS de cumbre es dentro 10%; ninguna fila es cercana su techo. El tres:

| *Dataset | Escenario | #muro Grabada (*s) | *Re-#muro corrida (*s) | Nota |
| --- | --- | ---: | ---: | --- |
| imágenes-recuperación | grande | 153.2 | 70.7 | El *re-*ingest es el *outlier descrito encima; 70.7 *s sienta con el repetir corrido  64.1 *s |
| escáners | *ingest | 4.72 | 2.74 | Tres carreras más lejanas de únicos este escenario dio 2.80, 2.82 y 2.85 *s |
| los escáners | comisarían | 1.08 | 0.64 | Tres carreras más lejanas dieron 0.65, 0.65 y 0.64 *s |

La mesadeescáner grande era *re-corrido en el mismo cometer también (una carrera, tres repite): cada vez
es dentro 6% del grabado y cada RSS de cumbre dentro 1 *MiB, incluyendo 429 *MiB para una muestra
de espectador en el 10,000,tapónde000 puntos. La mesa grabada queda tan  era; un más rápido *re-corrido no es
una razón para apretar los umbrales, los cuales existen para absorber la varianza encima. El *re-corrido  *`report.json` no es cometido; las cifras encima están copiadas de él.

### *Scaling

Por-el elemento costado de 500 a 5,000 imágenes, en *ms por imagen:

| Escenario | 500 | 2,000 | 5,000 | Forma |
| --- | ---: | ---: | ---: | --- |
| *ingest | 15.2 | 13.3 | 13.1 | importación |
| lineal | 9.7 | 9.3 | 9.1 | lineal |
| publica | 0.56 | 0.55 | 0.54 | lineal |
| verifica | 0.12 | 0.14 | 0.14 | lineal |
| evalúa | 0.26 | 0.32 | 0.34 | ligeramente *superlinear |
| exportación | 2.5 | 2.5 | 2.6 | lineal (mayoritariamente la cremallera) |
| exportación-receta | 34.1 | 32.3 | 30.6 | ventaja |
| lineal página (una página, *p50 *ms) | 30.8 | 43.1 | 60.5 | crece con el tronco; ve [*Findings](#findings) |
| anotar escribir (una llamada, *p50 *ms) | 2.4 | 2.4 | 2.4 | piso; ve [*note](#annotation-write-re-measured) |

RSS de cumbre crece con el *dataset y no con la obra hecha: la importación utilizó 102, 153 y 244 *MiB
(aproximadamente 30 *KB por ventaja importada arriba de inicio-arriba), y la importación de secuencia, con 12 #sello por
marco, logró 401 *MiB en 3,000 marcos. Disco después de un *ingest o la importación es aproximadamente 1.1 tiempo los
bytes de fuente (almacenados *blobs más *thumbnails y filas). Una exportación brevemente necesita aproximadamente dos veces el
exportó bytes, porque el directorio y su cremallera existen al mismo tiempo. La exportación de receta
*peaked en 4.1 *GiB para una 594 emisión de MB: imágenes de base son *upscaled a 640*x640, el pliegue de tren
obtiene dos variantes cada, y la cremallera pliega aquello.

## Escáners grandes

El grabado *baseline encima es 60 escáners de 120,000 puntos. *`scripts/bench_point_clouds.py`
Medidas el otro fin: uno escanea a la vez, hasta el 10,000,tapónde000 puntos, a través del lector
real (*`StdlibPointCloudProcessor`) y *`IngestService`. Cada repetir de cada carreras de operación en
un proceso de niño fresco, así que un RSS de cumbre es que uno corrido  propio y un más temprano repite queda*overs no
es en él.  Es **RSS de cumbre  por encima de RSS del proceso cuándo la operación empezó**, leído del
*kernel  marcadeagua alta, así que intérprete y coste de importación no son en él. La mesa da el *median
tiempo sobre el repite y la **cumbre** más grande encima les.

**Anfitrión.** 12.º *Gen *Intel(*R) Núcleo(*TM) *i7-12700*K, 20 lógico *CPUs, 61.3 *GiB RAM, Linux
7.0.0-44-genérico, Pitón 3.13.12, *numpy no instalado (el lector es *stdlib), comete *`ebda715e`
con el *benchmark guión él *uncommitted (el informe graba el árbol como sucio). Escáners y
*workspaces era en *btrfs. Uno corrido, tres repite por operación; *p50 es el *median del tres.

| Lima | de escáner *MiB | Operación | *p50 *s | *max *s | RSS de Cumbre *MiB | Resultado |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| 1,000,000 puntos | 15.3 | *ingest | 0.478 | 0.499 | 24.3 | creó 1, falló 0 |
| 1,000,000 puntos | 15.3 | sonda | 0.076 | 0.076 | 20.2 | 1000000 |
| 1,000,000 puntos | 15.3 | *thumbnail | 0.223 | 0.224 | 20.2 | 38,613 *B *JPEG |
| 1,000,000 puntos | 15.3 | muestra-*default | 0.139 | 0.139 | 42.3 | 7.6 *MiB codificado, frío; *cached *p50 1.13 *ms |
| 1,000,000 puntos | 15.3 | muestra-*min | 0.122 | 0.123 | 42.4 | 0.0 *MiB codificado, frío |
| 1,000,000 puntos | 15.3 | muestra-*max | 0.126 | 0.127 | 42.1 | 15.3 *MiB codificado, frío |
| 5,000,000 puntos | 76.3 | *ingest | 1.528 | 1.562 | 88.8 | creó 1, falló 0 |
| 5,000,000 puntos | 76.3 | sonda | 0.374 | 0.388 | 85.0 | 5000000 |
| 5,000,000 puntos | 76.3 | *thumbnail | 1.089 | 1.099 | 84.9 | 38,632 *B *JPEG |
| 5,000,000 puntos | 76.3 | muestra-*default | 0.674 | 0.674 | 228.8 | 7.6 *MiB codificado, frío; *cached *p50 1.25 *ms |
| 5,000,000 puntos | 76.3 | muestra-*min | 0.951 | 1.081 | 228.9 | 0.0 *MiB codificado, frío |
| 5,000,000 puntos | 76.3 | muestra-*max | 0.703 | 0.803 | 229.0 | 25.4 *MiB codificado, frío |
| 10,000,000 puntos | 152.6 | *ingest | 2.773 | 2.873 | 165.4 | creó 1, falló 0 |
| 10,000,000 puntos | 152.6 | sonda | 0.768 | 0.786 | 161.3 | 10000000 |
| 10,000,000 puntos | 152.6 | *thumbnail | 2.025 | 2.082 | 161.2 | 38,610 *B *JPEG |
| 10,000,000 puntos | 152.6 | muestra-*default | 1.290 | 1.293 | 428.8 | 7.6 *MiB codificado, frío; *cached *p50 0.73 *ms |
| 10,000,000 puntos | 152.6 | muestra-*min | 1.261 | 1.373 | 428.6 | 0.0 *MiB codificado, frío |
| 10,000,000 puntos | 152.6 | muestra-*max | 1.350 | 1.369 | 428.3 | 30.5 *MiB codificado, el frío |
| rechazó: 10,000,001 puntos | 0.0 | *ingest | 0.152 | 0.155 | 4.6 | creó 0, falló 1: 10000001 puntos es sobre el 10000000 un escáner puede aguantar |
| rechazado: 10,000,001 puntos | 0.0 | sonda | 0.000 | 0.000 | 0.0 | *UnsupportedMedia: residuos-encima-puntos.*pcd: 10000001 puntos es sobre el 10000000 un escáner puede aguantar |
| rechazado: encima 512 *MiB | 0.0 | *ingest | 0.154 | 0.157 | 4.5 | creó 0, falló 1: 536870976 bytes de dato de punto es sobre el límite |
| rechazó: encima 512 *MiB | 0.0 | sonda | 0.000 | 0.000 | 0.0 | *UnsupportedMedia: residuos-encima-bytes.*pcd: 536870976 bytes de dato de punto es sobre el límite |

Los escáners son binarios *PCD, *`x y z intensity` *float32, deterministas: un bloquede250,000 puntos de un
generador sembrado, repetido con su primer *x *overwritten con el índice de bloque, así que el contenido no es
ruido aleatorio independiente. Cada fila de muestra pasa frío (el punto-muestra *cache está aclarado antes de
cada repetir); *`sample-default` también informa cinco *cached repite. Lee pasar por el *OS página
*cache, tan "frío" significa sólo que *cache está aclarado: el primer leído de un escáner en una máquina recientemente
chutada  también leída el disco, y el guión advierte cuándo el directorio de obra es en *`tmpfs`.
*`ingest` Incluye crear el *workspace, tan en la negativa rema su 4.5 *MiB y 0.15 *s es que
*setup, no un descodificar. Cada fila de negativa graba qué límite disparó, y las parones de guión si no es
 el el escáner estuvo escrito para superar.

```sh
uv run python scripts/bench_point_clouds.py
```

La carrera entera tomó 80 *s aquí. *`--sizes`, *`--repeats` y *`--workdir` cambiar qué  mide;
no es corrido en CI. *Timings Variar entre carreras: un reestrenado bajo otra carga tomó aproximadamente dos veces como
ansia algunas sondas, así que leídos la mesa como uno corrido encima una máquina, no una constante.

Qué los números dicen:

- **El tiempo crece *linearly con puntos.** Un frío *default la muestra es aproximadamente 0.14 *s en 1M, 0.67 *s en 5M
  y 1.3 *s en el 10M tapón; un *thumbnail es aproximadamente 2 *s en el tapón. Una muestra toma el mismo tiempo en
  el presupuesto mínimo (1,000) y el máximo (2,000,000): el coste está descodificando el escáner, no
  adelgazándolo. Un *cached *default la muestra toma aproximadamente 1 *ms en cada medida (0.73 *ms en el tapón).
- **Memoria de cumbre es sobre la medida del descodificó columnas, hasta una muestra está tomada.** *Ingest,
  sonda y *thumbnail *peaked en 161 a 165 *MiB para el 10M escáner, cercano al 153 *MiB lima.
  Una muestra de espectador *peaked en **429 *MiB** allí, aproximadamente 2.8 tiempo la lima. La ruta de muestra descodifica
  el escáner entero a su muestraderesolución llena y adelgaza de aquel.
- **La memoria costada de un 10M escáner es por tanto por encima del "barrio de un *gigabyte" el tapón estuvo
  escogido para mantener descodificado coordina debajo** ([medios de comunicación.*md](media.md#point-cloud-scans)): Aquella cifra
  describe las coordenadas sólo, y una petición de muestra necesitó casi dos veces él (429 *MiB en contra 238 *MiB). El *cache puede
  descodificar dos escáners inmediatamente (*`DEFAULT_CONCURRENT_DECODES`), así que dos peticiones de muestra encima dos diferentes
  10#M escáners podrían necesitar aproximadamente dos veces 429 *MiB. Aquello es aritmética  de una medida, no una
  carrera concurrente medida.
- **En 10#M puntos la muestra llena no es *cached.**  Es 160,000,000 bytes (16 bytes un punto, aproximadamente 153 *MiB) contra un 128 *MiB *cache
  atado, tan sólo la muestra adelgazada está mantenida (el *cache aguantó 7.6 *MiB después del *default presupuesto) y
  cada presupuesto no todavía pedido descodifica el escáner otra vez, 1.3 *s en el tapón. En 5M las #acceso de
  muestra llenas y el *cache aguantó 84 *MiB después del *default presupuesto.
- **Las negativas son baratas.** Un encabezamiento que declara 10,000,001 puntos, y uno declarando 512 *MiB y
  uno señala de dato de punto, está rechazado tan *`UnsupportedMedia` en aproximadamente 0.05 a 0.13 *ms sin
  memoria medible, antes de cualquier punto está leído, cada nombrando su límite propio. Ambas limas son un plus de encabezamiento  4 *KiB; un lector que
  descodificó primero habría criado *`CorruptMedia` en el ente corto. El tapón de byte estuvo medido como
   negativa sólo: ningún escáner de 512 *MiB de dato de punto estuvo descodificado, y con *`x y z intensity` filas
  el 10,000,tapónde000 puntos está logrado en 153 *MiB, mucho tiempo antes de que lo.

Qué esto no asoma: un navegador que dibuja un escáner grande (la tasa de marco del espectador y *GPU la memoria
no es medida aquí); más de uno pide a la vez; un *GPU; un escáner cuyas filas llevan el color o
muchos acolcharon campos; CHAPA o *`binary_compressed` entrada; un disco de hiladura o una máquina más lenta; y el
transporte de RESTO que lleva el 30 *MiB respuestadepresupuesto máximo.

## Índice de vector

*`scripts/bench_vector_index.py` Medidas el índice de vector exacto
([el *decision](architecture/decisions/a-vector-index-is-an-exact-scan-over-stored-embeddings.md))
encima vectores sintéticos sembrados  genera en tiempo corrido, en el almacenado *embedding codificando. Cada carreras
de medida en un proceso de niño fresco, el cual carga cada vector a través del *kernel está comprobado *blob leído y
*`index_entry` (carga), construye *`InMemoryVectorIndex` (complexión), y contesta 20 exacto superior-10 consultas
(consulta), el primer del cual es un vector almacenado  que se tiene que encontrar primero. La carga lee uno lima
local, no uno *blob lima por vector, y no *workspace. Un segundo conjunto de niños construye un real
*workspace de 1,000 y 10,000 ventajas con almacenó vectores (no cronometrados) y cronometra
*`VectorIndexService.build` y *`VectorIndexService.query`; una consulta de servicio lee los tonos actuales del
 proyecto antes de que  puntúa, en cada llamada. RSS de cumbre es el niño   marcadeagua alta entera,
intérprete e importa incluido; *startup RSS es lo que  el niño aguantado antes de cargar.

**Anfitrión.** 12.º *Gen *Intel(*R) Núcleo(*TM) *i7-12700*K, 20 lógico *CPUs, 61.3 *GiB RAM, Linux
7.0.0-48-genérico, Pitón 3.13.12, el árbol de este cambio antes de su comete era
*squashed (los récords de informe él como el árbol sucio en una ramadesde entoncesreescrita comete, *`bff91220`),
2026-12-15. Uno corrido; estos son una máquina
medidas.

| Vectores | *Dim | Carga *s | Complexión *s | Consulta *p50 *ms | Consulta *p95 *ms | RSS de Cumbre *MiB | *Startup RSS *MiB | *Blobs *MiB | Índice encima disco |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 768 | 0.053 | 0.002 | 21.5 | 22.1 | 104.9 | 104.8 | 2.9 | 0 *B |
| 10,000 | 768 | 0.538 | 0.023 | 220.2 | 253.2 | 138.9 | 100.1 | 29.4 | 0 *B |
| 100,000 | 768 | 5.303 | 0.265 | 2,379.1 | 2,438.1 | 516.2 | 119.1 | 294.1 | 0 *B |

| Vectores | *Dim | complexión de Servicio *s | consulta de Servicio *p50 *ms | consulta de Servicio *p95 *ms | RSS de Cumbre *MiB |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 768 | 0.096 | 51.3 | 52.0 | 112.4 |
| 10,000 | 768 | 0.968 | 557.4 | 588.9 | 211.0 |

La carrera entera tomó 101 *s, generación y *workspace *setup incluido. Carga y en-tiempos de consulta de la memoria
crecen *linearly, aproximadamente 24 microsegundos por vector por consulta; la complexión creció sobre *elevenfold por *tenfold
paso. Memoria por encima de *startup es aproximadamente 4 *KiB por vector de 768 valores en 100,000 (los valores son 3
*KiB). Una consulta de servicio tomó aproximadamente 2.4 a 2.5 tiempo un en-consulta de memoria en 1,000 y 10,000 vectores: el
resto es el leído de los tonos actuales, el cual un índice de ventaja hace por la ventaja y un índice de región
hace con una anotación leída por ventaja y una observación leída por 2D anotación además. Un
índice de región no fue medido, y tampoco era una consulta de servicio en 100,000. El índice escribe
nada, así que su encima-medida de disco es 0; **Blobs* es la medida del almacenó vectores  lee. Ningún
índice aproximado estuvo evaluado, tan  hay ningún retirar columna: ninguno es *importable sin añadir
una dependencia.

```sh
uv run python scripts/bench_vector_index.py --workdir workspace-data/bench-vectors
```

*`--sizes`, *`--service-sizes`, *`--dimension`, *`--queries` y *`--k` cambiar qué  mide; no es
corrido en CI.

### Búsqueda de semejanza

Los mismos niños de servicio, después de la complexión cronometrada y consultas, #sello cada ventaja con una boxea y
promover él al *dataset  tronco (no cronometrado), entonces cronometrar *`VectorIndexService.search` por ventaja,
copa 10 sobre el tronco, el ciclismo @subject a través de las ventajas. Una búsqueda construye su índice en cada
llamada, así que  paga una complexión de servicio, la evidencia del alcance leído (una lista de anotación por miembro, y
juzgando cada #sello contra los filtros) y un *ranking cada vez. Uno boxea por la ventaja es el tronco
etiquetado más ligero ; un tronco con más las #sello por imagen paga más para la evidencia leyó.

**Anfitrión.** La misma máquina tan encima, Pitón 3.13.12, un árbol sucio en *`6bef3d30` con este cambio
aplicó, 2026-12-14. Uno corrido, con otra obra, incluyendo carreras de prueba corta, junto a él (media
de carga aproximadamente 5); estos son una máquina   medidas, y la complexión y columnas de consulta de esta
carrera no es los grabados en la mesa encima.

| Vectores | *Dim | complexión de Servicio *s | consulta de Servicio *p50 *ms | consulta de Servicio *p95 *ms | Búsqueda *p50 *ms | Búsqueda *p95 *ms | RSS de Cumbre *MiB |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1,000 | 768 | 0.096 | 50.7 | 52.6 | 366.2 | 404.7 | 128.5 |
| 10,000 | 768 | 0.997 | 570.3 | 594.6 | 4,124.1 | 4,272.2 | 300.5 |

Una búsqueda tomó aproximadamente 2.5 tiempo una complexión de servicio y una consulta de servicio junta en 1,000 vectores y
aproximadamente 2.6 tiempo en 10,000. Esta carrera no divide el resto entre la evidencia leída, la
#sello que juzga y el proyecto y @subject *lookups. Tampoco una búsqueda de región ni una búsqueda en
100,000 vectores estuvo medida. La carrera tomó 758 *s, la mayoría de él etiquetando y marcando 10,000 ventajas
un a la vez para  promoverles.

```sh
uv run python scripts/bench_vector_index.py --sizes 1 --service-sizes 1000,10000
```

## Hallazgos

Ninguno de estos bloques el *envelope encima. Cada cual está grabado con sus números tan no es perdido.
Sólo las entradas abajo quedan abiertas; la anotación escribe latencia que estuvo listado aquí está fijado.

- **Una clase-página de tronco filtrado lee las #sello de cada miembro.** *`DatasetService.asset_page` Con
  *`label_classes` (*`GET /datasets/{id}/assets?label_class=…`) hidratos cada candidato antes de que él
  ventanas. En 5,000 ventajas una página filtrada tomó **1.99 *s *p50 / 2.01 *s *p95**, en contra 60 *ms para
  un *unfiltered página (5 muestras, carrera separada en cometer *`b0ed140f`). El coste es lineal en medida
  de tronco, así que un tronco diez tiempo más grande tomaría aproximadamente 20 *s por petición. El *`q` filtro de nombre toma
  la misma ruta pero parones en la fila de ventaja. *`useDatasetAssetWindow` En *`ui-core` envía este filtro,
  pero ninguna pantalla en este repositorio lo llama todavía.
- **Un *unfiltered página de tronco crece con el tronco.** Cada página lista la afiliación entera y
  el registro de cambio entero antes de que él ventanas, tan *p50 fue de 31 *ms en 500 ventajas a 61 *ms en 5,000.
  Esto es todavía bien dentro de interactivo en el midió medidas.
- **Una evaluación de receta repetida cuesta tanto como el primero cuándo esto estuvo grabado.** 1.51 *s
  en contra 1.72 *s en 5,000 ventajas con 2 variantes. Fijado por el
  [evaluación *cache](preprocessing.md#the-assessment-cache)
  ([#1293*](https://github.com/Robomous/VisionSet/issues/1293)); la mesa encima no es *re-corrido.
- **Una exportación de receta No tuvo ningún presupuesto cuándo esto estuvo grabado.** 5,000 fuentes con 2 variantes escribieron
  12,000 imágenes (10,500 en el pliegue de tren) y *peaked en 4.1 *GiB de disco extra con nada estimándolo
   por adelantado. Es ahora rechazado antes de que  empieza sobre *`VISIONSET_EXPORT_MAX_FILES` o
  *`VISIONSET_EXPORT_MAX_BYTES`, puede ser anulado entre imágenes, y memoria de controles independiente de medida
  de imagen ([#1248*](https://github.com/Robomous/VisionSet/issues/1248)). La mesa encima no es *re-corrido.

### La anotación escribe, *re-midió

La mesa  *`annotate write` las cifras provienen una carrera más tardía que el resto del *baseline: la
primera carrera tomó 11 / 14 *ms (*p50 / *p95) en 500 ventajas y 30 / 63 *ms en 5,000, porque
*`AnnotationService.add`, *`update` y *`delete` *hydrated el trabajo entero (el progreso de cada ventaja)
y el lote entero (cada miembro *id) para contestar una cuestión aproximadamente una ventaja. Ellos ahora leídos el
trabajo y filas de lote, y el progreso de único las ventajas  tocan
(*`UnitOfWork.job_head`, *`batch_head`, *`progress_of`). Máquina misma, *`--scenarios import,curate`
en 500, 2,000 y 5,000 imágenes (*p50 / *p95 *ms):

| Ventajas | Antes de que | Después |
| ---: | ---: | ---: |
| 500 | 4.7 / 7.9 | 2.4 / 2.5 |
| 2,000 | 11.2 / 28.7 | 2.4 / 2.7 |
| 5,000 | 23.2 / 47.7 | 2.4 / 2.6 |

El "antes" la columna era *re-midió el mismo día, de ahí más bajo que la carrera original. La medida de un trabajo
ya no espectáculos en un escribir, así que un importado, *unpartitioned el lote es tan interactivo como
*partitioned un. Qué restos por ventaja tocada es una lista de las anotaciones propias de aquella ventaja, el cual
crece con las #sello en la ventaja y no con el trabajo.

## *Analytics

El *`analytics` el escenario mide lo que un interactivo *analytics costes de sesión a través de
*`AnalyticsService`, después de que *`publish`. No es separar del grabado *baseline encima, el cual *predates
lo, y ningún umbral bajo portadas él todavía. Cinco tiempo encima,  cronometra un *`class_counts` consulta sobre el
tronco, la #martillo-abajo de la selección de aquella respuesta *token (*`resolve_selection`, una página de 50), y una
comparación de la emisión con el tronco (*`compare`, dos medidas). Entonces, en la región cronometrada
también, uno *`quality_issue_counts` consulta en *`compute` modo, el cual descodifica cada imagen o contesta
*`unavailable` sobre el 1,000-la imagen ató. En el *`baseline` perfil sólo, entonces almacena uno aleatorio
vectorde768 dimensiones por ventaja bajo el modelo comisariado y corre uno *`diversity` consulta, fuera de la
región cronometrada, el cual compara cada vector o contesta *`unavailable` sobre el 500-el vector ató.
Bytes de respuesta son la #periodo  de cada respuesta  *JSON, del *kernel modelo. #Ci carreras sólo el
*`quick` perfil, así que la parte de vector está medida sólo por un *`baseline` a carrera le gusta el abajo.

```
VisionSet 0.2.0, the analytics scenario as first added, run 2026-12-14
12th Gen Intel Core i7-12700K, 20 logical CPUs, 61.3 GiB RAM
Linux 7.0.0-48-generic x86_64, CPython 3.13.12, work directory on btrfs (NVMe SSD)
uv run python scripts/bench_baseline.py --profile baseline --only images \
  --scenarios import,curate,publish,analytics --workdir <dir>
```

Estos son una máquina   medidas de uno corrido, con cinco muestras cada, tan *p95 es el más lento
de cinco. No son garantías, y nada aquí estuvo medido encima 5,000 imágenes.

| Consulta | de imágenes *p50 / *p95 (*ms) | #Martillo-abajo *p50 / *p95 (*ms) | Comparación *p50 / *p95 (*ms) | #Muro (*s) | RSS de Cumbre (*MiB) |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 500 | 160 / 212 | 207 / 258 | 189 / 237 | 4.51 | 137 |
| 2,000 | 667 / 796 | 820 / 834 | 782 / 807 | 12.19 | 166 |
| 5,000 | 1,687 / 1,980 | 2,121 / 2,131 | 1,993 / 2,072 | 31.15 | 224 |

| Las imágenes | Descodifican-consulta atada (*s) | Vector-consulta atada (*s) |
| ---: | --- | --- |
| 500 | 1.55, 500 imágenes descodificaron | 2.89, 500 vectores compararon |
| 2,000 | 0.67, *`unavailable`: encima 1,000 imágenes | 0.67, *`unavailable`: encima 500 vectores |
| 5,000 | 1.83, *`unavailable`: encima 1,000 imágenes | 1.71, *`unavailable`: encima 500 vectores |

- **Cada llamada lee el alcance entero**, así que consulta, #martillo-abajo y la comparación crece *linearly con el
  tronco, aproximadamente 0.32 a 0.42 *ms por ventaja. La #martillo-abajo cuesta un poco más de la consulta: lo
  *re-lee el alcance para resolver el *token. Una comparación de una emisión con las medidas de tronco tanto lados
  y tomó aproximadamente 1.2 tiempo una consulta de tronco.
- **Un ató residuos antes de la parte cara, no antes del leído.** Encima 1,000 imágenes nada está
  descodificado y encima 500 vectores nada está comparado, pero los miembros son todavía leídos, así que una negativa
  en 5,000 imágenes tomó 1.7 a 1.8 *s. Aquello es el miembro  leído [*analytics](analytics.md#a-query) los estados es
  *unbounded.
- **Piso de estancia de bytes de respuesta**: aproximadamente 2.1 *KB para una consulta, 3.7 *KB para una página de 50 ocurrencias y
  5.8 *KB para una comparación en cada medida, porque los cubos son por la clase y una página es acotadas.
- **RSS de cumbre** creció de 137 a 224 *MiB con el tronco.  Incluye almacenar un vector por ventaja,
  y en 500 imágenes la descodificación y la comparación de vector.

Nada es *cached entre llamadas, así que una persona *re-*querying después de un editar pagas igual otra vez, y un
*token o cursor *minted antes del editar está rechazado como *stale.

## Umbrales

***Derivation:** Cada techo es **3*x** el valor medido en la medida medida más grande, redondeó arriba
(tiempo de #muro a la totalidad próxima segundo abajo 10 *s y al próximo 5 *s encima; RSS al próximo 10 *MiB).
El techo de #muro de la recuperación utiliza el repetir corrido (64.1 *s) y no el perturbado *baseline (153.2 *s),
el cual todavía cae interior él. El 3*x el factor proviene el [*variance](#variance) observó: la misma
obra en la misma máquina variada por hasta 2.5*x entre carreras. Estos son regresión  *tripwires para
hardware comparable. No son servicio-objetivos de nivel, y  dicen nada sobre más grande
*datasets.

| *Dataset | Techo | de #Muro del escenario (*s) | techo de RSS de la Cumbre (*MiB) |
| --- | --- | ---: | ---: |
| imágenes-grandes (5,000) | *ingest | 200 | 370 |
| imágenes-importación | grande | 140 | 740 |
| imágenes-grandes | comisaría | 15 | 300 |
| imágenes-grandes | explorar (50 páginas) | 15 | 290 |
| imágenes-grandes | publica | 9 | 470 |
| imágenes-grandes | verifica | 3 | 450 |
| imágenes-grandes | evalúa | 6 | 850 |
| imágenes-exportación | grande | 40 | 440 |
| imágenes-exportación | grande-receta | 460 | 1,080 |
| imágenes-recuperación | grande | 200 | 390 |
| secuencia (3,000) | importación | 190 | 1,210 |
| secuencia | comisaría | 4 | 270 |
| secuencia | publica | 30 | 820 |
| secuencia | verifica | 3 | 810 |
| secuencia | exportación | 20 | 790 |
| escáners (60) | *ingest | 15 | 260 |
| escáners | señala | que | 3 | 460 |
| escáners comisarían | 4 | 240 |
| escáners | publican | 1 | 240 |
| escáners | verifican | 1 | 250 |

Latencias interactivas en 5,000 ventajas, en el mismo 3*x: un *unfiltered página de tronco debajo **270 *ms
*p95**, una anotación sola escribe debajo **8 *ms *p95**, una muestra de punto fría de un escánerde120,000
puntos debajo **40 *ms *p95**.

Dos mecanismos aguantan estos umbrales:

- ***`--compare`** Es para la misma máquina, a mano. *`--compare <earlier report.json>` Salidas 1
  cuándo un escenario del mismo *dataset y la medida toma más de *`--headroom` (*default 3) cronometra
  el tiempo de #muro más temprano o RSS de cumbre, y lo nombra. También sale 1 para un escenario que es en
  el informe más temprano y perdiendo de esta carrera, a no ser que *`--only` dejado su *dataset fuera o
  *`--scenarios` lo excluyó, y  rechaza un *`--report` que  *overwrite la lima
   compara en contra.
- ***`tests/scripts/test_bench_baseline.py`** Carreras en el *default *suite.  Corre el *`quick`
  los escenarios de imagen del perfil (12 imágenes, aproximadamente 6 *s) y comprueba cada cuenta, el accidente y la
  recuperación. Su *bounds es 30 *s y 1 *GiB por escenario:  cogen un arnés roto o un
  orden-de-regresión de magnitud en cualquier CI corredor, no un 3*x drift. *`VISIONSET_BENCH=1` Añade la
  secuencia y escanear *datasets.

El *`baseline` el perfil no es corrido en CI. Un corredor compartido no es la máquina encima, y una
#muro-puerta de reloj allí falla para razones que tiene nada para hacer con el cambio debajo prueba.

## Recuperación de accidente

El *`recovery` el escenario reproduce un trabajador que muere *mid-*ingest y mide el remedio
documentado: lo *re-*ingests la fuente en un proceso fresco. Él  no *resume el trabajo chocado, cuya
fila se queda *`running`. Un proceso de niño *enqueues un *ingest
trabajo y un *`ingest.resume` trabajo de fondo, lo alega como el expedidor , y carreras él con un
procesador de imagen que envía *`SIGKILL` a su proceso propio cuándo  empieza descodificar elemento *`n/2 + 1`.
El asesinato en un elemento fijo mantiene el corrido determinista, y  significa el matar tierras entre dos
*blob escribe, nunca interior un. Un niño fresco abre el *workspace (*untimed en la cifra de #muro) y entonces tiempo:

| Paso | 5,000 imágenes |
| --- | --- |
| *`WorkspaceService.open` sobre el proceso asesinado  *WAL (informado como *`open_s`, fuera del tiempo de #muro) | 8 *ms |
| *`JobQueue.sweep_orphans` (qué *`JobRunner.start` carreras primero) | 23 *ms, 1 huérfano resolvió *`failed`, no *re-*queued |
| *ingest la fuente otra vez (el remedio documentado) | 64-153 *s, todo 5,000 ventajas, ningún perdidos *temp limas en *`blobs/` |

El chocado *`ingest_job` la fila se queda *`running` como el récord del accidente, como
[de fondo *jobs](background-jobs.md) describe. El 2,500 *blobs la carrera muerta ya había almacenado es
*deduplicated en *re-*ingest, pero las limas están descodificadas y *hashed otra vez, así que costes de recuperación aproximadamente uno
lleno *ingest.

## Progreso y anulación

Esto es lo que  el código embarcado hace. El arnés midió ninguno de él más allá el accidente encima.

| Operación | Donde  corre | Anulación | de Progreso |
| --- | --- | --- | --- |
| *Ingest encima DESCANSAR | *`ingest.resume` trabajo de fondo | *`processed` / *`total` en el *`ingest_job` fila, escrito después de cada lima | Comprobó una vez, antes de la primera lima. Un corriendo *ingest no puede ser parado |
| *Ingest del CLI | *inline | en el *`ingest_job` fila, para otro proceso para leer | *Ctrl-#C hojas la fila en *`running`. *Ingesting Otra vez lo resuelve |
| Importación (CLI, *MCP) | *inline.  hay sin descanso importar | *MCP: uno progresa notificación por lima almacenada cuándo el cliente envía un *`progressToken` | Ninguno más allá interrumpiendo el proceso. Nada está escrito hasta el cometer Exportación |
| de transacción encima DESCANSA | *`export.release` el trabajo de fondo | Archiva leído de las limas entregaron al formato, del *kernel  lector de contenido. Un exportador tiene ningún canal de progreso | antes de escribir y antes de cada imagen. Un rechazado, exportación fallada o anulada deja no el directorio parcial |
| Publica, verifica, promueve, evaluación de receta | dentro de la petición | ninguno | ninguno |
| *Pre-marcaje | ventajas de | trabajo de fondo consideraron, del lote Cooperativa | total, encuestó una vez arriba frente y antes de cada descarga |
| de Peso de la ventaja, control de integridad | bytes de | trabajos de fondo, las limas | Comprobaron una vez, antes de empezar |

[De fondo *jobs](background-jobs.md#limits-stated) estados los límites propios del expedidor. El progreso
escribe del reportero genérico es *throttled a uno por *`VISIONSET_JOB_PROGRESS_MIN_INTERVAL_S`
(0.5 *s por *default).

## Límites el código aplica

Estos son negativas  o *bounds en el código, no midió techos. Cada página que posee uno dice por qué
 es allí. *`tests/kernel/test_documented_resource_limits.py` Lee esta mesa y falla cuándo un valor aquí
difiere de la constante en el código.

| Dueño | de | Valor del límite |
| --- | --- | --- |
| los puntos en uno escanean | 10,000,000, y 512 *MiB de dato de punto | [medios de comunicación.*md](media.md#point-cloud-scans) |
| Presupuesto de punto del espectador | 1,000 a 2,000,000, *default 500,000 | [medios de comunicación.*md](media.md#thinned-points-for-a-viewer) |
| Punto descodificado-muestra *cache | 128 *MiB por *workspace | [medios de comunicación.*md](media.md#thinned-points-for-a-viewer) |
| Texto de anotación archiva leído por un *importer | 128 *MiB (la mayoría *JSON/XML 512 *MiB) | [seguridad.*md](security.md#untrusted-imports-and-media) |
| Marcos en una importación de vídeo | 100,000; 40,000,000 píxeles por marco; 16 importaciones abiertas | *`MAX_IMPORT_FRAMES`, *`MAX_FRAME_PIXELS`, *`MAX_OPEN_IMPORTS` en [*`video_import_service.py`](../../src/visionset/kernel/services/video_import_service.py) |
| Variantes por ventaja | 0 a 8 | [*preprocessing.*md](preprocessing.md#the-grammar) |
| Carga petición | 16 *GiB, 4 *GiB por parte | [seguridad.*md](security.md#untrusted-imports-and-media) |
| Limas en una exportación de receta | 100,000 (*`VISIONSET_EXPORT_MAX_FILES`) | [*preprocessing.*md](preprocessing.md#the-export-budget) |
| Medida estimada de una exportación de receta | 64 *GiB (*`VISIONSET_EXPORT_MAX_BYTES`) | [*preprocessing.*md](preprocessing.md#the-export-budget) |
| Trabajadores de trabajo | 1 por *default (*`VISIONSET_JOB_WORKERS`) | [de fondo-trabajos.*md](background-jobs.md#settings) |

## El *UI

Tiempos de marco del navegador están medidos por el separados *annotator *benchmark, no por este arnés:
220 anotaciones en un 4*K control de ventaja 60 *fps para cacerola y arrastrar sin paradas, y el zum es el
primer gesto  para caer marcos bajo *CPU *throttling. La escena, el instrumento y el grabado
*baseline es en [anotaciones.*md](annotations.md#the-performance-benchmark). La mitad de servidor de
*responsiveness es el *`browse` y *`curate` filas de latencia encima. Nada aquí mide el dos
junto a través de un navegador real contra un grande *workspace.

## No probado

- Más de 5,000 imágenes, 3,000 marcos de secuencia o 60 escáners. Un escáner solo está medido hasta el
  10,000,tapónde000 puntos ([Grande *scans](#large-scans)); un escáner puesto de más de 120,000 puntos por el escáner no es.
- Las imágenes más grandes que 640*x480, o medidas de byte otro que aproximadamente 119 *KB por imagen.
- Formatos otro que COCO y *MOT en, y *`ultralytics` y *`mot` fuera.
- Polígonos, máscaras, *keypoints y 3#D #sello en escala. Cada #sello generada es una caja .
- Importaciones de vídeo (*`VideoImportService`), *thumbnail *backfill, *pre-marcaje e inferencia.
- *Concurrency: Más de un escritor, punto concurrente-la muestra descodifica, *`VISIONSET_JOB_WORKERS` encima 1, peticiones mientras unas carreras de trabajo.
- El RESTO, CLI y *MCP los emerge: *serialization y el transporte añade costado aquello no es
  medido aquí.
- Girando discos, red *filesystems, *macOS, Ventanas, y versiones de Pitón otro que 3.13.
- Una sesión de navegador contra un grande *workspace, o uno dibujando un escáner de millones de puntos.
- Una vista de navegador de *analytics: mapa *rendering, persistencia de filtro y su accesibilidad no son
  construidas o midió aquí.
- Agotamientodedisco libre, y presión de memoria.

## Corriéndolo

```sh
# seconds: the default suite's tier, every dataset
uv run python scripts/bench_baseline.py --profile quick

# about 13 minutes on the machine above before the analytics scenario, which adds about a
# minute (its timed regions took about 48 s); put the work directory on a real disk
uv run python scripts/bench_baseline.py --profile baseline --workdir workspace-data/bench

# one kind, other sizes, a subset of scenarios
uv run python scripts/bench_baseline.py --profile baseline --only images --images 1000 \
  --scenarios ingest,import,curate,publish

# compare with an earlier report; exits 1 past 3x
uv run python scripts/bench_baseline.py --profile baseline --compare old/report.json

# one scan at a time up to the 10,000,000-point cap, about 80 s (see Large scans)
uv run python scripts/bench_point_clouds.py --workdir workspace-data/bench-scans
```

El informe está escrito como *`report.json` y *`report.md` en el directorio de obra, o *wherever
*`--report` puntos. Cada informe graba la máquina, el cometer (y si el árbol era cochinamente),
cada *dataset  características, y la orden exacta. El dato generado y *workspaces está
eliminado al final a no ser que *`--keep` está pasado. *`workspace-data/` Es *git-ignorado, así que  es un sitio
seguro  para un directorio de obra. Un directorio de obra en *`tmpfs` coge un aviso, porque sus números de disco
describen memoria.

## Midiendo esfuerzo de corrección humana

*`scripts/measure_correction_effort.py` Turnos sesiones de reseña grabada a un informe que compara un
***baseline** brazo (el *reviewer #sello sin sugerencias) con un **brazo** asistido (el *reviewer
corrige sugerencias), y *summarises inferencia *runtime junto a él.  Lee las sesiones  está
dado; nada en *VisionSet les graba todavía. **Ninguna mejora está alegada** hasta las sesiones reales
han sido medidas con él: las pruebas corridas en sesiones sintéticas sólo. Telemetría de editor que grabaría
 las sesiones automáticamente pertenece al editor de anotación
([#1721*](https://github.com/Robomous/VisionSet/issues/1721)) e inferencia de navegador
([#1718*](https://github.com/Robomous/VisionSet/issues/1718)), no a esta herramienta.

### El protocolo

- **Marco.** La unidad revisada y comparó. Ambas armas revisan el mismo marco *ids; un presente de marco
  en único un brazo es un error de entrada , y los marcos son *paired por *id, nunca por #puesto.
- **Tiempo.** Segundos del marco que es asomado al *reviewer es aceptar o rehusar decisión,
  incluyendo cualquier espera para sugerencias. El *runtime las cifras abajo explican aquella espera; no son restados
   de él.
- **Interacción.** Uno discreto *reviewer entrada: una prensa de puntero-a-emisión (un arrastrar cuentas una vez), una
  orden de teclado, una entrada de texto comprometida, o una cacerola o gesto de zum.
- **Corrección.** Un cambio el *reviewer tuvo que hacer más allá aceptando qué estuvo asomado, contado por
  amable: *`edit` (geometría o atribuir cambiado), *`delete`, *`reclassify`, *`add`. En el *baseline brazo
  cada objeto dibujado es un *`add`.
- **Por marco aceptado.** Tiempo, las interacciones y las correcciones son totales  sobre cada marco revisado,
  rehusó unos incluidos, divididos por los marcos aceptaron.
- **Exactitud y la barra de calidad.** Cada cual el marco aceptado lleva una exactitud en [0, 1] contra una
  anotación de remisión (por ejemplo significar *IoU), más alto es mejor. Un marco **capacita** en un brazo
  cuándo  está aceptado y cumple la barra de calidad (*default **0.9**). El *paired usos de comparación sólo
  enmarca aquello capacita en ambas armas, y el informe declara cuánto cada brazo excluyó.
- **Muestra mínima.** Al menos **30** emparejó marcos y **3** sesiones por brazo antes de cualquier reclamación; un
  *runtime el grupo necesita **30** valores antes de que  puede aguantar un umbral.
- **Incertidumbre.** Cada intervalo es un 95%  *percentile *bootstrap sobre marcos (2,000 *resamples, semilla
  fija 1786), así que las mismas entradas dan el mismo byte de informe para byte, de cualquier directorio. Los marcos están tratados como independientes, el cual
  es optimista cuándo pocos *reviewers medió; aquello es uno  razona para el mínimo de sesión. Menos
  *resamples marca el intervalo *endpoints más ruidoso y la prueba ligeramente *anti-conservador.
- **La reclamación.** *`improvement` Sólo cuándo el primario métrico  *paired intervalo (*default *`seconds`,
  asistido *minus *baseline) mentiras completamente abajo cero, ambos control de mínimos, el fin más bajo del *paired
  intervalo de exactitud es no más de **0.02** abajo cero, y el brazo asistido falla la barra de calidad
  en ningún más de **0.05** más de sus marcos que el *baseline. Ambas mentira de mosto de los márgenes dentro
  [0, 1]. Cualquier cosa más es *`no_claim` con cada razón listó.
- ***Runtime.** Latencia de navegador, latencia de servidor, latencia de anulación (*ms) y memoria de cumbre (*MiB) es
  muestras separadas, cada cual con su propio *n, aparato, *runtime y fuente (por ejemplo *`bench/` en el
  *frontend o *`scripts/bench_baseline.py`).  Son *summarised por agrupar tan *median con intervalo,
  *p95 y máximo, y nunca plegado a las cifras humanas. Los relojes están escritos abajo; sólo un
  umbral derivó tan bajo puertas les.

### Entrada e informe

Uno o más limas de entrada, cada cual de esta forma; *`sessions` y *`runtime` es ambos opcional, pero una
entrada puesta con tampoco está rechazado. Tonos desconocidos, un desconocidos *schema o brazo, un negativo o
númeronofinito, un marco aceptado sin la exactitud y un marco listaron dos veces en una sesión está
rechazada con código de salida 2 y un mensaje que nombra el récord.

```json
{
  "schema": 1,
  "sessions": [
    {
      "session": "s1",
      "arm": "assisted",
      "reviewer": "r1",
      "device": "8-core laptop, integrated GPU",
      "runtime": "browser WebGPU",
      "frames": [
        {
          "frame": "clip-a/000120",
          "seconds": 14.2,
          "interactions": 6,
          "corrections": {"edit": 2, "delete": 0, "reclassify": 1, "add": 0},
          "accepted": true,
          "accuracy": 0.93
        }
      ]
    }
  ],
  "runtime": [
    {
      "metric": "cancellation_latency",
      "unit": "ms",
      "device": "8-core laptop, integrated GPU",
      "runtime": "browser WebGPU",
      "source": "manual",
      "values": [31.0, 28.5, 40.2]
    }
  ]
}
```

El informe (*`schema` 1) graba el protocolo, el nombre de cada entrada y *SHA-256, aparatos y *runtimes
por brazo, las medidas de muestra de cada brazo, exclusiones y por-cifrasdemarco aceptado con intervalos, el
*paired deltas con intervalos y dirección, el *runtime grupos, la reclamación con sus razones, y
la orden que lo reproduce, con cada ruta redujo a su nombre de lima y cada encuadre
de protocolo deletrearon fuera.  Está escrito como *JSON y como *Markdown mesa, y tampoco poder *overwrite
una entrada o el *`--compare` lima.

### Umbrales de varianza medida

Umbrales de emisión siguen la misma regla como [los *above](#thresholds): derivado de repetir
medidas, nunca escogidos. *`thresholds` Toma al menos tres informes del mismo protocolo y
residuos menos, protocolos mixtos, corre aquello discrepa en qué estadística tuvo una muestra
suficiente, una carrera cuyas limas de entrada (por *SHA-256) repite otra carrera es, y carreras en conjuntos diferentes de
aparatos y *runtimes: los umbrales están derivados por *setup, y un nuevos *setup necesidades sus carreras propias. Para cada *statistic  toma la carrera peor y ensancha él por la carrera más grande-a-la propagación corrida
observó: una proporción para tiempo, cuentas y *runtime, una diferencia para exactitud y la tasa de exclusión.
*`report --compare` Salidas 1 cuándo un *statistic pases su límite, y también cuándo un *statistic aquello tiene un
límite carece de una muestra suficiente en el informe nuevo, así que midiendo menos no puede pasar. Un *malformed
entrada, informe o lima de umbrales sale 2, nunca 1. Ningún umbral
está grabado todavía, porque ninguna sesión real ha sido medida.

### Corriendo la medida

```sh
# a synthetic study with a known effect, to see the report shape
uv run python scripts/measure_correction_effort.py synthesize --out sessions.json --seconds-effect -5

# the report; --quality-bar, --min-pairs, --min-sessions and --primary set the protocol
uv run python scripts/measure_correction_effort.py report sessions.json --out report

# thresholds from three or more repeat reports, then a new run held to them
uv run python scripts/measure_correction_effort.py thresholds r1.json r2.json r3.json --out thresholds.json
uv run python scripts/measure_correction_effort.py report new.json --out new --compare thresholds.json
```

## *Benchmarking Coche de secuencia-marcaje

*`scripts/benchmark_sequence_labeling.py` Marcadores las maneras *VisionSet puede etiquetar una secuencia en contra
aguantada-fuera verdad de tierra y escribe un *JSON informe y un *Markdown mesa.  Es un guión , no una
superficie:  hay sin descanso, CLI, *MCP o punto de entrada del navegador. El puntuando es *kernel código
(*`visionset.kernel.domain.sequence_benchmark`) y reutilizaciones la comparación de predicción está emparejando;
*`GeometryMetric` beneficios *`mask_iou` y *`polygon_iou` junto a *`box_iou` para él.

### El protocolo

- ***Fixture.** Sintético y generado en tiempo corrido, nunca cometido: el
  [#1729*](https://github.com/Robomous/VisionSet/issues/1729) escena de propagación (un tachado *ellipse
  *`car` y un *checkered cuadrado *`sign` moviéndose ruido borroso, junto a un estático *ellipse nadie
  etiqueta), dibujado por secuencia de semillas **1784**. El *default es 2 tren y 4 secuencias
  de evaluación de 16 marcos en 384 *x 288. La verdad de tierra de cada objeto es sus píxeles visibles, como cajas,
  una máscara y un polígono localizado.
- **Partido.** Las secuencias son la unidad . Tren y secuencias de evaluación No comparten ningún nombre, ninguna fuente y
  ningún contenido de marco *hash; cualquier *overlap está rechazado (salida 2) antes de que cualquier cosa corre, y un informe cuyas
  filtraciones de ruptura no carga. Ningún brazo en esta complexión lee la ruptura de tren.
- **Semillas.** Cada secuencia de evaluación está importada a un arañazo *workspace y cada objeto es
  *labeled en aquella secuencia  propio primero y marcos medios, como persona . Marcos de semilla nunca son
  puntuados. Cada otro marco está puntuado, con su distancia de la semilla más cercana.
- **Armas.** *`detector`: El detector de la conexión en cada marco, enlazado por
  *`propose_tracks`, corrido antes de cualquier semilla existe. *`interpolation`: Entre las dos semillas, boxea sólo;
   propone nada pasado la semilla media, y que cuentas como pierde. *`propagation`:
  *`SequenceLabeling` De ambas semillas, bidireccionales, puntuando larespuestade semillas cercanas de cada marco
  (*`nearest_seed_v1`), una vez sembrado con cajas y una vez con máscaras. *`example_conditioned` Está
  informado *`not_available`: ningún generador existe en esta complexión
  ([#1748*](https://github.com/Robomous/VisionSet/issues/1748)).
- ***Metrics.** Por geometría, bajo aquella geometría  *IoU: precisión, retira, *F1 y malo emparejó *IoU
  en 0.5, y COCO mapa sobre *IoU 0.50:0.95 (101 retira puntos) con *AP50, sólo cuándo cada
  predicción lleva un marcador. Cada cual está informado en general, por clase, por distancia de la semilla
  más cercana y por marco, con *unsupported y *skipped cuentas.
- **Integridad.** Nada está aceptado. Cada #sello almacenada está comparada antes de que y después de cada brazo,
  y un brazo que cambió uno falla la carrera. Los marcos están puntuados por ocurrencia, y el importado
  enmarca mosto *hash al *fixture  bytes.
- **Admisión.** Sin *`--real`, el detector es esta complexión   estand-en y la propagación está
  rechazada por él (*`SequenceSessionUnsupported`), el cual los récords de informe. *`--real` Carreras D-FINOS
Pequeño y un SAM 2.1 punto de asistencia en su clavó revisiones a través del grupo de proveedor, así que el
  *runtime puerta y la secuencia-control de admisión de la sesión. El proceso está puesto off-line primero:
  nada está descargado, y una revisión el *Hub *cache no puede asomar completo está rechazado.
- **Reproducibilidad.** Dos carreras de la misma orden escriben bytes idénticos. El informe No lleva ningún
  reloj, ruta o aleatorio *id.

Identidad y *temporal siguiendo *metrics no es medido aquí. El informe  *`tracking` la sección está
reservada para ellos y se queda vacío hasta el siguiendo *metrics en
[#1785*](https://github.com/Robomous/VisionSet/issues/1785) tierra.

### El informe

*`schema` 1 récords el *fixture  *id, *SHA-256 y semilla, el protocolo, la ruptura manifiesta (la fuente de cada
secuencia y enmarcar *hashes), y por armar su estado, modelo *id, revisión, familia, #motor,
precisión y veredicto de admisión, los marcadores, enmarca puntuado, la semilla enmarca excluida y *skipped
cuentas. *`--baseline` Añade el delta de cada marcador de titular contra un informe más temprano y sale 1
cuando uno cae por más de *`--tolerance` (*default 0) o va perder. *`compare` Hace igual para
dos existiendo informes. Un informe de otro *fixture, el protocolo o la ruptura no es comparables, y un
*malformed, no-finitos o desconocidos-*schema el informe sale 2. Cuándo el modelo de un brazo *id, revisión,
la #motor o la precisión difiere del *baseline es, la comparación lo lista debajo
*`model_differences`, nombrando ambos lados. Sus deltas entonces comparan dos modelos y no es un
gustar-para-gustar control de regresión. *`compare --out <stem>` También escribe la comparación como *JSON y
*Markdown.

### Límites

- Los marcos de partidos de control de escape por exactos *SHA-256 sólo. Un *re-copia codificada de un marco de tren en
  una secuencia de evaluación pasaría; cogiéndolo necesitaría un *perceptual *hash.
- El polígono que puntúa (*`polygon_iou`) está cubierto sólo por *kernel pruebas de unidad, porque #ninguno polígonos de
  regresos del brazo.
- El ejemplo-el brazo condicionado no es disponible
  ([#1748*](https://github.com/Robomous/VisionSet/issues/1748)) y está informado como tal.
- El brazo de detector es retirar en las formas sintéticas es un límite  del *fixture, no una medida del
   detector: una COCO detector no tiene ninguna clase para un tachado *ellipse o un *checkered plaza.

### Grabó números

Uno *`--real` carrera con SAM 2.1 minúsculo (*fp32, *`cuda`) en un *RTX 5070 *Ti (linterna 2.15.0, transformadores
5.26.0) tomó aproximadamente 2.5 minutos. Una segunda carrera escribió bytes idénticos. 56 marcos estuvieron puntuados por brazo.

| El brazo | sembrado con | la precisión | retira | mala *IoU | mapa |
| --- | --- | --- | --- | --- | --- |
| detector (D-FINO pequeño) | — | — | 0.000 | — | 0.000 |
| interpolación | caja | 1.000 | 0.500 | 0.976 | — |
| propagación (SAM 2.1 minúsculo) | caja | 1.000 | 1.000 | 0.982 | 0.986 |
| propagación (SAM 2.1 minúsculo) | máscara | 1.000 | 1.000 | 0.991 | 1.000 |

Estos dicen que la tubería mide qué  alega en una escena sintética fácil. No pronostican
exactitud en imágenes reales. D-FINO es una COCO detector y encuentra nada en estas formas.
La interpolación es retira es a medias porque nada mentiras allende su segunda semilla.

### Corriendo el *benchmark

```sh
# the fixture's frames and labels, to look at (keep them out of the repository)
uv run python scripts/benchmark_sequence_labeling.py fixtures --out ~/.cache/visionset-bench/fixture

# stand-in models: interpolation measured, propagation refused, nothing downloaded
uv run python scripts/benchmark_sequence_labeling.py run --out report

# real weights from the Hub cache, compared with an earlier report
uv run python scripts/benchmark_sequence_labeling.py run --real --device cuda:0 \
    --sam-model facebook/sam2.1-hiera-tiny --out real --baseline report-before.json
uv run python scripts/benchmark_sequence_labeling.py compare report-before.json real.json
```
