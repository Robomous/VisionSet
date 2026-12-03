/**
 * Step 1, Upload: drop or pick, read the selection back, name the source.
 *
 * Hand-rolled rather than `react-dropzone`. The library earns its keep on MIME
 * filtering, size limits and per-file rejection — and every one of those is a
 * rule the **server** already owns and refuses better: a `.txt` among the
 * photographs comes back as an `unsupported` row in the run's report, with the
 * kernel's own reason. Duplicating that here would be a second spelling of the
 * accepted-format list, and the two would drift. What is left is a `drop`
 * handler and two hidden inputs: files, and a folder.
 *
 * The selection is read back before anything uploads, **preview first** and
 * with no card around it: the media leads at the column's full width — the
 * clip itself, playable; the pictures as a mosaic, the first at twice the
 * size and the last saying how many more; the scans' own names — with the ✕
 * that clears it over its corner, and one caption under it: what was chosen,
 * how big, its facts, and *Choose again*. Recognising "that is the wrong
 * folder" is the point, so the pictures come first. Whether this browser can
 * decode a clip is a dot and words, and why that matters is in its info card.
 */

import { Box, Check, FileQuestion, Film, FolderOpen, ImagePlus, Upload, X } from "lucide-react";
import { useEffect, useId, useRef, useState, type DragEvent, type JSX } from "react";

import { Alert, AlertDescription, AlertTitle, Button, FieldError, Input, Label, Spinner, cn } from "@robomous/ui-core";
import { refusalProse } from "../../data/refusals";
import { formatBytes, formatCount } from "../../lib/format";
import { clock } from "../clipRanges";
import { SCAN_FRAMES } from "../scanFiles";
import { decodeProse } from "./clipDerived";
import { ClipFacts, ClipRefusal } from "./clipImport";
import { EASE, PRESS } from "./motion";
import { chosenLabel, plural } from "./uploadWords";
import type { AddImagesFlow } from "./useAddImagesFlow";

/** How many pictures the mosaic shows: one large, four beside it; the last says how many more. */
const PREVIEWED = 5;

/**
 * `naming` off leaves out the source's name: the new-project dialog names the
 * batch on its own step, and the source takes the files' name.
 */
export function UploadStep({ flow, naming = true }: { readonly flow: AddImagesFlow; readonly naming?: boolean }): JSX.Element {
  const [over, setOver] = useState(false);
  // A source already registered is a choice made; the selection reads back
  // what it was, and its ✕ is the way to choose again.
  const locked = flow.register.isPending;

  function onDrop(event: DragEvent<HTMLDivElement>): void {
    event.preventDefault();
    setOver(false);
    if (locked || event.dataTransfer.files.length === 0) return;
    flow.choose(Array.from(event.dataTransfer.files));
  }

  return (
    <div
      className="flex flex-col gap-4"
      onDragOver={(event) => {
        event.preventDefault();
        if (!locked) setOver(true);
      }}
      onDragLeave={(event) => {
        if (event.currentTarget.contains(event.relatedTarget as Node | null)) return;
        setOver(false);
      }}
      onDrop={onDrop}
      data-testid={flow.kind === "scans" ? "point-cloud-flow" : undefined}
    >
      {flow.files.length === 0 ? <Dropzone flow={flow} over={over} /> : <Selection flow={flow} over={over} naming={naming} />}

      {flow.register.isError && <FieldError data-testid="register-error">{refusalProse(flow.register.error)}</FieldError>}

      {flow.landed.length > 0 && flow.files.length === 0 && (
        <p className="text-xs text-pretty text-muted-foreground" data-testid="landed">
          Added this time: {flow.landed.map((one) => `“${one.name}”`).join(", ")}.
        </p>
      )}
    </div>
  );
}

function Pickers({ flow }: { readonly flow: AddImagesFlow }): JSX.Element {
  const files = useRef<HTMLInputElement>(null);
  const folder = useRef<HTMLInputElement>(null);
  const take = (list: FileList | null): void => {
    if (list !== null && list.length > 0) flow.choose(Array.from(list));
  };
  return (
    <div className="flex flex-wrap justify-center gap-2" key={flow.attempt}>
      <Button className={PRESS} onClick={() => files.current?.click()} data-testid="choose-files">
        <ImagePlus data-icon="inline-start" aria-hidden="true" />
        Choose files
      </Button>
      <Button variant="outline" className={PRESS} onClick={() => folder.current?.click()} data-testid="choose-folder">
        <FolderOpen data-icon="inline-start" aria-hidden="true" />
        Choose a folder
      </Button>
      <input ref={files} type="file" multiple className="sr-only" tabIndex={-1} aria-hidden="true" data-testid="file-input" onChange={(event) => take(event.target.files)} />
      <input
        ref={folder}
        type="file"
        multiple
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        data-testid="folder-input"
        {...({ webkitdirectory: "" } as Record<string, string>)}
        onChange={(event) => take(event.target.files)}
      />
    </div>
  );
}

function Dropzone({ flow, over }: { readonly flow: AddImagesFlow; readonly over: boolean }): JSX.Element {
  // No runtime, no clip: the zone never says it takes one.
  const prompt = flow.canDecode ? "Drop images, a folder, a video or point clouds" : "Drop images, a folder or point clouds";
  return (
    <div
      data-testid="dropzone"
      data-over={over ? "true" : "false"}
      className={cn(
        "flex min-h-64 flex-col items-center justify-center gap-4 rounded-xl border-2 border-dashed p-8 text-center transition-[border-color,background-color] duration-150 ease-out motion-reduce:transition-none",
        over ? "border-primary bg-primary/5" : "border-border bg-muted/30",
      )}
    >
      <span
        className={cn(
          "grid size-11 place-items-center rounded-xl bg-background shadow-xs ring-1 ring-border transition-transform duration-200 motion-reduce:transition-none",
          over && "-translate-y-0.5",
        )}
        style={{ transitionTimingFunction: EASE }}
      >
        <Upload className="size-5 text-muted-foreground" strokeWidth={1.75} aria-hidden="true" />
      </span>
      <div className="flex flex-col gap-1">
        <p className="text-sm font-medium">{over ? "Drop to add them" : prompt}</p>
        <p className="max-w-sm text-xs text-pretty text-muted-foreground">
          Adding the same files twice creates nothing new. Nothing is filtered here — the server reads every file and reports what it could not.
        </p>
      </div>
      <Pickers flow={flow} />
    </div>
  );
}

/** The ✕ every selection carries, over its media's corner: dark glass, legible on any picture. */
function ClearSelection({ flow }: { readonly flow: AddImagesFlow }): JSX.Element {
  return (
    <button
      type="button"
      className={cn(
        "absolute top-2 right-2 grid size-7 place-items-center rounded-full bg-neutral-950/55 text-neutral-50 backdrop-blur-sm outline-none hover:bg-neutral-950/70 focus-visible:ring-2 focus-visible:ring-ring/60 disabled:opacity-50",
        PRESS,
      )}
      data-testid="clear-files"
      aria-label="Clear selection"
      disabled={flow.register.isPending}
      onClick={flow.clear}
    >
      <X className="size-3.5" strokeWidth={2.5} aria-hidden="true" />
    </button>
  );
}

/** Choose again, from the caption: the same file picker the dropzone opens, for a new selection. */
function ChooseAgain({ flow }: { readonly flow: AddImagesFlow }): JSX.Element {
  const input = useRef<HTMLInputElement>(null);
  return (
    <>
      <Button type="button" variant="ghost" size="sm" className={cn("-mr-2 shrink-0", PRESS)} disabled={flow.register.isPending} data-testid="choose-again" onClick={() => input.current?.click()}>
        Choose again
      </Button>
      <input
        ref={input}
        key={flow.attempt}
        type="file"
        multiple
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(event) => {
          const list = event.target.files;
          if (list !== null && list.length > 0) flow.choose(Array.from(list));
        }}
      />
    </>
  );
}

function Selection({ flow, over, naming }: { readonly flow: AddImagesFlow; readonly over: boolean; readonly naming: boolean }): JSX.Element {
  const bytes = flow.files.reduce((sum, file) => sum + file.size, 0);
  return (
    <>
      <div className="flex flex-col gap-3" data-testid="selection">
        {/* The media, with its ✕; a drop over it is outlined, as the dropzone was. */}
        <div className={cn("relative rounded-xl transition-[box-shadow] duration-150 ease-out motion-reduce:transition-none", over && "ring-2 ring-primary ring-offset-2 ring-offset-background")}>
          {flow.kind === "video" ? <ClipPreview flow={flow} /> : flow.kind === "scans" ? <ScanList files={flow.files} /> : <Mosaic files={flow.files} />}
          <ClearSelection flow={flow} />
        </div>
        <Caption flow={flow} bytes={bytes} />
        {flow.kind === "video" && <ClipVerdict flow={flow} />}
      </div>

      {flow.kind === "mixed" && (
        <FieldError data-testid="mixed-drop">Add point clouds (.pcd, .ply) separately from other files.</FieldError>
      )}

      {flow.kind === "scans" && <ScanFrameField flow={flow} />}

      {naming && (flow.kind === "images" || flow.kind === "scans") && <SourceNameField flow={flow} />}

      {flow.register.isPending && (
        <p className="flex items-center gap-2 text-xs text-muted-foreground tabular-nums" aria-live="polite" data-testid="uploading">
          <Spinner aria-hidden="true" />
          Uploading {plural(flow.files.length, flow.kind === "scans" ? "scan" : "image")} · {formatBytes(bytes)}…
        </p>
      )}
    </>
  );
}

/** The extensions in a selection, as a person reads them: `JPEG · PNG`. */
function formatsOf(files: readonly File[]): string {
  const seen = new Set(files.map((file) => (/\.([a-z0-9]+)$/i.exec(file.name)?.[1] ?? "").toUpperCase().replace("JPG", "JPEG")).filter((one) => one !== ""));
  return [...seen].join(" · ");
}

/** The caption under the media: what was chosen, then its facts on one line, and Choose again. */
function Caption({ flow, bytes }: { readonly flow: AddImagesFlow; readonly bytes: number }): JSX.Element {
  const file = flow.files[0];
  let facts: JSX.Element;
  if (flow.kind === "video") {
    const { inspection } = flow.clip;
    const summary = [
      ...(inspection !== null && flow.clip.duration > 0 ? [clock(flow.clip.duration)] : []),
      ...(inspection !== null && inspection.displayWidth > 0 ? [`${inspection.displayWidth}×${inspection.displayHeight}`] : []),
      formatBytes(bytes),
    ];
    facts = (
      <span className="text-xs text-muted-foreground tabular-nums">
        <span data-testid="clip-summary">{summary.join(" · ")}</span>
        {inspection !== null && <ClipFacts inspection={inspection} part="facts" />}
      </span>
    );
  } else {
    const ends = flow.kind === "scans" && flow.files.length > 1 ? ` · ${flow.files[0]?.name ?? ""} → ${flow.files.at(-1)?.name ?? ""}` : "";
    facts = <span className="text-xs text-muted-foreground tabular-nums">{[formatBytes(bytes), formatsOf(flow.files)].filter((one) => one !== "").join(" · ") + ends}</span>;
  }
  return (
    <div className="flex items-start gap-3">
      <div className="flex min-w-0 flex-1 flex-col gap-0.5">
        <span className="truncate text-sm font-medium" data-testid="chosen" title={flow.files.length === 1 ? file?.name : undefined}>
          {chosenLabel(flow.files, flow.kind)}
        </span>
        {facts}
      </div>
      <ChooseAgain flow={flow} />
    </div>
  );
}

function SourceNameField({ flow }: { readonly flow: AddImagesFlow }): JSX.Element {
  const nameId = useId();
  return (
    <div className="flex max-w-sm flex-col gap-1.5">
      <Label htmlFor={nameId}>Source name</Label>
      <Input
        id={nameId}
        data-testid="source-name"
        value={flow.sourceName}
        placeholder={flow.source?.name ?? flow.suggestedName}
        disabled={flow.register.isPending || flow.source !== null}
        onChange={(event) => flow.setSourceName(event.target.value)}
      />
      <p className="text-xs text-pretty text-muted-foreground">
        Names the source — and a new batch takes its name. Without one the server calls both by the upload&apos;s content digest.
      </p>
    </div>
  );
}

/** A blob URL for a file, made and revoked by the same effect, so a remount never revokes one in use. */
function useObjectUrl(file: File | null): string | null {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (file === null || typeof URL.createObjectURL !== "function") return;
    const made = URL.createObjectURL(file);
    setUrl(made);
    return () => {
      setUrl(null);
      URL.revokeObjectURL(made);
    };
  }, [file]);
  return url;
}

function Thumb({ file, className }: { readonly file: File; readonly className?: string }): JSX.Element {
  const url = useObjectUrl(file.type.startsWith("image/") ? file : null);
  const [broken, setBroken] = useState(false);
  return (
    // The image outline: a 1px edge inside every picture, so a white frame still has one.
    <div className={cn("vs-image-outline relative overflow-hidden bg-stage", className)} title={file.name} role="img" aria-label={file.name} data-testid="selection-thumb">
      {url === null || broken ? (
        <span className="grid size-full place-items-center text-muted-foreground">
          <FileQuestion className="size-4" aria-hidden="true" />
        </span>
      ) : (
        // The browser's own reading of the picture; one it cannot draw falls
        // back to the icon — the server still decides whether it is an image.
        <img src={url} alt="" loading="lazy" decoding="async" className="size-full object-cover" onError={() => setBroken(true)} />
      )}
    </div>
  );
}

/**
 * The pictures as a mosaic, rounded as one: one alone fills the width; two
 * share it; three and four sit in a grid; five or more lead with the first at
 * twice the size and four beside it, the last saying how many more.
 */
function Mosaic({ files }: { readonly files: readonly File[] }): JSX.Element {
  const shown = files.slice(0, PREVIEWED);
  const rest = files.length - shown.length;
  const lead = shown.length >= 5;
  const columns = shown.length === 1 ? "grid-cols-1" : shown.length === 2 ? "grid-cols-2" : shown.length === 3 ? "grid-cols-3" : shown.length === 4 ? "grid-cols-2" : "grid-cols-4";
  return (
    <div className={cn("grid gap-1 overflow-hidden rounded-xl", columns)} data-testid="selection-names">
      {shown.map((file, at) => (
        <div key={`${file.name}-${at}`} className={cn("relative", lead && at === 0 && "col-span-2 row-span-2")}>
          <Thumb file={file} className={cn("size-full", shown.length === 1 ? "aspect-video" : "aspect-[4/3]")} />
          {at === shown.length - 1 && rest > 0 && (
            <span className="absolute inset-0 grid place-items-center bg-neutral-950/55 text-sm font-medium text-neutral-50 tabular-nums" data-testid="selection-more">
              +{formatCount(rest)}
            </span>
          )}
        </div>
      ))}
    </div>
  );
}

/** The scans have no picture to show before they are read, so their names are the media: one row each. */
function ScanList({ files }: { readonly files: readonly File[] }): JSX.Element {
  return (
    <ul className="flex max-h-56 flex-col divide-y divide-border/70 overflow-y-auto rounded-xl bg-muted/40 pr-10 text-xs" data-testid="selection-names">
      {files.map((file, at) => (
        <li key={`${file.name}-${at}`} className="flex items-center gap-2 px-3 py-2">
          <Box className="size-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
          <span className="min-w-0 flex-1 truncate font-mono" title={file.name}>
            {file.name}
          </span>
          <span className="text-muted-foreground tabular-nums">{formatBytes(file.size)}</span>
        </li>
      ))}
    </ul>
  );
}

/**
 * The scans' frame. No default: the server cannot read it from the bytes, and a
 * wrong guess is a dataset silently drawn in the wrong axes. It is asked here,
 * before the upload, because the frame rides on the registration itself.
 */
function ScanFrameField({ flow }: { readonly flow: AddImagesFlow }): JSX.Element {
  const locked = flow.register.isPending || flow.source !== null;
  return (
    <fieldset className="flex flex-col gap-2" data-testid="scan-frame">
      <legend className="mb-2 flex w-full items-baseline justify-between gap-3 text-sm font-medium">
        Coordinate frame
        <span className="text-xs font-normal text-muted-foreground">Required — it cannot be read from the files</span>
      </legend>
      <div className="grid gap-2 sm:grid-cols-3" role="radiogroup" aria-label="Coordinate frame">
        {SCAN_FRAMES.map((option) => {
          const on = flow.frame === option.value;
          return (
            <button
              key={option.value}
              type="button"
              role="radio"
              aria-checked={on}
              disabled={locked}
              data-testid={`scan-frame-${option.value}`}
              onClick={() => flow.setFrame(option.value)}
              className={cn(
                "flex min-h-10 flex-col items-start gap-1 rounded-lg border p-3 text-left outline-none focus-visible:ring-2 focus-visible:ring-ring/50 disabled:cursor-default disabled:opacity-60",
                PRESS,
                on ? "border-foreground/40 bg-muted/60 shadow-xs" : "border-border hover:bg-muted/40",
              )}
            >
              <span className="flex w-full items-center justify-between text-sm font-medium">
                {option.label}
                {on && <Check className="size-4" aria-hidden="true" />}
              </span>
              <span className="text-xs text-muted-foreground">{option.axes}</span>
            </button>
          );
        })}
      </div>
    </fieldset>
  );
}

/**
 * The clip itself, playable, at the column's width. Until the player has its
 * first frame it stays the same dark frame — no grey box, no controls arriving
 * one by one — and then fades in (150 ms). `#t=0.001` asks for that frame
 * without buffering the clip.
 */
function ClipPreview({ flow }: { readonly flow: AddImagesFlow }): JSX.Element {
  const url = flow.clip.clipUrl;
  const [shown, setShown] = useState<string | null>(null);
  const ready = url !== null && shown === url;
  return (
    <div className="vs-image-outline relative aspect-video w-full overflow-hidden rounded-xl bg-neutral-950">
      {!ready && (
        <span className="absolute inset-0 grid place-items-center text-neutral-500" data-testid="clip-preview-loading">
          <Film className="size-6" strokeWidth={1.5} aria-hidden="true" />
        </span>
      )}
      {url !== null && (
        <video
          key={url}
          src={`${url}#t=0.001`}
          preload="metadata"
          controls={ready}
          muted
          playsInline
          onLoadedData={() => setShown(url)}
          className={cn("size-full object-contain transition-opacity duration-150 ease-out motion-reduce:transition-none", ready ? "opacity-100" : "opacity-0")}
          aria-label={flow.files[0]?.name ?? "The clip"}
        />
      )}
    </div>
  );
}

/** Under the caption: still reading, whether this browser can decode it, or why it cannot be read. */
function ClipVerdict({ flow }: { readonly flow: AddImagesFlow }): JSX.Element | null {
  const { inspection, unreadable } = flow.clip;
  if (inspection === null && unreadable === null) {
    return (
      <span className="flex items-center gap-1.5 text-xs text-muted-foreground" data-testid="clip-inspecting">
        <Spinner aria-hidden="true" />
        Reading the clip…
      </span>
    );
  }
  if (unreadable !== null) {
    return (
      <Alert variant="destructive" data-testid="clip-unreadable">
        <AlertTitle>This clip could not be read</AlertTitle>
        <AlertDescription>{decodeProse(unreadable)}</AlertDescription>
      </Alert>
    );
  }
  if (inspection === null) return null;
  return (
    <>
      <ClipFacts inspection={inspection} part="verdict" />
      {inspection.refusal !== undefined && <ClipRefusal refusal={inspection.refusal} inspection={inspection} />}
    </>
  );
}
