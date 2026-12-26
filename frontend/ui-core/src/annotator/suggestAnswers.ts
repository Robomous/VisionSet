/** The server's suggest, detect and proposal answers, as the engine's. */

import { parseGeometry, type Answer, type Point, type Suggestion } from "@visionset/annotator";

import type { DetectionOut, ProposalSet, SuggestionOut } from "../data/inferenceQueries";
import { connectionClaim, pointClaim, type Asked, type AskedConnection } from "./suggestClaim";

/**
 * The wire's suggestion as the engine's, or `null` for an answer with nothing in
 * it.
 *
 * `parseGeometry` rather than a cast: it is the annotator's own *"unknown in,
 * typed out"* door, and a suggestion arrives on the same wire an annotation does.
 * A shape this build cannot read is treated as no suggestion rather than crashing
 * a render — the same call `paintAnnotation` makes when the document moves under
 * it — because the alternative is a `WireFormatError` thrown out of a mutation
 * callback, where nothing is listening.
 *
 * A region whose geometry will not parse is **dropped rather than fatal**: the
 * others are still perfectly good proposals, and an answer that lost one shape
 * is a better outcome than an answer that lost all of them.
 */
export function readAnswer(answer: SuggestionOut, asked: Asked): Answer {
  const suggestions: Suggestion[] = [];
  for (const region of answer.regions) {
    try {
      const geometry = parseGeometry(region.geometry);
      const suggestedBy = pointClaim(asked, answer.model_ref, geometry.type);
      suggestions.push({
        geometry,
        confidence: answer.confidence,
        modelRef: answer.model_ref,
        contour: region.contour.map(
          (point: readonly number[]) => [point[0] ?? 0, point[1] ?? 0] as Point,
        ),
        ...(suggestedBy === undefined ? {} : { suggestedBy }),
        ...(region.already_labeled === true ? { alreadyLabeled: true } : {}),
      });
    } catch {
      continue;
    }
  }
  return {
    modelRef: answer.model_ref,
    confidence: answer.confidence,
    suggestions,
    parameters: answer.parameters,
  };
}

/**
 * A detect-and-outline answer as the engine's: each proposal keeps the detector's
 * score as its confidence and the segmenter's beside it, and its id, which accepting sends back.
 */
export function readProposals(set: ProposalSet): Answer {
  const suggestions: Suggestion[] = [];
  const labeled = new Set(set.already_labeled);
  for (const proposal of set.proposals) {
    try {
      suggestions.push({
        geometry: parseGeometry(proposal.geometry),
        confidence: proposal.confidence,
        modelRef: set.origin.model_ref,
        contour: [],
        labelClass: proposal.label_class,
        id: proposal.id,
        ...(proposal.mask_confidence == null ? {} : { maskConfidence: proposal.mask_confidence }),
        ...(labeled.has(proposal.id) ? { alreadyLabeled: true } : {}),
      });
    } catch {
      continue;
    }
  }
  return { modelRef: set.origin.model_ref, confidence: null, suggestions, parameters: [] };
}

/**
 * A detection as the engine's answer: each candidate keeps its own score, class
 * and model, and none carries a contour, so no Detail applies to it.
 */
export function readDetection(answer: DetectionOut, by: AskedConnection): Answer {
  const suggestedBy = connectionClaim(by, answer.model_ref, "text_detect");
  const suggestions: Suggestion[] = [];
  const labeled = new Set(answer.already_labeled);
  for (const candidate of answer.candidates) {
    try {
      suggestions.push({
        geometry: parseGeometry(candidate.geometry),
        confidence: candidate.confidence,
        modelRef: answer.model_ref,
        contour: [],
        labelClass: candidate.label_class,
        id: candidate.id,
        ...(suggestedBy === undefined ? {} : { suggestedBy }),
        ...(labeled.has(candidate.id) ? { alreadyLabeled: true } : {}),
      });
    } catch {
      continue;
    }
  }
  return { modelRef: answer.model_ref, confidence: null, suggestions, parameters: [] };
}
