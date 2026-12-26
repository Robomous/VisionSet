/**
 * VisionSet's design-token extensions, layered over `@robomous/ui-core`.
 *
 * The foundation (shadcn preset + `brand`) lives in the package, whose
 * stylesheet is the only copy of its values. VisionSet keeps `stage` (the
 * annotator's surround), `origin-custom` (the Customized
 * origin's glyph on the Models page), and `partway`, the colour of work partway done (its own name: the package has a `progress`, a blue). `styles.css` here declares them following shadcn's own extension
 * convention, and `tokens.test.ts` asserts the two agree, declaration for
 * declaration.
 */

/** The variable names VisionSet keeps beyond the foundation's vocabulary. */
export const EXTENSIONS = [
  "stage",
  "origin-custom",
  "partway",
] as const;

export const EXTENSION_LIGHT: Readonly<Record<string, string>> = Object.freeze({
  // The annotator's surround — the neutral a photograph is judged against.
  stage: "oklch(0.94 0 0)",
  // Where a model's weights come from, as its origin logo's colour. Theme-stable.
  "origin-custom": "oklch(0.65 0.15 250)",
  // Work partway done: a ring's arc, a meter's fill. Its track is this at 15%.
  partway: "oklch(0.45 0.045 92)",
});

export const EXTENSION_DARK: Readonly<Record<string, string>> = Object.freeze({
  stage: "oklch(0.24 0 0)",
  "origin-custom": "oklch(0.65 0.15 250)",
  partway: "oklch(0.8 0.05 92)",
});
