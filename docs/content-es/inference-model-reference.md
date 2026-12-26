# Referencia de modelos de inferencia

Continuación de la [guía principal](inference.md).

## El construido-en estand-en, y qué  es para

Un modelo id está servido sin descargar cualquier cosa: `visionset/stub-segmenter`, en cualquier revisión.
 Contesta un punto apunta con un cuadrado centrado en el clic. En revisión `multitask`  es un
multi-estand de tarea-en en cambio: cajas para `car`, `person` y `sign` cuándo pedidos con una lista de clase,
uno entero-imagen `car` la etiqueta cuándo pedida nada, y la misma plaza para un clic - así que la tarea y
elecciones puntuales de un pre-etiquetar corrido y de las propuestas pueden ser ejercitadas sin un modelo real. En
revisión `text-detector`  contesta las palabras con una boxean por frase, y el default estand-en
respuestas una caja apunta con la caja él, así que el dos corrido un detector-y-segmenter fin de propuesta para
acabar. En revisión `sequence`  contesta como el default hace y también lleva keyframes a través de un
clip: cada objeto  más cercano keyframe, sin cambios, en cada marco, en medio un segundo un marco de modo que una
carrera puede ser manera de parte anulada . No es un modelo,  pronostica
nada, y ningún dataset tendría que contener su salida.

 Existe tan la ruta entre un clic y una forma pueden ser ejercitados sin pesos. Pone uno arriba como
 hecho de encargo-modelo conexión local y el sugerir fin de obras de la herramienta para acabar - la forma, la acción
de descarga, la conexión  lifecycle, la petición, la tubería de máscara y el editor - cuál es qué
 quieres cuándo  estás pidiendo es mi setup laborable, o es el modelo?. También necesita tampoco una red ni el pesado runtime, así que  contesta en una base instala donde
nada más puede.

Es intencionadamente ausente de la lista de modelo. Nadie escogiendo un modelo tendría que ser ofrecido un
segmenter que puede no segmento; escribiendo el id es la totalidad de cómo  lo logras.

## Modelos de navegador y su estado

El registro de navegador (`frontend/app/src/data/browserInference/fixtures/registry-v1.json`) lista cinco
modelos. Sólo un modelo con una definición en `frontend/browser-inference/src/models/` está apoyado:
el trabajador sabe su graph nombres, formas de entrada y límite de punto, y el envase lleva pruebas para
aquella definición. El resto es experimental:  son en el registro, pero la aplicación no les puede
correr en el navegador. Whichever Manera un modelo está listado, el navegador de la aplicación runtime  una tarea, el punto
sugiere.

| Registro id | Estado | de Modelo | Lo que aquel medio |
| --- | --- | --- | --- |
| `efficient-sam-ti` | EfficientSAM-Ti | soportado | Tiene una definición y pruebas; el real graphs está ejercitado sólo localmente (ve Probado y no probado) |
| `mobile-sam` | MobileSAM | soportado | Tiene una definición (`mobilesam`) y pruebas; el real graphs está ejercitado sólo localmente |
| `efficientvit-sam-l0` | EfficientViT-SAM-L0 | soportado | Tiene una definición y pruebas; el real graphs está ejercitado sólo localmente |
| `slimsam-77-uniform` | SlimSAM-77-entrada | de | Registro experimental uniforme sólo: ninguna definición de navegador, ninguna prueba; la misma familia de punto de asistencia está servida por un backend proveedor |
| `sam2.1-hiera-tiny` | SAM2.1-Hiera-Minúsculo | experimental | Ningún punto-sugerir definición. El envase tiene un [secuencia runtime](architecture/frontend/browser-inference.md#sequence-sessions) para su graphs, probó encima fingir graphs, el cual la aplicación no utiliza; servido por un backend proveedor |

Añadiendo un modelo de registro significa añadir su fila aquí, con el estado la mesa encima define.

### Licencia e integridad de los modelos de navegador

Qué los récords de repositorio sobre la licencia de cada modelo de navegador y aproximadamente cómo sus bytes están comprobados.
Un espacio es un espacio : nada abajo está inferido del nombre del modelo o su editor.

| Registro id | Autoriza grabado en la Integridad | de repositorio clavada en el repositorio |
| --- | --- | --- |
| `efficient-sam-ti` | Código: apache-2.0. Pesos: ninguna licencia separada existe río arriba, así que ninguno está grabado, y la admisión es pendiente (`manifests/efficient-sam-ti.json`) | Sí: medida y SHA-256 del encoder y el descodificador, comprobado después de que descarga y contra el registro es manifestar |
| `mobile-sam` | Ninguno | Ningún: una entrada de registro y una definición, pero ninguna admisión, así que la aplicación tiene no checksums para verificar contra |
| `efficientvit-sam-l0` | Ninguno | Ningún: una entrada de registro y una definición, pero ninguna admisión |
| `slimsam-77-uniform`, `sam2.1-hiera-tiny` | Ninguno | Ningún: entrada de registro sólo |

Sólo un modelo con una entrada en `frontend/app/src/data/browserInference/admissionCatalog.ts` está
ofrecido para descarga en la aplicación, y hoy aquello es EfficientSAM-Ti sólo. Su identidad, medidas y
digiere está leído de su artefacto manifiesta en `manifests/`, la misma forma la Python kernel
valida, el cual también graba la evidencia de licencia su veredicto de admisión está derivado de. Aquel
veredicto es pendiente, porque la licencia de código de un repositorio no es leído como sus pesos' licencia; la
aplicación' la label lee `weights: not established; code: Apache-2.0`. El envase él embarca ningún
peso (`frontend/browser-inference/THIRD-PARTY-NOTICES.md`), así que la licencia de un modelo es una cuestión para
el artefacto que lo lleva. Grabando una licencia y checksums para otro modelo es parte  de
admitirlo, no de definirlo.

### Evidencia de ejecución del navegador

Cada artefacto/runtime el par es su reclamación propia . `execution_providers` En un navegador manifiesta lista los
proveedores el artefacto estuvo corrido encima, nunca cada proveedor que lo podría cargar, y la aplicación deriva
su póliza de ejecución de aquella lista (`executionPolicyFor`): `wasm-only` cuándo único WebAssembly está
grabado, `require-webgpu` cuándo único WebGPU es, `prefer-webgpu` cuándo ambos son. Un anfitrión aquello pide una
póliza el manifiesta no cubre está rechazado con `unverified-execution-provider` antes de cualquier graph
cargas. Nada cae atrás al servidor, a un remoto endpoint o a un proveedor el manifestar omite.

Carrera grabada, 2026-12-07, en `main` en `929e8a95` más este cambio. Linux x86_64, bundled Cromo
(Playwright 1.x build 1255), `onnxruntime-web` 1.29.0, NVIDIA GeForce RTX 5070 Ti (Blackwell, Vulkan
a través de ÁNGULO). Artefacto `robomous/efficient-sam-ti` revisión `b19782d049c0-843761ca46f4`, descargado
de `models.robomous.ai` y comprobado contra el manifestar: `encoder.onnx` 24,799,777 bytes SHA-256
`b19782d0…e7f2`, `decoder.onnx` 16,501,901 bytes SHA-256 `843761ca…2172`. Remisión: `parity.py` en
aquellos mismo graphs contra el ansioso PyTorch modelo en río arriba `d525f622` (fidelidad de exportación: error
de confianza como máximo 5.4e-7, máscara IoU 1.0 encima todo tres casos).

| Proveedor | Cómo  estuvo forzado | Resultado  |
| --- | --- | --- |
| `wasm` | `wasm-only` | Pase. Las máscaras emparejan la remisión digiere encima todo tres casos; error de confianza como máximo 1.8e-7. Codifica 6.1 a 6.5 s, descodifica 0.12 s |
| `webgpu` | `require-webgpu`, así que un pase significa WebGPU Pase | ejecutado. Los proveedores informaron `["webgpu"]`; las máscaras emparejan la remisión digiere encima todo tres casos, IoU 1.0 contra el WebAssembly máscaras; error de confianza como máximo 4.8e-7. Codifica 1.45 s, descodifica 14 ms después del primero (0.5 s) |

```bash
VISIONSET_WEBGPU=1 VISIONSET_REQUIRE_WEBGPU=1 VISIONSET_REQUIRE_BROWSER_MODELS=1 \
    pnpm --filter @visionset/browser-inference test:browser
```

19 pruebas pasaron. `efficientSamWebgpu.spec.ts` También anula un `prepareImage`, asoma el próximo uno es
unpoisoned, asoma un superseded el mango rechazado con `image-superseded`, y asoma una llamada excepcional
resuelta con `disposed` cuándo el runtime está colocado, todo en WebGPU. Sin `VISIONSET_WEBGPU=1`
headless el cromo no tiene ningún adaptador, el WebGPU specs skip, y el más viejo spec graba la negativa
(`webgpu-unavailable`); `VISIONSET_REQUIRE_WEBGPU=1` hace el skip un fallo.

No verificado: cualquiera otro GPU o motor, otros sistemas operativos, Firefox y Safari, fp16, y
MobileSAM y EfficientViT-SAM-L0 en cualquier proveedor (ninguna admisión, así que ningún artefacto para correr). El
EfficientSAM-Ti licencia de pesos es todavía pendiente, así que el modelo queda una descarga explícita y no
es curated. Las otras tareas de navegador No tienen ningún navegador graph: D-FINO, SigLIP 2 y UperNet es
exportable pero nunca fue corrido en un navegador, y está rechazado como inutilizable, no ofrecido.

## Probado y no probado

Qué CI ejercicios, por qué un lector podría asumir  prueba. "Estand-en" medios un procesador de falsificación, modelo
o hub; "la biblioteca real" significa el instalado `transformers` y `torch` en CPU, conduciendo los tensores hicieron en
la prueba. Ninguno CI descargas de trabajo o corre pesos de modelo real, y el `inference-smoke` el trabajo pone
`HF_HUB_OFFLINE=1` para  mantenerlo tan. Los pesos reales están corridos encima reclama en cambio, y la última columna dice
lo que aquella carrera no cubrió; ve [inferencia Real, en demand](#real-inference-on-demand).

| Tarea | familiar | Runtime | Qué CI ejercicios | Unverified |
| --- | --- | --- | --- | --- |
| SlimSAM (`sam`) | el punto sugiere | cpu | Adaptador contra un estand-en; el procesador real y un punto de asistencia aleatoriamente inicializado escrito y leído atrás por el real loader (`test_real_tensors.py`) | En CI, cualquier pase de delantero. Encima demanda: verificado encima uno imagen sintética y su transpose; calidad de salida en las fotografías no es SAM |
| medido 2.1, SAM 3 | punto sugiere | cpu | Cada cargas familiares a través de su mesa de clase propia contra un estand-en (`test_sam_provider.py`, `test_families.py`) | En CI, cualquier pase de delantero y SAM 3  gated descarga. Encima demanda: SAM 2.1 verificó tan SlimSAM es; SAM 3 como grabado bajo |
| Grounding DINO | texto detecta | cpu | Adaptador contra un procesador de colilla y modelo (`test_provider.py`, `test_nms.py`); el detectar orquestación contra un estand-en proveedor (`test_detections.py`) | En CI, cualquier pase de delantero. Encima demanda: la tubería y mapeo de coordenada en el sintético fixture, y un CC0 fotografía y su transpose; calidad de detección no es medida |
| RF-DETR (`rf-detr`) | lista de clase detecta | cpu | mapeo de Clase, `N/A`-supresión de hueco, por-axial scaling, clamping, el piso de marcador, ninguna supresión y cada negativa en literals; el real `RfDetrImageProcessor` y poste-procesador encima mano-escrito logits (`test_rfdetr_provider.py`) | En CI, cualquier pase de delantero. Encima demanda: todo cuatro puntos de asistencia encima cinco fotografías, grabó abajo; calidad de detección no es medida |
| D-FINO (`dfine`) | lista de clase detecta | cpu | Admisión, manifiesta, el Objects365 negativa en el constructor de evidencia y cada negativa; un aleatoriamente inicializado `DFineForObjectDetection` escrito a disco, leído atrás por el real loader y comparado con transformadores' poste propio-procesando en un cuadronocuadrado; los puntos de asistencia' ortografías de clase propia (`test_dfine_provider.py`); mapeo de clase y scaling tan RF-DETR | En CI, cualquier pase de delantero. Encima demanda: todo cuatro puntos de asistencia encima tres fotografías y en `coffee.png` y su transpose, grabó abajo; calidad de detección no es medida |
| SigLIP 2 (`siglip`) | el texto clasifica | cpu | Admisión, manifiesta, cada negativa y las puertas de carga; el marcador, el piso, solo- y multi-label y de-duplicación en literals; un aleatoriamente inicializado `SiglipModel` con el real `SiglipImageProcessor`, comparado con el pase de delantero propio del modelo (`test_siglip_provider.py`) | En CI, cualquier pase de delantero. Encima demanda: el punto de asistencia curated en cpu y dos CUDA GPUs encima seis COCO fotografías, grabó abajo; calidad de clasificación y retirar no es medido |
| OWLv2, BÚHO-ViT (`owl`) | el texto detecta | cpu | Admisión, manifiesta, el safetensors negativa de BÚHO-ViT resolución grande , familiar y cada negativa; las reglas de consulta, acolchados y unpadded restauración de coordenada, clipping, el piso y supresión en literals; los procesadores de imagen de BÚHO reales encima mano-salidas escritas, EXIF orientación, una frase que empareja nada (`test_owl_provider.py`) | En CI, cualquier pase de delantero. Encima demanda: ambos puntos de asistencia en cpu y dos CUDA GPUs en una COCO fotografía y su transpose, y un CLI flujo a través de exportación, grabó abajo; calidad de detección no es medida |
| SlimSAM, SAM 2.1, SAM 3, Grounding DINO | o | cuda, mps | negativa de Aparato (ningún CPU fallback), vocabulario de aparato y fp16 gating contra una linterna de colilla (`test_device.py`) | Encima demanda, cada cual corrió en fp32 encima dos CUDA GPUs, como `cuda` y `cuda:1`. Quieto unverified: fp16, `mps`, fuera-de-texto de memoria de un aparato real |
| punto de | HTTP Remoto sugiere, el texto detecta | Contrato | remoto, póliza anfitriona, credential manejando y texto de error contra un loopback servidor (`test_http_provider.py`, `tests/security/test_inference_credentials_never_logged.py`) | Cualquier real hosted endpoint |
| Navegador EfficientSAM-Ti | el punto sugiere | protocolo | de Trabajador del navegador contra un canal de falsificación; el trabajador construido que corre un generado solo-nodo graph en Cromo (`browser-inference-e2e`) | En CI, el real graphs: su specs skip cuándo `model-artifacts/` es ausente, y CI no lo construye; los escenarios de editor en `browserSuggestion.spec.ts` skip así mismo. Encima demanda: ambos specs corrió contra el real graphs, en WebAssembly y, con `VISIONSET_WEBGPU=1`, encima uno WebGPU adaptador (ve [ejecución de Navegador evidence](#browser-execution-evidence)); otro GPUs, las motor y los navegadores son untested |
| Navegador MobileSAM, EfficientViT-SAM-L0 | el punto sugiere | navegador | la definición y la aritmética de Cada modelo contra sus pruebas de unidad propias (`mobileSam.test.ts`, `efficientVitSam.test.ts`) | El reales graphs: ninguna admisión, así que la aplicación no les puede descargar, y ninguno CI builds de trabajo o les corre |
| Grounding DINO (el texto detecta) | lote pre-etiquetar | cpu | El pre-motor de label y trabajo handler contra un grupo de proveedor de la falsificación, incluyendo anula, fallo y retomar (`test_prelabel.py`, `tests/jobs/test_prelabel_interruptions.py`) | En CI, un modelo real. Encima demanda: un lotededos imágenes en CPU y dos CUDA GPUs en el sintético fixture, y en CPU y un GPU en una fotografía y su transpose. Quieto unverified: lotes largos |
| RF-DETR-Seg (`rf-detr`) | segmento de lista de la clase | cpu | Admisión, manifiesta, resolución familiar y cada negativa; unasked las categorías enmascararon antes del superiores-K, agujeros exactos, piezas separadas y overlaps a través del RLE, por-axiales inversion en un cuadronocuadrado, EXIF orientación, el piso; el real `RfDetrImageProcessor` encima mano-salidas escritas; un punto de asistencia aleatoriamente inicializado leído atrás por el real loader y comparado con el poste propio de la biblioteca-procesando; propone, acepta, release y exportación de COCO descodificaron independientemente (`test_rfdetr_segmentation.py`) | En CI, cualquier pase de delantero. Encima demanda: todo seis puntos de asistencia encima cinco fotografías y en `coffee.png` y su transpose, grabó abajo; calidad de máscara contra un tono de respuesta no es medido |
| D-FINO (lista de clase) | lote pre-etiquetar | cpu | El mismo pre-motor de label como RF-DETR | En CI, un modelo real. Encima demanda: un lotededos imágenes en cpu y dos GPUs, grabó abajo. Quieto unverified: lotes largos |
| UperNet ConvNeXt (`upernet`) | Lista de clase semántica | cpu | Admisión, manifiesta, resolución familiar y cada negativa; el mapeo de clase en literals; logits upsampled a no-medidas nativas cuadradas antes del argmax, comparados con `interpolate` y argmax, y sin cambios por banding; las máscaras exclusivas iguales a la clase propia del ámbito-ruptura de mapa; unclaimed píxeles unlabeled; el piso; el real `SegformerImageProcessor` encima mano-escrito logits, EXIF orientación; un punto de asistencia aleatoriamente inicializado leído atrás por el real loader y comparado con el poste propio de la biblioteca-procesando; propone, acepta, correcto, pre-label, anula, un protegió marco revisado, release, y un `segmentation-png` la exportación descodificó independientemente y leído atrás (`test_upernet_semantic.py`) | En CI, cualquier pase de delantero. Encima demanda: ambos puntos de asistencia en cpu y dos CUDA GPUs, grabó abajo; calidad de máscara contra un tono de respuesta no es medido |
| RTMPose (`rtmpose`) detrás de una tubería | de pose del detector | cpu | Admisión, el clavado manifiesta, medida de descarga y SHA-256 controles en un fetched archivo y encima uno ya encima disco, off-line y https-negativas únicas, un redirigir fuera de https, un traslado corta corto con y sin una periodo declarada contra un servidor de HTTP local; la ventana de cosecha y su inverse encima muchas formas de caja, la verja de muestreo de la Almohada en un bilinear rampa, SimCC descodificando con lazos; batching, orden de caja y proveedores de ejecución contra una falsificación ONNX Runtime; ambos-builds, ausentes y rotos runtime negativas (`test_rtmpose_provider.py`); el esqueleto que empareja, exclusión y negativa, clamping, la negativa de un real JPEG cuyo EXIF la orientación lo gira, el tapónde100 cajas, fuente de confianza, provenance y cada negativa de tubería en contra corredores de falsificación (`test_pose_pipeline.py`); un aceptado y una pose de tubería corregida a través de `coco` keypoints y `ultralytics` exportación de pose (`test_coco_keypoints.py`, `test_yolo_pose.py`) | En CI, ONNX Runtime y cualquier pase de delantero. Encima demanda: `verify_real_inference.py --models rtmpose-m`, el cual corre D-FINO pequeño entonces RTMPose; calidad de pose contra un tono de respuesta no es medido |
| RF-DETR (lista de clase) | lote pre-etiquetar | cpu | El mismo pre-motor de label; el cerrado-negativa puesta en literals (`test_rfdetr_provider.py`) | En CI, un modelo real. Encima demanda: un lotededos imágenes en cpu y dos GPUs, grabó abajo. Quieto unverified: lotes largos |
| SlimSAM, SAM 2.1, SAM 3 | lote pre-etiquetar | cualquier | Rechazado con `UnsupportedPrompt`:  contestan puntos, no palabras (`test_prelabel.py`) | - |
| lote Muy | familiar pre-navegador | de label | No ofrecido: pre-la label es servidor -lado sólo | - |
| Estand-en `visionset/stub-segmenter` | el punto sugiere | cpu | Fin para acabar a través de las rutas de servidor y editor | no es un Estand |
| de modelo-en `visionset/stub-segmenter` en `sequence` | keyframe propagación | cpu | Propaga, anula, un stale aceptar rechazado y una carrera aceptada, en un navegador contra un servidor real (`cycle/propagation.spec.ts`) | no es un modelo |

La fila remota  loopback el servidor es un estand -en para el contrato, no para cualquier proveedor particular.
Timings Y las medidas citadas en esta página es medidasdeun tiempos  a no ser que una prueba o el guión está nombrado.

### Inferencia real, encima demanda

`scripts/verify_real_inference.py` Corre uno punto de asistencia liberado de cada implementación de modelo
a través de una rueda instalada. No es separar de CI, y  rechaza empezar cuándo `HF_HUB_OFFLINE` está
puesto. Para cada modelo  hace un nuevo workspace, y entonces:

1. Crea conexiones en la revisión clavada que `visionset inference providers` ofertas, entonces
   les descarga y comprueba su integridad con el instalado `visionset` orden;
2. ingests El fixture y corre el modelo a través del público SDK (`suggest` o `detect`). Grounding
   DINO también pre-label un lotededos imágenes con `visionset batch pre-label`;
3. Acepta cada propuesta como `provenance="model"` label, toma cada ventaja a través de revisar a
   `accepted`, publica una release y lo verifica;
4. Lee el manifestar atrás y comprueba que cada label es `model` con el esperado `model_ref`
   (`model_id@revision`) y una confianza en `[0, 1]`.

El fixture es el EfficientSAM imagen de paridad (`scripts/browser_models/efficientsam/fixture.py`),
512 x 384, junto con su transpose en 384 x 512. Cada imagen tiene un rectángulo y un círculo con
bordes duros. Un swapped el ancho y la cota aterriza una propuesta en los píxeles incorrectos, así que no puede pasar el
IoU piso. Cada modelo de punto coge un clic  dentro de cada región.  Pasa cuándo  propone un polígono,
el polígono ha IoU al menos 0.8 con la región, y `model_ref` nombra la revisión clavada.
Grounding DINO está pedido cada región  por su nombre de clase. Su caja mejor tiene que lograr IoU 0.5 con
el alcance de la región. El guión No escribe ninguno medios de comunicación al repositorio.  Salva un JSON récord por
modelo con las versiones, aparato, revisión, órdenes, timings y metrics. Los secretos no son grabados.

```bash
bash scripts/build_dist.sh
wheel="dist/visionset-$(cat VERSION)-py3-none-any.whl"
uv venv --python 3.12 /path/to/venv
uv export --locked --no-emit-project --no-dev --no-hashes -o constraints.txt
bash scripts/cooldown.sh uv pip install --python /path/to/venv -c constraints.txt "$wheel"
TMPDIR=/a/disk/with/4GB python scripts/verify_real_inference.py \
    --out evidence --devices cpu,cuda,cuda:1 --wheel "$wheel" \
    --detection-image fixture
```

`python` En la última orden es el entorno nuevo   intérprete, así que lo activa primero. SAM 3
necesidades `HF_TOKEN` puestos a un token cuya cuenta ha sido acceso concedido  a `facebook/sam3`. El
guión lee él del entorno y nunca lo graba. Cada aparato en `--devices` coge su conexión
propia, proyecto y release en el mismo workspace.

Carrera grabada, 2026-12-01. Rueda `visionset-0.0.1b6`, SHA-256 `18f64af5…ce931cfc`, construido de
`aa45e1be`. Python 3.12.12, linterna 2.15.0+cu132, transformadores 5.24.1, huggingface_hub 2.5.0, encima Linux
x86_64 con dos GPUs: la linterna numeró un NVIDIA GeForce RTX 4070 (12 GB) como `cuda` y un NVIDIA
GeForce RTX 5070 Ti (16 GB) como `cuda:1`. Cada conexión corrió en fp32. El IoU los valores son para estos
clics: rectángulo en la imagen de paisaje, círculo en la imagen de paisaje, rectángulo en la imagen
de retrato. Los segundos son para el primer clic, el cual incluye cargar el modelo, y entonces para el
segundo clic en la misma imagen. Cumbre GPU la memoria es qué linterna  destinó en el proceso.

| Modelo, Licencia | de revisión y Resultado | de | Aparato del acceso |
| --- | --- | --- | --- |
| `Zigeng/SlimSAM-uniform-77` @ `79c09c1c` | apache-2.0, abierto | cpu, cuda, cuda:1 | Pase encima todo tres. IoU 0.989, 0.991, 0.995; confianza 0.997 a 1.0. cpu 3.4 s, entonces 0.04 s; cuda 0.9 s, entonces 0.01 s; cuda:1 0.7 s, entonces 0.01 s. Cumbre 2,566 MiB |
| `facebook/sam2.1-hiera-tiny` @ `de431c40` | apache-2.0, abierto | cpu, cuda, cuda:1 | Pase encima todo tres. IoU 0.994, 0.988, 0.989; confianza 0.988 a 0.989. cpu 2.1 s, entonces 0.22 s; cuda 0.27 s, entonces 0.01 s; cuda:1 0.14 s, entonces 0.01 s. Cumbre 502 MiB |
| `facebook/sam3` @ `3c879f39` | SAM Licencia (`other` en la carta de modelo), gated con aprobación manual; `HF_TOKEN` | cpu, cuda, cuda:1 | Pase encima todo tres. El acceso estuvo concedido al token  cuenta, y la descarga tomó 498 s. IoU 0.986, 0.989, 0.987; confianza 0.985 a 0.990. cpu 11.9 s, entonces 0.07 s; cuda 0.85 s, entonces 0.02 s; cuda:1 0.72 s, entonces 0.01 s. Cumbre 2,158 a 2,222 MiB |
| `IDEA-Research/grounding-dino-tiny` @ `a2bb814d` | apache-2.0, abierto | cpu, cuda, cuda:1 | Pase encima todo tres en el sintético fixture. Detección: caja mejor IoU 0.984 (rectángulo), 0.984 (círculo) y 0.983 (rectángulo de retrato); confianza superior 0.72 a 0.93; el primero pedir tomó 3.6 s en cpu y 0.6 s en cuda. Pre-Marcaje el lotededos imágenes escribió 4 label con el mismo IoU, en 9.7 s en cpu, 4.5 s en cuda y 4.4 s en cuda:1. Cumbre 1,743 a 1,916 MiB. Las label estuvieron revisadas, aceptados y liberados |
| EfficientSAM-Ti navegador graphs (`b19782d0…`, `843761ca…`) | apache de Código-2.0; ninguna licencia de pesos separada (ve encima) | Cromo, WebAssembly | Pase. `pnpm --filter @visionset/browser-inference test:browser` Con `VISIONSET_REQUIRE_BROWSER_MODELS=1`: 17 pruebas, 11 de ellos en `efficientSam.spec.ts`. El navegador emparejó la máscara de remisión de la Python para cada caso (SHA-256), y la confianza diferida por como máximo 1.8e-7. Codificando tomó 5.9 s y un descodificar 0.11 a 0.13 s. `browserSuggestion.spec.ts`: 12 pruebas en el editor con `VISIONSET_LIVE_MODEL_SMOKE=1`, incluyendo la descarga viva del 41.3 MB de `models.robomous.ai`. La primera activación tomó 5.0 s, y reactivando después de un reload tomó 0.7 s sin segunda descarga |

Cada release en la carrera verificó, y su manifestar llevado `provenance` `model`, el esperado
`model_ref` y una confianza en cada label. El tiempo de descarga en `cuda` y `cuda:1` era un cache
golpe, porque aquellas conexiones compartieron el workspace cache con el `cpu` un.

Grounding DINO en una fotografía. El mismo guión lo corrió encima `coffee.png` de scikit-imagen
v0.24.0 (`skimage/data/coffee.png`, SHA-256 `cc02f8ca…`, CC0 por Rachel Michetti, 600 x 400) y su
transpose, pidiendo `cup`, en cpu y cuda, de una rueda construida en `2ea6ee7a` (SHA-256
`2b8503c8…`):

```bash
python scripts/verify_real_inference.py --out evidence --models grounding-dino --devices cpu,cuda \
    --wheel dist/visionset-0.0.1b6-py3-none-any.whl --detection-image coffee.png \
    --detection-licence "CC0, Rachel Michetti, scikit-image v0.24.0" --detection-phrase cup
```

Ambos aparatos pasaron. Cada imagen cogía una candidata : confianza 0.90 en la fotografía, con la caja
x 171.2, y 16.6, 238.4 x 291.3, y 0.69 en el transpose, con la caja x 17.4, y 170.2, 291.1 x
242.5. Aquello es la misma caja  con sus hachas swapped, dentro 4 píxeles. Dibujado en la fotografía, la caja
encierra la copa. El pre-la label escribió uno etiqueta por imagen, en 10.7 s en cpu y 4.6 s en cuda, y
la release verificó. El guión tiene ningún tono de respuesta para una fotografía, así que  comprueba que una caja existe
y mentiras dentro de la imagen. El guión no mide calidad de detección.

RF-DETR En fotografías, 2026-12-04. El guión corrió cada RF-DETR punto de asistencia en `coffee.png`
(como encima, de scikit-imagen v0.25.2) y su transpose, pidiendo la clase `cup`, de una rueda
construida en este cambio con `uv build --wheel` (ningún UI bundle, el cual la inferencia  no leída) e
instalado con el cerró constreñimientos: Python 3.12.12, linterna 2.15.0+cu132, transformadores 5.24.1, el mismo
 dos GPUs. Cada conexión corrió en fp32 y cada carrera pasó: tres archivos descargadas e
integridad-comprobado, una propuesta aceptada con `inference accept --only`, uno etiqueta pre-labeled en
el transpose, revisado, liberado y verificado con el clavado `model_ref` en ambas label. La
caja es x, y, ancho, cota en la fotografía; los segundos son `inference propose`, un proceso fresco
que cargas el modelo.

| Modelo, Fotografía | de | Aparato de la revisión | Transpose | Proponer |
| --- | --- | --- | --- | --- |
| `Roboflow/rf-detr-nano` @ `9f201577` | cpu, cuda, cuda:1 | 0.942, 170.9, 16.2, 239.1 x 294.3 | 0.960, 15.9, 172.6, 293.1 x 240.7 | 4.1 s, 5.4 s, 6.3 s |
| `Roboflow/rf-detr-small` @ `3bdc4650` | cuda | 0.946, 170.7, 17.2, 238.0 x 293.1 | 0.945, 16.2, 172.1, 292.4 x 240.9 | 4.1 s |
| `Roboflow/rf-detr-medium` @ `1b5b6724` | cuda | 0.950, 171.4, 17.1, 236.1 x 294.2 | 0.911, 17.3, 170.7, 292.5 x 239.0 | 4.0 s |
| `Roboflow/rf-detr-large` @ `f62f7dd5` | cpu, cuda, cuda:1 | 0.943, 170.7, 16.5, 237.0 x 292.6 | 0.960, 17.5, 171.6, 292.2 x 243.8 | 4.6 s, 4.2 s, 4.2 s |

El transpose  la caja es la fotografía  es con sus hachas swapped, dentro 4 píxeles, el cual un swapped
ancho y cota en el por-axiales scaling no podría producir. El mismo día, del árbol de fuente,
cada punto de asistencia corrió encima cinco fotografías - `astronaut.png` (NASA, dominio público), `chelsea.png`
(CC0) y `coffee.png` de scikit-imagen, Matplotlib  `grace_hopper.jpg` (dominio público), y el ejemplo propio de la
carta de modelo, COCO val2017 `000000039769` - en `cuda` y `cuda:1` en fp32, `cuda:1`
en fp16, y nano y grande en cpu. Cada cual encontrado la persona, gato, copa, lazo, ambos gatos y ambos
remotes, y dibujados en los cuadros cada tierras de caja en su objeto. Un delantero tibio y
poste-el proceso tomó 9.5 a 13.5 ms (nano) y 15.4 a 24.7 ms (grande) en el GPUs, 96 a 103 ms y
311 a 317 ms en el cpu; cumbre GPU memoria 141 MiB (nano) a 211 MiB (grande) en fp32, 73 a 113 MiB
en fp16. fp16 Contestó dentro 0.01 en confianza y 1 píxel de fp32 para nano. Un lleno
CLI flujo corrió con nano en `cuda`: un proyecto con ocho clases (un `Tie`, un `traffic_light`,
un `rectangle`), las cinco fotografías ingested, cuatro de cinco propuestas en la COCO imagen aceptada
con `inference accept --only` (el couch, en 0.38, no fue), `batch pre-label` en el otro cuatro
(5 label en 4.0 s), reseña a `accepted`, `batch finish --promote`, una release de 9 label que
verificados, y `coco` y `yolo` exportaciones cuyas cajas emparejaron el almacenó label. Un schema nombrando ninguna
COCO categoría, `--prompt text_detect`, `--task segment` y `--geometry polygon` era cada rechazado
con un código y escribió nada, y un escrito-en `Roboflow/rf-detr-seg-nano` estuvo rechazado con
`INFERENCE_CONNECTION_NOT_RUNNABLE` antes de que  cargó; aquella build tuvo ninguna familia
de segmentación. Cumbre GPU la memoria no es en los récords del
 guión para RF-DETR, porque sus carreras de modelo en el `visionset` subprocesses. No comparado: paridad
con el río arriba `rfdetr` los puntos de asistencia propios del envase y predictor.

RF-DETR-Seg En fotografías, 2026-12-04. El guión corrió cada RF-DETR-Seg punto de asistencia en
`coffee.png` (SHA-256 `cc02f8ca…`, tan encima) y su transpose, pidiendo la clase `cup`, en
`cpu`, `cuda` (RTX 4070) y `cuda:1` (RTX 5070 Ti), de una rueda construida en este cambio con
`uv build --wheel` e instalado con el cerró constreñimientos: Python 3.12.12, linterna 2.15.0+cu132,
transformadores 5.24.1, huggingface_hub 2.5.0. Cada conexión corrió en fp32 y todo 18 carreras pasaron:
tres archivos descargadas e integridad-comprobado, una propuesta de máscara aceptada con
`inference accept --only`, uno enmascara pre-labeled en el transpose, revisado, liberado y verificado
con el clavado `model_ref` en cada label. EL área de la máscara y encerrando caja (x, y, ancho,
cota) es en la fotografía, del `cuda` carrera; el transpose IoU es el transpose  máscara
mejor, transposed atrás, contra la fotografía es; los segundos son `inference propose`, un proceso
fresco que cargas el modelo, en cpu, cuda y cuda:1.

| Modelo, Fotografía | de | Descarga de la revisión | Transpose IoU | Propone |
| --- | --- | --- | --- | --- |
| `Roboflow/rf-detr-seg-nano` @ `472badbc` | 134.4 MB | 0.959, 51,118 px, 173, 18, 239 x 291 | 0.943 | 5.4 s, 4.2 s, 4.3 s |
| `Roboflow/rf-detr-seg-small` @ `f4dbd7b1` | 134.9 MB | 0.959, 51,055 px, 173, 18, 239 x 291 | 0.973 | 3.4 s, 4.2 s, 4.2 s |
| `Roboflow/rf-detr-seg-medium` @ `f9bac6ed` | 142.9 MB | 0.968, 51,013 px, 174, 18, 234 x 290 | 0.943 | 3.7 s, 4.1 s, 4.2 s |
| `Roboflow/rf-detr-seg-large` @ `ae012d51` | 144.9 MB | 0.966, 50,876 px, 173, 18, 235 x 290 | 0.958 | 3.6 s, 4.1 s, 4.2 s |
| `Roboflow/rf-detr-seg-xlarge` @ `f8279a8b` | 152.5 MB | 0.959, 50,898 px, 173, 18, 235 x 289 | 0.976 | 3.9 s, 4.1 s, 4.4 s |
| `Roboflow/rf-detr-seg-xxlarge` @ `4a183fe0` | 154.7 MB | 0.957, 50,866 px, 173, 18, 235 x 289 | 0.949 | 4.3 s, 4.2 s, 4.7 s |

El mismo día, del árbol de fuente, cada punto de asistencia corrió a través de `inference propose` encima cuatro COCO
val2017 fotografías - `000000039769` (dos gatos, dos remotes), `000000000785` (un esquiador),
`000000000139` (un salón) y `000000001000` (un grupo de catorce niños) - y en una copia
de `000000039769` almacenó rotated con EXIF orientación 6; nano, pequeño y grande en `cuda`, medio,
xlarge y xxlarge en `cuda:1`, todo fp32, en el default piso de 0.35. Cada máscara de cada
propuesta estuvo descodificada independientemente con pycocotools y comparado con transformadores' propios
`post_process_instance_segmentation(..., return_binary_maps=True)` en el mismo cuadro, filtrado
al pidió clases: IoU 1.0 para cada uno de 207 propuestas, y ningún caso de remisión unmatched.
Las propuestas por cuadro eran 4 a 5, 2, 8 a 9 y 14 a 15; cada niño es su caso propio ,
overlapping casos (un niño y la raqueta aguantada delante de ellos) tanto mantener el compartió píxeles,
y dibujados en los cuadros cada tierras de máscara en su objeto. El EXIF la copia estuvo medida como 640 x 480
y sus máscaras emparejaron el cuadro íntegro es en IoU 0.989 a 0.997 (la copia era re-codificado).
fp16 nano En `cuda:1` emparejó fp32 en máscara IoU 0.982 o más y dentro 0.009 en confianza, y
cayó un caso que fp32 puntuable 0.354. Un pase de delantero tibio tomó 10.5 ms (nano) a 28 ms
(2xlarge) en el GPUs.

Un lleno CLI flujo corrió con nano en `cuda`: un proyecto con diez clases de máscara, los cinco cuadros
ingested, tres de cuatro propuestas en `000000039769` aceptados con `inference accept --only` y
leer byte posterior para byte, `batch pre-label` en el resto (29 máscaras en 4.2 s), un pre-labeled la máscara
corregida a través de `annotation update` con un corte de agujero y una pieza separada añadieron, los cuales leen píxel
posterior para píxel y descodificado identically en el editor  `decodeMask` (cuál re-lo codificó a las mismas
 cuentas), reseña a `accepted`, `batch finish --promote`, una release de 32 máscaras que verificados,
y un `coco` exportación. pycocotools Descodificó todo 32 exportó píxel de segmentaciones para el píxel igual al
 almacenó máscaras, con `area` la cuenta de píxel, `bbox` la caja de encerrar, `iscrowd` 0, medidas de imagen
y categoría ids emparejando el schema, 2 máscaras con agujeros y 9 en más de una pieza preservó.
Dos ventajas marcadas tan tocados, uno con aceptó las propuestas movieron a `annotated` y uno con la
máscara corregida, quedó byte para el byte sin cambios por un `batch pre-label --replace-model-labels`. Rechazado antes de
cualesquier pesos cargados, escritura nada: `--task detect`, `--geometry polygon`, `--geometry bbox`,
`--prompt text_detect` y `--prompt point_suggest` en `propose` y `batch pre-label`, y un
schema cuyas clases admiten únicas `bbox` o únicos `polygon` (`SCHEMA_HAS_NO_DETECTABLE_CLASS`). Un
schema nombrando ninguna COCO categoría estuvo rechazada con `UNSUPPORTED_PROMPT` una vez el vocabulario estuvo leído.
Con un byte de `model.safetensors` flipped en un separado cache, `check-integrity` contestó
`WEIGHTS_DAMAGED` y poner la conexión atrás a no poner arriba, y `download --repair` lo restauró.
No comparado: paridad con el río arriba `rfdetr` los puntos de asistencia propios del envase y predictor; calidad
de máscara contra un tono de respuesta.

D-FINO en fotografías, 2026-12-06. El guión corrió cada D-punto de asistencia FINO en `coffee.png`
(SHA-256 `cc02f8ca…`, tan encima) y su transpose, pidiendo la clase `cup`, en `cpu`, `cuda`
(RTX 4070) y `cuda:1` (RTX 5070 Ti), de una rueda construida en este cambio con `uv build --wheel`
(SHA-256 `06c16a26…`) e instalado con el cerró constreñimientos: Python 3.12.12, linterna
2.15.0+cu132, transformadores 5.26.0, huggingface_hub 2.5.0. Cada conexión corrió en fp32 y todo
12 carreras pasaron: tres archivos descargaron a un vacíos cache e integridad-comprobado, una propuesta
aceptada con `inference accept --only`, el transpose pre-labeled, revisado, liberado y
verificado con el clavado `model_ref` en cada label. La caja es x, y, ancho, cota en la
fotografía, del `cuda` carrera; los segundos son `inference propose`, un proceso fresco que cargas
el modelo, en cpu, cuda y cuda:1, mientras las carreras del otro aparato compartieron la máquina.

| Modelo, Fotografía | de | Descarga de la revisión | Transpose, más `cup` | Proponer |
| --- | --- | --- | --- | --- |
| `ustc-community/dfine-small-coco` @ `f79e65b5` | 41.5 MB | 0.913, 170.7, 16.5, 252.1 x 296.6 | 0.809, 16.9, 171.4, 296.1 x 249.7 | 23.7 s, 14.1 s, 9.5 s |
| `ustc-community/dfine-medium-coco` @ `4ab9f5e4` | 78.7 MB | 0.957, 171.1, 16.9, 246.3 x 293.5 | 0.704, 16.7, 171.6, 220.7 x 238.6 | 20.9 s, 8.7 s, 7.5 s |
| `ustc-community/dfine-large-coco` @ `aa8f8211` | 125.6 MB | 0.969, 171.2, 16.9, 237.7 x 294.5 | 0.829, 16.9, 172.4, 195.9 x 239.0 | 6.6 s, 4.7 s, 9.3 s |
| `ustc-community/dfine-xlarge-coco` @ `ea4f6be7` | 251.6 MB | 0.969, 171.1, 16.7, 238.3 x 292.8 | 0.964, 16.8, 170.9, 292.1 x 241.4 | 20.7 s, 10.3 s, 9.2 s |

Pequeño es y xlarge  transpose la caja es la fotografía  es con sus hachas swapped, dentro 3.1 píxeles.
Medio y grande dibujó caja más a escasa en el transpose; transformadores' poste propio-procesando del mismo
 pase de delantero dibuja la misma caja, a 2.2e-5 px, de modo que es lo que aquella respuesta de modelos para el
cuadro girado, no un mapeo de coordenada. El mismo día, del árbol de fuente, cada punto de asistencia corrió
encima tres fotografías - COCO val2017 `000000039769` (el ejemplo de la carta de modelo), `coffee.png` y
Matplotlib  `grace_hopper.jpg` (dominio público) - en ambos GPUs en fp32, pidió todo 80 clases
en un piso de 0.3, y estuvo comparado con `AutoImageProcessor` plus `DFineForObjectDetection` y
`post_process_object_detection(..., target_sizes=...)` en el mismo cuadro: las mismas detecciones en
el mismo orden, puntúa igual, boxea dentro 3.1e-5 px. Cada cual encontrado los dos gatos y dos remotes, la
copa, y la persona y lazo; el procesador giró cada cuadro, 640 x 480, 600 x 400 y 512 x
600, a un 640 x 640 entrada. En el CPU el punto de asistencia pequeño  logits para la imagen de la carta de modelo
emparejó el esperado valora los controles de guión de conversión de transformadores dentro 3.3e-5; en el GPUs
 difirieron por hasta 0.037 mientras cada detección se quedó igual.

Un lleno CLI flujo corrió con pequeño en `cuda:1` en un throwaway workspace: `inference providers` listó
el cuatro comisarió puntos de asistencia como admitidos con el ofrece `(detect, class_list, {bbox})`; un
proyecto con ocho clases de caja (`cat`, `remote`, `sofa`, `couch`, `Person`, `tie`, `cup`,
`rectangle`) y las tres fotografías ingested; `inference plan` nombró todo ocho como pedido, en
`bbox`; `inference propose` en la COCO imagen propuso dos gatos, dos remotes y el sofá y
escribió nada; los gatos y remotes estuvo aceptado con `inference accept --only` (el sofá no
fue); y `batch pre-label` labeled los otros dos cuadros (la copa; la persona y lazo) en 5.0 s.
Ningún `couch` era nunca propuesto, porque las olas de jefa él `sofa`. Rechazado con un código y escritura
nada: `--task segment` (`UNSUPPORTED_TASK`), `--geometry polygon` (`GEOMETRY_NOT_PRODUCED`) y
`--prompt text_detect` (`UNSUPPORTED_PROMPT`) en ambos `propose` y `batch pre-label`, antes de cualesquier
pesos cargados, y un schema cuya clase única admite `polygon` (`SCHEMA_HAS_NO_DETECTABLE_CLASS`).
Un schema nombrando ninguna COCO clase estuvo rechazada con `UNSUPPORTED_PROMPT` una vez el vocabulario estuvo leído.
No comparado: paridad con el río arriba `Peterande/D-FINE` código y su `.pth` puntos de asistencia; fp16.

SigLIP 2 en fotografías, 2026-12-05. El guión corrió `google/siglip2-base-patch16-224` @
`75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2` con `--classification-key` encima seis COCO val2017
fotografías (139, 285, 632, 724, 1000 y 39769), sobre un schema de 14 clases del cual cada
fotografía asoma algunos y `dog`, `bicycle`, `airplane`, `violin` y `giraffe` ninguno (9 está asomado).
 Corrió en `cpu`, un RTX 4070 y un RTX 5070 Ti, en fp32, encima Python 3.13.12, linterna 2.15.0+cu132 y
transformadores 5.24.1, y cada carrera pasó. En cada aparato:

- `detect`, `segment` y `bbox`-las peticiones únicas estuvieron rechazadas con `UNSUPPORTED_TASK` o
  `GEOMETRY_NOT_PRODUCED` antes de cualesquier pesos cargados.
- La label superior de cada fotografía era uno  asoma: una televisión 0.0080, un oso 0.405, una cama 0.0186, un
  signo de parón 0.961, una raqueta de tenis 0.0024 y un gato 0.0063. Ninguna clase ausente puntuada encima 3.9e-5.
- En un piso de 0.001, 8 etiquetas estuvieron escritas; en 0.3 sólo el oso y el signo de parón. `single_label`
  Contestó la clase superior o nada.
- Cuatro ortografías de cada label eran tagged una vez.
- Un segundo corredor reprodujo los marcadores exactamente. CUDA Difirió del CPU por como máximo 1e-6 encima un
  GPU y 1.6e-4 en el otro; fp16 difirió de fp32 por como máximo 0.0074, con las mismas label superiores.
- `batch pre-label --task classify` Escribió exactamente las etiquetas el corredor regresó, y la release
  verificada con el clavado `model_ref`.

No medido: retira. Una persona en fotografía 1000 puntuable 0.0001, y el refrigerador en fotografía
139 se quedó untagged en 0.001. El tono de respuesta estuvo escrito por el ingeniero quién corrió el control, y COCO licencia de cada
fotografía no fue grabado individualmente.

SigLIP 2 como ONNX graphs: un control de viabilidad, 2026-12-05. Nada ONNX barcos en el producto, y
ningún navegador runtime estuvo construido; aquella obra pertenece a
[#1486](https://github.com/Robomous/VisionSet/issues/1486). El mismo punto de asistencia y las fotografías
estuvieron exportados a ONNX en un throwaway entorno y comparado con PyTorch fp32 en el CPU, con
tokenization e imagen preprocessing dejó en Python. Observaciones sólo:

- Ambos exportadores obraron: `torch.onnx.export` con `dynamo=True` (opset 20) y el legado
  TorchScript un (opset 18, deprecated en esta linterna). La imagen graph es 372.9 MB y el texto
  graph 1130.6 MB, cada cual un en fila india bajo el 2 GB protobuf límite, con un eje de lote dinámico y un
  fijo 64-token secuencia. Exportaciones de atención como sencillos `MatMul` y `Softmax`.
- El texto encoder es 75% del total, y aproximadamente 786 MB de su 1.13 GB es el 256k-token
  embedding mesa.

| Proveedor | de Ejecución de la variante | diferencia de marcador más Grande | la clase Superior acuerda |
| --- | --- | --- | --- |
| fp32, dynamo | CPU | 9.5e-7 | 6 de 6 |
| fp32, dynamo | CUDA | 4.1e-4 | 6 de 6 |
| fp32, legado | CPU | 1.4e-6 | 6 de 6 |
| fp32, legado | CUDA | 4.8e-5 | 6 de 6 |
| fp16 | CPU | 5.9e-4 | 6 de 6 |
| fp16 | CUDA | 2.2e-4 | 6 de 6 |
| int8, `quantize_dynamic` | CPU | 0.81 | 5 de 6 |

fp16 Mitades las medidas (187.1 MB y 566.0 MB). Naive Dinámico int8 no es utilizable: imagen embeddings
caída a un cosine de 0.60 contra la remisión, y uno cambios de clase superior; estático o calibrado
quantization no fue probado. Qué esto no resuelve: el tokenizer es el 34 MB Gemma
SentencePiece un y quedado en Python, sin Javascript tokenizer comprobado para token-para-token
paridad; la imagen preprocessing (bilinear resize a 224 x 224 sin mantener la proporción de aspecto,
desviación mala y estándar 0.5) no fue ported, así que un navegador resize  el efecto en los marcadores es
unmeasured; la jefa de marcador `sigmoid(exp(logit_scale) * cos + logit_bias)` mentiras fuera del graphs,
así que ambas constantes tienen que embarcar con el modelo; y `onnxruntime-web` (WebAssembly o WebGPU), un techo
de memoria del navegador y graph pases de fusión no fueron corridos.

Un GPU pasado de número el último un. En la misma máquina, un SlimSAM conexión en `cuda:2` con el
`aa45e1be` la rueda fallada en su primera sugerencia con linterna  `AcceleratorError: CUDA error: invalid
device ordinal`. Aquello está fijado: resolución de aparato ahora cuenta el GPUs, tan con el *`2ea6ee7a` rueda
la misma conexión logged el fallback aviso, corrió en el CPU y pasó. `cuda:1` Todavía corrió en
su GPU. Aquel CPU fallback desde entonces ha sido sacado: la misma conexión es ahora rechazada como
`INFERENCE_DEVICE_UNAVAILABLE`.

El navegador graphs está clavado por hash, no reconstruido identically. Un fresco `export.py` con el
cerrado `browser-models` grupo (linterna 2.15.0, onnx 1.23.2) escribió graphs de las mismas medidas como el
publicados unos pero con diferentes SHA-256s; el publicado graphs estuvo construido con linterna 2.14.0 y onnx
1.22.0. `parity.py` Pasó en el fresco graphs y escribió un `reference.json` con las mismas máscaras y
confianzas. Las carreras de navegador encima utilizaron el publicados graphs, los cuales emparejan el registro.

OWLv2 Y BÚHO-ViT en fotografías, 2026-12-05. El guión corrió
`google/owlv2-base-patch16-ensemble` @ `cfd3195ba4ea9592eec887ded089f4c08eff231d` y
`google/owlvit-base-patch32` @ `cbc355fb364588351c5d51c7f74465e8e7ec6f72` encima COCO val2017
`000000039769` (640 x 480, dos gatos y dos remotes) y su transpose, pidiendo `cat`, con
`--detection-absent giraffe` y `--detection-floor 0.2`, en `cpu`, `cuda` (RTX 4070) y `cuda:1`
(RTX 5070 Ti), de una rueda construida en este cambio con `uv build --wheel` e instalado con el
cerró constreñimientos: Python 3.13.12, linterna 2.15.0+cu132, transformadores 5.24.1. Cada conexión corrió
en fp32 y todo seis carreras pasaron: 8 y 7 archivos descargadas e integridad-comprobado, ambos gatos encontrados
en ambas imágenes, `giraffe` contestó sin candidato en cada imagen, dos label pre-labeled por
imagen, revisado, liberado y verificado con el clavado `model_ref`. La caja es x, y, ancho,
cota; los segundos son una detección interactiva tibia  en `cuda:1`; la memoria es cumbre  destinó.

| Fotografía | de modelo, gato superior | Transpose, el gato superior | Anima detecta | memoria de Cumbre |
| --- | --- | --- | --- | --- |
| OWLv2 base | 0.68, 6.6, 51.3, 322.8 x 425.7 | 0.65, 55.3, 6.7, 422.2 x 311.8 | 0.09 s (cpu 2.2 s) | 771 MiB |
| BÚHO-ViT base | 0.29, 325.0, 20.4, 315.0 x 352.8 | 0.64, 53.8, 3.5, 421.8 x 296.1 | 0.03 s (cpu 0.28 s) | 620 MiB |

OWLv2  transpose la caja es la fotografía  es con sus hachas swapped, dentro 11 píxeles, en un cuadro
acolchado en el fondo en una orientación y en el derecho en el otro; scaling por los lados propios del
 cuadro en vez de la plaza acolchada habría encogido él por un barrio encima uno axial. El segundo
gato puntuado 0.62 (OWLv2) y 0.25 (BÚHO-ViT). El mismo día, del árbol de fuente, ambos corrieron en
`coffee.png` y COCO `000000000785` (un esquiador): OWLv2 encontró la copa en 0.45 y la persona en
0.37, BÚHO-ViT la persona en 0.33 y la copa abajo 0.1; las cajas emparejaron transformadores' propios
`post_process_object_detection` al decimal antes de clipping. fp16 En `cuda:1` contestó dentro
0.01 en confianza de fp32, y dentro 1 píxel exceptúa un OWLv2 caja de gato cuyo ancho cambiado por
10.5 píxeles. Un
lleno CLI flujo corrió con cada en un throwaway workspace (OWLv2 en `cuda:1`, BÚHO-ViT en `cuda`) en un
piso de 0.2: un schema de `cat`, `remote_control`, `Person`, `cup` y `giraffe`, tres
fotografías ingested, `inference propose` en los gatos con las propuestas aceptaron a través de
`inference accept --only`, `batch pre-label` en el resto, `annotation list` leyendo cada label
atrás de un proceso fresco, reseña a `accepted`, `batch finish --promote`, `release publish` y
`release verify`, y `coco` y `ultralytics` exportaciones. OWLv2 Escribió 6 label y BÚHO-ViT 4;
tampoco escribió un `giraffe`. Cada COCO `bbox` equalled su label almacenada a los cuatro decimales COCO
escribe (diferencia más grande 4.9e-5 px), y cada YOLO línea, scaled atrás a píxeles, hasta dentro
6.4e-4 px. `--task segment` Estuvo rechazado antes de un modelo cargado. No comparado: paridad con la implementación escénica propia de
Google; imagen-detección guiada.

UperNet ConvNeXt En fotografías, 2026-12-06. El guión corrió
`openmmlab/upernet-convnext-tiny` @ `876ffc56b819a829448f7e81e9f8606deef6fb65` y
`openmmlab/upernet-convnext-base` @ `13a9c410ff779f25236a8d24802d2742e4694e9c` encima COCO val2017
`000000000139` (640 x 426, un salón) y su transpose, con la frase `wall` y las
clases `floor`, `ceiling`, `windowpane`, `person`, `television_receiver` y `unicorn`, en
`cpu`, `cuda` (RTX 4070) y `cuda:1` (RTX 5070 Ti).  Utilizó una rueda construida en este cambio con
`uv build --wheel` e instalado con el cerró constreñimientos: Python 3.13.12, linterna
2.15.0+cu132, transformadores 5.26.0. Cada conexión corrió en fp32 y todo seis carreras pasaron. Exactamente
el manifestar es tres archivos estuvieron comprobadas. Cinco máscaras estuvieron propuestas en la fotografía y la muro
estuvo aceptada. El transpose era pre-labeled con 5 máscaras (minúsculos) o 4 (base), revisado, liberado
y verificado con el clavado `model_ref`. En cada cuadro cada clase hubo como máximo una máscara, en la medida del
cuadro, y ningún píxel era en dos máscaras.

| El modelo | Propuesto en la fotografía: confianza, los píxeles | Proponen (cpu, cuda, cuda:1) |
| --- | --- | --- |
| muro | minúscula 0.85, 93,143; piso 0.93, 48,043; techo 0.92, 23,533; windowpane 0.77, 19,653; auricular televisivo 0.98, 13,110 | 13.6 s, 9.1 s, 8.5 s |
| muro | de base 0.88, 88,374; piso 0.94, 48,724; techo 0.93, 21,300; windowpane 0.81, 22,021; auricular televisivo 0.94, 14,046 | 14.2 s, 12.5 s, 7.9 s |

Tampoco la categoría superior del modelo para cualquier píxel era `person`, así que la mujer en el cuadro cogía ninguna máscara.
`unicorn`, El cual ADE20K no nombra, cogía nada. El acuerdo de la muro con el transpose  muro, transposed atrás, era IoU 0.31 (minúsculo) y
0.32 (base). Aquello está grabado pero no aguantado a un piso: una escena parser etiqueta una sala girada en su
lado de manera diferente. El mapeo de coordenada estuvo comprobado en una manera diferente. El mismo día, del
árbol de fuente, cada punto de asistencia corrió en `000000000139`, `000000000632` (un dormitorio, 640 x 483) y
`000000000724` (una calle, 375 x 500) con todo 150 label pidieron. Cada píxel estuvo poseído exactamente una vez,
y el mapa de label equalled `transformers`' `post_process_semantic_segmentation` en el cuadro'
medida en cada píxel. Minúsculo corrió en el RTX 4070, base en el RTX 5070 Ti, y minúsculo en cpu para la
calle. Una llamada tibia tomó 41 a 58 ms en el GPUs y aproximadamente 1 s en cpu, en una cumbre de 931 MiB (minúsculo)
y 1,163 MiB (base). Dibujado sobre los
cuadros, la tierra de máscaras en las muro, pisos, ventanas, camas, carretera, cielo y árboles. Los cuadros son
COCO imágenes  bajo la COCO condiciones de uso, y ninguno está cometido. No comparado: paridad con
mmsegmentation  inferencia propia; calidad de máscara contra un ADE20K tono de respuesta; fp16.

UperNet ConvNeXt Minúsculo como un ONNX graph: un control de viabilidad, 2026-12-06. Nada ONNX barcos,
y ningún navegador runtime estuvo construido; ejecución de navegador es
[#1587](https://github.com/Robomous/VisionSet/issues/1587) es. El punto de asistencia estuvo exportado en CPU en
un throwaway entorno (onnx 1.23.2, onnxruntime 1.29.0, onnxscript 0.7.2, las versiones
`uv.lock` alfileres). Observaciones sólo:

- `torch.onnx.export` Con `dynamo=True` obró: opset 20, un 238 MB fp32 graph con dato externo,
  un fijo 1 x 3 x 512 x 512 entrada y operadores sencillos (`Conv`, `LayerNormalization`, `Gelu`,
  `Resize`, `AveragePool`, `MatMul`). El legado TorchScript el exportador fallado en la pirámide
  pooling módulo  `adaptive_avg_pool2d`, de quién 3- y salidasde6 celdas no dividen la característicade16
  celdas mapa.
- En el CPU proveedor de ejecución, contra PyTorch fp32 en las tres fotografías encima, el más grandes
  logit la diferencia era 5.3e-5, y el mapa de label en la medida del cuadro acordado en cada píxel. Un
  pase de delantero tomó 1.1 s.
- El graph  la salida es el lleno 150 x 512 x 512 logit tensor, 157 MB de float32 por cuadro.
  Un puerto de navegador querría el argmax, o un más pequeño logit mapa, en el graph. fp16, quantization,
  WebGPU y `onnxruntime-web` no fue probado.

Detección-basó seguir con D-FINO, 2026-12-07. `scripts/verify_real_tracking.py` Corrió
`ustc-community/dfine-small-coco` en `f79e65b5` (apache-2.0, COCO-único) sobre un ocho-marco
440 x 300 clip panned a través de `coffee.png` (scikit-imagen, CC0, SHA-256 `cc02f8ca…`), la ventana
que mueve 20 píxeles un marco, con puesto 6 repitiendo puesto 3  bytes.  Corrió en cpu y cuda
(un RTX 4070), Python 3.13.12, linterna 2.15.0+cu132, transformadores 5.26.0, de una fuente checkout,
con `iou_threshold` 0.3, `max_gap` 1 y un piso de 0.5:

```bash
python scripts/verify_real_tracking.py --photo coffee.png \
    --photo-licence "CC0, Rachel Michetti, scikit-image" --phrase cup --out evidence --devices cpu,cuda
```

Ambos aparatos pasaron cada control. Las tres archivos descargadas y verificó. Uno `cup` la pista
cubrió todo ocho puesto, su caja que mueve de x 170.4 a x 30.6 con la cacerola, en confianza
0.54 a 0.89. Puesto 3 y 6 era una ventaja con dos ocurrencias, dos caja ids y la misma caja.
Dos propuestas sobre la misma gama eran iguales, ids incluyó. Aceptando escribió ocho label y uno
siguen con ocho observaciones, y aceptando otra vez escribió nada. Una propuesta tomó 2.9 s y entonces
0.8 s en cpu, y 1.3 s y entonces 0.1 s en cuda. El detector también contestó un segundo, caja más corta
en la misma copa en seis marcos, el cual acaecía una segunda pista : la asociación no suprime
duplicados. Ningún tono de respuesta estuvo utilizado, así que esto prueba el workflow, la identidad de ocurrencia y
el determinismo. No prueba siguiendo calidad.

RTMPose Detrás D-FINO en fotografías, 2026-12-07. `verify_real_inference.py --models rtmpose-m
--devices cpu,cuda` Corrió de una rueda construida de este cambio, en un entorno fresco con un vacío
Hugging Cara cache y ninguno pesos de pose encima disco, encima dos fotografías de personas (Ultralytics ventajas
de muestra: `zidane.jpg`, 1280 x 720, y `bus.jpg`) y su transposes. D-FINO pequeño pedido
`person`, y RTMPose-m @ `1a921cb472a6` estimó cada caja. El ONNX la archivo estuvo descargada de
`https://models.robomous.ai/models/rtmpose-m-coco-256x192/1a921cb472a6/` y su SHA-256, leído
con `sha256sum`, emparejó el manifestar. ONNX Runtime 1.29.0 corrió él de `onnxruntime-gpu[cuda,cudnn]`,
en el CPU proveedor para `cpu` y en un RTX 5070 Ti y un RTX 4070 para `cuda`. Encima `zidane.jpg`
cada aparato propuso tres personas en la fotografía y uno en el transpose, y en `bus.jpg`
cinco y dos. Todo cuatro poses del primer y todo siete del segundo estuvo aceptado, liberado y
verificó. El guión no exporta; las exportaciones están probadas en `test_coco_keypoints.py` y
`test_yolo_pose.py`. El CUDA las carreras no fueron comparadas contra un tono de respuesta, y un CPU la build
instalada sólo estuvo rechazado en `cuda` con `INFERENCE_DEVICE_UNAVAILABLE` en una carrera más temprana del mismo
 guión. El detector encontrado menos personas en un transpose, así que las dos orientaciones' las juntas no
fueron comparadas uno a un.

Qué esto no verifica. Calidad de detección: Grounding DINO corrió encima una fotografía y una
frase, RF-DETR encima cinco fotografías, D-FINOS encima tres, OWLv2 y BÚHO-ViT encima tres; RF-DETR-Seg es y UperNet  las máscaras estuvieron comprobadas contra el poste propio de
la biblioteca-procesando, no contra un tono de respuesta, y SigLIP 2  las etiquetas estuvieron comprobadas para consistencia, no para retirar. Siguiendo corrió encima uno panned fotografía sin tono de respuesta, así que no seguir métrico estuvo medido. También unverified: fp16 (excepto RF-DETR es y
RF-DETR-Seg nano es), `mps`, el punto de asistencia más grande de cada familia, un real hosted HTTP
endpoint, WebGPU más allá uno NVIDIA adaptador, y MobileSAM y
EfficientViT-SAM-L0 en el navegador. Una carrera más temprana encontrada una falta en una prueba. En
`browserSuggestion.spec.ts`, el almacenamiento-escenario de negativa esperado para un exacto "A punto", pero un modelo
mantuvo sólo para los espectáculos de sesión "A punto, no salvados". Ci skips que archivo, así que el fallo había ido
inadvertido. El spec está fijado (#1427).

## Qué una conexión no es

No es  un credential tienda. Una conexión de HTTP nombra la variable de entorno que aguanta su
credential y nunca el credential él - ver [Autenticando a un
endpoint](inference.md#authenticating-to-an-endpoint).

No es  un corredor de modelo. Esta capa sabe la configuración; corriendo un modelo es un adaptador
trabajo, y el kernel importaciones ninguna inferencia stack en absoluto. Una conexión puede ser configurada en una
máquina que podría no posiblemente corrido él - cuál es exactamente qué  quieres cuándo la cosa que carreras
 es a algún lugar más.

## Eliminando un destruye una configuración, no obrar

Las anotaciones graban el modelo que les produjo por copiar su identidad a la label cuándo
 está escrito. Nada anywhere controles un claves atrás a una fila de conexión. Así que eliminando un es un
normal eliminar sin cascade y ninguna puerta de confirmación: las anotaciones mantienen su modelo
provenance, y sólo esta configuración está sacada. Aquellos controles para cada fase de un composite
label: la identidad de cada fase está copiada al récord, así que sacando un detector es o un
segmenter  la conexión deja la cuenta de la label de él intacto.

Aquello es también por qué una conexión tiene no lifecycle para hablar de -  es una forma  alguien llenado en, y
el remedio para un incorrecto uno es para  editarlo o hacer otro.

## La página de Modelos

Las conexiones viven detrás de Modelos en el raíl, junto a Proyectos, en `/models`; la
alocución la página tuvo antes de que  estuvo nombrado para qué  lista, `/inference`, redirige allí.  Es
un destinodenivel superior  más que algo dentro de un proyecto porque una conexión pertenece al
 workspace: no lleva ningún proyecto id, y cada usos de proyecto igual unos. La entrada está
nombrada para el sustantivo los catálogos de página - los modelos un workspace puede correr - más que para uno
utiliza de ellos, porque la misma lista sirve el editor es sugiere herramienta, pre-marcaje, y cualquier cosa
pide luego.

Un workspace con ninguno dice así que (un cached el modelo está listado una vez conectado) y ofrece una cosa -
el toolbar  Nuevo (modelo Nuevo nombrado), el cual abre el diálogo.  Abre en los modelos esta
instalación puede correr, porque el modelo es la decisión . El navegador crea conexiones locales sólo - pesos estas
descargas de máquina y carreras - tan no hay ningún cambio a dónde  corre. Una conexión remota (el
`http` clase, un endpoint que respuestas VisionSet  contrato de inferencia) es todavía hecho a través del
API y el CLI, y uno aquello existe es todavía editado en este diálogo, en su endpoint forma. La clase
no es editable, así que ninguno ofertas de forma para  cambiarlo. Qué un campo significa allende su label es en un info carta
junto a la label más que en una línea bajo el campo, y donde el significado depende en el
valor - el modelo, el aparato, la precisión - la carta dice la corriente un.

- Local abre en un modelo ofrecido, un `cpu` aparato y `fp32` precisión. Los modelos son una
  lista  de elecciones, uno rema cada cual: el hub  marca, el modelo id, una reseña Pendiente tranquila o
  Unreviewed placa en una entrada el proyecto no ha admitido (su razón encima cerca), un Gated placa en una entrada
  cuyos pesos tienen que ser pedidos, y uno tacha en qué  es para. Qué los controles de lista
  pertenece a esta instalación más que a esta release: cada motor instalada declara
  los puntos de asistencia  ofrece por nombre, la forma pide el servidor para ellos, y una motor alguien
  `pip`-instalado está ofrecido aquí sin este repositorio que conoce  existe. Cada entrada lleva
  su [admission](architecture/backend/model-admission.md) veredicto en el cable (`admission`:
  `state` y `reason`). Unas estancias de entrada negadas en la lista, inutilizado, con su razón; la forma
  nunca abre en una entrada que no es admitido; y una conexión que ya existe nunca es
  tocado por un veredicto. La admisión es su razón propia , junto al runtime decisión, y nunca es
  leído tan si el modelo contesta una cuestión. El headings es
  las capacidades - clic — de Segmento para enmascarar, Detectar — describir en texto - porque una motor dice
  que cuáles cuestionan sus respuestas de modelo y nunca cómo aquella cuestión está nombrada encima pantalla. Cada entrada
  lleva su id, su línea, las tareas  contesta label tan tranquilas, el cometer la motor que ofertas
   clavó, y el id de aquella motor - un punto de asistencia que sirve dos tareas es una elección  bajo cada tarea está encabezando; y lo que el cache controles y conjunto-arriba  fetch (`weights_cache`, `bytes_needed`):
  En el compartido cache · 0 B para descargar como placa tranquila, parcial, unconfirmed, averiado o ausente como
  muted palabras, nada si el servidor no puede mirar, de uno listando. Eligiendo una entrada graba su
  motor en la conexión, sin control de su propio. La lista es una  para para el teclado y los tonos de flecha mueven
  la elección, botones tan radiofónicos hacen. Pasado seis modelos una búsqueda angosta él por modelo id, y con
  dos tareas o más una Tarea dropdown lo angosta a una tarea  headings; una entrada
  que declara ninguna tarea es debajo Todas las  tareas sólo. Los filtros nunca mueven la elección: una elección escondida, o una
  lista dejó vacía, está dicho con filtros Claros. Evasión empties la búsqueda antes de cerrar el
Diálogo; cada inicios inaugurales unfiltered. Modelo hecho de encargo... Es la última fila y revela el modelo libre
  id y campos de revisión: las guías de lista, no restringe, y cualquier modelo esta build tiene un
  adaptador para restos typeable. Un modelo hecho de encargo No graba ninguna motor - nadie ofreció él - y está
  servido por whichever la motor instalada declara el familiar su descargado config nombres. Bajo la
  lista, encima una línea, el Nombre junto al Aparato (CPU, CUDA, Manzana GPU) y la precisión
  selecciona; la precisión sigue el aparato, porque la precisión media aplica encima CUDA sólo - tan
  eligiendo Manzana GPU hojas `fp32` como la precisión única ofreció. Uno tacha por encima de los botones dice
  qué creando  comete a: aquello  descarga nada, qué fetching el par escogido costaría
  , y - para un gated entrada - que el acceso tiene que ser
  pedido primero, con un enlace a la página donde  es, leído mientras escogiendo. Si esta máquina  runtime no lo puede leer la medida no es asomada, y la forma dice por qué, en las
  palabras propias del servidor.  se queda utilizable: creando una conexión descarga nada.
- Remoto, cuándo un existiendo un está editado, pide el endpoint URL, el modelo id y revisión el endpoint carreras y,
  opcionalmente, el Credential variables - el nombre de una variable de entorno que aguanta el
  endpoint  credential, nunca el secreto él, el cual el campo  info la carta dice. El modelo id
  está escrito más que escogido: la lista es lo que  esta máquina puede cargar, y un endpoint corre
  cualquier cosa alguien más  carreras de servidor. Prueba endpoint en la carta de la fila pide
  el endpoint qué  contesta, y las label de la fila dicen qué volvió.

El nombre sigue el modelo. Una conexión nueva está nombrada después del modelo escogido id  último
segmento, caso más bajo - `facebook/sam2.1-hiera-base-plus` acaece `sam2.1-hiera-base-plus` - hasta que
alguien escribe un nombre de su propio, después de que cuál  se queda el suyo. Los nombres son únicos en el workspace
ignorando caso; un nombre otra conexión ya tiene está dicho bajo el campo y los controles Crean
atrás, y la negativa propia del servidor de un enfrentamiento todavía renders tan prosa.

Porque aquella lista es una petición  más que una constante, el campo de modelo tiene cuatro estados y dice
cuál  es en. Mientras la respuesta es en vuelo dice que está leyendo y asoma nada más
allí. Una negativa es
rendered tan prosa, en las palabras propias del servidor, con otro intento junto a él. Una instalación que
ofrece nada por nombre está invitado para instalar una motor más que asomado una lista vacía. Aquellos últimos
dos dejan el modelo libre id y campos de revisión encima pantalla, porque un modelo id escrito a mano necesita
ninguna lista en absoluto - un catalogar aquello no podría ser leído es ninguna razón para parar un ser de conexión
configuró.

La página es un lleno-bleed mesa, como la lista de Proyectos: una banda de encabezamiento con el nombre de la página, un toolbar banda con los filtros
y, en su fin, Nuevo con un plus (modelo Nuevo nombrado), y una verja que corre borde al borde con uno rema por
conexión - una conexión que sirve dos capacidades es una fila , no dos. Sus columnas, cada nombrados
con un icono y una palabra: Modelo, el nombre de la conexión; Pesos, `model @ revision` encima uno
tacha detrás del logotipo de donde los pesos provenidos, la revisión siendo la parte  la columna a escasa
da arriba - Hugging la marca propia de la cara para un hub punto de asistencia, una llave inglesa azul para el usuario  propio, el
Robomous jefa de robot para el registro, cada nombrado para un lector de pantalla por
su palabra sencilla (Hugging Cara, Personalizado, Robomous), el cual la fila de Origen de la capa y el
filtro de Origen dice en lleno; Qué él , uno label tranquila por ofrecer la conexión declara, en las palabras de una
persona - Detectar de palabras, Segmento de un clic - una tarea y el puntual  está pedido
con, totalidad leída del servidor  `offers`, nunca una tarea paired con otra oferta  puntual, y un
valor esta build no tiene ninguna palabra para imprimido como  llegó; encima uno tacha aquello se apaga fuera en su
borde cuándo allí es más de apto, todo de ellos en la celda  tooltip. Una conexión cuyas ofertas
el servidor no ha declarado todavía cae atrás a sus capacidades y qué  escribe
(Sugiere de clics, escribe cajas o polígonos); Carreras encima, en uno tacha -
`Local · cuda · fp16`, o `HTTP · models.example` con el endpoint  anfitrión; Estatal, como palabra -
Listo o No poner arriba - junto a un color, nunca como pintar sólo; y un galón que dice
la fila abre. Una celda con nada para decir espectáculos una pizca: una conexión cuyos pesos no han sido
descargados declara ninguna capacidad todavía, porque lo que unas respuestas de modelo está leída fuera de su propios config.
La barra de estado dice cuántas conexiones allí son - 2 de 4 modelos mientras un filtro les angosta
- cuántos de aquellos está a punto, y cuántos no son poner arriba.

Al final del toolbar, antes de un hairline y Nuevo, sentar las herramientas de la banda como iconos tranquilos
(`DESIGN.md`, herramientas de Banda). El filtro abre un searchable carta de las dimensiones el workspace
varía encima - Origen, Tarea, Puntual, Carreras (locales o HTTP), Estado (listo o no poner arriba) -
cada cual con el icono de su columna y, una vez escogido, su valor; escogiendo una listas sus valores en la misma
carta, en Todo hasta que alguien escoge, y unos regresos de elección a las dimensiones tan  combinan: una
fila está asomada sólo mientras  contesta cada valor escogido, y el icono cuenta cuántos está escogido. Unas ofertas de filtro sólo los valores en la página, nombrado en las palabras de
una persona donde esta build les conoce e imprimido crudo donde él  no; y una dimensión en qué
cada conexión acuerda no es ofrecido en absoluto, porque una elección que espectáculos las mismas
 filas es un control  en un estado inútil. Una conexión aquello no ha declarado ninguna
capacidad contesta Todo sólo. Mientras cualquier cosa está escogida los fines de carta  con Claro, el cual pone cada filtro atrás,
y la barra de estado dice cuántas filas la elección dejó de cuántos  hay; un resultado vacío dice
nada aquí empareja el filtro en el sitio de la verja - dónde Conectar unos estands de modelo - con filtros Claros debajo lo, e invita nada más,
porque cada elección encima la oferta es una  algunas respuestas de fila, así que qué dejados nada es la combinación .
Encima veinte conexiones el toolbar también crece una búsqueda, un icono que desdobla a un campo, el cual
empareja una subcadena de nombre.

Una fila está leída; su capa es donde un modelo está dirigido. La celda Estatal de la fila es la palabra del
 estado o, mientras una descarga o unas carreras de control, el corridos él - su nombre, sus cantidades y una barra - en
el ancho de la celda, así que una carrera que empieza o el final mueve nada más en la verja; un corrido que fallado
añade nota a escasa junto a la palabra (la descarga fallada), uno no pone arriba dice lo que el compartido cache
controles y conjunto-arriba  fetch, y la fila nunca crece una línea. Pulsando una
fila abre la capa de el modelo, sobre la página del derecho y tan ancho como  arrastras su borde
izquierdo. Una barra esbelta a lo largo de su copa lo cierra, paseos al modelo anterior o próximo (K / J) y
dice donde esto uno sienta entre las filas asomadas, y lleva cada acción la conexión declara como
un botón de icono nombrado por su tooltip, el cual también dice lo que la acción hace. Bajo la barra el modelo
lee como página: su nombre, sus pesos detrás del logotipo del origen, entonces sus haciendas un por fila -
estatal, pesos, revisión, origen, donde  corre, el endpoint, el credential  variable, cada
capacidad. Qué una prensa dice - una carrera, un fallo y su remedio, el endpoint  respuesta - es una línea en
una tira entre la barra y la página.

Una conexión local que no es poner arriba dice en sus Pesos reman qué fetching les costaría -
N GB para descargar a través de M archivos, menos cualquier cosa el compartido cache ya aguanta - la misma medida
leída los espectáculos de forma antes de un confirmar, pidió sólo mientras  hay algo a fetch, y pesos
de Descarga de las ofertas, el cual lanza el trabajo de fondo describió encima. Dónde el cache ya
aguanta la totalidad snapshot la fila dice tan y el botón es Puso arriba del compartido cache, el cual
transfiere nada; dónde un control de integridad daño encontrado  es Reparación  averió archivos, el cual envía
la descarga con `repair=true`; una conexión lista cuyo cache es ya no `available` lee
Necesidades setup y las ofertas Pusieron arriba otra vez. Ve [el compartido cache status](inference.md#is-it-usable-now-the-shared-cache-status). Los espectáculos de carrera en la capa y en la fila inmediatamente, y la capa dice que corre en
el servidor, así que cerrando la capa o dejando la página no lo para; los turnos estatales A punto
cuándo las llegadas de trabajo, sin un reload. Una conexión que es ya a punto ofrece dos controles
en cambio - Control para archivos desaparecidas, el cual es la misma petición  re-corrido, y archivos de Control son
undamaged, el cual lee cada byte - cada cual tooltip diciendo lo que su control prueba; la mesa encima
es qué les separa. Una máquina que no puede correr un modelo todavía asoma los controles, y la línea de medida o
las respuestas de prensa con el runtime  negativa - un control que desaparecido tomaría el remedio con
él. Mientras cualquier carrera es en marcha cada otro control sobre las archivos es withheld - quietos
focusable, su tooltip refrán por qué - y el corriendo un nombres qué está pasando, para la razón encima:  obran encima uno cache, y la carrera está leída de la
conexión, así que un tabulador que empezó nada lo asoma demasiado. Unas ofertas de conexión del HTTP Prueban
endpoint, y su respuesta está dicha en la tira - fresco cada vez, nunca almacenó.

Una descarga fallada deja la conexión en No poner arriba, porque los pesos llegan o ellos  no,
y la capa dice qué pasado en las palabras propias del trabajo con qué para hacer aproximadamente lo; el botón
acaece Retry descarga, la misma acción. Unas hojas de control de integridad falladas él en No poner
arriba para una razón diferente - la conexión estuvo estar abajo antes del trabajo dijo tan, y nada
estuvo sacado del compartido cache. Las archivos desaparecidas son fetched por la misma descarga; averió las archivos
necesitan un [repair](inference.md#repairing-damaged-files), el cual la página no ofrece todavía - la descarga
 asoma residuos con el veredicto de daño hasta que uno ha corrido de la terminal, un MCP herramienta o el
HTTP API. Edita y Eliminar sentar en el inicio de la barra, aparte de las acciones que puestos un
modelo arriba.

Editando no ofrece para cambiar la clase, porque la clase no es editable. Salvando un editar aquello
mueve una conexión local a otro modelo o la revisión lo regresa a No poner arriba en sitio, con
pesos de Descarga como el paso próximo - las archivos en el disco pertenecen al modelo  señalaba
en antes de que. Eliminando pide una vez y dice exactamente qué  destruye: las anotaciones mantienen su modelo
provenance; sólo esta configuración está sacada.

Logrado del editor, también. Armando el editor es sugiere la herramienta sin conexión utilizable asoma
una panel que nombra qué falta y la ofrenda Puso arriba de una conexión, el cual aterriza aquí. Nada
sobre aquellas fuerzas de flujo tú fuera del editor o pierde obra: la panel es una explicación  con una
puerta, y la puerta es opcional - un anfitrión que cables ningún destino coge la explicación  y ningún
control.

Ninguna conexión utilizable cubre un caso más de él lee: un workspace puede aguantar una conexión que
está configurado, descargado y corriendo, y todavía tener nada aquello puede contestar un clic, porque
el modelo  aguanta palabras de respuestas. La panel dice cuál del dos  es - nada pone arriba, nada
descargó, o nada del derecho amable - y cada cual nombra una cosa diferente para hacer.

## En una terminal

```bash
visionset inference providers
visionset inference size some/model --revision abc123
visionset inference create local-detector \
    --type local --model some/model --revision abc123 --device cuda --precision fp16
# --device takes cpu, mps, cuda or cuda:N; --precision takes fp16 or fp32, and fp16 needs a cuda device
# providers lists the installed drivers and the models each offers by name; it opens no workspace
# --provider names the installed driver that serves it; omitted, the model's declared type decides
# --credential-env names the environment variable holding an http endpoint's credential; "" clears it
visionset inference list
visionset inference show local-detector --json
visionset inference update local-detector --revision def456
visionset inference download local-detector
visionset inference test-endpoint remote-detector
visionset inference delete local-detector --yes
```

`size` Es el manda aquí aquello abre no workspace:  pide sobre un modelo publicado más que
 sobre una fila configurada, así que  toma no `--workspace`.

`create` Imprime el nuevo id en stdout sólo. `list` Ventajas con el id, tan `awk '{print $1}'` es
estable incluso para un nombre que aguanta interno whitespace. Cada orden toma `--json`, y el
documento  imprime es la misma forma el REST API respuestas con.

Una conexión está dirigida por nombre o id wherever uno está tomado - los nombres son únicos en un
workspace, comparados sin considerar a caso, tan `local` y `Local` no puede nombrar dos de ellos.

## Errores

| Estado | de código | Significa |
| --- | --- | --- |
| `INFERENCE_CONNECTION_NOT_FOUND` | 404 | Ninguna conexión con aquel id o nombre en este workspace |
| `INFERENCE_CONNECTION_NAME_TAKEN` | 409 | Otra conexión ya aguanta que nombre |
| `INFERENCE_CONNECTION_NOT_DOWNLOADABLE` | 409 | Ya puesto arriba, una clase sin pesos de su propios, o una motor grabada que declara ninguno -  contesta de a algún lugar esta máquina no mantiene ninguna archivo para |
| `INFERENCE_CONNECTION_NOT_CHECKABLE` | 409 | Una clase sin pesos de su propios, o pesos que no es aquí todavía - corrido `download` |
| `INFERENCE_CONNECTION_NOT_TESTABLE` | 409 | Una conexión local tiene no endpoint para pedir |
| `WEIGHTS_DAMAGED` | 409 | Cached las archivos no emparejan lo que el hub publicó. Nada estuvo sacado; el veredicto está grabado y la conexión estuvo abajo. El remedio es una descarga  con reparación |
| `WEIGHTS_INCOMPLETE` | 409 | Un control de integridad encontrado archiva perder y ninguno averió; la conexión está estar abajo y una descarga sencilla fetches les. También un conjunto-arriba sin el hub sobre un snapshot el cache controles parte única de, o ninguno de; nada cambió |
| `WEIGHTS_UNVERIFIABLE` | 409 | Ningún digiere estuvo grabado y el hub no podría ser leído; nada cambió. También un conjunto-arriba sin el hub sobre cached archiva nada en estas listas de máquina |
| `INFERENCE_CONNECTION_NOT_SET_UP` | 409 | Pedidos para pronosticar antes de que  estuvo puesto arriba - un local uno antes de `download`, un `http` uno antes de `test-endpoint` - o un local uno cuyo cached las archivos faltan o ilegibles, el cual nombra `download_weights` |
| `INFERENCE_CONNECTION_INVALID` | 422 | Los parámetros no describen una conexión utilizable de aquel que incluye amable un endpoint anfitrión o credential variable el [anfitrión policy](inference.md#which-hosts-an-endpoint-may-be) residuos, o un malformed variable de póliza del operador |
| `INVALID_NAME` | 422 | El nombre es espacio  una vez desnudó |
| `UNSUPPORTED_PROMPT` | 422 | El modelo no contesta aquella manera de pedir |
| `PROMPT_POINT_OUT_OF_BOUNDS` | 422 | Un sugerir caídas de punto fuera de la ventaja, o una propagación keyframe la caja no tiene ninguna área en su marco; el mensaje nombra la coordenada y la medida |
| `LOCAL_INFERENCE_UNAVAILABLE` | 500 | Una programa soportada cuya inferencia runtime no es instalado; el mensaje lleva el reinstall orden |
| `UNSUPPORTED_PLATFORM` · `UNSUPPORTED_RUNTIME_VERSION` · `BROKEN_RUNTIME_DEPENDENCY` · `INFERENCE_SECURITY_RESTRICTED` · `INFERENCE_DEVICE_UNAVAILABLE` | 500 | El runtime la evaluación rechazada antes de cualquier descarga, carga o trabajo; ve [Corriendo un modelo here](inference.md#checked-before-anything-costs). Cada cual lleva estructuró detalles |
| `INFERENCE_CONNECTION_NOT_RUNNABLE` | 500 | Nada instalado aquí corre que conexión - una familia de modelo ninguna motor instalada sirve; un proveedor grabado que no es instalado aquí; o uno aquello no sirve el familiar el descargado config declara. El mensaje nombra qué está servido o instalado en cambio |
| `INFERENCE_OUT_OF_MEMORY` | 500 | El aparato corrió fuera de la memoria que carga o corriendo el modelo; el mensaje nombra el aparato y qué para hacer aproximadamente él |
| `INFERENCE_ENDPOINT_UNAVAILABLE` | 502 | El endpoint nombrado por un `http` la conexión no podría ser lograda, no contestó en tiempo, o contestado fuera del contrato - o la variable de entorno los nombres de conexión para su credential no es poner donde VisionSet carreras, o el [anfitriones policy](inference.md#which-hosts-an-endpoint-may-be) residuos el endpoint o la variable, cada rechazado antes de que cualquier cosa está enviada; el mensaje lo nombra y qué pasado |

El 5xx las filas son afecciones  de la máquina o del otro fin más que de la petición.
El runtime negativas y `INFERENCE_CONNECTION_NOT_RUNNABLE` nunca tener éxito hasta que
alguien cambia la máquina, la conexión o el instalar; `INFERENCE_OUT_OF_MEMORY` puede tener éxito en un retry, pero sólo después de que tú
gratis el aparato o escoger un modelo más pequeño; `INFERENCE_ENDPOINT_UNAVAILABLE` es un 502 porque este
programa y la petición eran bien y el río arriba no contestó. Cada uno de ellos expone su mensaje
propio, porque el mensaje es el remedio .
