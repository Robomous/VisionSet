# Liberando

## Qué barcos

*PyPI Recibe una rueda y distribución de fuente. La rueda incluye la Pitón *SDK, CLI, RESTO *API,
*MCP servidor, y aplicación de navegador compilado. El [embalaje *tests](../../tests/packaging) verifica que la
rueda instalada sirve la aplicación.

El *npm la emisión contiene *`@visionset/annotator`, *`@visionset/media`, y *`@visionset/ui-core`.
*`@visionset/app` Es privado y sus barcos de fardo en la rueda de Pitón. *`@visionset/browser-inference`
Es privado también: no es publicado a *npm, y  embarca sólo dentro de aquel fardo de aplicación, junto con
el *ONNX *Runtime *WebAssembly limas y sus avisos. El agente *plugin tiene su propio manifiesta, generado de la misma
versión de repositorio, y el *GitHub la emisión lleva el *Gemini CLI archivo de prórroga, porque
*Gemini instala sólo de una ventaja de emisión.

Uso el [*PyPI emisión *history](https://pypi.org/project/visionset/#history) para encontrar publicó versiones
y [*GitHub *Releases](https://github.com/Robomous/VisionSet/releases) para las notas ligaron a cada etiqueta.
Una versión publicada es inmutable. Publicar una versión nueva para hacer una corrección.

## El *npm alcance

Publica con *pnpm así que  reescribe *`workspace:*` dependencias a versiones concretas durante empaquetar.
Publica *annotator y medios de comunicación antes de *ui-núcleo, el cual depende en ambos. El envase de medios de comunicación incluye su
trabajador de descodificación del navegador y [tercio-fiesta *notices](../../THIRD-PARTY-NOTICES.md).

El *npm *workflow  *`dist-tag` entrada *defaults a *`auto`, qué
[*`scripts/npm_dist_tag.mjs`](../../scripts/npm_dist_tag.mjs) resuelve: una versión estable va a
*`latest`, y un *prerelease va a *`latest` sólo mientras ninguna versión estable está publicada, *otherwise a
*`beta`. Nombrando *`latest` para un *prerelease una vez una versión estable existe está rechazado. Confiado en publicando
puede publicar un envase, pero cambiando un *dist-etiqueta después de que la publicación requiere un autenticado *npm sesión.

## Cortando una emisión

### 1. Golpe la versión y reunir el *changelog

Preparación de emisión es una  estira la petición tituló *`chore(release): <version>`. Aparte de
*`chore(changelog): …` mantenimiento,  es el cambio único  que puede editar [*CHANGELOG.*md](../../CHANGELOG.md).

Editar el repositorio es [*`VERSION`](../../VERSION) lima. Uso el [*versioning *guide](../../CONTRIBUTING.md#versioning)
a mapa la versión de Pitón a *npm *semver y el *Git etiqueta.

```bash
pnpm version:sync
pnpm version:check
python3 agent-plugins/tools/render_manifests.py
uv sync --locked --reinstall-package visionset
uv run python scripts/export_openapi.py
```

*Reinstalling *refreshes El envase editable *metadata utilizó por el *OpenAPI generador. Una versión-actualizaciones
de golpe único *`info.version` en *`openapi.json`. El generado *TypeScript el cliente se puede quedar sin cambios
porque  consume el *API operaciones y *schemas.

Entonces girar el [emisión-nota *fragments](../../changelog.d/README.md) a la sección de la versión,
con la cita de emisión declaró explícitamente:

```bash
node scripts/changelog.mjs preview --date 2026-12-05
node scripts/changelog.mjs assemble --date 2026-12-05
```

*`preview` Imprime la sección y escribe nada. *`assemble` Escribe *`## [<VERSION>] — <date>` bajo
*`## [Unreleased]`, agrupado por la categoría con cada asunto enlazó, lleva sobre cualquier resumen de emisión
escrito bajo *`## [Unreleased]`, señala el *`[Unreleased]` comparación en la etiqueta nueva, y elimina
exactamente los fragmentos  escribió, todo en el árbol laborable para la petición de atracción de la emisión para cometer.
 Rechaza un fragmento nulo, una cita desaparecida, un vacío *`changelog.d/` y una versión que ya
tiene una sección, y cambia nada cuando él , así que no puede escribir una emisión dos veces. Un fragmento
fusionado después de que estancias de asamblea en *`changelog.d/` para la emisión próxima. Publicó las secciones nunca son reescritas.

*Re-Base *`MAX_WHEEL_BYTES` en *`tests/packaging/test_wheel.py` en la misma petición de atracción si el resumen del trabajo de rueda asoma el *headroom ha encogido; la póliza es en [CONTRIBUYENDO.*md](../../CONTRIBUTING.md#the-wheel-size-ceiling).

### 2. Corrido los controles de emisión

Seguir el [emisión *gate](../../CONTRIBUTING.md#the-release-gate) y marca seguro CI es verde para el
cometerte  etiqueta. Ejercicio el construyó artefactos localmente:

```bash
bash scripts/build_dist.sh
VISIONSET_REQUIRE_WHEEL=1 uv run pytest tests/packaging
uv run python examples/thirty_minute_flow.py
bash scripts/verify_npm_packages.sh
```

Las pruebas de embalaje instalan el llenos locales-inferencia *runtime con *`--no-cache`, así que el *temp el directorio necesita que mucho espacio libre; punto *`TMPDIR` en otro *filesystem si  es corto. Un fallando *`uv` la llamada ahora imprime su propio *stderr.

*`build_dist.sh` Primeras carreras *`pnpm install --frozen-lockfile` no-interactivamente, así que un limpios *checkout necesita no separado instala paso; un fallado instala para la complexión antes de que cualquier cosa está compilada. También escribe *`dist/SHA256SUMS` para la rueda y *sdist. Las pruebas de embalaje rechazan una rueda que no lo empareja, y #CI controles él otra vez antes de probar cada versión de Pitón.

*`tests/packaging` Instala la rueda bajo *`uv.lock`  alfileres, el cual protege la prueba de una dependencia libera nadie ha *vetted todavía y así que dice nada sobre qué *`pip install visionset` resuelve hoy. Corrido el otro medio en la rueda de candidato:

```bash
python scripts/verify_public_install.py --report public-install.md
```

 Instala la rueda con sencillo *`pip` a un vacío *venv, sin constreñimientos, *override, frescos-abajo o *cache, entonces comprueba *`pip check`, *`visionset --version`, *`init`, proyecto y *schema creación, *ingest, *`inference providers --json` y el servido *`/health` y *`/app/`. El informe graba la #programa, intérprete y cada versión resuelta, y verifica sólo la máquina  corrió encima.  Descarga la inferencia entera *runtime, así que  es una emisión -paso de candidato y no separar de rutinario CI. Corrido lo otra vez cuándo una emisión de dependencia está sospechada de romper instala, y adosar el informe a la evidencia del candidato.

### 3. Etiqueta la emisión

Set *`release_tag` al *`v`-prefijado *npm la versión producida por *`pnpm version:sync`. Confirmar el *tagged
comete contiene el pretendido *`VERSION` antes de pulsar.

```bash
release_tag="v$(node -p 'require("./frontend/ui-core/package.json").version')"
git tag "$release_tag"
git show "$release_tag:VERSION"
git push origin "$release_tag"
```

### 4. Publica a *PyPI y *GitHub

Despacho [el *PyPI *workflow](../../.github/workflows/publish-pypi.yml) contra la etiqueta de emisión. El
*workflow rechaza un *ref aquello no es la etiqueta derivada de *`VERSION`, entonces construye la rueda y distribución
de fuente de aquel *ref y les carga a través de *PyPI Confió en Publicar. Él también complexiones y comprueba
el *Gemini archivo de prórroga, en una carrera seca también, y carga él con su *`SHA256SUMS` como el *workflow
artefacto *`gemini-extension-<tag>`.

 Seca-carreras por *default: el *`dry-run` la entrada es *`true` a no ser que  lo pusiste a *`false`, y unas complexiones de
carrera secas y comprueba los artefactos pero carga nada a *PyPI. Corrido lo una vez como carrera seca, entonces despacho él otra vez
con el cargar habilitado.

```bash
gh workflow run publish-pypi.yml --ref "$release_tag"
gh workflow run publish-pypi.yml --ref "$release_tag" -f dry-run=false
```

Después del *workflow tiene éxito, crear el *GitHub Emisión para la misma etiqueta. Sus notas son la versión  está
reunido sección de [*CHANGELOG.*md](../../CHANGELOG.md), El cual *`notes` las huellas con enlaces relativos hicieron
absolutas a la etiqueta. La orden abajo crea una emisión estable. Añade *`--prerelease` sólo cuándo la
versión es un *prerelease (*`b`, *`a`, *`rc` o *`dev` en *`VERSION`); una versión estable nunca tiene que ser marcada
uno.

Adosar el *Gemini archivo de la carrera editorial. Las dos limas son los mismos bytes  bajo el
*`linux.` y *`darwin.` nombres *Gemini selecciona una ventaja por. Adosa nada más bajo un nombre que inicios
con otra #programa, y no adosa el archivo bajo un *unprefixed nombre luego a otras ventajas,
porque *Gemini entonces cae atrás a la fuente *tarball, los cuales no pueden instalar.

```bash
run_id=$(gh run list --workflow publish-pypi.yml --branch "$release_tag" --status success \
  --limit 1 --json databaseId --jq '.[0].databaseId')
rm -rf dist-gemini
gh run download "$run_id" -n "gemini-extension-$release_tag" -D dist-gemini
(cd dist-gemini && sha256sum --check --strict SHA256SUMS)
npm_version="${release_tag#v}"
node scripts/changelog.mjs notes > notes.md
gh release create "$release_tag" --verify-tag \
  --title "VisionSet $(cat VERSION)" --notes-file notes.md \
  "dist-gemini/linux.visionset-gemini-extension-$npm_version.tar.gz" \
  "dist-gemini/darwin.visionset-gemini-extension-$npm_version.tar.gz"
```

La complexión es reproducible, tan *`python3 agent-plugins/tools/build_archive.py --out-dir <empty dir>`
del *tagged *checkout es un control independiente: su primera línea de salida, el digerir del
*uncompressed alquitrán, el mosto igual el en el *workflow  "Complexión y comprobar el *Gemini CLI archivo
de prórroga" paso. Compara que línea más que el comprimió limas, cuyos bytes pueden diferir con el
*zlib en la máquina.

### 5. Publicar el *npm envases

Despacho [el *npm *workflow](../../.github/workflows/publish-npm.yml) contra la misma etiqueta.  Aplica
el mismo control de etiqueta como el *PyPI *workflow, empaqueta los envases, comprueba que sus dependencias resuelven
a versiones concretas, y les publica en orden de dependencia que utiliza *npm Confió en Publicar.

Él también seco-carreras por *default. Una carrera seca pasa *`--dry-run` a cada *`pnpm publish`, así que los envases están
empaquetados y comprobados pero no cargados. Pase *`-f dry-run=false` para publicar. El "Resolver el *dist-paso"
de etiqueta imprime la etiqueta los envases serán publicados debajo.

```bash
gh workflow run publish-npm.yml --ref "$release_tag"
gh workflow run publish-npm.yml --ref "$release_tag" -f dry-run=false
```

### 6. Verifica él de exterior

Uso directorios frescos tan locales *workspace envases y editables instala no puede enmascarar un problema
de embalaje. Corrido estas órdenes del *tagged *checkout después de ambos *workflows llegada:

```bash
python_version=$(cat VERSION)
npm_version=$(node -p 'require("./frontend/ui-core/package.json").version')

(
  cd "$(mktemp -d)"
  uv venv
  uv pip install --no-cache "visionset==$python_version"
  .venv/bin/visionset --version
  .venv/bin/visionset format list
  .venv/bin/visionset init ./workspace
  .venv/bin/visionset server --workspace ./workspace
)

(
  cd "$(mktemp -d)"
  npm init -y >/dev/null
  npm install --no-save "@visionset/ui-core@$npm_version"
  node -p 'require("./node_modules/@visionset/ui-core/package.json").dependencies'
)
```

Para *Gemini CLI, instalar el archivo publicado en un *throwaway perfil, nombrando la etiqueta porque *Gemini
nunca selecciona un *prerelease como la emisión más tardía. Esto necesita una carpeta confiada en y un *workspace:

```bash
GEMINI_CLI_HOME="$(mktemp -d)" gemini extensions install https://github.com/Robomous/VisionSet --ref "$release_tag" --consent
```

Mientras las carreras de servidor, abiertos *`http://127.0.0.1:8000/app` y confirmar las cargas de aplicación del navegador. Parón el
servidor para continuar al *npm control. El instalado *ui-envase de núcleo tendría que listar versiones concretas
de *annotator y medios de comunicación. Si *npm regresa un 404 inmediatamente después de editorial, *retry después de que replicación
de registro ha tenido tiempo para completar.

## Candidatos de emisión y el ir/no-ir

Probando una emisión y verificando un publicado uno contesta cuestiones diferentes, así que  están mantenidos aparte.

**Antes de que publicación**, un candidato de emisión es un clavado comete. Complexión la rueda, *sdist y *npm
*tarballs de aquel cometer y correr las pruebasdeartefacto instalado contra aquellas limas, no contra el
árbol de fuente. El candidato está atado a la etiqueta derivada de *`VERSION`, y un cambio al cometer
lo hace un candidato nuevo cuyos inicios de evidencia encima. El publicar *workflows seco-corrido por *default así que la
complexión y los controles pueden ser repetidos sin cargar, pero una carrera seca está atada a la etiqueta también: ambos
*workflows residuos cualquier *ref otro que la etiqueta derivada de *`VERSION`. Antes de la etiqueta existe, ensaya con
*`scripts/build_dist.sh` y *`agent-plugins/tools/build_archive.py`; el seco los corre seguir la
etiqueta, el cual sigue el ir/no-ir abajo.

**Después de que publicación**, [paso 6*](#6-verify-it-from-outside) instala lo que los registros sirven. Sólo puede confirmar
 qué estuvo publicado. No lo puede deshacer.

La publicación necesita un separado *maintainer va/no-ir. Controles verdes, un índice de evidencia completo y una
carrera seca no lo autorizan. *Tagging, *dispatching con *`dry-run=false` y creando el *GitHub la emisión
sigue la decisión; no lo hacen.

### Lista de control de aceptación

Corrido esto en el candidato clavado, en orden, y adosar cada salida a la evidencia del candidato. Cualquier
cambio al cometer lo retoma. Cada paso nombra lo que un pase significa.

| # | El paso | Manda | Un pase es |
| --- | --- | --- | --- |
| 1 | puertas de Repositorio | *`bash scripts/check.sh` | Cada grupo sale 0 y CI es verde en el cometer |
| 2 | Artefactos | *`bash scripts/build_dist.sh`, entonces *`VISIONSET_REQUIRE_WHEEL=1 uv run pytest tests/packaging` | Los partidos de rueda *`dist/SHA256SUMS` y la rueda instalada sirve la aplicación |
| 3 | Público instala | *`python scripts/verify_public_install.py --report public-install.md` | Llanura *`pip` resuelve la rueda, *`pip check` es limpio, y *init, *ingest, *`inference providers` y *`/app/` respuesta |
| 4 | *Upgrade de la emisión anterior | Abre un *workspace escrito por la emisión anterior con el candidato, entonces *`visionset workspace verify` en el *pre-copia de seguridad de migración y *`visionset release verify` en cada emisión | Las carreras de migración después de su copia de seguridad, la copia de seguridad verifica, ninguna verificación de emisión *regresses ([*upgrading](recovery.md#upgrading); el [*workspace *upgrade *checks](#the-workspace-upgrade-checks) abajo) |
| 5 | inferencia Real | *`python scripts/verify_real_inference.py --out evidence --wheel dist/<wheel> --devices cpu` con la rueda de candidato instalada ([*how](inference.md#real-inference-on-demand)) | Cada modelo pasa su *IoU el piso y su emisión verifica; añadir cada *GPU a *`--devices` para  alegarlo |
| 6 | Real siguiendo | *`python scripts/verify_real_tracking.py --photo <photo> --photo-licence <licence> --phrase <word> --out evidence --devices cpu` | La carrera propone uno sigue sobre cada #puesto, una segunda carrera propone el mismo *ids, y aceptando dos veces escribe una vez |
| 7 | modelo de Navegador | *`VISIONSET_WEBGPU=1 VISIONSET_REQUIRE_WEBGPU=1 VISIONSET_REQUIRE_BROWSER_MODELS=1 pnpm --filter @visionset/browser-inference test:browser` | Ambos pase de proveedores de la ejecución; sin ellos la reclamación de emparejar está caída ([*evidence](inference.md#browser-execution-evidence)) |
| 8 | *Plugins | *`bash scripts/check.sh agent-plugins` | El pase de pruebas de contrato de fardo; el instalar las rutas de cada clienta son *rechecked de [el *plugin *guide](../../agent-plugins/README.md#install) |
| 9 | Documentación | *`uv run pytest tests/docs tests/formats/test_support_matrix_doc.py`, *`pnpm test` (el enlace y *sidebar puertas) y *`bash scripts/check.sh docs` | Los enlaces, el *sidebar y el sitio construido resuelve; el [apoyo *matrix](support-matrix.md) clavó cometer y la versión está adelantada al candidato |
| 10 | Secuencia y *curation *workflows | *`uv run pytest tests/examples/test_sequence_workflow.py tests/examples/test_sequence_workflow_cli_mcp.py tests/examples/test_curation_reports_read_only.py tests/docs/test_executable_examples.py` | Reseña, *stale rechazo, anulación y el *curation informa' y *analytics' leído-pase de comportamiento único en cada superficie, y el documentó los ejemplos corridos. Cada [apoyo *tier](surfaces.md#support-tiers) la celda empareja el candidato: cada *`unavailable` la celda nombra su asunto abierto o dice que ningún asunto lo sigue todavía, y cada *`pending` la celda ha aterrizado y cambiado *tier o es todavía marcado pendiente |

Pasos 5 a 7 necesidad descargó pesos y, para *GPU y *WebGPU reclamaciones, aquel hardware. No son en
CI. Un paso que no puede correr está grabado como no corrido, y la reclamación  apoya está caído de las
notas de emisión y la matriz de apoyo más que infirió.

### El *workspace *upgrade controles

Paso 4 portadas el *Alembic *cutover. Corrido estos en el candidato clavado con el resto de la
lista de control; un fallo bloquea el candidato.

| El control | Manda | Un pase es |
| --- | --- | --- |
| Una cadena de revisión | *`uv run python scripts/check_revisions.py`, y en CI *`--against <base commit>` | Una jefa, una revisión total-a-mesa de formato, ningún *schema drift, y cada lima de revisión empareja su grabado *hash: una revisión liberada nunca es editada, rebautizado o sacado ([*persistence](persistence.md#changing-the-schema-after-the-baseline)) |
| El *kernel *upgrade matriz | *`uv run pytest tests/kernel/test_workspace_upgrade.py tests/kernel/test_workspace_activation.py tests/kernel/test_workspace_bridge.py -q` | Cada liberado *fixture *upgrades con sus filas, *blobs y ambos marcadores intactos, un repetidos abiertos hace ninguna obra, la copia de seguridad restaura, y un interrumpido *upgrade deja el *workspace totalidad |
| La rueda instalada | *`bash scripts/build_dist.sh`, entonces *`VISIONSET_REQUIRE_WHEEL=1 uv run pytest tests/packaging/test_installed_released_workspaces.py tests/packaging/test_installed_revision_chain.py -q` | El *packaged revisiones, no el árbol de fuente es, *upgrade el liberado *workspaces y emparejar el manifestar |
| medida de Rueda | el *`test_wheel.py` prueba de medida en *`tests/packaging`, con *`MAX_WHEEL_BYTES` *re-basado en la emisión-petición de atracción de la preparación ([el *ceiling](../../CONTRIBUTING.md#the-wheel-size-ceiling)) | La rueda, limas de revisión incluyeron, es bajo las Fronteras |
| de techo | *`uv run pytest tests/architecture` y *`uv run lint-imports` | *Alembic estancias dentro del adaptador de persistencia y ninguna revisión importa el ámbito |
| Un real *upgrade | Copia un *workspace escrito por la emisión anterior, carrera *`visionset project list` en la copia, entonces *`visionset workspace verify` en el nuevo *`backups/pre-migration-*` directorio, *`visionset workspace restore <backup> <new directory>` y abrir el restaurado uno | El primer abierto tomó una copia de seguridad y un segundo tomó ninguno; la copia de seguridad verifica; el restaurado *workspace lleva la emisión anterior  *`format_version` y no *`alembic_version` mesa, y el candidato *upgrades lo otra vez ([*recovering](recovery.md#rolling-an-upgrade-back)) |
| Ningún *downgrade | Abrir la copia emigrada con la emisión anterior | *`WORKSPACE_FORMAT_TOO_NEW`, la lima sin cambios ([*recovering](recovery.md#opening-a-migrated-workspace-with-an-older-visionset)) |

*SQLite Es la base de datos soportada única en 0.3.1; el candidato alega no otro motor
([*SQLite *boundary](architecture/backend/sqlite-boundary.md)).

### Índice de evidencia

Uno rema por puerta. Una puerta está grabada cuándo su evidencia nombra el clavado comete, las órdenes corridas con
sus resultados, las limitaciones sabidas, y la petición de atracción o récord de decisión. El
[apoyo *matrix](support-matrix.md) es la página el candidato está juzgado en contra.

| La puerta | que Sigue Estado | de | Evidencia del asunto |
| --- | --- | --- | --- |
| Alcance y matriz de apoyo congelados | [#1311*](https://github.com/Robomous/VisionSet/issues/1311) | [Apoyo *matrix](support-matrix.md) versión 2, ratificó 2026-12-01 en *`30140db9`; [#1418*](https://github.com/Robomous/VisionSet/pull/1418) | matriz |
| de Apoyo Grabado empareja el candidato | [#1311*](https://github.com/Robomous/VisionSet/issues/1311), [#2112*](https://github.com/Robomous/VisionSet/issues/2112) | El 0.2.0 cambio reconcilió cada fila del [apoyo *matrix](support-matrix.md) contra *`431d71cc`. El 0.3.0 una versión comprobada números y la listanosoportada contra *`5884737d`, no la evidencia detrás de cada fila, y el 0.3.1 uno hizo igual contra *`e6abab89`. Versión 2 estancias el encabezamiento ratificado hasta un *maintainer ratifica versión 3 y adelanta el clavado comete | En progreso |
| 0.2.0 puertas de candidato | [#1711*](https://github.com/Robomous/VisionSet/issues/1711) | Dos carreras más tempranas *predate partes del candidato. El primero, en *`2eb37ed9` (base *`431d71cc`), corrió antes de mapas de profundidad obtenidos principales ([#1714*](https://github.com/Robomous/VisionSet/issues/1714)); el segundo, en *`2a05769d` (base *`76fe5bbd`, mapas de profundidad incluidos), está grabado abajo. Principal desde entonces ha obtenido [#1796*](https://github.com/Robomous/VisionSet/issues/1796) y la rama era *rebased a *`a6edc09b`:  añade migración 37, así que el *workspace el formato es ahora 37, y manifestar versión 17, el origen de profundidad y el *`--exclude-estimated-depth` publica opción. El *upgrade y ensayo de migración (formato 31 a 36), embalaje, público-instalar y *`scripts/check.sh` los resultados abajo no cubren aquel cambio y tiene que ser *re-corrido en el candidato final, como mosto el navegador y resultados de inferencia. Linux *x86_64, Pitón 3.13. Pasado en *`2eb37ed9`, antes de que mapas de profundidad: *`pnpm -r build` y *`pnpm test`; *`scripts/check.sh` (Pitón 15458 pasó, *Playwright *suites ejecutado); *`scripts/build_dist.sh` con verificó *`SHA256SUMS`; *`examples/thirty_minute_flow.py`; *`scripts/verify_npm_packages.sh`; *`verify_public_install.py` (*`pip check` limpio, versión, *init, *ingest, *`/health`, *`/app/`, *`[onnx]` extra) y el documentado optar-fuera; *upgrade de un real 0.1.0 *workspace (formato 31 a 35) con *pre-copia de seguridad de migración, *`workspace verify`, *`release verify`, restaura, y 0.1.0 rechazando el emigrado *workspace; *Gemini los archivos reproducibles; *npm bandas en concretos 0.2.0 dependencias; inferencia real para *SlimSAM y SAM 2.1 en *cpu y *cuda; navegador *EfficientSAM-*Ti con *`VISIONSET_WEBGPU=1 VISIONSET_REQUIRE_WEBGPU=1 VISIONSET_REQUIRE_BROWSER_MODELS=1` (19 pasó, *WebGPU ejecutado en un *NVIDIA adaptador). En *`2eb37ed9`, *`tests/packaging`: uno prueba, *`test_reinstall_and_uninstall_leave_the_workspace_untouched`, falló una vez en la carrera llena en *`uv pip install --no-cache --reinstall` con la causa no captada, entonces pasado dos veces en su propio; tratado como inexplicado y *unreproduced. En *`2a05769d`: *`pnpm -r build` y *`pnpm test` pasado (6277 y 241 pruebas). *`scripts/check.sh` Fallado uno da un paso sólo, el *annotator y fin de aplicación-a-paso de fin: 8 *`browserSuggestion` *Playwright las pruebas fallan cuándo localmente construidos *EfficientSAM-*Ti los artefactos son presentes, porque el *spec alfileres el modelo publicado *sha256 *hashes y una exportación local tiene medidas idénticas pero diferentes *hashe
*s; Con los artefactos ausentes el fin-a-acabar *suite pasado (451 pasó, 12 *skipped). Pitón 15912 pasado y la puerta de documentación pasó. *`scripts/build_dist.sh` Con *checksums, *`examples/thirty_minute_flow.py` y *`scripts/verify_npm_packages.sh` pasó. *`tests/packaging`: 46 pasado y 1 falló, *`test_reinstall_and_uninstall_leave_the_workspace_untouched`, con *`Disk quota exceeded` escribiendo un descargado *CUDA rueda al directorio provisional de la máquina;  pasa con *`TMPDIR` en otro *filesystem, un límite de entorno, y el directorio entero no fue *re-corrido que manera. El público instala y el documentado optar-fuera pasó. El *upgrade de un real 0.1.0 *workspace de formato 31 a 36 con el *default local-inferencia *runtime pasado (*pre-copia de seguridad de migración, *`workspace verify`, emisión *hash, restaura, 0.1.0 rechazando el emigrado *workspace), y tan hizo los controles de profundidad: adosa, un manifestar versión 16 emisión verifica, profundidad *blobs contado por verificar, copia de seguridad y restaurar, un corrompido *blob cogido, y un *`depth-tiff` la exportación rechazada sin *`--allow-lossy`. *Gemini Los archivos reproducibles, *npm bandas y el *plugin el contrato pasó; inferencia real para *SlimSAM y SAM 2.1 en *cpu y *cuda pasó; el navegador *EfficientSAM-*Ti *WebGPU *suite pasado (19 pasado con las tres banderas de entorno). No corrido en *`2a05769d`: el *TIPSv2 *B/14 *DPT profundidad controldeinferencia real (ninguna orden documentada). También no corrido: inferencia real para las otras familias de modelo, reales siguiendo, por-cliente *plugin instala, el *desktop *UI prueba de humo, el RESTO, *MCP y navegador *workflows, y el principal CI, seguridad y controles de licencia. Cualquier cambio más tardío al candidato invalida el afectó filas, y el *rebase a *`a6edc09b` es uno. | Cerrado: 0.2.0 está publicado |
| 0.3.0 puertas de candidato | [#2112*](https://github.com/Robomous/VisionSet/issues/2112) | Linux *x86_64, Pitón 3.13, en la emisión-rama de preparación. Encima basar *`5884737d`: Pitón *suite 12965 pasó, 95 *skipped; *frontend pruebas y pelusa, *ruff, *mypy, contratos de importación, cadena de revisión, driftdelima generada, *plugin contrato y sitio de documentación pasaron; *`scripts/build_dist.sh` con verificó *`SHA256SUMS`; *`tests/packaging` 52 pasó; *`examples/thirty_minute_flow.py`, *`scripts/verify_npm_packages.sh` y *`verify_public_install.py` pasó; un proyecto vacío  *workspace escrito por el publicado 0.2.0 fue de formato 37 a 44 con una copia de seguridad, el cual verificado y restaurado, y 0.2.0 rechazó el emigrado *workspace. Después de un *rebase a *`94cb2fd3`, el cual cambia no *packaged lima: fin de aplicación-a-fin 326 pasó, 12 *skipped; ciclo de navegador 29 pasó; medios de comunicación 25 pasó; inferencia de navegador 6 pasó, 14 *skipped, sin artefactos de modelo o un *WebGPU adaptador. No corrido: inferencia real, real siguiendo, el modelo de navegador en *WebGPU, por-cliente *plugin instala. Estos resulta *predate [#2117*](https://github.com/Robomous/VisionSet/issues/2117), [#2118*](https://github.com/Robomous/VisionSet/issues/2118), [#2120*](https://github.com/Robomous/VisionSet/issues/2120) y [#2125*](https://github.com/Robomous/VisionSet/issues/2125), y los últimos un movimientos el *workspace formato a 45. Todo de él está repetido en el cometer a etiqueta | En progreso |
| 0.3.1 puertas de candidato | | Encima basan *`e6abab89`, en la emisión-rama de preparación. Linux *x86_64, Pitón 3.13: *`verify_public_install.py` pasado en la rueda de candidato. *macOS *x86_64: *frontend pruebas y pelusa, *ruff, contratos de importación, cadena de revisión, *plugin contrato, sitio de documentación, contenidos de rueda y medida, *`scripts/verify_npm_packages.sh` y *`examples/thirty_minute_flow.py` pasó. Un *workspace escrito por el publicado 0.3.0 abierto sin una migración o copia de seguridad, y 0.3.0 lo abrió otra vez excepto las recetas [*recovery](recovery.md#from-030) nombres. La Pitón llena, embalaje y navegador *suites es CI es, encima Linux. No corrido: inferencia real, real siguiendo, el modelo de navegador en *WebGPU, por-cliente *plugin instala. Todo de él está repetido en el cometer a etiqueta | En Seguridad |
| de progreso, intimidad y auditoría de dependencia | [#1320*](https://github.com/Robomous/VisionSet/issues/1320) | | No todavía grabó |
| Instalado-artefacto *SDK, RESTO, CLI y *MCP *conformance | [#1318*](https://github.com/Robomous/VisionSet/issues/1318) | | No todavía consumidores |
| Externos grabados y reales-datos *workflows | [#1322*](https://github.com/Robomous/VisionSet/issues/1322) | | No Durabilidad grabada |
| todavía, copia de seguridad, migración e interrumpió trabajos | [#1319*](https://github.com/Robomous/VisionSet/issues/1319) | | No todavía grabados |
| *Workspace migración | [#1922*](https://github.com/Robomous/VisionSet/pull/1922), [#1923*](https://github.com/Robomous/VisionSet/pull/1923) | El *`wheel (build, install, serve)` trabajo de CI carrera 50574266792 en *`a272e500`: *`VISIONSET_REQUIRE_WHEEL=1`, *`tests/packaging` 52 pruebas pasadas y ninguno *skipped, incluyendo *`test_installed_released_workspaces.py`. El [*workspace *upgrade *checks](#the-workspace-upgrade-checks) todavía corrido en el candidato de emisión final | En Actuación |
| de progreso y presupuestos de recurso | [#1321*](https://github.com/Robomous/VisionSet/issues/1321) | | No todavía grabados |
| *README y exactitud de documentación | [#1325*](https://github.com/Robomous/VisionSet/issues/1325) | | No todavía grabó |
| *Curation, afiliación y corrección-a-integridad de emisión | [#1326*](https://github.com/Robomous/VisionSet/issues/1326) | | No todavía grabado |
| Abierto-bug *triage | | | No Emisión grabada |
| todavía canal y *maintainer va/no-ir | | Propuesto: estable 0.3.1, publicado a *npm *`latest`. No aprobó | No todavía grabado |
| *P2 *deferrals ([#1250*](https://github.com/Robomous/VisionSet/issues/1250), [#1251*](https://github.com/Robomous/VisionSet/issues/1251), [#1252*](https://github.com/Robomous/VisionSet/issues/1252), [#1269*](https://github.com/Robomous/VisionSet/issues/1269)) | | [Apoyo *matrix](support-matrix.md) versión 2, obra futura aprobada 2026-12-01; [#1418*](https://github.com/Robomous/VisionSet/pull/1418); [#1251  diseño *gate](architecture/decisions/an-augmentation-is-a-registered-version.md#amendment-mixup-cutmix-and-copy-paste) | Grabó |

## *Rollback, *yank y *deprecation

Una versión publicada es inmutable, tan  hay no *rollback a un estado anterior. La corrección es una versión
nueva , cortado por los pasos encima, aquello *supersedes el malo un. Hasta que  embarca, las herramientas abajo limitan
quién elige arriba de la versión mala. Ninguno de ellos lo saca.

***PyPI.** *Yank La emisión de su página en pypi.org. Un *yanked la versión se queda descargable e instala
sólo cuándo pedido por un alfiler exacto como *`visionset==VERSION`, así que un *unpinned *`pip install` o
*`uv pip install` *skips lo. *Yanking Es reversible.

***npm.** Mark cada cual versión afectada *deprecated. Instalando  imprime el mensaje, y la versión
se queda *installable.

```bash
npm deprecate "@visionset/ui-core@$npm_version" "Use the corrected release. Reason: ..."
```

Un mensaje vacío aclara el *deprecation. Si la versión mala aguanta un *dist-etiqueta, movimiento la etiqueta a una versión
buena con *`npm dist-tag add "@visionset/ui-core@$good_version" latest`. Ambas órdenes necesitan un
autenticados *npm sesión, porque confió en publicar autoriza *`npm publish` sólo. Hacer igual para
cada de *`@visionset/annotator`, *`@visionset/media` y *`@visionset/ui-core` aquello embarcó la versión mala.

 No *unpublish.  Rompe cada instalar aquello clava la versión, y un número de versión inédito nunca
puede ser *reused.

Editar el *GitHub notas de Emisión para la etiqueta mala para nombrar la versión corregida, y dejar la etiqueta en
sitio.

## Lista de control de anuncio de la emisión

El anuncio está escrito después de que paso 6 pases, del publicó artefactos.  Declara:

- La versión exacta, en su *PyPI y *npm ortografías, y la etiqueta.
- El canal: estable o *prerelease, y el *npm *dist-etiqueta  estuvo publicado debajo.
- Un enlace al [apoyo *matrix](support-matrix.md) para qué  apoya.
- Cada secuencia y *curation la capacidad etiquetó *`supported`, *`experimental` o *`unavailable`,
  en las palabras y con los significados del [apoyo *tiers](surfaces.md#support-tiers), con el
  asunto cada *`unavailable` uno cita. Un *`pending` la celda está anunciada como pendiente, nunca tan soportado.
- Las limitaciones sabidas, enlazados de [*limitations](limitations.md), incluyendo cualquier puerta cuya evidencia
  graba un límite.
- El *upgrade nota: el *workspace formato y comportamiento de migración de la versión anterior, y cualquier
  cambio de ruptura bajo el [compatibilidad *rules](compatibility.md).
- Dónde para informar un problema.
