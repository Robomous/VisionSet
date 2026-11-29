/**
 * The last thing between a thrown error and a white page.
 *
 * ## There was nothing here at all
 *
 * No boundary, no `componentDidCatch`, no `errorElement`, and no
 * `unhandledrejection` handler existed anywhere in this product (audit §4). A
 * render that threw took the whole document with it and left the user looking at
 * white — no message, no reload, no indication that anything had happened. The
 * only global mutation subscriber handles a refused credential and nothing else.
 *
 * That is the ordinary cost of a missing boundary. The sharper cost was the four
 * `void someAsyncMutation()` call sites in the annotator: each rejects on a
 * refusal, and with nothing listening for an unhandled rejection the failure was
 * invisible in production and visible only as a console warning in a browser
 * nobody was watching.
 *
 * ## Why a class
 *
 * React has no hook for this. `componentDidCatch` and
 * `getDerivedStateFromError` are class-only and have stayed that way through 19;
 * a function component cannot catch a descendant's throw. So this is the one
 * class component in the product, and it is deliberately the smallest one that
 * could work.
 *
 * ## What it does not do
 *
 * It does not report anywhere. There is no telemetry endpoint in this product and
 * inventing one here would be a decision about privacy and infrastructure that
 * belongs in its own change — so the error goes to `onError`, which the app may
 * wire to whatever it likes, and the component's own job ends at telling the
 * person and offering the way out.
 *
 * It also does not catch everything, and the boundary rules are worth stating
 * rather than discovering: **event handlers, `setTimeout` callbacks and rejected
 * promises do not reach it.** React only routes errors thrown during rendering,
 * in lifecycle methods, and in constructors. That is exactly why
 * `installRejectionHandler` (`rejections.ts`) exists beside it and is not optional.
 */

import { Component, type ErrorInfo, type ReactNode } from "react";

import { refusalProse } from "../data/refusals.js";
import { ErrorAction, ErrorPage } from "./ErrorPage.js";

export interface ErrorBoundaryProps {
  readonly children: ReactNode;
  /**
   * Where a caught error goes besides the screen.
   *
   * Optional, and called with the original error rather than a message: a caller
   * wiring this to a reporter wants the stack, and one that only wanted a string
   * can take it from the error.
   */
  readonly onError?: (error: unknown, info?: ErrorInfo) => void;
}

interface ErrorBoundaryState {
  readonly caught: unknown;
  /** Whether this catch came right after a Try again — the cause did not go away. */
  readonly again: boolean;
}

export class ErrorBoundary extends Component<ErrorBoundaryProps, ErrorBoundaryState> {
  override state: ErrorBoundaryState = { caught: null, again: false };
  private retried = false;

  static getDerivedStateFromError(caught: unknown): Partial<ErrorBoundaryState> {
    return { caught };
  }

  override componentDidCatch(error: Error, info: ErrorInfo): void {
    // A catch on the render a Try again asked for: re-rendering did not fix it.
    this.setState({ again: this.retried });
    this.retried = false;
    this.props.onError?.(error, info);
  }

  override componentDidUpdate(): void {
    // The children rendered after a Try again: it worked, so the next catch is a new one.
    if (this.state.caught === null) this.retried = false;
  }

  private readonly reset = (): void => {
    this.retried = true;
    this.setState({ caught: null, again: false });
  };

  override render(): ReactNode {
    const { caught, again } = this.state;
    if (caught === null) return this.props.children;

    /*
      One way on at a time, because they fail differently. Re-rendering is free
      and fixes a transient throw — a response that arrived in a shape one
      formatter could not read, which is the shape of every one of the white
      screens a bad response used to cause — so it comes first. A reload is the
      one that fixes a module-level failure, and it is offered once trying again
      has already not worked, rather than as a second choice up front.
    */
    return (
      <div className="flex min-h-svh flex-col" data-testid="error-boundary">
        <ErrorPage
          kind="crash"
          title={again ? "This screen still is not working" : "Something in this screen stopped working"}
          description={again ? "Trying again did not help. Reloading starts the page fresh." : refusalProse(caught)}
          action={
            again ? (
              <ErrorAction data-testid="error-boundary-reload" onClick={() => window.location.reload()}>
                Reload the page
              </ErrorAction>
            ) : (
              <ErrorAction data-testid="error-boundary-retry" onClick={this.reset}>
                Try again
              </ErrorAction>
            )
          }
        />
      </div>
    );
  }
}
