# Un resultado analítico nombra su evidencia, y una lectura nunca escribe

Estado: **aceptado** ([#2079](https://github.com/Robomous/VisionSet/issues/2079)). En vigor en
`kernel/domain/analytics.py`, `AnalyticsService` y la [analítica](../../analytics.md) sobre REST,
la CLI y MCP. [Cómo está organizada la analítica](../backend/analytics.md) muestra el flujo de datos,
los responsables y respuestas de ejemplo.

Un **resultado analítico** es un número sobre una población de un dataset. Solo vale la pena actuar
a partir de él mientras la población que contó siga siendo la que el lector tiene delante, así que
cada resultado lleva consigo aquello a partir de lo cual se calculó, y pedirlo no cambia en nada esa
población.

## La regla

- **Una lectura nunca escribe.** Una consulta, un desglose, una comparación y una vista previa no
  guardan nada duradero: ni una fila, ni un blob, ni un archivo, ni un trabajo. `mode=compute`
  permite una lectura costosa; no permite una escritura. El trabajo cuyo resultado se conserva parte
  de una operación que una persona pidió por su nombre. Sí se permite una memoria acotada dentro del
  proceso, cuya clave sea la identidad completa de la evidencia: termina con el proceso y no cambia
  ninguna respuesta.
- **La evidencia se identifica por contenido, nunca por un contador ni por un reloj.** La revisión de
  evidencia de un dataset es un digest de los miembros y las etiquetas leídos. La de una release es
  su propio id, porque sus miembros y etiquetas nunca cambian. `computed_at` dice cuándo, y nunca se
  compara.
- **Lo que un resultado leyó más allá de su alcance pasa a formar parte de su identidad.** La
  revisión del alcance no cubre los vectores, los píxeles medidos, los umbrales ni las versiones de
  los algoritmos, así que una métrica que lee alguno lo incorpora a los tokens y cursores que
  entrega. Algunas métricas
  [todavía no incorporan todo](../backend/analytics.md#lo-que-la-identidad-no-cubre). Quien
  modifique después el algoritmo, los umbrales o la medición de una de ellas añade lo que falta en
  el mismo cambio.
- **La evidencia que cambió se rechaza, nunca se sigue.** Un token o un cursor emitido en otra
  revisión es `ANALYTICS_SELECTION_STALE`. No se resuelve contra los datos actuales, y una respuesta
  anterior nunca se devuelve como `available`.
- **No disponible no es cero.** Un cero se midió. Lo que no se pudo medir es `unavailable` con un
  motivo, se cuenta en `coverage.missing` o `coverage.stale`, o se nombra en `reason`, y
  `coverage.measured` nunca lo incluye. Ninguna superficie convierte uno en el otro.
- **Una población, un tipo de alcance.** Un dataset vivo y una release son dos tipos. Una población
  que no es ninguna de las dos, como una ingesta, una partición propuesta o una exportación, nunca se
  informa con el nombre ni la revisión de cualquiera de ellas.
- **Los registros y la evidencia nunca se desalojan.** Los manifiestos de release y las revisiones de
  vistas guardadas son registros, y los vectores almacenados son evidencia que solo la ejecución de
  un modelo puede volver a producir. Hoy no se guarda ninguna respuesta analítica. Una que se
  conserve solo para responder antes no es ni lo uno ni lo otro: se puede borrar en cualquier
  momento, se reconstruye hasta la misma respuesta y ningún registro depende de ella.
- **El kernel es dueño del contrato.** Los modelos de `visionset.kernel.domain` definen un resultado.
  `visionset.server` y `visionset.wire` escriben las mismas claves, y `openapi.json` es generado.
  Dentro de un mismo `schema_version`, un payload puede ganar campos, y los vocabularios de métricas,
  agrupaciones, tipos de alcance y estados pueden ganar valores. Quitar o renombrar cualquiera de
  ellos, o cambiar su significado, sube la versión.

## Por qué no un contador de revisiones

Un contador exige que cada escritor se acuerde de incrementarlo. Un dataset tiene muchos escritores:
el etiquetado, la revisión, las importaciones, la promoción, las correcciones y las importaciones de
clips que solo añaden apariciones. Uno que lo olvidara dejaría que una selección antigua se
resolviera contra datos nuevos, y nada lo mostraría. Un digest de lo que se leyó no se puede olvidar.
Cuesta leer el alcance completo, que es el precio
[medido hoy](../../performance.md#analytics), y es el costo que hay que reducir sin renunciar a la
identidad.

## Por qué no guardar una respuesta al leer

Una lectura que guarda su respuesta hace que mirar un dataset cambie el workspace: un informe podría
fallar por un disco lleno o una base de datos bloqueada, y dos lectores podrían competir por guardar
respuestas distintas. Además oculta el costo, porque la primera persona que mira paga por todas. Una
operación explícita se puede acotar, mostrar, cancelar y rechazar.

## Por qué hay dos tipos de grupos de casi duplicados

La analítica **cuenta** grupos conectados, y el informe de casi duplicados **enumera**
[cliques anclados](a-near-duplicate-group-is-an-anchored-clique.md). Ambos usan un umbral de coseno
inclusivo y responden preguntas distintas, así que sus números pueden diferir sobre los mismos
vectores. Ninguno reemplaza al otro, y ninguno se presenta con el nombre del otro.
