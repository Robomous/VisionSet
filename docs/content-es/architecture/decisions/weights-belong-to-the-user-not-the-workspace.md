# Los pesos pertenecen al usuario, no el *workspace

Estado: **aceptado** ([#1448*](https://github.com/Robomous/VisionSet/issues/1448)). Implementado y
en vigor. El comportamiento está documentado en [*inference](../../inference.md#fetching-weights), el compartido
*cache  *internals en [la inferencia *backend](../backend/inference.md#shared-weights-checks-repair-and-coordination),
y el *workspace diseño en [*workspaces](../../workspaces.md).

Esto *supersedes el *pre-decisión de emisión que el modelo *cache vidas bajo el *workspace, en
*`<workspace>/models/`, grabados en el módulo *docstring de *`visionset/inference/weights.py` y en
[*workspaces](../../workspaces.md) hasta que 0.1.0. Su riña era que un *workspace cuyo modelo
llega con  es uno  aquello abre y obras. En practica él  no: una copia de seguridad ya dejó
*`models/` fuera, así que un copiado *workspace llegado sin sus pesos en todo caso, y cada *workspace
clavados al mismo modelo pagado para su copia propia de *gigabytes la biblioteca ya *caches una vez por
usuario.

## La regla

- **Pesos de modelo son un recuperables *runtime dependencia, no *workspace contenido.** Cada operación
  local - descarga, carga, medida, disponibilidad, control de integridad y reparación - usos el estándares
  *Hugging Cara *Hub *cache del usuario que corre el servidor o el CLI, como el instalado
  *`huggingface_hub` lo resuelve (*`HF_HUB_CACHE`, *`HF_HOME`, *`XDG_CACHE_HOME`, entonces
  *`~/.cache/huggingface/hub`).  Hay uno *cache, y no *workspace *fallback.
- **Un *workspace récords la remisión, nunca los bytes.** Una conexión mantiene su modelo *id y
  revisión clavada, su configuración y si este *workspace puesto lo arriba (*`setup_state`);
  las anotaciones mantienen el modelo *id y revisión  estuvieron hechos con. Ningún peso y no enlaces
  simbólicos al *cache está escrito dentro de un *workspace.
- ***VisionSet  los récords propios sientan junto al *cache, no en él.** Publicado digiere, una cerradura por
  *snapshot y veredictos de daño viven en *`visionset-meta/<cache key>/`, el *sibling del *Hub
  *cache directorio, *keyed por el *cache  ruta absoluta, el repositorio y la revisión.
   Comparten el *cache  *lifetime, así que cualquier cosa hace el *cache persistente - un directorio de casa, un
  volumen de envase - tiene que aguantar ambos.
- **Utilizable ahora está leído del *cache, cada vez.** *`weights_cache` Está computado de evidencia
  local y nunca almacenó; *`setup_state` dice lo que este *workspace , no qué los controles de disco.
- **El *cache está compartido, tan *VisionSet es un inquilino prudente.** Un control de integridad está leído-único;
  la reparación es explícita y reemplaza sólo las limas de fallar de uno *snapshot; eliminando una conexión,
  un proyecto o un *workspace nunca elimina pesos.

```mermaid
flowchart LR
    subgraph user["Runtime user (one machine, one cache)"]
        hub[("Hub cache<br/>hub/models--*/snapshots/&lt;commit&gt;")]
        meta[("visionset-meta/&lt;cache key&gt;<br/>digests, locks, verdicts")]
    end
    subgraph wsA["Workspace A"]
        connA["connection<br/>model id @ pinned revision<br/>setup_state"]
    end
    subgraph wsB["Workspace B"]
        connB["connection<br/>same model id @ revision"]
    end
    hfhub(["Hugging Face Hub"])
    backup[["backup / copy of a workspace<br/>metadata, blobs, exports<br/>no weights"]]
    other["another machine"]

    hfhub -->|"explicit download, network consent"| hub
    connA -->|"resolves at load"| hub
    connB -->|"reuses, no transfer"| hub
    hub --- meta
    wsA -->|"backup or transfer"| backup
    backup -->|"restore"| other
    other -->|"set up again: download,<br/>or offline from a complete<br/>snapshot already cached there"| hub
```

## Moviendo un *workspace

Una copia de seguridad, un restaurar o un directorio copiado lleva las remisiones y ninguno de los pesos. En la
máquina  aterriza encima, cada conexión local está puesta arriba otra vez. Aquel conjunto-arriba transfiere nada cuando el
*cache allí ya aguanta la revisión clavada, y  puede correr off-line (*`HF_HUB_OFFLINE=1`) sólo
cuándo el *cache controles el completos *snapshot y la evidencia local lista cada lima de él - la
biblioteca  *cached listado del cometer, o digiere *VisionSet grabó. *Otherwise  Necesita el *hub,
y para un *gated modelo, acceso y un *token en aquella máquina. Nada aquí promete que un
*workspace  viaje de pesos con él.

## Envases

Un envase  *runtime el usuario tiene un *cache de su propio. El desarrollo *stack monta uno volumen
persistente en el *api  *`HF_HOME`, poseído por el *uid las carreras de envase como y separar del
*workspace monte, tan *`hub/` y *`visionset-meta/` sobrevive retoma y reconstruye junto, y los
trabajadores de trabajo el *api las huevas ven el mismo *cache. Imágenes, ruedas, copias de seguridad y artefactos de emisión nunca
contienen pesos o *credentials; *`HF_TOKEN` está leído del entorno en tiempo corrido.

## Qué esto prohíbe

- Escribiendo pesos, un *cache, o un enlace al *cache *anywhere bajo un *workspace;
- un segundo *cache, un *VisionSet *cache modo, o un *fallback a *`<workspace>/models/`;
- importador, emigrando o eliminando el obsoleto *`models/` directorio de un *pre-liberar *workspace -
  sacando  es el usuario   paso explícito;
- eliminando o la reescritura compartió *cache contenidos de un control, un *lifecycle eliminar o un *cleanup;
- almacenando *cache disponibilidad como *workspace estado;
- poniendo *`visionset-meta/` encima almacenamiento con un diferente *lifetime que el *Hub *cache  describe;
- cociendo pesos o *tokens a una imagen, una rueda, una copia de seguridad o un artefacto de emisión;
- documentación que promesas un *workspace  movimiento de pesos con él.

## Por qué

La biblioteca ya posee un contenido-dirigido, revisión-clavó *cache con su propio cerrando, y
cada otra herramienta unas carreras de usuario lo lee. Una segunda copia por *workspace disco de coste y traslado para ningún
beneficio en reproducibilidad: la reproducibilidad proviene la revisión clavada y el grabado
*provenance, los cuales viajan con el *workspace. Qué un compartido *cache los costes en cambio es que otros
escritores existen, el cual es por qué controles está leído-único, la reparación está apuntada, y la disponibilidad está leída
más que recordó.

## Enmienda (#1506): una conversión clavada que no es un *Hub *snapshot

*RTMPose  el punto de asistencia está publicado como *PyTorch *`.pth`, el cual *VisionSet no carga, así que su entrada
comisariada es un *ONNX lima esto proyecta convertido y publica en *`models.robomous.ai`. No es un *Hub
*snapshot y no puede vivir en el *Hub *cache. Tal lima está almacenada en *`visionset-meta/<cache key>/artifacts/<model>/<revision>/`,
junto a los récords que ya sentar allí. La regla por encima de *otherwise estands:

-  Es igual por-ubicación de usuario con el mismo *lifetime como el *Hub *cache, nunca un *workspace, y
   hay no *fallback o segundo modo;
- su punto de asistencia manifiesta clava su medida y *SHA-256 y nombra el río arriba el punto de asistencia es digerir y
  el guión que lo reproduce, así que la identidad unos récords de conexión es tan fijados como *Hub comete;
- las descargas necesitan el mismo consentimiento, honor *`HF_HUB_OFFLINE`, y aceptar sólo un *`https` anfitrión
  (*`VISIONSET_MODEL_HOST` puede nombrar otro) y sólo *`https` redirige;
- una descarga mantiene una lima ya en colocar sólo cuándo su medida y *SHA-256 es el clavado unos;
- los controles están leídos-únicos y eliminando una conexión elimina nada aquí.

"Un segundo *cache" en la lista encima por tanto significa una segunda casa para *Hub *snapshots. Clavó
conversiones que no es *Hub *snapshots está cubierto por esta enmienda.
