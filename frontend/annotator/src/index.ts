// Headless engine (pure TS — safe in any renderer or in Node)
export * from "./core/types";
export {
  ANNOTATION_CREATE_KEYS,
  ANNOTATION_KEYS,
  ANNOTATION_UPDATE_KEYS,
  WireFormatError,
  parseAnnotation,
  parseAnnotations,
  parseAssetDescriptor,
  parseAttribute,
  parseCalibration,
  parseGeometry,
  parseLabelClass,
  parseStoredGeometry,
  parseSchema,
  toAnnotationCreate,
  toAnnotationUpdate,
} from "./core/wire";
export type { IdFactory } from "./core/ids";
export {
  DocumentError,
  addAnnotation,
  annotationById,
  annotationsInDrawOrder,
  classNamed,
  createDocument,
  documentFromWire,
  removeAnnotations,
  replaceAnnotation,
  type AnnotationDocument,
  type WireDocument,
} from "./core/state/document";
export {
  EMPTY_SELECTION,
  clearSelection,
  compactSelection,
  deselect,
  isSelected,
  selectAll,
  selectAlso,
  selectOnly,
  selectedAnnotations,
  selectedCount,
  selectionOf,
  toggleSelection,
  type Selection,
} from "./core/state/selection";
export { CommandLog, type Command, type CommandLogOptions } from "./core/state/commandLog";
export {
  deletedIds,
  mergeCarried,
  partitionStored,
  type PartitionedAnnotations,
} from "./core/state/carried";
export {
  addAnnotationCommand,
  addAnnotationsCommand,
  composeCommands,
  documentCommand,
  removeAnnotationsCommand,
  replaceAnnotationCommand,
} from "./core/state/commands";
export {
  AnnotatorStore,
  type HistoryGuard,
  type Projection,
  type StoreSnapshot,
  type VertexRef,
} from "./core/state/store";
// Geometry — asset-pixel math: predicates, hit-testing, transforms
export { clamp } from "./core/geometry/clamp";
export {
  CUBOID_EDGES,
  NEAR_PLANE_M,
  calibrationFits,
  cuboidCorners,
  projectCuboid3D,
  projectLabels3D,
  projectPoint,
  projectPolyline3D,
  type Projected3DLabel,
} from "./core/geometry/projection";
export {
  keypointLabels,
  type KeypointEdge,
  type KeypointLabel,
  type KeypointMark,
} from "./core/geometry/keypoints";
// Point-cloud scans — the buffer, the orbit camera, colours and labels in the declared frame
export {
  POINT_BUFFER_HEADER_BYTES,
  POINT_BUFFER_MAGIC,
  POINT_BUFFER_VERSION,
  POINT_FLAG_INTENSITY,
  POINT_FLAG_ORIGIN,
  POINT_FLAG_RGB,
  POINT_ORIGIN_BYTES,
  PointBufferError,
  boundsOf,
  decodePoints,
  type PointBounds,
  type PointSample,
} from "./core/pointcloud/decode";
export {
  SCAN_FRAME_AXES,
  fromForwardLeftUp,
  heightOf,
  isScanFrame,
  type FrameAxes,
  type FrameAxis,
  type ScanFrame,
} from "./core/pointcloud/frame";
export { wrapAngle } from "./core/pointcloud/angle";
export {
  FIELD_OF_VIEW,
  HOME_PITCH,
  MAX_PITCH,
  MIN_PITCH,
  ORTHOGRAPHIC_STANDOFF,
  TOP_DOWN_PITCH,
  eyeOf,
  framingBounds,
  groundHeight,
  homeCamera,
  lookAt,
  metresPerPixelAt,
  multiply,
  orbit,
  orthographic,
  pan,
  perspective,
  projectToNdc,
  sceneRadius,
  topDownCamera,
  viewBasis,
  viewHalfHeight,
  viewProjection,
  zoom,
  zoomAt,
  type OrbitCamera,
} from "./core/pointcloud/camera";
export {
  PARALLEL_EPSILON,
  closestOnAxis,
  metresPerPixel,
  ndcRay,
  ndcToScreen,
  pointOnRay,
  rayCuboidHit,
  rayGroundHit,
  screenOf,
  screenRay,
  screenToNdc,
  type CuboidHit,
  type Ray,
  type ScanViewport,
} from "./core/pointcloud/ray";
export { SNAP_NEAR_EQUAL_PX, SNAP_TOLERANCE_PX, snapHeight } from "./core/pointcloud/snap";
export {
  CUBOID_FACES,
  FOOTPRINT_CORNERS,
  MIN_CUBOID_SIZE,
  cuboidAxes,
  cuboidCorners3D,
  faceCenter,
  faceSpec,
  headingOfYaw,
  levelOf,
  resizeCuboidFace,
  standingCuboid,
  upAxis,
  wrapYaw,
  yawAxes,
  yawOfHeading,
  type CuboidFace,
} from "./core/pointcloud/cuboid";
export {
  MIN_POLYLINE_VERTICES,
  insertPolylineVertex,
  isDrawablePolyline,
  movePolylineVertex,
  removePolylineVertex,
} from "./core/pointcloud/polyline";
// The scan editor — a sibling of the image engine, sharing its log, store and selection
export {
  addScanAnnotation,
  createScanDocument,
  removeScanAnnotations,
  replaceScanAnnotation,
  scanDocumentFromWire,
  scanEditability,
  type ScanDocument,
  type ScanEditability,
} from "./core/pointcloud/edit/scanDocument";
export {
  DEFAULT_HIT_TOLERANCES_3D,
  LEVEL_FACES,
  faceHandles,
  facesCamera,
  handleFaces,
  handleTarget,
  hitTest3D,
  vertexTarget,
  yawRing,
  type Hit3D,
  type HitTolerances3D,
  type ScanViewKind,
  type Scene3D,
  type YawRing,
} from "./core/pointcloud/edit/scene";
export {
  SCAN_IDLE,
  draftCuboid,
  draftPolyline,
  scanTransition,
  type ScanContext,
  type ScanEffect,
  type ScanEvent,
  type ScanState,
  type ScanStateType,
  type ScanTool,
  type ScanTransition,
} from "./core/pointcloud/edit/machine";
export { runScanEffects } from "./core/pointcloud/edit/runScanEffects";
export {
  CLOSE_UP_KINDS,
  SCAN_VIEW_PRESETS,
  closeUpCamera,
  closeUpClip,
  framedOn,
  framingDistance,
  presetCamera,
  scanViewKindOf,
  type ClipBox,
  type CloseUpKind,
  type ScanViewPreset,
} from "./core/pointcloud/views";
export {
  SCAN_KEY_BINDINGS,
  scanKeyIntent,
  scanPointerRole,
  type ScanKeyBinding,
  type ScanKeyIntent,
  type ScanKeyPress,
  type ScanPointerRole,
} from "./core/pointcloud/edit/input";
export {
  scanHandleLayout,
  scanVertexLayout,
  screenVertices,
  type ScanHandleLayout,
  type ScanVertexLayout,
  type ScreenVertex,
} from "./core/pointcloud/edit/overlay";
export {
  HEIGHT_RAMP,
  INTENSITY_RAMP,
  RAMPS,
  colorModeAvailable,
  defaultColorMode,
  pointColors,
  rampAt,
  rampRange,
  robustRange,
  type ColorMode,
  type RampTheme,
} from "./core/pointcloud/ramp";
export {
  cuboidSegments,
  polylineSegments,
  scanLabels,
  segmentsRelativeTo,
  type ScanLabel,
} from "./core/pointcloud/labels";
export {
  clampPoint,
  closestPointOnSegment,
  distance,
  withinBounds,
  type Bounds,
} from "./core/geometry/primitives";
export {
  BBOX_HANDLES,
  MIN_BBOX_SIZE,
  bboxContains,
  bboxCorners,
  bboxHandlePositions,
  isDrawnBox,
  moveBbox,
  normalizeBbox,
  resizeBbox,
  type BboxHandle,
} from "./core/geometry/bbox";
export {
  canonicalObb,
  isValidObb,
  moveObb,
  obbAxes,
  obbContains,
  obbCorners,
  obbExtent,
  obbFromBox,
  obbHandleDirection,
  obbHandlePositions,
  obbRotateBase,
  obbRotateHandle,
  resizeObb,
  rotateObb,
} from "./core/geometry/obb";
export {
  MIN_POLYGON_POINTS,
  insertPolygonVertex,
  movePolygonVertex,
  polygonBbox,
  polygonContains,
  isVertexOccluded,
  removePolygonVertex,
  translatePolygon,
  translatePolyline,
} from "./core/geometry/polygon";
export {
  geometryContains,
  nearestEdge,
  nearestHandle,
  nearestVertex,
  polygonCloseAttempt,
  topmostAnnotationAt,
  type CloseAttempt,
  type EdgeHit,
  type HandleHit,
  type VertexHit,
} from "./core/geometry/hitTest";
export {
  CLICK_SLOP_PX,
  CLOSE_POLYGON_TOLERANCE_PX,
  EDGE_TOLERANCE_PX,
  HANDLE_TOLERANCE_PX,
  MIN_DRAW_SIZE_PX,
  PASTE_OFFSET_PX,
  ROTATE_HANDLE_OFFSET_PX,
  SHAPE_TOLERANCE_PX,
  VERTEX_TOLERANCE_PX,
  assetTolerances,
  toleranceInAssetPixels,
  type Tolerances,
} from "./core/geometry/tolerance";
// Mask -> geometry: the kernel's pipeline, held to it by tests/fixtures/mask_geometry.json
export {
  shapesFromMask,
  type BinaryMask,
  type ShapedGeometry,
} from "./core/mask/shapes";
// Native mask authoring: the lossless codec, raster edits, the mask document and its policy
export {
  MAX_MASK_COUNTS_LENGTH,
  MAX_MASK_PIXELS,
  MAX_MASK_SIDE,
  MaskEncodingError,
  checkMaskSize,
  decodeMask,
  decodeMaskCounts,
  emptyMaskGeometry,
  encodeMask,
  encodeMaskRuns,
  isMaskEmpty,
  runsArea,
} from "./core/mask/rle";
export {
  MAX_BRUSH_DIAMETER,
  MIN_BRUSH_DIAMETER,
  MaskEditError,
  brushDiameter,
  paintDisc,
  paintMask,
  paintPolygon,
  paintRect,
  paintSegment,
  unionExtent,
  type PaintMode,
} from "./core/mask/paint";
export {
  addMaskAnnotation,
  addMaskAnnotationCommand,
  createMaskDocument,
  isMaskAnnotation,
  maskDocumentFromWire,
  masksInDrawOrder,
  partitionMasks,
  removeMaskAnnotations,
  removeMaskAnnotationsCommand,
  replaceMaskAnnotations,
  type MaskAnnotation,
  type MaskDocument,
} from "./core/mask/maskDocument";
export {
  maskEditability,
  maskModeForTask,
  type MaskEditability,
  type MaskEditingMode,
  type MaskRefusal,
} from "./core/mask/maskPolicy";
export {
  MaskStroke,
  beginMaskStroke,
  maskRegionCommand,
  newMaskCommand,
  type MaskEditRefusal,
  type MaskEditRefused,
  type MaskEditResult,
  type MaskRegion,
  type MaskStrokeOptions,
} from "./core/mask/maskEdit";
export {
  MaskCache,
  indexContains,
  indexMask,
  maskContains,
  topmostMaskAt,
  type MaskCacheOptions,
  type MaskIndex,
} from "./core/mask/maskHit";
export {
  MaskBrushStroke,
  beginMaskBrush,
  maskBrushTarget,
  stepBrushDiameter,
  type MaskBrushPress,
} from "./core/mask/maskBrush";
export { maskOverlay, parseHexColor, type Rgb } from "./core/mask/maskOverlay";
// The editor capability contract: what each geometry can do here, and how one is authored
export {
  ANNOTATION_TASK_NAMES,
  ANNOTATION_TASKS,
  GEOMETRY_CAPABILITIES,
  capabilitiesForClass,
  type AnnotationTask,
  type ClassCapabilities,
  type CreateMode,
  type GeometryCapability,
  type Residence,
} from "./core/capabilities/geometry";
export {
  keypointsAuthoring,
  keypointsMatchSpec,
  maskAuthoring,
  moveKeypoint,
  nearestKeypoint,
  type Extent,
  type GeometryAuthoring,
} from "./core/capabilities/authoring";
// Interaction — the state machine: states, events, effects, and the runner
export {
  IDLE,
  type InteractionState,
  type InteractionStateType,
  type MovableGeometry,
  type ResizableGeometry,
} from "./core/interaction/state";
export {
  NO_MODIFIERS,
  isToggleModifier,
  type InteractionEvent,
  type InteractionEventType,
  type Modifiers,
  type PointerButton,
} from "./core/interaction/events";
export { NO_EFFECTS, type Effect, type EffectKind } from "./core/interaction/effects";
export { drawableGeometries, toolFor, toolForClass, type Tool } from "./core/interaction/tool";
export {
  NO_TARGET,
  nearestInsertion,
  resolveTarget,
  type Insertion,
  type Scene,
  type Target,
} from "./core/interaction/target";
// The bbox tool — what the pointer would do here, for a renderer to show
export {
  HANDLE_CURSORS,
  handleCursor,
  affordanceAt,
  type Affordance,
  type Cursor,
} from "./core/interaction/affordance";
export {
  draftAnnotation,
  reassignedAnnotation,
  reassignedAttributes,
} from "./core/interaction/draft";
export { setVertexOccludedCommand } from "./core/interaction/vertexVisibility";
// The suggest session — ephemeral by construction: no effects, no store,
// nothing in the command log until `acceptedAnnotations` are added like any shape
export {
  DEFAULT_ADJUSTMENTS,
  SUGGESTIBLE_GEOMETRY_TYPES,
  acceptedAnnotations,
  allowedGeometriesFor,
  chosenSuggestions,
  answered,
  armed,
  choiceAt,
  chosenCount,
  cleared,
  detecting,
  hasPending,
  isAcceptable,
  isDetection,
  isParked,
  isProposed,
  suggestGeometriesFor,
  isSuggestibleClass,
  promptOf,
  refused,
  schemaCanSuggest,
  suggestClassFor,
  suggestibleClassIn,
  vertexCount,
  withChoice,
  withClass,
  withTolerance,
  withPoint,
  type Adjustments,
  type Answer,
  type Polarity,
  type Prompt,
  type PromptPoint,
  type Suggestion,
  type SuggestParameter,
  type SuggestibleGeometryType,
  type SuggestionSource,
  type SuggestionState,
  type SuggestionStatus,
} from "./core/interaction/suggestion";

// The simplifier the editor re-runs when the tolerance moves, and the range it
// moves through. Exported because `ui-core` renders the control and reads the
// vertex count; the algorithm itself is held to the kernel's answers by
// `tests/fixtures/simplification.json`.
export {
  DEFAULT_TOLERANCE,
  MAXIMUM_TOLERANCE,
  MINIMUM_TOLERANCE,
  polygonAt,
  simplified,
  steppedTolerance,
} from "./core/geometry/simplify";
export {
  TRANSITIONS,
  transition,
  type InteractionContext,
  type Transition,
  type Turn,
} from "./core/interaction/machine";
export { runEffects } from "./core/interaction/runEffects";
// Copy and paste — a session clipboard, and the two transformations over it
export {
  copiedEntries,
  createClipboard,
  pastedAnnotations,
  type Clipboard,
  type ClipboardEntry,
} from "./core/interaction/clipboard";
// The classification tag tool — a panel, and the only tool not on the canvas
export {
  isTagAnnotation,
  isTaggableClass,
  tagCommand,
  taggedClassNames,
  tagsFor,
  toggleTagCommand,
  untagCommand,
} from "./core/interaction/tags";
// The input layer — a press, a chord, the map, and what carries a row out
export {
  ACCEPT_SUGGESTION,
  CLASS_HOTKEY_DIGITS,
  DEFAULT_BINDINGS,
  DISCARD_SUGGESTION,
  FOCUS_CLASS_FIELD,
  READ_ONLY_KINDS,
  RESET_ZOOM,
  SAVE,
  SAVE_AND_NEXT,
  NEXT_FRAME,
  OPEN_REVIEW,
  PREV_FRAME,
  FIRST_FRAME,
  LAST_FRAME,
  LEAP_BACK,
  LEAP_FORWARD,
  TOGGLE_FRAMES,
  ZOOM_IN,
  ZOOM_OUT,
  TOGGLE_TAGS,
  TOGGLE_INFO,
  COARSER_SUGGESTION,
  FINER_SUGGESTION,
  TOGGLE_HAND,
  TOGGLE_HELP,
  TOGGLE_SUGGEST,
  TOGGLE_ERASER,
  NEW_MASK,
  MASK_UNDO,
  MASK_REDO,
  DELETE_MASK,
  MASK_BINDINGS,
  chordOf,
  classAction,
  classHotkeys,
  defaultRegistry,
  hotkeyForClass,
  keystrokeOf,
  modifiersOf,
  pointerButton,
  pointerPoint,
  registryOf,
  resolve,
  runAction,
  type Action,
  type ActionContext,
  type ActionKind,
  type ActionOutcome,
  type Binding,
  type InputHost,
  type KeyIntent,
  type KeyPress,
  type Keystroke,
  type ModifierState,
  type PointerPress,
  type Registry,
  type SentEvent,
} from "./core/input";

// Host adapters — each needs a capability the headless core may not name
export { randomUuid } from "./adapters/ids";
// The screen↔image transform — a zoom is not the engine's to name, so this
// is the one piece of geometry that lives outside `core/`. Renderer-agnostic.
export {
  IDENTITY_VIEWPORT,
  MAX_ZOOM,
  MIN_ZOOM,
  PIXELATED_ABOVE_ZOOM,
  ZOOM_STEP,
  atZoomCeiling,
  atZoomFloor,
  clampZoom,
  detentZoomFactor,
  fitToViewport,
  imageRenderingAt,
  imageToScreen,
  bareWheelZooms,
  isMouseWheel,
  isPreciseDevice,
  normalizedWheel,
  panBy,
  pinchBetween,
  screenToImage,
  wheelZoomFactor,
  zoomAbout,
  type Pinch,
  type WheelShape,
  type Viewport,
} from "./adapters/viewport";
