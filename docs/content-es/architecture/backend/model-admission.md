# Admisión de modelo

Si un punto de asistencia puede ser ofrecido en una lista comisariada está decidida por revisión exacta, de
evidencia eje grabado por axial, por uno *kernel función. Qué un punto de asistencia es - sus limas, su
digiere, las cuestiones  estuvo verificado para contestar - es uno inmutable manifiesta. Ambos son *kernel
valores: [*`kernel/domain/admission.py`](../../../../src/visionset/kernel/domain/admission.py) y
[*`kernel/domain/artifact.py`](../../../../src/visionset/kernel/domain/artifact.py).

La admisión contesta uno de las cuatro cuestiones
[un modelo está ofrecido como *tuples, nunca tan *sets](../decisions/a-model-is-offered-as-tuples-never-as-sets.md)
mantiene aparte. Nunca es derivado de compatibilidad, del *runtime o de los pesos siendo
presente , y ninguno de aquellos está derivado de él.

## La póliza

Un punto de asistencia está **admitido** sólo cuándo cada axial abajo es *permitted. Uno restringió axial
**lo** niega. Cualquier axial aquello es desconocido, o aquello tiene nada grabó, lo deja **pendiente**:
la incertidumbre nunca es aprobación. Un punto de asistencia nadie evidencia grabada para - un escrito-en modelo *id,
una conexión de existir, una entrada una #motor instalada de en otro lugar declara sin evidencia -
es ***unreviewed**.

| Axial | Qué está leído |
| --- | --- |
| *`implementation_license` | El código que carreras el punto de asistencia |
| *`weights_license` | los pesos propios del punto de asistencia, leídos en la revisión del punto de asistencia |
| *`base_model` | Plazos un modelo de base o unos pases de profesor de la destilación abajo |
| *`training_data` | El dato los pesos estuvieron entrenados encima: sus plazos y apellido |
| *`runtime_dependencies` | Las bibliotecas las carreras de punto de asistencia encima, en las versiones clavaron |
| *`redistribution` | Si el artefacto puede ser redistribuido en la forma  está servido |
| *`provenance` | Quién publicó el artefacto, y que la revisión clavada es la suya  |
| *`integrity` | Cómo los bytes del artefacto están comprobados |

Cada pieza de evidencia declara su fuente, la revisión de aquella fuente que estuvo leído, la cita
 estuvo leído, un veredicto (*`permitted`, *`restricted` o *`unknown`) y, donde la fuente declara
uno, la licencia. Cada eje es un campo requerido  y ninguno está llenado en de otro, así que **la licencia de código de un
repositorio nunca es leído como sus pesos' licencia**: un *permissive implementación
junto a un eje de pesos con nada encima  es pendiente.

El veredicto grabado no es confiado en sobre la licencia  estuvo grabado para. En las tres hachas
de licencia, y en cualquier eje donde una licencia está grabada, la licencia está clasificada también y la
respuesta más estricta gana:

- ***Permitted**: Apache-2.0, *MIT, *MIT-*CMU, *BSD-1-Cláusula, *BSD-2-Cláusula, *BSD-3-Cláusula, 0*BSD, *ISC,
  *BSL-1.0, *Zlib, *CC0-1.0, y apache-2.0 CON LLVM-excepción. Antes de emparejar, los paréntesis están caídos, carreras de *whitespace
  acaecer uno espacial y el resultado es caso -plegó; nada más está normalizado, tan *`Apache 2.0`
  o una ortografíadeancho lleno se queda desconocida.
- **Restringió**: fuerte y débil *copyleft (*GPL, *AGPL, *LGPL, *EUPL, *OSL), empresarial-fuente y
  *SSPL, no-comercial, acción-parecido y no-los derivados Creativos *Commons licencias, y
  uso-licencias de modelo restringido (*OpenRAIL, Llama, Gemma). Una licencia hecha de encargo que restringe uso,
  como el SAM Licencia, está grabado tan restringido por la persona quién lo leyó.
- **Desconocido**: todo más, incluyendo el *Hub  *`other`, un nombre que no es un *SPDX
  identificador (*`Apache 2.0`), y una licencia desaparecida.
- **Una excepción de categoría**, en el *`runtime_dependencies` eje sólo: un elemento marcado
  *`exception: "nvidia-cuda"` cuya licencia es *`LicenseRef-NVIDIA-Proprietary` es *permitted, y
  la marca está rechazada a no ser que el elemento estuvo leído de un *`nvidia-*` o *`cuda-*` envase en *PyPI.
   Admite *NVIDIA  *CUDA ruedas como biblioteca un usuario instala, y nada más: la misma marca en cualquier
  otro eje, o junto a cualquier otra licencia, permite nada.

Un *SPDX la expresión es *permitted sólo cuándo cada plazo es, *whichever el operador les une.
Pesos-evidencia de licencia leída en una revisión otro que el punto de asistencia es es *stale y cuentas como
desconocidos, y la evidencia dató en el futuro está rechazado. *Dataset Los plazos no son asumidos para adosar a pesos, y no es asumió no a: la
formación-eje de datos graba qué era de hecho leído, y la regla próxima dice cómo  está pesado.

```mermaid
flowchart TD
    E["Evidence per axis<br/>source, revision, date, verdict, licence"] --> C{"Licence axis, or a<br/>licence recorded?"}
    C -->|yes| L["Classify the licence;<br/>the stricter answer wins"]
    C -->|no| V["Recorded verdict"]
    L --> A["Axis verdict:<br/>strictest item, unknown if none"]
    V --> A
    A --> R{"Any axis restricted?"}
    R -->|yes| D["denied"]
    R -->|no| U{"Any axis unknown?"}
    U -->|yes| P["pending"]
    U -->|no| AD["admitted"]
    AD --> CU["May appear in a curated offering,<br/>and may be the form's default"]
    P --> RUN["Still runs as a connection<br/>somebody configures"]
    D --> RUN
```

### La licencia de pesos del editor resuelve plazos de dato silencioso

La admisión está juzgada en la licencia de los pesos como su editor les libera en el
repositorio oficial - el editor  propio *Hub organización o cuenta, o su propios *GitHub
las emisiones del repositorio. Un *permissive licencia allí (apache-2.0, *MIT, el *BSD familia, *CC0-1.0 y
el resto de la lista encima) que los estados de editor para los pesos resuelve los plazos de
tercer-fiesta *pre-entrenando y entrenando dato **que dice nada aproximadamente entrenó modelos**: *ImageNet,
*Objects365, *Flickr30k, *SA-1*B y el gustar, cuyos plazos rigen utilizar las imágenes y anotaciones.
Aquellos elementos están grabados como *`permitted`, y su nota abre con *`data-lineage caveat, not a
block`, nombrando el *dataset y sus plazos; cada cual uno está listado debajo
[*maintainer-visible *caveats](#maintainer-visible-caveats). Nunca son silenciosamente cayó.

La regla no logra más allá que aquello:

- Los datos denomina aquello **habla**  de entrenó modelos - una licencia que restringe el uso de un modelo o
  adosa a sus salidas - está grabado como *`restricted` o *`unknown`, y bloquear tan antes;
- una licencia que rige los pesos ellos, como el SAM Licencia  SAM 3 es, es la licencia
  de pesos, no apellido de dato;
- el *permissive la licencia tiene que ser la editora  es, para estos pesos, en la revisión clavada; la licencia de código de un
  repositorio sólo, o una tercera fiesta  *re-cargar, no es uno.

### Una licencia de un artefacto narrado no es la licencia de este artefacto

Cada récords axiales los plazos que rige el artefacto exacto. Una licencia que rige un artefacto
diferente - la misma arquitectura es por separado distribuyó pesos, decir - está citado en la nota
donde  explica un apellido, y nunca es transferido a cada modelo que acciones la
arquitectura o el apellido. Moviéndolo la otra manera es la misma regla : un *permissive licencia de
un artefacto narrado no es leer tan esto uno es.

SAM 2.1 es el caso que necesitó leer. Su imagen *encoder estuvo inicializado de MAE *pre-entrenó
*Hiera (el SAM 2 papel, *arXiv 2408.00714*v2, apéndice). *Hiera  el repositorio autoriza su código debajo
apache-2.0 y el modelo-puntos de asistencia de zoológico  distribuye debajo CC POR-*NC 4.0 (*`LICENSE.models`), y
dice tan de "los pesos de modelo" de aquel repositorio y nada más ancho. *Meta, el *licensor de ambos,
estados en el SAM 2 repositorio que "el SAM 2 puntos de asistencia de modelo ... Está autorizado debajo apache
2.0", y el *Hub repositorios del cuatro SAM 2.1 puntos de asistencia declaran *`apache-2.0` en su clavados
comete. Nada en cualquier fuente adosa plazos más lejanos al SAM 2.1 puntos de asistencia, el cual
*VisionSet *fetches, y *VisionSet nunca *fetches un *Hiera modelo-punto de asistencia de zoológico. Así que los cuatro están
admitidos en aquella evidencia, con el *Hiera la licencia citada en el *`base_model` nota más que
grabado como los puntos de asistencia' licencia. La MAE *pre-entrenando de aquel *Hiera *encoder era, por inferencia
fuerte, en *ImageNet-1*K: los nombres de papel MAE *Hiera, y la MAE puntos de asistencia *Hiera las emisiones son
*ImageNet-1*K unos. Aquello es tercer-apellido de dato de la fiesta como *Grounding DINO es, resolvió la misma manera, y
listado entre el *caveats.

### *Runtime Dependencias: qué ejecuta el punto de asistencia

Admisión de modelo no es *VisionSet  software-la dependencia que autoriza. El *`runtime_dependencies` el eje
cubre las bibliotecas un punto de asistencia está ejecutado con, en las versiones *`uv.lock` alfileres: *`transformers`,
*`torch`, *`safetensors` y *`huggingface-hub` (y *`tokenizers` para *Grounding DINO, *`torchvision`
para *RF-*DETR, D-FINO, *UperNet y *TIPSv2 *DPT), Almohada
(*MIT-*CMU) y *numpy (una expresión que incluye *CC0-1.0) para *pre- y queprocesaposte, y el
*CUDA ruedas *`torch` instala encima Linux. *RTMPose Carreras en *ONNX *Runtime en cambio: *`onnxruntime` y
*`onnxruntime-gpu` 1.29.0, ambos *MIT en *PyPI, Almohada de plus, *numpy y el *CUDA bibliotecas el *GPU cargas
de complexión. Aquellas ruedas (el *`cuda-toolkit` *meta-envase y el
*`nvidia-*` envases, *cuBLAS, *cuDNN, *NCCL, *NVSHMEM, *cuSPARSELt y el resto) declara
*`LicenseRef-NVIDIA-Proprietary` en su rueda *metadata y es *permitted bajo la excepción
de categoría aprobada. Las portadas axiales del modelo de navegador *`onnxruntime-web`. Dónde *PyPI estados una licencia
como prosa o un *classifier, el grabado *SPDX *id es una normalización de él y la nota dice tan.

**Redistribuyendo *CUDA no es cubierto por la excepción**, y *VisionSet  no  él hoy:

- La rueda *VisionSet publica contiene no *CUDA biblioteca; el instalador de un usuario *fetches les de *PyPI;
- cada imagen bajo *`docker/` es una imagen de desarrollo unas complexiones de persona en su máquina propia, y
  #CI complexiones el *api imagen con *`load: true` y pulsa nada. *`api-gpu.Dockerfile` Inicios de
  *`pytorch/pytorch:2.16.0-cuda13.2-cudnn9-runtime`, el cual las atracciones de constructor bajo *NVIDIA  plazos,
  y desnuda la cerradura  propio *`nvidia-*`, *`cuda-*` y *`triton` ruedas así que la copia de la imagen de base es
  el único un; *`install-runtime.sh cpu` instala *CPU linterna y deja aquellas ruedas fuera.

Una imagen o archivo *VisionSet él publicado con *CUDA el interior sería redistribución , y tendría que
cumplir *NVIDIA  afecciones, leídos encima 2026-12-03 en las ruedas' limas de licencia propia y *NVIDIA es
publicó textos: el *CUDA *Toolkit EULA y el *cuDNN la licencia deja distribuir sólo las limas
 listan tan *distributable (Anexo Un; *cuDNN  *runtime bibliotecas), sólo dentro de una aplicación con
funcionalidad adicional material, accedió sólo por aquella aplicación, bajo plazos al menos tan
protectores como *NVIDIA es y nunca bajo una licenciadefuente abierta; una imagen derivada de *NVIDIA  caídas
de envases propios bajo el *NVIDIA Licencia de Envase de Aprendizaje Profunda, el cual trata *hosting un envase
para terceras fiestas como distribución. *NCCL  *bundled texto de licencia es *BSD-modade3 Cláusulas a pesar de que su
*metadata dice *`LicenseRef-NVIDIA-Proprietary`.

El resto de *VisionSet  la clausura instalada es su conjunto de dependencia propio , no un eje de cualquier modelo, y
un *maintainer  asunto. Leído encima 2026-12-03 en el instalado *metadata,  es *permissive por todas partes
excepto tres licencias la póliza no nombra: *`tqdm` (*`MPL-2.0 AND MIT`, una lima-nivelar
*copyleft), *`typing-extensions` (*`PSF-2.0`) y *`regex` (*`Apache-2.0 AND CNRI-Python`).

### Redistribución: qué los récords axiales hoy

Para cada servidor-lado entrada comisariada pero uno, el *`redistribution` el eje graba
el mismo elemento, *`FETCHED_BY_THE_USER` en *`inference/evidence.py`.  Dice que *VisionSet fardos y
redistribuye ningún peso, y que un usuario *fetches les del editor en el clavado comete.
 Está grabado como *permitted, sin licencia.  Describe qué *VisionSet distribuye, y no es una
lectura de si los plazos del editor dejan cualquiera redistribuye los pesos; nada graba que
por punto de asistencia. La excepción es *`robomous/rtmpose-m-coco-256x192`. Este proyecto sirve que *ONNX
conversión de su anfitrión de modelo propio, así que su apache de récords axial-2.0 sección 4 como leído en el *mmpose
comete. Aquel apache-2.0 es el repositorio está declarado licencia , tomado para cubrir los puntos de asistencia
*OpenMMLab publica de él; ningún texto de licencia concreto al punto de asistencia estuvo encontrado. El modelo
de navegador *`robomous/efficient-sam-ti` está servido del mismo anfitrión. Su evidencia declina la misma
inferencia, y no lee el apache de su repositorio de fuente-2.0 como los pesos' licencia, así que su
eje es desconocido, porque restos de redistribución en unos pesos autorizan la fuente no declara, y
 es pendiente. Ningún artefacto de emisión lleva pesos: el no-*bundled-pruebas de pesos rechazan un sufijo de peso en
el repositorio, en una rueda y en un *npm envase. Embarcando interior de pesos uno necesitaría la redistribución de cada
punto de asistencia denomina leída primero, y estos récords no les aguantan.

## Comisariando, ofreciendo y corriendo es tres cosas

Comisarió las entradas son todavía declaradas por la #motor que les corre, como *`CuratedModel` en su
*`curated` miembro;  hay ningún segundo registro. Cada entrada ahora lleva su *`evidence`, y su
*`admission` está derivado de él en la revisión propia de la entrada.

- **Corriendo nunca es *gated por admisión.** Una conexión alguien configuró mantiene obrar
  cualquier el veredicto en su punto de asistencia, y un escrito-en modelo *id es *unreviewed, no rechazado.
  La admisión decide lo que *VisionSet *ofertas*, no qué una persona puede correr.
- **Una entrada nueva está admitida o no comisariado.** El entrada que embarcado antes de esta póliza
  y no es admitido, SAM 3, está nombrado con su veredicto en una lista de excepción en
  *`tests/inference/test_curated_admission.py`; cada otra entrada comisariada tiene que ser admitida, y
  nada está añadido a aquella lista.
- **Una entrada admitida tiene un artefacto manifiesta.** Su *`integrity` el eje es *permitted exactamente cuándo
  un [*backend *manifest](#backend-checkpoint-manifests) alfileres sus limas, y una prueba aguanta cada
  entrada comisariada a aquello, así que un punto de asistencia cuyos bytes no pueden ser clavados nunca es admitió.
- **El *default tiene que ser admitido y *ungated.** El modelo la forma de conexión abre encima está
  comprobado por una prueba contra estos veredictos.
- **Un *gated el modelo puede ser comisariado y nunca puede ser el *default**, como
  [el comisariando *rules](inference.md#four-rules-for-curating-one) estado. Siendo *gated dice qué
  los pesos son *fetched, no si sus plazos son *permissive: el *gated SAM 3 entrada está listada,
  y su admisión está grabada como negó.
- **Una entrada que no es admitido está listado y *flagged.** Cada cual la entrada comisariada en el cable
  lleva *`admission` (*`state` y *`reason`); las placas de diálogo de modelo Nuevas un pendientes o
  *unreviewed entrada, inutiliza un negado uno con su razón, y nunca abre encima uno aquello no es
  admitido. Una conexión ya hecha de una entrada negada es *untouched.

### Los veredictos grabaron hoy

Leído encima 2026-12-03; el *RF-*DETR y *RF-*DETR-*Seg entradas encima 2026-12-04; el *SigLIP 2, *OWLv2 y
BÚHO-*ViT entradas encima 2026-12-05; el D-FINO y *UperNet entradas encima 2026-12-06; el *RTMPose entrada encima
2026-12-07; el *TIPSv2 *DPT entrada encima 2026-12-10. La evidencia él es en
[*`inference/evidence.py`](../../../../src/visionset/inference/evidence.py) para el servidor-#motor
de lado y en el navegador manifiesta para *EfficientSAM-*Ti; una prueba aguanta esta mesa a él. Las
fuentes detrás de cada veredicto son en la mesa próxima.

| Carreras | de | Revisión del punto de asistencia en | Admisión | Qué decide él |
| --- | --- | --- | --- | --- |
| *`facebook/sam2.1-hiera-tiny` | *`de431c4043854a71d8101e17995dfe596bf101a5` | servidor | apache | admitido-2.0 puntos de asistencia, declarados por *Meta, el *licensor del modelo de base también; el dato propio del editor; cada lima clavada por un manifestar |
| *`facebook/sam2.1-hiera-small` | *`ee5bba1d82bb8749febdf90f45e84b687142ba03` | el servidor | admitió | tan por encima de |
| *`facebook/sam2.1-hiera-base-plus` | *`b7320756a13354e7530a63935656d35b2f91a290` | el servidor | admitió | tan encima; la forma  *default |
| *`facebook/sam2.1-hiera-large` | *`665f8e2ad61cf5f53d65644ff27c8ee525124610` | el servidor | admitió | tan por encima de |
| *`Zigeng/SlimSAM-uniform-77` | *`79c09c1ce6b4ae51f00634ed171d9b8e888f6911` | servidor | apache | admitido-2.0 declarado por el editor, el primer autor del papel, en la inicial del repositorio comete; modelo de base SAM-*B apache-2.0; *SA-1*B apellido un *caveat; cada lima clavada por un manifestar |
| *`facebook/sam3` | *`3c879f39826c281e95690f02c7821c4de09afae7` | el servidor | negó | pesos bajo el SAM Licencia, el cual prohíbe *ITAR, ejército, nuclear y usos de espionaje; la integridad también desconocida, como el *Hub *withholds el *gated limas' digiere |
| *`IDEA-Research/grounding-dino-tiny` | *`a2bb814dd30d776dcf7e30523b00659f4f141c71` | servidor | apache | admitido-2.0 en IDEA-Búsqueda  propio *Hub organización, convertido de una ventaja de emisión de su apache-2.0 *GitHub repositorio; *Swin/*ImageNet, *Objects365, *Flickr30k y *Cap4M apellido un *caveat; cada lima clavada por un manifestar |
| *`IDEA-Research/grounding-dino-base` | *`12bdfa3120f3e7ec7b434d90674b3396eccf88eb` | el servidor | admitió | tan minúsculo; COCO, *OpenImages, *ODinW-35 y *RefCOCO añadido al *caveat |
| *`Roboflow/rf-detr-nano` | *`9f201577d9415f0378084748d27e68586e6b3600` | servidor | apache | admitido-2.0 en *Roboflow  propio *Hub organización, y el *README de su apache-2.0 repositorio nombra *Nano, Pequeño, Medio y Grande como el apache-2.0 medidas de detección; *DINOv2 *backbone apache-2.0; *Objects365 y COCO apellido un *caveat; cada lima clavada por un manifestar |
| *`Roboflow/rf-detr-small` | *`3bdc465063270f99769da5a1b4c00c68bd2d439d` | el servidor | admitió | tan *nano |
| *`Roboflow/rf-detr-medium` | *`1b5b672408f86dd38e05dd3cf3f2e0834e545a59` | el servidor | admitió | tan *nano |
| *`Roboflow/rf-detr-large` | *`f62f7dd5252b61097cbace33886045816dadbde9` | el servidor | admitió | tan *nano |
| *`Roboflow/rf-detr-seg-nano` | *`472badbc863609789ce1f69311244c670bdfd2b9` | Servidor | apache | admitido-2.0 en *Roboflow  propio *Hub organización, y el *README de su apache-2.0 repositorio nombra cada *RF-*DETR-*Seg medida, *Nano a través de 2*XLarge, apache-2.0; *DINOv2 *backbone apache-2.0; *Objects365 (*pseudo-etiquetado con SAM 2 máscaras) y COCO apellido un *caveat; cada lima clavada por un manifestar |
| *`Roboflow/rf-detr-seg-small` | *`f4dbd7b1421861b638a68ceb50dbde7d64395307` | el servidor | admitió | tan *seg *nano |
| *`Roboflow/rf-detr-seg-medium` | *`f9bac6edd3c55fb39f765c3425464dccfde0d503` | el servidor | admitió | tan *seg *nano |
| *`Roboflow/rf-detr-seg-large` | *`ae012d516cf1fedb21df93fb384debe15df68f29` | el servidor | admitió | tan *seg *nano |
| *`Roboflow/rf-detr-seg-xlarge` | *`f8279a8b62d262ccea3d901485a71a84235c38ae` | el servidor | admitió | tan *seg *nano |
| *`Roboflow/rf-detr-seg-xxlarge` | *`4a183fe0213deba48a862e16d9e8a69b176cf3df` | el servidor | admitió | tan *seg *nano |
| *`google/siglip2-base-patch16-224` | *`75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2` | servidor | apache | admitido-2.0 en Google  propio *Hub organización, enlazado del *SigLIP 2 *README del apache de Google-2.0 visión_grande repositorio; ningún tercer-modelo de base de la fiesta; *WebLI apellido un *caveat; cada lima clavada por un manifestar |
| *`google/owlv2-base-patch16-ensemble` | *`cfd3195ba4ea9592eec887ded089f4c08eff231d` | servidor | apache | admitido-2.0 en Google  propio *Hub organización, y el BÚHO-*ViT *README del apache de Google-2.0 repositorio escénico autoriza su apache de puntos de asistencia 2.0; CLIP *ViT-*B/16 base (*MIT) un *caveat; *WebLI *pseudo-anotaciones, *LVIS base y COCO-apellido de imagen un *caveat; cada lima clavada por un manifestar |
| *`google/owlvit-base-patch32` | *`cbc355fb364588351c5d51c7f74465e8e7ec6f72` | el servidor | admitió | tan *OWLv2 base; CLIP *ViT-*B/32 base; *Objects365 y apellido de Genoma Visual un *caveat |
| *`ustc-community/dfine-small-coco` | *`f79e65b5fbb33ceb9d3ebba042955d7410c608f8` | servidor | apache | admitido-2.0 en la carta de modelo en el *ustc-organización comunitaria; el río arriba *maintainers emisión la COCO-único *`*_coco.pth` puntos de asistencia debajo apache-2.0 y no aclara el *Objects365-derivó unos; PP-*HGNetV2 *backbone apache-2.0; COCO y *ImageNet apellido un *caveat; cada lima clavada por un manifestar |
| *`ustc-community/dfine-medium-coco` | *`4ab9f5e466432f4fcf9a9a023da6aa5ecc9c9829` | el servidor | admitió | tan pequeño |
| *`ustc-community/dfine-large-coco` | *`aa8f8211545e4cff5adf52ea512f9ac74a9824ec` | El servidor | admitió | tan pequeño |
| *`ustc-community/dfine-xlarge-coco` | *`ea4f6be7350bbe3c199ec6febc74168346cb5a68` | el servidor | admitió | tan pequeño |
| *`openmmlab/upernet-convnext-tiny` | *`876ffc56b819a829448f7e81e9f8606deef6fb65` | el servidor | admitió | *MIT en el *`openmmlab` *Hub organización, convertido del apache-2.0 *mmsegmentation zoológico de modelo; *ConvNeXt *backbone *MIT; *ADE20K y *ImageNet-1*k apellido un *caveat; cada lima clavada por un manifestar |
| *`openmmlab/upernet-convnext-base` | *`13a9c410ff779f25236a8d24802d2742e4694e9c` | el servidor | admitió | tan minúsculo |
| *`google/tipsv2-b14-dpt` | *`da81b552538c453432e7a1efea39737c89580424` | servidor | apache | admitido-2.0 en Google  propio *Hub organización, listado en el *TIPSv2 colección el apache-2.0 *google-*deepmind/puntas *README enlaces; la jefa de profundidad declarada en metros por su *config (cubos de 0.001 a 10 *m) y entrenados en *NYU Profundidad *V2; *WebLI con *PaliGemma y *Gemini *captions, *NYU Profundidad *V2 y *ADE20K apellido un *caveat; cada lima clavada por un manifestar; el punto de asistencia único admitido para *`depth` |
| *`robomous/rtmpose-m-coco-256x192` | *`1a921cb472a6` | el servidor | admitió | este proyecto  *ONNX conversión de un *`open-mmlab/mmpose@759b39c1` punto de asistencia; apache-2.0 para el punto de asistencia, declarado por *OpenMMLab en el apache-2.0 *mmpose repositorio en aquel cometer; la jefa entrenó encima COCO sólo; *CSPNeXt-*m *backbone *pre-entrenado en *AI *Challenger y COCO, un *caveat; el *ONNX la lima es este proyecto   conversión, clavado por un manifestar con el río arriba punto de asistencia  *SHA-256 |
| *`google/owlvit-large-patch14` | *`faf39bb4c1f3ff75544daacd5fd327e9101ecff7` | servidor | apache comisariado | no-2.0 en su carta, pero la revisión publica sólo *`pytorch_model.bin` (1,735,754,597 bytes) y no *`model.safetensors`; *safetensors-único cargando lo rechaza antes de que cualquier cosa es *fetched, y ninguna conversión por la editora existe para clavar |
| *`robomous/efficient-sam-ti` | *`b19782d049c0-843761ca46f4` | el navegador | pendiente | ninguna licencia de pesos en la fuente convertida comete; *ImageNet-1*K y *SA-1*B dato de formación, búsqueda-plazos únicos; restos de redistribución en la licencia de pesos |
| *`yunyangx/EfficientSAM` *`efficient_sam_vitt.pt` | *`1cf49585c39567bfc49e991ab8eb31f491ad4877` | El servidor | no comisarió | pesos *permitted por la regla encima (el primer autor  propio *Hub repositorio, *`apache-2.0` desde su inicial cometer); rechazado encima utiliza en cambio: un escabechado *`.pt` sólo, el cual *safetensors-único cargando residuos, ningún mejores que *`sam2.1-hiera-tiny` en cualquier aparato, y puntos negativos *unsupported ([*measured](#lightweight-promptable-alternatives-evaluated)) |
| *`yunyangx/EfficientSAM` *`efficient_sam_vits.pt` | *`1cf49585c39567bfc49e991ab8eb31f491ad4877` | el servidor | no comisariado | como *Ti; 2.7*x la medida de *SlimSAM y 2 a 3*x más lento que SAM 2.1 minúsculo |
| *`ChaoningZhang/MobileSAM` *`weights/mobile_sam.pt` | *`f706ad9c4eb7f219c00d9050e46328518ffb65d2` | el servidor | no comisariado, los pesos autorizan desconocidos | los estados de repositorio sólo su licencia de código (apache-2.0); el *Hub etiqueta de espejos los mismos bytes *`mit` y *`apache-2.0` y ninguno es la revisión  leyó; un escabechado *`.pt` cargado por el *`mobile_sam` envase y *timm, sin *`transformers` clase. El candidato más rápido midió, así que esto es el  un declaró licencia de pesos y un *safetensors la emisión cambiaría |

### Las fuentes

Cada cual estuvo leído encima 2026-12-03, en la revisión nombró; el *RF-*DETR y *RF-*DETR-*Seg filas encima 2026-12-04; el *SigLIP 2, *OWLv2 y BÚHO-*ViT filas encima 2026-12-05; el D-FINO y *UperNet filas encima 2026-12-06; el *RTMPose filas encima 2026-12-07; el *TIPSv2 *DPT filas encima 2026-12-10.

| Punto de asistencia | Fuente | Axial | Qué  dice |
| --- | --- | --- | --- |
| SAM 2.1 (todo cuatro) | pesos | *Hub carta de modelo en cada clavado comete | *`license: apache-2.0`, en *Meta  *`facebook` organización |
| SAM 2.1 | modelo de base, *provenance | [*`facebookresearch/sam2@2b90b9f5` *README](https://github.com/facebookresearch/sam2/blob/2b90b9f5ceec907a1c18123530e92e794ad901a4/README.md#license) | "El SAM 2 puntos de asistencia de modelo ... Está autorizado debajo apache 2.0" |
| SAM 2.1 | modelo de base (contexto) | [*`facebookresearch/hiera@b12b8425` *README](https://github.com/facebookresearch/hiera/blob/b12b842542ee5c757fcfec8c41f6b56fcbe89b65/README.md) y *`LICENSE.models` | apache de código-2.0; "los pesos de modelo están autorizados debajo" CC POR-*NC 4.0 - *Hiera  modelo propio-puntos de asistencia de zoológico |
| SAM 2.1 | dato de formación | [*arXiv 2408.00714*v2](https://arxiv.org/abs/2408.00714v2) | *SA-1*B, *SA-V (CC POR 4.0) y vídeo autorizado internamente; *encoder inicializado de MAE *pre-entrenó *Hiera, por inferencia fuerte en *ImageNet-1*K |
| *SlimSAM | pesos | [*Hub carta de modelo en el clavado *commit](https://huggingface.co/Zigeng/SlimSAM-uniform-77/blob/79c09c1ce6b4ae51f00634ed171d9b8e888f6911/README.md); [comete *history](https://huggingface.co/Zigeng/SlimSAM-uniform-77/commits/main) | *`license: apache-2.0`, el presente desde la inicial comete *`f686aae1`, por el primer autor, quién cargó los pesos; el [*GitHub *README](https://github.com/czg1225/SlimSAM/blob/2ddb8f7a8400344b4e64ed32f0197af9007a9aa0/README.md) enlaces este repositorio como *SlimSAM-77 es y declara ninguna licencia de pesos de su propio |
| *SlimSAM | modelo de base | [*`segment-anything@dca509fe` *README](https://github.com/facebookresearch/segment-anything/blob/dca509fe793f601edb92606367a655c15ac00fdf/README.md#license) | "El modelo está autorizado bajo el apache 2.0 licencia"; *SlimSAM  la base es SAM -*B |
| *SlimSAM | dato de formación | [*arXiv 2312.05284*](https://arxiv.org/abs/2312.05284), *SA-1*B *Dataset Licencia de Búsqueda | 10,000 *SA-1*B imágenes; el uso de búsqueda de becas de licencia de las imágenes y *metadata y dice nada de entrenó modelos |
| SAM 3 | pesos | *`LICENSE` en el *Hub repositorio en el clavado cometer | el SAM Licencia (noviembre actualizado 19, 2025) las portadas entrenaron pesos y prohíbe *ITAR-regulado y comercio-control-prohibió usos, incluyendo ejército, nuclear y espionaje |
| SAM 3 | integridad | *Hub árbol *API en el clavado comete | *LFS digiere *withheld de un lector sin acceso |
| *Grounding DINO | pesos | *Hub cartas de modelo en el clavados comete ([*tiny](https://huggingface.co/IDEA-Research/grounding-dino-tiny/blob/a2bb814dd30d776dcf7e30523b00659f4f141c71/README.md), [*base](https://huggingface.co/IDEA-Research/grounding-dino-base/blob/12bdfa3120f3e7ec7b434d90674b3396eccf88eb/README.md)) | *`license: apache-2.0` en IDEA-Búsqueda  propio *Hub organización; las cartas estuvieron escritas por los colaboradores quién convertido el río arriba puntos de asistencia |
| *Grounding DINO | pesos, *provenance | [*`GroundingDINO@856dde20` *LICENSE](https://github.com/IDEA-Research/GroundingDINO/blob/856dde20aee659246248e20734ef9ba5214f5e44/LICENSE); ventajas de emisión [*`v0.1.0-alpha/groundingdino_swint_ogc.pth`](https://github.com/IDEA-Research/GroundingDINO/releases/tag/v0.1.0-alpha) (minúsculos) y [*`v0.1.0-alpha2/groundingdino_swinb_cogcoor.pth`](https://github.com/IDEA-Research/GroundingDINO/releases/tag/v0.1.0-alpha2) (base) | el repositorio es apache -2.0; los pesos originales son sus ventajas de emisión , cargados por el primer autor del papel y enlazado del *README  zoológico de modelo. [Asunto #466*](https://github.com/IDEA-Research/GroundingDINO/issues/466), pidiendo qué licencia les cubre, es abierto y *unanswered, y contradice tampoco fuente |
| *Grounding modelo | de base del DINO | [*`google-research/bert@eedf5716` *README](https://github.com/google-research/bert/blob/eedf5716ce1268e56f0a50264a88cafad334ac61/README.md); [*`microsoft/Swin-Transformer@f82860bf`](https://github.com/microsoft/Swin-Transformer/tree/f82860bfb5225915aca09c3227159ee9e1df874d) | *BERT: "Todo código y los modelos están liberados bajo el apache 2.0 licencia"; *Swin: *MIT código, ninguna licencia declarada para su *ImageNet pesos |
| *Grounding dato | de formación del DINO | el río arriba *README  modelo-mesa de zoológico; [*objects365.*org](https://www.objects365.org/download.html); [*Flickr30k *Entities](https://github.com/BryanPlummer/flickr30k_entities) | Minúsculo: *O365, *GoldG, *Cap4M. *Objects365 "Disponible para el propósito académico sólo"; *Flickr30k para búsquedanocomercial y educación; *Cap4M nunca publicado |
| *RF-*DETR (todo cuatro) | pesos | *Hub carta de modelo en cada clavado comete | *`license: apache-2.0`, en *Roboflow  propio *`Roboflow` organización; *`datasets: coco` |
| *RF-*DETR | *provenance | [*`roboflow/rf-detr@1ca07c78` *README](https://github.com/roboflow/rf-detr/blob/1ca07c78ebb3015804f2e63eec4075fba5925de8/README.md#license) Y [*LICENSE](https://github.com/roboflow/rf-detr/blob/1ca07c78ebb3015804f2e63eec4075fba5925de8/LICENSE) | "*RF-*DETR *Nano, Pequeño, el medio y la detección Grande" son apache 2.0; *Atto, *Femto, *Pico, XL, 2XL detección y el *NAS los modelos son bajo el *Roboflow Licencia de Modelo de la #Programa (*PML 1.0), y ninguno de aquellos está comisariado. El repositorio es apache -2.0 |
| *RF-*DETR | modelo de base | [*`facebookresearch/dinov2@7764ea0f` *README](https://github.com/facebookresearch/dinov2/blob/7764ea0f912e53c92e82eb78a2a1631e92725fc8/README.md#license) | "*DINOv2 código y pesos de modelo están liberados bajo la Licencia de apache 2.0"; el *backbone está inicializado de *DINOv2 *pre-entrenó pesos ([*arXiv 2511.09554*v2](https://arxiv.org/abs/2511.09554v2), sección 3) |
| *RF-*DETR | dato de formación | [*arXiv 2511.09554*v2](https://arxiv.org/abs/2511.09554v2); la carta de modelo | *Objects365 *pre-entrenando, entonces la COCO 2017 #sello de detección espacio. *Objects365 "Disponible para el propósito académico sólo"; COCO anotaciones CC POR 4.0, imágenes debajo los condiciones de uso de Flickr |
| *RF-*DETR-*Seg (todo seis) | pesos | *Hub carta de modelo en cada clavado comete | *`license: apache-2.0`, en *Roboflow  propio *`Roboflow` organización; *`datasets: coco`; *`architectures: [RfDetrForInstanceSegmentation]` |
| *RF-*DETR-*Seg | *provenance | el mismo *README y LICENCIA en *`1ca07c78` | "*RF-*DETR-*Seg, cada medida (*Nano a través de 2*XLarge)" es apache 2.0. El *PML 1.0 filas son medidas de detección  y el *NAS modelos; ninguno es un *segmenter. [*`src/rfdetr/__init__.py`](https://github.com/roboflow/rf-detr/blob/1ca07c78ebb3015804f2e63eec4075fba5925de8/src/rfdetr/__init__.py) Marcas *`RFDETRSegPreview` *deprecated, tan *`Roboflow/rf-detr-seg-preview` no es comisariado, y tampoco es *`Roboflow/rf-detr-segmentation`, cuyo *config y los pesos son byte -idénticos al preestreno es (*SHA-256 *`9f70cd41...`) |
| *RF-*DETR-*Seg | dato de formación | [*arXiv 2511.09554*v2](https://arxiv.org/abs/2511.09554v2), sección 3 y apéndice Un; la carta de modelo | *Objects365 *pseudo-etiquetado con SAM 2 máscaras de caso (ningún SAM 2 punto de asistencia nombrado), entonces COCO 2017. Plazos mismos como los detectores' |
| *RF-*DETR | *runtime | *`uv.lock` Y *torchvision 0.29.2  rueda *metadata | como [*above](#runtime-dependencies-what-executes-the-checkpoint), más *torchvision (*`BSD`, su LICENCIA el *BSD Licenciade3 Cláusulas), el cual *`RfDetrImageProcessor` *resizes y normaliza con |
| *SigLIP 2 pesos | de base | [*Hub carta de modelo en el clavado *commit](https://huggingface.co/google/siglip2-base-patch16-224/blob/75de2d55ec2d0b4efc50b3e9ad70dba96a7b2fa2/README.md) | *`license: apache-2.0`, en Google  propio *`google` organización; entrenando dato *WebLI |
| *SigLIP 2 | *tokenizer | el clavado *snapshot  *`README.md`, *`tokenizer_config.json` y lista de lima | *`tokenizer_config.json` declara *`tokenizer_class: GemmaTokenizer`, y el *tokenizer barcos dentro del repositorio de punto de asistencia (*`tokenizer.json`, *`tokenizer.model`) bajo su *`license: apache-2.0`. Ninguna lima del *snapshot lleva una licencia de su propio o menciona la Gemma condiciones de uso, así que la licencia grabada es apache -2.0 y la Gemma patrón en la lista restringida no aplica. La admisión es sin cambios:  sigue el editor está grabado licencia , y esta fila graba que el *tokenizer  el apellido estuvo leído más que perdió |
| *SigLIP 2 | *provenance | [*`google-research/big_vision@7f662cea` *SigLIP 2 *README](https://github.com/google-research/big_vision/blob/7f662cea36eedf97ec34719202edfe3f1953de5b/big_vision/configs/proj/image_text/README_siglip2.md) | enlaces el *`google/siglip2` *Hub colección como la emisión de transformadores. Su sección de licencia: "Todo software está autorizado bajo la Licencia de apache, Versión 2.0" y "Todos otros materiales están autorizados debajo" CC POR 4.0;  nombra tampoco para los puntos de asistencia, y ambos son *permissive. El repositorio es apache -2.0 |
| *SigLIP 2 | modelo de base, entrenando dato | [*arXiv 2502.14786*](https://arxiv.org/abs/2502.14786), secciones 2 y 2.5 | ninguna inicialización externa nombró; *B/16 *refined por dato activo *curation con Google  propio *SigLIP 2 *So400m como profesor, afinado en el comisarió *dataset de Evans et al. 2024; *WebLI (10 miles de millones imágenes) nunca publicados |
| *SigLIP 2 | *runtime | *`uv.lock` | como [*above](#runtime-dependencies-what-executes-the-checkpoint), más *tokenizers (la Gemma *tokenizer cargas de *`tokenizer.json`; tampoco *sentencepiece ni *protobuf está importado) y *torchvision, el cual *`SiglipImageProcessor` *resizes y normaliza con |
| *OWLv2 Base, BÚHO-*ViT pesos | de base | *Hub cartas de modelo en el clavados comete ([*OWLv2](https://huggingface.co/google/owlv2-base-patch16-ensemble/blob/cfd3195ba4ea9592eec887ded089f4c08eff231d/README.md), [BÚHO-*ViT](https://huggingface.co/google/owlvit-base-patch32/blob/cbc355fb364588351c5d51c7f74465e8e7ec6f72/README.md)) | *`license: apache-2.0`, en Google  propio *`google` organización, *ungated |
| *OWLv2, BÚHO-*ViT | *provenance | [*`google-research/scenic@77d19427` BÚHO-*ViT *README](https://github.com/google-research/scenic/blob/77d19427a71d9fb8318b656d9710d4dfd7af0ba7/scenic/projects/owl_vit/README.md) | listas *OWLv1 CLIP *ViT-*B/32 (*`clip_vit_b32_b0203fc`) y *OWLv2 CLIP *B/16 *ST/*FT *ens (*`owl2-b16-960-st-ngrams-curated-ft-lvisbase-ens-cold-weight-05`) entre los puntos de asistencia públicos; "Ambos el código y los puntos de asistencia de modelo están autorizados bajo el apache 2.0 licencia". El repositorio es apache -2.0 |
| *OWLv2, BÚHO-*ViT | modelo de base | [*`openai/CLIP@d05afc43`](https://github.com/openai/CLIP/blob/d05afc436d78f1c48dc0dbf8e5980a9d471f35f6/clip/clip.py), su LICENCIA y carta de modelo | tanto inicio de torres de *OpenAI  CLIP *ViT-*B/32 (BÚHO-*ViT) o *ViT-*B/16 (*OWLv2), publicado por *URL de un *MIT repositorio; la carta de modelo dice el dato de formación no será liberado y no es significado como la base de un modelo comercial, y declara ningún plazo para los pesos. *OWLv2  *pseudo-las #sello estuvieron hechas por BÚHO-*ViT CLIP L/14, Google  propio, listado tan apache-2.0 en el escénico *README |
| BÚHO-*ViT dato | de formación de la base | [*arXiv 2205.06230*v2](https://arxiv.org/abs/2205.06230v2), mesa 1 fila 14 | *ViT-*B/32 con un CLIP *backbone, detección-entrenado en *Objects365 y Genoma Visual en 768 *px. *Objects365 "Disponible para el propósito académico sólo"; Genoma Visual CC POR 4.0 |
| *OWLv2 dato | de formación de la base | [*arXiv 2306.09683*v3](https://arxiv.org/abs/2306.09683v3), secciones 3.1 y 3.2; el escénico *config nombre | *self-entrenó encima BÚHO-*ViT *pseudo-anotaciones de *WebLI (aproximadamente 10 miles de millones imágenes, nunca publicados), entonces afinados en *LVIS base y peso-*averaged con el *self-punto de asistencia entrenado. *LVIS Anota COCO imágenes, el cual el [COCO *terms](https://github.com/cocodataset/cocodataset.github.io/blob/5e1c4da72464b1c6f068df0c02c91e3000ea62c4/dataset/termsofuse.htm) deja a los Condiciones de uso de Flickr |
| *OWLv2, BÚHO-*ViT | *runtime | *`uv.lock` | como [*above](#runtime-dependencies-what-executes-the-checkpoint), más *tokenizers (el CLIP *tokenizer cargas de *`vocab.json` y *`merges.txt`) y *torchvision, el cual los procesadores de imagen del BÚHO *resize y normalizar con |
| D-FINO (todo cuatro) | pesos | *Hub carta de modelo en cada clavado comete | *`license: apache-2.0`, en el *`ustc-community` organización (Universidad de Ciencia y Tecnología de China, los autores' institución); *`datasets: coco`; "D-FINO está entrenado encima COCO (*Lin et al. [2014]) *train2017"; *`architectures: [DFineForObjectDetection]`, 80 #sello |
| D-FINOS | *provenance | [*Peterande/D-asunto FINO #357*](https://github.com/Peterande/D-FINE/issues/357#issuecomment-5344034723), la respuesta de un colaborador de 2026-08-19; [*`Peterande/D-FINE@956d1709` *README](https://github.com/Peterande/D-FINE/blob/956d1709314c2c6a4df6f34de232054578a7449f/README.md) y LICENCIA | "COCO-puntos de asistencia únicos (\*_*coco.*pth) Es también liberado por nosotros debajo apache-2.0"; el *Objects365-derivado *`*_obj365.pth` y *`*_obj2coco.pth` "no tendría que ser considerado comercialmente aclaró". El *README lleva la misma nota de licencia y su COCO mesa enlaza *`dfine_{s,m,l,x}_coco.pth`. El repositorio es apache -2.0. No leído en los puntos de asistencia' comete, tan *provenance, no el eje de pesos |
| D-FINO | *provenance | [transformadores *`4abeb50f` conversión *script](https://github.com/huggingface/transformers/blob/4abeb50f6e7b5ca7e63f80686cdd74e7b6b03e63/src/transformers/models/d_fine/convert_d_fine_original_pytorch_checkpoint_to_hf.py) | convierte *`dfine_{s,m,l,x}_coco.pth` a *`DFineForObjectDetection` con el *`coco-detection-mmdet-id2label.json` #sello, y comprueba *logits y las cajas en contra esperaron trozos |
| D-modelo | de base FINA | [*`PaddleClas@202ac79a` PP-*HGNetV2 *page](https://github.com/PaddlePaddle/PaddleClas/blob/202ac79a99aa368f2c95cb1871bbc11574f685da/docs/en/models/PP-HGNetV2_en.md); D-FINO  *`src/nn/backbone/hgnetv2.py` en *`956d1709` | el *backbone inicios de PP-*HGNetV2 *SSLD fase-1 pesos; *PaddleClas es apache-2.0 y la página declara no otros plazos para ellos |
| D-dato | de formación FINA | el *README  COCO mesa; el PP-*HGNetV2 página | COCO *train2017 sólo; la fase-1 *backbone estuvo destilado en "*ImageNet1k+*ImageNet22k". COCO anotaciones CC POR 4.0, imágenes debajo los condiciones de uso de Flickr; *ImageNet búsquedanocomercial y educación |
| D-FINO | *runtime | *`uv.lock` | como [*above](#runtime-dependencies-what-executes-the-checkpoint), más *torchvision, el cual *`RTDetrImageProcessor` *resizes con |
| D-FINO no comisarió | pesos | el mismo asunto #357 y *README; el *Hub listado de *`ustc-community` | el cuatro *`*-obj365` y cuatro *`*-obj2coco` repositorios haber *Objects365 en su apellido y no es aclarado, así que ninguno está comisariado. *`dfine-nano-coco` (*`066438d3`) Es COCO-único pero estuvo publicado tres meses después del otros con un diferentes *`preprocessor_config.json` y un *config de unos transformadores más tardíos; no fue revisado en este BÚHO |
| de cambio-*ViT formato | de pesos grandes | [*Hub árbol en *`faf39bb4`](https://huggingface.co/google/owlvit-large-patch14/tree/faf39bb4c1f3ff75544daacd5fd327e9101ecff7) | *`license: apache-2.0`, pero la lima de pesos única es *`pytorch_model.bin`, *SHA-256 *`9be84226...`; ningún *`model.safetensors` en esta revisión |
| *UperNet *ConvNeXt (minúsculo, base) | pesos | *Hub cartas de modelo en el clavados comete ([*tiny](https://huggingface.co/openmmlab/upernet-convnext-tiny/blob/876ffc56b819a829448f7e81e9f8606deef6fb65/README.md), [*base](https://huggingface.co/openmmlab/upernet-convnext-base/blob/13a9c410ff779f25236a8d24802d2742e4694e9c/README.md)) y cometer historias | *`license: mit` en el *`openmmlab` organización (*OpenMMLab, cuyos miembros incluyen *OpenMMLab *maintainers), *ungated. La carta dice que estuvo escrito por el *Hugging equipo de Cara, cuyo miembro hizo cada cometer; *`model.safetensors` llegado a través del *Hub  *safetensors petición de atracción de la conversión, fusionado al mismo repositorio |
| *UperNet *ConvNeXt | *provenance | [*`open-mmlab/mmsegmentation@f67ef9c1` *ConvNeXt *README](https://github.com/open-mmlab/mmsegmentation/blob/f67ef9c128eb2b643beaed8eb518c9fa09eb0912/configs/convnext/README.md), su *configs y *`LICENSES.md`; el guión de conversión de los transformadores | el *ADE20K la mesa enlaza *`upernet_convnext_tiny_fp16_512x512_160k_ade20k_20220227_124553-cad485de.pth` y *`upernet_convnext_base_fp16_512x512_160k_ade20k_20220227_181227-02a24fc6.pth`, las limas los nombres de guión de la conversión para estos repositorios. El repositorio es apache -2.0; *`LICENSES.md` listas sólo *SegFormer y *DEST bajo otros plazos |
| *UperNet *ConvNeXt | Modelo de base | el mismo *configs; [*`facebookresearch/ConvNeXt@048efcea` *README](https://github.com/facebookresearch/ConvNeXt/blob/048efcea897d999aed302f2639b6270aedf8d4c8/README.md) | el *backbones inicio de *mmclassification  conversiones del oficiales *ImageNet-1*k *ConvNeXt-*T y *ConvNeXt-*B pesos (*`convnext-{tiny,base}_3rdparty_32xb128-noema_in1k`); "Este proyecto está liberado bajo el *MIT licencia" |
| *UperNet *ConvNeXt | dato de formación | [*`CSAILVision/ADE20K@df5ee67b` *README](https://github.com/CSAILVision/ADE20K/blob/df5ee67bfe143f3e0cbd5d3929aeeb817a256cbc/README.md#terms) y el [plazos de *use](https://ade20k.csail.mit.edu/terms)  enlaza | 160*k iteraciones en *ADE20K  rupturade150 clases. Las imágenes pueden ser utilizadas "sólo para búsquedanocomercial y propósitos educativos"; las anotaciones son *BSD-3-Cláusula. Tampoco habla de entrenó modelos |
| *UperNet *ConvNeXt | *runtime | *`uv.lock` | como [*above](#runtime-dependencies-what-executes-the-checkpoint), más *torchvision, el cual *`SegformerImageProcessor` *resizes y normaliza con |
| *RTMPose-*m COCO | implementación | [*`open-mmlab/mmpose@759b39c1` *LICENSE](https://github.com/open-mmlab/mmpose/blob/759b39c13fea6ba094afc1fa932f51dc1b11cbf9/LICENSE) | apache-2.0 en la raíz de árbol; la red el *graph codifica y el *pre- y queprocesaposte la #motor *reimplements provenido [el *rtmpose-*m *config](https://github.com/open-mmlab/mmpose/blob/759b39c13fea6ba094afc1fa932f51dc1b11cbf9/configs/body_2d_keypoint/rtmpose/coco/rtmpose-m_8xb256-420e_coco-256x192.py) |
| *RTMPose-*m COCO | pesos | [*`rtmpose_coco.md` en el mismo *commit](https://github.com/open-mmlab/mmpose/blob/759b39c13fea6ba094afc1fa932f51dc1b11cbf9/configs/body_2d_keypoint/rtmpose/coco/rtmpose_coco.md) y el [*README](https://github.com/open-mmlab/mmpose/blob/759b39c13fea6ba094afc1fa932f51dc1b11cbf9/README.md) | el zoológico de modelo enlaza *`rtmpose-m_simcc-coco_pt-aic-coco_420e-256x192-d8dd5ca4_20230127.pth` (*AP 0.746). Ningún texto de licencia para el punto de asistencia existe en qué estuvo leído (la página de zoológico del modelo, el *metafile, el *config, *`projects/rtmpose/README.md`); el apache-2.0 grabado es el repositorio está declarado licencia  (el *README es "Este proyecto está liberado bajo el apache 2.0 licencia" y la LICENCIA de raíz), tomado para cubrir los puntos de asistencia *OpenMMLab publica de él |
| *RTMPose-*m Modelo | de base de la COCO | [*`projects/rtmpose/README.md`](https://github.com/open-mmlab/mmpose/blob/759b39c13fea6ba094afc1fa932f51dc1b11cbf9/projects/rtmpose/README.md) | el *CSPNeXt-*m *backbone inicios de *OpenMMLab  propios *`cspnext-m_udp-aic-coco_210e-256x192-f2f7d6f6_20230130.pth`, en el mismo apache-2.0 repositorio |
| *RTMPose-*m dato | de formación de la COCO | el *config y el mismo *README | la jefa está entrenada encima COCO *`person_keypoints_train2017.json` sólo; el *backbone  *pretraining utilizado *AI *Challenger y COCO. COCO anotaciones CC POR 4.0, imágenes debajo los condiciones de uso de Flickr. *AI *Challenger  los plazos no fueron leer en absoluto, porque el sitio que les publicó ya no les sirve; su reputaciónnocomercial es *unchecked. El *permitted veredicto, con aquel *caveat, los restos en el repositorio está declarado apache-2.0 solos |
| *RTMPose-*m COCO | *provenance, integridad | el [*metafile](https://github.com/open-mmlab/mmpose/blob/759b39c13fea6ba094afc1fa932f51dc1b11cbf9/configs/body_2d_keypoint/rtmpose/coco/rtmpose_coco.yml) y el punto de asistencia manifiesta | el *metafile  Pesos *URL es la lima convertida; el *ONNX la lima es este proyecto   conversión de él (río arriba *SHA-256 *`929f00f2…7dfd97`), hecho por [*`scripts/pose_models/rtmpose/export.py`](https://github.com/Robomous/VisionSet/blob/main/scripts/pose_models/rtmpose/export.py), el cual lo reprodujo byte para byte encima 2026-12-07 (Linux *x86_64, Pitón 3.11, linterna 2.15.0+*cpu, *onnx 1.23.2; otros entornos no comprobados), y publicados en *`models.robomous.ai` bajo su revisión de contenido |
| *RTMPose-*m COCO | *runtime | *PyPI *metadata de *`onnxruntime` y *`onnxruntime-gpu` 1.29.0 | "*MIT Licencia" para ambos; Almohada y *numpy tan por encima de |
| *TIPSv2 *B/14 *DPT | pesos | [*Hub carta de modelo en el clavado *commit](https://huggingface.co/google/tipsv2-b14-dpt/blob/da81b552538c453432e7a1efea39737c89580424/README.md) | *`license: apache-2.0` y un apache de "sección de la Licencia 2.0", en Google  propio *`google` organización, *ungated. Uno *`model.safetensors` controles el *B/14 visión *backbone y la profundidad, *normals y jefas de segmentación. El repositorio también embarca código remoto (*`modeling_dpt.py` y otros), el cual nunca es *fetched: *`transformers` 5.26.0 carreras *`tipsv2_dpt` con su propios *`Tipsv2DptForDepthEstimation`, la #motor pasa *`trust_remote_code=False`, y el manifestar listas ninguna lima de código |
| *TIPSv2 *B/14 *DPT | profundidad *semantics | igual cometer es *`config.json` | *`min_depth: 0.001`, *`max_depth: 10.0`, *`num_depth_bins: 256`: la jefa contesta un normalizado *weighted malo de 256 centros de cubo espaciaron *linearly entre aquellos *bounds, así que cada mentiras de valor en [0.001, 10] por construcción. Aquello la unidad es metros  está inferido, no declarado por el editor: la carta dice que la jefa de profundidad estuvo entrenada en *NYU Profundidad *V2, *Kinect *z-profundidad en metros, y el *bounds partido que gama. Grabado como *`metric` |
| *TIPSv2 *B/14 *DPT | *provenance | [*`google-deepmind/tips@bf10a737` *README](https://github.com/google-deepmind/tips/blob/bf10a73765b048edfbfcdf1f7e6ca8292542baae/README.md) | enlaces el *`google/tipsv2` *Hub colección, el cual lista *`google/tipsv2-b14-dpt`, y una libreta que corre el *DPT jefas. "Todo software está autorizado bajo la Licencia de apache, Versión 2.0" y "Todos otros materiales están autorizados debajo" CC POR 4.0, sin nombrar los puntos de asistencia. Grabado tan *provenance sin licencia de su propio: CC POR 4.0 no es en el *permitted lista, y los restos de licencia de los pesos en el *Hub carta sólo |
| *TIPSv2 *B/14 *DPT | modelo de base | [*`google/tipsv2-b14@ed1e4dc6` *card](https://huggingface.co/google/tipsv2-b14/blob/ed1e4dc6b74bf3935ae099e9d5eb30fa96528454/README.md); [*arXiv 2604.12012*v1](https://arxiv.org/abs/2604.12012v1), apéndice Un.7 | las jefas sientan en el congelados *TIPSv2 *B/14 *backbone, *`apache-2.0`; *B/14 está destilado de *TIPSv2 g/14, Google  propio y *`apache-2.0` en su [carta en *`3b894860`](https://huggingface.co/google/tipsv2-g14/blob/3b894860ec66202924d6938cfc6c4a7b780e19e1/README.md) |
| *TIPSv2 *B/14 *DPT | dato de formación | el papel, secciones 3.5 y 4.1; la carta de modelo; [*NYU Profundidad *V2](https://cs.nyu.edu/~fergus/datasets/nyu_depth_v2.html); [*ADE20K *terms](https://github.com/CSAILVision/ADE20K/blob/df5ee67bfe143f3e0cbd5d3929aeeb817a256cbc/README.md#terms) | el *backbone en un filtrado 116subconjuntodeM imágenes de *WebLI con *alt-texto y sintético *captions de *PaliGemma y *Gemini, todo Google  propio y nunca publicó; la profundidad y *normals jefas en *NYU Profundidad *V2, cuya página no declara ninguna licencia o plazos, sólo una petición para citar; el *unused segmentación de frente *ADE20K, imágenes "sólo para búsquedanocomercial y propósitos educativos" |
| *TIPSv2 *B/14 *DPT | *runtime | *`uv.lock` | como [*above](#runtime-dependencies-what-executes-the-checkpoint), más *torchvision, el cual *`Tipsv2DptImageProcessor` *resizes con |
| *EfficientSAM-*Ti | Pesos | [*`yformer/EfficientSAM@d525f622`](https://github.com/yformer/EfficientSAM/tree/d525f622e6f640acf5a0fc37c7ca1f243da5bde0); [*`yunyangx/EfficientSAM@1cf49585`](https://huggingface.co/yunyangx/EfficientSAM/tree/1cf49585c39567bfc49e991ab8eb31f491ad4877) | ninguna licencia de pesos en el *GitHub árbol; los mismos bytes de punto de asistencia (*SHA-256 *`dff858b1...`) en el *Hub bajo *`license: apache-2.0`, otro repositorio y revisión que el convertido |
| *EfficientSAM-*Ti | dato de formación | [*arXiv 2312.00863*](https://arxiv.org/abs/2312.00863) | SAMI *pre-entrenando en *ImageNet-1*K con SAM *ViT-*H como el profesor, afinado en *SA-1*B |
| *EfficientSAM-*Ti, -*S (servidor) | pesos | [*`yunyangx/EfficientSAM@1cf49585` *card](https://huggingface.co/yunyangx/EfficientSAM/tree/1cf49585c39567bfc49e991ab8eb31f491ad4877) y su cometer historia | *`license: apache-2.0`, declarado desde la inicial comete *`57b22ac7` del repositorio propio del primer autor; *`efficient_sam_vitt.pt` (40,982,470 bytes, *SHA-256 *`dff858b1...`) y *`efficient_sam_vits.pt` (105,742,022 bytes, *SHA-256 *`33937694...`). Ambos son pepinillos : el repositorio aguanta no *safetensors. La misma regla que admite *SlimSAM aplica; ningún peso-texto de licencia concreta existe, y el *SA-1*B y SAM-apellido de profesor es un *caveat |
| *EfficientSAM (servidor) | *provenance | [*`yformer/EfficientSAM@d525f622`](https://github.com/yformer/EfficientSAM/tree/d525f622e6f640acf5a0fc37c7ca1f243da5bde0) *README y LICENCIA; [*`transformers` *PR 28050*](https://github.com/huggingface/transformers/pull/28050) | apache-2.0 código; el *README dice sólo que los puntos de asistencia son en *`weights/`; ningún *`transformers` clase (el *PR estuvo cerrado *unmerged encima 2024-02-28) |
| *MobileSAM | pesos | [*`ChaoningZhang/MobileSAM@f706ad9c`](https://github.com/ChaoningZhang/MobileSAM/tree/f706ad9c4eb7f219c00d9050e46328518ffb65d2) *README y LICENCIA; *Hub etiquetas de *`dhkim2810/MobileSAM` (*`mit`), *`Uminosachi/MobileSAM` y *`kornia/mobile_sam` (*`apache-2.0`) | la LICENCIA del repositorio es apache-2.0 y su *README tiene #ninguno plazos de pesos; *`weights/mobile_sam.pt` es 40,728,226 bytes, *SHA-256 *`6dbb9052...` en el *Hub espejos (el *GitHub la copia no fue *hashed). Los espejos contradicen cada cual otro, así que ningún *declaration por los pesos' el editor resuelve el eje |
| *MobileSAM | Modelo de base, entrenando dato | el *README; [*`segment-anything@dca509fe`](https://github.com/facebookresearch/segment-anything/blob/dca509fe793f601edb92606367a655c15ac00fdf/README.md#license) | Minúsculo-*ViT *encoder destilado de SAM *ViT-*H encima 1% de *SA-1*B (aproximadamente 100*k imágenes), el descodificador de máscara de SAM mantuvo; SAM es apache -2.0 y *SA-1*B es búsqueda-autorizó. Entrenando el código nunca fue liberado |
| todos puntos de asistencia de servidor | *runtime | *`uv.lock` y cada envase  *PyPI o rueda *metadata | como [*above](#runtime-dependencies-what-executes-the-checkpoint) |

Qué movería un veredicto pendiente es evidencia nueva  en el nombrado axial - por ejemplo unos pesos
autorizan los estados de editor por separado del código - grabado con su fuente y revisión.
*EfficientSAM-*Ti Las estancias pendientes: su evidencia de pesos está leída en el *GitHub cometerlo estuvo convertido
de, donde sólo los estands de licencia del código del repositorio. El primer autor, *Yunyang *Xiong, publica
los mismos bytes de punto de asistencia (medida y *LFS *SHA-256 partido el récord de conversión) en su propio *Hub
repositorio bajo *`apache-2.0`, declarado desde su inicial comete *`57b22ac7`, el cual admitiría los
pesos por la regla encima.  Es otro repositorio  y revisión que el manifestar es *`source`,
y moviendo la fuente no es un manifestar editar sólo: el registro manifiesta servido del anfitrión
de modelo nombra el mismo *GitHub comete, y la aplicación rechaza una descarga cuya fuente difiere. Los
movimientos de veredicto cuándo ambos son *re-apuntados juntos.

*Re-Señalando es el bloqueador restante entero, y  tiene cuatro partes que el movimiento junto: el
manifestar es *`source` y los pesos, formación-datos y evidencia de redistribución leídos en
*`yunyangx/EfficientSAM@1cf49585` (la formación-elementos de datos entonces siguen la regla de editor encima tan
*caveats); el registro manifiesta servido de *`models.robomous.ai`; el exportador está clavado fuente  en
*`scripts/browser_models/efficientsam/`; y un fresco *`parity.py` carrera, porque la conversión
*provenance nombres la fuente. Los bytes de punto de asistencia son ya el mismo (medida 40,982,470, *SHA-256
*`dff858b1...`), así que ningún *graph cambios. Hasta entonces el *runtime evidencia de
[#1598*](https://github.com/Robomous/VisionSet/pull/1598) es una reclamación aproximadamente ejecución, no aproximadamente
admisión, y el modelo está ofrecido para descarga explícita con su *`pending` el veredicto asomado.

El lado de servidor es una cuestión separada  y está cerrado por ahora ([#1501*](https://github.com/Robomous/VisionSet/issues/1501)).
El *Hub la evidencia del repositorio admitiría ambos *EfficientSAM puntos de asistencia como pesos, pero tampoco está
comisariado, porque comisariando es para un modelo que es útil y que la #motor puede cargar:  cargan sólo
a través de un pepinillo, y miden no mejores que el SAM 2.1 minúsculo *rung que ya barcos. Qué
cambiaría un veredicto: para *EfficientSAM, un *safetensors o *`transformers` emisión más una
medida que latidos *`sam2.1-hiera-tiny`; para *MobileSAM, unos pesos autorizan declarados por los autores
(no un *Hub etiqueta) más el mismo *safetensors emisión. Nada aquí mueve el veredicto de navegador encima.

### *Maintainer-Visible *caveats

Cada fila es un elemento  admitió debajo [la regla *above](#the-publishers-weights-licence-settles-silent-data-terms):
tercer-dato de fiesta o *pre-entrenando en el apellido, *permitted porque el editor  explícito
*permissive licencia de pesos resuelve denomina aquello dice nada aproximadamente entrenó modelos. Ninguno bloquea
admisión; cada cual es un hecho  un *maintainer tendría que saber antes de confiar en el punto de asistencia, y cada cual es
en la nota del elemento en *`inference/evidence.py`.

| Punto de asistencia | Apellido | Axial | Sus plazos, como leídos |
| --- | --- | --- | --- |
| SAM 2.1 (todo cuatro) | dato de formación | *ImageNet-1*K, a través de la MAE *pre-entrenó *Hiera el *encoder está inicializado de (inferencia fuerte de [*arXiv 2408.00714*v2](https://arxiv.org/abs/2408.00714v2)) | búsquedanocomercial y educación |
| *SlimSAM | dato de formación | 10,000 *SA-1*B imágenes, utilizados por autores otro que *SA-1*B  *licensor | *SA-1*B *Dataset Licencia de Búsqueda: búsquedanocomercial uso de las imágenes y *metadata |
| *Grounding DINO minúsculo y modelo | de base de la base | *Swin-*T / *Swin-*B *ImageNet *pre-entrenó *backbone, ningún peso autoriza declarado por *Swin | *ImageNet: búsquedanocomercial y educación |
| *Grounding DINO minúsculo y dato | de formación de la base | *Objects365, *GoldG (incluyendo *Flickr30k Entidades), *Cap4M; la base añade COCO, *OpenImages, *ODinW-35 y *RefCOCO | *Objects365 "disponible para el propósito académico sólo"; *Flickr30k búsquedanocomercial y educación; *Cap4M nunca publicado, tan  hay ningún plazo para leer |
| *RF-*DETR *nano, pequeño, medio y dato | de formación grande | *Objects365 *pre-entrenando, COCO 2017 | *Objects365 "disponible para el propósito académico sólo"; COCO imágenes debajo los condiciones de uso de Flickr |
| *RF-*DETR-*Seg, todo seis medidas | que entrenan dato | *Objects365 *pseudo-etiquetado con SAM 2 máscaras de caso, entonces COCO 2017 | como los detectores; el papel no nombra el SAM 2 punto de asistencia que etiquetó *Objects365 |
| D-FINO pequeño, medio, grande y *xlarge | modelo de base, entrenando PP | de dato-*HGNetV2 fase-1 *backbone destilado en *ImageNet-1*K y *ImageNet-22*K; COCO *train2017 | *ImageNet: búsquedanocomercial y educación; COCO imágenes debajo los condiciones de uso de Flickr. Ningún *Objects365 |
| BÚHO-*ViT modelo | de base de la base, entrenando dato | *OpenAI CLIP *ViT-*B/32 (*unreleased imagen-*caption dato); *Objects365 y la carta de modelo de CLIP de | Genoma Visual: el dato no será liberado y no es significado como la base de un modelo comercial; *Objects365 "disponible para el propósito académico sólo"; Genoma Visual CC POR 4.0 |
| *OWLv2 modelo | de base de la base, entrenando dato | *OpenAI CLIP *ViT-*B/16; *WebLI *pseudo-anotaciones; *LVIS base encima COCO imágenes | como BÚHO-*ViT para CLIP; *WebLI nunca publicado, tan  hay ningún plazo para leer; COCO imágenes debajo los condiciones de uso de Flickr |
| *UperNet *ConvNeXt Minúsculo y dato | de formación de la base | *ADE20K  escenade150 clases *parsing ruptura; *ImageNet-1*k, a través del *ConvNeXt *backbone  *pre-entrenando | *ADE20K imágenes "sólo para búsquedanocomercial y propósitos educativos", anotaciones *BSD-3-Cláusula; *ImageNet búsquedanocomercial y educación |
| *TIPSv2 *B/14 *DPT | dato de formación | *WebLI con *PaliGemma y *Gemini *captions; *NYU Profundidad *V2 para la jefa de profundidad; *ADE20K para la jefa de segmentación, el cual la #motor de profundidad nunca corre | *WebLI nunca publicado, tan  hay ningún plazo para leer; Google es el *licensor de *PaliGemma y *Gemini, cuyos plazos atan sus usuarios, y publica estos pesos debajo apache-2.0, como *Meta  SAM 2.1 sobre su propio *Hiera; *NYU Profundidad *V2 estados ningún plazo; *ADE20K imágenes búsquedanocomercial y educación |
| *RTMPose-*m modelo | de base de la COCO, entrenando dato | *CSPNeXt-*m *backbone *pre-entrenado en *AI *Challenger y COCO; la pose de frente COCO *train2017 | *AI *Challenger está entendido para ser búsquedanocomercial sólo, sus plazos no leídos; COCO imágenes debajo los condiciones de uso de Flickr. Un usuario cuya póliza excluye *AI *Challenger el apellido no tendría que utilizar este modelo |

### Candidatos de segmentación semántica

El semántico *segmenters revisado para la primera #motor semántica, leído encima 2026-12-06 en las revisiones
nombraron. Sólo el par admitido en la mesa encima está comisariada. Cada cual del otros se queda un escritos-en,
*unreviewed conexión como máximo.

| Revisión | de candidato leída | Lo que la fuente dice | Resultado |
| --- | --- | --- | --- |
| *`nvidia/segformer-b0-finetuned-ade-512-512` | *`489d5cd81a0b59fab9b7ea758d3548ebe99677da` | *Hub *`license: other`, ninguna lima de licencia; la sección de licencia de la carta enlaza el [*NVlabs *SegFormer *LICENSE](https://github.com/NVlabs/SegFormer/blob/65fa8cfa9b52b6ee7e8897a98705abf8570f9e32/LICENSE), el cual deja uso "no-comercialmente", significando "para búsqueda o propósitos de evaluación sólo" | no comisariados: plazos de pesos restringen uso |
| *`nvidia/segformer-b5-finetuned-ade-640-640` | *`739f5d4692954e4a185eac280dec1ba5a7d52f1d` | como *b0; también publica no *`model.safetensors` | no comisariado, tan *b0 |
| *`nvidia/segformer-b0-finetuned-cityscapes-1024-1024` | *`21b3847fae21ddee674abd31129307b6a1235bd9` | como *b0, entrenado en *Cityscapes; ningún *`model.safetensors` | no comisariado, como *b0. Cada *`nvidia/segformer-*` el repositorio leído declara *`license: other` |
| *`facebook/mask2former-swin-tiny-ade-semantic` | *`c8cf1b5e823aee214d937d0d001c1850ba44ef6a` | *Hub *`license: other`, ninguna lima de licencia, ningún *`model.safetensors`; el río arriba [*Mask2Former *repository](https://github.com/facebookresearch/Mask2Former/blob/9b0651c6c1d5b3af2e6da0589b719c514ec0d69a/README.md#license) es mayoritariamente *MIT, pero ninguna licencia de pesos está declarada en esta revisión | no comisariada: los pesos autorizan desconocidos, tan pendientes en mejores |
| *`facebook/mask2former-swin-large-cityscapes-semantic` | *`062c2c0cf95dd6080a50b56ffc1fe2ad2d63513e` | como minúsculos *ADE | no comisariados, tan minúsculos. Cada *`facebook/mask2former-swin-*-semantic` el repositorio leído declara *`license: other`; el más ancho *Mask2Former la reseña es [#1504*](https://github.com/Robomous/VisionSet/issues/1504)  |
| *`openmmlab/upernet-convnext-small` | *`550b68d291f9a7e4874065c6eec0676b2ba821e6` | *`license: mit`, pero la lima de pesos única es *`pytorch_model.bin` | no comisariado: *safetensors-único cargando residuos él |
| *`openmmlab/upernet-convnext-large` | *`b029b4fb01ac63f0f9507b9eb60ac716cfb1f568` | como pequeño; su *backbone es *ImageNet-22*k *pre-entrenó | no comisariado, tan pequeño |
| *`tue-mps/ade20k_semantic_eomt_large_512` | *`aeb262f5a0bc609236d27f1277c3173ce57aeb27` | *`license: mit`, *`model.safetensors` 1,264,130,192 bytes; arquitectura *`EomtForUniversalSegmentation` | no comisariado: una segunda arquitectura con su poste propio-procesando, en cinco tiempo el más grande *UperNet  medida, para una tarea dos puntos de asistencia ya respuesta. Su evidencia no fue eje grabado por axial |

### *Mask2Former Candidatos

El *Mask2Former los puntos de asistencia revisaron para [#1504*](https://github.com/Robomous/VisionSet/issues/1504),
leídos encima 2026-12-07 en las revisiones nombraron. **Ninguno está admitido, ninguno está comisariado y no *Mask2Former
barcos de proveedor.** Esto es el resultado grabado  el asunto deja: dos cosas separadas lobloquean, y
 están mantenidos aparte.

**Autorizando bloques cada punto de asistencia.** Todo 29 *`facebook/mask2former-swin-*` repositorios (listados por
el *Hub *API bajo el *`facebook` organización) declara *`license: other`, llevar ninguna lima de licencia y
escribir ninguna licencia a sus cartas, tan *`weights_license` lee *`unknown` en cada revisión. El
la declaración autoritaria sobre estos pesos es río arriba: el
[*Mask2Former Modelo *Zoo](https://github.com/facebookresearch/Mask2Former/blob/9b0651c6c1d5b3af2e6da0589b719c514ec0d69a/MODEL_ZOO.md#license)
dice "Todos los  modelos disponibles para la descarga a través de este documento está autorizada bajo el Creativo
*Commons Atribución-*NonCommercial 4.0 Licencia Internacional", mientras el repositorio es
[*README](https://github.com/facebookresearch/Mask2Former/blob/9b0651c6c1d5b3af2e6da0589b719c514ec0d69a/README.md#license)
licencias el *código* *MIT. El *Hub los repositorios son conversiones  de aquellos puntos de asistencia de zoológico. La regla de
la póliza que [la licencia de un artefacto narrado no es este artefacto *](#a-licence-of-a-related-artifact-is-not-this-artifacts-licence)
controles tanto maneras, así que el zoológico  CC POR-*NC no es grabado como el *Hub limas' licencia; pero nada los
estados de editor para el *Hub las limas permite uso comercial tampoco, y la licencia única declarada para
los mismos pesos es no-comerciales. La licencia de código (*MIT, con *Swin y *Deformable-*DETR partes *MIT
y apache-2.0) es el *`implementation_license` eje y resuelve nada sobre pesos. Pendiente en
mejor, y una revisión de río arriba aquello apache declarado-2.0 o *MIT para el *Hub las limas serían necesitadas para
 cambiarlo.

***Representability Bloques *panoptic en su propios, cualquier cosa la licencia.** Medido encima 2026-12-07 con
*`transformers` 5.14.1 en *CUDA, uno 1142 por 806 cuadro por tarea:

| Punto de asistencia | de tarea Clases | de | Revisión leída | Archiva | la salida medida |
| --- | --- | --- | --- | --- | --- |
| caso | *`facebook/mask2former-swin-tiny-coco-instance` | *`22c4a2f15dc88149b8b8d9f4d42c54431fbd66f6` | 80 COCO cosas | *`model.safetensors` 189,998,168 bytes | *`post_process_instance_segmentation(return_binary_maps=True)`: uno mapa binario por caso, en la medida del cuadro, cada *`segments_info` entrada con *`id`, *`label_id`, *`score`, *`was_fused`. Representable como *`mask` #sello sin la geometría nueva |
| semántica | *`facebook/mask2former-swin-small-cityscapes-semantic` | *`91281d0492f2175fc409c66a231bc2ff9c4ebaf0` | 19 *Cityscapes | *`model.safetensors` | *`post_process_semantic_segmentation`: una clase-mapa de índice en la medida del cuadro, ningún caso *ids. Representable exactamente tan *UperNet  la salida es |
| *panoptic | *`facebook/mask2former-swin-tiny-coco-panoptic` | *`df6b1142ff50c3276559d9d78f35f6a579c75a77` | 133 COCO cosas y embutir | *`model.safetensors` 190,052,872 bytes | *`post_process_panoptic_segmentation`: uno *id mapa, disjunto, y *`segments_info` con *`id`, *`label_id`, *`score`, *`was_fused`. **Ningún *`is_thing` y no *`iscrowd`** |

Hallazgos que el control para cada variante leyó:

- **La tarea no es en el punto de asistencia.** Todos utilizan el arquitectura,
  *`Mask2FormerForUniversalSegmentation`, y *`config.json` lleva ningún campo de tarea. Caso, semántico
  y *panoptic está dicho aparte sólo por el nombre de repositorio y el conjunto de #sello (*`id2label` de 80, 133,
  150, 19, 8 o 65 entradas), así que una tarea podría ser ofrecida sólo de un por-entrada de revisión que lo
  declara, nunca de la familia.
- ***`config.json` Y el procesador *config declarar ningún mapa/de material de la cosa** (*`id2label` y
  *`ignore_value`, ningún *`is_thing` o *`stuff` tono), y el poste-tramitación  *`segments_info` tiene ninguno
  tampoco. Un *panoptic el proveedor tendría que tomar material/de cosa de exterior el punto de asistencia, para las 133 categorías de
  COCO del *dataset  lima de categoría propia.
- ***Mask2Former Construye un módulo de pérdida que requiere *`scipy`**, incluso para inferencia. *`scipy` Es en
  *VisionSet  *`mot` extra, no la base instala, así que un *Mask2Former la #motor añade un *runtime dependencia
  que esta póliza tendría que admitir en *`runtime_dependencies`.
- **Seis de los 29 omiten *`model.safetensors`** en su revisión actual (*`large-coco-panoptic`,
  *`small-cityscapes-panoptic`, *`small-cityscapes-instance`, *`base-IN21k-ade-semantic`,
  *`tiny-ade-semantic` y *`base-IN21k-coco-instance`), y *safetensors-único cargando residuos *`pytorch_model.bin`.
- **Las cartas' *Hub *metadata listas *`datasets: coco` para cada variante**, incluyendo el *Cityscapes,
  *ADE20K y *Mapillary *Vistas unos, así que una carta no puede ser leída tan apellido; los nombre
  y conjunto de #sello del punto de asistencia son el récord único de qué  estuvo entrenado encima.
- **El *default la entrada es una 384  por 384 *resize** en cada *`preprocessor_config.json`, lejos de las
  resoluciones el publicados *benchmark uso de números, así que el *Hub las conversiones no son caer-en
  reproducciones de la exactitud del zoológico.

**Por qué *panoptic las estancias inutilizables.** El ámbito puede aguantar los segmentos, pero no el *semantics un
*panoptic respuestas de punto de asistencia con. *`mask` Las #sello mantienen agujeros y píxeles disjuntos, y *`coco-panoptic`
les escribe; pero [el *format](../../import.md#formats) tiene ninguna distinción/de material de la cosa (cada
categoría es una cosa ), ningún *`iscrowd`, mantiene ningún segmento *ids, lee *void como *unlabelled, y no lector
externo como *`panopticapi` ha sido corrido contra su salida. El punto de asistencia suministra ningún
mapa/de material de la cosa tampoco. Ofreciendo *panoptic por tanto significaría inventando el distinción la
tarea está definida por. El afectó los contratos son el *schema clase (una bandera/de material de la cosa), el
*`coco-panoptic` *importer y exportador, el apoyo fila matricial, y *`Task`, el cual tiene no *panoptic miembro, tan *`TASK_GEOMETRIES` no puede nombrar uno. Aquello es un diseño  de su propio, no separar de esta reseña, y no *panoptic la capacidad está
anunciada.

| Revisión | de candidato leída | Lo que la fuente dice | Resultado |
| --- | --- | --- | --- |
| *`facebook/mask2former-swin-tiny-coco-instance` | *`22c4a2f15dc88149b8b8d9f4d42c54431fbd66f6` | *`license: other`, ninguna lima de licencia; pesos del CC POR-*NC 4.0 zoológico; COCO apellido | pendiente en mejor: los pesos autorizan desconocidos, el sólo declaró plazos no-comerciales. Salida de caso sería representable |
| *`facebook/mask2former-swin-tiny-cityscapes-instance` | *`3b56d06423be6d02bd19cff886eb8ac68b92f5ec` | tan encima; 8 *Cityscapes clases de cosa | tan por encima de |
| *`facebook/mask2former-swin-tiny-ade-semantic` | *`c8cf1b5e823aee214d937d0d001c1850ba44ef6a` | tan encima; ningún *`model.safetensors` | no admitido: licencia, y no *safetensors |
| *`facebook/mask2former-swin-large-cityscapes-semantic` | *`062c2c0cf95dd6080a50b56ffc1fe2ad2d63513e` | tan encima; *`model.safetensors` 865,916,864 bytes | pendientes en mejores: licencia. La salida semántica sería representable |
| *`facebook/mask2former-swin-large-mapillary-vistas-semantic` | *`4772b6bf101d91f2534c106dc524d906aeb3c68a` | tan encima; 65 clases, *`ignore_index` 65; *`model.safetensors` 865,964,336 bytes | pendientes en mejores: licencia |
| *`facebook/mask2former-swin-tiny-coco-panoptic` | *`df6b1142ff50c3276559d9d78f35f6a579c75a77` | tan encima; 133 clases | no admitidas: licencia, y *panoptic no es representable |
| *`facebook/mask2former-swin-tiny-cityscapes-panoptic` | *`9118379c4bbadaf4ac7aa3607c897dcb9952c890` | tan encima; 19 clases | no admitidas, como la COCO *panoptic uno |

El *dataset plazos del apellido (COCO, *Cityscapes, *ADE20K, *Mapillary *Vistas) no fue *re-leído para
esta reseña: los pesos autorizan ya bloques, y ningún dato-apellido *caveat está grabado para un
punto de asistencia que no es admitido.

Qué cambiaría la decisión es la editora  declarando un *permissive licencia para el *Hub limas en una
revisión inmutable. El caso y las variantes semánticas entonces necesitarían sólo una #motor en el existiendo
*`transformers` *runtime, *`scipy` admitido, y por-entradas de revisión que estatales la tarea: caso
a través del *RF-*DETR-*Seg ruta y semántico a través de *UperNet es, cuya propiedad e ignorar-comportamiento
de #sello ellos la reutilización sin cambios. *Panoptic Además necesita el diseño/de material de la cosa encima.

### Candidatos de detección del Lane

El 2D camino los detectores revisaron para [#1586*](https://github.com/Robomous/VisionSet/issues/1586),
leídos encima 2026-12-07 en las revisiones nombraron. **Ninguno está admitido, ninguno está comisariado y #ninguno barcos
de proveedor del camino**: el *`polyline` geometría, el por-visibilidad de vértice y los cinco exportadores de camino
existen, pero #ninguno respuestas de punto de asistencia revisadas en caminos. Esto es el bloqueador grabado  el asunto deja,
no obra inacabada.

Dos cosas lodeciden. El caminobiensabido los detectores están entrenados encima camino *benchmarks, y el
*benchmark  los plazos son el *`training_data` eje. Y sus puntos de asistencia son un enlace de Paseo del Google  o un
repositorio sin carta de modelo, el cual el *`provenance` y *`integrity` las hachas pueden no leídas.

| Revisión | de candidato leída | Lo que la fuente dice | Resultado |
| --- | --- | --- | --- |
| *`litert-community/Ultra-Fast-Lane-Detection-LiteRT` (*UFLD *ResNet18, *CULane) | *`00279fd6c85a654452754f56021ce336fb70e38f` | *`license: mit`; *`ufld.tflite`, 178 MB; la carta nombra los pesos como *cfzd  *CULane *ResNet18 modelo. *CULane Es [*licence](https://xingangpan.github.io/projects/CULane.html) uso de becas "para propósitosnocomerciales" y te "dices no puede utilizar el *dataset o cualquier obra derivada para propósitos comerciales" | negó: entrenando el dato restringió. El editor es también un convertidor, no los pesos' autor |
| *`mlboydaisuke/Ultra-Fast-Lane-Detection-OpenVINO` | *`29569eb73c104feb88d202b9f5ce56f7aa0a61f6` | *`license: mit`; un *ONNX, *OpenVINO y *NPU conversión del *LiteRT lima encima, *`ufld.onnx` 178,141,391 bytes | negaron, como la lima  deriva de |
| *`Aniket200325/ultrafast_lane_detection_culane_res18` | *`5bc5c10c68448d0e6338e4824c81b5a77238cfee` | *`license: mit`, un *bare *re-cargar de *`culane_res18.pth`, un pepinillo, sin la carta | negó, tan encima; *safetensors-único cargando también rechaza un pepinillo |
| *`cfzd/Ultra-Fast-Lane-Detection`, *TuSimple *ResNet18 | código *`353df107756b8c03c22c27201e33fc63d84ecfe6` | *MIT código; los pesos son un Paseo de Google  y *Baidu enlace en el *README, sin revisión, ningún digerir y ninguna licencia de pesos. El *TuSimple *benchmark repositorio (*`d1f5ef1b6fff78c92c61864abcc07a9714900360`) es apache-2.0 y declara ningún plazo para el dato | no admitido: licencia de pesos, formación-plazos de datos, *provenance y la integridad es desconocida, tan pendiente en mejor, y ningún artefacto clavado existe para poner en un manifestar |
| *`Turoad/CLRNet` | *`7269e9d1c1c650343b6c7febb8e764be538b1aed` | apache-2.0 código; puntos de asistencia para *CULane, *TuSimple y LLAMAS *reachable sólo a través de enlaces externos, sin revisión, ningún digerir y ninguna licencia de pesos;  construye un *CUDA *NMS prórroga de la fuente | no admitida: ningún artefacto clavado, los pesos denomina *unstated, y un compilados *runtime dependencia; su *CULane el punto de asistencia es también restringido por apellido |
| *`8bits-ai/SegFormer-Lane-Marking` | *`99090d96a860bd21a0cc5096c321a039d93b4d7e` | *`license: mit`, ninguna carta; *`config.json` nombres un editor-local *`_name_or_path`; ningún dato de formación, modelo de base o conjunto de #sello es grabó | no admitido: apellido *unrecorded.  Es también un semántico *segmenter, así que  necesitaría un *unspecified máscara-a-*polyline paso |
| *`8bits-ai/YoloV8-Seg-Lane-Markings` | *`6d1909e02609e71cdcb1dca4906403a5374fec2b` | *`license: mit`, ninguna carta; nombrado para *YOLOv8, cuyo *Ultralytics el código y los pesos son *AGPL-3.0; *`best.pt` es un pepinillo | no admitido: base-plazos de modelo y apellido *unrecorded |
| *`kim2548TH/attn-lanenet-lane-segmentation` | *`0513e3f384a1f36b5cd681a0be384e094f7851d4` | *`license: mit`; un 0.9M-parámetro la red hecha de encargo entrenada de tachar encima 650 marcos de una carretera de embalse para un *coursework tarea; entrada 36 por 64; el código es un *bundled *`model.py` | no admitido: una máscaradeclase sola en *thumbnail resolución, una arquitectura hecha de encargo *VisionSet  no corrido, y entrenando dato de un sitio |
| *`Tilak1812/lane-detection-unet-tusimple` | *`40960af3f68c6402b5bbf874cc5119301846778f` | ninguna licencia declaró; un *Keras *U-Neto en *TuSimple en 224 por 224 | no admitido: ninguna licencia |

Qué cambiaría la decisión es un punto de asistencia de camino  publicado en una revisión inmutable, con un
declaró licencia de pesos, entrenado en datos cuyos plazos permiten uso comercial, como un *ONNX o
*safetensors lima un manifiesta puede clavar. Admitiendo un es entonces una #motor más una tarea: *`Task` tiene ningún
miembro de camino y *`TASK_GEOMETRIES` ningún *`polyline` entrada hoy, así que un proveedor añade ambos. Su salida
sería un *`polyline` llevando ninguna visibilidad a no ser que el punto de asistencia lo informa, porque ninguno
revisado .

### Candidatosdedetección de cajas orientadas

Los detectoresdecajas orientadas revisaron para [#1500*](https://github.com/Robomous/VisionSet/issues/1500),
leídos encima 2026-12-07 en las revisiones nombraron. **Ninguno está admitido, ninguno está comisariado y ningún barcodeproveedor
de cajas orientadas**: el *`obb` geometría, el *`Task.OBB` tarea, las herramientas de corrección y el *`dota` y
*`yolo-obb` los formatos existen, pero #ninguno respuestas de punto de asistencia revisadas en orientó cajas. Esto es el bloqueador
grabado  el asunto deja, no obra inacabada.

Tres cosas lodeciden. Los detectores con exactitud real están entrenados en *DOTA o DIOR-*R. *DOTA
los plazos leen "Todas las  imágenes y su asoció anotaciones en *DOTA puede ser utilizado para propósitos académicos
sólo, pero cualquier uso comercial está prohibido" e imaginería de Tierra de Google de nombre, cuyos condiciones de uso propios
aplican ([*DOTA, "Fuente de Imagen y Licencia de Uso"*](https://captain-whu.github.io/DOTA/dataset.html));
DIOR-*R estados ninguna licencia en absoluto. Debajo [la licencia de pesos del editor resuelve dato silencioso
*terms](#the-publishers-weights-licence-settles-silent-data-terms) que sólo sería un *caveat, no
un bloque, si el editor declaró un *permissive licencia para los pesos. Ninguno hizo. Y el *loadable
los artefactos fallan el *`runtime_dependencies`, *`provenance` y *`integrity` hachas: pepinillos, hechos de encargo
*CUDA operadores, o una tercera fiesta  *re-cargar.

| Revisión | de candidato leída | Lo que la fuente dice | Resultado |
| --- | --- | --- | --- |
| *MMRotate *rotated *RTMDet, Orientado *R-CNN (*`open-mmlab/mmrotate`) | *`b030f38909fc431be7ecb90772ac30da9da29bcb`, *archived río arriba, último empujón 2024-09-28 | *README: "Este proyecto está liberado bajo el apache 2.0 licencia", la licencia del repositorio de código; el modelo-pesos de zoológico son enlaces  a *`download.openmmlab.com` sin revisión, digiere o licencia de pesos; entrenado en *DOTA; *rotated los operadores construyen tan hechos de encargo *CUDA prórrogas a través de *`mmcv` | no admitidos: una licencia de código no es una licencia de pesos, ningún artefacto clavado, *DOTA los plazos restringen uso comercial, y un compilado *runtime dependencia |
| *`open-mmlab/mmyolo` *rotated *RTMDet | leído en su *default rama | *GPL-3.0 código, *DOTA-entrenó | negado: *copyleft implementación |
| *Ultralytics *YOLO-*OBB | no leer a fondo | *AGPL-3.0, con una licencia de empresa separada; *DOTA-entrenó | negado: *copyleft, y *DOTA apellido |
| *`PaddlePaddle/PaddleDetection` PP-*YOLOE-*R | *`b25522a0` | apache-2.0 código; *`.pdparams` en *`paddledet.bj.bcebos.com` sin licencia, revisión o digerir; *DOTA-*v1.0 sólo; *Paddle *runtime | no admitido: licencia de pesos, integridad y formación-plazos de datos, y un *runtime *VisionSet no lleva |
| *`dl4eo/oriented-det-pretrained` | *`f91f012e404ef862edc2687f7375f455eb27dff7` | *Hub *`license: apache-2.0`; *`.pth` pepinillos de *MMRotate  *DOTA y *HRSC2016 puntos de asistencia, *re-cargados por una fiesta otro que sus autores | no admitidos: una tercera fiesta  *re-cargar estados una licencia no concedió, y un pepinillo está rechazado |
| *`RicePasteM/RT-DETR-OBB` | *`d7d4a6b9c29d481814e214d6243236029d742505` | *Hub *`license: apache-2.0` y nada más en la carta; *`.pth` los pepinillos entrenaron en *DOTA-*v1.0 y DIOR-*R; código de modelo hecho de encargo fuera de *`transformers`; ningún repositorio de fuente enlazado funda | no admitido: ningún apellido grabado o fuente, un pepinillo, y un *runtime ninguna #motor aquí carga |
| *`RicePasteM/RiO-DETRv2` | *`5f578f57` | *Hub *`license: apache-2.0`; el código era más tarde *relicensed *AGPL-3.0; *DOTA y DIOR-*R | negó: *copyleft implementación |
| *`LibreYOLO/LibreRTDETRv2l-obb` | *`be3c01be321d9ad9d9d3715ca7b9f78d928c2379` | *Hub *`license: apache-2.0`, *`datasets: DOTA`; el AVISO dice el *dataset "lleva sus plazos propios"; cargas sólo a través de *`libreyolo` | no admitidos: un *re-los pesos del distribuidor, *DOTA apellido, y un *runtime fuera del conjunto de #motor del repositorio |
| *`anan19990108/rtdetrv2-obb-s-diorr-htp` | *`d0b5a602fa30712a25be649c9a00b02aa55d37c4` | *Hub *`license: apache-2.0`; *ONNX Con *`SHA256SUMS`; un afinar de *RT-*DETR-*OBB encima DIOR-*R, cuyos plazos son *unstated | no admitidos: DIOR-*R los plazos desconocidos, tan pendientes en mejores; una #personaje es afina, no los pesos del editor |
| *`LibreYOLO/LibreRFDETRn-obb` | *`98f79153b6fe4b17d997af88729c6f4113d0afd7` | *Hub *`license: cc-by-4.0`, cuya carta propia llama el apache "de base-2.0-compatible"; *self-descrito "*ultra-experimental", "no producción"; 932 imágenes de un *Roboflow usuario  *UAV conjunto de vehículo, seis clases, precisión de validación 0.066; *`.pt` 121,379,158 bytes (*sha256 *`3d259462916d07ec32c0c777eae8f48986497df625e8830070e80ab4fb1bccf2`), *`.onnx` 108,405,888 bytes | no admitidos: CC-POR-4.0 no es en el *permitted lista, así que el eje de pesos es desconocido; el *dataset  origen de imagen es *unverified; el *`.pt` es un pepinillo; la carta *disclaims uso como detector |

*LSKNet, *ReDet, *S2ANet y *PKINet no fue leído en una revisión: su publicó los pesos son
*DOTA-entrenados, así que no fueron grabados como reseña separada. *FAIR1M, *SSDD, *HRSC2016 y
*UCAS-*AOD estuvo comprobado sólo para un *Hub punto de asistencia, y ninguno estuvo encontrado.

Qué cambiaría la decisión es un punto de asistenciadecajas orientadas  publicado por sus autores en una
revisión inmutable, con un declarado *permissive licencia de pesos, entrenado en datos que récords sus
plazos y permite uso comercial o dice nada de entrenó modelos, como *safetensors o *ONNX
lima que carreras en un *runtime una #motor puede cargar sin una prórroga compilada. Admitiendo un es entonces
una #motor más un manifestar: *`Task.OBB` y el *`obb` geometría de propuesta ya existe, así que #ninguno cambios
de contrato compartidos. La #motor  mapa el ángulo del punto de asistencia al *`ObbGeometry` convención
(*radians, *y abajo, el lado de ancho a lo largo de (*cos un, pecado un)) y rechazar un punto de asistencia que informes sólo
cajas horizontales.

#### *ONNX Viabilidad

Grabado para el camino de navegador ([#1587*](https://github.com/Robomous/VisionSet/issues/1587)); ninguna
ejecución de navegador está alegada. De los candidatos, sólo *`LibreRFDETRn-obb` y el DIOR-*R *RT-*DETRv2
afinar publicar *ONNX limas, y ambos son admisión exterior  encima. *RT-*DETR-Exportación de detectores de la moda
sin *deformable o *rotated-ROI operadores, el cual les hace la forma realista para *ONNX
*Runtime. *MMRotate  *rotated ROI-alinear y *rotated *NMS es operadores hechos de encargo y no exporta a
accionario *ONNX. Un punto de asistencia admitido necesitaría una carrera de paridad medida, tan *EfficientSAM-*Ti tenido, antes de que
cualquiera tal reclamación.

### *RF-*DETR *Keypoint Candidato de preestreno

El punto de asistencia revisado para [#1507*](https://github.com/Robomous/VisionSet/issues/1507), leído encima
2026-12-07. **No es admitido, no comisariado, y #ninguno barcos de proveedor.** Dos cosas lobloquean, y la
comparación abajo dice lo que un proveedor habría valido.

| Hallazgo | de cuestión |
| --- | --- |
| Artefacto | *`rf-detr-keypoint-preview-xlarge.pth`, 163,696,618 bytes, *sha256 *`2b70ddf51d2b9e026b340030c7d9bd2cdca2532d081ec16fce8d1695b0ce6d98`, *md5 *`6de511943ee85a547d4c5cb527daf0eb` (el *md5 *`rfdetr` 1.13.0, comete *`db547ad8fcd31b8c08e0422ad289b7e008c33da6`, declara para él). Servido de *`https://repo.roboflow.com/rfdetr/`, un objeto de Almacenamiento de Nube de Google último modificado 2026-05-20 (generación *`1779314862769829`) |
| Revisión | Ninguno.  hay no *Hugging repositorio de Cara: el *`Roboflow` la organización lista *RF-*DETR detección y repositorios de segmentación y no *keypoint un, y el adivinados nombra regreso 401. El *URL sirve cualquier objeto es actual, así que  clava nada, y el río arriba la página dice "*API superficie y pesos de punto de asistencia pueden cambiar antes de la emisión estable". El tercer-fiesta *Hub las copias encontradas (MLX, *ExecuTorch) es otras personas  *re-carga en otro *runtimes, el cual la póliza  no leída como el apache | de licencia de los Pesos de |
| el editor-2.0, declarado por *Roboflow en el *keypoint la mesa de punto de asistencia de la página; el repositorio de código es apache -2.0 en el mismo cometer. Tampoco es el Apellido de |
| pieza desaparecido | La página dice que el preestreno es "*pretrained en el Microsoft COCO *dataset" en un *DINOv2 *backbone, 40.7 #M parámetros, 576 por 576 entrada, 71.8 *keypoint *AP encima COCO *val2017. Ningún *dataset o *pre-entrenando el récord allende aquella frase estuvo encontrado |
| Formato | Un *PyTorch pepinillo. Su *opcodes estuvo leído sin ejecutarlo: ellos remisión sólo *`collections.OrderedDict` y tensor de linterna y almacenamiento *rebuilders, y *`torch.load(weights_only=True)` cargas él (740 tensores debajo uno *`model` tono). No es *safetensors, y la póliza carga *safetensors sólo |
| *Runtime | *`transformers` 5.27.0 (el más nuevo en *PyPI; 5.26.0 está cerrado aquí) ha *`RfDetrForObjectDetection` y *`RfDetrForInstanceSegmentation` y no *keypoint clase. El punto de asistencia  *keypoint jefa, el *keypoint consulta *initialisers, el *encoder-salida *keypoint *embeddings y el descodificador  *keypoint #puesto *embeddings (por ejemplo *`transformer.keypoint_query_initializer.*`, *`keypoint_head.keypoint_proj.*`, *`keypoint_embed.layers.*`) tiene no *counterpart allí. El código único que carreras  es el *`rfdetr` envase (1.13.0, liberó 2026-12-04, según *`supervision`, *`pydantic`, *`pyDeprecate` y otros junto a *`torch`), el cual no es una dependencia de *VisionSet |

**Por qué no es integrado.** La admisión es por revisión exacta, y este artefacto tiene ninguno: un pepinillo en
un *mutable *URL con un *md5 no puede ser clavado por un manifestar es *sha256 y *Hub revisión, y *re-*hosting una
copia convertida haría *Robomous el editor de un preestreno que *Roboflow dice puede cambiar. Corriéndolo
 también necesitaría cualquiera un puerto del *keypoint descodificador a las #motor de Transformadores o un nuevos
*runtime dependencia en *`rfdetr`, y tampoco sigue de la póliza de existir. Una dependencia añadió sólo para
hacer una carrera de preestreno es lo que  la póliza está significada para impedir. Nada aquí debilita una puerta. Qué cambiaría la respuesta es una
editora -*hosted, *revisioned *safetensors punto de asistencia con un *`transformers` *keypoint clase, o la emisión estable del
editor.

**Qué está anunciado.** Nada. El catalogar ofrece no *RF-*DETR *keypoint o persona-entrada de cajas, ningún
*`pose` oferta de *RF-*DETR, y el *multi-la tarea cataloga es sin cambios: *RF-*DETR la detección contesta una lista
de clase de la COCO en cajas, *RF-*DETR-*Seg en máscaras. La detección de existir y #motor de segmentación son
*untouched.

**Qué el punto de asistencia , medido fuera del repositorio.** Corrido con *`rfdetr` 1.13.0 y
*`torch` 2.15.0+*cu132 en un *throwaway directorio, nunca añadido al *lockfile, en un *i7-12700*K y un
*RTX 5070 *Ti, encima dos 760 por 428 cuadros de personas en un puente (el río arriba las imágenes
de muestra propia del proyecto, no cometidos aquí). Ambos dan la misma forma de respuesta:

- **COCO-17, persona sólo.** *`num_keypoints_per_class` Es *`[0, 17]` y, en un 0.01 umbral, todo 94
  y 100 detecciones son clase  1 (persona): no otra COCO clase es nunca *emitted con juntas. La salida es
  una  *`(17, 2)` variedad de puntosdepíxel nativo por persona, en el orden de junta de la COCO, con un por-caja
  de persona y marcador.
- **Cajas.** Utilizable. Contra *`Roboflow/rf-detr-seg-large` (el *cached las cajas de persona del repositorio en
  umbral 0.3), el más *IoU de las 13 cajas de pose en umbral 0.3 era 0.79 a 0.99 para 12 de ellos
  y 0.58 para el puntuable 0.42.
- **La confianza no es visibilidad.** Cada junta lleva una confianza de modelo (*`keypoint_confidence`,
  0 a 1) y una covarianza;  hay no visible, *occluded o salida ausente, así que un proveedor tendría que dejar
    visibilidad *unset y no derivar él de un umbral.
- **Orientación y coordenadas.** Los puntos vueltos en los píxeles propios del cuadro, *resized internamente a
  576 por 576, así que ningún *inversion queda a la visita.

**Comparación con *RTMPose-*m.** *RTMPose Es [#1602*](https://github.com/Robomous/VisionSet/pull/1602), corrido de su último cometer antes del
 fusionar, *`137fcfdd67a11ffce7ccc65d49019637114ae3e9`, en un separado *worktree; su proveedor, guión
de exportación y manifestar es sin cambios en el código fusionado. Su *ONNX *graph estuvo reconstruido con *`scripts/pose_models/rtmpose/export.py` de *OpenMMLab
*`rtmpose-m_simcc-coco_pt-aic-coco_420e-256x192` punto de asistencia, reproduciendo el manifestar es *sha256
*`1a921cb472a657801d8912931b36bf4e4329431e2c04e108d0c045bc323500ab` exactamente (la copia publicada en
*`models.robomous.ai` regresó 404 que día; encima 2026-12-08  sirvió la lima con HTTP 200, 54,368,104 bytes y el mismo *SHA-256, así que el *hosting el vacío está cerrado).  Corrió a través de
*`RtmPoseEstimator`, con *ONNX *Runtime 1.29.0 en *CPU y 1.32.0 en *CUDA, **dado *RF-*DETR  cajas de persona
como su *ROIs**: las mismas personas por construcción, y *RTMPose  la latencia excluye un detector.

| | *RF-*DETR *Keypoint Preestreno | *RTMPose-*m 256*x192 |
| --- | --- | --- |
| Entrada | 576 por 576, cuadro entero | 192 por 256 cosecha por Pesos |
| de cajas | 163.7 pepinillo de MB, 40.7 #M parámetros, ninguna revisión | 54.4 MB *ONNX, clavado *sha256 |
| Necesidades un detector | ningún, las cajas y las juntas en una pasan | sí |
| *CPU, *median de 10, dos cuadros | 414 y 428 *ms | 41 y 46 *ms |
| *CUDA, *median de 10 | 21.4 y 21.1 *ms (260 cumbre de MB destinada) | 14.0 y 15.7 *ms |
| confianza de | modelo de marcador de Junta por marcador | de modelo de la junta por Visibilidad |
| de junta | ninguno | ninguno |

Acuerdo de pose es la medida de calidad única  aquí: ninguna verdad de tierra existe para estos cuadros, así que
nada abajo es exactitud. El *OKS de *RTMPose  juntas contra *RF-*DETR es, utilizando COCO  *sigmas y
el área de caja, era 0.96 a 0.98 para todo seis personas en el primer cuadro y 0.98, 0.98, 0.91 y 0.86
para cuatro del siete en el segundo. El otro tres (cajas 87 a 156 *px alto, puntuados 0.33 a 0.58)
puntuables 0.44, 0.51 y 0.24, con los desacuerdos de junta más grandes, 0.29 a 0.30 de la diagonal de caja,
en un codo o una muñeca. Cuál del dos es bien en aquellos tres no fue juzgados.

**Decisión.** *RF-*DETR *Keypoint El preestreno es ***unsupported** en esta emisión. COCO-17 pose está servida
por *RTMPose-*m, el cual está admitido; este punto de asistencia puede ser reconsiderado bajo las afecciones encima, con
sus capacidades marcadas experimentales hasta la emisión estable.

### La secuencia que sigue

Siguiendo para [#1585*](https://github.com/Robomous/VisionSet/issues/1585) admite no punto de asistencia nuevo
y cambia ningún veredicto. Detección-carreras de asociación basada en una detectora está existiendo *`detect` oferta
en *`bbox`, así que cada detector admitido encima puede ser utilizado, en la revisión su manifestar alfileres. La
carrera grabada utilizó *`ustc-community/dfine-small-coco`
([*evidence](../../inference.md#real-inference-on-demand)).

El modo de seguir *`mask_propagation` las estancias rechazaron con *`TRACKING_MODE_UNSUPPORTED`: la ruta
de propuesta de la pista llama ninguna sesión de secuencia ([*why](inference.md#video)). *Keyframe Propagación, el cual
, corre encima SAM 2.1 bajo el *runtime admisión abajo.

### SAM 2.1 propagación de máscara

La admisión cubre un punto de asistencia en un *runtime ruta, así que el punto-veredicto puntual en el SAM 2.1
puntos de asistencia no llevaron encima a su ruta de vídeo (*`Sam2VideoModel`, un por-sesión de
inferencia de la secuencia). [#1729*](https://github.com/Robomous/VisionSet/issues/1729) medido que ruta en cada
revisión clavada y lo admitió dónde  pasó. Las hachas de licencia son el punto -entradas puntuales'
(apache-2.0 puntos de asistencia, revisiones mismas, mismos manifiesta); esto añade el *runtime evidencia. Los pares
y su *runtimes es *`SEQUENCE_ADMITTED` en
[*`inference/sam_video.py`](../../../../src/visionset/inference/sam_video.py); cualquiera otro punto de asistencia
no abre ninguna sesión (*`SEQUENCE_SESSION_UNSUPPORTED`), y unos residuos de punto de asistencia admitidos para abrir uno en un
*runtime lo no fue admitido encima.

Cada punto de asistencia en la revisión la mesa de veredicto por encima de alfileres:

| Punto de asistencia | *`cuda` | *`cuda-fp16` | *`cpu` |
| --- | --- | --- | --- |
| *`facebook/sam2.1-hiera-tiny` | admitió | rechazado: la paridad | admitió |
| *`facebook/sam2.1-hiera-small` | admitió | admitió | admitido |
| *`facebook/sam2.1-hiera-base-plus` | admitió | admitió | admitido |
| *`facebook/sam2.1-hiera-large` | admitió | admitió | admitido |

**Cómo  estuvo medido.** *`scripts/verify_real_propagation.py`, encima demanda, nunca en CI, encima
2026-12-12 con *`transformers` 5.26.0 y *`torch` 2.15.0 (*CUDA en un *RTX 5070 *Ti, *CPU en la misma
máquina).  Corre la #motor embarcada en un generado 16-marco, 384 por 288 *fixture (#ninguno medios de comunicación es
comprometidos) en dos escenarios: *moción*, un tachado *ellipse emotivo y creciendo junto a un cariz-parecido
*distractor y un *checkered cuadrado moviendo la otra manera; y **occluder*, igual con un polo gris
los objetos pasan detrás. Tres objetos están sembrados: el *ellipse por su caja encima marco 8 (contestado como
cajas, así que  corre adelante y *backward), la plaza por su máscara encima marco 8, y el *ellipse por su
máscara encima marco 0. Semillas de punto no son separar del puerto. La remisión es *Meta  propio
*`SAM2VideoPredictor` en *`facebookresearch/sam2@2b90b9f5`, cargando el *`.pt` el mismo *Hub la revisión
publica, alimentó los mismos píxeles en *fp32. Un punto de asistencia pasa un *runtime cuando:

- Dos carreras contestan *identically, en ambos escenarios;
- en *moción*, cada objeto  *IoU en contra medias de verdad de la tierra al menos 0.85 sin enmarcar abajo
  0.70;
- la #motor está de acuerdo con la remisión a un malo *IoU de al menos 0.95 por objeto, en ambos
  escenarios, y la semilla de la ruta de vídeo-máscara de marco está de acuerdo con el admitido rutadeimagen sola es
  (*`Sam2Model`, la misma caja, cargado en la precisión de la carrera) a 0.95;
- una visita que para un objeto sembrado en el primer marco después de que tres respuestas para el modelo también:
  uno condicionando adelante y tres siguió, contado en el modelo, no en las respuestas;
- en *CUDA, memoria de aparato dejó después de que cada cual de tres sesiones es igual y más pequeño que los pesos.

**La puerta estuvo revisada una vez, después de la primera carrera, y la revisión está grabada aquí.** Tan primero
escrito, el piso de calidad cubrió el **occluder* escenario también, y todo cuatro puntos de asistencia lo fallaron:
un objeto un lleno-cota *occluder las rupturas está perdida, o siguió sólo en su lado final, del
marco  está partido hasta el fin de la carrera. La implementación de remisión falla *identically
(acuerdo 0.96 a 0.9999 por objeto en aquel escenario), así que el fallo es el modelo  es, no la
integración es. La calidad es por tanto *gated encima *moción*, y el resultado de oclusión está publicado como
limitación, abajo, más que escondido.

| *fp32, *CUDA | base | pequeña | minúscula-más | grande |
| --- | --- | --- | --- | --- |
| Malo *IoU, *moción* (caja en 8 / máscara en 8 / máscara en 0) | 0.968 / 0.999 / 0.997 | 0.981 / 0.999 / 0.998 | 0.978 / 1.000 / 0.999 | 0.972 / 1.000 / 0.999 |
| marco más Bajo *IoU, *moción* | 0.933 | 0.944 | 0.944 | 0.933 |
| acuerdo Malo con la remisión, objeto más bajo, cualquier escenario | 0.993 | 0.994 | 0.996 | 0.989 |
| Semilla-acuerdo de marco con *`Sam2Model` | 0.9996 | 0.9996 | 1.0 | 0.9996 |
| Cumbre memoria de aparato, 16 marcos | 627 *MiB | 655 *MiB | 840 *MiB | 1,487 *MiB |
| Segundos por *carrera* de moción (3 objetos, 16 marcos) | 4.0 | 4.2 | 5.2 | 9.1 |

En *fp16 en *CUDA, pequeño, base-plus y grande pasado cada control con la misma *moción* *IoU al
tercer decimal (marco más bajo 0.933 a 0.944), acuerdo de remisión de al menos 0.991 por objeto,
semilla-acuerdo de marco con *`Sam2Model` en *fp16 de 0.9996, 1.0 y 0.9996, y memoria de aparato de la cumbre de
488, 554 y 871 *MiB; una *carrera* de moción tomó 1.6, 2.0 y 3.1 segundos. El *CUDA las cifras encima son de
la segunda carrera, después del control de parón contó delanteros y la semilla-control de marco corrió en la precisión de
la carrera; la primera carrera está diferida sólo en *timings, por como máximo 0.1 segundos.

En el *CPU, en *fp32, todo cuatro pasó cada control con la misma *moción* *IoU como *CUDA al segundo
decimal, acuerdo de remisión de al menos 0.989 por objeto, y cumbre memoria anfitriona de 2.5 a 3.5 *GiB;
una *carrera* de moción tomó aproximadamente 100 segundos para minúsculos y pequeños, 125 para base-plus y 250 para grande. El
*CPU carrera *predates el control de parón quecuentaadelante, el cual es la #motor   lógica, no el aparato es;
entonces contó respuestas sólo.

**Imágenes reales, no *gated.** El generado *fixture es qué reproduce; imágenes de carretera real estuvo corrida también
, a mano, a través de la misma #motor y la misma remisión: 60 marcos en 5 *fps, 854 por 480, de un
tráfico-clip de cámara que no es en el repositorio (sus marcos estuvieron extraídos a un directorio de arañazo
y eliminó después). Un camión estuvo sembrado por su caja en el primer marco y un coche por su caja en el
último, así que uno corre adelante y uno *backward.  Hay ninguna verdad de tierra, así que esto mide acuerdo, no
exactitud. Cada punto de asistencia contestó *identically dos veces; las cajas estuvieron de acuerdo con que la remisión es a un malo
*IoU de 0.981 (minúsculo), 0.995 (pequeño), 0.986 (base-plus) y 0.993 (grande) para el camión, el cual cada
punto de asistencia continuó todo 60 marcos, y 0.983 a 0.9995 para el coche, el cual los puntos de asistencia llevan atrás sobre su último 8 a
17 marcos. Memoria de aparato de la cumbre en *fp32 era 835, 862, 1,047 y 1,698 *MiB y una carrera tomó 19 a 33
segundos; minúsculo y pequeño en *fp16 dio el mismo acuerdo a tres decimales en 618 y 628 *MiB.

**Presupuesto de memoria.** Los pesos y el estado de seguir son en el aparato; los marcos están descodificados y
*resized en el *CPU sólo cuándo el modelo lee uno, memoria tan anfitriona no crece con la carrera. Uno
boxea semilla encima 300 marcos, el más largos corridos una petición deja, *peaked en *CUDA en 1,978 *MiB para minúsculo y
2,850 *MiB para grande en *fp32 (1,372 y 1,781 *MiB en *fp16), con aproximadamente 2.5 *GiB de memoria anfitriona para el
proceso; siguiendo el estado crece con los marcos una sesión ha seguido, y un objeto está corrido sólo, tan
las semillas añaden tiempo, no memoria. El presupuesto cuenta el modelo de vídeo sólo: una conexión que también contesta
el punto apunta cargas *`Sam2Model` para aquellos por separado, así que un proceso que sirve ambos controles dos copias
de los pesos (149 a 856 *MiB cada cual en *fp32). Después de una sesión el aparato mantiene *`transformers`' #puesto propia-*embedding
*cache, aproximadamente 65 *MiB, acotado y no creciendo.

**Los límites grabaron, no *gated.** En **occluder*, cada punto de asistencia y la remisión pierden el *ellipse
sembrado encima marco 0 de marco 11 (*IoU 0) excepto pequeño, el cual lo mantiene (marco más bajo 0.995), y cada
punto de asistencia sigue sólo el final *sliver de la plaza de marco 13 (*IoU 0.09 encima marco 15).
Sitio un *keyframe después de un *occluder: parones de propagación en el próximos *keyframe. Los objetos corren uno a la vez
, así que un corrido con más de uno objeta, o cuya semilla más temprana no es en el primer marco,
la mayoría de su obra antes de su primera respuesta, y una parón pedida entre las respuestas salva sólo qué queda.

**Bloqueadores para el par rechazado.** *`sam2.1-hiera-tiny` En *fp16 en *CUDA pasado cada control pero
paridad: en **occluder*, encima marco 10,  encuentra el *ellipse sembrado encima marco 0 otra vez (*IoU 0.994 en contra
verdad de tierra) dónde el *fp32 la remisión ha ya lo perdió, y que uno enmarca toma su acuerdo
malo a 0.938, bajo la 0.95 barra. Siendo derecho donde la remisión es mal es todavía una
divergencia la puerta existe para coger, así que el *runtime está rechazado hasta un *re-pases de medida; el mismo
 punto de asistencia en *fp32 está admitido. *MPS Y cada otro *runtime no fue medido y está rechazado.

### Candidatos de profundidad

Los puntos de asistencia de profundidad revisaron para [#1714*](https://github.com/Robomous/VisionSet/issues/1714),
leídos encima 2026-12-10 en las revisiones nombraron. **Uno está admitido y comisarió:
*`google/tipsv2-b14-dpt`**, corrido por el *`tipsv2` #motor; cada otras estancias un escritos-en modelo que nunca
es ofreció *`depth`. Un *`depth` la oferta logra una conexión sólo para una entrada comisariada cuyo
*`CuratedModel.depth` declara la salida *`metric` encima la evidencia leída en su revisión, y cuyo cada
eje de licencia es *permitted; *`relative` y *`inverse` está negado francamente
([el *decision](../decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md#inference-admission-decided-in-1714)).
Una entrada de profundidad es *otherwise aguantado a las reglas encima, una integridad manifiesta incluida.

| Punto de asistencia, Salida | de revisión, como leyó | licencia de Pesos, como Veredicto | leído |
| --- | --- | --- | --- |
| *`google/tipsv2-b14-dpt` *`da81b552538c453432e7a1efea39737c89580424` | métrico: *`config.json` cubos de 0.001 a 10, un *weighted malos de centros de cubo; los metros infirieron del dato de formación, *NYU Profundidad *V2, el cual el apache de | nombres de la carta-2.0, la carta  *metadata y sección de Licencia, en la organización propia de Google | **admitió**, las fuentes y *caveats [*above](#the-sources) |
| *`vinvino02/glpn-nyu` *`cb8ce03174424af9a3315da175ead88667f0578c` | métricos: *`max_depth: 10`, entrenado en *NYU Profundidad *V2 | *`apache-2.0` en la carta, el cual dice el *Hugging equipo de Cara lo escribió, y cada cometer es el suyo; el repositorio propio del primer autor, [*`vinvino02/GLPDepth@a0485283`](https://github.com/vinvino02/GLPDepth/blob/a048528313ecc319ed8a93383273681486be7fbd/README.md), tiene ninguna lima de licencia y estados "Para propósitonocomercial sólo (búsqueda, evaluación etc)", y su *MiT-*b4 *encoder el código es bajo el *NVIDIA Licencia de Código de la Fuente | negó: el editor restringe los pesos a usonocomercial, el cual la etiqueta de carta de una tercera fiesta  no *override |
| *`facebook/dpt-dinov2-small-nyu` *`21a14468819a6aa4a1bbe56d872ba8be23184b0f` | métrico *NYU jefas en *DINOv2 | *`apache-2.0` en la carta, en *Meta  la organización | no comisariada: la revisión publica sólo *`pytorch_model.bin`, el cual *safetensors-único cargando residuos; la medida de base así mismo |
| *`depth-anything/Depth-Anything-V2-Metric-Indoor-Small-hf` *`8078d68a9c75a972131914f6afd0c1723be0da7f` | métrico: *`config.json` declara *`depth_estimation_type: "metric"`, *`max_depth: 20`; afinado en *Hypersim | ninguno: la carta no tiene ninguna licencia *metadata y el repositorio ninguna lima de licencia; esto comete es todavía el repositorio  más tardío, así que ninguna revisión más tardía declara uno | pendiente: el apache-2.0 el *GitHub *README estados para "Profundidad-Cualquier cosa-*V2-Pequeño" y el *`apache-2.0` del *`.pth` repositorio *`Depth-Anything-V2-Metric-Hypersim-Small` (*`3bc65d4e14a6786a61acec16453c50e12bf5f338`) es otro artefacto es, leído en otra revisión |
| *`depth-anything/Depth-Anything-V2-Metric-Outdoor-Small-hf` *`fd2c22027eaf20374204f14099b8341e1925ad39` | métrico: *`max_depth: 80`; afinado en Virtual *KITTI 2 | ninguno, como la entrada interior | no admisible: como la entrada interior, y Virtual *KITTI 2 es debajo CC POR-*NC-*SA 3.0, "propósitosnocomerciales sólo" |
| *`Intel/zoedepth-nyu` *`52ae69caf7896c927909b3ceab4249c235e16dc1` | Métrico: *`config.json` cubos de 0.001 a 10 *m; la carta dice que estima "valores métricos reales"; afinado en *NYU Profundidad *V2 | *MIT, la carta  *metadata | pendiente un *maintainer  gobernante: su relativo *pre-entrenando es *MiDaS  mezcla de hasta 12 *datasets, el cual el *MiDaS *README (*`isl-org/MiDaS@454597711a62eabcbf7d1e89f3fb9f569051ac9b`) lista tan incluyendo "Películas", *ApolloScape y *KITTI. Marcos de película son debajo copyright más que *dataset los plazos silenciosos sobre modelos, así que [la regla *above](#the-publishers-weights-licence-settles-silent-data-terms) no lo resuelve tan escrito. Los pesos son 1.38 *GB (*`model.safetensors`, *sha256 *`b616e347efc30e64822be28d2464c2fcd0b665b5fdbc9a135d53d168c31c77ab`) |
| *`apple/DepthPro-hf` *`de816c8ce7168afcb231f96d501d72b869d0beda` | métricos, con una estimaciónde#periodo focal | *`apple-amlr`, la búsqueda de la manzana-licencia de modelo único | negó: uso-restringido |
| *`depth-anything/DA3METRIC-LARGE` *`4010e39f3634a45bc60553321fb49fb760bd594e` | métrico | *`apache-2.0` en la carta | no comisariada:  corre en el *`depth-anything-3` envase, no *`transformers`, y una dependencia añadida para un punto de asistencia es lo que  la póliza está significada para impedir |

**El punto de asistencia admitido, midió.** Encima 2026-12-10, en un *i7-12700*K *CPU, con *`transformers`
5.26.0 y *`torch` 2.15.0: el manifestar es tres limas estuvieron descargadas a través de
*`visionset inference download` a un vacíos *cache, *`visionset inference check-integrity` emparejados
todo tres, y *`estimate_depth` adosado un mapa a dos fotografías que no es cometido aquí
(COCO *val2017 *`000000039769`, dos gatos en un sofá, 640 por 480; y el *`transformers` documentación
*`room.jpg`, 1500 por 865). Cada píxel era válido, en la verja propia del cuadro, de 0.81 a 2.24 *m y
de 0.97 a 6.23 *m, cada cual con uno *`model_resampled` conversión de la jefa  256 por 256 respuesta;
la biblioteca  propio *`post_process_depth_estimation` dio las mismas gamas. 3.4 a 6.3 *s por cuadro en
el *CPU, carga de modelo incluida. Ninguna verdad de tierra existe para cualquier cuadro, así que estas gamas son
*plausibility, no exactitud: el papel informa un lineal-sonda *NYU *RMSE de 0.374 *m para *B/14, no
esta jefa es.

**Qué la admisión no dice.** La jefa era entrenó *indoors en *NYU Profundidad *V2, así que  contesta
dentro 0.001 a 10 *m cualquier cosa la escena: un cuadro exterior está contestado en aquella gama y es mal.
Un mapa  adosa es la estimación del modelo, nombrado por su fuente *`google/tipsv2-b14-dpt@da81b552...`,
no una medida; [el *decision](../decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md#inference-admission-decided-in-1714)
dice lo que aquel medio para una emisión.

### Candidatos de reconocimiento del texto

Reconocimiento de texto para [#1713*](https://github.com/Robomous/VisionSet/issues/1713) es una tarea definida
con **ningún punto de asistencia admitido**: ninguna entrada está comisariada para él, ninguna #motor embarca aquello lo sirve, y
cada punto de asistencia se queda inutilizable para él. Nada aquí graba un candidato, porque nada ha
sido leído.

*`text_recognize` Es una tarea y una clase puntual de su propio, ofrecido como el *tuple
*`(text_recognize, text_recognize, {bbox, obb, polygon})`. *`text_detect` No es reconocimiento:  encuentra
las regiones nombraron por palabras y lee ninguna serie, así que nunca es *paired con la tarea. Una #motor que declara
la oferta construye un *`TextRecognizer`, el cual contesta regiones cada llevando una transcripción.

Un *`text_recognize` la oferta logra una conexión sólo para una entrada comisariada que partidos su modelo exacto,
revisión y familia, cuyo cada eje de evidencia encima es *permitted, y sólo para una conexión local.
Un *unreviewed, punto de asistencia pendiente o negado, un escrito-en modelo *id y cada *`http` *endpoint estancia
sin él, y mantener cualquiera otra oferta su familia declara. Una entrada por eso necesidades, leídos en su
revisión exacta y no inferido de otro artefacto:

- **Los pesos' licencia** *permitted, y las licencias de su código, modelo de base y entrenando dato;
- **los plazos del dato de formación**: un *recognizer es típicamente entrenado encima escena-texto o conjuntos de documento
  cuyos plazos no son aquellos de los pesos;
- **la integridad de las limas**: medida clavada y *SHA-256 para cada, en un punto de asistencia manifiesta;
- las bibliotecas  corre encima en las versiones clavaron, su *provenance y sus plazos de redistribución.

Qué un *recognizer informes como ilegibles, y el piso de confianza  está aguantado a, está medido por
punto de asistencia y grabado con su admisión; ningún *default está alegado aquí.

### Ligero *promptable alternativas, evaluó

[#1501*](https://github.com/Robomous/VisionSet/issues/1501) pedido si *EfficientSAM-*Ti, *EfficientSAM-*S o
*MobileSAM tendría que unir *SlimSAM y SAM 2.1 minúsculo como *backend punto-proveedores puntuales. **Ninguno estuvo añadido.** Esto es
un resultado de evaluación , no apoyo de inferencia nueva: ningún proveedor, manifiesta o catalogar la entrada cambió. Los
veredictos son en [modelo *admission](#verdicts-recorded-today).

Medido encima 2026-12-07 con *`scripts/benchmark_promptable_candidates.py` (el guión se pone arriba con
clavó clones y *SHA-256-comprobó pesos, y lee *SlimSAM y SAM 2.1 del local *cache). Pitón 3.13.12,
linterna 2.15.0+*cu132, *torchvision 0.29.2, *timm 1.0.31, un *i7-12700*K con 12 hilos de linterna, y un *RTX 4070 como
*`cuda`, todo en *fp32. Uno punto positivo en un 640 *x 480 imagen, 1024 lado largo para cada modelo, *medians de 15
(codifica) y 30 (descodifica) corre después dos tibio-*ups; el anfitrión estuvo compartido (media de carga 7 a 11), y *CPU codifica
*medians repetido dentro aproximadamente 5%. Los candidatos estuvieron corridos del clavados río arriba código
(*`yformer/EfficientSAM@d525f622`, *`ChaoningZhang/MobileSAM@f706ad9c`), el sirvió modelos a través de la misma
regla de selección como *`sam_provider` (más alto pronosticó *IoU de tres).

| | *EfficientSAM-*Ti | *EfficientSAM-*S | *MobileSAM | *SlimSAM-77 | SAM 2.1 minúsculo |
| --- | --- | --- | --- | --- | --- |
| Pesos encima disco | 41.0 MB | 105.7 MB | 40.7 MB | 38.9 MB | 155.9 Parámetros |
| de MB, totales / *encoder | 10.2 M / 6.2 M | 26.4 M / 22.4 M | 10.1 M / 6.1 M | 9.7 M / 5.7 M | 31.4 M / 27.2 M |
| carga Fría, pesos a listos | 0.08 *s | 0.15 *s | 0.13 *s | 0.92 *s | 0.93 *s |
| *CPU codifica, *median | 1141 *ms | 2440 *ms | **429 *ms** | 915 *ms | 749 *ms |
| *CPU descodifica, *median | 20.5 *ms | 19.4 *ms | 19.7 *ms | 20.8 *ms | 19.9 *ms |
| *CPU RSS de cumbre | 1174 MB | 1583 MB | 1195 MB | 2537 MB | 1640 MB |
| *CUDA codifica, *median | 43.7 *ms | 86.4 *ms | **16.3 *ms** | 118.8 *ms | 38.2 *ms |
| *CUDA descodifica, *median | 2.15 *ms | 2.16 *ms | 2.28 *ms | 2.92 *ms | 3.17 *ms |
| *CUDA la cumbre destinó | 469 MB | 931 MB | **297 MB** | 2594 MB | 543 MB |
| conjunto Fácil, malo *IoU (20 imágenes sintéticas) | 0.991 | 0.992 | 0.991 | 0.991 | 0.998 |
| Acuerdo con SAM 2.1 en el *fixture, malo *IoU | 0.996 | 0.997 | 0.996 | 0.997 | *n/un |

*CPU Y *CUDA las máscaras apalabraron dentro 1*e-4 para cada modelo, y las máscaras volvieron en la cota nativa y ancho
para 517 *x 333, 333 *x 517, 512 *x 384 y 384 *x 512 entradas. Un conjunto sintético más duro (desasea, contraste bajo, un
objetodedos tonos *clicked en un parche interior) separa nada útil: el superior-la máscara pronosticada es el parche interior
para cada modelo pero *MobileSAM, mientras el mejor de las tres máscaras puntúa 0.97 a 0.99 para todo cinco, así que
 mide cada modelo  *IoU *ranking más que sus máscaras. Cumbre *CUDA memoria para *SlimSAM y SAM 2.1 partidos el
[grabados *run](../../inference.md#real-inference-on-demand) dentro 9%.

**Constreñimientos puntuales, del código de cada modelo.** *EfficientSAM Toma como máximo seis puntos y silenciosamente cae el
resto. Su #sello 0 no ha aprendido *embedding, así que unas leyes de punto negativas como positivos: en una sonda  movió la
máscara del *clicked objeto (*IoU 0.99) a un segundo un (*IoU 0.49 contra el *clicked objeto). *EfficientSAM
Por tanto nunca declara negativo apunta, como la entrada de navegador  no, y no acepta ninguna máscara puntual.
*MobileSAM Sigue SAM: cualquier número de puntos, etiqueta 0 y 1, cajas y una entrada de máscara. Su pronosticado *IoU puede superar
1 (aproximadamente 1.02), el cual las #motor' existiendo *clamp ya mangos.

**Valor sobre qué barcos.**
- *EfficientSAM-*Ti: Núm.  es más lento que SAM 2.1 minúsculo en ambos aparatos (1141 en contra 749 *ms en un *CPU, 43.7
  en contra 38.2 *ms en *CUDA), no más cuidadosos, y no puede tomar puntos negativos. Sus ventajas, un 3.8*x lima más pequeña y una huella de memoria más baja que SAM 2.1 minúsculo, es pequeño
  próximo a *SlimSAM, el cual es la misma medida  y ya barcos.
- *EfficientSAM-*S: Núm. 2.7*x la medida de *SlimSAM y 2.3 a 3.3*x más lento que SAM 2.1 minúsculo.
- *MobileSAM: Sí encima velocidad y memoria (1.7*x más rápidos que SAM 2.1 minúsculo en un *CPU, 2.3*x en *CUDA, sobre medio el
  *GPU memoria), pero no es elegible, así que no es ofrecido.

**Por qué nada estuvo integrado.** El eje de pesos decide *MobileSAM: su repositorio declara una licencia de código sólo,
y el *Hub las copias de los mismos bytes llevan contradecir etiquetas. *EfficientSAM  los pesos son *permitted por la misma
regla de editor como *SlimSAM es, pero ambos candidatos son pepinillos  cargados por sus autores' envases, el cual el
*safetensors-único *loader residuos, y tampoco tiene un *`transformers` clase (el río arriba peticiones de atracción estuvieron cerradas
*unmerged). Sirviéndoles necesitaría una #motor nueva, un nuevo *runtime dependencia y una excepción a la regla
de cargar, para ningún beneficio (*EfficientSAM) o para un *unlicensed modelo (*MobileSAM). Nada estuvo debilitado para hacer cualquier pase,
y no *CPU o *CUDA la ruta estuvo añadida, tan  hay no ruta de ejecución nueva a evidencia allende las medidas encima.

**No verificado.** *fp16, *`mps`, las cajas y la máscara apunta en los candidatos, calidad en fotografías reales allende el
repositorio *fixture (tres apunta), y el *SA-1*B y SAM-el profesor los denomina (grabado como *caveat, no leído
como beca). El navegador *EfficientSAM-*Ti el veredicto es sin cambios: pendiente hasta su manifestar fuente y el *hosted
el registro manifiesta es *re-apuntado junto.

## El artefacto manifiesta

*`ArtifactManifest` Es una forma para un *Hugging punto de asistencia de Cara y para un *ONNX conversión de
uno.  Es la fuente de estrechamiento  el *tuples nombres de decisión: las ofertas  lista es el único
unos verificados para aquel artefacto exacto.

| Campo | Qué  aguanta | Rechazado cuando |
| --- | --- | --- |
| *`model_id`, *`revision` | La identidad. La revisión de un punto de asistencia es su totalidad comete; un *ONNX el artefacto es es el primer doce *hex dígitos de cada lima  *SHA-256, unido por *`-` - un nombre, mientras restos de integridad en el llenos digiere en *`files` | una rama, una etiqueta, un abreviado o mayúsculo *hash, un final *newline; un *ONNX revisión que no empareja sus limas |
| *`kind` | *`checkpoint` o *`onnx` | - |
| *`source` | Repositorio y cometer los pesos estuvieron publicados en | no una totalidad comete; para un punto de asistencia, un cometer otro que su propio |
| *`files` | Cada lima: ruta relativa (mantenido en *NFC), medida, *SHA-256 | ninguno listó, un digerir desaparecido o *malformed, una ruta que no es su forma normal propia (*`./a`, *`a//b`, un final *`/`), absoluto, huyendo la raíz, o llevando *`\`, *`:` o un carácter de control, o una lima cuyo sufijo, de todas formas, no es *`.safetensors`, *`.onnx`, *`.json`, *`.txt` o *`.model` |
| *`adapter` | nombre de Adaptador y versión de contrato | - |
| *`offers` | El verificado *`(task, prompt)` pares, del *kernel  *`Task` y *`ModelCapability` los vocabularios | vacíos, repetidos, fuera de los vocabularios, o *`depth` |
| *`runtimes` | Donde las ofertas estuvieron verificadas en pesos reales. Vacío es una declaración que ninguna carrera estuvo grabada, nunca leído tan la verificación | repitió |
| *`constraints` | Nombró límites, como *`max_points` | - |
| *`onnx` | *Opset, *dtype, los proveedores de ejecución verificaron, cada *graph  entradas y salidas (nombre, *dtype, forma), y la conversión: lima de punto de asistencia de la fuente, herramienta, versión de herramienta y exportador. Para *EfficientSAM-*Ti la versión de herramienta proviene el informe de complexión local del exportador, el cual no es cometido, así que  está grabado pero no verificable del repositorio | que pierde en un *ONNX artefacto, presente en un punto de asistencia, o un *graph para una lima que no es listó |
| *`evidence` | La evidencia de admisión encima | - |
| *`curated` | Una reclamación que el artefacto puede parecer en una ofrenda comisariada. Requerido, ningún *default | *`true` mientras la admisión derivada es cualquier cosa  pero admitió |

Un punto de asistencia manifiesta lista *safetensors pesos; nada aquello carga el código es nunca listado, el cual
es la misma línea  [el *downloader](inference.md#shared-weights-checks-repair-and-coordination)
sorteos. La lima digiere es sencillo *SHA-256 sobre los bytes de la lima - lo que
*`inference/integrity.py` computa para un *Hub *snapshot - así que un manifestar añade no *cache y ningún
segundo digerir esquema. Un catalogar listas cada identidad de modelo una vez, comparado sin caso
(*`require_distinct_identities`): un punto de asistencia que contesta varias cuestiones es una entrada  con
varias ofertas, nunca una entrada por lista de tarea.

El navegador es manifiesta vivo en
[*`frontend/app/src/data/browserInference/manifests/`](../../../../frontend/app/src/data/browserInference/manifests/)
en esta forma y estos nombres de campo. *`admissionCatalog.ts` Lee la identidad de cada modelo, digiere,
medidas, fuente y *opset de su manifestar más que reafirmarles, y la Pitón *suite
valida cada manifestar lima contra el *kernel modelo, rechaza uno de quién derivó la admisión está
negada, y comprueba que el *TypeScript *`ArtifactManifest` la interfaz declara exactamente el *kernel
nombres de campo. La aplicación deriva el veredicto de cada modelo de navegador de qué su manifestar récords
(*`verdictOf`, el cual la Pitón *suite los controles iguales al *kernel es), residuos para ofrecer un negados uno,
y mantiene un pendiente uno ofrecido para una descarga explícita; las placas de objetivo del Navegador del editor él
*reseña Pendiente* como el diálogo de modelo Nuevo  una entrada de servidor, y dice por qué.

### *Backend El punto de asistencia manifiesta

Un servidor comisariado-punto de asistencia de lado es manifiesta es una lima de dato en
[*`src/visionset/inference/checkpoint_manifests/`](../../../../src/visionset/inference/checkpoint_manifests/), nombrado para
el modelo *id con *`/` como *`--`, en esta forma menos *`evidence`: qué estuvo leído sobre la revisión está
declarada una vez, en la entrada comisariada, y la lima declara lo que la revisión es, byte para byte.
*`inference/manifests.py` Compone el dos al *kernel valor, y sólo para una revisión una
#motor instalada comisaría;  rechaza una lima cuya identidad, *Hub repositorio o adaptador (la entrada
familiar) no es su entrada es, o cuyo *`curated` reclamación la evidencia de la entrada no admite.

Cada cual lista exactamente las limas una carga lee: el *safetensors pesos, *`config.json`, el procesador
y *preprocessor *configs, y el *tokenizer limas donde  hay cualquiera. Un *LFS lima  *SHA-256 y
la medida estuvo leída del *Hub árbol *API en el clavado comete; una lima pequeña  *SHA-256 estuvo computado sobre
sus bytes, *fetched en el cometer, después de comprobarles en contra el cometer es *git *blob *id. Nada está
inferido: una revisión de quién digiere no puede ser leído - SAM 3, cuyo *gated limas' digiere el *Hub
*withholds - tiene ningún manifestar, y su *`integrity` el eje dice por qué. Encima 2026-12-03 tres manifiesta era
también comprobado contra copias ya en un locales *Hub *cache - *SlimSAM y *Grounding totalidad de base del DINO,
*Grounding DINO minúsculo sin sus pesos - y cada lima emparejó; el dos entero unos cargados
off-line de un *cache holding nada pero su manifestar es limas. SAM 2.1 minúsculo estuvo descargado del
 *Hub a través de *`fetch_weights` a un vacío *cache: la medida estuvo citada de su manifestar, exactamente
sus cinco limas llegaron, el control de integridad pasado contra el manifestar y el *snapshot leído
*`available`, y el modelo cargado off-line de él. El pequeño, base-plus y grande manifiesta no
fue ejercitado contra bytes reales. Encima 2026-12-04 el cuatro *RF-*DETR manifiesta era cada descargado
a través de *`visionset inference download` a un vacío *cache: exactamente sus tres limas llegaron,
*`check-integrity` emparejados todo tres, y cada modelo cargado off-line de aquel *cache. El seis
*RF-*DETR-*Seg manifiesta estuvo construido la misma manera y no ha sido todavía ejercitado contra una descarga.
Encima 2026-12-06 el cuatro D-FINO manifiesta era cada descargado a través de *`visionset inference download`
a un vacío *cache por *`scripts/verify_real_inference.py`: exactamente sus tres limas llegaron,
*`check-integrity` emparejados todo tres, y cada modelo cargado off-line de aquel *cache. Encima 2026-12-10 el
*TIPSv2 *DPT manifiesta estuvo descargado la misma manera, a mano, a un vacío *cache: exactamente sus tres
limas llegaron, *`check-integrity` emparejados todo tres, y el modelo cargado off-line de él.

Cada consumidor de las limas de una revisión comisariada lee su manifestar, a través de uno funciona,
*`manifest_for(model_id, revision)`:

| Consumidor | Qué  lee del manifestar |
| --- | --- |
| planificación de Descarga (*`weights.download`) | El *hub  el listado está comprobado contra el manifestar primero - cada cual archiva listado, con el manifestar es medida y un *LFS lima  *SHA-256 - y una contradicción está rechazada antes de que cualquier cosa es *fetched. Entonces exactamente el manifestar es las limas son *fetched (*`allow_patterns`), todavía bajo las exclusiones de pepinillo, y ningún digerir récord está escrito: el manifestar es la valoración |
| de Medida récord (*`weights.measure`, *`download_size`) | El listó medidas, sin la red |
| Off-line *readiness (*`availability.snapshot_inventory`, *`missing_files`) | El listó limas: un *cache aguantándoles todo es disponible, cualquier cosa más  aguanta |
| Integridad comprobando y reparación (*`integrity.verify_snapshot`) | El listado *SHA-256*s, antes de cualquier récord o *Hub Ejecución |
| de listado (*`require_safetensors_snapshot`, llamado por cada #motor antes de que  carga) | El listó limas, como el *safetensors evidencia |

Una revisión sin manifestar - un escrito-en modelo, otra revisión de un comisariado un - mantiene el
*Hub-listando ruta aquellos consumidores hubieron antes. El manifestar añade no *cache, ningún registro y ningún
mecanismo de descarga, e implementa ningún adaptador: *`adapter` nombres la familia de la entrada comisariada, la
#motor que ya lo corre, y un adaptador futuro está nombrado la misma manera  con su versión de
contrato propia.

## Qué lo aplica hoy

Cada regla abajo está aguantada por una prueba, así que un cambio que debilita uno falla una complexión más que una reseña.

| La regla | Aguantada por |
| --- | --- |
| Un eje con nada grabado (*`implementation_license`, *`weights_license`, *`base_model`, *`training_data`, *`runtime_dependencies`, *`redistribution`, *`provenance`, *`integrity`) deja el punto de asistencia pendiente, y un desconocido uno nunca es admitió | *`tests/kernel/test_admission.py`, *parametrized sobre cada axial |
| Uno restringió axial niega y *outranks un desconocido un, *whichever eje  es, *`redistribution` incluido | *`test_one_restricted_axis_denies_and_outranks_unknown` |
| Pesos-evidencia de licencia leída en otra revisión que los pesos' propios es *stale y cuentas como desconocidos | *`test_weights_evidence_read_at_another_revision_is_stale` |
| Una entrada de servidor comisariada está admitida, o no es comisariado; la excepción única es una lista nombrada  de *pre-entradas de póliza, al cual nada está añadido. Un navegador manifiesta nunca es negado, y nunca es admitido mientras su licencia de pesos no es *permitted | *`tests/inference/test_curated_admission.py`, *`test_unverified_browser_weights_are_never_admitted` |
| restos de Integridad en un manifestar: una entrada cuyas limas tienen ninguna medida clavada y *SHA-256 no puede ser admitió | *`test_an_admitted_entry_has_a_manifest_and_integrity_rests_on_it` |
| Un *Hub el punto de asistencia es *fetched y cargado como *safetensors sólo, y un pepinillo-único uno está rechazado antes de que cualquier cosa está descargada; un *ONNX la conversión está aguantada por su clavado manifiesta en cambio | *`tests/inference/test_safetensors_only.py`, *`test_curated_admission.py` |
| *Runtime evidencia de licencia nombra las versiones que está cerrado, así que un golpe de dependencia fuerza un *re-leer | *`test_runtime_licence_evidence_names_the_versions_that_are_locked` |
| Cada admitió la entrada comisariada es [admisión *record](admission-record.md) tiene un manifestar, cada lima clavada por *SHA-256, sólo *`safetensors` o *`onnx` pesos junto a *`json`, *`txt` y *`model` limas de dato, y un no-cero huella de peso; cada cuestión su familia declara es uno su manifestar ofertas, y la lista de nombró las excepciones es vacías y sólo puede encoger; un *runtime sin grabó corrido está declarado como habiendo ninguna evidencia, nunca asumido para pasar. Cada navegador manifiesta tiene un récord por *runtime  graba, aguantado a las mismas limas, formatos y declaró cuestiones. Una memoria de cumbre está declarada sólo dónde una carrera grabada midió él para aquella revisión y *runtime, y cada otro récord dice *`not measured`. El [auditoría *contract](admission-record.md#the-audit-contract) listas cada aserción y las pruebas de negativa detrás él | *`tests/inference/test_admission_records.py` |
| #Ninguno pesos de modelo son *bundled: ninguna lima seguida, ninguna lima un *`frontend/` *npm el envase podría empaquetar, y nada en una rueda tiene un sufijo de punto de asistencia, cualquier cosa el caso del nombre. La lista de sufijo incluye cada formato una descarga *skips como pesos excepto *`.tar`. Las carreras de prueba en cada petición de atracción, antes de que cualquier cosa está construida, tan allí el *npm el control lee sólo lo que unos barcos de envase de su árbol de fuente;  corre otra vez después del *frontend complexión, donde cada envase  *`files` la entrada tiene que existir, así que cada *`dist/` está leído | *`tests/architecture/test_no_bundled_weights.py` y *`tests/packaging/test_wheel.py` (*`WEIGHT_SUFFIXES`) |

El [admisión *record](admission-record.md) listas, por navegador o punto de asistencia comisariados modelo y
*runtime, lo que la evidencia y el manifestar ya estatal;  está derivado, y la evidencia es todavía
almacenada por punto de asistencia. Un manifestar es *`runtimes` dice donde sus ofertas estuvieron verificadas en pesos reales,
y los bytes de peso del récord son el manifestar es listó medidas, no una medida. Su memoria de cumbre es
la cifra  una carrera publicada medida para aquella revisión exacta en un *runtime su manifestar récords un corridos
encima (*`inference/memory_measurements.py`, cada cifra que cita la fila de mesa que estados él), o
*`not measured`; una prueba rechaza una cifra que nombra no tal récord y falla si la fila citada ya no
 lo declara. Ninguna
latencia está grabada en el récord.

**Ningún presupuesto de memoria por punto de asistencia.** Una cumbre medida describe uno grabó corrido; no es un
presupuesto, y nada rechaza una carga o un corrido por adelantado para carencia de memoria. La mayoría de récords dicen
*`not measured`, y bytes de peso dejan fuera de activaciones, los tensores del procesador y el *runtime
propios elevados. Qué existe en cambio:

- **Fallos de asignación están traducidos.** En las #motor de linterna, un fallo mientras cargando o
  corriendo está contestado como *`InferenceOutOfMemory`, con un remedio que dice si anfitrión o memoria
  de aparato corrió fuera, y cualquiera otro fallo está criado como  era. Esto es *`inference/_memory.py`: SAM,
  SAM 2.1 propagación, *Grounding DINO, *RF-*DETR y D-FINO, *SigLIP 2, BÚHO, *UperNet y *TIPSv2 *DPT.
  *RTMPose Carreras en *ONNX *Runtime. Sólo un fallo de asignación mientras corriendo el *graph es
  *`InferenceOutOfMemory`, reconocido de aquel *runtime  mensajes sin decir memoria anfitriona de
  memoria de aparato; un fallo mientras cargando el *graph es *`InferenceConnectionNotRunnable`.
- ***Bounds Por cuenta, no bytes.** El grupo de proveedor compartido mantiene como máximo dos modelos cargados
  (*`inference/cache.py`), y un SAM modelo mantiene ocho imagen *embeddings. El comisariado *SigLIP 2
  *embedder detrás de *dataset *embeddings y *analytics es fuera de aquel grupo:  mantiene un modelo de su propio por
  aparato, junto al dos. *RTMPose Carreras como máximo 16 cosechas de persona por llamada. El *embedder carreras un
  pase de delantero una vez 16 imágenes o 16,000,000 descodificó los píxeles están aguantados, así que una imagen más grande sola está
  aguantada totalidad .
- **El [SAM 2.1 propagación *budget](#sam-21-mask-propagation).**  Es aparato  y la memoria anfitriona
  midió encima grabó carreras, no un control hecho antes de una carrera.
- **El presupuesto de exportación** (*`ExportBudget`: 100,000 limas y 64 *GiB por exportar aquello corre una receta).
  Él *bounds lo que una exportación escribe a disco, no la memoria unos usos de modelo.

## Narrado

- [*inference](inference.md) - Las reglas de comisariar y el compartió controles de pesos.
- [Admisión *record](admission-record.md) - el por-*runtime el récord derivado de la evidencia y el manifestar.
- [Modelo de navegador *licences](../../inference.md#licence-and-integrity-of-the-browser-models).
- [Un modelo está ofrecido como *tuples, nunca tan *sets](../decisions/a-model-is-offered-as-tuples-never-as-sets.md).
- [Los Modelos *page](../../inference.md#the-models-page) - donde un veredicto logra la lista de modelo Nueva: placa, inutilizado cuándo negado, nunca el *default.
