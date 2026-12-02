// Run with: pnpm test:scripts  (also part of the root `pnpm test`)
//
// VisionSet decodes video in the browser, and on the server only through one door: the optional,
// system-installed FFmpeg, run as a subprocess by one adapter module behind the `VideoDecoder`
// port (docs/content/architecture/decisions/a-server-decoder-is-an-optional-system-program.md).
// Everything else stays as it was: no decoding library in the dependency graph, no decoder
// bundled into a wheel or installed by an image, no second module that launches a decoder.
// Re-acquiring one of those would not announce itself. It would arrive as a convenience: a
// wheel with a WASM build in it, one `apt-get install ffmpeg` line added to a Dockerfile to make
// a job green, a second module that shells out "just for the CLI".
//
// So the rule is machine-checked rather than remembered. This gate reads `git ls-files` — the
// index, like the other gates here, so a violation staged for commit is caught and an untracked
// scratch file is not — and refuses the banned names anywhere they could *run*. The one narrow
// exemption is `NAMES_ALLOWED_IN`: the adapter module may name the two programs it runs, and
// every other banned pattern still applies to it.
//
// Prose is deliberately out of scope. Markdown is skipped entirely, because the decision and the
// migrations around it have to remain documentable.
//
// ## What this gate does not catch
//
// Stated plainly, because a gate trusted for more than it does is worse than one whose limit is
// written down. Everything here is a **literal match on one line of one tracked file**, so it
// cannot see:
//
//   - **a name that is assembled rather than written.** `"ff" + "mpeg"`, a binary read out of
//     `os.environ`, a `shutil.which(TOOL)` whose `TOOL` came from config — none of them contain
//     the banned string, and no name-based check ever will. `shutil.which` itself is not banned
//     because this repository uses it legitimately to find its own console script.
//   - **a decoder nobody has named yet.** The list below is the libraries that exist today. A new
//     one arrives unlisted, and adding it here is part of noticing it.
//   - **a call split over several lines.** The scan is line-by-line, so `predict(\n  source=…)`
//     slips through where `predict(source=…)` does not.
//   - **a transitive dependency that decodes without saying so.** Lockfiles are scanned by name,
//     which catches a decoder that arrives under its own, and nothing else.
//
// The first, second and fourth of those are closed at run time rather than here:
// `tests/architecture/test_no_server_video_decoder.py` imports every module the distribution
// ships in a fresh interpreter and asserts that no decoder module is loaded and no program is
// started, and that a decoder program is only ever started from the adapter module.
// What stays open is a code path that decodes only given real input, which neither gate drives.
//
// So this is a tripwire against the *convenient* reintroduction — the one that arrives as a
// one-line install, a new dependency, or an import somebody reached for without thinking — and
// not a sandbox. Deliberate evasion is out of scope; review is what covers that.
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { test } from "node:test";

const REPO = fileURLToPath(new URL("../../", import.meta.url));
// This file and its runtime counterpart are the two places the banned names are *listed*, so
// they are the two the scan skips.
const EXEMPT = new Set([
  "tests/scripts/no_server_video_decode.test.mjs",
  "tests/architecture/test_no_server_video_decoder.py",
]);

/** Every tracked file, from the index rather than the working tree. */
function trackedFiles() {
  const result = spawnSync("git", ["ls-files", "-z"], { cwd: REPO, encoding: "utf8" });
  assert.equal(result.status, 0, `git ls-files failed: ${result.stderr}`);
  return result.stdout.split("\0").filter(Boolean);
}

// Markdown carries the history; everything else here is something that executes, installs,
// resolves a dependency or configures a build. Lockfiles are in scope on purpose: a transitive
// WASM codec is exactly the arrival this gate exists to notice.
// The adapter that runs the system decoder must name the programs it runs, and nothing else may.
// Only the program-name pattern is lifted there; every other pattern below still applies to it.
const PROGRAM_NAMES = /\bffmpeg\b|\bffprobe\b/i;
const NAMES_ALLOWED_IN = new Set(["src/visionset/video/ffmpeg_decoder.py"]);

const SKIPPED_EXTENSIONS = new Set([".md", ".mdx", ".webm", ".mp4", ".mov", ".mkv", ".png", ".jpg", ".jpeg", ".ico", ".woff2"]);

const BANNED = [
  {
    pattern: /\bFfmpegVideoProcessor\b/,
    why: "the old ffmpeg adapter is deleted; the server decoder is FfmpegDecoder behind the VideoDecoder port",
  },
  {
    pattern: /\bVideoProcessor\b/,
    why: "the VideoProcessor port is deleted — the ports are VideoDecoder (server) and VideoMaterializer (browser)",
  },
  {
    pattern: PROGRAM_NAMES,
    why: "only src/visionset/video/ffmpeg_decoder.py may name or run ffmpeg/ffprobe; nothing may install them",
  },
  {
    pattern: /@ffmpeg\/|ffmpeg\.wasm/i,
    why: "a WASM decoder is still a server-side decoder, and still a fallback this architecture refuses",
  },
  {
    pattern: /@mediabunny\/server/,
    why: "Mediabunny's server build decodes outside the browser; VisionSet uses the browser build only",
  },
  {
    pattern: /\blibav(codec|format|util)\b|\bPyAV\b|\bimport av\b|\bfrom av\b|\bimageio-ffmpeg\b|\bdecord\b/i,
    why: "a native decoding library is the same regression wearing a different name",
  },
  {
    // PyAV's *import* is banned above, but a dependency never arrives spelled that way: the
    // distribution is called `av`, so `"av>=13"` in a manifest and `name = "av"` in a lockfile
    // are what a reintroduction actually looks like — and both used to sail past a ban on the
    // project's marketing name, which defeated the stated reason for scanning lockfiles at all.
    pattern: /\bname\s*=\s*["']av["']|["']av["']|["']av\s*[><=!~]|^av\s*[><=!~]/,
    why: "`av` is PyAV's distribution name — a manifest or lockfile entry for it is a native decoder arriving",
  },
  {
    // The decoder libraries that exist today and are not spelled ffmpeg. Every one of them will
    // read a clip on this machine; several ship their own bundled ffmpeg, which is the same
    // regression with the install step hidden inside a wheel.
    pattern: /\btorchcodec\b|\bmoviepy\b|\bskvideo\b|\bvidgear\b|\bimageio\b/i,
    why: "a Python video-reading library is a server-side decoder, bundled ffmpeg or not",
  },
  {
    pattern: /\btorchvision\.io\b|\bread_video\b|\bVideoReader\b|\bvideo_reader\b/,
    why: "torchvision's video readers decode a clip in this process",
  },
  {
    // The likeliest accidental reintroduction, and the one a name-based ban misses: OpenCV
    // is already resolvable here through the local-inference extra, and `cv2.VideoCapture`
    // is a complete server-side decoder. Nothing bans importing a package that is installed,
    // so the capability has to be banned by name at its call site.
    pattern: /\bVideoCapture\b|\bcv2\.Video/,
    why: "cv2.VideoCapture is a server-side video decoder, whatever package it arrived in",
  },
  {
    // The same shape one level up. `ultralytics` is a legitimate dependency here — it is how
    // releases are exported — so it cannot be banned by name; what is banned is the one call
    // that makes it a decoder. `model.predict(source="clip.mp4")` hands the path to cv2
    // internally and never writes `VideoCapture` anywhere a reader would see it.
    pattern: /\.(?:predict|track)\s*\(\s*(?:[^)]*,\s*)?source\s*=/,
    why: "a `source=` prediction decodes whatever it is pointed at, which is how a clip gets read without naming a decoder",
  },
];

/** Every banned line of one file, as `file:line: text → why`. */
function offencesIn(file, text) {
  const offences = [];
  const lines = text.split("\n");
  for (const { pattern, why } of BANNED) {
    if (pattern === PROGRAM_NAMES && NAMES_ALLOWED_IN.has(file)) continue;
    for (const [index, line] of lines.entries()) {
      if (pattern.test(line)) {
        offences.push(`${file}:${index + 1}: ${line.trim()}\n    → ${why}`);
      }
    }
  }
  return offences;
}

test("nothing that runs, installs or resolves can bring back a server-side video decoder", () => {
  const offences = [];
  for (const file of trackedFiles()) {
    if (EXEMPT.has(file)) continue;
    if (SKIPPED_EXTENSIONS.has(path.extname(file).toLowerCase())) continue;

    let text;
    try {
      text = readFileSync(path.join(REPO, file), "utf8");
    } catch {
      continue; // unreadable or binary — nothing executable we can assert about
    }
    offences.push(...offencesIn(file, text));
  }

  // Capped rather than dumped: on the commit that first removed ffmpeg this listed two hundred
  // occurrences, and a wall of them is harder to act on than the first few plus a count.
  const shown = offences.slice(0, 25);
  const rest = offences.length - shown.length;
  assert.equal(
    offences.length,
    0,
    `server-side video decoding must not return — ${offences.length} occurrence(s):\n\n` +
      `${shown.join("\n\n")}\n${rest > 0 ? `\n…and ${rest} more.\n` : ""}\n` +
      "If an occurrence is genuinely historical prose, it belongs in a Markdown file, which this gate skips.",
  );
});

test("the program names are allowed in the adapter module and nowhere else", () => {
  const adapter = [...NAMES_ALLOWED_IN][0];
  const call = 'argv = ["ffprobe", "-v", "error"]';
  assert.deepEqual(offencesIn(adapter, call), []);
  for (const elsewhere of [
    "src/visionset/video/other.py",
    "src/visionset/server/routes/video_imports.py",
    "src/visionset/kernel/services/video_ingest_service.py",
    "docker/Dockerfile",
  ]) {
    assert.equal(offencesIn(elsewhere, call).length, 1, `${elsewhere} must not name the program`);
  }
  // The exemption lifts one pattern, not the gate: a decoding library is still refused there.
  assert.equal(offencesIn(adapter, "import av").length, 1);
  assert.equal(offencesIn(adapter, "cap = cv2.VideoCapture(path)").length, 1);
});

test("the gate actually fires", () => {
  // A gate nobody has seen fail is a gate nobody knows works. The probe never touches the
  // repository: the banned patterns are pure functions of a string, so a string is enough.
  const probes = [
    'processor = FfmpegVideoProcessor()',
    'from visionset.kernel.ports import VideoProcessor',
    "RUN apt-get install -y ffmpeg",
    'subprocess.run(["ffprobe", "-show_streams"])',
    '"@ffmpeg/ffmpeg": "^0.12.0"',
    '"@mediabunny/server": "^1.0.0"',
    "import av",
    "from av import VideoFrame",
    'av = require("av")',
    "cap = cv2.VideoCapture(path)",
    // One probe per hole this gate used to have, each verified against the real pattern rather
    // than assumed: the distribution name, an unlisted library, and the decoding call that
    // names no decoder.
    '    "av>=13",',
    'name = "av"',
    "av==13.1.0",
    '    "torchcodec",',
    "from torchcodec.decoders import VideoDecoder",
    "clip = moviepy.VideoFileClip(path)",
    "frames, _, _ = torchvision.io.read_video(path)",
    "for frame in imageio.v3.imiter(path):",
    'results = model.predict(source="clip.mp4")',
    'for r in model.track(stream=True, source=path):',
  ];
  for (const probe of probes) {
    assert.ok(
      BANNED.some(({ pattern }) => pattern.test(probe)),
      `no banned pattern matched: ${probe}`,
    );
  }
});

test("the migration stays documentable and the browser stack stays allowed", () => {
  // The two false positives that would make this gate a liability rather than an asset.
  const allowed = [
    "VisionSet used to decode video with ffmpeg; it no longer does.", // prose, and .md is skipped anyway
    "import { Input, BlobSource, CanvasSink } from 'mediabunny';",
    "export class MediabunnyVideoMaterializer implements VideoMaterializer {",
    '"mediabunny": "1.56.1"',
    // WebCodecs is the browser's own decoder and shares vocabulary with the banned libraries;
    // so does the repository's one legitimate `predict` call. Both would be caught by a
    // lazier spelling of the patterns above, which is why each has a probe here.
    "const decoder = new VideoDecoder({ output, error });",
    "const track = await input.getPrimaryVideoTrack();",
    "answer = next(iter(runner.predict(request)), None)",
    "def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:",
  ];
  for (const line of allowed.slice(1)) {
    assert.ok(
      !BANNED.some(({ pattern }) => pattern.test(line)),
      `the browser stack must stay allowed, but a pattern matched: ${line}`,
    );
  }
});
