# Una tubería es una especificación  con un contenido-derivó *id

Estado: **aceptado** ([#1754*](https://github.com/Robomous/VisionSet/issues/1754)). Implementado y en vigor.

Un *composite tubería de inferencia es un valor  una visita envía con una petición, nunca una fila el
*workspace tiendas. Su identidad está derivada de qué  dice.

## Decisión

- Una tubería es *`PipelineSpec`: ordenado escribió fases, cada cual un *id, una función del cerró puesto un
  [*composite *record](a-composite-label-records-every-stage.md) nombres, una conexión, una revisión
  de modelo clavada opcional y *replayable parámetros. Las fases están listadas en el orden  corren, y
  el último es el modelo cuya salida es la #sello .
- *`pipeline_id` Es el *SHA-256 de la especificación canónica. El contenido igual es una tubería
  *wherever  está escrito abajo; cualquier cambio a una fase es otro.
- Cada tubería pasa una puerta, *`validate_pipeline`, antes de cualquier corredor está construido: el *graph,
  entonces la petición, entonces la conexión de cada fase, ofertas y revisión clavadas a través de la misma
  negociación los usos de petición de un modelo solo.
- El detector-y-*segmenter y detector-y-peticiones de pose son taquigrafía  para dos construidos-en
  especificaciones y corridos a través de la misma puerta y los mismos corredores de fase.
- Una revisión clavada está comparada con qué las carreras de conexión ahora y rechazados cuándo  difieren;
  nunca selecciona una revisión.

## Qué  gobierna fuera

- Ninguna mesa de tubería, registro o migración. Una tubería almacenada sería un segundo sitio  la autoría de
  una #sello está decidida, con un *lifecycle de su propio de mantener en paso con las conexiones  nombra.
- No función nueva, puerto o alambrar *enum para una fase. Una fase el *composite el récord puede no el nombre puede no corrido.
- No *`pipeline_id` en un origen de propuesta o una #sello. Las fases ya llevan cada conexión,
  modelo, revisión, #motor y parámetro, y un campo de origen cambiaría el *id de cada existiendo
  *composite propuesta.
- No contenidos puntuales, texto libre o *credential en los parámetros de una fase, en el *composite las reglas propias del
   récord.
- Ningún cambio a lo que la taquigrafía propone: sus orígenes, componentes y propuesta *ids está clavado
  por pruebas.
