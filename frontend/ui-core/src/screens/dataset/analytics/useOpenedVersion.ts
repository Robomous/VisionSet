/** Which version is open, and the saved view it was opened for. */

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";

import { WORKING } from "../versions";
import { INITIAL_ANALYTICS, useAnalyticsViewState, type AnalyticsAction, type AnalyticsViewState } from "./analyticsState";

interface Opened {
  readonly version: string;
  /** Moves with every saved view opened, so the version already open starts over from it. */
  readonly turn: number;
  readonly state: AnalyticsViewState | null;
}

export interface OpenedVersion extends Opened {
  readonly open: (version: string) => void;
  readonly openSaved: (version: string, state: AnalyticsViewState) => void;
  /** The view has started from `state`; coming back to this version starts it afresh. */
  readonly consumed: () => void;
}

export function useOpenedVersion(): OpenedVersion {
  const [opened, setOpened] = useState<Opened>({ version: WORKING, turn: 0, state: null });
  const open = useCallback((version: string) => setOpened(({ turn }) => ({ version, turn, state: null })), []);
  const openSaved = useCallback((version: string, state: AnalyticsViewState) => setOpened(({ turn }) => ({ version, turn: turn + 1, state })), []);
  const consumed = useCallback(() => setOpened((now) => (now.state === null ? now : { ...now, state: null })), []);
  return useMemo(() => ({ ...opened, open, openSaved, consumed }), [opened, open, openSaved, consumed]);
}

export const OpenedVersionContext = createContext<OpenedVersion | null>(null);

/** The Analytics view's state, started once from the saved view it was opened for. */
export function useStartingState(): readonly [AnalyticsViewState, (action: AnalyticsAction) => void] {
  const opened = useContext(OpenedVersionContext);
  const held = useAnalyticsViewState(opened?.state ?? INITIAL_ANALYTICS);
  const consumed = opened?.consumed;
  useEffect(() => consumed?.(), [consumed]);
  return held;
}
