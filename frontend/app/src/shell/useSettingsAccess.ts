/**
 * What Settings → Access is given about the credential this browser uses.
 *
 * `ui-core` neither holds the credential nor knows how a token is checked, so the
 * app translates its session into the port the screen takes: which credential is
 * in use, the one verified way to adopt another (`useTokenCheck`, the front door's
 * own), and — on a token only — how to forget it. A browser session leaves
 * `onSignOut` out: it is a cookie the server set, one no script here can delete,
 * and "sign out" would be a lie about it (`OssSession`).
 */

import { useMemo } from "react";

import type { SettingsAccess } from "@visionset/ui-core";
import { useOssSession } from "../data/OssSession";
import { useTokenCheck } from "./useTokenCheck";

/** The access to offer, or `undefined` while no credential is held — Settings sits behind the gate, so that is only a moment. */
export function useSettingsAccess(): SettingsAccess | undefined {
  const { access, signOut } = useOssSession();
  const adoptToken = useTokenCheck();
  return useMemo(() => {
    if (access === "session") return { credential: "session", adoptToken };
    if (access === "token") return { credential: "token", adoptToken, onSignOut: signOut };
    return undefined;
  }, [access, adoptToken, signOut]);
}
