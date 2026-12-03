/**
 * Verifying a pasted token, once, for every place that asks for one: the front
 * door's form (`TokenGate`) and Settings → Access ("Use a different token").
 *
 * ## The token is verified before it is adopted
 *
 * Storing whatever was pasted and letting the first screen fail would be simpler
 * and is wrong: the failure lands on a project list, which then shows an error
 * about projects when the real problem is the credential. So this spends one
 * request — `GET /projects`, the cheapest authenticated route the contract has —
 * and only calls `signIn` when it comes back 200.
 *
 * The request is made with a **throwaway client** rather than through the session,
 * because adopting the credential is precisely what is being decided. That also
 * keeps the query cache clean: a rejected token never lands an entry in it.
 *
 * ## Every refusal reads the same, because the API means it to
 *
 * The API answers one identical 401 for a missing, malformed, unknown or revoked
 * token — a body that distinguished them would be an oracle for which credentials
 * exist. This does not try to be more helpful than the contract allows: one
 * sentence, and a pointer at the command that mints one. The *other* failures are
 * worth telling apart, and are: a server that is not running (`NETWORK_ERROR`) is
 * the most likely failure of all on a local-first tool, and saying "check the
 * token" to somebody who has not started `visionset server` sends them the wrong way
 * for ten minutes.
 */

import { useCallback } from "react";

import { asApiError, checks, NETWORK_ERROR, refusalProse, unwrap } from "@visionset/ui-core";
import { useOssSession } from "../data/OssSession";
import { createOssDataClient } from "../data/ossClient";

/**
 * Check a candidate token and adopt it when the server accepts it.
 *
 * Answers `null` once the token is the credential in use, or the sentence that tells
 * the person why it is not. It never rejects, and nothing about the secret is logged,
 * kept or put in an address: it exists in this call, and in `signIn` once accepted.
 */
export function useTokenCheck(): (candidate: string) => Promise<string | null> {
  const { baseUrl, signIn } = useOssSession();
  return useCallback(
    async (candidate) => {
      try {
        const probe = createOssDataClient({ baseUrl, token: candidate });
        // The answer is thrown away — only its status is the question. There is deliberately
        // no `limit`: `docs/content/api.md` gives paging parameters to exactly one collection,
        // the batch asset listing, and this one does not have them.
        // Checked like every other read, even though the answer is discarded: a server
        // that cannot answer `/projects` in the contract's shape is not one to sign into,
        // and an exemption here would be a hole the wiring gate has to allowlist forever.
        unwrap(await probe.GET("/projects", {}), checks.checkListProjects);
        signIn(candidate);
        return null;
      } catch (cause) {
        return refusalOf(cause);
      }
    },
    [baseUrl, signIn],
  );
}

/**
 * What to tell somebody whose token did not work.
 *
 * Three cases, and the split is by **what they should do next** rather than by
 * status — the same rule `MediaError` follows in the kernel.
 */
function refusalOf(cause: unknown): string {
  const failure = asApiError(cause);
  if (failure.isUnauthorized) {
    return "That token was refused. It may be mistyped, revoked, or minted for a different workspace.";
  }
  if (failure.code === NETWORK_ERROR) {
    return "No answer from the server. Is `visionset server` running?";
  }
  // Everything else through the shared vocabulary. The two branches above stay
  // local because they are about *this* screen — a token being refused and a
  // server not answering are the sign-in screen's own two failures, and the
  // generic sentences would be worse. That is the same division the approve
  // dialog makes: one vocabulary, and a screen may say something more specific
  // where it genuinely knows more.
  return refusalProse(cause);
}
