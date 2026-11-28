/** A record's noun from its refusal code, for the error page's words: `PROJECT_NOT_FOUND` → "project". */
export function recordNoun(code: string | undefined): string {
  const match = /^([A-Z]+(?:_[A-Z]+)*)_NOT_FOUND$/.exec(code ?? "");
  return match?.[1]?.toLowerCase().replace(/_/g, " ") ?? "page";
}
