# Escribiendo un *pre-procesando #motor

**Esto no es una prórroga pública *API en esta emisión.** El contrato describió aquí existe de modo que
 las #motor propias de esta distribución corridos encima lo, y  puede cambiar en cualquier emisión sin aviso
o una ruta de migración. Nada aquí es estable, y nada aquí se mantiene para fuera-de-uso de árbol
todavía.  Está escrito abajo porque alguien obrando dentro de este repositorio, o *experimenting
al lado lo, necesidades de ser capaces de leer lo que el contrato de hecho es.

**Instalando una #motor está confiando en su autor con ejecución de código en los trabajadores**, exactamente tan
instalando cualquier *`pip` el envase es. El descubrimiento carga la clase unos nombres de punto de la entrada, en el proceso
de servidor y en cada trabajador de fondo, y lo llama.  hay no *sandbox en esta capa.

## Qué una #motor es, y qué no es

Un [*recipe](../../preprocessing.md) es un valor: como máximo uno *resize el paso seguido por *augmentation
pasos, y un número de variantes por tren-imagen de pliegue. El *kernel posee todo sobre una receta
excepto los píxeles.  Valida la gramática, *hashes el *spec, decide cuál archiva una exportación
escribe, deriva la semilla de cada variante, y mueve cada anotación
([*`kernel/domain/preprocessing_transform.py`](../../../../src/visionset/kernel/domain/preprocessing_transform.py)).
Una #motor es el motor de píxel  para uno amable de paso:  está entregado una imagen   bytes y un paso
y respuestas con el transformó bytes.

**Las #motor hacen píxeles sólo.** Una #motor que movió las anotaciones serían una segunda ortografía  de
aritmética el *kernel ya posee, y las dos ortografías irían a la deriva. Qué mantiene las #sello de
una variante en sus píxeles es que ambos lados leídos la misma aritmética: *`canvas_fit` es el
declaración de donde *letterboxed, llenado o centro-*cropped tierras de contenido, y el por-sorteos de variante provienen el *kernel
semilla *helpers, nunca de la fuente aleatoria propia de una #motor.

## El puerto

[*`PreprocessingDriver`](../../../../src/visionset/kernel/ports/preprocessing.py) Es un
*`@runtime_checkable` protocolo con un miembro de dato y un método, tan las visitas piden con
*`isinstance` en un *caso*:

| Miembro | Qué  es |
| --- | --- |
| *`step_kinds: frozenset[str]` | Qué clases de paso esta #motor aplica - *`{"resize"}`, *`{"augment"}`, o ambos |
| *`apply(step, image, *, seed, variant, draw=None) -> bytes` | los bytes de Una imagen a través de uno da un paso, en la fuente está codificando |

Una #motor también puede declarar *`version: str`. No es un miembro portuario, así que una #motor sin una es
todavía descubrió; cuándo presente, los récords de informe de la exportación él junto al nombre de clase de la #motor, y
un *replay del informe lee un valor diferente como entorno diferente.

*`step` Es un *`ResizeStep` o un *`AugmentStep`, el *kernel  modelos propios, y una #motor lee los campos del
paso para qué para hacer: *`strategy`, *`width`, *`height` y *`pad_value` para un *resize;
*`op` y *`amount` para un *augmentation. *`image` Es los bytes de fuente como la tienda de contenido les
aguanta. *`seed` Es la variante es digerir de *`variant_seed` y *`variant` su índice; variante 0 es
la imagen de base, así que un paso aplicó a él regresa los bytes *untouched aparte de orientación y
*re-codificando, y un *resize lee tampoco riña porque  es determinista.

**Cada sorteo proviene el *kernel  plan.** Para un *augmentation de variante 1 o más tarde el *kernel
pases *`draw`: la entrada del paso en la variante  *`VariantPlan` - un *`HflipDraw`,
*`BrightnessContrastDraw` o *`Rot90Draw` - cuál es el valor  la geometría transforma movida las
#sello por, y una #motor aplica exactamente aquello. Una #motor cuyo *`apply` toma no *`draw` la palabra clave es
todavía llamada, sin él, y entonces tiene que derivar el mismo valor con *`sample_step(step, seed)`,
exportado de *`visionset.kernel.domain`; el *kernel controles la firma la manera  comprueba un
exportador es para *`assignment`. Una #motor que leído la semilla cualquiera otra manera, o dibujó de *anywhere
más, pondría sus píxeles donde la geometría transforma no puso las #sello. El construido-en
*`rot90` contador de turnos-en el sentido de las agujas del reloj porque el *kernel  *`_rotated_once` , y una #motor que aplica
que *op el mosto gira la misma manera. Un preestreno en *`showcase` muestras de modo su plan de
*`SHOWCASE_SEED`, así que los sorteos una #motor está entregada es los pasos en su fuerza declarada, y
las necesidades portuarias ninguna segunda riña para él. Una operación que *`reads_labels`, *`object_safe_crop`,
escoge su sorteo de las #sello de la imagen, el cual una #motor nunca ve: su sorteo sólo puede ser entregado,
y *`sample_step` residuos a muestra uno sin la #sello *snapshot, así que una #motor que toma no
*`draw` no lo puede aplicar.

La gramática de paso está cerrada. Qué clases existen, y qué *augmentation *ops, está decidido por el
*kernel  *`Step` unión, así que una #motor aplica uno de las clases el *kernel ya nombres y no puede
presentar un *`crop`; una #motor que alega un amable el construido-en el par aplica reemplaza él para aquella clase.

## Casos, nunca nombres

El *kernel no puede importar este envase - el contrato de pureza prohíbe *`visionset.preprocessing`
para la razón  prohíbe *`visionset.formats` - tan nunca escanea puntos de entrada y nunca resuelve
un nombre. *`ReleaseService.export(..., drivers=)` Y el preestreno toma un mapeo de dar un paso amable a
caso *de #motor*, y quienquiera compuso la llamada construyó que mapeo.
[*`preprocessing/registry.py`](../../../../src/visionset/preprocessing/registry.py) Es donde las
superficies loconstruyen: *`drivers()` escáners el grupo y tonos qué  encuentra por cada clase de paso la
#motor declara, *`pick()` y *`driver_for()` resolver uno da un paso, y un amable nada aplica está
rechazado con *`PreprocessingDriverNotFound` nombrando qué está instalado. Nada es *cached; una #motor
instalada mientras un servidor está corriendo está visto en la llamada próxima.

## Registrándolo

Una #motor está descubierta a través del *`visionset.preprocessing` entrada-grupo de punto, como un exportador es
a través de *`visionset.formats`. El punto de entrada nombra una **clase**, el cual llamadas de descubrimiento sin
riñas:

```toml
[project.entry-points."visionset.preprocessing"]
my-resize = "my_package.driver:MyResizeDriver"
```

El dos construido-en las #motor registran la misma manera, en este repositorio  propio *`pyproject.toml`:

```toml
[project.entry-points."visionset.preprocessing"]
pillow-resize = "visionset.preprocessing.pillow:PillowResizeDriver"
pillow-augment = "visionset.preprocessing.pillow:PillowAugmentDriver"
```

*`step_kinds` Está leído directamente después de aquella llamada, así que  tiene que ser un atributo de clase  o puesto en un
no-constructor de riña, y  tiene que ser responsable sin la biblioteca de imagen de la #motor cargado.

**La biblioteca de imagen es la #motor   propio.** La almohada es una dependencia  de esta distribución para el
construido-en par en [*`preprocessing/pillow/`](../../../../src/visionset/preprocessing/pillow/) y
está utilizado en ninguna parte más; una #motor de exterior la distribución trae cualquier cosa  descodifica y
codifica con, declarado en su propio *`dependencies`, e importaciones él dentro del módulo que necesidades él
más que en la ruta de importación del punto de entrada. Nada en el *kernel nombres una biblioteca de imagen, el cual
es qué deja una #motor utiliza uno el *kernel nunca ha oído de.

## Qué unas promesas de #motor sobre bytes

El construido-en la promesa del par es el un informe de exportación está escrito en contra: un *JPEG vuelve un
*JPEG en calidad 95 con su *chroma *subsampling mantenido, un *PNG un *lossless *PNG, y cualquiera otro codificando
un *PNG; ningún *metadata viajes. Una #motor de vuestros conjuntos propios su propios codificando póliza, y el lector de
su salida aprende él de los bytes, así que dice qué  es en la #motor  *docstring.

Estabilidad de byte está prometida dentro un entorno sólo. El informe graba *`pillow_version`
porque los píxeles un *resize o unos productos de trucaje dependen en el *codec y *resampling código
que les produjo, y graba la clase de cada #motor y *`version`, así que una #motor que utilizó una
biblioteca diferente puede decir tan a través de su versión propia.

## La #motor más pequeña que obras

```python
from typing import Final

from visionset.kernel.domain import ResizeStep, ResizeStrategy, Step, StepDraw, canvas_fit


class MyResizeDriver:
    """Satisfies `PreprocessingDriver` structurally."""

    step_kinds: Final = frozenset({"resize"})

    def apply(
        self, step: Step, image: bytes, *, seed: bytes, variant: int, draw: StepDraw | None = None
    ) -> bytes:
        if not isinstance(step, ResizeStep):
            raise TypeError(f"{type(self).__name__} applies resize steps, not {step.kind!r}")
        import my_image_library  # the driver's own, loaded on first use

        source = my_image_library.decode(image)
        if step.strategy is ResizeStrategy.STRETCH:
            result = source.resize(step.width, step.height)
        else:
            fit = canvas_fit(
                source.width,
                source.height,
                strategy=step.strategy,
                target_width=step.width,
                target_height=step.height,
            )
            content = source.resize(fit.content_width, fit.content_height)
            result = my_image_library.canvas(step.width, step.height, grey=step.pad_value)
            result.paste(content, at=(fit.offset_x, fit.offset_y))
        return my_image_library.encode(result, like=source)
```

La aritmética de tela es el *kernel es, leído atrás a través de *`canvas_fit` más que *re-derivado, así que
las tierras de contenido exactamente dónde la geometría transforma colocada las anotaciones - un *letterbox o una
cosecha salida en la #motor sería una segunda ortografía  que podría ser a medias un píxel fuera. Un
offset negativo pone parte del contenido de la tela: *pasting  hay el *`fill` y
*`center_crop` cosecha, y una biblioteca cuyo paté  no cosecha de mosto del clip el contenido primero. Un
*augmentation la #motor aplica el *`draw`  está entregado la misma manera  - *`brightness` entonces *`contrast`,
*`quarter_turns` contador-en el sentido de las agujas del reloj, un espejo para cada *`hflip`, los agujeros *`dropout_rects` sitios para
un *`coarse_dropout`, el ruido derivado del sorteo  *`key` y nunca de una fuente aleatoria de su propio,
y para *`translate`, *`zoom`, *`shear`, *`random_crop`, *`random_resized_crop`, *`object_safe_crop` y
*`perspective` el mapa *`spatial_map(draw, width, height)` nombres - su *inverse *resampled a la
tela  nombra, a través de una perspectiva transforma para *`perspective`  *projective mapa, la ventana
de cosecha colocada por *`crop_rect` - y muestras un con
*`sample_step(step, seed)` sólo cuándo llamados sin él. Qué *`(op, version)` pares el construidos-en
la #motor aplica es su *`operations` atributo, aguantado igual al registro  *`drivers` columna por una
prueba.

Cada negativa una #motor cria deriva de *`VisionSetError` en
[*`kernel/errors.py`](../../../../src/visionset/kernel/errors.py); bytes que no descodifica es
*`UnsupportedMedia`. La excepción de una biblioteca de implementación logrando una superficie es un *stack rastro
donde una frase pertenece.

## Admisión

[*`tests/preprocessing/test_driver_registry.py`](../../../../tests/preprocessing/test_driver_registry.py)
Es qué descubrimiento aguanta una #motor a, y lo que una #motor de vuestro propio tiene que pase junto al
construido-en par:

- La clase los nombres de punto de la entrada, llamados sin riñas, satisface *`PreprocessingDriver`
  bajo *`isinstance`. Una clase sin *`step_kinds` está pasado por el portuario y nunca *keyed, sin
   error - el mismo silencio un formato *plugin aquello falla el puerto coge.
- Cada clase de paso en *`step_kinds` es *keyed a la #motor que lo declara, y una #motor que declara
  dos clases parece bajo ambos.
- Un amable nada instalado aplica está rechazado con *`PreprocessingDriverNotFound`, cuyo mensaje
  y *`installed` el atributo nombra las clases que es, o *`none`.
- El *suite afirma el construido-en el par es lo que  respuestas *`resize` y *`augment`, así que una #motor que
  reemplaza uno de ellos falla que aserción por diseño;  es el récord  del cual #motor los
  barcos de distribución para cada clase, y una sustitución cambia que récord.

Corrido lo en contra vuestra #motor propia por instalar la #motor, no por inyectar una falsificación. De un *checkout
de este repositorio:

```bash
uv pip install --python .venv -e /path/to/your-driver
uv run --no-sync python -c "from visionset.preprocessing.registry import drivers; print(sorted(drivers()))"
uv run --no-sync pytest tests/preprocessing -v
```

La línea media no es opcional: entrada-señalar *metadata está grabado en instalar tiempo, y si las clases de vuestra
#motor son ausentes de aquella lista el *suite ejercicios el construidos-en par y nada
 escribiste. Después de cualquier atracción que cambios *`[project.entry-points]`, el *metadata en *`.venv` es *stale en
la misma manera, y *`uv sync` es qué *refreshes lo. Para volver a un entorno limpio:

```bash
uv pip uninstall your-driver
uv sync --locked
```

## Narrado

[*`formats.md`](formats.md) Es el mismo mecanismo para exportadores y el precedente este grupo
sigue; [*`providers.md`](providers.md) es la tercera entrada-grupo de punto, para #motor de modelo.
[*`docs/content/preprocessing.md`](../../preprocessing.md) Es la superficie un usuario cumple: qué una
receta es, cómo las variantes están sembradas, y lo que cada ofertas de superficie.
