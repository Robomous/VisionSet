/**
 * Unmount between tests, and let the unmount finish.
 *
 * `@testing-library/react` registers `cleanup` itself when a runner exposes
 * `afterEach` as a global. This suite runs with `globals: false` — imports in a
 * test file should say what the file uses — so the hook has to be registered by
 * hand. Without it every render accumulates in one `document.body` and a query
 * like `getByRole("alert")` starts failing with "found multiple elements" in
 * whichever test happens to run second. That is a harness bug that reads exactly
 * like a component bug, which is why it is worth a file and a comment.
 *
 * The drained macrotask is for work an unmount schedules rather than does.
 * Radix's focus scope returns focus from a `setTimeout(…, 0)` registered by its
 * unmount cleanup, so after `cleanup()` that timer is still pending. It fires
 * into the next test's first millisecond, and after a file's last test it races
 * the environment teardown: vitest tears jsdom down inside the worker's `stop`
 * message handler, libuv serves I/O callbacks before the next timers phase, and a
 * starved worker therefore wakes to the teardown first. The timer then builds a
 * `CustomEvent` from Node's restored global and dispatches it on a jsdom element,
 * which jsdom rejects — an uncaught `TypeError` that fails the run with every
 * test green. A timer scheduled here, after the radix one and for the same
 * duration, fires after it, so awaiting it is the guarantee that the document the
 * unmount targets is still there. `harness.test.tsx` asserts the property.
 */

import { cleanup } from "@testing-library/react";
import { toast } from "sonner";
import { afterEach } from "vitest";

afterEach(async () => {
  cleanup();
  await new Promise((resolve) => setTimeout(resolve, 0));
});

/**
 * Sonner's toast store is module-global and outlives `cleanup()` — unmounting a
 * `<Toaster />` removes its DOM, not the store's memory of what was announced.
 * Since sonner 2.0.8 a freshly mounted `<Toaster />` replays every toast still
 * in that store, so a toast fired in one test reappears beside the next test's
 * own — `getByText` on a toast message then fails with "found multiple
 * elements", in whichever test happens to announce the same thing second.
 * `dismiss()` with no id marks every active toast dismissed synchronously, and
 * the replay path skips dismissed ids.
 *
 * Dismissing also arms sonner's own unmount timer, a `setTimeout` of 200 ms that
 * ends in a React `setState`. After a file's last test that timer races the
 * environment teardown in the same way as the focus scope's above: it fires once
 * jsdom is gone, React reads `window`, and the run fails with every test green
 * (`ReferenceError: window is not defined`). So a test that left a toast active
 * unmounts, so the wait re-renders nothing a file's own teardown has already
 * taken a stub from, and then waits that timer out; one that did not pays nothing.
 * A test that dismissed its own toast has armed the same timer with nothing left
 * active, so a mounted `<Toaster />` counts as having spoken too.
 */
const SONNER_UNMOUNT_MS = 200;

afterEach(async () => {
  const mounted = typeof document !== "undefined" && document.querySelector("[data-sonner-toaster]") !== null;
  const spoke = toast.getToasts().length > 0 || mounted;
  toast.dismiss();
  cleanup();
  if (spoke) await new Promise((resolve) => setTimeout(resolve, SONNER_UNMOUNT_MS + 50));
});

/**
 * Two DOM methods jsdom does not implement, which Radix's `Select` and
 * `DropdownMenu` call while opening.
 *
 * `hasPointerCapture` is part of the Pointer Events API — jsdom implements the
 * events and not the capture model — and `scrollIntoView` is simply absent.
 * Neither is a behaviour worth simulating: the first answers "is this pointer
 * captured", which in a test is always no, and the second scrolls a viewport that
 * does not exist.
 *
 * Without them, opening a `Select` throws inside Radix and the test reads as "the
 * option is not there" — a component failure for a harness gap, which is the most
 * misleading shape a test failure has.
 */
if (typeof Element !== "undefined") {
  Element.prototype.hasPointerCapture ??= () => false;
  Element.prototype.setPointerCapture ??= () => undefined;
  Element.prototype.releasePointerCapture ??= () => undefined;
  Element.prototype.scrollIntoView ??= () => undefined;
}

/**
 * Give `FormData` back to the realm that owns `fetch`.
 *
 * vitest's jsdom environment replaces `globalThis.FormData` with jsdom's class
 * while leaving `fetch`, `Request` and `Response` as Node's (undici). The two do
 * not recognise each other: `new Request(url, { body: <jsdom FormData> })`
 * silently **stringifies** it, so a multipart upload arrives as
 * `text/plain: "[object FormData]"`.
 *
 * That is a realm mismatch and not a product bug — in a browser both come from the
 * same place — but it makes an upload untestable, and worse, it makes a *correct*
 * upload look exactly like the `[object File]` bug a missing `bodySerializer`
 * produces. So the realms are reconciled here rather than worked around in each
 * test.
 *
 * undici's class is not importable (undici is not a dependency), so it is taken
 * from an instance: parsing a form-encoded `Response` produces one, and its
 * constructor is the class `Request` will accept.
 */
const nodeFormData = (
  await new Response("k=v", {
    headers: { "content-type": "application/x-www-form-urlencoded" },
  }).formData()
).constructor as typeof FormData;

globalThis.FormData = nodeFormData;

/**
 * `URL.createObjectURL`, which jsdom does not implement at all.
 *
 * There is no blob URL scheme in jsdom and no object-URL registry behind it, so
 * the call is simply absent — and because `AssetThumbnail` makes it inside an
 * async effect, the `TypeError` lands *after* the test that caused it has passed.
 * That is the worst shape a failure has: vitest reports "83 passed, 1 error" and
 * names a test that was already green. It reproduced only in CI at first, because
 * whether the effect resolves before the environment is torn down is a race.
 *
 * The stand-in is a counter rather than a no-op, so a test can still assert that a
 * URL was handed out and that it was revoked — the leak this component exists to
 * avoid is exactly the kind a silent no-op would hide.
 */
let objectUrls = 0;
const revoked = new Set<string>();

// Assigned on a `typeof` check rather than with `??=`: a jsdom release that
// declares the property and leaves it `undefined` would satisfy neither `??=` nor
// a call, and the difference is invisible until CI.
if (typeof URL.createObjectURL !== "function") {
  URL.createObjectURL = () => `blob:visionset/${++objectUrls}`;
}
if (typeof URL.revokeObjectURL !== "function") {
  URL.revokeObjectURL = (url: string) => {
    revoked.add(url);
  };
}

/**
 * `localStorage`, which Node 26 declares on the global and leaves `undefined`.
 *
 * The fifth gap of this species in this file, and the first that comes from the
 * runtime rather than from jsdom. Node declares the property while
 * `--localstorage-file` is absent, so vitest's jsdom environment finds the key
 * already taken and never installs jsdom's own — the property reads as
 * `undefined` and `localStorage.getItem(...)` is a `TypeError` on a property
 * read, not a storage that accepts writes and forgets them.
 *
 * `sessionStorage` is declared by Node too, and vitest skips it for the same
 * reason — so that global is *Node's* `Storage`, not jsdom's. It is unaffected
 * only because Node's `sessionStorage` works with no flag while its
 * `localStorage` is `undefined` without `--localstorage-file`. That is why
 * the OSS app's `data/token.ts` and its tests pass under both majors while
 * `data/prefs.ts` does not. Any explanation predicting
 * both would break is wrong.
 *
 * The product code needs nothing: `storage()` in `prefs.ts` probes with a write
 * and answers `null` from its `catch`, so the caller already gets the default —
 * the behaviour that guard exists for, arriving through a cause nobody
 * anticipated. What has no `localStorage` is the test *bodies*, which reach the
 * property directly, as a browser lets them.
 *
 * Assigned on a `typeof` check rather than with `??=`: a property that is
 * declared and `undefined` satisfies neither `??=` nor a call, which is exactly
 * this case — the same point the `URL.createObjectURL` note above makes about a
 * jsdom release.
 *
 * The stand-in is jsdom's real `Storage` rather than a hand-rolled `Map`, because
 * this package still reaches `localStorage` through `data/prefs.ts`:
 * `screens/gallery.test.tsx`'s density preference writes through the UI, unmounts
 * and remounts within one test to assert the value actually survives, and
 * `screens/jobPanels.test.tsx`'s `afterEach` calls `.clear()` between tests. A stub
 * that swallowed writes, or whose `.clear()` was a no-op, would fail the first
 * silently wrong and the second not at all. A `url` is mandatory — jsdom's default
 * `about:blank` is an opaque origin and throws `SecurityError` on the first access.
 * Setup runs per test file, so each worker gets its own empty store and nothing is
 * shared across them, so long as files stay isolated, which is vitest's default.
 * Passing `--localstorage-file` is not the fix, tempting as it looks for the
 * `ExperimentalWarning` this block leaves behind: it makes the `typeof` check
 * above pass, so this block is skipped, and the suite runs against Node's one
 * process-wide on-disk store — `screens/jobPanels.test.tsx`'s `afterEach`
 * `clear()` would wipe a concurrently running file's data.
 */
if (typeof globalThis.localStorage?.setItem !== "function") {
  const { JSDOM } = await import("jsdom");
  globalThis.localStorage = new JSDOM("", {
    url: "http://localhost",
  }).window.localStorage;
}
