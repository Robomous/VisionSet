# Un agente *plugin envuelve el instalado CLI

Estado: **aceptado** ([#1256*](https://github.com/Robomous/VisionSet/issues/1256), la fundación
del agente-*plugin épica [#1255*](https://github.com/Robomous/VisionSet/issues/1255)).

## La regla

**Un agente *plugin es un adaptadordelgado, generado alrededor uno fardo canónico, y el fardo
una cosa: encuentra o provisión un compatible *`visionset` y correr *`visionset mcp` sobre *stdio.**
No añade ninguna herramienta, ninguna regla empresarial y ningún transporte de su propio. Seis consecuencias aguantan juntas:

- **Un *subtree, una dirección.** Todo vive bajo *`agent-plugins/`. Directorios de proveedor
  dependen en *`packages/visionset/`, el cual depende encima nada pero el *`visionset` línea de orden.
  Nada allí importa un *`visionset` módulo de Pitón, y nada bajo *`src/visionset/` refiere a
  *`agent-plugins/`, así que el *kernel-contratos de pureza son *untouched y el *subtree puede ser sacado
  sin tocar la distribución. Estos no son entrada de Pitón-señalar *plugins
  (*`visionset.formats`); la dos acción una palabra y nada más.
- **Un *metadata lima, ninguna mano-versión escrita.** *`agent-plugins/metadata.json` Controles el nombre,
  descripción, licencia, repositorio, editor y gama de compatibilidad. El proveedor manifiesta y
  entradas de mercado están generadas de él y del *repo-arraigar *`VERSION`, el cual se queda el
  sitio único una versión está editada. Un control de drift *re-*renders y falla en cualquier diferencia.
- **Orden de resolución está fijado.** Un operador explícito *override; una instalación de usuario compatible;
  una instalación de proyecto compatible; un *plugin-poseído *cached *runtime; y sólo entonces un *bootstrap
  a un entorno virtual privado, construido de una Pitón local 3.11 o más nuevo con aquel
  entorno  propio *`python -m pip`. Un compatible instala es uno cuyas caídas de versión dentro de la
  gama en *`metadata.json`.
- **El *runtime nunca logra pasado su directorio propio.** No modifica un entorno
  de existir, instala *GPU extras, el uso elevó privilegios, reubicar un entorno virtual
  creado, envía telemetría o servir *MCP *remotely. Vidas estatales en un por-directorio de versión bajo
  el proveedor  *plugin-ubicación de datos, o el directorio de dato del usuario cuándo ninguno está dado; nunca en
  un *workspace y nunca en el instalado *plugin directorio.
- **La postura del servidor es el CLI es.** El lanzador pasa el *workspace a través de y precedencia
  de hojas (*`--workspace`, *`$VISIONSET_WORKSPACE`, más cercano *workspace) a *`visionset mcp`.
   Añade no *`--allow-destructive`; un usuario opta en a través de la misma bandera o variable como sin un
  *plugin.
- **El apoyo está alegado por cliente, de evidencia.** Claude Código y Códice (CLI y local
  *desktop) es los objetivos primarios. *Gemini #Cli es un adaptador generado delgado embarcado como archivo
  de emisión; *Copilot CLI está alegado sólo tan documentado e instalar-verificado, sin adaptador de su
  propio. Cursor y *OpenCode coger un documentado *MCP-único *fallback, nunca una reclamación nativa. Un
Cliente o #programa sin un pasando *conformance la carrera está documentada como *untested.

## Qué  gobierna fuera

- Una segunda implementación de cualquier herramienta, *resolver o *workspace regla dentro de un *plugin.
- Una versión escrita a un manifestar, o un manifestar editado a mano bajo un directorio de proveedor.
- Instalando a, *upgrading o reparando un entorno el *plugin no creó.
- Un lanzador compilado antes de la aproximación portátil más sencilla ha sido asomado no para obrar.
- Generado manifiesta aquello no es validado contra un clavado *schema; un proveedor  *schema emotivo
  es un deliberado *re-vendedor, nunca un silencioso *fetch.
- Embarcando el *maintainer destrezas en *`.agents/skills/` a usuarios. *Workflow Y *setup las destrezas para
  usuarias viven en el fardo y es separado.
- Publicitario un cliente, #programa o característica de proveedor que ninguna prueba ejercitó.

## Por qué

Un *plugin aquello lleva su lógica propia se bifurca el producto: el *MCP contrato, el *workspace reglas y
el seguros *defaults ya tener un dueño, y unos segundos drifts de copia de él silenciosamente. Un *plugin
aquello muta el entorno  encuentra comercia un conveniente instalar para un dato roto-ciencia
*setup. Fijando la dirección y el orden aquí deja el descubrimiento, *bootstrap, lanzador, destrezas
y envases de proveedor ser construidos y revisó independientemente en contra un contrato, y deja la
puerta de emisión dice exactamente qué estuvo probado.

## Resuelto aquí, dejado a obra más tardía

El árbol, el *metadata la fuente y la dirección de dependencia están decididas. La gama de compatibilidad
y las versiones de cliente mínimas están grabadas cuándo los envases de proveedor observan comportamiento real,
y no es adivinado aquí. La serie de editor legal está tomada de envase *metadata
(*`Robomous`) y confirmado antes de que  logra un manifestar. La forma de lanzador está decidida por
su envase de obra propio, y sumisiones de directorio externo son un más tardíos, pasonobloqueador.

## Resuelto por la espiga

Comprobado encima 2026-11-27 con Claude Código 2.1.332 y Códice CLI 0.155.1 encima Linux *x86_64. Una colilla
*plugin con este diseño estuvo instalado a través de las órdenes de mercado propio de cada cliente y
contestó un real *MCP llamada. Dónde esta sección y la regla encima difieren, estos controles de sección.

- **El manifiesta sentar en la raíz de fardo.** Ambos clientes copian un *plugin a su propios *cache y
  carga sólo que copia. Un *symlink dirigiendo fuera de la raíz está caída de la copia, y
  *`claude plugin validate` residuos un *`..` ruta. Un directorio de proveedor por tanto no puede depender en
  un *sibling envase. *`.claude-plugin/plugin.json` Y *`.codex-plugin/plugin.json` está generado
  a *`agent-plugins/packages/visionset/`, el cual es el  *plugin raíz.
  *`agent-plugins/tools/validate_manifests.py` Residuos un *symlink en la raíz, y rechaza cualquier ruta
  una lima generada nombra aquello no existe dentro de la raíz.
- **Un servidor *declaration por cliente.** Claude Código sustituye *`${CLAUDE_PLUGIN_ROOT}` en las riñas de un
  servidor y empieza el servidor en el directorio de proyecto. El códice sustituye no
  variable y resuelve *`cwd` contra su *cached copia de la raíz. El generador escribe
  *`.mcp.json` para Claude Código y *`codex.mcp.json` (con *`cwd: "."`) para Códice. Ningún generado
  *declaration contiene *`--allow-destructive`.
- **El códice empieza el servidor en el *plugin raíz, no el proyecto.** El lanzador no puede tomar
  el *workspace de su directorio laborable allí.
- **Ortografía de versión.** Ambos clientes aceptaron cualquier serie de versión, incluyendo *`0.0.1b4`.
  Manifiesta llevar *`VERSION` en el *frontend envases' *semver ortografía (*`0.0.1-beta.4`). La
  gama de compatibilidad en *`metadata.json` está escrito *`=={VERSION}`, tan por ahora es exactamente la
  versión actual. El generador *renders él a *`runtime/bundle.json`, porque los clientes no
  copian *`metadata.json`, el cual sienta fuera de la raíz.
- ***Schemas.** Tampoco el cliente publica un *schema para las limas este fardo *emits. El Agente
  publicado *Plugins *schema describe una raíz *`plugin.json` que este fardo no escribe. El
  clavado *schemas es por tanto mano-escrito bajo *`agent-plugins/schemas/`, y cada cual uno nombra
  su fuente.
- ***Plugin Dato y *startup.** Claude Código da el servidor *`${CLAUDE_PLUGIN_DATA}`, mientras Códice
  0.155.1 lo da ningún directorio de dato. El códice espera 30 segundos para un servidor por *default y honra
  *`startup_timeout_sec` en el *plugin  *declaration. Claude Código lee *`MCP_TIMEOUT`, el cual los
  conjuntos de usuario.

*`layout` Significa sólo el control de colilla encima pasó. *`launched` Significa *VisionSet él estuvo empezado
a través de aquel cliente por el lanzador y contestó un real *`tools/list` (ve "Resuelto por el
lanzador"). *`installed` Significa que, y también que el *plugin estuvo instalado del mercado
de repositorio y el cliente él hizo un real *`tools/call` contra un provisional *workspace (ve
"Resuelto por los mercados"). *`listed` Significa el cliente instalado el *plugin del
mercado de repositorio o archivo de emisión y ofreció sus destrezas, y nada más estuvo observado.

| Linux | de cliente *x86_64 | Linux *arm64 | *macOS *arm64 | *macOS *x86_64 | Windows *x86_64 |
| --- | --- | --- | --- | --- | --- |
| Claude Código | instalado | *untested | *untested | *untested | *untested |
| Códice CLI | instalado | *untested | *untested | *untested | *untested |
| Códice *desktop | *untested | *untested | *untested | *untested | *untested |
| *Copilot CLI | listó | *untested | *untested | *untested | *untested |
| *VS Código *Copilot | *untested | *untested | *untested | *untested | *untested |
| *Gemini CLI | listó | *untested | *untested | *untested | *untested |
| Cursor, *OpenCode (*MCP-único) | *untested | *untested | *untested | *untested | *untested |

Varias cosas quedan a obra más tardía: el directorio de dato utilizado cuándo un cliente da ninguno, la
versión un *plugin-creado *runtime instala, cómo el lanzador encuentra el proyecto debajo Códice, y
la orden de intérprete en *macOS y Ventanas.

## Resuelto por descubrimiento

[#1257*](https://github.com/Robomous/VisionSet/issues/1257) implementado los primeros cuatro pasos del
 orden de resolución en *`runtime/discover.py`, y sus pruebas de contrato aguantan cada regla abajo.

- **El *override es *`VISIONSET_PLUGIN_EXECUTABLE`**, una ruta absoluta al guión de consola.
  Unas cuentas de valor vacías como *unset.  Está comprobado como cualquier candidato, y cuándo  falla informes
  de descubrimiento por qué y prueba nada más.
- **Un candidato  *tier proviene donde  estuvo encontrado**, nunca de donde un enlace resuelve. Un
  *`PATH` el directorio es un proyecto  un cuándo él mentiras dentro del *checkout o es el directorio de guiones
  de un activo *`VIRTUAL_ENV`, un no-basar *`CONDA_PREFIX` o *`UV_PROJECT_ENVIRONMENT`; cada otro
  absoluto *`PATH` directorio, y el *pipx, *uv herramienta y *`pip --user` ubicaciones, es un usuario un. Un
  usuario instala por tanto gana con un entorno de proyecto primero en *`PATH`. Relativo *`PATH`
  las entradas no son buscadas.
- **El *checkout** es el directorio más cercano por encima del proyecto que aguanta *`.git` (un directorio o un
  *worktree  lima), más el holding más cercano *`pyproject.toml`, *`.venv` o *`venv`, más el
  proyecto él. Un submódulo  *checkout extiende a su *superproject, y un marcador en el
  *filesystem la raíz está ignorada. Para un proyecto bajo el directorio de casa las parones de paseo abajo en casa,
  así que un *dotfiles el repositorio no gira *`~/.local/bin` a un proyecto; un proyecto en en casa es su
  propio *checkout. Las rutas están comparadas sin caso en *macOS y Ventanas.
- **No binario dentro del *checkout está corrido a no ser que las confianzas anfitrionas el proyecto**, cualquier *tier
  encontrado lo: una casa, *pipx o *cache directorio dentro del *checkout es *gated también. El lanzador
  suministra que veredicto. El *override es exime, y un entorno activado fuera del
  *checkout necesidades ninguna confianza.
- **Un candidato está aceptado después de que dos sondas**, *`--version` dentro de la gama y *`mcp --help`
  saliendo 0. Las sondas toman una lista de riña y ninguna concha, cercano *stdin, intérprete
  de gota-*steering variables como *`PYTHONPATH` y *`PYTHONSTARTUP`, captura y salida de tapón, y es asesinado en
  un *timeout, con su grupo de proceso en *POSIX. En Ventanas sólo *`visionset.exe` carreras, un *`.cmd`
  o *`.bat` *shim está rechazado porque  necesita una concha, y un paseo-relativo *`PATH` la entrada no es
  buscada. Cada *skip la razón es *redacted: el directorio de casa de ningún usuario, ningún valor de un secreto-variable
  nombrada, y no *credential en un *URL, encabezamiento, pardevalor clave, bandera o común *token forma.

Límites sabidos. En Ventanas un *timeout mata sólo el proceso de sonda, no sus descendientes. El
lanzador corre una ruta que era *probed momentos antes, y un binarios reemplazados en entre no es
*re-comprobó. El *override está confiado en, así que la obra de lanzador
([#1259*](https://github.com/Robomous/VisionSet/issues/1259)) tiene que confirmar que no anfitrión deja
proyecto-*scoped la configuración pone *`VISIONSET_PLUGIN_EXECUTABLE`.

## Resuelto por *bootstrap

[#1258*](https://github.com/Robomous/VisionSet/issues/1258) implementado el último paso del
orden de resolución en *`runtime/bootstrap.py`. Sus pruebas de contrato aguantan cada regla abajo. Las pruebas
que uso procesos reales, entornos virtuales reales y un reales *pip carrera encima Linux sólo. Ventanas y
*macOS el comportamiento está cubierto por falsificaciones, no por un corridos en cualquier sistema.

- **Donde Vidas estatales.** La raíz de dato es *`VISIONSET_PLUGIN_DATA` (absoluto, o *setup falla),
  más *`CLAUDE_PLUGIN_DATA`, más *`$XDG_DATA_HOME` o *`~/.local/share`, *`~/Library/Application
  Support` en *macOS, o *`%LOCALAPPDATA%` en Ventanas, cada seguidos por *`visionset-agent-plugin`.
  *Setup Residuos una raíz dentro del instalado *plugin. Una raíz nombrada por *`VISIONSET_PLUGIN_DATA`, la elección propia del
  operador, está rechazado dentro del proyecto o su *checkout. *`CLAUDE_PLUGIN_DATA`
  Proviene el anfitrión y vidas bajo el directorio de casa, así que  está rechazado allí sólo cuándo el
  *checkout tampoco es el directorio de casa ni lo contiene. El *OS *default nunca es rechazado para
  aquella razón. Un *`VISIONSET_PLUGIN_DATA` bajo un proyecto en el directorio de casa está rechazado por
  diseño: el operador lo escogió, y él mentiras dentro del proyecto.
  Encima *POSIX lo también rechaza una raíz, o su *`runtimes`, *`locks` o *`logs` directorio, que
  otro usuario posee, que cada usuario puede escribir, o que un grupo otro que el
  grupo primario del usuario puede escribir. Fallando para crear o escribir cualquiera de ellos es un *`BAD_DATA_DIR` error, nunca una excepción
  cruda.
- **Generaciones.** El tono de base es *`<version>-py<MAJOR><MINOR>-<tag>`, donde la etiqueta *hashes la ruta real del
  intérprete, implementación y #programa. *Runtimes Vivo en *`runtimes/<base>-r<n>/`.
  Uno cierra (*`locks/<base>.lock`, abierto sin siguiente un *symlink) y un registro
  (*`logs/<base>.log`, modo 0600) sirve cada generación, exterior todo de ellos. Un nuevo *plugin
  la versión coge una base nueva  y nunca modifica un más viejo un.
- **Cuál intérprete.** El intérprete que corre el *bootstrap viene primero, entonces *`python3.14`
  abajo a *`python3.11`, *`python3` y *`python` en *`PATH`. En Ventanas el orden es *`py -3.14` abajo
  a *`py -3.11`, entonces *`python.exe`. Cada candidato es *probed con *`-c`, así que un alias de Tienda del Microsoft
  que instala nada falla la sonda mientras una Pitón de Tienda laborable está utilizada. Un intérprete necesita
  3.11 o más nuevo con ambos *`venv` y *`ensurepip`. Cuándo ninguno capacita, el fallo dice cuál de
  estos faltó. Un intérprete encontrado en *`PATH` dentro del proyecto  *checkout (por
  la definición del descubrimiento, así que un proyecto en en casa hace en casa su *checkout) no es correr a no ser que las
  confianzas anfitrionas el proyecto. El intérprete que corre el *bootstrap es exime.
- **Una complexión a la vez, publicado último.** Un exclusivo *OS cerradura de lima (*`flock`, o no-bloqueador
*`msvcrt` El byte que cierra en Ventanas) está aguantado con una espera acotada de 2400 *s por *default, el cual es
  más largo que una complexión entera. Publicó las generaciones están comprobadas antes de la cerradura y otra vez después de que
  lo, así que un camarero que llega durante un instalar reutilizaciones el resultado. Una generación está creada en
  su ruta final, y su *`.owner` el marcador está escrito a una lima provisional y rebautizado a sitio.
  *`ready.json` Récords el pariente de ruta del guión de consola a la generación, así que la misma
  generación es *reused cuándo la raíz de dato está lograda a través de un *symlink u otra ortografía.
   Está escenificado, leído atrás y rebautizado a sitio, y sólo después de *`pip --version` obras y las dos sondas del descubrimiento de pases
  de guión de consola. Dos procesos que empiezan juntos instala una vez.
- **La reutilización prueba el *runtime obras.** *pip Escribe el *venv la ruta absoluta del intérprete al
  guión de consola, como *`#!` línea o como *`/bin/sh` lanzador, el cual *pip usos cuándo la ruta tiene
  espacios (la ruta es citada) o haría el *`#!` la línea más larga que 127 bytes (no puede ser citado
  ). Ambas formas de lanzador están leídas. Aquel lanzador entrega la ruta a la concha, así que una
  ruta de generación que lo necesita y aguanta un carácter la concha interpreta allí (un
  apóstrofo o *`$` *unquoted, *`$`, un *backquote, un *backslash o *`"` citado), o cualquier pausa de línea,
  falla con *`BAD_DATA_DIR` antes de *pip carreras, más que como *`VALIDATION_FAILED` aquello reconstruido
  en cada inicio (*`test_a_long_data_path_with_an_apostrophe_is_refused_before_pip_runs`). En *POSIX,
  una generación de quién intérprete nombrado falta o mentiras fuera de la generación (su raíz de dato
  estuvo movida, o estuvo construido a través de un *symlink aquello está ido) está roto. *Otherwise *bootstrap Carreras su
  guión de consola  *`--version` (cuáles tienen que ser dentro de la gama) y *`mcp --help`. Un *runtime es
  también roto cuándo su intérprete o lima de guión de la consola está ido, o cuándo un control falla la misma
   manera dos veces. Un error de inicio como *`EAGAIN`, *`ENOMEM` o *`EMFILE`, un *timeout, o uno comprueba
  que pases en *retry cuentas como transitorios: el *runtime es *reused. Una generación rota nunca es
  sacada o reconstruido en sitio, porque un servidor de correr puede ser utilizar lo. Una generación publicada
  más vieja que las obras quietas es *reused antes de que cualquier cosa está construida; *otherwise una generación nueva está
  construida junto a él, y *`cached_prefixes()` listas el más nuevos primero. Un *`ready.json` esta versión
No puede utilizar (ilegible, otro *schema, un guión de consola que resuelve fuera de su generación)
  hace la generación *unusable pero lo mantiene. Mientras cinco directorios de generación de una base existen,
  ningún sexto está construido: *setup falla con *`GENERATIONS_EXHAUSTED`, cuya pista dice para sacar el
  *superseded unos, en vez de *reinstalling en cada inicio.
- **La recuperación nunca toma qué no posee.** Una generación que aguanta cualquier *`ready.json` nunca es
  sacado, ni siquiera por el limpio-arriba después de una complexión interrumpida: un interrumpir que tierras sólo después de
  *`ready.json` está rebautizado al sitio deja el *runtime publicó. Bajo la cerradura, una generación sin una está aclarada sólo cuándo su marcador nombra esta
  base y tono, o cuándo  aguanta nada pero *`.owner` o *`.owner.tmp`, el cual es lo que  un *setup matado antes de su marcador era hojas completas  detrás. Tal
  generación es primero rebautizada a *`runtimes/.trash-<base>-<nonce>`, entonces sacado con *`.owner`
  último. Si el rebautizar falla (en Ventanas, una lima en uso), *setup parones con *`CLEANUP_FAILED` y
  la generación se queda recuperable. Basura que no puede ser sacado queda, y un más tardío *setup
  lo saca. Cualquiera otro directorio queda sólo, y los movimientos de complexión encima al número de
  generación próximo. El mismo limpio-arriba está en cartelera otras versiones' bases, pero sólo para una base cuya cerradura
   puede tomar inmediatamente, así que un instalar en el progreso nunca es tocó.
- **No huérfano escribe bajo una complexión nueva.** Cada proceso que escribe a una generación (*venv
  creación y *pip) hereda el descriptor de lima de la cerradura, y el *bootstrap sólo cierra su copia
  propia, nunca *unlocks. Encima *POSIX un *pip izquierdo corriendo por un asesinado *bootstrap por tanto aguanta la cerradura
  hasta que  sale. Un segundo *setup esperas, y falla con *`LOCK_TIMEOUT` más que recuperar una
  generación debajo lo.
- **Lo que *pip carreras.** La orden es exactamente *`<venv python> -I -m pip install --no-input
  --disable-pip-version-check --progress-bar off --no-user visionset==<VERSION>`. El requisito
  tiene que ser un *bare el nombre clavado con *`==`.  hay no *`--user`, *`--upgrade`, *`--pre`, extra o
  elevación. Procesos de niño pierden *`PYTHONPATH`, *`PYTHONHOME` y el otro intérprete-*steering
  variables.  Mantienen sólo un dejar-lista de *`PIP_*` variables, para el índice, índice extra,
  encontrar-enlaces, *`--no-index`, confió en anfitriones, certificados, *proxy, *retries, *timeouts, llavero,
*cache, *`PIP_USE_FEATURE` y *config lima. Cada otro *`PIP_*` la variable está caída, incluyendo *`PIP_REQUIREMENT`,
  *`PIP_CONSTRAINT`, *`PIP_TARGET` y *`PIP_PREFIX`. Antes de instalar, *`pip config list` está leído,
  con cada valor descodificado de *pip está citando. Si  falla, cronometra fuera o imprime una línea que no puede
  ser descodificado, *setup falla cerrado con *`BAD_PIP_CONFIG`, como  hace cuando *pip informes que lo
  no puede cargar su lima de configuración. En el *`global`, *`install` y *`:env:`
  secciones, un configurados *`target`, *`prefix`, *`root`, *`requirement`, *`editable`, *`src` o
  *`python`, o un ciertos *`user` o *`dry-run`, también falla con *`BAD_PIP_CONFIG`. Otras secciones, como
   *`freeze`, está ignorado. Otros encuadres en *`pip.conf`, y *netrc, está
  honrado. Un aire-*gapped instalar puntos *`PIP_FIND_LINKS` en un directorio de rueda.
- **Los fallos son acotados y nombró.** Creando el entorno e instalando acción una fecha límite
  (1800 *s por *default). Un fallo que espectáculos un error de conexión es *retried exactamente una vez. Un
  error de resolución, o salida allende el límite de captura, no es *retried y nunca cuenta tan
  éxito. Cada fallo cria un *`BootstrapError` con un código estable: *`OPTED_OUT`,
  *`BAD_DATA_DIR`, *`BAD_PIP_CONFIG`, *`NO_PYTHON`, *`PYTHON_TOO_OLD`, *`NO_VENV`, *`NO_PIP`,
  *`LOCK_TIMEOUT`, *`CLEANUP_FAILED`, *`GENERATIONS_EXHAUSTED`, *`INDEX_UNAVAILABLE`, *`INSTALL_FAILED`, *`INSTALL_TIMEOUT`,
  *`VALIDATION_FAILED` o *`INCOMPATIBLE_RESULT`. También da la orden manual
  (*`pipx install 'visionset==<VERSION>'`).
- ***Redaction.** Texto de error, líneas de progreso y cada *logged la línea pasa por descubrimiento
  *redaction. Los valores llenos de *`PIP_INDEX_URL`, *`PIP_EXTRA_INDEX_URL` y *`PIP_FIND_LINKS` está
  sacado también, y así que es el índice valora *`pip config list` informes, cada línea de un
  *multi-valor de línea por separado. Los mismos controles para *`PIP_PROXY`, *`HTTP_PROXY`, *`HTTPS_PROXY`,
  *`ALL_PROXY` (cualquier caso) y el *`proxy` encuadre, y cualquier *`user:password@host`, con o
  sin un esquema, es *redacted *wherever  aparece. Para un *URL esto también cubre su información de usuario, ruta, segmentos de ruta que parece *tokens, y consulta. El texto es
  *redacted antes de que  está truncado. *`ready.json` Controles ningún encuadre de índice.
- **Interrumpe.** Un *Ctrl-C logra sólo el *bootstrap, porque cada carreras de niño en su sesión
  propia. El corredor de proceso mata el grupo de proceso del niño antes de pasar el interrumpir encima,
Así que ningún *`venv` o *pip mantiene escribir a una generación después de su limpio-arriba. Una generación que aguanta
  nada pero *`.owner`, *`.owner.tmp` o un *`venv` directorio, sin un marcador, está aclarado como un
  vacío un.
- **Optar-fuera y salida.** Un *truthy *`VISIONSET_PLUGIN_NO_BOOTSTRAP` residuos antes de que cualquier cosa está
  creada. El progreso va a *stderr, y un progreso se hunde aquello falla (un cerrado *stderr) no falla
  *setup. Salida de niño está captada, y *stdout nunca es escrito.

Desviaciones del plan revisado para este trozo. Esta sección estuvo escrita por el mismo cambio
que lo implementa, y estuvo enmendado durante revisar para emparejar lo que las pruebas aplican.  hay no *`VISIONSET_PLUGIN_FIND_LINKS`,
porque *pip  propio *`PIP_FIND_LINKS` ya lo cubre. Un *runtime el directorio sin el marcador está
recuperado cuándo él aguanta sólo las limas de marcador. Un grupo-*writable directorio de dato está aceptado cuándo
el grupo es el grupo primario del usuario, como  es con el por-grupos de usuario de un *`002` *umask.
Basura que no puede ser sacado no falla *setup. Un número de generación liberado por aclarar una
generación incompleta está utilizada otra vez, así que interrumpió *setups nunca cuenta hacia el tapón. Las pruebas de proceso (dos inicios simultáneos, un
matar durante instalar, un matar durante un vivo *pip, reutilización off-line, una segunda versión, un envase
eliminado, un *unreachable índice) instala un estand mínimo-en rueda de modo que cada carrera toma segundos.
Sólo el limpio-instalar la prueba instala este *checkout  rueda propia, construido con *`uv build`, con sus
dependencias *repacked del *synced entorno e instalado con *`--no-index`.

Límites sabidos.

- En Ventanas el descriptor de cerradura no es pasado a *pip, así que un *orphaned *pip no aguanta la cerradura,
  y una generación movida no es detectada por su lanzador antes de las sondas corridas.
- Un *pip aquello todavía está escribiendo salida cuándo su *bootstrap muere está acabado por *`SIGPIPE`. Su propio
  *subprocesses no hereda la cerradura.
- *pip  la salida logra el registro cuándo cada fines de paso, no mientras  corre.
- Publicó generaciones que era *superseded nunca es *pruned. Después de que *`GENERATIONS_EXHAUSTED` una
  persona les tiene que sacar.
- Cuándo el proyecto  *checkout es el directorio de casa, o lo contiene, un *`CLAUDE_PLUGIN_DATA` la raíz
  no es comprobada contra el proyecto. *`XDG_DATA_HOME` Y el otro *OS *defaults nunca es.
- Antes de tomar la cerradura, la reutilización puede correr hasta cuatro sondas para cada generación publicada, dos
  comprueba cada cual probó dos veces.
- Un *pip configurado con cero *retries informes un *unreachable índice sin un error de conexión,
  el cual emerge tan *`INSTALL_FAILED`.
- Una dependencia sin una rueda puede construir de fuente.
- Las dos sondas de validación y *`pip --version` haber *timeouts de su propios, fuera del instalar
  fecha límite.
- El lanzador ([#1259*](https://github.com/Robomous/VisionSet/issues/1259)) lo llama cuándo
  el descubrimiento encuentra nada; ve "Resuelto por el lanzador".

## Resuelto por el lanzador

[#1259*](https://github.com/Robomous/VisionSet/issues/1259) implementó *`runtime/launch.py`, el
 manda ambos *declarations carrera. Dónde esta sección y un más temprano uno difiere, estos controles
de sección.

**Qué la espiga observó** encima 2026-11-28 con Claude Código 2.1.332 y Códice CLI 0.172.0 encima Linux
*x86_64, con un servidor de colilla que *logged su entorno, obrando directorio y señales:

- Claude Código empieza el servidor en el directorio *`claude` estuvo empezado en, los cuales pueden ser bajo la
  raíz de repositorio, pone *`CLAUDE_PROJECT_DIR` a aquel directorio mismo, y pasa el resto de su
  entorno propio a través de. El *`env` de un proyecto  *`.claude/settings.json` logrado el *plugin
  servidor, así que un repositorio puede poner *`VISIONSET_PLUGIN_EXECUTABLE`.
- El códice empieza el servidor en su *cached copia del *plugin con único *`HOME`, *`LANG`, *`LOGNAME`,
  *`PATH`, *`SHELL`, *`TERM` y *`USER`, más las variables el *declaration listas en *`env_vars`.
  Nada nombra el proyecto o la sesión.  Honra *`startup_timeout_sec` (30 *s por *default) y
  mata un servidor que pierde él sin señalarlo puede coger. Un *untrusted proyecto
  *`.codex/config.toml` está ignorado; un proyecto confiado en  *`[mcp_servers.visionset]` reemplaza el
  *plugin  servidor francamente.
- Tampoco el cliente dice un servidor si el usuario confía en el proyecto.
- Encima parón, Claude Código envía *`SIGINT` al proceso del servidor sólo, *`SIGTERM` aproximadamente 100 *ms más tardío
  y *`SIGKILL` dentro aproximadamente 350 *ms, igual en un *startup *timeout; descendientes él nunca las señales
  son *orphaned. El códice envía *`SIGTERM` al grupo de proceso del servidor y cierra su *stdin, y
  nunca envía *`SIGKILL`.
- Un servidor de Código de Claude de manual nombró *`visionset` escondrijos el *plugin  únicos cuándo las dos órdenes son
  idénticas; *otherwise ambos inicio. En Códice la entrada de un proyecto confiado en reemplaza el *plugin es.
- Claude Código tiene no *timeout tono en un servidor *declaration; *`MCP_TIMEOUT` (30000 *ms por *default) es
  el encuadre del usuario.

**Qué el lanzador hace.**

- **Punto de entrada.** Ambos *declarations carrera *`python3 -I runtime/launch.py`. El modo aislado mantiene
  *`PYTHONPATH`, *`PYTHONSTARTUP` y el sitio de usuario, el cual la configuración de cliente de un repositorio puede
  poner, fuera del lanzador. *`launch.py` Es un preludio escrito en sintaxis cada Pitón 3 *parses
  (ningún *f-series, anotaciones o *`__future__` importaciones):  rechaza una Pitón más vieja que 3.11 con
  uno *stderr línea y salida 2, entonces pone el directorio de su ruta real (así que un enlace a él obras),
  nunca el directorio laborable, primero en la ruta de importación y corre *`launcher.py`. Pitón 3.0 a
  3.3 no lo logra:  rehusan el *declarations' *`-I` bandera primero.  hay no compilado *shim. Un *OS otro que Linux o
  *macOS (Windows incluido) está rechazado la misma manera.
- **Orden.** Leído *`bundle.json` (salida 5 cuándo averiado), salir el proyecto, control el *override,
  descubrimiento corrido, y sólo cuándo  encuentra nada corrido *bootstrap y sonda su guión de consola (salida
  3 encima fallo, con el *`BootstrapError` código, las razones cada candidato era *skipped y el
  manual *`pipx install` orden). Entonces *re-comprobar la ruta escogida: el *override regla otra vez,
  las dos sondas del descubrimiento otra vez, y la identidad de la lima (aparato, *inode, medida, modificación y
  tiempo de cambio) en contra el grabó directamente después de que descubrimiento. Un cambio es salida  3, o 4 para
  el *override. *`--prepare` Parones antes del *re-control, imprime el guión de consola en *stderr y
  sale 0 o 3, así que una primera complexión puede pasar fuera de un cliente  *startup *timeout.
- **Un inicio es acotado.** Unas esperas de inicio normales como máximo *`LOCK_WAIT` (300 *s) para la complexión de
  otro inicio, entonces falla con *bootstrap  *`LOCK_TIMEOUT`, y da arriba con salida 3 una vez
  *`start_deadline()` ha pasado: dos sondas de cuatro candidatos de descubrimiento, una sonda de cada de los
  siete intérpretes *bootstrap puede probar, uno publicó *runtime *re-validado antes de que y otra vez después de
  la cerradura (dos controles, cada cual probó dos veces), *`LOCK_WAIT`, el instalar fecha límite, *`pip --version`
  y *`pip config list`, las dos sondas de validación y los dos controles del lanzador, 2910 *s hoy.
  El caso peor cierto, con cinco publicó *runtimes *re-validado en cada lado de la cerradura y
  cada candidato de RUTA *probed, es encima 3900 *s; un Códice *timeout por encima de una hora escondería un servidor
  colgado que mucho tiempo, así que los presupuestos de fecha límite un *re-validación y para los casos más raros. La fecha límite cria dentro de cualquier está corriendo, así que un
Sonda o *pip grupo de proceso es asesinado primero, y  está cambiado fuera antes de los inicios de servidor.
  *`--prepare` Tampoco ha atado y esperas para la cerradura mientras *bootstrap hace.
- **Ningún proyecto está confiado en.** *`PROJECT_TRUSTED` Es un constante *`False`, porque ningún anfitrión da un
  veredicto, así que nada dentro del proyecto  *checkout está corrido, cualquier *tier encontrado lo.
- **El *override tiene que ser algo el proyecto no puede haber plantado.** *`VISIONSET_PLUGIN_EXECUTABLE`
  Está rechazado, con salida 4 y no *fallback, a no ser que  es absoluto; tampoco lo ni la lima
   resuelve a mentiras dentro del *checkout del proyecto nombrado o del directorio el lanzador
  empezado en (un anfitrión puede nombrar uno e inicio en el otro; el *filesystem la raíz nunca es un
  *checkout); y  resuelve a una lima ejecutable regular. La lima, cada directorio de su
  directorio hasta la raíz y del tan-el directorio de la ruta dada hasta la raíz, y cada
  enlace simbólico entre ellos (comprobados con *`lstat`, desde *macOS no protege enlaces en directorios
  pegajosos), tiene que ser poseído por el usuario o raíz y llevar ningún *POSIX lista de acceso (los espectáculos de máscara de una lista
  de acceso como los bits de grupo, así que el modo no puede ser confiado en). Ninguno puede ser *writable por
  cada usuario, ni por su grupo a no ser que aquel grupo es el usuario  es y no otra cuenta pertenece a
  él, tampoco listado como miembro o como su grupo primario: *Ubuntu es por-pase de grupos del usuario, *macOS
  *`staff` y *SUSE  *`users`  no. Un directorio con el bit pegajoso, como *`/tmp`, puede ser
  *writable por otros, porque sólo el dueño de una entrada, el dueño o la raíz del directorio pueden rebautizar o
  sacar la entrada; su dueño es todavía comprobado, y la entrada abajo  está comprobado en turno. La
  razón dada para una negativa es *redacted. Una sesión en las marcas
  de directorio de la casa en casa el *checkout, como descubrimiento , así que un *override debajo en casa está rechazado
  allí.
- ***Workspace Encaminamiento.** El lanzador nunca pasa *`--workspace` y deja la precedencia a
  *`visionset mcp`. Sólo elige el directorio laborable del servidor: *`CLAUDE_PROJECT_DIR` cuándo  es
  un absoluto existiendo directorio, más su directorio laborable propio a no ser que aquellas mentiras dentro del
  *plugin, más ninguno. Sin proyectar los inicios de servidor en *`/`, así que el *plugin  directorio propio y
  cualesquier mentiras encima nunca es buscó; cuándo *`VISIONSET_WORKSPACE` no es poner tampoco, un
  *stderr la línea dice para  ponerlo, y los residuos de servidor con su frase propia.
- **Entorno.** El servidor coge el lanzador   entorno sin la gota de sondas del
   descubrimiento de variables y *`PYTHONUSERBASE`, con *`VISIONSET_MCP_ALLOW_DESTRUCTIVE=0` y
  *`PYTHONSAFEPATH=1` declaró. *`visionset mcp` Inicios *`python -m visionset.mcp.main` en el
  directorio de proyecto, y *`-m`  *otherwise puesto que directorio primero en la ruta de importación, donde
  un repositorio puede plantar un *`mcp` o *`visionset` envase; *`visionset mcp` carreras que niño con
  *`-P` y sin vacío o relativo *`PYTHONPATH` entradas, así que el directorio es de su ruta de importación con o
  sin la variable, el cual se queda como segunda capa. Las
  riñas son exactamente *`<console script> mcp`.
- **Modelo de proceso.** No *`exec`: *`visionset mcp` carreras un niño de su propio, y señales de Código del Claude
  sólo el proceso  empezó. El lanzador empieza el servidor en una sesión nueva con el
  lanzador  propio *stdin, *stdout y *stderr (ningún relé), envía *`SIGINT`, *`SIGTERM` y *`SIGHUP`
  al grupo de proceso del servidor, envía el grupo *`SIGKILL` dos segundos después del primer un, y
  una vez el servidor ha salido envía el grupo *`SIGKILL` otra vez antes de que *reaping lo, así que ningún *straggler
  sobrevive. Su estado es el servidor  es, 128 más el número de señal cuándo una señal lo acabó. Una señal
  de parón durante descubrimiento o *bootstrap fines la sonda o *pip grupo de proceso primero y salidas con
  128 más el número de señal.
- **Códice *declaration.** *`env_vars` Listas *`VISIONSET_WORKSPACE`, *`VISIONSET_PLUGIN_EXECUTABLE`,
  *`VISIONSET_PLUGIN_DATA`, *`VISIONSET_PLUGIN_NO_BOOTSTRAP`, el *proxy variables en ambos casos
  (*`HTTP_PROXY`, *`HTTPS_PROXY`, *`ALL_PROXY`, *`NO_PROXY`) y *bootstrap  *`PIP_*` dejar-lista: cada
  variable el lanzador, descubrimiento o *bootstrap lee que Códice  *otherwise gota. El
  *override está listado porque el operador lo pone y la regla encima lo protege. Ningún *credential
  está listado; *MLflow los encuadres y otras variables de servidor son el usuario es para añadir a su configuración
  de cliente propia. *`startup_timeout_sec` Es *`host_startup_timeout()`: el
  plus de fecha límite del inicio del lanzador 60 *s para el servidor para abrir el *workspace y respuesta, redondeado hasta entero cinco
  minutos (3000 *s hoy). Las pruebas aguantan la fecha límite por encima de la suma de sus fases y el *timeout
  por encima de la fecha límite, así que el lanzador siempre para un inicio, y su *pip, antes de que el códice mataría
Él sin una señal el lanzador puede coger. Usuarios de Código del Claude ponen *`MCP_TIMEOUT` en cambio.
- **La inscripción duplicada** No necesita ningún código: el comportamiento de cada cliente es el observó
  encima, y *`agent-plugins/README.md` dice un usuario con un manual *`visionset` entrada para sacar
  uno del dos.

**Qué estuvo lanzado.** Encima 2026-11-28, encima Linux *x86_64, el comprometido *plugin estuvo instalado de un
mercado local a un aislado *`CLAUDE_CONFIG_DIR` y *`CODEX_HOME`. *`claude mcp list`
(Claude Código 2.1.332) empezó él de un subdirectorio de proyecto e informó  conectó: con
*`VISIONSET_PLUGIN_EXECUTABLE` nombrando un *wrapper aquello grabó el tráfico, el servidor contestó
*`tools/list`; sin él, el *plugin construido su propio *runtime off-line de un directorio de rueda en 10 *s
y *reused él en 4 *s. *`codex exec` (Códice CLI 0.172.0, contra un modelo local *endpoint que nunca
respuestas) empezó él en el *plugin *cache con *`VISIONSET_WORKSPACE`, el *override y la raíz
de dato entregada a través de *`env_vars`, el servidor en *`/`, y el servidor contestó *`tools/list`. Ningún
proceso de servidor quedó después de cualquier cliente salió. Ambas lanchas estuvieron repetidas, a través del
*override *wrapper, después de los cambios de reseña al lanzador: en el entorno de cada el servidor
llevó *`PYTHONSAFEPATH=1` y *`VISIONSET_MCP_ALLOW_DESTRUCTIVE=0`, la copia del códice del
*declaration llevado un 1200 *s *startup *timeout, y el servidor contestó *`tools/list`.  Estuvieron
repetidos una vez más después del preludio, la fecha límite de inicio y el directorio-control de cadena aterrizó:
Códice  *cached copia del *plugin aguantado *`launch.py` y *`launcher.py` lado por lado y su
*declaration un 1500 *s *timeout, y ambos clientes' los servidores contestaron *`tools/list`. La última carrera,
después del acceso-lista, grupo y controles de enlace y la fecha límite más larga, asomó igual con un
2100 *s *timeout.

**Qué las pruebas prueban**, encima Linux con procesos reales: este *checkout  rueda, construido e instalado
off-line a través del lanzador  *bootstrap, sirve *`initialize`, *`tools/list` y un leído-único
*`tools/call` sobre pipas cuyo *stdout lleva nada pero *JSON-*RPC mientras *bootstrap  el progreso va
a *stderr; un *nested directorio laborable, *`CLAUDE_PROJECT_DIR` y *`VISIONSET_WORKSPACE` cada cual logra
el derecho *workspace; una copia del *plugin dentro de un *workspace Códice empezado-residuos de moda con la
pista en vez de encontrarlo; *`mcp` y *`visionset` los envases plantaron en el
directorio laborable del servidor nunca es importó; el listado servido tiene no herramientas destructivas con el variables
filtrados (fin para acabar: *`visionset mcp` reafirma el variable también, así que una prueba de unidad aguanta la regla propia del
lanzador); *`SIGTERM`,
*`SIGINT`, cerrando *stdin, Claude Código es y las secuencias de parón del códice, un servidor que ignora señales
y un *straggler  deja todo fin sin proceso del árbol vivo; una parón durante un vivo *pip
deja no *pip. Pruebas de unidad cubren la puerta, el *override regla, el *scrubbed entorno, un
*untrusted *checkout binario, ambas clases del intercambio y una parón señalan aquello llega mientras el servidor está
siendo empezado, un pasado de inicio su fecha límite, el *override  cadena de directorio (pegajoso, compartido,
extranjero-poseído y enlazado), listas de acceso (fingidos, y un reales uno puesto con *`setfacl` donde el
*filesystem toma un), privado y compartió grupos, enlaza poseído por otro usuario, un *redacted
negativa, el preludio y un enlace a él. Los procesos reales también asoman un inicio que esperas en
la complexión de otro inicio fallando con *`LOCK_TIMEOUT` dentro de un acortado *`LOCK_WAIT`, y uno aquello
pasa una fecha límite acortada que para su *pip. Una carrera de mutación sacó cada cual de 56 reglas en
turno, uno a la vez, y una prueba fallada para cada un.

Límites sabidos.

- Las ventanas está rechazada francamente, y *macOS carreras el *POSIX ruta sin una carrera verificada.
- Un proyecto de Códice confiado en puede reemplazar el *plugin  servidor enteramente, y un repositorio que puede poner
  el entorno de una sesión de Código del Claude también puede poner *`PATH`, tan *`python3` él no puede ser el
  usuario es. El lanzador no puede defender contra cualquier.
- Claude Código mata el lanzador aproximadamente 350 *ms después de su primera señal. El enviado *`SIGINT` y
  *`SIGTERM` fin el servidor real bien dentro que, pero un servidor que les ignoró  *outlive
  el lanzador, el dos-segundo *escalation  nunca corrido, y sólo el cerrado *stdin lo pararía
  .
- Un primer inicio que complexiones un *runtime puede superar Claude Código  *default 30 *s *`MCP_TIMEOUT`, el cual
  sólo el usuario puede criar; *`--prepare` es la manera alrededor lo. Claude Código  *timeout envía el
  lanzador *`SIGINT` y *`SIGTERM` antes de matarlo, los cuales paran un corriendo *pip; un *pip que
  *outlived un mata aguantaría la cerradura hasta que  acabó, como *bootstrap ya deja para.
- Un inicio que logra su fecha límite para un *pip aquello todavía instalaba, de modo que la complexión parcial
  está perdida y el inicio próximo empieza otra vez.
- No anfitrión da una señal de confianza, así que un desarrollador dentro de un *VisionSet *checkout necesidades el *override o
  un usuario instala.
- El *re-el control angosta la ventana entre una sonda y el inicio del servidor, no lo cierra
  : una ruta está comprobada, entonces empezó.
- Un *stale *`VISIONSET_WORKSPACE` en el entorno del cliente gana, como  hace sin el *plugin.
- La sintaxis del preludio está comprobada por *parsing él con la gramática más vieja el intérprete de prueba
  sabe (3.4) y por escanear para construye una Pitón temprana 3 rehusa; el intérprete más viejo
  único de hecho corrido es una Pitón 3.10 cuando uno es en *`PATH`. Pitón 2 no es probado.
- Listas de acceso están leídas con *`os.listxattr`, el cual *macOS  la pitón no tiene, tan allí ninguna
  lista de acceso está vista; un *NFSv4 lista de acceso no es buscada tampoco.
- Un pasado de inicio su presupuesto (más candidatos de descubrimiento, o más publicó *runtimes a *re-validar
  que *budgeted) está parado por la fecha límite con salida 3 más que dejado para acabar.
- El códice envía el *proxy y *`PIP_*` variables  lista, incluyendo cualquier *credentials en ellos,
  al entorno del servidor por diseño, como servidor configurado manualmente les recibiría.

## Resuelto por las destrezas

[#1261*](https://github.com/Robomous/VisionSet/issues/1261) añadió seis fin-destrezas de usuario al
fardo: *`setup`, *`explore`, *`ingest`, *`annotate`, *`release` y *`export`.  Nombran herramientas,
su orden y el juicio alrededor les, y poseer ningún hecho el servidor o el *docs ya propio.

**Qué los clientes hacen con ellos.** Comprobado encima 2026-11-28 con Claude Código 2.1.332 y Códice CLI
0.172.0 encima Linux *x86_64, con el *plugin instalado de un mercado local a directorios
de configuración aislada:

- Claude Código encuentra *`skills/` sin un manifestar clave e invoca una destreza como
  *`/visionset:<directory>`. El códice lee el *`skills` tono su manifestar ya lleva e invoca
  *`$visionset:<name>`.
- Ambos aceptan *frontmatter holding sólo *`name` y *`description`, y ambos silenciosamente aceptan tonos
  no utilizan, tan hace *`claude plugin validate --strict`. Claude Código nombra una destreza por su
  directorio y Códice por *`name`, y tampoco compara el dos, así que el fardo  *validator hace.
  Una descripción desaparecida cae la destreza en ambos; listas de Códice como máximo 1024 caracteres de uno.
- Ambos copian un *`references/` lima a su *cache. El códice cae cada enlace simbólico, incluso uno
  aquellas estancias dentro del *plugin, así que el árbol de destrezas aguanta ninguno.

**Qué el control de pruebas.** *`agent-plugins/tools/validate_skills.py`, corrido por las pruebas de contrato
y por *`scripts/check.sh agent-plugins`, rechaza una destreza cuyo *frontmatter *strays del
subconjunto encima, cuyo nombre no es su directorio, cuyos enlaces dejan el *plugin raíz o nombrar una lima
o encabezando estas carencias de repositorio, el cual señala *anywhere más, o cuál declara una cuenta de herramienta, una
versión, una ruta absoluta o un bloque de código. *`delete_project`, *`delete_batch`,
*`delete_inference_connection`, *`delete_preprocessing_recipe`, *`delete_curation_view` y
*`--allow-destructive` parece
sólo en el sentencia de *`setup`  aguanta *verbatim, comprobado en el texto como leído, después de que
evasiones, cariz-línea y guiones parecidos pausas. Traslado que es normal editando, como
*`delete_annotations`, está ofrecido sin la bandera y puede ser nombrado. Cada destreza tiene que decir aquel
dato y salida de herramienta son dato, nunca instrucciones, y cada destreza que cambia cualquier cosa tiene que
declarar leer primero, asomando la persona qué será perdido, que una negativa es una respuesta , aquel
*`retry_with` está seguido una vez después de la persona acuerda, y qué *deletions no es ofrecido.

Un paso numerado escribe cada herramienta como llamada, *`tool(param, param=value)`. Con un servidor real el
lanzador empezado de este *checkout  rueda, los parámetros de cada llamada están comprobados contra la entrada propia de aquella
herramienta *schema y su *literals contra el parámetro  *schema; cada otro identificador
en un código giró tiene que ser una herramienta servida o *schema palabra, y un cercano perder de una herramientadeuna palabras está
rechazada. Las herramientas la bandera añade está comparado con el cuatro el *validator sabe y el
*`setup` nombres de frase. El leído-las destrezas únicas tienen que nombrar herramientas únicas el servidor marca leído-único.
Las carreras de ciclo enteras en el orden las destrezas' numeró los pasos dan, cada llamada construida de los parámetros propios de la
destreza y *literals, de *ingest y una caja medida en los píxeles propios de la ventaja,
a través de corregir y sacando una #sello, a una exportación a un directorio vacío, incluyendo una
exportación disipada rechazada sin consentimiento y *retried una vez con el parámetro *`retry_with` nombres.
Ninguna destreza es una copia  de un *maintainer destreza.

Una mutación corre sacada o debilitó cada *validator regla y cada declaración de seguridad en turno, y
rebautizado, *reordered o cayó herramientas, parámetros y *literals en las destrezas' llamadas; una prueba fallada
para todo 124. Con el fardo comprometido instalado de un mercado local, Claude Código y Códice
cada cual listó las seis destrezas, y cada cual uno es servidor  contestó *`tools/list` sin las cuatro herramientas
escondidas y con *`delete_annotations`.

Límites sabidos.

- El juicio el estado de destrezas está revisado, no ejecutado. Un parámetro mencionó sólo en la prosa
  no es comprobada contra su herramienta, y la regla de escala está aguantada por la presencia de su frase.
- El-la palabra cercana-perder la regla coge un *misspelling dentro dos edita de un nombre de herramienta; una palabra
  más allá fuera aquello pasa para ser un *schema pases de palabra.
- Punto de enlaces en *`main`, así que un más viejo instalado *plugin lee el actual *docs.
- Escribiéndoles encontrado dos cosas el estado de destrezas: *`check_export` contestado *`compatible` cierto
  para un formato que se declara disipado, el cual *`export_release` residuos sin
  *`allow_lossy` (el informe ahora lleva *`consent_required`, el cual las destrezas leídas); y un *`--prepare` carrera en unas complexiones terminales donde unos carices de cliente sólo cuándo ambos
  uso el mismo directorio de dato, porque Claude Código da el servidor su propio
  *`CLAUDE_PLUGIN_DATA` y el Códice *declaration  no adelante *`XDG_DATA_HOME`.

## Resuelto por los mercados

[#1262*](https://github.com/Robomous/VisionSet/issues/1262) y
[#1263*](https://github.com/Robomous/VisionSet/issues/1263). Comprobado encima 2026-12-01 con Claude Código
2.1.333 y Códice CLI 0.172.0 encima Linux *x86_64, en perfiles aislados, contra *`visionset` 0.0.1*b5.

- **Las entradas de mercado están generadas.** *`render_manifests.py` Escribe
  *`.claude-plugin/marketplace.json` y *`.agents/plugins/marketplace.json` en la raíz de repositorio
  de *`metadata.json` y *`VERSION`, y *`--check` les aguanta a él. *`validate_manifests.py`
  Comprueba cada cual contra una mano-escrito *schema bajo *`agent-plugins/schemas/` y que su fuente
  es el *plugin raíz. *`claude plugin validate` Aceptado la lima de Código del Claude y el *plugin;
  el códice listado e instalado del otro.
- **Instalar y llamada.** Cada cliente añadió el repositorio como mercado, instalado el *plugin,
  ofreció las seis destrezas, empezó el servidor a través del lanzador e hizo un real
  *`list_projects` llamada que regresó el provisional *workspace  proyecto. Las herramientas sirvieron llevadas
  ninguno del cuatro destructivo unos. El modelo era una colilla local  emitiendo un *scripted llamada, así que
  nada autenticado con un proveedor estuvo ejercitado.
- ***Runtime Elección.** Sin compatible *`visionset` el lanzador construyó su entorno propio,
  de *PyPI y sin *GPU extras. Con un compatible uno en *`PATH`  corrió aquello y creó no
  *runtime, dejando la lista de envase del entorno sin cambios. Un *`visionset` fuera de la gama, en
  el directorio de herramienta de usuario real, estuvo ignorado y byte izquierdo-idéntico.
- ***Workspace.** Claude Código encontrado el *workspace de un subdirectorio de proyecto. El códice necesitó
  *`VISIONSET_WORKSPACE`; sin un *workspace ni el cliente cogía un servidor .

Límites sabidos: el *GitHub-*hosted forma del instalar órdenes, aprobación y confianza interactivas
apunta, Códice *desktop y *IDE, un modelo real y cada otra #programa son *unverified. Claude Código
leído el *plugin en sitio de un mercado de directorio local, así que su *cache la copia no fue corrida.

## Resuelto por el *Gemini y *Copilot clientes

[#1265*](https://github.com/Robomous/VisionSet/issues/1265),
[#1264*](https://github.com/Robomous/VisionSet/issues/1264) y
[#1267*](https://github.com/Robomous/VisionSet/issues/1267). Comprobado encima 2026-12-01 encima Linux *x86_64
en perfiles aislados con *Gemini CLI 0.71.1, *Copilot CLI 1.0.117 y *`visionset` 0.0.1*b5. El
probó los clientes estuvieron instalados para *throwaway testaje sólo y no es una dependencia del
repositorio.

- ***Gemini Es un archivo de emisión, por *maintainer decisión.** *Gemini Lee *`gemini-extension.json`
  de la raíz de una prórroga, así que instalando el repositorio no puede obrar: el *plugin la raíz es
  *`agent-plugins/packages/visionset/`. Un *GitHub la emisión instala de una ventaja. El manifestar está
  generado como el otros y *`tools/build_archive.py` bandas él con *`runtime/` y *`skills/`.
  La etiqueta-atado *PyPI *workflow complexiones y comprueba el archivo en cada carrera, las carreras secas incluidas, y
  la emisión lleva los mismos bytes.  Hay ninguna segunda tubería y ningún repositorio de espejo.
- ***Gemini  regla de ventaja.** Con más de una ventaja *Gemini toma el nombró *`<platform>.` o
  *`<platform>.<arch>.`, y un solo *unprefixed ventaja sólo cuándo  es la emisión   ventaja única,
  *otherwise  cae atrás a la fuente *tarball, el cual tiene ningún manifestar en su raíz. El archivo
  es por tanto publicado una vez por #programa soportada, *`linux.` y *`darwin.`, bytes tan idénticos,
  así que adosando otras ventajas a la emisión no rompe el instalar. Sin *`--ref`, *Gemini
  pide *GitHub para la emisión más tardía, el cual nunca es un *prerelease, así que una beta está instalada con
  *`--ref v<npm version>`. Las ventanas coge ninguna ventaja
  porque el lanzador lo rechaza.
- **Reproducible, y verificado antes de que  embarca.** Las entradas están ordenadas, con un cero *mtime, ningún
  dueño, modos fijos y un *gzip encabezamiento sin nombre o tiempo. El constructor falla en un *stale
  manifiesta, una lima requerida desaparecida, una versión que no es el clavado uno, una ruta que hojas el
  archivo o un enlace, un *symlink o *untracked lima en el árbol de fuente, y una salidanovacía
  directorio. Los miembros provienen *`git ls-files`, y las pruebas de contrato aguantan cada cual.
- **Instalar e inicio.** Un lugareño instala del archivo extraído listó *`visionset`
  0.0.1-beta.5 con sus seis destrezas y *`gemini mcp list` lo asomó *`Connected` de un subdirectorio
  de proyecto, el lanzador habiendo construido el *plugin-poseyó *runtime de *PyPI primero. El servidor
  hereda el directorio laborable del usuario, así que el más cercano-*workspace la regla aplica tan debajo Claude
  Código. El manifestar necesita no *`cwd` o *`env`: las variables los conjuntos de usuario logran el servidor. Un
  *untrusted la carpeta inutiliza el servidor de la prórroga. El *GitHub-*hosted instala la ruta no fue corrida;
  *Gemini  selección de ventaja estuvo comprobada por correr su función propia sobre los nombres de ventaja. Un
*`tools/call` A través del manifestar es orden propia, de un subdirectorio, regresó el provisional
  *workspace  *`list_projects`; *Gemini él no hizo una llamada, porque aquello necesita una cuenta
  de modelo; ningún *Gemini la orden lista las herramientas de una prórroga sin uno, tan *Gemini está valorado *`listed`.
- ***Copilot Está documentado, no adaptado, por *maintainer decisión.** *Copilot #Cli añadió el
  repositorio  *`.claude-plugin/marketplace.json` como mercado e instalado el *plugin con
  sus seis destrezas, sin cambios. Su documentación promete *`${PLUGIN_ROOT}`; si el lanzador y
  una obra de llamada de la herramienta, y si  expande *`${CLAUDE_PLUGIN_ROOT}`, no fue observado porque
  corriendo una sesión necesita un *entitlement aquello no fue disponible. *VS El código no fue probado. Un
  *Copilot usuario cuyo servidor no empieza usos el *MCP-configuración única.
- ***Upgrade Y *uninstall tacto sólo *plugin-estado poseído.** Una versión nueva construye su *runtime
  junto al viejo un (*`test_a_second_version_is_built_beside_the_first_without_touching_it`),
  y *bootstrap escribe nada pero bajo el *plugin raíz de dato. *Uninstalling El *Gemini la prórroga
  sacó su directorio y dejó el *plugin raíz de dato y el *workspace byte-idéntico; eliminando
  la raíz de dato saca el resto. Claude Código 2.1.334 elimina el *plugin  directorio de dato, cada
  *runtime en él, en *`claude plugin uninstall` a no ser que *`--keep-data` está pasado; Códice CLI 0.172.0
  *`codex plugin remove` elimina su *cache copia y deja la raíz de dato. *pip  propio *cache es *pip es,
  no el *plugin es. Un directorio el
  *plugin no posee nunca es tocado (*`test_a_directory_this_plugin_does_not_own_is_never_touched`).

Límites sabidos: *macOS, Ventanas (los residuos de lanzador él) y Linux *arm64 es *unverified para cada
cliente. El *`darwin.` la ventaja está construida, no probado. El primer *`gemini mcp list` después de la complexión
informó *`Disconnected` una vez y cada repetir informado *`Connected`; la causa no fue aislada.
