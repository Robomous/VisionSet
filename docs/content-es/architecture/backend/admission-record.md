# Récord de admisión

Una admisión estados récord, para uno revisión de punto de asistencia comisariado encima uno *runtime, todo ya
grabado aproximadamente él en uno coloca: el veredicto, los pesos' evidencia de licencia, si cada lima está
clavada, los formatos de lima, los bytes los pesos pesan, las cuestiones el punto de asistencia estuvo verificado para
contestar, si un corrido en aquel *runtime estuvo grabado, y la memoria de cumbre una carrera grabada midió
allí o que ninguno hizo.  Está derivado, nunca escrito abajo:
[*`kernel/domain/admission_record.py`](../../../../src/visionset/kernel/domain/admission_record.py)
lee la evidencia de la entrada comisariada y su [artefacto *manifest](model-admission.md#the-artifact-manifest),
y añade ningún campo a tampoco. Un manifestar de quién modelo *id, revisión o revisión de fuente no es la
entrada es está rechazado, nunca adosó.

** Es una auditoría  y puertas nada.** No decide si un punto de asistencia está ofrecido o corrido;
el [admisión *verdict](model-admission.md#the-policy) todavía hace. Ninguna petición está emparejada contra
el manifestar es *`offers`: un *schema-apuntó corrido, una fase de tubería y encontrar-por-la frase está emparejada
en contra lo que la familia de la entrada declara, y sugerir, el cual contesta un clic, comprueba no *declaration
en absoluto.

## Qué unos controles récord

| El campo | Derivado de |
| --- | --- |
| Modelo y revisión | El Veredicto de |
| entrada comisariado | la admisión propia de La entrada, la profundidad incluida dónde  declara un |
| Pesos autorizan | El *`weights_license` veredicto axial, leído en los pesos' revisión, y las licencias sus estados de evidencia |
| Manifiestan | Si un [*backend punto de asistencia *manifest](model-admission.md#backend-checkpoint-manifests) existe para la revisión exacta |
| Todo clavó | Cada lima listada lleva un entero *SHA-256: 64 más bajo-caso caracteres hexadecimales, nada más. Un desaparecido manifiesta, o uno listando ninguna lima, clava nada |
| Formatos | Los sufijosdecaso bajo del listados archiva |
| bytes de Peso | Las medidas el manifestar listas para su *`.safetensors` y *`.onnx` limas, *summed; un pepinillo-lima de moda añade nada. Nada está medido o descargado |
| Ofrece | El manifestar es *`offers`: cada *`task: prompt` cuestión sus pesos estuvieron verificados para contestar. Sin un manifestar, ninguno |
| Declaró, no ofrecido | Las cuestiones la familia de la entrada declara, menos los el manifestar ofertas |
| *Runtime evidencia | *`recorded` cuándo el manifestar es *`runtimes` nombra el *runtime, el cual dice que sus ofertas estuvieron verificadas en pesos reales allí; *otherwise ninguna memoria |
| de Cumbre de la evidencia | La cumbre una carrera publicada medida para esta revisión exacta en este *runtime, con qué  cuenta y la fila de mesa que estados él (*`inference/memory_measurements.py`); *otherwise *`not measured`. Sólo en un *runtime el manifestar récords un corridos encima, así que un punto de asistencia negado sin un manifestar tiene ninguno. *`cuda` Cubre cada *CUDA aparato: una cifra medida en *`cuda` y *`cuda:1` es el más alto del dos, y las cifras de BÚHO no graban qué aparato o fase  estuvieron apechugados con. Nunca estimado de los bytes de peso, los cuales dejan fuera de activaciones y el *runtime  propios elevados |

Un récord está construido para cada *runtime una forma ofrece una conexión de servidor (*`cpu`, *`cuda`, *`mps`) y
para cualquier más allá *runtime un manifestar récords. **Un *runtime con nada grabó nunca es asumido para
pasar**: su *runtime el veredicto es al menos pendiente, con la razón *`no evidence for this runtime`,
y unas estancias de punto de asistencia negadas negaron. Un punto de asistencia admitido sin grabó corrido en un *runtime es todavía
ofrecido allí, porque la lista comisariada lee el veredicto del punto de asistencia; el récord sólo dice que
nadie lo ha corrido allí.

## Qué un mosto récord admitido espectáculo

Cada récord admitido en el embarcado cataloga tiene un manifestar, cada lima clavada por *SHA-256, sólo
confió en formatos - pesos como *`safetensors` o *`onnx`, y el *`json`, *`txt` y *`model` limas de dato
junto a ellos - y un no-cero huella de peso. Un pepinillo-lima de peso de la moda (*`.bin`, *`.pt`, *`.pth`,
*`.ckpt`, *`.pkl`, *`.pickle`) nunca es confió en. Su manifestar ofertas al menos una cuestión, su familia
declara al menos uno, y cada cuestión la familia declara es uno el manifestar ofertas: una
cuestión declarada nadie verificó sería servido *unverified. Un récord aquello rompe uno de estos
dice cuál, en su *`findings`. *`tests/inference/test_admission_records.py` Aguanta cada admitido
récord a ellos, y aguanta la mesa abajo al derivó récords.

Un manifiesta puede ofrecer una cuestión la familia no declara. Aquello no es un hallazgo: los pesos
estuvieron verificados para  contestarlo, y nada aquello empareja la familia lo sirve. Un *schema-apuntó corrido -
*pre-marcaje, detección, la fase de detector de una tubería - resuelve su cuestión contra la familia en
*`resolve_offers`, y la misma prueba aguanta que para cada entrada admitida  resuelve sólo cuestiona
el manifestar ofertas, si la carrera nombra una cuestión o deja la elección a la familia, y
rechaza cada *schema-cuestión apuntada el manifiesta no ofrece. La tubería  *segmenter y
fases de pose, encontrar-por-frase y sugerir no es cubierto por aquella prueba.

**Ningún admitió las entradas rompen la regla de capacidad hoy.** El cinco SAM puntos de asistencia, *SlimSAM y el
cuatro SAM 2.1 medidas, utilizados a: su familia declara la caja alrededor del esbozo unas cosechas de clic y el
esbozo para una caja, y su manifiesta ofrecido sólo el esbozo para un clic. Ambos apunta era entonces
corrido en cada punto de asistencia es clavó pesos, y el manifiesta oferta qué estuvo medido ([grabado
*run](#box-and-click-to-box-evidence)). La prueba nombra cualquier entrada y cuestionar aquello rompe la regla,
y aguanta este párrafo a ellos: un vacío cerrado dejó en la lista lo falla, y tan hace un nuevo un.

SAM 3 está negado y tiene ningún manifestar, porque el *Hub *withholds su *gated limas' digiere; su récord
dice tan, y ninguna regla encima está relajada para él.

## El contrato de auditoría

Un par habilitado es un servidor admitido -lado punto de asistencia comisariado en un *runtime unas ofertas de forma, o un
modelo de navegador en un *runtime su manifestar récords. Cada uno tiene un récord, y estas pruebas aguantan cada
récord y cada negativa detrás lo. Cada negativa es
también probada con una entrada aquello tiene que ser rechazado.

| Qué es afirmó | Aguantado por |
| --- | --- |
| Un récord por entrada y *runtime, y el catalogar no es vacío | *`test_every_entry_has_one_record_per_offered_runtime` |
| La revisión no puede mover: una totalidad 40-el carácter comete para un punto de asistencia; para un *ONNX conversión, la revisión de contenido de sus limas, convertidos de una totalidad comete | *`test_an_admitted_record_is_pinned_to_a_revision_that_cannot_move` |
| La licencia de pesos está declarada, cada licencia los nombres de evidencia es *permissive, y el veredicto axial es *permitted | *`test_an_admitted_record_names_the_permissive_weights_licence_it_rests_on`, *`test_an_admitted_record_rests_on_pinned_trusted_weights` |
| Cada lima está clavada por *SHA-256, y aquellos digiere es exactamente lo que el control de integridad *re-lee, así que nada cae atrás a un *Hub listado | *`test_an_admitted_record_rests_on_pinned_trusted_weights`, *`test_an_admitted_records_digests_are_the_ones_an_integrity_check_reads` |
| Confió en formatos sólo. Los formatos de pepinillo los nombres récord son unos  una descarga *skips y un manifestar residuos, y es en el no-*bundled-lista de pesos, como es cada formato de peso una descarga *skips pero *`.tar` | *`test_an_admitted_record_rests_on_pinned_trusted_weights`, *`test_no_layer_trusts_a_format_that_can_run_code`, *`test_every_format_a_download_skips_as_weights_is_never_bundled` |
| Un *runtime es *`recorded` sólo dónde el manifestar récords una carrera, y es *otherwise al menos pendiente | *`test_a_runtime_without_a_recorded_run_is_never_admitted_on_it` |
| Cada cuestión la familia declara está ofrecido. Un *schema-apuntó corrido resuelve sólo ofreció cuestiones y rechaza el resto | *`test_an_admitted_entry_declares_only_what_its_manifest_offers`, *`test_a_schema_prompted_run_resolves_only_what_the_manifest_offers` |
| Cada cumbre medida sienta en el récord de su revisión y un *runtime con una carrera grabada, está declarado en la fila de la sección citada para aquel modelo, revisión y *runtime, y cada otro récord dice *`not measured` | *`test_every_measured_figure_is_on_its_record_and_every_other_record_says_not_measured`, *`test_every_measured_figure_cites_its_recorded_run` |
| Cada navegador manifiesta tiene uno récord por *runtime  graba; cada cual es en su revisión de contenido, convertido de una totalidad comete, cada lima clavó, confió en formatos sólo, y ningún hallazgo | *`test_every_browser_manifest_has_one_record_per_recorded_runtime`, *`test_a_browser_record_rests_on_pinned_trusted_weights_at_a_content_revision` |
| Un modelo de navegador cuya licencia de pesos no es *permitted nunca es admitido, y ninguno está negado | *`test_unverified_browser_weights_are_never_admitted`, *`test_efficient_sam_ti_names_no_weights_licence_and_stays_pending` |

Estas pruebas alimentan en qué tiene que ser rechazado:

- **Un restringido o *stale licencia.** Unos pesosnocomerciales autorizan grabados tan *`permitted` es
  todavía negado, en un *runtime con un grabó corrido también
  (*`test_a_restricted_weights_licence_is_denied_even_on_a_runtime_with_a_recorded_run`). Evidencia
  de licencia leída en otra revisión deja el punto de asistencia pendiente
  (*`test_weights_licence_evidence_read_at_another_revision_leaves_the_record_pending`).
- **Pepinillo y otro *untrusted limas.** Cada cual uno es un hallazgo  (*`test_a_pickle_format_is_a_finding`,
  *`test_an_untrusted_format_that_is_not_pickle_is_a_finding`). El manifestar residuos de modelo para listar
  uno, y una descarga rechaza una revisión sin *safetensors pesos antes de que *fetching cualquier cosa
  (*`tests/kernel/test_artifact_manifest.py`, *`tests/inference/test_safetensors_only.py`).
- ***Unverified Pesos.** La lima de un punto de asistencia cuyos bytes difieren del manifestar es *SHA-256 sufre menoscabo
  , un *config la lima incluyó, donde el *Hub da sólo un *git objeto *id. Una lima listada que
  es ausente es incompleto. Una lima el manifiesta no lista es tampoco leído ni contó. El
  manifestar gana sobre un digerir récord aquello discrepa (*`tests/inference/test_backend_manifests.py`).
  El *Hub-listando ruta una revisión sin un manifestar toma, y una lima el *Hub no digerirá,
  está cubierto en *`tests/inference/test_integrity.py`.
- **Un *unsupported capacidad.** Un *schema-cuestión apuntada el manifiesta no ofrece cria
  *`UnsupportedTask` o *`UnsupportedPrompt`. Un adaptador de navegador que respuestas una cuestión su manifiesta
  no ofrece, o contesta ninguno, es un hallazgo
  (*`test_a_browser_capability_its_manifest_does_not_offer_is_a_finding`,
  *`test_a_browser_adapter_declaring_nothing_is_a_finding`).
- ***Unverified Pesos de navegador.** Unos pesos autorizan leídos en otra revisión deja el modelo
  pendiente, y un restringido uno lo niega encima su grabado *runtime
  (*`test_browser_weights_licensed_at_another_revision_stay_pending`,
  *`test_a_restricted_browser_weights_licence_is_denied_on_its_recorded_runtime`), y la #sello de licencia del
   editor nombra unos pesos autorizan exactamente dónde los permisos récord un
  (*`test_the_browser_licence_label_agrees_with_the_record`). Una lima sin un
  entero *SHA-256, o una lima de pepinillo, es un hallazgo
  (*`test_a_browser_file_without_a_whole_sha256_is_a_finding`, *`test_a_browser_pickle_file_is_a_finding`),
  y un manifestar grabando ningún *runtime está habilitado en ninguna parte
(*`test_a_browser_manifest_recording_no_runtime_enables_nothing`).
- **Una memoria imagina aquello no es este récord es.** Uno para otra revisión, *runtime o modelo, o
  para un *runtime sin grabó corrido, está rechazado, y así que es una cifra que no es positivo o aquello no dice cómo y donde  estuvo
  medido (*`test_a_memory_figure_that_names_no_record_with_a_recorded_run_is_refused`,
  *`test_a_browser_memory_figure_for_an_unrecorded_runtime_is_refused`,
  *`test_a_memory_figure_is_positive_and_says_how_and_where_it_was_measured`).

Rechazado significa lo que el [*policy](model-admission.md#curating-offering-and-running-are-three-things)
dice. Un punto de asistencia que no es admitido nunca es ofrecido tan comisariado, nunca la forma  *default,
y está inutilizado en el diálogo de modelo Nuevo cuándo negado. Un manifestar que reclamaciones *`curated` para uno está
rechazado, y un *snapshot con un veredicto de daño grabado no carga. El daño está encontrado por un
control de integridad, no en carga: un *Hub el punto de asistencia no es *re-*hashed contra su manifestar cuándo  está
descargado o cargado, mientras un comisariado *ONNX la conversión es *hashed como  es *fetched. Una conexión
alguien configuró carreras quietas.

Corrido el contrato con:

```sh
uv run pytest tests/inference/test_admission_records.py tests/inference/test_curated_admission.py \
  tests/inference/test_backend_manifests.py tests/inference/test_integrity.py \
  tests/inference/test_safetensors_only.py tests/kernel/test_admission.py \
  tests/kernel/test_artifact_manifest.py tests/architecture/test_no_bundled_weights.py
```

Para añadir un modelo, récord su evidencia en cada eje en *`inference/evidence.py`, con los pesos
autorizan leídos en el clavados comete. Añadir la entrada comisariada en su #motor, clavado a una totalidad comete,
y su manifestar bajo *`inference/checkpoint_manifests/`, con la medida de cada lima y *SHA-256. Añade
*`offers` sólo para las cuestiones corridas en sus pesos reales, y *`runtimes` sólo dónde aquella carrera estuvo
grabada. Una memoria de cumbre entra *`inference/memory_measurements.py` sólo cuándo una carrera publicada
midió él en aquella revisión y *runtime. Entonces corrido las pruebas encima.  Fallan hasta la entrada está admitida y su familia declara
sólo lo que su manifestar ofertas. También fallan hasta la mesa de esta página y el
[veredicto *table](model-admission.md#verdicts-recorded-today) llevar su fila.

## Caja y clic-a-evidencia de cajas

**Carrera grabada, 2026-12-14.** *`segment` De *`box_suggest` y *`detect` de *`point_suggest` estuvo
corrido en el cinco admitió SAM puntos de asistencia, off-line, del clavado *snapshots ya en un *Hugging
Cara *cache, a través del corredor propio del proveedor en el entorno del repositorio: Pitón 3.13.12, linterna
2.15.0+*cu132, transformadores 5.27.0, *huggingface_*hub 2.7.0, Linux *x86_64, cada conexión en *fp32.
La linterna numeró un *NVIDIA *GeForce *RTX 4070 como *`cuda` y un *NVIDIA *GeForce *RTX 5070 *Ti tan *`cuda:1`.
Las imágenes son el *fixture de [inferencia real, en
*demand](../../inference.md#real-inference-on-demand) y su *transpose. La caja apunta pide ambas
regiones inmediatamente, cada cual por su alcance exacto, y otra vez con cada caja crecida por 12 píxeles; cada respuesta
tiene que ser una  enmascara por cajas, en orden de cajas, con *IoU al menos 0.95 contra su región. Una máscara que sólo
llenó su caja puntuaría 0.77 en el círculo, así que el piso separa un esbozo del puntual
entregado atrás. El clic-a-las cajas apuntan es un clic en cada región  *centroid, su máscara girada a una
caja por el mismo paso sugiere usos para una clase que admite cajas únicas; aquella caja tiene que lograr *IoU 0.95
con el alcance de la región. *`tests/inference/test_sam_prompts_real.py` Reestrena la mitaddealcance exacto
y los clics en *`cpu` y *`cuda` donde *`VISIONSET_REAL_WEIGHTS_CACHE` nombres un *cache aguantando el
clavó limas.

| Modelo, Resultado | de | Aparato de la revisión |
| --- | --- | --- |
| *`Zigeng/SlimSAM-uniform-77` @ *`79c09c1c` | *cpu, *cuda, *cuda:1 | Pase encima todo tres. Máscara de caja *IoU 0.992 a 1.000, la máscara del círculo contra su caja 0.770; caja de clic *IoU 0.978 a 1.000; confianza 0.998 a 1.0. Primera petición de caja, cargando incluyó: *cpu 6.7 *s, *cuda 0.8 *s, *cuda:1 0.4 *s |
| *`facebook/sam2.1-hiera-tiny` @ *`de431c40` | *cpu, *cuda, *cuda:1 | Pase encima todo tres. Máscara de caja *IoU 0.994 a 0.999; caja de clic *IoU 0.978 a 1.000; confianza 0.988 a 0.995. *cpu 1.0 *s, *cuda 0.2 *s, *cuda:1 0.1 *s |
| *`facebook/sam2.1-hiera-small` @ *`ee5bba1d` | *cpu, *cuda, *cuda:1 | Pase encima todo tres. Máscara de caja *IoU 0.997 a 1.000; caja de clic *IoU 0.978 a 1.000; confianza 0.990 a 0.997. *cpu 1.3 *s, *cuda 0.1 *s, *cuda:1 0.1 *s |
| *`facebook/sam2.1-hiera-base-plus` @ *`b7320756` | *cpu, *cuda, *cuda:1 | Pase encima todo tres. Máscara de caja *IoU 0.994 a 1.000; caja de clic *IoU 0.978 a 1.000; confianza 0.990 a 0.998. *cpu 3.2 *s, *cuda 0.2 *s, *cuda:1 0.2 *s |
| *`facebook/sam2.1-hiera-large` @ *`665f8e2a` | *cpu, *cuda, *cuda:1 | Pase encima todo tres. Máscara de caja *IoU 0.995 a 1.000; caja de clic *IoU 0.978 a 1.000; confianza 0.992 a 0.997. *cpu 7.0 *s, *cuda 0.5 *s, *cuda:1 0.4 *s |

Los tres aparatos apalabraron tres decimales en cada métricos. La caja de clic en el círculo es como máximo
un píxel corto en cada lado del alcance de la región, el cual es el 0.978  a 0.984. Cada punto de asistencia es
manifiesta ahora ofrece ambas cuestiones. Esto no fue corrido a través de una rueda instalada, un *workspace o la fase de detector de la
tubería, y *fp16, *`mps` y las fotografías son *unverified para estos apunta.

## Los récords hoy

Servidor-el lado comisarió entradas, uno rema cada cual; un *runtime la columna dice si una carrera estuvo grabada allí,
y la última columna da cada cual cumbre medida por *runtime. Modelos de navegador son
[*below](#browser-models).

| Pesos | de | Veredicto | de Revisión de modelo la licencia | Manifiesta | Todo clavó | bytes | de Peso de los Formatos | Ofrece | Declarados, no ofrecidos | *`cpu` | *`cuda` | *`mps` | memoria de Cumbre |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| *`Zigeng/SlimSAM-uniform-77` | *`79c09c1ce6b4ae51f00634ed171d9b8e888f6911` | admitió | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 38,931,272 | *`detect: point_suggest`, *`segment: box_suggest`, *`segment: point_suggest` | - | grabó | grabado | ninguna evidencia | *`cuda` 2,566 *MiB |
| *`facebook/sam2.1-hiera-tiny` | *`de431c4043854a71d8101e17995dfe596bf101a5` | admitió | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 155,908,064 | *`detect: point_suggest`, *`segment: box_suggest`, *`segment: point_suggest` | - | grabó | grabado | ninguna evidencia | *`cuda` 502 *MiB |
| *`facebook/sam2.1-hiera-small` | *`ee5bba1d82bb8749febdf90f45e84b687142ba03` | admitió | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 184,305,280 | *`detect: point_suggest`, *`segment: box_suggest`, *`segment: point_suggest` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`facebook/sam2.1-hiera-base-plus` | *`b7320756a13354e7530a63935656d35b2f91a290` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 323,476,296 | *`detect: point_suggest`, *`segment: box_suggest`, *`segment: point_suggest` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`facebook/sam2.1-hiera-large` | *`665f8e2ad61cf5f53d65644ff27c8ee525124610` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 897,897,416 | *`detect: point_suggest`, *`segment: box_suggest`, *`segment: point_suggest` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`facebook/sam3` | *`3c879f39826c281e95690f02c7821c4de09afae7` | negó | restringido (*`SAM License`) | ningún | no | - | - | - | *`detect: point_suggest`, *`segment: point_suggest` | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`IDEA-Research/grounding-dino-tiny` | *`a2bb814dd30d776dcf7e30523b00659f4f141c71` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors`, *`txt` | 689,359,096 | *`detect: text_detect` | - | grabó | grabado | ninguna evidencia | *`cuda` 1,916 *MiB |
| *`IDEA-Research/grounding-dino-base` | *`12bdfa3120f3e7ec7b434d90674b3396eccf88eb` | Admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors`, *`txt` | 933,400,872 | *`detect: text_detect` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`Roboflow/rf-detr-nano` | *`9f201577d9415f0378084748d27e68586e6b3600` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 121,926,336 | *`detect: class_list` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`Roboflow/rf-detr-small` | *`3bdc465063270f99769da5a1b4c00c68bd2d439d` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 128,504,496 | *`detect: class_list` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`Roboflow/rf-detr-medium` | *`1b5b672408f86dd38e05dd3cf3f2e0834e545a59` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 134,812,328 | *`detect: class_list` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`Roboflow/rf-detr-large` | *`f62f7dd5252b61097cbace33886045816dadbde9` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 135,795,376 | *`detect: class_list` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`Roboflow/rf-detr-seg-nano` | *`472badbc863609789ce1f69311244c670bdfd2b9` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 134,376,252 | *`segment: class_list` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`Roboflow/rf-detr-seg-small` | *`f4dbd7b1421861b638a68ceb50dbde7d64395307` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 134,910,788 | *`segment: class_list` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`Roboflow/rf-detr-seg-medium` | *`f9bac6edd3c55fb39f765c3425464dccfde0d503` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 142,846,748 | *`segment: class_list` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`Roboflow/rf-detr-seg-large` | *`ae012d516cf1fedb21df93fb384debe15df68f29` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 144,917,628 | *`segment: class_list` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`Roboflow/rf-detr-seg-xlarge` | *`f8279a8b62d262ccea3d901485a71a84235c38ae` | Admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 152,527,660 | *`segment: class_list` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`Roboflow/rf-detr-seg-xxlarge` | *`4a183fe0213deba48a862e16d9e8a69b176cf3df` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 154,665,780 | *`segment: class_list` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`ustc-community/dfine-small-coco` | *`f79e65b5fbb33ceb9d3ebba042955d7410c608f8` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 41,497,620 | *`detect: class_list` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`ustc-community/dfine-medium-coco` | *`4ab9f5e466432f4fcf9a9a023da6aa5ecc9c9829` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 78,699,728 | *`detect: class_list` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`ustc-community/dfine-large-coco` | *`aa8f8211545e4cff5adf52ea512f9ac74a9824ec` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 125,618,504 | *`detect: class_list` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`ustc-community/dfine-xlarge-coco` | *`ea4f6be7350bbe3c199ec6febc74168346cb5a68` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 251,619,400 | *`detect: class_list` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`google/siglip2-base-patch16-224` | *`75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`model`, *`safetensors` | 1,500,800,904 | *`classify: text_detect` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`google/owlv2-base-patch16-ensemble` | *`cfd3195ba4ea9592eec887ded089f4c08eff231d` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors`, *`txt` | 619,918,824 | *`detect: text_detect` | - | grabó | grabado | ninguna evidencia | *`cuda` 771 *MiB |
| *`google/owlvit-base-patch32` | *`cbc355fb364588351c5d51c7f74465e8e7ec6f72` | admitió | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors`, *`txt` | 612,983,940 | *`detect: text_detect` | - | grabó | grabado | ninguna evidencia | *`cuda` 620 *MiB |
| *`openmmlab/upernet-convnext-tiny` | *`876ffc56b819a829448f7e81e9f8606deef6fb65` | Admitido | *permitted (*`MIT`) | sí | sí | *`json`, *`safetensors` | 241,053,050 | *`semantic: class_list` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`openmmlab/upernet-convnext-base` | *`13a9c410ff779f25236a8d24802d2742e4694e9c` | admitido | *permitted (*`MIT`) | sí | sí | *`json`, *`safetensors` | 488,514,240 | *`semantic: class_list` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`robomous/rtmpose-m-coco-256x192` | *`1a921cb472a6` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`onnx` | 54,368,104 | *`pose: box_suggest` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |
| *`google/tipsv2-b14-dpt` | *`da81b552538c453432e7a1efea39737c89580424` | admitido | *permitted (*`Apache-2.0`) | sí | sí | *`json`, *`safetensors` | 632,066,716 | *`depth: unprompted` | - | ninguna evidencia | ninguna evidencia | ninguna evidencia | no medida |

## Modelos de navegador

Un modelo de navegador no ha comisariado entrada: su [*manifest](model-admission.md#the-artifact-manifest),
bajo *`frontend/app/src/data/browserInference/manifests/`, es su admisión entera.
*`manifest_admission_records` Construye uno récord por *runtime el manifestar récords, con el
manifestar es el veredicto propio leído en su revisión de fuente, las mismas limas, formatos, digiere y bytes
de peso como récord de servidor, y las cuestiones las respuestas de adaptador del navegador como el declarados unos.
*`BrowserModelAdmission` En *`admissionCatalog.ts` fija aquellos a un esbozo de clics positivos, así que un
manifestar aquello no ofrece *`segment: point_suggest` es un hallazgo. Un manifestar aquello graba no
*runtime cede no récord y está habilitado en ninguna parte. Su *runtime la evidencia es el manifestar es *`runtimes`
junto con los proveedores de ejecución su *`onnx` nombres de bloque; cada cual es una carrera  grabado en real *graphs
([ejecución de navegador *evidence](../../inference.md#browser-execution-evidence)).

El navegador cataloga aplica el récord en tiempo corrido: la aplicación rechaza un *hosted manifestar o *graph
cuya identidad, medida o *SHA-256 difiere de la complexión es, rechaza puntos negativos con
*`BROWSER_NEGATIVE_POINTS_UNSUPPORTED`, y nunca ofrece un manifestar de quién evidencia graba una
restricción. La licencia los espectáculos de editor está derivado del manifestar es evidencia:  nombra la licencia de la
implementación y declara que ninguna licencia de pesos está establecida hasta el
*`weights_license` el eje es *permitted en la revisión de fuente, como el récord lo lee.

| Revisión | de modelo | *Runtime | Pesos | de Veredicto autorizan | Todo clavó | bytes | de Peso de los Formatos | Ofrece | Declarados, no ofrecidos | *Runtime memoria | de Cumbre de la evidencia |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| *`robomous/efficient-sam-ti` | *`b19782d049c0-843761ca46f4` | *`browser` | pendiente | desconocido | sí | *`onnx` | 41,301,678 | *`segment: point_suggest` | - | grabó | no medido |
