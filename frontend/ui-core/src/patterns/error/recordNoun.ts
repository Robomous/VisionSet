const GONE = /^([A-Z]+(?:_[A-Z]+)*)_NOT_FOUND$/;

/**
 * Whether a refusal says a record is not on record. Read off the code, which is
 * the meaning; the HTTP status is only diagnostic.
 */
export function isNotOnRecord(code: string | undefined): boolean {
  return GONE.test(code ?? "");
}

/** A record's noun from its refusal code, for the error page's words: `PROJECT_NOT_FOUND` → "project". */
export function recordNoun(code: string | undefined): string {
  const match = GONE.exec(code ?? "");
  return match?.[1]?.toLowerCase().replace(/_/g, " ") ?? "page";
}
