# Barcos de inferencia local por *default y está evaluado antes de que  corre

Estado: **aceptado** ([#1519*](https://github.com/Robomous/VisionSet/issues/1519)). Implementado y
en vigor de 0.2.0. El comportamiento está documentado en [*install](../../install.md) y
[*inference](../../inference.md#running-a-model-here), la mesa de #programa en el
[apoyo *matrix](../../support-matrix.md#local-inference-by-platform), y el mecanismo en
[la inferencia *backend](../backend/inference.md#the-runtime-compatibility-gate).

Esto *supersedes la decisión más temprana que el *runtime para un *`local` la conexión es un optar-en
extra, *`pip install "visionset[local-inference]"`, mantenido fuera de la base instala debido a su
medida. Aquella decisión consta en la inferencia *backend la sección de la página en el opcional *runtime
(ahora reescrito) y en el *`pyproject.toml` comentarios que precedió este cambio. El *`local-inference` el extra
sobrevive sólo como un alias vacío.

## La regla

 Hay **una distribución**, *`visionset`. *`pip install visionset` Y *`uv tool install
visionset` traer la inferencia local *runtime (linterna, *torchvision, transformadores, acelera y
*huggingface_*hub) *wherever un soportado *stack existe, y una máquina sin una coge el producto
de base y una negativa escrita. El producto nunca instala cualquier cosa en *startup, nunca *fetches
pesos implícitamente, y nunca importa el *runtime hasta un modelo local está pedido.

## Qué  decide

- ***Default, por marcador *allowlist.** El *runtime los requisitos están declarados en *`dependencies`
  con marcadores de entorno que *nombre* las #programa  estuvieron medidos encima: *CPython encima Linux
  *x86_64 y *aarch64, Windows *AMD64 y *macOS *arm64. Cada otra máquina un marcador puede nombrar - *macOS *Intel,
  Ventanas *ARM64, *PyPy, otro *CPU arquitecturas - instala el producto de base, porque un marcador que
  excluyó sólo qué está sabido para fallar entregaría un *untested #programa un instalar aquello falla.
  El *allowlist no puede nombrar todo: un marcador ve tampoco *libc ni ancho de puntero ni
  libre-*threading. #Programa que lo empareja pero tener ninguna rueda de linterna en o por encima del piso - *musl
  Linux, *glibc más viejo que 2.28, 32-mordió Pitón encima 64-mordió Ventanas - fallar *`pip install visionset`
  francamente (libre-roscado *CPython  no: el *resolver encuentra una rueda para él) en vez de coger el producto de base. Esto es una consecuencia grabada  de mantener el
  *runtime en *`dependencies`, no un descuido: el único *workaround es un *uv *override aquello saca
  el *runtime envases (ve el instalar guía), y *`pip` tiene ninguno.
- ***`local-inference` Estancias como un alias vacío.** Más viejo *docs, guiones y mensajes de negativa imprimen
  *`visionset[local-inference]`;  mantiene resolver. Nada lo requiere y nada lo lee
  atrás. *MLflow Restos un extra opcional real:  es algo  más los usuarios nunca quieren.
- **La compatibilidad es *`visionset.inference`  trabajo, no el *kernel es.** Un módulo,
  *`visionset/inference/runtime.py`, lee versiones de envase *metadata (nunca por importador),
  construye un *runtime perfil, y respuestas si un modelo, la tarea y el aparato pueden correr. El *kernel
  posee sólo la cinco negativa nueva tipos y sus códigos (junto al existiendo *`LOCAL_INFERENCE_UNAVAILABLE`), tan *kernel la pureza es *untouched y cada
  superficie informa la misma respuesta.
- **La evaluación viene primero.** Una sugerencia, un *pre-trabajo de marcaje, una descarga de pesos y una consulta
  de medida todos comprueban el *runtime *tier (*`require()`), entonces el aparato pedido (*`admit()`), y
  rechazar una revisión sin *safetensors pesos, antes de cualquier descarga, carga o *enqueue. Cada
  negativa es un error escrito  llevando estructuró detalles (#programa, Pitón, versiones, aparatos, modelo, razón,
  alternativas). Una negativa nunca llega de dentro de un trabajador o un pase de delantero.
- **No silencioso *fallback.** Una conexión que nombres *`cuda` o *`mps` en una máquina sin él es
Rechazado como *`INFERENCE_DEVICE_UNAVAILABLE`. El comportamiento más temprano - corriendo en el *CPU e
  informando éxito - escondió una configuraciónlenta, diferente detrás de un resultado que miraba bien.
- **Un *runtime bajo el piso de seguridad está rechazado, no acomodado.** El piso es linterna  2.10
  (2.14.*x Excluido, *GHSA-*v32g-*mr63-3*j83, fijado en 2.15.0) y transformadores 5.17. Él *supersedes la linterna del
  primer borrador 2.6 piso, el cual todavía dejado *CVE-2026-24747 *reachable. Ve abajo.
- **Único *safetensors los pesos están cargados.** Las descargas excluyen pepinillo-basado y otros formatos, cada
  carga pasa *`use_safetensors=True`, y una revisión sin *`model.safetensors` (o índice) está
  rechazado antes de que descarga como *`INFERENCE_SECURITY_RESTRICTED` con *`details.reason`
  *`safetensors_required`. El primer borrador de este cambio no aplicó esto, así que la reclamación de "ningún
  *`torch.load` controles" de ruta de esta versión sólo.

## El legado *runtime estuvo investigado y no es embarcado

Un *Intel *Mac sólo puede coger linterna 2.2.2, la última complexión *PyTorch publicado para él. Un *stack de
linterna 2.2.2, *torchvision 0.17.2, transformadores 4.57.6 y *numpy 1.26.4 estuvo resuelto y
midió:

-  Resuelve encima Pitón 3.11 y 3.12 para *macOS *x86_64 y carreras SAM 1 pases de delantero en el *CPU;
  Pitón 3.13 y más nuevo tener ninguna linterna 2.2.2 rueda, y SAM 3 transformadores de necesidades 5;
- transformadores 4.57.6 él rechaza *`torch.load` encima la linterna más vieja que 2.6;
- *`pip-audit` listas 24 linterna y 9 transformadores entradas aconsejables contra aquellos alfileres, entre ellos
  *CVE-2025-32434 (*`torch.load` ejecuta código incluso con *`weights_only=True`, fijado en linterna 2.6.0)
  y *CVE-2026-24747 (un *`weights_only` *unpickler *bypass, fijado en 2.10.0);
- restringiendo cargas a *safetensors no repara el *runtime: el código vulnerable se queda
  instalado y *reachable;
- no real *Intel el hardware era disponible de validarlo.

Un *runtime con un sabido remoto-código-ruta de ejecución en el modelo que carga, *unvalidated en su hardware
propio, no es una cosa un *default instala tendría que entregar un usuario.  Está reconocido así que una negativa lo
puede nombrar, y rechazado como *`INFERENCE_SECURITY_RESTRICTED`. *Intel *Mac Los usuarios mantienen marcaje manual,
conexiones de HTTP a un modelo sirvieron en otro lugar, y el en-modelo de navegador.

## Qué esto prohíbe

- *re-Añadiendo el *runtime como un optar-en extra, o leyendo el *`local-inference` alias para cualquier cosa;
- un marcador negativo (*`!= 'darwin'`) en sitio del *allowlist;
- linterna importadora, transformadores o su *siblings en nivel de módulo *anywhere, así que las estancias de
  ruta de importación de base luz en una máquina que les tiene y válido encima uno aquello  no;
- descubriendo incompatibilidad después de una descarga, una carga de modelo o un *enqueue, más que antes de que;
- en descenso atrás a otro aparato, o a una precisión más baja, sin la visita que pide;
  *visionset conjuntos *`PYTORCH_ENABLE_MPS_FALLBACK=1` en importar sólo cuándo la variable es *unset
  (*`os.environ.setdefault`). La linterna lo lee una vez, en *`import torch`. Con él, un Metal de operador
  ha no implementó carreras en el *CPU dentro de un corridos que estancias en *`mps`, y la linterna advierte una vez por
  operador; aquello es linterna -operador interno *fallback, no un cambio del aparato. Exportación
  *`PYTORCH_ENABLE_MPS_FALLBACK=0` antes de empezar para hacer tal un operador cria. Seleccionando un
  aparato ausente nunca es reemplazado por el *CPU. Este comportamiento es *unverified encima hardware de
  Silicio de la Manzana;
- estirando una linterna bajo el piso atrás en para ensanchar una #programa, o debilitando la negativa para hacer un
  pase de #programa; reabriendo  significa reabrir esta página;
- poniendo las reglas de compatibilidad en el *kernel, o en una superficie de entrega.

## Qué iría incorrecto sin él

Un optar-en extra hecho el primer fallo un usuario  propio:  instalaron el producto, *clicked
Sugiere, y aprendido de una negativa que la característica  eran ofreció necesitado un más lejano 3 *GB
instala. Un *default instalar sin la evaluación en cambio fallaría dentro de un trabajador, en una #programa
nadie midió, después de los pesos hubieron ya descargó. Y un tranquilo *CPU *fallback hecho un
*mistyped el aparato parece un laborable un. Evaluando primero, por *allowlist, con uno contesta para
cada superficie, mueve cada cual de aquellos fallos delante y lo da un nombre.

## El coste, declaró

El *default instala es grande donde el fardo de ruedas *CUDA: sobre un 3 *GB descarga y 5.5 *GB
instalado encima Linux *x86_64. Las ventanas coge un *CPU-linterna única de *PyPI, y *CUDA allí toma el
*PyTorch índice, el cual un sencillo *`pip install visionset` no selecciona. Un *macOS *arm64 *resolver puede
elegir una linterna más vieja que Linux debido al *macOS objetivo de rueda. Un cambio que nunca carga un
modelo puede *skip el *runtime con *`uv sync --locked` plus *`--no-install-package` para qué el
repositorio  *`sync-without-runtime` listas de acción.

Windows *CUDA es un documentado dos-el paso instala, linterna y *torchvision de un *PyTorch índice y
entonces *VisionSet ([*install](../../install.md#cuda-on-windows)), resolución-comprobado y *unverified encima
hardware. Encima Linux el *CUDA las bibliotecas son *NVIDIA  envases propietarios, instalados por el usuario
propio *pip y nunca *bundled por *VisionSet; un *maintainer tener que *re-leer sus licencias cuándo la
excepción grabada en *`security/exceptions.toml` está renovado
([*licences](../../install.md#licences-of-the-cuda-libraries)).

Los modelos de cable para la inferencia ahora vive en *`server/inference_models.py` (y la página *envelope en
*`server/page.py`), tomando *`server/models.py` de su techo de medida. El paso próximo en aquella
descomposición está moviendo el *pre-modelos de cable de la #sello a *`inference_models.py` cuándo #1490 a #1492
tierra, y convirtiendo *`models.py` a un envase más tarde.
