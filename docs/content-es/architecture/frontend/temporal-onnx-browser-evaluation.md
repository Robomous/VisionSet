# *Temporal *ONNX *graphs En el navegador: una evaluación

Esta página graba una evaluación, no una característica. [#1742*](https://github.com/Robomous/VisionSet/issues/1742)
pedido si secuencia publicada-capaz *ONNX *graphs - modelos que lleva memoria de un marco
de vídeo al próximo - puede correr en el *ONNX *Runtime complexión de Web
[*`@visionset/browser-inference`](browser-inference.md) alfileres, y lo que un objetivo de secuencia del navegador tendría que
resolver primero. [#1978*](https://github.com/Robomous/VisionSet/issues/1978) entonces pedido
si SAM propio del repositorio 2.1 pistas de exportación también en un navegador como el servidor hace.
Nada aquí está embarcado: sólo los guiones de evaluación cargan estos *graphs, ningún modelo está añadido a un
catalogar, y ningún peso es *bundled o comprometido. Toda la evidencia proviene una máquina con dos
*NVIDIA *GPUs, y las secciones abajo dicen qué  hace y no cubre.

El servidor-lado *counterpart es [SAM 2.1 máscara *propagation](../backend/model-admission.md#sam-21-mask-propagation),
el cual está admitido en *`cuda` y *`cpu` a través de *`Sam2VideoModel`. El objetivo de navegador hoy contesta
el punto apunta para imágenes solas sólo ([ejecución de navegador *evidence](../../inference.md#browser-execution-evidence)).

## Resumen

| Veredicto | de candidato | Por qué |
| --- | --- | --- |
| SAM 2.1 *Hiera-Minúsculo, *fp32, [el repositorio  propio *export](#open-steps) | **Ir en calidad de máscara,** en *WebGPU (uno *NVIDIA adaptador) y en *WebAssembly | [Está de acuerdo con el servidor *driver](#mask-quality-against-the-server-driver) a un malo *IoU de 0.9997 o mejor por objeto en el clip generado, y cumple el *IoU umbrales la #motor estuvo admitida con. Aproximadamente 0.3 *s por marco en *WebGPU una vez el banco de memoria es lleno y 16 *s en *WebAssembly, [en un ocupado *machine](#latency-with-a-growing-memory-bank). 191 MB |
| SAM 2.1 *Hiera-Minúsculo, *fp32 exportación de vídeo (*`square-zero-labs/sam2.1-tiny-video-onnx`) | **Va para una espiga de integración.** *WebGPU Verificado en *NVIDIA sólo: dos adaptadores en *Chrome, uno en *Firefox | Todo cinco *graphs carga y corrido en *WebAssembly y en *WebGPU; las salidas están de acuerdo con *ONNX *Runtime Pitón en *CPU a 2.4*e-4 o mejor en cada salida. Aproximadamente 0.21 *s por marco en *WebGPU como la suma del cuatro por-enmarcar *graphs, aproximadamente 6 a 7 *s en *WebAssembly. 190 MB |
| *EdgeTAM exportación de vídeo (*`jax-image-tools/edgetam-video-onnx`) | **Va para una espiga de integración.** *WebGPU Verificado en *NVIDIA sólo: dos adaptadores en *Chrome, uno en *Firefox | resultado Mismo con más pequeño *graphs: acuerdo 8.9*e-5 o mejor, aproximadamente 0.13 *s por marco en *WebGPU, 1.0 *s en *WebAssembly. 65 MB. Memoria dinámica-formas de banco |
| SAM 2.1 *Hiera-Minúsculo, *fp16 exportación de vídeo (*`diffusionstudio/sam2.1-tiny-video-onnx-fp16`) | **Ningún-entrar *Chrome en ambos *NVIDIA los adaptadores probaron; carreras en *Firefox 162** | *Chrome ofertas *`shader-f16` encima tampoco adaptador, tan *WebGPU residuos el *graphs explícitamente, en creación de sesión o en la primera carrera. [*Firefox Ofertas *it](#other-devices-and-browsers) encima uno de los mismos adaptadores y corre todo cinco, pero su *WebGPU es fuera por *default encima Linux. *WebAssembly Les corre, en 153 *s para uno *encoder pase |
| *Cutie y *XMem (*`hkchengrex/Cutie-onnx`, *`hkchengrex/XMem-onnx`) | **No evaluado; *deferred** | El *graphs barco sin sus pesos y necesitar una aplicación-el lado reconstruye y bucle de marco. Uno *weightless *Cutie *graph corrió. El *Cutie *README pide *ONNX *Runtime Web 1.30 o más tarde; este repositorio clava 1.29.0 |
| *`onnx-community/sam2.1-hiera-tiny-ONNX` Y *`sam2-hiera-tiny-ONNX` | **No un candidato** | Sólo estos dos repositorios estuvieron inspeccionados; el más grande *`onnx-community` SAM 2 repositorios no fueron. Dos *graphs, *`vision_encoder` y *`prompt_encoder_mask_decoder`. Ninguna memoria *encoder, ninguna atención de memoria: solo-imagen sólo |

Para el tercer-exportaciones de fiesta, un ir significa el *graphs ejecutar y acordar numéricamente con una remisión encima
uno *setup, de entradas aleatorias. No es una declaración aproximadamente siguiendo calidad, sobre las exportaciones'
*provenance, o sobre cualquier otro *GPU, #motor o navegador. La filadeexportación propia es el único uno aquello
siguió un clip, un generado uno. [Qué no fue *verified](#what-was-not-verified) es parte de cada
veredicto.

## Candidatos

Buscado en el *Hugging Cara *Hub para SAM 2 / SAM 2.1 exportaciones de vídeo, memoria-exportaciones de atención,
*EdgeTAM, *EfficientTAM, *XMem, *Cutie y SAM 3 rastreadores. Cada repositorio abajo es un tercer-exportación
de fiesta. La licencia es el repositorio   propio *`license` etiqueta, no una lectura de los pesos' plazos, el cual es
la cuestión  [*admission](../backend/model-admission.md) respuestas para un modelo  apechuga con.

| Repositorio | etiqueta de | Licencia de revisión Clavada | *Graphs y las medidas | Utilizaron aquí |
| --- | --- | --- | --- | --- |
| *`square-zero-labs/sam2.1-tiny-video-onnx` | *`3b2984dd865f6e9d2cc6aed0be6a5a5c2eb352ce` | apache-2.0 | *`vision_encoder` 134.3 MB, *`mask_decoder` 17.8 MB, *`memory_encoder` 5.6 MB, *`memory_attention` 32.3 MB, *`pointer_tpos` 67 *KB; 190.1 MB en todo | sí |
| *`diffusionstudio/sam2.1-tiny-video-onnx-fp16` | *`66673b5db39371b7dd7847f4d3bc0d4f4179b79e` | apache-2.0 | el mismo cinco *graphs en 512 por 512 entrada, 58.4 + 8.9 + 2.8 + 13.0 MB + 34 *KB; 83.2 MB | sí |
| *`jax-image-tools/edgetam-video-onnx` | *`8ca3d3e4169938e65b552cdf14542fde25e8badb` | apache-2.0 | *`vision_encoder` 19.8 MB, *`mask_decoder` 17.8 MB, *`memory_encoder` 6.7 MB, *`memory_attention` 20.9 MB; 65.2 MB | sí |
| *`hkchengrex/Cutie-onnx` | *`17415ff162bc734ac6e24d09b6923a1efde03ee1` | *MIT | cinco *graphs de 8 a 91 *KB (el repositorio también embarca un *`object_transformer.f16.onnx`, no probado) y *`weights.bin` 29.0 MB; 29.4 MB para el repositorio entero que incluye el medio-precisión *graphs, manifiesta y guiones de exportación | un *graph |
| *`hkchengrex/XMem-onnx` | *`fd48cca1faa2dd9faedf57a5785db2afbe37c7f6` | *MIT | cuatro *graphs de 27 a 98 *KB y *`weights.bin` 62.4 MB; 62.9 MB | *op análisis sólo |
| *`onnx-community/sam2.1-hiera-tiny-ONNX` | *`b9034919d2d898944252ac8984061e0efa48ed21` | apache-2.0 | *`vision_encoder` 134 MB y *`prompt_encoder_mask_decoder` 21 MB (*fp32, dato externo) más *quantized variantes | ningún: no *temporal |

Visto en la búsqueda y no descargado: *`PRVSM01/sam2.1-memory-attention-dynamic-ONNX` (una atención
de memoria *graph y un descodificador sólo, ninguna memoria *encoder), *`auiphc/sam2.1-tiny-video-onnx` (el
*`square-zero-labs` *graphs otra vez más *int8 variantes), *`diarizeapp/`, *`obraia/` y *`jax-image-tools/`
SAM 2.1 repositorios Minúsculos, el *`diffusionstudio` pequeños, base-plus y grande *fp16 exportaciones, y
*`onnx-community/sam3-tracker-ONNX` (un 1.9 *GB *fp32 *encoder, sobre la medida estas descargas de evaluación).
SAM más grande 2.1 variantes no fueron evaluadas. Cada *graph medido en esta página es una tercera fiesta  es, exceptúa en
[calidad de Máscara contra el servidor *driver](#mask-quality-against-the-server-driver), el cual mide SAM propio del
repositorio 2.1 exportación Minúscula y ninguno del *graphs en esta mesa.

El *`square-zero-labs` repositorio  *README describe el bucle de seguir una aplicación tiene que escribir
alrededor de su *graphs: un banco de memoria de forma fija (hasta 7 memorias de marco, la memoria de condicionante,
16 punteros de objeto, acolchados por duplicación), un *temporal posicional codificando mesa en
*`constants.json`, y la oclusión manejada en-*graph por *`object_score_logits`. La asamblea de banco es
código anfitrión , en Javascript aquí. Aquel bucle no **fue** escrito o estar en cartelera esta evaluación.

## Protocolo

Herramientas: *Chrome 145 (canal estable) encabezó, Linux *x86_64, *NVIDIA *Blackwell-clase *GPU a través de *Vulkan
y ÁNGULO (*`--enable-unsafe-webgpu --enable-features=Vulkan,WebGPU --use-angle=vulkan
--ignore-gpu-blocklist`); *`onnxruntime-web` 1.29.0, la versión
*`frontend/browser-inference/package.json` alfileres, cargados como el *`ort.webgpu.bundle.min.mjs` complexión con
el *`asyncify` *WebAssembly artefactos, el mismo par las copias de envase; Pitón *`onnx` 1.23 y
*`onnxruntime` 1.32.0 (*CPU) para el análisis estático y la remisión. *Headless El cromo tiene no
*WebGPU adaptador cuándo esta carrera estuvo hecha, así que su *WebGPU los resultados son de un navegador encabezado. La página estuvo servida
con *`Cross-Origin-Opener-Policy: same-origin` y *`Cross-Origin-Embedder-Policy: require-corp`, así que
el roscado *WebAssembly la complexión era disponible.  Corrió en el hilo principal de la página, no en el trabajador del envase. La cuenta de hilo y la semilladeentrada aleatoria de la carrera original no fue grabada; el [comprometido *harness](#reproducing) huellas tanto, así que un *re-corridos les llena en.

1. **Alfiler y *fetch.** Resolver cada repositorio  *`sha` de *`https://huggingface.co/api/models/<repo>`,
   limas de lista y medidas de *`.../tree/<sha>?recursive=1`, descarga cada lima de
   *`https://huggingface.co/<repo>/resolve/<sha>/<path>` a un directorio de arañazo fuera de cualquier
   repositorio, récord *SHA-256.
2. **Análisis estático.** Para cada *graph, carga con *`onnx.load(path, load_external_data=False)` y
   grabar el *opset, entrada y formas de salida (dimensiones simbólicas por nombre), el número de
   *initializers aguantado en dato externo, y un histograma de *`(domain, op_type)` que también anda
   *subgraphs:

   ```python
   import collections, onnx


   def histogram(graph, counts=None):
       counts = counts if counts is not None else collections.Counter()
       for node in graph.node:
           counts[(node.domain or "ai.onnx", node.op_type)] += 1
           for attr in node.attribute:
               if attr.type == onnx.AttributeProto.GRAPH:
                   histogram(attr.g, counts)
               elif attr.type == onnx.AttributeProto.GRAPHS:
                   for sub in attr.graphs:
                       histogram(sub, counts)
       return counts


   histogram(onnx.load("<graph>.onnx", load_external_data=False).graph)
   ```

3. **Cobertura de operador.** *Fetch, en *ONNX *Runtime etiqueta *`v1.29.0`,
   *`js/web/docs/webgpu-operators.md` y el *`CPUExecutionProvider` sección de
   *`docs/OperatorKernels.md`, y comprobar cada *`ai.onnx` operador contra el *opset cada *graph
   declara (17). Estos documentos dicen que qué está registrado, no qué un particular *graph  las formas
   y los tipos tomarán, así que paso 4 es la prueba.
4. **Remisión y entradas.** Para cada *graph, generar entradas de una semilla fija con el declaró
   formas (las dimensiones simbólicas fijadas a un valor declarado: uno señala, 16 punteros, 1,024 memoria
   espacial *tokens, 64 puntero *tokens), corrido *ONNX *Runtime Pitón en *CPU, y escribir entradas y salidas
   como crudos poco-*endian limas. Las entradas son aleatorias, no marcos de un vídeo.
5. **Carrera de navegador.** Para cada *graph y cada cual de *`wasm` y *`webgpu`, en una sesión fresca: crea él
   con *`executionProviders: [<ep>]` y *`graphOptimizationLevel: "all"`, tiempo la creación, corrido
   una vez tan tibio-arriba, carrera cinco más tiempo y tomar el *median (*`RUNS=1` después del tibio-arriba dónde una carrera
   era minutos  mucho tiempo, el cual está declarado en la mesa), comparar cada salida con la remisión de Pitón
   como la diferencia absoluta máxima, cuenta valoresnofinitos, entonces comparar el *`wasm` y *`webgpu`
   salidas con cada otro. La latencia incluye el tensor carga y el leído-posterior de cada salida al
   *CPU. La memoria es *`performance.memory.usedJSHeapSize` en la página, el cual excluye el *WebAssembly
   memoria lineal y *GPU *buffers y es sólo una señal áspera.
6. Un *`webgpu`-lista de proveedor único todavía deja *ONNX *Runtime operadores de sitio el *WebGPU carencias de proveedor
   en el *CPU; la carrera no graba donde cada nodo estuvo colocado.

## Aparato y *runtime matriz

| Navegador | *OS familiar | *GPU | Resultado | de Proveedor |
| --- | --- | --- | --- | --- |
| *Chrome 145, Linux | encabezado *x86_64 | *NVIDIA, *Blackwell, ningún *`shader-f16` | *`wasm` (la complexión roscada disponible) | Todo *fp32 *graphs carga y corrido. El *fp16 *graphs carrera, despacio |
| *Chrome 145, Linux | encabezado *x86_64 | *NVIDIA, *Blackwell, ningún *`shader-f16` | *`webgpu` | Todo *fp32 *graphs carga y corrido. Cada *fp16 *graph aquello contiene un *f16 *kernel está rechazado, ve bajo |
| *Chrome 145, *headless | Linux *x86_64 | *NVIDIA, *Lovelace, ningún *`shader-f16` | *`webgpu` | [Todo *fp32 *graphs carga y *run](#other-devices-and-browsers). Cada *fp16 *graph está rechazado, con los mismos errores tan en *Blackwell |
| *Firefox 162, *WebGPU girados encima | Linux *x86_64 | *NVIDIA, *Blackwell, ***`shader-f16` ofrecido** | *`webgpu` | [Todo *fp32 *graphs y todo cinco *fp16 *graphs carga y *run](#the-fp16-graphs-in-firefox) |
| *Firefox 162 | Linux *x86_64 | no utilizado | *`wasm` (4 hilos) | Todo *fp32 *graphs carga y corrido. El *fp16 *graphs no fue correr |
| *Firefox 162, *default Linux | de encuadres *x86_64 | *NVIDIA, *Blackwell | *`webgpu` | Rechazó: la página tiene no *`navigator.gpu` |
| Cualquier navegador en un integrado *GPU | | | | No corrido: esta máquina expone ninguno |
| Safari, *GPUs de otros fabricantes, otras #motor, otros sistemas operativos | | | | No corridos |

El dos *Chrome 145 encabezó las filas son la carrera original . El *Lovelace y *Firefox las filas eran
[medidos *later](#other-devices-and-browsers) con el arnés comprometido.

Tampoco el adaptador informa *`shader-f16` en *Chrome, y el *Blackwell uno hace en *Firefox. Así que la característica
depende en el navegador así como en el aparato y #motor, y  es qué decide el *fp16 filas.

## SAM 2.1 *Hiera-Minúsculo, *fp32 (*`square-zero-labs`)

*Opset 17, *IR 8, ningún dato externo, ningún operador fuera de *`ai.onnx`. Formas de entrada estática excepto
*`input_points` y *`input_labels` de *`mask_decoder` (*`num_points`) y *`pointer_tpos`
(*`num_pointers`). La entrada de banco de la memoria está fijada en *`[28736, 1, 64]`, así que atención de memoria tiene la misma forma de entrada en cada marco.

| *Graph | Los nodos | Distintos *ops | Fuera del *WebGPU mesa | *WASM crea, carrera (*median de 5) | *WebGPU crea, carrera (*median de 5) | Max *abs *diff *vs Pitón *CPU (*WASM, *WebGPU) | *WASM *vs *WebGPU |
| --- | --- | --- | --- | --- | --- | --- | --- |
| *`vision_encoder` | 636 | 26 | *`ConstantOfShape` | 0.87 *s, 2,192 *ms | 0.54 *s, 84.2 *ms | 6.6*e-6, 1.4*e-5 | 1.6*e-5 |
| *`mask_decoder` | 1,061 | 39 | *`ConstantOfShape`, *`Identity`, *`OneHot` | 0.19 *s, 43.3 *ms | 0.22 *s, 36.0 *ms | 2.2*e-4, 2.4*e-4 (salidas de magnitud 96 a 112) | 9.9*e-5 |
| *`memory_encoder` | 222 | 25 | *`ConstantOfShape` | 0.03 *s, 125.9 *ms | 0.10 *s, 11.4 *ms | 1.2*e-6, 2.4*e-6 | 2.6*e-6 |
| *`memory_attention` | 834 | 20 | *`ConstantOfShape` | 0.16 *s, 3,823 *ms | 0.25 *s, 79.0 *ms | 2.4*e-6, 3.1*e-6 | 3.3*e-6 |
| *`pointer_tpos` | 8 | 7 | ninguno | 6 *ms, 0.1 *ms | 52 *ms, 1.7 *ms | 4.8*e-7, 3.1*e-6 | 3.1*e-6 |

Ninguna salida aguantó un valornofinito en cualquier carrera. Un marco de seguir carreras *`vision_encoder`,
*`memory_attention`, *`mask_decoder` y *`memory_encoder` una vez cada cual: la suma del cuatro *medians es
aproximadamente 0.21 *s en *WebGPU y aproximadamente 6.2 *s en *WebAssembly. Aquello es una suma  de por separado midió *graphs
en entradas aleatorias, no un bucle medido, y  deja fuera de la asambleadebanco de lado anfitrión. Una carrera idéntica más temprana midió 3.2 *s para el *WebAssembly *encoder (suma de marco aproximadamente 7.0 *s, *WebGPU aproximadamente 0.20 *s); *WebAssembly *timings variado por hasta 47% entre carreras. *JS *heap Después de
crear una sesión era 100 a 160 MB, y 240 a 265 MB después del *encoder corrió; trata que como señal áspera sólo.

## *EdgeTAM (*`jax-image-tools`)

*Opset 17, *IR 8, ningún dato externo. *`memory_attention` Toma *`spatial_memory` y *`pointer_memory`
cuyas #periodo son simbólicas (*`spatial_len`, *`pointer_len`; 1,024 y 64 aquí), así que su coste y su
forma-especializado *WebGPU los programas varían con cuánta memoria los pases anfitriones. El descodificador contiene
un *`If` nodo.

| *Graph | Los nodos | Distintos *ops | Fuera del *WebGPU mesa | *WASM crea, carrera (*median de 5) | *WebGPU crea, carrera (*median de 5) | Max *abs *diff *vs Pitón *CPU (*WASM, *WebGPU) |
| --- | --- | --- | --- | --- | --- | --- |
| *`vision_encoder` | 827 | 23 | *`ConstantOfShape` | 1.06 *s, 396 *ms | 0.57 *s, 67.6 *ms | 7.9*e-6, 2.7*e-5 |
| *`mask_decoder` | 1,126 | 41 | *`ConstantOfShape`, *`Identity`, *`OneHot` | 0.20 *s, 48.2 *ms | 0.24 *s, 31.7 *ms | 4.6*e-5, 8.9*e-5 (salidas de magnitud 42 a 48) |
| *`memory_encoder` | 803 | 29 | *`ConstantOfShape`, *`Identity`, *`Mod` | 0.09 *s, 128 *ms | 0.15 *s, 11.2 *ms | 5.6*e-5, 4.3*e-5 |
| *`memory_attention` | 760 | 23 | *`ConstantOfShape` | 0.11 *s, 433 *ms | 0.16 *s, 17.3 *ms | 1.2*e-6, 1.2*e-6 |

Ningún valornofinito. La suma del cuatro *medians es aproximadamente 0.13 *s en *WebGPU y 1.0 *s en
*WebAssembly, con el mismo *caveats tan encima.

## SAM 2.1 *Hiera-Minúsculo, *fp16 (*`diffusionstudio`)

Mismo cinco *graphs en 512 por 512 entrada. Las entradas y las salidas son *`float32`; la precisión media es
interior , detrás de *`Cast` nodos. *Opset 17, ningún dato externo.

| *Graph | *WASM (Crea; carrera) | *WebGPU |
| --- | --- | --- |
| *`vision_encoder` | 0.24 *s; **152,682 *ms** *median de 5, *max *abs *diff *vs Pitón *CPU 4.0*e-2 en salidas de magnitud 1.4 | creación de sesión falla (abajo) |
| *`mask_decoder` | 0.67 *s; 1,973 *ms (uno corrido después de tibio-arriba), 3.9*e-2 en salidas de magnitud 41 | sesión creó; la carrera falla (abajo) |
| *`memory_encoder` | 0.04 *s; 6,526 *ms (uno corrido después de tibio-arriba), 2.0*e-3 | creación de sesión falla (abajo) |
| *`memory_attention` | 0.17 *s; 40,809 *ms (uno corrido después de tibio-arriba), 4.2*e-3 | sesión creó; la carrera falla (abajo) |
| *`pointer_tpos` | 9 *ms; 2.1 *ms *median de 5, 1.0*e-2 en salidas de magnitud 3.5 | sesión creó; la carrera falla en un *`Cast` a *f16 |

El *WebGPU los fallos son explícitos y llevar *ONNX *Runtime  texto propio; esto es qué estuvo regresado:

- Creación de sesión, *`vision_encoder` y *`memory_encoder`: *`Can't create a session. ERROR_CODE: 1,
  ERROR_MESSAGE: shader_helper.cc:401 GenerateSourceCode Program Transpose requires f16 but the
  device does not support it.`
- la primera carrera, *`mask_decoder`: *`failed to call OrtRun(). ERROR_CODE: 1, ERROR_MESSAGE: Non-zero
  status code returned while running Mul node. Name:'/shared_image_embedding/Mul' Status Message:
  shader_helper.cc:401 GenerateSourceCode Program Mul requires f16 but the device does not support
  it.`
- la primera carrera, *`memory_attention`: el mismo mensaje, para un *`Cast` el nodo nombró
  *`current_vision_position_embeddings__to_fp16`; *`pointer_tpos` falla la misma manera en su propio
  *`Cast`.

Dos asunto de consecuencias más del veredicto. Primero, **creando una sesión no es una sonda**: tres de
estos *graphs creado exitosamente y fallado en la primera carrera, así que un control de capacidad que parones en
*`InferenceSession.create` ofrecería un *graph que no puede contestar. Segundo, encima *WebAssembly el mismo
*graphs carrera correctamente pero coste 150 *s por *encoder pase, así que un *fallback a *`wasm` es técnicamente un pase
y prácticamente un colgar.  Corren donde *`shader-f16` está ofrecido,
[como *Firefox *shows](#the-fp16-graphs-in-firefox).

## Otros aparatos y navegadores

Medido encima 2026-12-23 para [#1979*](https://github.com/Robomous/VisionSet/issues/1979) con
[el comprometido *harness](#reproducing): el mismo *graphs (su *SHA-256 emparejó la carrera original es), el mismo
 *ONNX *Runtime versiones, semilla 1742, 4 *WebAssembly hilos, cinco carreras después de que uno tibio-arriba. *NVIDIA #Motor
620.73. Otra obra corría en la máquina (media de carga 3 a 5 encima 20 hilos).

- ***Chrome 145 en un *NVIDIA *Lovelace *GPU**, *headless. El *Vulkan *loader estuvo dicho para ofrecer sólo que *GPU
  (*`--gpu-device-id`), y el adaptador *ONNX *Runtime utilizó informado *`lovelace`. *Chrome Chocado cuándo
  abierto con una ventana en este *GPU.
- ***Firefox 162.0.1**, el establo chasquea envase, con una ventana. *WebGPU Es fuera por *default encima Linux y estuvo
  girado encima con *`dom.webgpu.enabled` y *`gfx.webgpu.ignore-blocklist`. *Firefox No nombra su
  adaptador; *`nvidia-smi` asomado su proceso en el *Blackwell *GPU, y  se quedó allí cuándo
  el *loader estuvo dicho para ofrecer sólo el otro un.

Cada celda es el *median carrera, entonces la diferencia absoluta más grande de *ONNX *Runtime Pitón en el *CPU
encima todas las  salidas.

| *Graph | *Chrome, *Lovelace, *WebGPU | *Firefox, *WebGPU | *Firefox, *WebAssembly |
| --- | --- | --- | --- |
| SAM 2.1 *fp32 *`vision_encoder` | 101 *ms, 9.8*e-6 | 420 *ms, 1.3*e-5 | 2,142 *ms, 8.4*e-6 |
| SAM 2.1 *fp32 *`mask_decoder` | 44 *ms, 8.8*e-5 | 801 *ms, 9.2*e-5 | 47 *ms, 1.1*e-4 |
| SAM 2.1 *fp32 *`memory_encoder` | 13 *ms, 2.9*e-6 | 100 *ms, 2.6*e-6 | 111 *ms, 1.2*e-6 |
| SAM 2.1 *fp32 *`memory_attention` | 114 *ms, 2.3*e-6 | 200 *ms, 2.1*e-6 | 3,825 *ms, 1.8*e-6 |
| SAM 2.1 *fp32 *`pointer_tpos` | 0.9 *ms, 3.6*e-6 | 100 *ms, 3.8*e-6 | 0.1 *ms, 7.2*e-7 |
| *EdgeTAM *`vision_encoder` | 67 *ms, 2.4*e-5 | 301 *ms, 2.4*e-5 | 322 *ms, 8.8*e-6 |
| *EdgeTAM *`mask_decoder` | 45 *ms, 3.4*e-5 | 801 *ms, 3.1*e-5 | 57 *ms, 1.5*e-5 |
| *EdgeTAM *`memory_encoder` | 13 *ms, 4.9*e-5 | 100 *ms, 4.2*e-5 | 119 *ms, 3.8*e-5 |
| *EdgeTAM *`memory_attention` | 22 *ms, 1.2*e-6 | 100 *ms, 1.1*e-6 | 421 *ms, 1.2*e-6 |

Ninguna salida aguantó un valornofinito. La suma del cuatro por-enmarcar *graphs es aproximadamente 0.27 *s para SAM 2.1 y
0.15 *s para *EdgeTAM en *Chrome en *Lovelace, 1.5 *s y 1.3 *s en *Firefox en *WebGPU, y 6.1 *s y 0.9 *s en
*Firefox en *WebAssembly.

- **Los descodificadores' las diferencias provienen semilla 3.** Con semillas 1742 ambas respuesta que ningún objeto es presente y
  llenar la máscara con una constante, así que acordando allí dice poco. Sus tiempos son de semillas 1742.
- ***Firefox  *WebGPU los tiempos no son el *GPU  velocidad.** Cada *median es cercano a un múltiplo de 100 *ms, incluso para
  *`pointer_tpos`, el cual toma 1 *ms en *Chrome. Aquello sugiere leer resultados atrás esperas para un 100 *ms
  *tick; la causa no fue confirmada. Como medido, *EdgeTAM es más rápido en *Firefox en
  *WebAssembly que en *WebGPU.

### El *fp16 *graphs en *Firefox

Todo cinco crea una sesión y corrido, sin valornofinito. En *Chrome en *Lovelace todo cinco falla tan
 hicieron en *Blackwell.

| *Graph | Crea, diferencia | más Grande corrida de Pitón en el *CPU | valor de salida más Grande |
| --- | --- | --- | --- |
| *`vision_encoder` | 0.23 *s, 401 *ms | 6.3*e-2 | 1.4 |
| *`mask_decoder` | 0.44 *s, 1,202 *ms | 0.87 | 107 |
| *`memory_encoder` | 0.07 *s, 200 *ms | 2.1*e-2 | 3.7 |
| *`memory_attention` | 0.17 *s, 100 *ms | 9.0*e-2 | 3.2 |
| *`pointer_tpos` | 0.05 *s, 100 *ms | 1.1*e-2 | 3.6 |

Estas diferencias son tres a cinco órdenes de la magnitud más grande que el *fp32 *graphs', en la gama
el *WebAssembly carrera del mismo *graphs asomado o hasta aproximadamente 20 tiempo encima lo. Cuentas de
precisión media para algunos de aquel; cuánto no fue separado. Si las máscaras son todavía bien bastante para seguir con no fue medido.

## *Cutie Y *XMem

*`image_encoder`, *`mask_encoder`, *`object_transformer`, *`decoder`, *`pixel_readout` (*Cutie) y
*`key`, *`value`, *`hidden`, *`decoder` (*XMem) es *opset 17 con cada operador en el
*`CPUExecutionProvider` mesa excepto *`Constant`, el cual tampoco listas de mesa y cuál no impidieron cualquier sesión de ser creado, y, aparte de *`TopK`, *`ConstantOfShape` y *`Constant`, en el
*WebGPU mesa.  Embarcan con cada *initializer en dato externo que el *`.onnx` punto de limas en pero
el repositorio no contiene: la página está esperada para reconstruir él de *`weights.bin` (*int8
por-salida-canal para los tensores grandes) utilizando *`manifest.json`, entonces pasarlo a
*`InferenceSession.create` como dato externo. El píxel y memoria de objeto y el bucle de marco son Javascript el
editor distribuye por separado. Aquello es un puerto , no una evaluación, y no fue empezado.

El la excepción es *`pixel_readout`, el cual no tiene ningún peso.  Contiene *`TopK`, el cual es ausente
del *WebGPU mesa de operador en *`v1.29.0`.  Creó y corrió en ambos *`wasm` y *`webgpu` en
1.29.0 en una medida sintética (1,024 entradas de memoria, un 16 por 16 mapa de característica), estando de acuerdo con Pitón a
1.5*e-7. Qué proveedor ejecutó el *`TopK` no fue grabado, y la nota del editor que
1.22 careció de *WebGPU *`TopK`, y que un *`ReduceMax` el sustituto es mal para filas largas, no fue
probado en una medida real. El *Cutie *README pide 1.30 o más tarde, el cual  significaría cambiar la versión
clavada; aquello es una decisión  para la tarea que adopta un *graph, no esto uno.

## Calidad de máscara contra la #motor de servidor

Medido encima 2026-12-22 para [#1978*](https://github.com/Robomous/VisionSet/issues/1978), en SAM propio del
repositorio 2.1 *Hiera-exportación Minúscula, no en cualquier tercer-fiesta *graph encima. El lado de navegador es
[*`host_loop.mjs`](../../../../scripts/browser_models/sam21/host_loop.mjs), un puerto de Javascript de la
memoria-asamblea de banco y de la obra de píxel alrededor del *graphs. La remisión es la #motor de
servidor embarcada  en *`facebook/sam2.1-hiera-tiny` en su revisión admitida, *fp32 en *CUDA (*`torch` 2.16.0,
*`transformers` 5.27.1). **Ambos proveedores son un ir: cada puerta pasó.** Aquello es un resultado  aproximadamente calidad
de máscara en un guión de evaluación. No admite ningún modelo y embarca ningún objetivo de secuencia del navegador.

### Clip y puertas

El clip, las semillas y los umbrales son los
[la ruta de servidor estuvo admitida *with](../backend/model-admission.md#sam-21-mask-propagation), importado
de *`scripts/verify_real_propagation.py` más que reafirmó: 16 generó marcos de 384 por 288, en
una *moción* y un **occluder* escenario, con un *ellipse sembrado por su caja encima marco 8, una plaza por su
máscara encima marco 8 y el *ellipse por su máscara encima marco 0. Una semilla encima marco 8 está llevado adelante hasta el final
 y entonces *backward al inicio. Cada proveedor corre todo dos veces, con sesiones nuevas, imagen nueva
*embeddings y un banco de memoria nuevo; ambas acción de carreras una página y uno *ONNX *Runtime caso. Un proveedor es un ir cuando:

- Cada marco de cada objeto está contestado en ambas carreras, con máscaras idénticas y ninguna salidanofinita;
- en *moción*, cada objeto  *IoU en contra medias de verdad de la tierra al menos 0.85, sin enmarcar abajo 0.70;
- en ambos escenarios, cada objeto está de acuerdo con la #motor de servidor a un malo *IoU de al menos 0.95;
- en ambos escenarios, cada objeto está sembrado marco  está de acuerdo con la #motor de servidor es a al menos 0.95.

Como en la admisión, la semilla de caja está juzgada como cajas y **occluder* la calidad está grabada, no *gated.
Dos respuestas vacías acuerdan plenamente, y uno la respuesta vacía puntúa 0. Estos son la admisión   *IoU
umbrales, no su puerta entera. Tres de sus controles no fueron corridos: acuerdo con *Meta  propio *predictor,
parando temprano, y la memoria liberada después de una sesión, el último dos del cual necesitó una secuencia *runtime
aquello no existió entonces. El marco sembrado está comparado con la #motor de servidor es, donde la admisión
compara él con el modelodeimagen sola es.

### Resultado

*WebGPU Y *WebAssembly dio los mismos marcadores a cuatro decimales, en ambas carreras, así que una columna sirve ambos.
Cada celda es el malo encima 16 marcos, entonces el marco más bajo.

| Objeto | *IoU con verdad de tierra, servidor | *IoU con verdad de tierra, Acuerdo | de navegador con el servidor |
| --- | --- | --- | --- |
| *moción*, *ellipse, caja en 8 | 0.968, 0.933 | 0.968, 0.933 | 1.0, 1.0 |
| *moción*, plaza, máscara en 8 | 0.999, 0.999 | 0.999, 0.999 | 1.0, 0.9996 |
| *moción*, *ellipse, máscara en 0 | 0.997, 0.995 | 0.997, 0.995 | 0.9998, 0.9989 |
| **occluder*, *ellipse, caja en 8 | 0.955, 0.718 | 0.955, 0.718 | 1.0, 1.0 |
| **occluder*, plaza, máscara en 8 | 0.877, 0.088 | 0.877, 0.088 | 0.9999, 0.9994 |
| **occluder*, *ellipse, máscara en 0 | 0.572, 0 | 0.572, 0 | 0.9997, 0.9984 |

Las máscaras detrás de las dos filas de caja también estuvieron de acuerdo con el servidor es a un *IoU de 1.0 en cada marco. En
la última fila, ambos lados contestaron nada encima 5 de los 16 marcos, 11 a 15, donde el objeto está perdido;
aquella cuenta como acuerdo lleno, y el malo sobre los otros 11 marcos es 0.9995. No otra fila tiene tal
 marco.

Las dos carreras de cada proveedor diferido en ningún píxel. El navegador pierde el *occluded objetos en los mismos
 marcos como el servidor: [aquel *limit](../backend/model-admission.md#sam-21-mask-propagation) es el
modelo es.

*IoU Es una prueba suelta de un puerto, números tan más estrictos estuvieron grabados junto a las puertas. El
*preprocessed primer marco emparejó el procesador de servidor es a 2.4*e-7. Para el *ellipse sembrado encima marco 0
en *moción*, la máscara *logits de todo 16 marcos eran dentro 2.8*e-3 (*WebGPU) y 1.0*e-3 (*WebAssembly) de
*`host_loop.py` en *ONNX *Runtime Pitón, sin píxel del 256 *px la máscara diferente. Cada máscara de navegador
*equals su propio *logits *resized al marco por *PyTorch la manera el servidor  él, píxel para píxel.

### Latencia con una memoria de crecer banco

Los controles de banco sólo las memorias que existe, así que la entrada de *`memory_attention` crece hasta que  tiene 7
memorias. *Medians En milisegundos, primero corridos entonces segundo, carga y leído-posterior incluido:

| Proveedor | *`vision_encoder` | *`mask_decoder` | *`memory_encoder` | *`memory_attention`, 1 memoria | 4 memorias | 7 memorias |
| --- | --- | --- | --- | --- | --- | --- |
| *WebGPU | 108, 94 | 69, 61 | 18, 15 | 45, 35 | 87, 85 | 156, 146 |
| *WebAssembly, 4 hilos | 8,418, 7,184 | 119, 118 | 330, 310 | 3,621, 3,037 | 6,106, 5,886 | 7,553, 8,463 |

Con 7 memorias, *`memory_attention` tomó 133 a 253 *ms en el primer *WebGPU carrera y 128 a 435 *ms en
el segundo, donde el 435 *ms era uno da un paso en su propio; el próximo más lento tomó 189 *ms. Encima *WebAssembly lo
tomó 4.8 a 11.5 *s y entonces 4.9 a 12.7 *s. El muy primero *WebGPU la llamada tomó 100 *ms, en contra 42 *ms para
más tardío unos de aquella forma.

**Estos *timings no es un *benchmark.** La máquina corría obra no relacionada por todas partes. Una medida
más temprana bajo una carga más ligera dio 0.24 *s para un marcodebanco lleno en *WebGPU y 7.5 *s en *WebAssembly,
donde estas carreras dieron 0.31 a 0.35 *s y 16 a 17 *s, y uno *WebGPU la medida bajo una carga más pesada
dio 0.48 a 0.73 *s. Qué controles a través de ellos es el
orden de magnitud: *WebAssembly da las máscaras derechas en una velocidad que no adapta uso interactivo.

### Qué la comparación no cubre

- Una máquina, una versión de navegador (*Chrome 145), uno *WebGPU adaptador (*NVIDIA *Blackwell, encabezado) y
  Linux. *WebAssembly Corrió *headless.
- Un clip generado de 16 marcos. #Ninguno imágenes reales estuvo corrida, y más de 15 punteros de objeto nunca
  ocurridos, así que el tapón de 16 no fue logrado.
- Semillas de punto, muchos sembraron los marcos para uno objetan, y correcciones en un marco seguido.
- Donde Los operadores corrieron. *ONNX *Runtime Puede colocar algunos de un *WebGPU los operadores de la sesión en el *CPU, y
  *placement no fue grabado.
- Anulando y la descarga de 191 MB. El trabajador del envase y la memoria  aguanta era
  [medido *separately](#a-long-sequence-in-the-package-worker).
- *Hiera-Minúsculo sólo, en *fp32.

## Una secuencia larga en el trabajador de envase

Medido encima 2026-12-22 para [#1745*](https://github.com/Robomous/VisionSet/issues/1745) con
[*`bench.mjs`](../../../../scripts/browser_models/sam21/README.md#a-long-sequence-in-the-worker): SAM propio del
repositorio 2.1 *Hiera-la exportación Minúscula a través del envase está construida trabajadora, uno corrido por proveedor, en un
generado 1280 por 720 clip con uno objeta sembrado por una caja en el medio. *Chrome 145 encima Linux, un *NVIDIA
*Blackwell adaptador para *WebGPU, 4 hilos para *WebAssembly.

| | *WebGPU, 120 marcos | *WebAssembly, 5 marcos |
| --- | --- | --- |
| Carga y sonda, *graphs ya *fetched | 2.2 *s | 5.1 *s |
| Paso, *median | 370 *ms | 4.1 *s |
| Paso, 95.º *percentile | 408 *ms | demasiado pocos da un paso |
| Paso, más lento | 674 *ms | 5.0 *s |
| Aguantado por la sesión, cumbre | 12.0 *MiB | 4.0 *MiB |
| *Renderer proceso, antes de que carga y residente de cumbre | 101 *MiB, 1,161 *MiB | 102 *MiB, 1,411 *MiB |
| *GPU proceso, antes de que carga y residente de cumbre | 158 *MiB, 511 *MiB | 135 *MiB, 244 *MiB |
| *GPU memoria del *GPU proceso, antes de que carga y cumbre | 7 *MiB, 7,540 *MiB | 1 *MiB, 17 *MiB |

Encima *WebGPU un paso no retrasó abajo a lo largo del clip: el *median de cada 20 pasos se quedaron entre 351 y
384 *ms. La sesión aguantó 12 *MiB yendo de frente y 7 *MiB yendo *backward.

- ***GPU La memoria es el coste real , y ningún límite aquí *bounds lo.** 7.4 *GiB es lo que *`nvidia-smi` listado para
  *Chrome  *GPU proceso en su más alto, el cual incluye cualquier *ONNX *Runtime mantiene para reutilización. Cuando en el
  corrido lo estuvo logrado no fue grabado, así que esto no dice si un clip más largo tomaría más. Un aparato
  con menos memoria no fue probada.
- Cinco marcos no llenan el banco de memoria, así que el *WebAssembly los pasos todavía cogían más lentos cuándo la
  carrera acabó.
- La máquina corría otra obra, y cada proveedor corrió una vez. La página era cruz -el origen aislado; una
  aplicación que no es coge uno *WebAssembly hilo y es más lento.

## *Unsupported Operadores y fallo explícito

Contra el *`v1.29.0` *WebGPU mesa de operador, a través de todo *graphs analizado, los operadores fuera
 es *`ConstantOfShape`, *`Identity`, *`Mod`, *`OneHot` y *`TopK` (*`Constant` está listado en tampoco mesa y no impidió cualquier sesión de ser creado).
Cada uno es en el *`CPUExecutionProvider` mesa. Las sesiones que contienen *`ConstantOfShape`,
*`Identity`, *`Mod` y *`OneHot` estuvo creado y corrido con *`executionProviders: ["webgpu"]`, tan
*ONNX *Runtime les aceptó; esta evaluación no grabó donde cada nodo estuvo colocado, así que no dice
 cuánto de cada *graph corrió en el *GPU. [La ejecución *policy](browser-inference.md#execution-policy)
ya dice igual sobre *`prefer-webgpu`: un pase significa  corrió, no dónde.

Ningún *graph contenido un operador que cualquier proveedor rehusó francamente, así que **"un *unsupported
el operador falla la sesión explícitamente" no fue observada para un operador.** Qué estuvo observado es
el *f16 caso encima: el aparato careció de una capacidad el *graph necesidades, y *ONNX *Runtime rechazados con
*`ERROR_CODE: 1` y un mensaje que nombra el nodo y la característica desaparecida, en dos *graphs en creación y
en tres en la primera carrera. Ningún número incorrecto estuvo regresado en cualquier caso de fallar.

## Qué no fue verificado

- **Siguiendo calidad del tercer-exportaciones de fiesta.** Ningún marco real, ninguna máscara, ningún *IoU. Cada entrada era
  aleatoria. Un *graph estando de acuerdo con *ONNX *Runtime la pitón dice que la exportación está ejecutada fielmente, no que la exportación es fiel
  al modelo. El *`square-zero-labs` *README reclamaciones un peores por-enmarcar *IoU de 0.9967 contra el
  *PyTorch remisión en un clip sintético; aquella reclamación no fue reproducida.
- **Un *multi-bucle de marco alrededor del tercer-exportaciones de fiesta.** Su banco de memoria, objeto-el puntero que maneja,
  acolchando reglas y *temporal posicionales codificando la mesa no fue implementada, y nada estuvo encadenado
  de uno *graph  salida al próximo *graph  entrada.
- **Siguiendo calidad en imágenes reales.** La exportación propia del repositorio estuvo comparada con el servidor en un
  clip generado sólo, [con los límites listaron *there](#what-the-comparison-does-not-cover).
- **Otros aparatos.** Dos *NVIDIA adaptadores, una #motor, dos navegadores, un sistema operativo. Ningún integrado
  *GPU, ningún *AMD, *Intel, Manzana o móvil *GPU, ningún Safari, y no *Chrome con *`shader-f16`.
- **Calidad de máscara del *fp16 *graphs.**  Corren en *Firefox; ningún clip estuvo seguido con ellos.
- **Donde Los nodos corrieron.** Operador *placement no fue *profiled.
- **Memoria.** Para el tercer-exportaciones de fiesta, *JS *heap sólo. Para la exportación propia del repositorio,
  [las cumbres eran *measured](#a-long-sequence-in-the-package-worker), pero no cuando *GPU memoria *peaked, lo que
  las estancias después de una sesión cierra, o un clip encima 120 marcos.
- **Latencia bajo la aplicación.** *Timings Es en el hilo principal de la página con cinco repite en entradas
  aleatorias, no a través del trabajador del envase, no debajo carga, y no incluyendo tiempo de descarga. Una 190 descarga
  de MB no fue cronometrada.
- ***Quantised Variantes.** El *int8 y *q4 exportaciones (*`onnx-community` modelos de imagen, *`auiphc` modelos
  de vídeo) no fue corrido; su *quantised los operadores son una cuestión de cobertura separada .
- ***ONNX *Runtime Web otro que 1.29.0.** Incluyendo 1.30 o más tarde.
- ***Provenance Y licencia de los pesos.** Etiquetas de repositorio dicen apache-2.0 o *MIT. Ninguna exportación estuvo
  reconstruida de su río arriba punto de asistencia o comparó en contra él por esta evaluación, y ninguno estuvo
  admitido. El [repositorio  propio *export](#open-steps) está comparado con su río arriba, y no es
  admitido tampoco.
- **Modelos más grandes.** Pequeño, base-plus y SAM grande 2.1, y SAM 3 rastreadores.

## Pasos abiertos

1. **Propio la exportación.** Hecho para SAM 2.1 *Hiera-Minúsculo:
   [*`scripts/browser_models/sam21/`](../../../../scripts/browser_models/sam21/) exportaciones él del
   clavado río arriba punto de asistencia, y su control de paridad falla a no ser que el *graphs partido río arriba sobre un
   12-enmarcar clip sintético, en *ONNX *Runtime Pitón en el *CPU. El *README  hay el *graph contrato.  Difiere del
   *graphs medido encima: el banco de memoria tiene una #periodo variable y controles sólo las memorias que
   existe, tan río arriba es hace, donde el tercer-exportación de fiesta toma un fijo uno acolchado por
   duplicación; una semilla puede ser una máscara  así como puntos; y el puntero que codifica es dentro de
   *`memory_attention`. [Un navegador ha desde entonces correr *them](#mask-quality-against-the-server-driver),
   la atención de crecer la entrada incluida.
   [La secuencia del envase *runtime](browser-inference.md#sequence-sessions) les puede cargar, pero la aplicación
   no lo utiliza y nada les publica: dónde
   191 MB de *graphs sería *hosted, y qué descarga es aceptable, es todavía abierto.
2. **Calidad contra la ruta de servidor.** Hecho para SAM propio del repositorio 2.1 *Hiera-exportación Minúscula, en
   el clip generado: [calidad de Máscara contra el servidor *driver](#mask-quality-against-the-server-driver).
3. **Una segunda clase de aparato.** En parte hecho: [un segundo *NVIDIA *GPU, *Firefox, y el *fp16 *graphs con
   *`shader-f16`](#other-devices-and-browsers). Un integrado *GPU es todavía abierto, y así que es un *Chrome que
   ofertas *`shader-f16`.
4. **Una sonda, no un crear.** Hecho: la creación tenida éxito para *graphs que entonces fallado, así que la secuencia
   *runtime [corre cada *graph una vez en *load](browser-inference.md#the-load-probe) y rechaza un modelo que
   no contesta.
5. **Decidir la superficie de modelo.** Hecho:
   [secuencia *sessions](browser-inference.md#sequence-sessions) llevar semillas en orden, puede ser anulado
   y es siempre liberado, y
   [las estancias de memoria de la secuencia en el *worker](../decisions/the-sequence-memory-stays-in-the-worker.md).
   El real *graphs [tiene sido a través de aquel *worker](#a-long-sequence-in-the-package-worker) en un *benchmark.
6. ***Cutie Y *XMem**, si un no-*promptable máscara-el rastreador sembrado está querido: el externo-los datos reconstruyen,
   el puerto de bucle del marco, y una decisión sobre el *ONNX *Runtime versión de Web.

## Reproduciendo

Todo corre de un directorio de arañazo fuera del repositorio. *Placeholders:

```bash
# Pinned graphs, one directory per repository, never inside the repository
curl -sL -o "<scratch>/<repo>/<path>" "https://huggingface.co/<repo>/resolve/<revision>/<path>"

# ONNX Runtime Web, scratch install only (this does not touch the repository's lockfiles)
npm install onnxruntime-web@1.29.0

# Operator tables at the matching tag
curl -s https://raw.githubusercontent.com/microsoft/onnxruntime/v1.29.0/js/web/docs/webgpu-operators.md
curl -s https://raw.githubusercontent.com/microsoft/onnxruntime/v1.29.0/docs/OperatorKernels.md
```

El arnés está cometido en
[*`scripts/browser_models/temporal_eval/`](../../../../scripts/browser_models/temporal_eval/): un servidor
estático que añade la dos cruz-encabezamientos de aislamiento del origen, *Chrome lanzados a través de *Playwright con las
banderas encima o el instalados *Firefox, una página que importaciones *`ort.webgpu.bundle.min.mjs` y señala *`env.wasm.wasmPaths`
en el *`asyncify` artefactos, y el bucle descrito en [*Protocol](#protocol). Su *README da las
órdenes. Los pesos, las entradas y las remisiones no son cometidas.

Dos cosas difieren de la carrera original, y un *re-corrido es un *re-medida, no un *replay:

- El arnés genera las entradas en la página de una semillafija, documentada (*default 1742) con un
  *mulberry32 generador y les puede escribir fuera con *`--dump-inputs`, así que la remisión de Pitón en
  paso 4 está computado de los bytes el navegador utilizó. La semilla de la carrera original no fue grabado, así que
  sus entradas no pueden ser regeneradas.
-  Imprime el *WebAssembly cuenta de hilo, *`min(4, ceil(hardwareConcurrency / 2))` a no ser que *`--threads`
  *overrides lo, y residuos, con un no-cero salida y el texto de error, un *graph que no puede ser *parsed,
  un operador fuera del *CPU *kernel mesa, o una sesión que falla para crear o corrido. La cuenta de hilo de la carrera
  original no fue grabado.

El dos *Chrome 145 encabezó filas del control matricial los números de la carrera original y no fue *re-midió.
El arnés ahora también pasa *`--ozone-platform=x11`: encima 2026-12-23 *Chrome 145 no acabó empezando en
esta máquina  *Wayland sesión sin él.

El [comparación con el servidor *driver](#mask-quality-against-the-server-driver) tiene un guión de su
propio, [*`quality.py`](../../../../scripts/browser_models/sam21/quality.py).  Utiliza el mismo arañazo
instala, el *graphs *`export.py` y *`parity.py` izquierda, y el punto de asistencia de servidor del *Hugging Cara
*cache; [el exportador  *README](../../../../scripts/browser_models/sam21/README.md#quality-in-a-browser)
da las órdenes.

## Alcance

Esta página es una evaluación .  Cambia no *runtime código y añade ningún modelo, así que  añade no *runtime
pruebas: el arnés comprometido es el *repeatable evidencia. Un operador-nivelar el fallo explícito no fue
observado (ve [*Unsupported operadores y explícitos *failure](#unsupported-operators-and-explicit-failure)),
así que aplicando  es para el *runtime aquello adopta un *graph, no para esta evaluación.
