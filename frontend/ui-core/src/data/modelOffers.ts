/**
 * Which models answer a question, read off the offers the server declares.
 *
 * An offer is one indivisible tuple — a task, the prompt it is asked with, the
 * shapes it answers in — and the server is what relates them
 * (`kernel/domain/compatibility.py`). A checkpoint serving boxes for words and
 * masks for a point does not serve boxes for a point, so a question is matched
 * against **one offer at a time**, never against the union of a model's tasks
 * and the union of its prompts. This module is that match and nothing more: it
 * reads `offers` and never recomputes what a model may do, which is
 * `ui-capabilities`' rule.
 *
 * One checkpoint keeps one identity and appears in every list one of its offers
 * answers — once each, never twice in the same list.
 */

import type { components } from "../generated/api";
import type { CuratedEntry, InstalledProvider } from "./inferenceQueries";

export type Offer = components["schemas"]["OfferOut"];

/** What a surface asks of the catalog. An axis left out asks nothing of it. */
export interface ModelQuestion {
  readonly task?: string;
  readonly prompt?: string;
  readonly geometries?: readonly string[];
}

/** Anything that declares what it answers — a connection, a curated entry, a browser model. */
export interface Offering {
  readonly offers?: readonly Offer[];
}

const NO_OFFERS: readonly Offer[] = [];

export function offersOf(model: Offering): readonly Offer[] {
  return model.offers ?? NO_OFFERS;
}

/**
 * Whether one offer answers the question: every axis the question names matches
 * it, and it shares at least one shape with the question's geometries — the
 * server's own reading.
 */
export function offerAnswers(offer: Offer, question: ModelQuestion): boolean {
  if (question.task !== undefined && offer.task !== question.task) return false;
  if (question.prompt !== undefined && offer.prompt !== question.prompt) return false;
  if (question.geometries === undefined) return true;
  const shapes = new Set(question.geometries);
  return offer.produces.some((shape) => shapes.has(shape));
}

/** The models with an offer that answers the whole question, in the order given. */
export function modelsFor<T extends Offering>(models: readonly T[], question: ModelQuestion = {}): T[] {
  return models.filter((model) => offersOf(model).some((offer) => offerAnswers(offer, question)));
}

/** The offers of one model that answer the question, each whole. */
export function answeringOffers(model: Offering, question: ModelQuestion = {}): readonly Offer[] {
  return offersOf(model).filter((offer) => offerAnswers(offer, question));
}

/** The tasks a model answers the question in, in the order its offers first name them. */
export function tasksOf(model: Offering, question: ModelQuestion = {}): readonly string[] {
  return [...new Set(answeringOffers(model, question).map((offer) => offer.task))];
}

/** The shapes the offers that answer the question write. */
export function shapesOf(model: Offering, question: ModelQuestion = {}): readonly string[] {
  return [...new Set(answeringOffers(model, question).flatMap((offer) => offer.produces))];
}

/** The key one checkpoint is known by across a connection, a catalog entry and a download. */
export function identityOf(model: { readonly model_id: string; readonly model_revision: string }): string {
  return `${model.model_id}@${model.model_revision}`;
}

/** The distinct tasks any of these models answers, in the order they are first named. */
export function tasksAcross(models: readonly Offering[]): readonly string[] {
  return [...new Set(models.flatMap((model) => offersOf(model).map((offer) => offer.task)))];
}

/** A curated entry with the offers its family declares, which the provider carries once per family. */
export type OfferedEntry = CuratedEntry & Offering;

/** The catalog's entries, each carrying its family's offers. */
export function offeredEntries(providers: readonly InstalledProvider[]): readonly OfferedEntry[] {
  return providers.flatMap((provider) =>
    provider.curated.map((entry) => ({ ...entry, offers: provider.offers?.[entry.family] ?? NO_OFFERS })),
  );
}
