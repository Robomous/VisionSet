/**
 * The browser tab's title. The host's to set, so it lives here and not in `ui-core`.
 * The reads are the screens' own queries, so naming a page costs no second request.
 */

import { useBatch, useJob, useProject } from "@visionset/ui-core";
import { useEffect, type JSX } from "react";

export function PageTitle({ parts }: { readonly parts: readonly string[] }): null {
  const title = [...parts, "VisionSet"].join(" · ");
  useEffect(() => {
    const previous = document.title;
    document.title = title;
    return () => {
      document.title = previous;
    };
  }, [title]);
  return null;
}

/** `page`, then the project's name once it is read. */
export function ProjectPageTitle({ page, projectId }: { readonly page: readonly string[]; readonly projectId: string }): JSX.Element {
  const name = useProject(projectId).data?.name;
  return <PageTitle parts={name === undefined ? page : [...page, name]} />;
}

export function AnnotateTitle({ jobId }: { readonly jobId: string }): JSX.Element {
  const batchId = useJob(jobId).data?.batch_id;
  return batchId === undefined ? <PageTitle parts={["Annotate"]} /> : <BatchPageTitle batchId={batchId} />;
}

function BatchPageTitle({ batchId }: { readonly batchId: string }): JSX.Element {
  const batch = useBatch(batchId).data;
  return batch === undefined ? (
    <PageTitle parts={["Annotate"]} />
  ) : (
    <ProjectPageTitle page={["Annotate", batch.name]} projectId={batch.project_id} />
  );
}
