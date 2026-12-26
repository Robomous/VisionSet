# Escribiendo un proveedor

**Esto no es una prórroga pública *API en esta emisión.** El contrato describió aquí existe de modo que
 las #motor propias de esta distribución corridos encima él - el punto de un *plugin la arquitectura está probada por
utilizarlo antes de que  está publicado - y  puede cambiar en cualquier emisión sin aviso o una ruta
de migración. Nada aquí es estable, y nada aquí se mantiene para fuera-de-uso de árbol todavía.  Está
escrito abajo porque alguien obrando dentro de este repositorio, o *experimenting al lado lo,
necesidades de ser capaces de leer lo que el contrato de hecho es.

**Instalando un proveedor está confiando en su autor con ejecución de código en los trabajadores**, exactamente tan
instalando cualquier *`pip` el envase es. El descubrimiento carga la clase unos nombres de punto de la entrada, en el proceso
de servidor y en cada trabajador de fondo, y lo llama.  hay no *sandbox y allí no va a
ser uno en esta capa: un proveedor que carreras un modelo tiene que ser capaz de correr código arbitrario por
construcción. Instala uno en los mismos plazos  instalas cualquier cosa más de un índice.

## Cerró capacidades, proveedores abiertos

Una capacidad es lo que  una conexión puede ser pedida, y el vocabulario es
[*`ModelCapability`](../../../../src/visionset/kernel/domain/offers.py) - *`point_suggest` y
*`text_detect` hoy. **Un proveedor puede servir una capacidad y nunca puede presentar uno.** Cada
miembro existe porque una superficie *renders lo, así que una capacidad nada puede dibujar sería una
conexión que declara una capacidad ninguna visita podría utilizar.

Qué un proveedor añade es una *#motor*: las familias  sirve, los puntos de asistencia  ofrece por nombre,
y el objeto que respuestas una petición. Qué respuesta de familias a una capacidad es por tanto una
hacienda de la instalación más que de esta emisión.

## Los dos protocolos

Ambos vivo en
[*`kernel/ports/provider.py`](../../../../src/visionset/kernel/ports/provider.py) y ambos son
*`@runtime_checkable`, tan las visitas piden con *`isinstance` en un *caso* - *`issubclass` contra un
protocolo con miembros de datos cria.

***`Provider`** Es lo que cada #motor satisface:

| Miembro | Qué  es |
| --- | --- |
| *`provider_id: str` | Lo que la #motor se llama. Distinto de su entrada-nombre de punto, el cual es embalaje  *metadata: dos series, y sólo esto uno es el contrato  |
| *`families: Mapping[str, ServedFamily]` | Qué *`model_type` valores esta #motor sirve, y para cada las cuestiones  contesta, como ofrece |
| *`curated: tuple[CuratedModel, ...]` | los puntos de asistencia ofrecieron por nombre. Vacío es legítimo - una #motor que corre cualquier cosa  está señalado en comisaría nada |
| *`build(connection, *, family, workspace_root) -> Runner` | La cosa que contestará para esta conexión |

*`families` Es un mapeo y no un conjunto, y aquello es el entero *derivation garantía: una familia
adquiere un adaptador y su declaró las ofertas en una editan. Declarándoles por separado es cómo una
familia viene para correr bien mientras cada cliente que filtra en el *declaration las parones que ofrecen él - o
lo ofrece clases la respuesta nunca puede ser escrita a.

### Declarando ofertas

Un *`ServedFamily` es un no-vacío *tuple de **ofertas**, cada cual uno indivisible
[*`ServedCapability`](../../../../src/visionset/kernel/domain/offers.py):

```text
ServedCapability(task, prompt, produces, modality="image")
```

*`task` Es un *`Task` (*`detect`, *`segment`, *`obb`, *`pose`, *`classify`, *`semantic`, *`text_recognize`), *`prompt` es un
*`ModelCapability`, y *`produces` es el conjuntonovacío de *`GeometryType` formas *que* respuestas
de oferta en. Los conjuntos nunca cruzan la frontera de una oferta: un familiar contestando cajas para las palabras y las máscaras para
un punto declara dos ofertas, y nada nunca pares las palabras de uno con las máscaras del otro.
La regla está resuelta en
[un modelo está ofrecido como *tuples, nunca tan *sets](../decisions/a-model-is-offered-as-tuples-never-as-sets.md).

Una oferta existe sólo dónde el *kernel  pares de mesa de la tarea su tarea y formas:

| Respuesta | de mayo de la tarea en |
| --- | --- |
| *`detect` | *`bbox` |
| *`segment` | *`polygon`, *`mask` |
| *`obb` | *`obb` |
| *`pose` | *`keypoints` |
| *`classify` | *`classification_tag` |
| *`semantic` | *`mask` |
| *`text_recognize` | *`bbox`, *`obb`, *`polygon` |

*`depth` Es en *`RASTER_TASKS` en cambio: su oferta no produce ninguna forma y está pedido con
*`unprompted`, y un edificio de #motor uno regresa un *`DepthEstimator`. Declarando no es bastante para
ser ofrecido lo; una conexión coge el *`depth` oferta sólo para un punto de asistencia comisariado admitió tan métrico
([*`offers_for`](../decisions/a-depth-map-is-a-per-asset-raster-not-an-annotation.md#inference-admission-decided-in-1714)).
*`text_recognize` Es el la tarea pedida con el *`text_recognize` puntual, y que puntual es pidió
no otra tarea: *`text_detect` encuentra regiones y lee ninguna serie, así que nunca contesta reconocimiento. Un
edificio de #motor uno regresa un *`TextRecognizer`, y una conexión coge la oferta  sólo para un punto de asistencia
comisariado admitió encima evidencia ([*`recognition_admission_of`](model-admission.md#text-recognition-candidates));
ninguna #motor embarca uno.
Cualquier tarea en tampoco la mesa está rechazada en construcción, como es una forma fuera de la fila de la tarea, un
vacío *`produces` para cualquier otra tarea, cualquier modalidad pero *`image`, y dos ofertas de uno familiar
compartiendo un *`(task, prompt)` par - fusionar sus formas en cambio. Las ofertas están mantenidas en uno orden canónico, así que dos
#motor que declaran las mismas ofertas en un orden diferente declaran la misma familia.

*`ServedFamily` Mantiene dos leído-legado **único *accessors** para el código escrito antes de ofertas:
*`capability` es el puntual de un solo-familia puntual y cria *`ValueError` para un familiar pedido
con varios, y *`produces` es la unión de las formas de cada oferta. Tampoco puede ser *paired con el
otro o con *`prompts` - aquello es las ofertas de producto de la cruz  existir para rechazar. Leído *`offers` y
*`prompts`.

**El solo-puntual *declaration las estancias válidas.** *`ServedFamily(capability=..., produces=...)` Es
lo que cada #motor escribió antes de las ofertas existieron, y está adaptado encima construcción más que
emigró: *`produces` es *partitioned por tarea - *`bbox` a *`detect`; *`polygon` y *`mask` a
*`segment`; *`obb`, *`keypoints` y *`classification_tag` a su tarea propia - todo debajo el
puntual. Nada está añadido y nada perdió, tan *`{bbox, polygon}` acaece uno *`detect` y uno
*`segment` oferta. Una forma #ninguno respuestas de tarea en (*`polyline`, *`cuboid_3d`, *`polyline_3d`) falla el
*declaration más que ser caído, así que el adaptador es *lossless sólo para las formas algunas respuestas
de tarea en. Un *plugin cuyo *declaration falla mientras  carga es *skipped por descubrimiento con la
razón, como un *plugin clavado a otro *VisionSet; cada otra #motor cargas quietas.  Hay ningún golpe de versión del contrato: el cambio es aditivo
y vuestro *`visionset` alfiler de requisito queda el mecanismo de compatibilidad.

Qué barcos hoy, como ofertas:

| Familias | de #motor | Ofrece |
| --- | --- | --- |
| *`sam` | *`sam`, *`sam2`, *`sam2_video` | *`(segment, point_suggest, {polygon})`, *`(segment, box_suggest, {polygon})`, *`(detect, point_suggest, {bbox})` |
| *`sam` | *`sam3_video` | *`(segment, point_suggest, {polygon})`, *`(detect, point_suggest, {bbox})` |
| *`grounding-dino` | *`grounding-dino`, *`mm-grounding-dino` | *`(detect, text_detect, {bbox})` |
| *`rf-detr` | *`rf_detr` | *`(detect, class_list, {bbox})` |
| *`rf-detr` | *`rf_detr.RfDetrForInstanceSegmentation` | *`(segment, class_list, {mask})` |
| *`dfine` | *`d_fine` | *`(detect, class_list, {bbox})` |
| *`siglip` | *`siglip` | *`(classify, text_detect, {classification_tag})` |
| *`owl` | *`owlv2`, *`owlvit` | *`(detect, text_detect, {bbox})` |
| *`upernet` | *`upernet.UperNetForSemanticSegmentation` | *`(semantic, class_list, {mask})` |
| *`rtmpose` | *`rtmpose` | *`(pose, box_suggest, {keypoints})` |
| *`tipsv2` | *`tipsv2_dpt` | *`(depth, unprompted)`, ninguna forma; ofrecido sólo al punto de asistencia admitido |
| *`stub` | *`visionset_stub` | *`(segment, point_suggest, {polygon})`, *`(segment, box_suggest, {polygon})`, *`(detect, point_suggest, {bbox})` |
| *`stub` | *`visionset_stub_multi` | *`(classify, unprompted, {classification_tag})`, *`(detect, class_list, {bbox})`, *`(segment, point_suggest, {polygon})` |
| *`stub` | *`visionset_stub_text` | *`(detect, text_detect, {bbox})` |
| *`http` | *`point_suggest` | *`(detect, point_suggest, {bbox})`, *`(segment, point_suggest, {polygon})` |
| *`http` | *`text_detect` | *`(detect, text_detect, {bbox})`, *`(segment, text_detect, {polygon})` |
| *`http` | una oferta negociada puesta | cualquier cosa el *endpoint declarado debajo uno puntual, dentro lo que aquel puntual puede entregar |

Un punto-apuntado *`detect` la oferta es la caja  alrededor de la máscara el clic seleccionado - la misma respuesta
*`masks.py` siempre ha girado a cualquier forma.

Qué ofertas contestan una cuestión es
[*`compatible_offers`](../../../../src/visionset/kernel/domain/compatibility.py) y nada más:
unos partidos de oferta cuándo cada axiales los nombres de cuestión lo *empareja*, y  comparte una forma con las geometrías de la
cuestión. Cada lista de tarea, forma y lista puntuales listan unos espectáculos de superficie es una proyección
de aquella relación - *`capabilities_of`, *`produces_of` y el cable  *`offers` leído lo, nunca reconstruyen
 él de dos conjuntos.

*`build` Está dicho qué familia  resolvió a más que laborable lo fuera. Más de una
arquitectura puede contestar la misma clase puntual mientras cargando a través de clases diferentes, y una
conexión  no siempre lleva el familiar -  está declarado por el *snapshot encima disco. ***`build`
Carga nada**: los pesos cargan perezosamente dentro de qué  regresa, así que una visita puede construir uno para descubrir
 si una conexión *podría* correr. Qué vuelve satisface el portuario cada oferta  puntual
implica - *`point_suggest` un
[*`PointSegmenter`](../../../../src/visionset/kernel/ports/point_segmenter.py), *`text_detect` un
[*`ModelProvider`](../../../../src/visionset/kernel/ports/model_provider.py), un *`pose` oferta un
[*`KeypointEstimator`](../../../../src/visionset/kernel/ports/keypoint_estimator.py) - así que una ofrenda familiar
tanto apunta complexiones un corredor que satisface ambos puertos, y contesta cada cual apunta sólo en las formas
de las ofertas pidieron que manera.

Un corredor también puede satisfacer
[*`SequenceSegmenter`](../../../../src/visionset/kernel/ports/sequence_segmenter.py):  abre una
sesión acotada encima las ocurrencias de marco de una fuente, lleva caja o semillas de máscara de revisó
marcos a través de ellos, y cede uno *`OccurrencePrediction` por marco en orden de #puesto. Ninguna oferta
lo declara; una visita negocia él con *`isinstance` a través de *`require_sequence_segmenter`, y un
corredor sin él está rechazado con *`SEQUENCE_SESSION_UNSUPPORTED`. Una sesión aguanta nada hasta que
introducido, libera todo cuando su *`with` fines de bloque en cualquier ruta, toma un hilo-seguro
cooperativo *`cancel()` y un *`reset()`, y escribe nada. El contrato lleno es en
[Una sesión de secuencia lleva revisó semillas a través de *frames](inference.md#a-sequence-session-carries-reviewed-seeds-through-frames);
satisfaciendo el puerto no admite un modelo a la ruta.

***`WeightsSource`** Es opcional, y una #motor cuyas carreras de modelo a algún lugar más sencillamente no es uno:

| Método | Qué  es |
| --- | --- |
| *`price(model_id, model_revision) -> DownloadSize` | Lo que *fetching que *snapshot costaría, antes de que cualquiera *fetches lo. Descarga nada |
| *`family_of(connection) -> str` | El familiar el descargado *snapshot declara, o *`""` si no puede decir. Leído de la fuente  propio local *cache, nunca de una red |
| *`fetch(connection, *, on_bytes=None) -> Path \| None` | Puesto los pesos en la fuente  propio *cache y decir donde  aterrizaron; *`None` para una fuente que mantiene nada en este disco. La fuente posee donde sus pesos vivos, nunca un *workspace: el embarcado *Hugging fuente de Cara utiliza el usuario  *Hub *cache, y un clavado *ONNX conversión (*`rtmpose`) está mantenido junto a él, bajo *`artifacts/<model>/<revision>/` del por-usuario *metadata directorio |

Tres métodos en un segundo protocolo más que tres más en el primero, porque un *hosted la #motor
tiene nada a *fetch, precio o leer una familia de, y tres métodos cuya implementación única es
una negativa  es una forma este repositorio ya ha pagado para dos veces.

** Informa y  no récord.** Moviendo una conexión a *`ready`, almacenando el observado familiar
y contando qué llegado toda estancia por encima de esta línea: un número informado por la cosa  describe
no es *checkable.

**El embarcado *hosted la #motor es *`http`**
([*`inference/http_provider.py`](../../../../src/visionset/inference/http_provider.py)).  Sirve
*`point_suggest` y *`text_detect` - su solo-capacidad los nombres familiares *son* los nombres
de capacidad , porque el familiares un *`http` récords de conexión es lo que  su *endpoint declaró. Un *endpoint
contestando
*`{"model_ref", "capability"}` récords que nombre y está adaptado como cualquier solo-puntual *declaration;
uno contestando *`{"model_ref", "offers": [{"task", "prompt", "produces"}, ...]}` récords las ofertas
en uno ortografía canónica (*`detect/text_detect:bbox;segment/text_detect:mask`), el cual la
#motor  *`families` el mapeo lee atrás sin listarlo. Dos límites más lejanos aplican a un
*endpoint, y a no otra #motor:

- **Un puntual por *endpoint, hasta que los clientes leen ofertas.** Una conexión todavía publica
  *`capabilities` y *`produces` junto a *`offers`, y aquellos son uniones : para uno apunta  significan
  exactamente qué ellos siempre significados, y a través de dos  leerían tan pares nadie declaró. Así que un
  *endpoint puede declarar muchos ofrece debajo uno que difiere puntual en tarea o forma - y está
  rechazado si sus ofertas giraron dos. Los impulsos de regla cuándo los clientes leen *`offers`; las
  familias propias de una #motor son no afectadas.
- **Único lo que una respuesta puede acaecer aquí.** Un punto está contestado con una máscara estos turnos de complexión a
  un esbozo o su caja, así que un *`point_suggest` la oferta es *`(detect, {bbox})` o
  *`(segment, {polygon})`. Las palabras están contestadas en la geometría del ámbito *JSON, así que un *`text_detect`
  la oferta es *`(detect, {bbox})`, *`(segment, {polygon, mask})` o *`(obb, {obb})`. Cualquier cosa más -
  *keypoints y las etiquetas necesitan *schema estructura un *endpoint no puede ver - está rechazado.

Una tarea desconocida, puntual, forma, emparejamiento, par duplicado, ofertas a través de dos apunta, una oferta
fuera de aquellos, o un *`capability` enviado junto a ofertas que no incluye  ** falla cerrado**: el
*endpoint está rechazado con *`InferenceEndpointUnavailable` nombrando qué era mal, y nada está
grabado. Las ofertas idénticas a un solos-capacidad récord familiar que familiar  nombre.

***Strictness Sigue el *declaration.** Un corredor para un *endpoint aquello declaró las ofertas rechaza una
respuesta en una forma su *`text_detect` las ofertas no nombraron. Un solo-*`capability` *endpoint  pase
de regiones a través de tan siempre hicieron, y uno cuya forma la carrera no puede escribir está caído y contado
(*`incompatible_geometry`) por el *pre-etiquetar corrido, nunca fallando la llamada.  Declara no
*`WeightsSource`, y construye un corredor que habla el *endpoint contrato en
[*`docs/content/inference.md`](../../inference.md#serving-a-model-over-http-the-endpoint-contract).
La #motor comprueba el *endpoint  anfitrión contra la póliza anfitriona en
[*`docs/content/security.md`](../../security.md) cuándo el *endpoint está almacenado y otra vez antes de cada
petición, a través de *`endpoint_host_problem`.
Resolución para un *`http` la conexión lee la fila y nada más: la #motor  grabó (este
un, a no ser que  nombra otro) y el familiar *`test_endpoint` escribió.

## Las negativas provienen un árbol

Cada negativa una #motor cria - de *`build`, de un corredor, de un *`WeightsSource` - tiene que derivar
de *`VisionSetError` en
[*`kernel/errors.py`](../../../../src/visionset/kernel/errors.py). La excepción de
una biblioteca de implementación logrando una superficie es un *stack rastro donde una frase pertenece, en cada uno de las cuatro
superficies inmediatamente.

Un corredor entregó una clase puntual no toma cria *`UnsupportedPrompt` **nombrando qué  apoya
**, y nunca aproxima. Un *resolver que las suposiciones es incorrectas *invisibly: un punto-el
modelo puntual leído como el detector rechaza un clic por decir el texto "de respuestas del modelo apunta", el cual es una
frase segura  aproximadamente algunos otro modelo.

## Registrándolo

Un proveedor está descubierto a través del *`visionset.providers` entrada-grupo de punto, como un exportador es
a través de *`visionset.formats`. El punto de entrada nombra una **clase**, el cual llamadas de descubrimiento sin
riñas:

```toml
[project.entry-points."visionset.providers"]
my-driver = "my_package.provider:MyProvider"

[project]
dependencies = ["visionset>=0.0.1b1"]
```

Todo un proveedor dice aproximadamente él está leído directamente después de aquella llamada, así que  tiene que ser
responsable antes de cualquier conexión existe y sin la inferencia *runtime instalado. Importación vuestra
biblioteca de modelo dentro de una función, nunca en alcance de módulo.

**El *prerelease el piso es obligatorio mientras *VisionSet es *pre-1.0, y cogiéndolo mal parece un
bug en descubrimiento.** La compatibilidad es vuestro propio *`dependencies` alfiler y nada más -  hay ningún
miembro de versión en el contrato - y  está comprobado *antes de* el punto de entrada está cargado, así que una
#motor construida contra un contrato esto construye ya no habla residuos en descubrimiento en vez de
dentro de un pase de delantero. El especificador decide exactamente tan *`pip`  *resolver , el cual es el
punto : un *backstop discrepando con la cosa  recula arriba sería una segunda puerta. La consecuencia
es que un *prerelease clases **antes de** su emisión, así que un quemiranormal *`visionset>=0.0.1`
excluye *`0.0.1b2` - el muy complexión  estás apuntando - y vuestra #motor es *skipped con una
frase que nombra ambas versiones. Escribe *`>=0.0.1b1`.

Una distribución que clava nada es compatible: el silencio no es una negativa, y el en-barco de
#motor del árbol *como* esta distribución y así que requiere nada de él.

Dos más hechos aproximadamente valor de descubrimiento que sabe antes de que  depuras uno:

- **El escáner está mantenido para la vida del proceso.** Una #motor instalada mientras un servidor está corriendo
  no es visto hasta que  retoma. Aquello es un comercio deliberado  - unos costes de escáner aproximadamente 1.3 *ms y un escáner
  con *`load()` aproximadamente 11 *ms, y una #motor  *declaration está leído por fila de conexión.
- **Una familia dos #motor instaladas tanto la reclamación está rechazada, no arbitrados.**  hay no respuesta
  sincera donde la complexión no puede decir cuál lo correría, así que la conexión que necesita  rechaza
  con una frase que nombra ambas #motor y diciéndote a *uninstall un.

## La #motor más pequeña que obras

```python
from collections.abc import Iterator
from pathlib import Path
from typing import Final

from visionset.kernel.domain import (
    AssetSegmentation,
    CuratedModel,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    PointPrompt,
    PredictionRequest,
    ServedCapability,
    ServedFamily,
    Task,
)
from visionset.kernel.errors import UnsupportedPrompt


class MySegmenter:
    """Satisfies `PointSegmenter` structurally."""

    @property
    def model_ref(self) -> str:
        return "my-org/my-model@abc123"

    def segment(self, request: PredictionRequest) -> Iterator[AssetSegmentation]:
        if not isinstance(request.prompt, PointPrompt):
            raise UnsupportedPrompt(
                f"{self.model_ref} answers point prompts; it was asked with "
                f"{request.prompt.kind!r}, which it has no way to interpret"
            )
        ...


class MyProvider:
    provider_id: Final = "my-driver"
    families: Final = {
        "my_model_type": ServedFamily(
            offers=(
                ServedCapability(
                    task=Task.SEGMENT,
                    prompt=ModelCapability.POINT_SUGGEST,
                    produces=frozenset({GeometryType.POLYGON}),
                ),
            )
        )
    }
    curated: Final[tuple[CuratedModel, ...]] = ()

    def build(
        self, connection: InferenceConnection, *, family: str, workspace_root: Path
    ) -> MySegmenter:
        return MySegmenter()
```

*`my_model_type` Es la serie el punto de asistencia  propio *`config.json` declara bajo *`model_type`, leído
literalmente fuera del *snapshot encima disco y nunca resuelto a través de *`transformers` - cuáles sólo pueden
nombrar un tipo se registra, y leería un tercer-familia de fiesta atrás tan *`""`. Aquel literal
leído es exactamente qué deja una #motor de exterior esta distribución sirve un familiar nada aquí ha
oído de.

Dónde uno *`model_type` embarca muchos encabeza que respuesta cuestiones diferentes, una #motor puede servir una
jefa sola como *`<model_type>.<Architecture>`, uniendo el tipo a uno de los nombres el *config listas
bajo *`architectures`. Un *config resuelve a aquella familia cualificada cuándo una #motor instalada sirve
él para exactamente uno de su listó arquitecturas, y al *bare *`model_type` *otherwise. *RF-*DETR Es
el caso hoy: su detector y caso *segmenter ambos declaran *`rf_detr`, tan *`rf_detr` es el
detector y *`rf_detr.RfDetrForInstanceSegmentation` el *segmenter, y una petición de detección
contra un *segmenter está rechazado antes de que cualquier cosa carga. El *`.` está escogido porque un *`http`
oferta-la familia puesta está deletreada con *`:`, *`/` y *`;`.

Una entrada comisariada clava un **40-el carácter comete**, nunca una rama o una etiqueta: un inmutable *snapshot tiene
uno *config, uno familiar y una medida, y una entrada clavó a un puntero emotivo describiría
cualquier cosa lo señalado en último. No lleva ninguna medida de su propio - lo que unos costes de descarga está leído vivos
para el par exacto, al frente de la confirmación.

## *Conformance

[*`tests/inference/test_provider_conformance.py`](../../../../tests/inference/test_provider_conformance.py)
Es uno *parametrised *suite sobre **cualquier está instalado**, nunca sobre una lista de #motor. Las diez
#motor estos barcos de distribución son sus primeros temas  y no es su tema: una promesa hecha en
un portuario *docstring ata nadie hasta que algo lo comprueba encima cada presente de implementación.

Qué  aguanta una #motor a: aquello  satisface *`Provider` bajo *`isinstance`; aquello su
*`provider_id` es no-espacio y único a través del conjunto instalado; aquel *`families` es no-vacío y
cada valor es un *`ServedFamily` cuya cada oferta declara al menos una forma; aquello cada entrada comisariada nombra un
familiar su #motor propia
sirve y está clavado a un cometer; aquello declarando *`WeightsSource` es todo-o-nada y una #motor
que lo declara puede tasar un punto de asistencia  ofrece; aquello qué *`build` los regresos satisface el portuarios
cada cual de sus ofertas' apunta implica; aquello un corredor rechaza un puntual amable ninguno de sus ofertas toma con una
frase que nombra qué  apoya; aquello cada respuesta lleva el *`model_ref` aquello lo produjo;
aquello allí es exactamente uno contesta por objetivo, en el orden pidió, para cada puntual la familia está
ofrecida con; aquello un texto-respuestas de corredor apuntado sólo en una forma sus ofertas de texto declaran - nunca
en una forma sólo su otro producto de ofertas; y que una #motor que declara ningún *`WeightsSource` está construido
contra un *hosted conexión y respuestas quietas una vez por objetivo, en orden - el *suite carreras su contrato
propio-hablando *endpoint para aquel.

El *suite también lleva un *multi-la tarea doble, *`TwoTask` - cajas para palabras, máscaras para un punto - como
la prueba que las ofertas disjuntas nunca combinan: ninguna cruz-cuestión de producto está contestada, y su un
punto de asistencia parece exactamente una vez en cada lista de tarea  está ofrecido para.

El cable  *`offers` el campo es **opcional en el publicado *schema a propósito**: un cliente construido
antes de que  existió, y cada mano-colilla de prueba construida, mantiene validar. El servidor siempre lo envía.

**Corrido lo en contra vuestra #motor propia por instalar vuestra #motor, no por inyectar una falsificación.** El *suite
deriva sus temas de la entrada-grupo de punto, así que una distribución real está elegida arriba
automáticamente y una prueba pliega no es - y una falsificación es la diferencia  entre un *suite aquello es
verde y un *suite aquello significa algo. De un *checkout de este repositorio:

```bash
uv pip install --python .venv -e /path/to/your-driver
uv run --no-sync python -c "from visionset.inference.registry import registered; print(sorted(registered().providers))"
uv run --no-sync pytest tests/inference/test_provider_conformance.py -v
```

La línea media no es opcional. Entrada-señalar *metadata está grabado en instalar tiempo, así que si vuestra
#motor es ausente de aquella lista el *suite recogerá menos temas y pase mientras cobertura
nada  escribiste.

Para volver a un entorno limpio:

```bash
uv pip uninstall your-driver
uv sync --locked
```

Nota la misma trampa en inverso: después de cualquier atracción que cambios *`[project.entry-points]`, el *metadata
en *`.venv` es *stale, *`registered().providers` es *`{}`, cada residuos de conexión, y nada en
los carices de fuente mal. *`uv sync` Lo fija y *`uv run --no-sync` nunca .

## Narrado

[*`inference.md`](inference.md) Es el envase que descubre estos y gira una conexión a un
modelo de correr. [*`formats.md`](formats.md) Es el mismo mecanismo para exportadores, y el precedente
esto uno sigue. [*`docs/content/inference.md`](../../inference.md) Es la superficie un usuario cumple:
conexiones, por qué nada está descargado en vuestro *behalf, y donde tierra de pesos.
