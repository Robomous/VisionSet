/**
 * DO NOT EDIT — generated from the repo-root openapi.json.
 *
 * Regenerate with `pnpm generate:client` and commit the result. CI fails on drift.
 *
 * Binary responses (asset content, thumbnails, the release manifest, the export archive) type as
 * `unknown`: the spec declares them with an empty schema, and calling them `string` would be a
 * lie in a browser where the value is a Blob. Read those through `response.blob()`.
 */
export interface paths {
    "/analytics/compare": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Compare Analytics
         * @description Measure one metric over two sides of one project and compare them. Read-only.
         *
         *     A side is a dataset or release `scope`, or a `selection` token that narrows its own scope.
         *     Each side's result is the ordinary query's, unpaged; differences that make the buckets
         *     incomparable are listed in `incompatibilities` and withhold every delta. Sides of two
         *     projects are refused, and one stale token fails the whole call. Limits and refusals:
         *     `docs/content/analytics.md`.
         */
        post: operations["compare_analytics"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/analytics/selections/{token}/occurrences": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Selection Occurrences
         * @description The occurrences behind a selection token, by asset then occurrence id. Read-only.
         *
         *     A token minted before its scope's evidence changed is refused as stale. Refusals:
         *     `docs/content/analytics.md`.
         */
        get: operations["list_selection_occurrences"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/augmentation-operations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Augmentation Operations
         * @description Every augmentation a recipe step can name, once per registered version.
         *
         *     `op` and `version` are what an `augment` step takes, and `parameters` are
         *     what its `amount` and `params` accept. A registered version never changes,
         *     so a stored recipe keeps meaning what it meant. Whether an operation can
         *     run over one release's labels is `POST /releases/{release_id}/recipe-assessment`'s
         *     answer, judged by the same registry.
         */
        get: operations["list_augmentation_operations"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/background-jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Background Jobs
         * @description Every job this workspace has run, newest first.
         *
         *     Newest first because the caller is looking at what is happening now — the
         *     opposite order to the one the dispatcher claims in, which is oldest first.
         *
         *     No paging parameters. The collection is bounded by how much work a workspace
         *     has ever queued, which is the same order of magnitude as its ingest runs, and
         *     `limit`/`offset` join `total` without a breaking change on the day one has a
         *     caller — the rule `docs/content/api.md` states for every collection here.
         */
        get: operations["list_background_jobs"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/background-jobs/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Background Job
         * @description Where a queued unit of work is now.
         *
         *     The generic twin of `GET /ingest-jobs/{id}`, and the same contract:
         *     `processed` and `total` are written while the run is in flight, so this
         *     answers "where is it" rather than "where did it end". `total` is null when the
         *     work cannot know it in advance.
         *
         *     Terminal states are `succeeded`, `failed` and `cancelled`. A finished job
         *     keeps its counters where they stopped; `error` says why a failure failed, and
         *     `result` carries whatever the work produced — for an export, the archive
         *     `GET /background-jobs/{id}/artifact` will hand back.
         */
        get: operations["get_background_job"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/background-jobs/{job_id}/artifact": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Background Job Artifact
         * @description Download whatever the job left behind. Today that is an export archive.
         *
         *     A **second route rather than bytes on the poll**, because the two are read on
         *     different schedules: a client polls this job every couple of seconds and wants
         *     JSON each time, and asks for the archive exactly once.
         *
         *     The path comes from the job's own `result`, is **relative to the workspace
         *     root**, and is rejoined here — an absolute path is a server-side path, which
         *     is the rule that keeps `Source.path` and `Asset.uri` off the wire. It is also
         *     re-checked to be inside the root before anything is opened: the value has been
         *     through a JSON column, and a route that trusts a stored path to stay inside
         *     the directory it was written for is one bad row away from serving `/etc`.
         *
         *     A job this workspace does not hold is 404 `BACKGROUND_JOB_NOT_FOUND`. There
         *     is a 404 for the artifact too — the job never produced one, or the file is
         *     gone, since an export directory is not garbage-collected but a workspace is a
         *     directory somebody can tidy — and a 409 while the job has not succeeded,
         *     because "not yet" and "never" are different answers and only one of them is
         *     worth retrying. Those last two carry the status's own name rather than a
         *     domain code: nothing about them is a state of the job that a client could
         *     branch on.
         */
        get: operations["get_background_job_artifact"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/background-jobs/{job_id}/cancel": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Cancel Background Job
         * @description Ask a job to stop, and answer with where that left it.
         *
         *     **Two different things behind one verb, and the answer says which happened.**
         *     A `queued` job has not started, so it comes back `cancelled` outright. A
         *     `running` job is only *told*: `cancel_requested` becomes true, `state` stays
         *     `running`, and the work stops at the next point its handler considers safe —
         *     which for a job with no such point is not until it finishes. Nothing is ever
         *     killed mid-write.
         *
         *     Cancelling a job that has already settled is a no-op that returns it
         *     unchanged, not a refusal: the caller wanted it stopped and it is stopped.
         *
         *     200 rather than 202, because this answers with the state it produced rather
         *     than promising something later.
         */
        post: operations["cancel_background_job"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/batches/{batch_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Batch
         * @description The batch, with how far its assets have got.
         *
         *     `progress` counts every asset of every job in the batch, so a draft — which
         *     has no jobs yet — reports zeros across the board while `asset_count` is
         *     already whatever the ingest gathered. `schema_version` is null until approval
         *     pins one, and moves after that only through `repin`.
         */
        get: operations["get_batch"];
        put?: never;
        post?: never;
        /**
         * Delete Batch
         * @description Remove a batch, its task groups, its jobs and their progress.
         *
         *     **The work survives.** Annotations hang off assets rather than off batches,
         *     so deleting the unit of work never deletes the labels; the assets stay in
         *     their project and in every other batch that carries them, and no blob is
         *     touched. What goes is the batch's own record of *organisation* — how the work
         *     was cut into jobs, and how far each asset had got.
         *
         *     A `completed` batch cannot be deleted at all and answers 409
         *     `BATCH_IMMUTABLE`: it is the record of what was labeled, against which pinned
         *     schema version, and what was deliberately skipped, which is what promotion
         *     and every later correction are read against. **No flag lifts that**, which is
         *     also why it is checked before `confirm` — a refusal naming a remedy that does
         *     not work is worse than a blunt one.
         *
         *     Without `confirm=true` this answers 409 `CONFIRMATION_REQUIRED` and destroys
         *     nothing.
         */
        delete: operations["delete_batch"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/batches/{batch_id}/approve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Approve Batch
         * @description Freeze the batch: pin the project's active schema version and cut it into jobs.
         *
         *     Everything after this is judged against the version pinned here, so a new
         *     schema version created while annotators are working does not change the rules
         *     under them. Membership stops being editable at the same moment — an asset
         *     that should not be labeled is marked `skipped` from here on, which keeps the
         *     decision on the record instead of erasing it.
         *
         *     The partition defaults to one job for the whole batch. `by_size` cuts jobs of
         *     a fixed length with the last taking the remainder; `by_segments` says exactly
         *     which assets go together, and is refused unless it reproduces the batch with
         *     nothing missing, repeated or foreign.
         *
         *     A batch that is not a draft is 409 `INVALID_TRANSITION`; an empty one is 409
         *     `EMPTY_BATCH`, because it would have no jobs and could never complete; a
         *     project with no schema is 404 `SCHEMA_NOT_FOUND`, since there is nothing to
         *     pin, an unknown batch is 404 `BATCH_NOT_FOUND`, and a project that has vanished
         *     since is 404 `PROJECT_NOT_FOUND`.
         */
        post: operations["approve_batch"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/batches/{batch_id}/assets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Batch Assets
         * @description The batch's assets, with where each has got to and its labels in two numbers.
         *
         *     Membership order by default, so reading twice gives the same sequence and an
         *     ingest into an existing batch appends rather than reshuffles; `sort=confidence`
         *     puts the frame whose weakest model label scores lowest first, unscored frames
         *     last, ties in membership order. `progress` narrows to the states named, and
         *     `total` is the size of what matched — the whole batch when nothing narrows it.
         *     An offset past the end is an empty list and a 200, never a 404. The 404 belongs
         *     to the batch itself, which is resolved first: an unknown one is `BATCH_NOT_FOUND`.
         *
         *     `job` narrows to the assets one job carries, composing with `progress`; a job
         *     this batch does not have is 404 `JOB_NOT_FOUND`. `job_id` and `progress` on
         *     each item are null while the batch is a draft, which has no jobs — so there,
         *     a `progress` filter or a `job` filter matches nothing rather than refusing.
         *     Bytes are not here: an asset is named by its hashes, and
         *     `GET /projects/{project_id}/assets/{asset_id}/content` is what serves them.
         */
        get: operations["list_batch_assets"];
        put?: never;
        /**
         * Add Batch Assets
         * @description Put assets into a draft batch.
         *
         *     **Only while the batch is a draft**, which is what `edit_membership` in its
         *     `allowed_actions` declares. Approval partitions the batch into jobs against a
         *     pinned schema version, so an asset added afterwards would belong to no job —
         *     hence 409 `BATCH_NOT_EDITABLE` from that point on, and there is no flag that
         *     lifts it.
         *
         *     Idempotent, and it says so in the answer rather than leaving it to be
         *     inferred: `changed` lists the ids this call actually wrote, so adding three
         *     assets of which two were already members reports one. An asset the batch
         *     already holds is not an error.
         *
         *     An id that is not an asset of this batch's project is 404 `ASSET_NOT_FOUND`
         *     and **nothing is written** — the whole call is refused, for the reason
         *     annotation writes are all-or-nothing. An unknown batch is 404
         *     `BATCH_NOT_FOUND`, resolved before any id is read.
         */
        post: operations["add_batch_assets"];
        /**
         * Remove Batch Assets
         * @description Take assets out of a draft batch. One transaction, however many ids you pass.
         *
         *     **This removes membership, not assets.** The asset stays in its project, in
         *     the blob store, and in every other batch that carries it; only this batch
         *     stops listing it.
         *
         *     Draft only, like adding, and for the sharper half of the same reason: after
         *     approval a job already describes work over that asset, and removing the
         *     member would leave the job describing work that no longer exists. From then
         *     on the way to exclude an asset is to mark it `skipped` — a decision the
         *     record keeps rather than erases — and this answers 409 `BATCH_NOT_EDITABLE`.
         *
         *     An id the batch does not hold is ignored rather than refused, and `changed`
         *     reports what actually went, so "removed 3" can be told from "3 were already
         *     gone".
         */
        delete: operations["remove_batch_assets"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/batches/{batch_id}/complete": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Complete Batch
         * @description Close the batch, if every one of its jobs is finished.
         *
         *     Derived rather than declared: this reads the jobs and answers 409
         *     `BATCH_NOT_COMPLETE` while any of them is outstanding. A completed batch is
         *     what lets its annotated assets be promoted into the project's dataset.
         *
         *     A batch that is not `in_annotation` has no closing move to make and is 409
         *     `INVALID_TRANSITION` — the same one-way table that leaves `completed` with no
         *     exit at all, which is why correcting settled work is a new batch.
         */
        post: operations["complete_batch"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/batches/{batch_id}/corrections": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Create Correction Batch
         * @description Cut a new draft batch that corrects this completed one.
         *
         *     **The forward-only answer to "this needs fixing".** A `completed` batch is
         *     immutable as a workflow unit — it has no exit in the lifecycle and none is
         *     coming — so changing settled work means a new batch over the same assets,
         *     carrying lineage back to this one in `parent_batch_id`.
         *
         *     Addressed as a sub-resource of the parent because the parent is what decides:
         *     `create_correction` is declared on `BatchOut` exactly while the batch is
         *     `completed`, and 409 `INVALID_TRANSITION` is what a client gets for asking
         *     otherwise.
         *
         *     `asset_ids` defaults to **the parent's whole membership**, since "correct
         *     this batch" is the ordinary ask. A subset is the other one — the three frames
         *     somebody found wrong — and every id given must be one the parent carried: a
         *     correction of a batch is a correction *of what was in it*.
         *
         *     The child pins the project's **active** schema at its own approval, not the
         *     parent's pin. That is the point of correcting under a contract that has moved
         *     on, and it is the ordinary approval mechanism rather than anything new.
         */
        post: operations["create_correction_batch"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/batches/{batch_id}/finish": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Finish Batch
         * @description Complete every unfinished job of the batch, then the batch, in one transaction.
         *
         *     Accepted exactly when the batch declares `complete` in `allowed_actions`: it is
         *     `in_annotation` and every asset across its jobs is settled. Pending jobs are
         *     started and completed, open ones completed, finished ones left alone. Either
         *     every change lands or none does — an asset reopened while this runs is 409
         *     `BATCH_NOT_COMPLETE` and every job stays as it was.
         *
         *     A batch with an unsettled asset is 409 `BATCH_NOT_COMPLETE`; one that is not
         *     `in_annotation` is 409 `INVALID_TRANSITION`. 409 `STALE_WRITE` means a job
         *     moved under the write lock this call holds; nothing was written, so read the
         *     batch again and decide again. `POST /complete` is the narrower
         *     move that needs every job completed first. `jobs_completed` counts the jobs
         *     this call closed.
         */
        post: operations["finish_batch"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/batches/{batch_id}/jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Batch Jobs
         * @description The jobs the batch was cut into, in segment order.
         *
         *     Empty until the batch is approved — a draft has no jobs — and a 200 either
         *     way.
         */
        get: operations["list_batch_jobs"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/batches/{batch_id}/pre-label": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Pre Label Plan
         * @description The classes a run would ask this connection's model for, and the shapes it would write.
         *
         *     A run's prompt is the batch's schema narrowed to the classes the model can
         *     answer — a class is asked for when it admits a shape the run writes and
         *     demands no attribute a prediction cannot supply. Read this before launching
         *     to see which classes are in the prompt, which are not and why, and which
         *     shapes a run writes: `produces` is the model's declared shapes, narrowed to
         *     `geometries` when given. `connection_id` is required because the plan is a
         *     property of the schema **and** the model.
         *
         *     A read: it writes, queues, pins and loads nothing. A `draft`, `approved` or
         *     `in_annotation` batch is planned; a launch needs `in_annotation`. A draft
         *     has no pin, so its plan uses the project's active schema version and says
         *     `schema_pinned` false: provisional, not a promise about what approval pins.
         *     The connection must be set up (weights downloaded), but no model is loaded.
         *
         *     Refusals, batch before connection: an unknown batch is 404
         *     `BATCH_NOT_FOUND`; a `completed` batch is 409 `BATCH_NOT_IN_ANNOTATION`; a
         *     draft whose project has no schema is 404 `SCHEMA_NOT_FOUND`; an unknown
         *     connection is 404 `INFERENCE_CONNECTION_NOT_FOUND`; one not set up is 409
         *     `INFERENCE_CONNECTION_NOT_SET_UP`; one answering places rather than words is
         *     422 `UNSUPPORTED_PROMPT`; an unoffered `task` is 422 `UNSUPPORTED_TASK`; a
         *     `geometries` naming a shape the model does not produce is 422
         *     `GEOMETRY_NOT_PRODUCED`; a schema with no class the selected shapes can be
         *     written as is 409 `SCHEMA_HAS_NO_DETECTABLE_CLASS`. A machine without the
         *     optional local runtime answers 500 `LOCAL_INFERENCE_UNAVAILABLE`; one whose
         *     runtime cannot run a model answers 500 `UNSUPPORTED_PLATFORM`,
         *     `UNSUPPORTED_RUNTIME_VERSION`, `BROKEN_RUNTIME_DEPENDENCY` or
         *     `INFERENCE_SECURITY_RESTRICTED`, and a missing device 500
         *     `INFERENCE_DEVICE_UNAVAILABLE`, each with the platform and runtime in
         *     `detail`. A connection kind nothing here runs is 500
         *     `INFERENCE_CONNECTION_NOT_RUNNABLE`; an approved or open batch pinning no
         *     schema is 500 `WORKSPACE_CORRUPT`.
         */
        get: operations["pre_label_plan"];
        put?: never;
        /**
         * Pre Label Batch
         * @description Ask a model to label every untouched asset in this batch, and answer at once.
         *
         *     **One row per open job, and the job is the unit.** This launch fans out over
         *     the batch's jobs that are still open and queues for each the same
         *     `annotation.pre_label` row `POST /jobs/{job_id}/pre-label` queues, or joins
         *     the one already queued or running for that job (`joined`). A finished job is
         *     passed over, so a batch whose every job is complete answers an empty page.
         *     Each row is polled, cancelled and remembered per job:
         *     `GET /background-jobs/{id}` for progress counted in that job's assets,
         *     `JobOut.pre_label_run` afterwards. Nothing here reports one total across
         *     jobs, because nothing here is one run.
         *
         *     The `pre_label` action. Labels land at `pre_labeled`, never at `annotated`:
         *     nobody judged them, so they arrive editable and correctable rather than
         *     claiming to be somebody's work — and, being unjudged, they never reach the
         *     Dataset until a person has taken them over.
         *
         *     **Only assets nothing has touched — which is stronger than reading
         *     `unannotated`.** An asset already `pre_labeled`, annotated, skipped,
         *     awaiting review or accepted is passed over, and so is an `unannotated` one
         *     that still carries annotations from an earlier round that was skipped and
         *     then restored: that sequence deletes no labels, so progress alone does not
         *     prove an asset untouched. A run never writes over what a person did in this
         *     job, and never writes twice over what a model did — a plain second run
         *     extends an earlier one onto whatever is still untouched.
         *     `replace_model_labels` widens it to every frame still `pre_labeled` and
         *     supersedes those labels with this run's answer, one frame per transaction;
         *     a frame anyone edited, confirmed or skipped in this job is never touched,
         *     nor is one in the dataset or confirmed in another batch, open or completed
         *     (`assets_protected` counts them), and a frame the model now finds nothing on
         *     returns to `unannotated`. An
         *     equivalent request arriving while a run is in flight joins that run; one
         *     asked differently is 409 `PRE_LABEL_RUN_CONFLICT`.
         *
         *     **The batch's pinned schema is the prompt, narrowed to what this run
         *     writes.** The model is asked for each class the schema declares that admits
         *     one of the shapes the run writes and demands no attribute a prediction
         *     cannot supply; an answer naming one of those classes, matched
         *     case-insensitively, is written under the schema's own spelling, and an
         *     answer naming none of them is discarded. A schema with no such class has
         *     nowhere for a prediction to land and is refused — so the same schema is
         *     askable of a model that answers polygons and refused for one that answers
         *     boxes. `GET` this path with the same `connection_id` (and the same
         *     `geometries`) to read the narrowing before launching.
         *
         *     **What the run writes is every shape the model produces, unless
         *     `geometries` says which.** A model declaring both a box and a polygon
         *     writes both for every region it answers with — the kernel writes one
         *     annotation per emitted region and pairs nothing — and `geometries` filters
         *     that to the shapes named: a region in any other shape is discarded and
         *     counted in `regions_discarded`. The selection is per run, not per class,
         *     and it is kept on the queued row, so a run claimed later executes what was
         *     asked.
         *
         *     **202, not 200.** A job is hundreds of forward passes, so this follows the
         *     launch-and-poll contract the export and weight-download routes use: poll `GET
         *     /background-jobs/{id}` for each row until `state` is `succeeded`, then
         *     re-read the batch's assets. Progress on a row is counted in assets. There is
         *     no `Location` header, because there is no single row for it to name.
         *
         *     **Everything a caller can be told now is told now**, and no refusal checked up
         *     front creates a row — so a caller holding a row's id holds one that will run.
         *     These refusals
         *     are about the request, and the caller can act on each. They are checked in
         *     this order, and it is the order `pre_label` itself checks in, so a request
         *     wrong about the connection and the batch both always names the connection:
         *     a connection not set up yet is 409 `INFERENCE_CONNECTION_NOT_SET_UP` — its
         *     weights not here, or its endpoint not yet asked what it answers; a
         *     connection whose model answers places rather than words is 422
         *     `UNSUPPORTED_PROMPT`; a `task` it has no offer for is 422 `UNSUPPORTED_TASK`, as is a
         *     `label_policy` of `single_label` for a run that does not only classify;
         *     a `geometries` naming a shape the model does not
         *     produce is 422 `GEOMETRY_NOT_PRODUCED`; a batch that is not `in_annotation` is 409
         *     `BATCH_NOT_IN_ANNOTATION`; a pinned schema with
         *     no class the selected shapes can be written as is 409 `SCHEMA_HAS_NO_DETECTABLE_CLASS`;
         *     an open job with a live run asked differently is 409 `PRE_LABEL_RUN_CONFLICT`.
         *
         *     A `class_minimum_confidence` value outside [0, 1] is 422 `INVALID_CONFIDENCE_FLOOR` before
         *     any of those is checked. A class named in it is checked per job once the batch is known to be
         *     `in_annotation` and its schema has a detectable class: one the pinned schema lacks is 422
         *     `LABEL_CLASS_NOT_IN_SCHEMA`, and a declared class the run does not write is 422
         *     `INVALID_CONFIDENCE_FLOOR`.
         *
         *     These failures are about this installation rather than about the request, and answer 500
         *     carrying the message that says which: a machine without the optional local runtime is
         *     `LOCAL_INFERENCE_UNAVAILABLE` and carries the exact command that installs it, and a
         *     workspace whose records no longer hold together — a batch pinned to a schema version that is
         *     not stored — is `WORKSPACE_CORRUPT`. A machine whose local runtime cannot run a model
         *     answers 500 with the code naming why — `UNSUPPORTED_PLATFORM`,
         *     `UNSUPPORTED_RUNTIME_VERSION`, `BROKEN_RUNTIME_DEPENDENCY` or
         *     `INFERENCE_SECURITY_RESTRICTED`
         *     (an advisory, or no safetensors) — and a connection naming a device
         *     this machine lacks answers 500 `INFERENCE_DEVICE_UNAVAILABLE` rather than running on the
         *     CPU. Each carries the platform and runtime in `detail`. None is worth resending unchanged:
         *     there is no state here a caller can change, so the remedy is the one the message names.
         *
         *     **Asking twice joins the runs already in flight rather than starting second
         *     ones.** An equivalent request arriving while a job here has a pre-labeling run
         *     queued or running is answered with that run's row and `joined` true, so a
         *     double-click and a second tab watch one run per job instead of paying for the
         *     same inference twice. A request asked differently from any live run here is
         *     409 `PRE_LABEL_RUN_CONFLICT`, refused whole before any row is written.
         *
         *     **The one refusal that can come after rows were written** is a run asked
         *     differently that another caller starts on a later job while this launch is
         *     queueing, or a job whose live run kept changing: 409 `PRE_LABEL_RUN_CONFLICT`
         *     or 503 `WORKSPACE_BUSY`. The rows already queued or joined stay live and are
         *     listed in `detail.launched` — `batch_id`, `annotation_job_id`, the row's
         *     `job_id` and `joined` — so none is left unreported.
         */
        post: operations["pre_label_batch"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/batches/{batch_id}/promote": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Promote Batch
         * @description Move the batch's labeled assets into its project's dataset.
         *
         *     The one gate into the trunk. Which assets go in is derived, not chosen: those
         *     an annotator left `annotated` or a reviewer left `accepted`. A `skipped`
         *     asset stays out by design, and the decision stays on the record rather than
         *     being erased from the batch.
         *
         *     Idempotent, and a union rather than a replacement. Promoting the same batch
         *     twice returns an empty list the second time and writes no change-log entry,
         *     because nothing happened — and re-promoting after a curator removed an asset
         *     puts it back, since the trunk keeps no memory of removals.
         *
         *     A batch that has not reached `completed` is 409 `BATCH_NOT_COMPLETE`.
         */
        post: operations["promote_batch"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/batches/{batch_id}/repin": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Repin Batch
         * @description Move the batch's schema pin onto the project's current active version.
         *
         *     Explicit, never automatic — the pin does not follow the schema, because a
         *     contract that moved under work in flight is what versioning exists to
         *     prevent. This is how a class added *after* approval becomes usable in a batch
         *     somebody is already annotating, without abandoning it.
         *
         *     Adding a class is additive and goes through with no flag. A change that
         *     narrows what the pin allowed — a class removed, a geometry changed, an
         *     attribute made required — is 409 `DESTRUCTIVE_SCHEMA_CHANGE`; retry the
         *     identical request with `?allow_destructive=true`. If this batch already holds
         *     annotations under a class the change would break, it is 409
         *     `SCHEMA_CHANGE_WOULD_ORPHAN` and **no flag overrides it** — branch on the
         *     code, never on the status. The orphan check is scoped to this batch: a label
         *     written in some *other* batch does not block this one.
         *
         *     Legal only while the batch is `approved` or `in_annotation`; a draft has no
         *     pin yet and a completed batch's pin is history, both 409
         *     `INVALID_TRANSITION`. Re-pinning onto the version already pinned changes
         *     nothing. Annotations already written keep the version they were stamped with.
         */
        post: operations["repin_batch"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/batches/{batch_id}/start": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Start Batch
         * @description Open the batch for annotation. Nothing may be written into it before this.
         */
        post: operations["start_batch"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Dataset
         * @description The dataset with that id.
         */
        get: operations["get_dataset"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/analytics/metrics": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Analytics Metrics
         * @description Every analytics metric, with its unit, groupings and whether this build computes it.
         */
        get: operations["list_analytics_metrics"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/analytics/query": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Query Dataset Analytics
         * @description Measure one metric over the dataset's trunk as it stands. Read-only: nothing is written.
         *
         *     An unserved metric is `status=unavailable` with a reason, never an error. Limits and
         *     refusals: `docs/content/analytics.md`.
         */
        post: operations["query_dataset_analytics"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/assets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Dataset Assets
         * @description Everything in the trunk, in the order it was promoted, each with its labels summarised.
         *
         *     Paged, and the second route in the API that is — the trunk accumulates every
         *     batch a project ever completed, so it is the other collection that can hold
         *     fifty thousand items. `total` is the size of the whole trunk and not of the
         *     page; an offset past the end is an empty list and a 200, never a 404. The
         *     404 is the dataset itself: an unknown one is `DATASET_NOT_FOUND`.
         *
         *     Order is the stored insertion order, so reading twice gives the same sequence
         *     and promoting a new batch appends rather than reshuffles.
         *
         *     Read-only filters narrow the same page and compose: `q` keeps members whose
         *     file name contains it (case-insensitive), `label_class` (repeatable) keeps
         *     members carrying a label of any class named, and `release_id` keeps members
         *     that release names — one of this dataset's, else `RELEASE_NOT_FOUND`. `total`
         *     is then the size of the narrowed set.
         *
         *     Each member carries `annotation_count` and `label_classes` so a gallery can
         *     caption a tile without a request per frame; the labels themselves are one
         *     level down, at `GET /datasets/{dataset_id}/assets/{asset_id}/annotations`.
         *     Each also names where it came from: the batch and moment of the promotion that
         *     brought it in, and the tags of the releases that hold it.
         */
        get: operations["list_dataset_assets"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/assets/{asset_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Remove Dataset Asset
         * @description Take one asset out of the trunk.
         *
         *     Curation, not deletion: the asset, its annotations and its bytes all stay
         *     exactly where they were, and only the membership row goes. That is why there
         *     is no `confirm` gate here — there is nothing to destroy.
         *
         *     204 whether or not the asset was a member. An id that was never in the trunk
         *     leaves it in the state the caller asked for, and reporting that as a 404
         *     would make a retry of a successful request look like a failure. The change
         *     log records only the calls that actually changed something. The dataset is
         *     the one thing that has to exist: an unknown one is 404 `DATASET_NOT_FOUND`.
         *
         *     Not permanent, either: re-promoting the batch the asset came from puts it
         *     back, because the trunk keeps no memory of removals.
         */
        delete: operations["remove_dataset_asset"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/assets/{asset_id}/annotations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Dataset Asset Annotations
         * @description Every annotation on one member of the trunk, in the order they were added.
         *
         *     The trunk's view of an asset, so it needs no job id — a label hangs off its
         *     asset, and promotion brought everything drawn on it. Empty for a member
         *     nobody labeled, which is legitimate training data and not an error. An
         *     unknown dataset is 404 `DATASET_NOT_FOUND`; an asset the trunk does not hold
         *     — skipped, or removed by a curator — is 404 `ASSET_NOT_IN_DATASET`, which is
         *     not a claim that the asset is gone.
         */
        get: operations["list_dataset_asset_annotations"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/changes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Dataset Changes
         * @description The trunk's append-only mutation log, oldest entry first.
         *
         *     Every line is a change somebody can point at: a promote that added nothing
         *     writes no entry, and neither does removing an asset that was not there.
         *     Entries are never updated or deleted.
         *
         *     `subject_ids` is shaped by the operation — for `promote` it is the batch
         *     followed by the assets it contributed, and for `remove_asset` it is the one
         *     asset. `operation` is an open string rather than an enum, so an entry written
         *     by a later VisionSet naming an operation this build has not heard of is still
         *     readable.
         */
        get: operations["list_dataset_changes"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/embeddings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Dataset Embedding Evidence
         * @description Embedding coverage of the dataset's trunk, and which stored vectors are stale, and why.
         *
         *     Judged against the curated model and the region rule given here. Read-only: reads no
         *     vector and no weights, and changes nothing. An unknown dataset is `DATASET_NOT_FOUND`.
         *     See `docs/content/quality.md#embedding-evidence`.
         */
        get: operations["dataset_embedding_evidence"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/image-signals": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Dataset Image Signals
         * @description Blur, exposure and resolution signals for every image in the dataset's trunk.
         *
         *     Read-only; every signal is `info`, never a defect, and nothing is rejected. An omitted
         *     threshold takes its default; one out of range is 422 `INVALID_IMAGE_SIGNAL_THRESHOLDS`.
         *     See `docs/content/quality.md#image-signals`.
         */
        get: operations["dataset_image_signals"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/outliers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Dataset Outliers
         * @description Stored vectors of the dataset's trunk unlike their neighbours, under the curated model.
         *
         *     Read-only: reads current vectors, runs no model and changes nothing. Every flag is `info`, a
         *     signal and never a defect. Fewer than `k + 1` vectors, or more than one call judges, are
         *     reported in `status` and flag nothing. An omitted parameter takes its default; one out of
         *     range is 422 `INVALID_OUTLIER_PARAMETERS`; an unknown dataset is `DATASET_NOT_FOUND`. The
         *     region rule applies to `kind=region`. See `docs/content/quality.md#embedding-outliers`.
         */
        get: operations["dataset_outliers"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/quality": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Dataset Quality
         * @description The quality report for what a publish of this dataset would freeze, as it stands now.
         *
         *     Read-only and best-effort under concurrent writes. Codes, severities, guards and what it cannot
         *     detect are in the quality report guide (`docs/content/quality.md`).
         */
        get: operations["dataset_quality"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/releases": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Releases
         * @description Every release of that dataset, oldest first.
         */
        get: operations["list_releases"];
        put?: never;
        /**
         * Publish Release
         * @description Freeze the trunk as it stands into an immutable, named snapshot.
         *
         *     What is frozen is the content: every member asset, every annotation on it as
         *     it was, and the schema version those labels were judged against. Deleting an
         *     annotation afterwards cannot reach backwards into a published release.
         *
         *     Publishing twice from an unchanged dataset produces byte-identical manifests,
         *     so the same `manifest_hash`: nothing time-, machine- or identity-specific goes
         *     inside the document. The tag, the timestamp and the build live on the row.
         *
         *     `split` is stored as a recipe, not materialized; `GET
         *     /releases/{release_id}/assignment` cuts the folds on demand, deterministically
         *     and from the frozen asset set. Fractions must sum to 1.0.
         *
         *     Tags are unique per dataset and **case-sensitive**, like a git tag: reusing
         *     one is 409 `RELEASE_TAG_TAKEN`, and a blank tag is 422 `INVALID_NAME`. A
         *     dataset with no assets is 409 `EMPTY_RELEASE`; zero *annotations* is fine. A
         *     sequence split that cannot fill its folds is 409 `SEQUENCE_SPLIT_REFUSED`. A
         *     project with no schema is 404 `SCHEMA_NOT_FOUND`, and an unknown dataset 404
         *     `DATASET_NOT_FOUND`.
         *
         *     An annotation carrying a coordinate canonical JSON cannot express, a NaN or
         *     an infinity, is 409 `UNSERIALIZABLE_MANIFEST`, and the message names it.
         *     Nothing is published, since `null` would lose the value silently and `NaN`
         *     no other tool reads; correct the annotation and publish again.
         *
         *     An open batch (any batch of the project not `completed`) with saved work on an asset the
         *     dataset holds (an edit, confirmation, skip, deletion, track change or model
         *     proposal) is 409 `RELEASE_HAS_UNREVIEWED_WORK`, with the batches (at most 20,
         *     each with at most 20 asset ids) and the exact `batch_total` and `asset_total`
         *     in `detail`. Finish and promote the batch, or send `allow_unreviewed: true` to
         *     snapshot that work as it stands. Draft, approved, untouched and completed
         *     batches never block, and finishing a batch lifts the guard even when a model
         *     proposal was skipped first; those labels stay in the trunk as they stand.
         *
         *     Whatever `allow_unreviewed` says, such a batch is 409
         *     `RELEASE_HAS_DELETED_LABELS`, with the same `detail`, when a member carried a
         *     label when its job began and carries none now: the release would ship it as
         *     a negative nobody reviewed. Finish the batch to confirm the deletion, label
         *     the asset again, or remove it from the dataset. An asset that began with no
         *     labels is never refused this way.
         *
         *     The active schema must also describe every annotation the release would
         *     freeze, or publishing is 409 `RELEASE_CONTENT_WOULD_VIOLATE_SCHEMA`, with
         *     per-class blockers in `detail`. Reconcile those annotations or restore a
         *     compatible active schema.
         *
         *     Every asset carrying a 3D label must have a calibration, its own or else its
         *     source's, which the release embeds. Without one publishing is 409
         *     `CALIBRATION_MISSING`, and with one measured at another size than the asset
         *     422 `CALIBRATION_RESOLUTION_MISMATCH`. A release with no 3D label embeds no
         *     calibration and is manifest version 3.
         *
         *     A track observing an annotation the release copies is listed with those
         *     observations only, in source position order, and makes the release a
         *     manifest version 7. A release no track observes omits `tracks`.
         *
         *     A release holding an asset of an image-sequence source lists that source
         *     with every occurrence whose asset it holds, as `sources`, and is a manifest
         *     version 9; so is one whose observed timing is unknown (`null`, not `0`).
         *     A point-cloud sequence is listed the same way with `kind`
         *     `point_cloud_sequence`, and makes the release a manifest version 11, as a
         *     track on a scan does. A release holding no sequenced asset omits `sources`.
         *
         *     A depth map is frozen with its `origin`, as manifest version 17.
         *     `exclude_estimated_depth: true` leaves estimated maps out, keeping the
         *     assets; `excluded_estimated_depth_count` says how many.
         */
        post: operations["publish_release"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/representativeness": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Dataset Representativeness
         * @description How unique and how representative the dataset's stored vectors are, under the curated model.
         *
         *     Read-only: reads current vectors, runs no model and changes nothing. Every score is `info`: a
         *     rare vector is not a defective one. A group with too few vectors, or more than one call
         *     scores, is reported in `status` and scored not at all. An omitted parameter takes its
         *     default; one out of range, or `group_by=label_class` with `kind=asset`, is 422
         *     `INVALID_REPRESENTATIVENESS_PARAMETERS`; an unknown dataset is `DATASET_NOT_FOUND`. See
         *     `docs/content/quality.md#embedding-uniqueness-and-representativeness`.
         */
        get: operations["dataset_representativeness"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/review-queue": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Dataset Review Queue
         * @description Rank supplied review candidates by uncertainty, diversity and coverage. Changes nothing.
         *
         *     A POST because the body carries the candidates; no model runs and nothing is labeled.
         *     Reviewed keys are left out unless reopened. An unknown dataset is 404 `DATASET_NOT_FOUND`,
         *     and a candidate naming no member or frame occurrence of one 404 `ASSET_NOT_IN_DATASET`;
         *     a parameter out of range is 422 `INVALID_REVIEW_QUEUE_PARAMETERS`.
         *     See `docs/content/quality.md#review-queues`.
         */
        post: operations["dataset_review_queue"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/stats": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Dataset Stats
         * @description What the trunk currently holds, counted overall and per label class.
         *
         *     Counted on every call rather than cached, so it always describes the trunk as
         *     it stands. `classes` lists only classes that appear at least once — which
         *     classes *exist* is a property of the schema, and `GET
         *     /projects/{project_id}/schema` is where to read that.
         *
         *     Per class you get both numbers because they answer different questions: a
         *     thousand `sign` boxes over a thousand images and the same thousand over ten
         *     are the same `annotations` and a very different dataset.
         *
         *     `asset_count` minus `annotated_asset_count` is how many members carry no
         *     labels at all, which is legitimate — unlabeled images are training data, and
         *     only a release of *zero* assets is refused.
         */
        get: operations["dataset_stats"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/subset": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Dataset Subset
         * @description Preview `budget` diverse stored vectors; changes nothing. Class limits need `kind=region`.
         *
         *     Unsatisfiable limits are 422 `INVALID_SUBSET_PARAMETERS`; an unknown dataset is
         *     `DATASET_NOT_FOUND`. See `docs/content/quality.md#embedding-subsets`.
         */
        get: operations["dataset_subset"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/datasets/{dataset_id}/suspect-annotations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Dataset Suspect Annotations
         * @description Rank the trunk's reviewed labels by evidence that they may be wrong. Changes nothing.
         *
         *     A POST because the body carries the predictions to weigh; no model runs. Each finding
         *     is a suspicion, never a confirmed error. An unknown dataset is 404 `DATASET_NOT_FOUND`,
         *     and a prediction naming no member or frame occurrence of one 404 `ASSET_NOT_IN_DATASET`;
         *     a threshold out of range is 422 `INVALID_SUSPICION_THRESHOLDS`.
         *     See `docs/content/quality.md#suspect-annotations`.
         */
        post: operations["dataset_suspect_annotations"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/export-targets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Export Targets
         * @description Every model this server can export a release for, by name.
         *
         *     The catalog is derived from the installed formats: each declares the targets
         *     it writes for, and every installed format declares at least one, so nothing
         *     exportable is missing from this list. `name` is what
         *     `POST /releases/{release_id}/export?target=` takes, and `format` is the
         *     installed format that export resolves to.
         *
         *     `geometries` is what an export addressed to the target carries — never wider
         *     than its format writes, and narrower where the trainer has no task for a
         *     shape. `tasks` is the trainer's own vocabulary and may name tasks nothing
         *     here can feed. `hints` is what the trainer expects of its images, for a
         *     client that offers to prepare them.
         */
        get: operations["list_export_targets"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/formats": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Formats
         * @description Every export format installed on this server, by name.
         *
         *     `name` is what `POST /releases/{release_id}/export?format=` takes. `targets`
         *     names the models this format writes for; `GET /export-targets` carries each
         *     one in full.
         *
         *     `lossy` says the format cannot carry everything the kernel can represent —
         *     some geometry, attribute kind, or per-annotation provenance is dropped. It is
         *     a property of the format rather than of any one release, so it is answered
         *     here and not per export, and exporting in one requires `allow_lossy=true`.
         *
         *     Lists whatever is installed: the formats VisionSet ships and any a
         *     third-party distribution registers.
         */
        get: operations["list_formats"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/formats/matrix": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Format Matrix
         * @description Every installed format, once per direction, with what is known to back it.
         *
         *     A row per installed exporter and per installed importer. `geometries` and
         *     `degraded_geometries` are what the plugin carries intact and reduced;
         *     `unsupported_geometries` is every other geometry an annotation can hold. An
         *     exporter's capability is its own declaration; an importer declares none, so
         *     its geometries are the verification descriptor's record and `lossy` is null.
         *
         *     `status` is not a compatibility promise. `validated` means a test that CI
         *     runs backs the row, and `evidence` names each one and its kind — a fixture,
         *     a schema check, a round trip through VisionSet's own importer, or an
         *     independent reader. A plugin the descriptor does not cover, such as one a
         *     third-party distribution installs, is `no_recorded_evidence`.
         */
        get: operations["format_matrix"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/geometries": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Geometries
         * @description Every geometry an annotation can carry on this server, by name.
         *
         *     `name` is a value `LabelClassBody.geometries` accepts. A schema whose class
         *     names a geometry outside this list is refused when it is saved, so this is
         *     the set a schema editor offers.
         */
        get: operations["list_geometries"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/health": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Health
         * @description Liveness probe. Public — no token required.
         */
        get: operations["health"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/home": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Home
         * @description Everything the workspace's front page shows, in one response.
         *
         *     `totals` counts the whole workspace. `projects` is a short shortcut into the
         *     project list, not a copy of it, and `activity` is capped — both have a screen
         *     that owns them in full.
         *
         *     `resume` is the batch to carry on with, **derived on every call and never
         *     stored**. Read its `kind` first: `annotate` means `next_asset_id` is a frame
         *     nobody has labeled, `review` means it is one awaiting a reviewer, and `open`
         *     means the batch is settled throughout and `next_asset_id` is null — open its
         *     gallery rather than the editor. The three are in priority order, decided
         *     here, and a client renders what it is told rather than working it out again.
         *     `resume` itself is null when no batch is open for annotation.
         *
         *     Batches are ranked by when somebody last worked them. Ones nobody has worked
         *     since that became recordable rank last, ordered among themselves by how far
         *     through they are — which is every batch in a workspace created before the
         *     stamp existed, since it was added without a backfill.
         *
         *     `attention` carries batches with frames awaiting review, and background jobs
         *     that failed or are still running. A job row has no `project_id`: a job names
         *     an ingest run or a release, never a project.
         *
         *     An empty workspace answers zeros, nulls and empty lists. That is the
         *     first-run state, and `totals.projects` is how a client recognises it.
         */
        get: operations["get_home"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/inference/connections": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Inference Connections
         * @description Every configured connection in this workspace, in the order they were made.
         *
         *     Each row carries its most recent weight download **and its most recent
         *     integrity check**, so a client sees a run it did not start — after a reload,
         *     in a second tab, on another machine, or from a terminal. This is therefore the
         *     read a screen polls while either is live, and the reason it can stop polling
         *     the moment neither is.
         *
         *     A set-up connection that has never been asked what kind of model it holds is
         *     asked here, once, from files already on this disk — see
         *     ``visionset.inference.weights.with_families``. It is the backfill for rows
         *     written before a connection recorded that, and it is on the read path because
         *     the kernel cannot reach a model cache and a migration runs in the kernel.
         */
        get: operations["list_inference_connections"];
        put?: never;
        /**
         * Create Inference Connection
         * @description Configure a connection. Nothing is downloaded and nothing is contacted.
         */
        post: operations["create_inference_connection"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/inference/connections/{connection_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Inference Connection
         * @description The connection with that id.
         *
         *     Carries the same backfill the listing does, and the same runs, so that reading
         *     one connection and reading the list never disagree about what it can be asked
         *     for or about what is happening to it.
         */
        get: operations["get_inference_connection"];
        put?: never;
        post?: never;
        /**
         * Delete Inference Connection
         * @description Remove a connection. Annotations keep the model provenance they recorded.
         *
         *     No ``confirm`` gate, unlike deleting a project: nothing holds a key to this
         *     row, because an annotation copies its model's identity at write time rather
         *     than pointing here. What is destroyed is a configuration.
         */
        delete: operations["delete_inference_connection"];
        options?: never;
        head?: never;
        /**
         * Update Inference Connection
         * @description Edit a connection. Omitted fields are left alone; the kind cannot change.
         */
        patch: operations["update_inference_connection"];
        trace?: never;
    };
    "/inference/connections/{connection_id}/check-integrity": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Check Connection Integrity
         * @description Re-read every cached file and compare it against what the hub published.
         *
         *     The `check_integrity` action. Distinct from `download_weights`
         *     over the same files, and the distinction is what each can prove: a download
         *     against a set-up connection establishes that nothing is **missing**, reading
         *     an index rather than the files; this establishes that nothing is
         *     **damaged**, and can only do so by reading every byte.
         *
         *     **202, not 200.** A snapshot is gigabytes and this reads all of it, so it
         *     follows the launch-and-poll contract the download route uses. The run is then
         *     on the connection itself as `integrity_check`, which is what lets a client
         *     that never made this request — after a reload, in another tab, or beside a
         *     terminal that started it — see one in flight and how it ended. `GET
         *     /background-jobs/{id}` answers the same run, and the `Location` header names
         *     it; a successful job's result carries how many files were read and how many
         *     bytes that came to.
         *
         *     **Only for a local connection that is already set up.** An HTTP connection
         *     has no files here and one whose weights never arrived has none to read;
         *     both are 409 `INFERENCE_CONNECTION_NOT_CHECKABLE`, the same answer
         *     `allowed_actions` gave, from the same table. A deployment without the local
         *     runtime is refused here too, with the install command.
         *
         *     **A check is read-only over the shared cache.** The weights live in the
         *     user's Hugging Face cache, shared with other workspaces and applications, so
         *     nothing is removed. A failed check has three distinct codes:
         *     `WEIGHTS_DAMAGED` — present files do not match; the verdict is recorded beside
         *     the cache, no workspace loads the snapshot while it stands, the connection is
         *     back to `not_set_up`, and the remedy is `download_weights` with
         *     `repair=true`; `WEIGHTS_INCOMPLETE` — files are missing and none is damaged;
         *     the connection is back to `not_set_up` and a plain `download_weights` fetches
         *     them; `WEIGHTS_UNVERIFIABLE` — no digests were recorded and the hub could not
         *     be read; nothing changed, because an absence of evidence is not a verdict.
         *
         *     **Asking twice joins the check already running** and answers with that
         *     run's id.
         *
         *     A download running against the same connection does not refuse this; the
         *     two serialise on the snapshot's lock instead.
         */
        post: operations["check_connection_integrity"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/inference/connections/{connection_id}/download": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Download Connection Weights
         * @description Fetch this connection's weights, and answer at once with the job to poll.
         *
         *     The `download_weights` action, and the only thing in this product that
         *     downloads a model at all. It runs because somebody asked: nothing fetches
         *     weights at install time, at startup, or on the way to anything else.
         *
         *     **202, not 200.** Poll `GET /background-jobs/{id}` (the `Location` header)
         *     until `state` is `succeeded`, then re-read the connection.
         *
         *     A connection whose model runs elsewhere is 409
         *     `INFERENCE_CONNECTION_NOT_DOWNLOADABLE`, the answer `allowed_actions` gave; a
         *     deployment without the local runtime is refused with the install command.
         *     Neither refusal creates a job.
         *
         *     Re-running is safe, and a snapshot already complete in the shared Hugging
         *     Face cache sets the connection up with no transfer (offline too); the job's
         *     `total` is what it has to transfer, `0` on a cache hit. A set-up that cannot
         *     reach the hub over a partial snapshot fails with `WEIGHTS_INCOMPLETE` or
         *     `WEIGHTS_UNVERIFIABLE`, leaving the connection as it was.
         *
         *     **Damage is never handed back as ready.** Weights live in the user's shared
         *     Hugging Face cache, and the library returns a cached file unread. Where an
         *     integrity check recorded damaged files for this snapshot, the job reads them
         *     again and fails with `WEIGHTS_DAMAGED`, standing the connection down, unless
         *     they now match.
         *
         *     **`repair=true` is the remedy, and it is explicit.** The job then reads every
         *     file against its published digest, re-fetches exactly the ones that fail for
         *     this repository and revision through the Hub library, and reads those again
         *     before recording the connection ready. Nothing else in the shared cache is
         *     touched. It reads the whole snapshot, so it costs a check plus the re-fetch.
         *
         *     **Asking twice joins the download already running** and answers with that
         *     run's id, except that a repair never joins a plain download. Every answer is
         *     202 with a `Location`.
         */
        post: operations["download_connection_weights"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/inference/connections/{connection_id}/test-endpoint": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Test Connection Endpoint
         * @description Ask an `http` connection's endpoint what it answers, and record the answer.
         *
         *     The `test_endpoint` action. One `GET` to the connection's `endpoint_url`,
         *     which answers `{"model_ref": …, "capability": …}` — this project's endpoint
         *     contract. The declared capability becomes the connection's `capabilities`,
         *     which is what lets the suggest tool and pre-labeling offer it. Asking again
         *     re-asks and overwrites, so an endpoint that now serves a different model
         *     declares that on its next test.
         *
         *     **Only for an `http` connection.** A local one has no endpoint to ask: 409
         *     `INFERENCE_CONNECTION_NOT_TESTABLE`, the same answer `allowed_actions` gave.
         *     An endpoint that cannot be reached, does not answer in time, answers outside
         *     the contract, or declares a capability this build does not know is 502
         *     `INFERENCE_ENDPOINT_UNAVAILABLE`; the message names the endpoint and what
         *     happened, and nothing is recorded.
         *
         *     `200` with the connection rather than `202` with a job: one small request,
         *     answered while you wait.
         */
        post: operations["test_connection_endpoint"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/inference/detect": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Detect Instances
         * @description Propose every instance of one class on one image, through a text-detection connection.
         *
         *     The deliberate plural beside `/inference/suggest`: a point prompt is about
         *     one object, and this asks a `text_detect` model, in words, for all of them.
         *     One asset, one class, one phrase — the class's own name unless `phrase` is
         *     sent.
         *
         *     **Nothing is written and nothing is remembered.** Accepting a candidate is a
         *     later, ordinary annotation write carrying `provenance: model`, this
         *     response's `model_ref`, and that candidate's own `confidence`.
         *
         *     **A candidate is a region the class can hold.** Its label must name the
         *     phrase asked for, its shape must be one of `allowed_geometries` that the model
         *     declares, it must overlap the asset, and it must score at least
         *     `minimum_confidence`. Every other region is dropped and counted in
         *     `discarded` by reason, never relabeled or redrawn in another shape. A model
         *     that answers in boxes answers boxes, whatever else the class admits.
         *
         *     **Order and limit.** Confidence descending, then top, then left. At most
         *     `limit` candidates (100); the least confident past it are counted as
         *     `over_limit`. Each candidate's `id` is its position, `c0` first, and means
         *     nothing outside this answer. Overlapping candidates are not merged: overlap
         *     alone does not make two answers one object.
         *
         *     An empty `candidates` is a successful answer. Refusals: an unknown project, asset or
         *     connection is 404 — `PROJECT_NOT_FOUND`, `ASSET_NOT_FOUND` or
         *     `INFERENCE_CONNECTION_NOT_FOUND`; a connection whose weights or endpoint are not set up is
         *     409 `INFERENCE_CONNECTION_NOT_SET_UP`; a connection whose model answers places rather than
         *     words is 422 `UNSUPPORTED_PROMPT`; one whose model only tags whole images (`classify`) is
         *     422 `UNSUPPORTED_TASK`; a model that answers in no shape `allowed_geometries`
         *     names, a `label_class` the schema does not declare, or a shape that class does not admit
         *     is 422 `GEOMETRY_NOT_PRODUCED`; a project with no schema is 404
         *     `SCHEMA_NOT_FOUND`; a point-cloud asset is 422 `UNSUPPORTED_MEDIA`; an
         *     `http` endpoint that does not answer the contract is 502 `INFERENCE_ENDPOINT_UNAVAILABLE`.
         *     Failures about this installation answer 500 with the message that names the remedy:
         *     `INFERENCE_CONNECTION_NOT_RUNNABLE`, `LOCAL_INFERENCE_UNAVAILABLE` and
         *     `INFERENCE_OUT_OF_MEMORY`. A machine whose local runtime cannot run a model answers 500 with
         *     the code naming why — `UNSUPPORTED_PLATFORM`, `UNSUPPORTED_RUNTIME_VERSION`,
         *     `BROKEN_RUNTIME_DEPENDENCY` or `INFERENCE_SECURITY_RESTRICTED`
         *     (an advisory, or no safetensors) — and
         *     a connection naming a device this machine lacks answers 500 `INFERENCE_DEVICE_UNAVAILABLE`
         *     rather than running on the CPU. Each carries the platform and runtime in `detail`.
         */
        post: operations["detect_instances"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/inference/download-size": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Inference Download Size
         * @description How big fetching that model's weights would be, before anybody fetches them.
         *
         *     What the local-connection form shows beside its confirm control, so that
         *     "VisionSet downloads nothing on its own" is a decision somebody can actually
         *     make.
         *
         *     **This downloads nothing.** It reads the publishing hub's file listing, which
         *     is the one question answerable before the download it describes. The number
         *     covers every file in the revision, because that is what the download fetches.
         *
         *     Query parameters rather than a path, because a model id contains a slash
         *     (`facebook/sam2-hiera-base-plus`) and a segment that has to be escaped to be
         *     written is a URL people get wrong by hand.
         *
         *     **Not a connection route**, and it takes no connection id: the moment the
         *     number is needed is the moment before the connection exists. Asking about a
         *     connection that already exists is the same pair of values, asked the same way.
         *
         *     Refused with the install command when the local runtime is absent — the size
         *     is read with the same client that would do the fetching — and refused rather
         *     than guessed when the hub cannot size every file in the revision.
         */
        get: operations["inference_download_size"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/inference/pipelines/validate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Validate Inference Pipeline
         * @description Check a pipeline specification against this workspace's connections. Runs no model.
         *
         *     The graph first, then each stage's connection, pinned revision and offers, as a
         *     proposal checks them. `pipeline_id` is the SHA-256 of the canonical specification.
         */
        post: operations["validate_inference_pipeline"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/inference/providers": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Providers
         * @description Every inference driver installed on this server, and what each offers.
         *
         *     `families` maps a model type — the `model_type` a checkpoint's own config
         *     declares — onto what a model of that type can be asked for. It is the same
         *     vocabulary `capabilities` uses on a connection, and it answers a different
         *     question: this says what *could* run here, that says what one configured
         *     connection's weights turned out to be.
         *
         *     `curated` is the checkpoints a driver offers by name, in the order it
         *     declared them, and each entry's `capability` is a member of that same
         *     vocabulary — the one its family resolves to, through the driver that
         *     declared both. Filter on it rather than switching on it: the vocabulary is
         *     open, so an entry may name an ability this client was never compiled
         *     against. Curation guides and never restricts: any model id remains typeable
         *     at any revision, and an empty list is an ordinary answer from a driver that
         *     runs whatever it is pointed at.
         *
         *     Each curated entry carries `weights_cache`: what the shared Hugging Face
         *     cache on this machine holds of its pinned revision, the same reading a
         *     connection on that pair carries (`available`, `unverified`, `incomplete`,
         *     `missing` or `damaged`), read offline on every listing and never stored.
         *     Only `available` means every listed file is present; a partial snapshot is
         *     `incomplete`. `bytes_needed` is what a set-up would still fetch: `0` when
         *     `available`, null where local evidence cannot say. Both are null where this
         *     server cannot look. The full published size of any pair is
         *     `GET /inference/download-size`. Listing reads only the files of each
         *     curated revision, never the network and never the rest of the cache.
         *
         *     `runtime` is this machine's local inference runtime: platform, Python,
         *     installed package versions, a `tier` (`modern`, `legacy`, `unsupported` or
         *     `absent`), the devices a local connection may name, and why. Every family and
         *     every curated entry carries its own `runtime` decision: `supported`, and when
         *     false the `code` and `reason` a local run of it would be refused with — before
         *     any download. A refused entry is still offered: an http connection, the
         *     in-browser model and manual labeling do not depend on this runtime.
         *
         *     Empty when nothing is installed, which is an answer rather than a failure.
         */
        get: operations["list_providers"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/inference/suggest": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Suggest Region
         * @description Propose a shape for the thing under those points.
         *
         *     The server side of the editor's suggest gesture. One asset, one prompt set,
         *     one answer — batch prediction is a separate path and is not this one.
         *
         *     **Nothing is written and nothing is remembered.** A suggestion is a proposal:
         *     accepting it is a later, ordinary annotation write carrying `provenance:
         *     model`, this response's `model_ref`, and its `confidence`. Discarding it
         *     costs a request that already finished. The only thing that outlives the call
         *     is a cached image embedding, which is an optimisation rather than a record —
         *     so the same points sent twice answer the same way, and a restart changes
         *     nothing but the latency of the first click.
         *
         *     **The first click on an asset is the slow one.** A segmenter reads the whole
         *     image once and then answers any number of clicks from that reading almost for
         *     free, which is what makes refining by adding points practical. Sending the
         *     accumulated points — rather than a diff — is what keeps this stateless.
         *
         *     **`allowed_geometries` is bounded by the caller's schema, and chosen within
         *     it.** The answer is produced in one of the kinds named or not at all: naming
         *     polygon gets the outline of the piece under the click, naming only box gets
         *     one box over every piece the mask kept, and naming neither gets no regions.
         *     Answering in a kind the schema would refuse would produce a suggestion that
         *     cannot be accepted, so every kind sent must be one a class of the schema admits. The server
         *     checks that against the project's schema — the active version and the version pinned by any
         *     batch holding the asset — rather than trusting the request: a kind no class admits is 422
         *     `GEOMETRY_NOT_PRODUCED`, and a project with no schema is 404 `SCHEMA_NOT_FOUND`.
         *
         *     Which of them to send is the caller's decision, and it matters because **this
         *     route prefers the polygon whenever both are named**. A client whose user is
         *     holding a box tool over a class that also accepts polygons sends `["bbox"]`
         *     alone; sending both would answer past the tool they are holding, and nothing
         *     on their screen would have said so.
         *
         *     **`tolerance` is the one setting, and it does not reach the model.** It is a
         *     distance in the asset's pixels: every point of the traced outline lies within
         *     it of the polygon returned. Optional, defaulting to `1.0`; refused outside
         *     `[0.25, 16]` rather than clamped. Closing the small gaps in a mask and
         *     dropping its noise specks still happen, at fixed defaults nobody asks for.
         *
         *     **`parameters` says which settings apply here**, for the kind of shape this
         *     request will come back in. It is empty for a box class — the tolerance shapes an
         *     outline and a box has none — which is how a client is told to render no
         *     adjustments at all. It is present even when there is nothing to propose, so
         *     somebody who adjusted their way into an empty answer can adjust their way
         *     back out. A client renders what this names and works none of it out itself.
         *
         *     **`contour` on each region is the outline the shape was reduced from.** It is
         *     what lets a client re-run the tolerance locally rather than asking again, and it
         *     is the *same* points this route reduced — simplification is not nested, so a
         *     client starting from anything else could not be held to the same answer. A
         *     box carries none, because there is nothing it was reduced from.
         *
         *     **Every point must be on the asset**, positive and negative alike — `x` in
         *     `[0, width]` and `y` in `[0, height]`, both ends included, in the asset's own
         *     pixel frame. One point off the picture refuses the whole request with 422
         *     `PROMPT_POINT_OUT_OF_BOUNDS` rather than being dropped, because a gesture
         *     with a point removed is a different gesture. Nothing is clamped: a
         *     coordinate outside the frame is not a place on the image, and answering
         *     about the nearest edge instead would return a mask, and a confidence, for a
         *     question nobody asked. A point-cloud asset has no pixel frame to click in,
         *     and is refused with 422 `UNSUPPORTED_MEDIA`.
         *
         *     An empty `regions` is a successful answer with nothing to propose. These
         *     refusals are about the request, and the caller can act on each: an unknown
         *     project, asset or connection is 404 — `PROJECT_NOT_FOUND`, `ASSET_NOT_FOUND`
         *     or `INFERENCE_CONNECTION_NOT_FOUND`; a connection whose weights are not here
         *     yet is 409 `INFERENCE_CONNECTION_NOT_SET_UP` and names what to do; a
         *     connection whose model answers words rather than places is 422
         *     `UNSUPPORTED_PROMPT`, as is a prompt point off the asset; an `http`
         *     connection whose endpoint does not answer the contract is 502
         *     `INFERENCE_ENDPOINT_UNAVAILABLE`.
         *
         *     These failures are about this installation rather than about the request, and answer 500
         *     carrying the message that says which: a connection of a kind this build ships no adapter for
         *     is `INFERENCE_CONNECTION_NOT_RUNNABLE`, a machine without the optional local runtime is
         *     `LOCAL_INFERENCE_UNAVAILABLE` and carries the command that installs it, and a model that
         *     will not fit the device it was asked to run on is `INFERENCE_OUT_OF_MEMORY`. A machine whose
         *     local runtime cannot run a model answers 500 with the code naming why —
         *     `UNSUPPORTED_PLATFORM`, `UNSUPPORTED_RUNTIME_VERSION`, `BROKEN_RUNTIME_DEPENDENCY` or
         *     `INFERENCE_SECURITY_RESTRICTED`
         *     (an advisory, or no safetensors) — and a connection naming a device
         *     this machine lacks answers 500 `INFERENCE_DEVICE_UNAVAILABLE` rather than running on the
         *     CPU. Each carries the platform and runtime in `detail`. None is worth resending unchanged:
         *     there is no state here to change, so the remedy is the one the message names — an install, a
         *     different device, a smaller model, or a build that ships the adapter.
         */
        post: operations["suggest_region"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/ingest-jobs/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Ingest Job
         * @description Where a run is now.
         *
         *     `processed` and `total` are written as the run goes, so this answers "where
         *     is it" rather than "where did it end". `total` is null until the run has
         *     counted what it has to read.
         *
         *     Terminal states are `completed` and `failed`. A `failed` job keeps its
         *     counters exactly where they stopped, and `error` says why; unreadable
         *     individual items are in `failures` and never fail a run on their own.
         */
        get: operations["get_ingest_job"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/ingest-jobs/{job_id}/resume": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Resume Ingest
         * @description Run a failed job again, on the same row and into the same batch.
         *
         *     A redo, not a skip: the whole source is read again. That creates nothing it
         *     created before — content is addressed by hash and assets are deduplicated —
         *     so the cost is re-reading and the gain is that resume has no second code path.
         *
         *     A `completed` job cannot be resumed, and neither can one stuck at `running`:
         *     that is a process that died without reporting, so ingest the source again
         *     instead, which creates nothing and leaves the stuck row as the record it is.
         *     Both answer 409 `INVALID_TRANSITION`.
         */
        post: operations["resume_ingest"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Job
         * @description The job, and the batch it is a segment of.
         *
         *     `batch_id` is the handle worth having: it leads to the schema version this
         *     job's work is judged against, which a job id alone does not.
         */
        get: operations["get_job"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/annotations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Add Annotations
         * @description Store annotations, judged against the version this job's batch pinned.
         *
         *     All-or-nothing: every annotation is validated before any of them is written,
         *     so a payload with one bad box stores nothing at all. A half-labeled asset is
         *     not a state a client can reach.
         *
         *     A refusal that is about one item carries `detail.index` — the position in the
         *     array you sent — because nothing was written and the message alone cannot say
         *     which one it was. `schema_version` is not yours to set: the pinned version is
         *     stamped onto whatever you send, and comes back on the response.
         *
         *     An unknown job is 404 `JOB_NOT_FOUND`. The batch must be `in_annotation`, or
         *     this is 409 `BATCH_NOT_IN_ANNOTATION`, and the job itself must still be open:
         *     one that was completed is 409 `JOB_FINISHED`, and a completed job has no way
         *     back, so the remedy is a new job over those assets rather than a retry. An
         *     asset the job does not carry is 422 `ASSET_NOT_IN_JOB`.
         *
         *     An annotation the pinned version does not describe is 422
         *     `INVALID_ANNOTATION`, which is the general answer; the specific ones carry
         *     their own codes — `LABEL_CLASS_NOT_IN_SCHEMA`, `DISALLOWED_GEOMETRY`,
         *     `MISSING_REQUIRED_ATTRIBUTE` and their kin — so a client that wants to say
         *     what is wrong reads the code rather than the status.
         *
         *     The asset must also still be open for labeling — `unannotated` or
         *     `annotated`. One that was skipped, submitted for review or accepted is 409
         *     `ASSET_NOT_WRITABLE`, and the message names the state it is in. The remedy is
         *     a progress move where the table allows one (`skipped` back to `unannotated`);
         *     `accepted` has no exit, so correcting it means a new batch. Read
         *     `allowed_actions` on the batch's asset listing rather than guessing: it
         *     declares `annotate` exactly when this will be accepted.
         *
         *     A 3D label (`polyline_3d`, `cuboid_3d`) on an image is read against its
         *     asset's calibration — the asset's own, else its source's. With neither this
         *     is 409 `CALIBRATION_MISSING`, and with one measured at another size than the
         *     asset it is 422 `CALIBRATION_RESOLUTION_MISMATCH`; set a fitting calibration
         *     and resend.
         *
         *     On a point-cloud scan a 3D label is read against the frame its source
         *     declares and needs no calibration; a source declaring no frame is 409
         *     `CALIBRATION_MISSING`. A scan has no pixels, so a `bbox`, `obb`, `polygon`,
         *     `polyline`, `keypoints` or `mask` on one is 422 `INVALID_ANNOTATION`.
         *
         *     A `mask` whose `size` is not the asset's `[height, width]` is 422
         *     `ANNOTATION_GEOMETRY_OUT_OF_BOUNDS`. A `keypoints` of a class whose keypoint
         *     spec names another number of points is 422 `KEYPOINT_COUNT_MISMATCH`.
         *
         *     A model's label may name the connection that suggested it in `suggested_by`;
         *     the stored label's `inference` is then that connection's model id, revision
         *     and driver, with the prompt kind sent and the task. `model_ref` must be the
         *     connection's `model_id@model_revision`, and the connection must exist and be
         *     asked with that prompt (and answer that task in this shape, when one is
         *     named), or this is 422 `INVALID_ANNOTATION`. Without it, `inference` is null.
         *     A pipeline's label also names its stages in `suggested_by.components`, as the
         *     proposal origin did; each stage's connection must exist and still run the
         *     model, revision and driver it names, or this is 422 `INVALID_ANNOTATION`.
         */
        post: operations["add_annotations"];
        /**
         * Delete Annotations
         * @description Remove annotations. One transaction, however many ids you pass.
         *
         *     Repeating an id is not two deletions. An id that is not stored refuses the
         *     whole call with 404 `ANNOTATION_NOT_FOUND` and removes nothing — there is no
         *     partial delete, for the reason there is no partial write. Removing a label is
         *     still a write, so an asset that was skipped, submitted or accepted is 409
         *     `ASSET_NOT_WRITABLE` here too, a batch that is not open for annotation is 409
         *     `BATCH_NOT_IN_ANNOTATION`, and a job that was completed is 409 `JOB_FINISHED`.
         *     An unknown job is 404 `JOB_NOT_FOUND`, and an id naming an annotation that
         *     sits outside this job is 422 `ASSET_NOT_IN_JOB`.
         *
         *     No confirmation gate: taking a box off is the ordinary annotator edit loop,
         *     not the destruction of a lifecycle entity. The batch gate is the guard, so
         *     once the work closes nothing here can touch it at all.
         */
        delete: operations["delete_annotations"];
        options?: never;
        head?: never;
        /**
         * Update Annotations
         * @description Replace stored annotations whole, judged against the same pinned version.
         *
         *     Addressed by `id` and by nothing else — annotations are never reached by
         *     index or position. There is no `asset_id` on the body because the stored one
         *     wins: moving a label from one asset to another is a delete and an add, not an
         *     edit, and doing it silently would take an asset's last annotation away
         *     without anything saying so. Who made a label is kept the same way:
         *     `model_ref` and `confidence` left out are taken from the stored annotation,
         *     and a `provenance`, `model_ref` or `confidence` other than the stored one is
         *     422 `INVALID_ANNOTATION`. An edit changes what a label says, never who made it.
         *
         *     All-or-nothing, and `detail.index` names the culprit, exactly as on the POST.
         *     An asset whose labeling is over is 409 `ASSET_NOT_WRITABLE`, as on the POST,
         *     and so are the two gates around it: a batch that is not open for annotation
         *     is 409 `BATCH_NOT_IN_ANNOTATION` and a job that was completed is 409
         *     `JOB_FINISHED`. An annotation a track observes keeps the track's class: an
         *     edit to any other class is 409 `TRACK_CLASS_MISMATCH`, so change the track's
         *     class instead, and its geometry type: an edit to another is 409
         *     `TRACK_GEOMETRY_MISMATCH`. An edit is a write, and every gate that stops a new label
         *     stops a replacement too — including 409 `CALIBRATION_MISSING` and 422
         *     `CALIBRATION_RESOLUTION_MISMATCH` for a 3D label, and on a scan 409
         *     `CALIBRATION_MISSING` for a source declaring no frame and 422
         *     `INVALID_ANNOTATION` for a `bbox`, `obb`, `polygon`, `polyline`, `keypoints`
         *     or `mask`.
         */
        patch: operations["update_annotations"];
        trace?: never;
    };
    "/jobs/{job_id}/assets/{asset_id}/annotations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Asset Annotations
         * @description Every annotation on one asset of this job, in the order they were added.
         *
         *     Empty for an asset nobody has labeled yet — the ordinary starting state, not
         *     an error. Reading is not gated on job or batch state: a label outlives the
         *     work that produced it.
         */
        get: operations["list_asset_annotations"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/assets/{asset_id}/progress": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Set Asset Progress
         * @description Record where one asset of this job has got to.
         *
         *     One route rather than five verbs, because the legal moves are a table in the
         *     kernel and a second spelling of it would drift: `unannotated` to `annotated`
         *     or `skipped`; `pre_labeled` to `annotated`, `unannotated` or `skipped`;
         *     `annotated` to `review_pending` or back; `review_pending` to `accepted` or
         *     back to `annotated`; and `accepted` nowhere at all. Nothing here lands
         *     `pre_labeled`: only an unjudged write (a pre-label run) or a batch cut over
         *     all-model-labeled assets does. Anything else is 409 `INVALID_TRANSITION`.
         *
         *     Setting the state an asset is already in is a no-op rather than a refusal —
         *     but the batch gate fires first, so writing into a closed batch is refused
         *     whether or not the value would have changed: 409 `BATCH_NOT_IN_ANNOTATION`.
         *
         *     409 `STALE_WRITE` is the other one, and it is not the same complaint: the
         *     move was legal from the state the caller read, and somebody else moved the
         *     asset in between. Re-read the progress and decide again — resending this
         *     request unchanged would land a decision made about a state nobody is in any
         *     more.
         *
         *     Labels move `unannotated`, `pre_labeled` and `annotated` on their own as
         *     annotations are written, edited or deleted. This route is for the decisions
         *     that are nobody's consequence: skipping, submitting for review, accepting.
         */
        put: operations["set_asset_progress"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/assets/{asset_id}/proposals": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Propose Annotations
         * @description Ask a model what it would label on one asset of this job. Nothing is written.
         *
         *     The prompt is the job's pinned schema, asked under the plan `GET
         *     /batches/{batch_id}/pre-label` returns for the same connection and selection;
         *     geometry is in the asset's native pixels. Proposals are ephemeral: keep the
         *     response and send selected ones, unchanged, with `origin` to `.../accept`.
         *
         *     A whole-image tag the asset already carries, from anyone, is not proposed again;
         *     under `label_policy` `single_label` an asset already carrying any tag gets none.
         *     Both are counted in `regions_already_tagged`.
         *
         *     With `segmenter_connection_id`, `connection_id` is a detector whose boxes
         *     prompt that segmenter: one outline per detection, its `confidence` the
         *     detector's and `mask_confidence` the segmenter's, and `origin.components`
         *     naming both stages. A detection with no usable outline counts in
         *     `instances_unsegmented`.
         *
         *     With `pose_connection_id`, `connection_id` is a detector asked for the schema's
         *     keypoints classes whose spec names the pose model's joints, and each box it
         *     finds prompts that pose model: one `keypoints` proposal per person, its
         *     `confidence` the detector's, `origin.components` naming both stages. A joint
         *     placed past the frame is moved onto its edge with `visibility` `0` and the rest
         *     `2`; with none past it, `visibility` is unset. Boxes past the frame are
         *     clipped; the least confident past the cap, and any pose with no usable answer,
         *     count in `instances_unsegmented`. A schema with no such class is refused before
         *     either model runs.
         *
         *     With `pipeline`, its stages say what runs, as `POST /inference/pipelines/validate`
         *     checks them; the two pairs above are its built-in forms and propose the same.
         *
         *     `class_minimum_confidence` replaces the run's floor (a pipeline's detector's)
         *     for the classes named; `origin` records both. A value outside [0, 1], a class
         *     the schema lacks or one the plan does not write is refused before any model loads.
         *
         *     `phrases` maps an open-vocabulary phrase to the pinned schema class it asks for,
         *     e.g. `{"automobile": "car"}`, for a single `text_detect` model; a class with no
         *     phrase is asked under its own name, and each proposal's `label` is the phrase it
         *     was found under. A phrase naming a class the schema lacks or the plan does not
         *     ask, a blank phrase, one reading as two classes, or phrases beside another prompt
         *     or a second stage are refused before any model loads.
         */
        post: operations["propose_annotations"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/assets/{asset_id}/proposals/accept": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Accept Proposals
         * @description Store selected proposals as model labels on this asset, all or none.
         *
         *     Each must be unchanged from what was proposed against `origin`, or 422
         *     `PROPOSAL_MISMATCH`; a proposal the pinned schema refuses is 422
         *     `INVALID_ANNOTATION` (also `CALIBRATION_RESOLUTION_MISMATCH` for 3D). If the
         *     asset's content, the batch's pin or the connection's model revision or driver
         *     has moved since, 409 `PROPOSAL_STALE`: propose again. Other 409s are the write gate's:
         *     `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`, `ASSET_NOT_WRITABLE` (an
         *     `unreviewed` acceptance needs an untouched asset), `STALE_WRITE`,
         *     `CALIBRATION_MISSING`. `intent` says who stands behind it: `reviewed` only on a
         *     person's explicit acceptance. A proposal still stored counts in
         *     `already_accepted` and is not written twice; one deleted since is written again.
         *     A stored label is never replaced, so adding proposals as `unreviewed` to an asset
         *     already accepted into is `ASSET_NOT_WRITABLE`, and re-accepting stored ones as
         *     `reviewed` leaves the asset `pre_labeled`.
         */
        post: operations["accept_proposals"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/assignee": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Assign Job
         * @description Name who is working this job, or clear it with `null`.
         *
         *     Informational only — a name, not an account. Legal in any job or batch
         *     state: naming who did a finished job is attribution, not a reopening.
         */
        put: operations["assign_job"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/complete": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Complete Job
         * @description Close the job, if every asset in it has been dealt with.
         *
         *     Dealt with means `annotated`, `skipped` or `accepted`. An `unannotated` asset
         *     means the labeling has not happened, a `pre_labeled` one means a model's
         *     guess is still unjudged, and a `review_pending` one means the review has
         *     not; any of the three answers 409 `JOB_NOT_COMPLETE` and says how many are
         *     outstanding.
         *
         *     A job that is not `in_progress` is 409 `INVALID_TRANSITION`, and a batch that
         *     is not open for annotation is 409 `BATCH_NOT_IN_ANNOTATION`. Neither has a
         *     remedy on this route: `completed` is where the table ends, so settled work is
         *     corrected through a new batch rather than reopened. A job another call moved
         *     while this one was deciding is 409 `STALE_WRITE`: read it again.
         *
         *     Completing a job does not complete its batch — `POST /batches/{id}/complete`
         *     derives that from all of them.
         */
        post: operations["complete_job"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/confirm-pre-labeled": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Confirm Pre Labeled
         * @description Keep a model's labels on every `pre_labeled` frame of this job, unseen, in one transaction.
         *
         *     Each moves to `annotated` by the `confirm` edge, never `accepted`: this is not a review. Labels
         *     keep `provenance: "model"`, and each frame this call moves reads `bulk_confirmed: true` until
         *     its next move.
         *     `min_confidence` passes over frames with a lower or missing model score, and a frame with no
         *     label or a label a model did not write is always passed over. The body may be omitted. 409
         *     `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`, or `STALE_WRITE` (nothing confirmed).
         */
        post: operations["confirm_pre_labeled"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/next": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Next Pending Assets
         * @description The next assets waiting to be labeled, in the batch's own order.
         *
         *     Only `unannotated` ones: this answers the annotator's question, and an asset
         *     in `review_pending` is waiting on a reviewer rather than on labeling. The
         *     order is stored, so the same call twice returns the same assets — and marking
         *     an unrelated one does not reshuffle what is left.
         *
         *     Fewer than `n` come back when fewer remain, and nothing at all once the job
         *     is done. `total` is the size of this answer, not of the job; the job's own
         *     tally is at `GET /jobs/{job_id}/progress`.
         */
        get: operations["next_pending_assets"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/pre-label": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Pre Label Job
         * @description Ask a model to label every untouched asset in this job, and answer at once.
         *
         *     The `pre_label` action. Labels land at `pre_labeled`, never at `annotated`:
         *     nobody judged them, so they arrive editable and correctable rather than
         *     claiming to be somebody's work — and, being unjudged, they never reach the
         *     Dataset until a person has taken them over.
         *
         *     **Only assets nothing has touched — which is stronger than reading
         *     `unannotated`.** An asset already `pre_labeled`, annotated, skipped,
         *     awaiting review or accepted is passed over, and so is an `unannotated` one
         *     that still carries annotations from an earlier round that was skipped and
         *     then restored: that sequence deletes no labels, so progress alone does not
         *     prove an asset untouched. A run never writes over what a person did in this
         *     job, and never writes twice over what a model did — a plain second run
         *     extends an earlier one onto whatever is still untouched.
         *     `replace_model_labels` widens it to every frame still `pre_labeled` and
         *     supersedes those labels with this run's answer, one frame per transaction;
         *     a frame anyone edited, confirmed or skipped in this job is never touched,
         *     nor is one in the dataset or confirmed in another batch, open or completed
         *     (`assets_protected` counts them), and a frame the model now finds nothing on
         *     returns to `unannotated`. An
         *     equivalent request arriving while a run is in flight joins that run; one
         *     asked differently is 409 `PRE_LABEL_RUN_CONFLICT`.
         *
         *     **The batch's pinned schema is the prompt, narrowed to what this run
         *     writes.** The model is asked for each class the schema declares that admits
         *     one of the shapes the run writes and demands no attribute a prediction
         *     cannot supply; an answer naming one of those classes, matched
         *     case-insensitively, is written under the schema's own spelling, and an
         *     answer naming none of them is discarded. A schema with no such class has
         *     nowhere for a prediction to land and is refused — so the same schema is
         *     askable of a model that answers polygons and refused for one that answers
         *     boxes. `GET /batches/{batch_id}/pre-label` with the same `connection_id`
         *     (and the same `geometries`) reads the narrowing before launching.
         *
         *     **What the run writes is every shape the model produces, unless
         *     `geometries` says which.** A model declaring both a box and a polygon
         *     writes both for every region it answers with — the kernel writes one
         *     annotation per emitted region and pairs nothing — and `geometries` filters
         *     that to the shapes named: a region in any other shape is discarded and
         *     counted in `regions_discarded`. The selection is per run, not per class,
         *     and it is kept on the queued row, so a run claimed later executes what was
         *     asked.
         *
         *     **202, not 200.** A job is hundreds of forward passes, so this follows the
         *     launch-and-poll contract the export and weight-download routes use: poll `GET
         *     /background-jobs/{id}` — the `Location` header names it — until `state` is
         *     `succeeded`, then re-read the job's assets. Progress on the row is counted
         *     in assets, and `JobOut.pre_label_run` remembers the same row afterwards.
         *
         *     **Everything a caller can be told now is told now**, and no refusal creates a
         *     job — so a caller holding a job id holds one that will run. These refusals
         *     are about the request, and the caller can act on each. They are checked in
         *     this order, and it is the order `pre_label` itself checks in, so a request
         *     wrong about the connection and the job both always names the connection:
         *     an unknown connection is 404 `INFERENCE_CONNECTION_NOT_FOUND`; a
         *     connection not set up yet is 409 `INFERENCE_CONNECTION_NOT_SET_UP` — its
         *     weights not here, or its endpoint not yet asked what it answers; a
         *     connection whose model answers places rather than words is 422
         *     `UNSUPPORTED_PROMPT`; a `task` it has no offer for is 422 `UNSUPPORTED_TASK`,
         *     as is a `label_policy` of `single_label` for a run that does not only classify;
         *     a `geometries` naming a shape the model does not
         *     produce is 422 `GEOMETRY_NOT_PRODUCED`. A `class_minimum_confidence` value outside [0, 1] is
         *     422 `INVALID_CONFIDENCE_FLOOR` before any of those is checked, the connection included.
         *     An unknown job is 404
         *     `JOB_NOT_FOUND`; a job whose batch is not `in_annotation` is 409
         *     `BATCH_NOT_IN_ANNOTATION`; a job already `completed` is 409 `JOB_FINISHED`,
         *     and there is no remedy on this route — settled work is corrected through a
         *     new batch rather than reopened. A pinned schema with no class the selected
         *     shapes can be written as is 409 `SCHEMA_HAS_NO_DETECTABLE_CLASS`; then a
         *     class named in `class_minimum_confidence` is checked: one the pinned schema lacks is 422
         *     `LABEL_CLASS_NOT_IN_SCHEMA`, and a declared class the run does not write is 422
         *     `INVALID_CONFIDENCE_FLOOR`; a live run asked
         *     differently is 409 `PRE_LABEL_RUN_CONFLICT`.
         *
         *     **`asset_range` bounds the run to a window of the job's assets**, in the job's stored
         *     membership order: positions `start` to `start + count - 1`, at most 1000 of them, and only
         *     the untouched ones among them are collected. A window starting at a position the job does
         *     not hold, or covering more than 1000, is 422 `INVALID_PRE_LABEL_RANGE`.
         *
         *     **Resuming is asking again.** A run stopped part-way — cancelled, failed, or its process
         *     gone — leaves what it entered, and the next run collects only what is still untouched. Each
         *     run records what it is made against on its row before its first forward pass: the pinned
         *     schema version, the connection's model and revision, the floors, the resolved task, prompt
         *     and shapes, the label policy, whether it replaces, the range, and the content of the assets
         *     in the range. A request that would resume an interrupted run under
         *     anything else is 409 `PRE_LABEL_INPUTS_STALE`, checked after the schema and before a live
         *     run is joined, so two runs' answers are never mixed in one job. Asking as that run was
         *     asked resumes it; asking with `replace_model_labels` supersedes its unreviewed labels and
         *     is never refused for this. Nothing a person judged is touched either way.
         *
         *     These failures are about this installation rather than about the request, and answer 500
         *     carrying the message that says which: a machine without the optional local runtime is
         *     `LOCAL_INFERENCE_UNAVAILABLE` and carries the exact command that installs it, and a
         *     workspace whose records no longer hold together — a batch pinned to a schema version that is
         *     not stored — is `WORKSPACE_CORRUPT`. A machine whose local runtime cannot run a model
         *     answers 500 with the code naming why — `UNSUPPORTED_PLATFORM`,
         *     `UNSUPPORTED_RUNTIME_VERSION`, `BROKEN_RUNTIME_DEPENDENCY` or
         *     `INFERENCE_SECURITY_RESTRICTED`
         *     (an advisory, or no safetensors) — and a connection naming a device
         *     this machine lacks answers 500 `INFERENCE_DEVICE_UNAVAILABLE` rather than running on the
         *     CPU. Each carries the platform and runtime in `detail`. None is worth resending unchanged:
         *     there is no state here a caller can change, so the remedy is the one the message names.
         *
         *     **Asking twice joins the run already in flight rather than starting a second
         *     one.** An equivalent request — the same connection, floor, per-class floors, shapes, task,
         *     prompt, label policy and `replace_model_labels` — arriving while this job has
         *     a pre-labeling run queued or running is answered with that run's id, so a
         *     double-click and a second tab watch one run instead of paying for the same
         *     inference twice — and so does `POST /batches/{batch_id}/pre-label`, whose
         *     fan-out reaches this same job. A request asked differently is 409
         *     `PRE_LABEL_RUN_CONFLICT`, checked before any row is written and leaving the
         *     live run untouched.
         */
        post: operations["pre_label_job"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/pre-label/abandon": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Abandon Pre Label Run
         * @description Settle this job's running pre-labeling run `failed`, for a run nobody can show is alive.
         *
         *     For a run whose owner is gone, on another machine, or a process this
         *     platform will not be asked about: `pre_label_run.owner_liveness` reads
         *     `gone` or `unknown`. Scoped to the run `body` names and the owner it was
         *     seen with. Kills nothing and re-queues nothing: what the run entered stays
         *     `pre_labeled`, the row ends `failed` with `error_code`
         *     `PRE_LABEL_RUN_ABANDONED`, and the next `POST /jobs/{job_id}/pre-label`
         *     starts a new run over what is still unlabeled. Should the owner still be
         *     running, it writes nothing more: each of its writes first checks that its
         *     row still runs under it.
         *
         *     409 `PRE_LABEL_RUN_STALE` when the run named is not this job's running run
         *     under that owner (settled, still queued, a newer run, or another owner);
         *     409 `PRE_LABEL_RUN_OWNER_ALIVE` when its owner is provably running on this
         *     machine, which a cancel stops; and, both passed, 409
         *     `CONFIRMATION_REQUIRED` without `confirm=true`. Supported for one
         *     workspace on one machine.
         */
        post: operations["abandon_pre_label_run"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/progress": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Job Progress
         * @description How many of this job's assets sit in each state.
         *
         *     Every state is a field, including the ones nobody is in, so a client charting
         *     progress never has to guard a lookup.
         */
        get: operations["get_job_progress"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/sequence-proposals": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Propose Sequence Job
         * @description Carry one object from its confirmed keyframes through a sequence range in `direction`.
         *
         *     Nothing is written to the dataset: read the proposals from
         *     `GET /jobs/{job_id}/sequence-proposals/{run_id}` and store some through
         *     `.../sequence-proposals/accept`. `direction` is required.
         *
         *     **202.** Poll the run for `done` / `total` in frames; `POST /background-jobs/{id}/cancel`
         *     stops it between answers, and a cancelled run keeps the answered frames' proposals.
         *     A run fails with `SEQUENCE_SESSION_UNSUPPORTED` when the model opens no sequence
         *     session, and `PROPOSAL_STALE` when a seed changes while it runs.
         *
         *     Refused before anything runs: 422 `INVALID_SEQUENCE_REQUEST` (no seed, a seed twice,
         *     a seed neither box nor mask), `INVALID_SEQUENCE_RANGE`, `SEQUENCE_LIMIT_EXCEEDED`,
         *     `SOURCE_NOT_SEQUENCE`, `UNSUPPORTED_MEDIA`, `KEYFRAME_SOURCE_MISMATCH`,
         *     `ANNOTATION_NOT_AT_OCCURRENCE`; 404 `JOB_NOT_FOUND`, `FRAME_OCCURRENCE_NOT_FOUND`,
         *     `ANNOTATION_NOT_FOUND`, `ASSET_NOT_IN_JOB`, `INFERENCE_CONNECTION_NOT_FOUND`;
         *     409 `PROPOSAL_STALE` (the connection records another driver than `runtime`),
         *     `KEYFRAME_CLASS_MISMATCH`, `ASSET_NOT_JUDGED`, `ASSET_NOT_WRITABLE`,
         *     `INFERENCE_CONNECTION_NOT_SET_UP`, `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`.
         */
        post: operations["propose_sequence_job"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/sequence-proposals/accept": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Accept Sequence Proposals
         * @description Store the selected proposals as reviewed model labels, all or none.
         *
         *     One already stored counts in `already_accepted`, so a repeat is harmless.
         *     422 `INVALID_SEQUENCE_REQUEST`, `PROPOSAL_MISMATCH` (an origin or proposal that does
         *     not parse, none selected, not as proposed against `origin`, out of reach, two on one
         *     asset),
         *     `ANNOTATION_NOT_AT_OCCURRENCE`, `INVALID_ANNOTATION`; 404 `JOB_NOT_FOUND`,
         *     `BATCH_NOT_FOUND`, `FRAME_OCCURRENCE_NOT_FOUND`, `ANNOTATION_NOT_FOUND`,
         *     `ASSET_NOT_IN_JOB`; 409 `PROPOSAL_STALE` when a seed, the pinned version, the
         *     connection, an occurrence, an asset or a frame's progress moved, `ASSET_NOT_JUDGED`,
         *     `ASSET_NOT_WRITABLE`, `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`, `STALE_WRITE`.
         */
        post: operations["accept_sequence_proposals"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/sequence-proposals/review": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Review Sequence Proposals
         * @description Each proposal's status: `accepted`, `stale`, `rejected` or `pending`. Nothing is written.
         *
         *     422 `INVALID_SEQUENCE_REQUEST`, `PROPOSAL_MISMATCH` for an origin or proposal that is
         *     not, unchanged, one made against `origin`; 404 `JOB_NOT_FOUND`; 409
         *     `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`.
         */
        post: operations["review_sequence_proposals"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/sequence-proposals/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Sequence Run
         * @description A propose run's state and progress, and its proposals once it completed or was cancelled.
         *
         *     404 `BACKGROUND_JOB_NOT_FOUND` for a run that is not this job's propose run.
         */
        get: operations["get_sequence_run"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/start": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Start Job
         * @description Take the job from `pending` to `in_progress`.
         *
         *     The batch has to be open first: a job in a batch nobody started is 409
         *     `BATCH_NOT_IN_ANNOTATION`. A job that is not `pending` has no such move to
         *     make and is 409 `INVALID_TRANSITION` — the table runs one way, so a job that
         *     is already in progress or finished never starts again.
         */
        post: operations["start_job"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/track-proposals": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Propose Tracks Job
         * @description Run a detector over positions `start` to `end` of a sequence and link its boxes into tracks.
         *
         *     Nothing is written to the dataset: the run's answer is a set of proposed
         *     tracks, read from `GET /jobs/{job_id}/track-proposals/{run_id}` once the run
         *     has succeeded, and stored only through `.../track-proposals/accept`.
         *
         *     `mode` `detection_association` asks the connection's `detect` offer that answers
         *     in boxes, once per distinct asset, and links boxes of one class frame to frame by
         *     overlap, deterministically. Repeated bytes at two positions are two occurrences
         *     and two proposed boxes. A position the detector found nothing at is a gap, never
         *     filled in. The run stops before the first occurrence whose asset the job does not
         *     carry at `unannotated` (`stopped_at`, `stopped_progress`), so it never proposes
         *     over work somebody did or a model's unjudged labels.
         *
         *     **202.** Poll `GET /background-jobs/{id}` (the `Location` header) for
         *     `processed` / `total` in occurrences; `POST /background-jobs/{id}/cancel`
         *     stops it between occurrences, and a cancelled run proposes nothing.
         *
         *     Refused before anything runs: 422 `TRACKING_MODE_UNSUPPORTED` (`mask_propagation`),
         *     `INVALID_SEQUENCE_RANGE`, `SOURCE_NOT_SEQUENCE`, `UNSUPPORTED_MEDIA` (a point-cloud
         *     sequence), `UNSUPPORTED_TASK` (the model does not detect), `UNSUPPORTED_PROMPT`,
         *     `GEOMETRY_NOT_PRODUCED`; 404 `JOB_NOT_FOUND`, `SOURCE_NOT_FOUND`,
         *     `INFERENCE_CONNECTION_NOT_FOUND`; 409 `INFERENCE_CONNECTION_NOT_SET_UP`,
         *     `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`, `SCHEMA_HAS_NO_DETECTABLE_CLASS`.
         */
        post: operations["propose_tracks_job"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/track-proposals/accept": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Accept Track Proposals
         * @description Store selected proposed tracks as a person's acceptance: boxes, tracks and observations.
         *
         *     All or none. Each box is written as a reviewed model label naming the detector's
         *     exact revision, and the frame lands `annotated`; the track and one observation per
         *     occurrence are written in the same transaction. A track already stored counts in
         *     `already_accepted`. 422 `PROPOSAL_MISMATCH` for a track that is not, unchanged, one
         *     proposed against `origin`; 409 `PROPOSAL_STALE` when the pin, the connection's
         *     revision, an occurrence or an asset moved since; 409 `ASSET_NOT_WRITABLE` when a
         *     frame was settled since, `ASSET_NOT_JUDGED` when it is `pre_labeled`,
         *     `ANNOTATION_ALREADY_OBSERVED`, `TRACK_CLASS_MISMATCH`, and the write gate's
         *     `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`, `STALE_WRITE`; 422 `INVALID_ANNOTATION`,
         *     `LABEL_CLASS_NOT_IN_SCHEMA`, `SOURCE_NOT_SEQUENCE`.
         */
        post: operations["accept_track_proposals"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/track-proposals/{run_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Track Proposals
         * @description The tracks a succeeded tracking run of this job proposed. Nothing here is stored.
         *
         *     404 `BACKGROUND_JOB_NOT_FOUND` for a run that is not this job's tracking run;
         *     409 `TRACK_PROPOSALS_NOT_READY` while it is queued or running, once it failed or
         *     was cancelled, which proposes nothing, or when the MCP server that ran it inline
         *     ended without settling it.
         */
        get: operations["get_track_proposals"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/tracks": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Start Track
         * @description Start a track of the annotation's class on the occurrence's source, observing it there.
         *
         *     One write: every refusal is decided before anything is written, so a refused
         *     start leaves no track behind. The observation is judged as an observe is,
         *     and the class against the batch's pinned version. 404: `JOB_NOT_FOUND`,
         *     `FRAME_OCCURRENCE_NOT_FOUND`, `ANNOTATION_NOT_FOUND`. 409:
         *     `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`, `ASSET_NOT_IN_JOB` (rendered as a
         *     409 here), `ASSET_NOT_WRITABLE`, `ASSET_NOT_JUDGED`,
         *     `ANNOTATION_ALREADY_OBSERVED`. 422: `SOURCE_NOT_SEQUENCE`,
         *     `ANNOTATION_NOT_AT_OCCURRENCE`, `INVALID_ANNOTATION`, `INVALID_NAME`,
         *     `LABEL_CLASS_NOT_IN_SCHEMA`.
         */
        post: operations["start_track"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/tracks/{track_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Delete Track
         * @description Delete the track and its observations.
         *
         *     Every annotation it observed stays unless `with_annotations` is true, which
         *     deletes them too, in one transaction, by the rules of an annotation delete.
         *     No confirmation gate: like an annotation delete, the batch gate is the guard.
         *     404: `JOB_NOT_FOUND`, `TRACK_NOT_FOUND`. 409: `BATCH_NOT_IN_ANNOTATION`,
         *     `JOB_FINISHED`, `ASSET_NOT_IN_JOB` (rendered as a 409 here: act through the
         *     job holding the track's observations), `ASSET_NOT_WRITABLE`, `STALE_WRITE`.
         */
        delete: operations["delete_track"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/tracks/{track_id}/class": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        /**
         * Set Track Class
         * @description Give the track and every annotation it observes a new class.
         *
         *     The annotations are rewritten in one transaction with the track, against the
         *     batch's pinned version, which must declare the class, even for a track with
         *     no observation; the same class again changes nothing. The job must
         *     carry every observed asset at a writable progress. 404: `JOB_NOT_FOUND`,
         *     `TRACK_NOT_FOUND`. 409: `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`,
         *     `ASSET_NOT_IN_JOB` (rendered as a 409 here: act through the job holding the
         *     track's observations), `ASSET_NOT_WRITABLE`, `STALE_WRITE`. 422:
         *     `LABEL_CLASS_NOT_IN_SCHEMA`, `DISALLOWED_GEOMETRY`, `MISSING_REQUIRED_ATTRIBUTE`,
         *     `UNKNOWN_ATTRIBUTE`, `INVALID_ATTRIBUTE_VALUE`, `DUPLICATE_CLASSIFICATION_TAG`,
         *     `INVALID_ANNOTATION`, `INVALID_NAME`. 500: `WORKSPACE_CORRUPT`.
         */
        put: operations["set_track_class"];
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/tracks/{track_id}/merge": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Merge Tracks
         * @description Move every observation of `body.track_id` onto this track, and delete that one.
         *
         *     The tracks share a source, a class and a geometry type, and observe disjoint
         *     occurrences. This
         *     track keeps its own `external_id`, and takes the absorbed one's when it has
         *     none. 404: `JOB_NOT_FOUND`, `TRACK_NOT_FOUND`. 409: `BATCH_NOT_IN_ANNOTATION`,
         *     `JOB_FINISHED`, `ASSET_NOT_IN_JOB` (rendered as a 409 here: act through the
         *     job holding both tracks' observations), `ASSET_NOT_WRITABLE`,
         *     `TRACK_CLASS_MISMATCH`, `TRACK_GEOMETRY_MISMATCH`, `OCCURRENCE_ALREADY_OBSERVED`.
         *     422: `TRACK_MERGE_WITH_ITSELF`, `TRACK_SOURCE_MISMATCH`.
         */
        post: operations["merge_tracks"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/tracks/{track_id}/observations": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Observe Track
         * @description Record that the track is seen at an occurrence, as an annotation drawn there.
         *
         *     The annotation must sit on the occurrence's asset, carry the track's class
         *     and its geometry type, and be a 2D label on an image or a `cuboid_3d` on a
         *     scan, and that asset must not be `pre_labeled`: a model's output nobody has
         *     judged is not tracked. 404: `JOB_NOT_FOUND`, `TRACK_NOT_FOUND`,
         *     `FRAME_OCCURRENCE_NOT_FOUND`, `ANNOTATION_NOT_FOUND`. 409:
         *     `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`, `ASSET_NOT_IN_JOB` (rendered as a
         *     409 here: the job does not carry the occurrence's asset), `ASSET_NOT_WRITABLE`,
         *     `ASSET_NOT_JUDGED`, `TRACK_CLASS_MISMATCH`, `TRACK_GEOMETRY_MISMATCH`,
         *     `OCCURRENCE_ALREADY_OBSERVED`, `ANNOTATION_ALREADY_OBSERVED`. 422:
         *     `TRACK_SOURCE_MISMATCH`,
         *     `ANNOTATION_NOT_AT_OCCURRENCE`, `INVALID_ANNOTATION`.
         */
        post: operations["observe_track"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/tracks/{track_id}/observations/{occurrence_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        post?: never;
        /**
         * Unobserve Track
         * @description Remove the track's observation at an occurrence. The annotation stays.
         *
         *     404: `JOB_NOT_FOUND`, `TRACK_NOT_FOUND`, `OBSERVATION_NOT_FOUND`. 409:
         *     `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`, `ASSET_NOT_IN_JOB` (rendered as a
         *     409 here: another job carries the observed asset), `ASSET_NOT_WRITABLE`.
         */
        delete: operations["unobserve_track"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/tracks/{track_id}/split": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Split Track
         * @description Cut the track at an occurrence: it and every later observation move to a new track.
         *
         *     The new track has the same source and class and no `external_id`. Answers
         *     the shortened track as `kept` and the new one as `created`. 404:
         *     `JOB_NOT_FOUND`, `TRACK_NOT_FOUND`, `FRAME_OCCURRENCE_NOT_FOUND`. 409:
         *     `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`, `ASSET_NOT_IN_JOB` (rendered as a
         *     409 here: act through the job holding the track's observations),
         *     `ASSET_NOT_WRITABLE`, `TRACK_SPLIT_EMPTY`. 422: `TRACK_SOURCE_MISMATCH`.
         */
        post: operations["split_track"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/jobs/{job_id}/tracks/{track_id}/unobserve": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Unobserve Track Many
         * @description Remove the track's observations at several occurrences, all or none. The annotations stay.
         *
         *     Every occurrence is checked before any observation is removed, in one
         *     transaction: a refusal at any of them leaves the track as it was. A repeated
         *     occurrence counts once, and an empty list removes nothing. Answers the track.
         *     404: `JOB_NOT_FOUND`, `TRACK_NOT_FOUND`, `OBSERVATION_NOT_FOUND`. 409:
         *     `BATCH_NOT_IN_ANNOTATION`, `JOB_FINISHED`, `ASSET_NOT_IN_JOB` (rendered as a
         *     409 here: another job carries an observed asset), `ASSET_NOT_WRITABLE`.
         */
        post: operations["unobserve_track_many"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Projects
         * @description Every project in this workspace, in the order they were created, each with its digest.
         */
        get: operations["list_projects"];
        put?: never;
        /**
         * Create Project
         * @description Add a project and its empty dataset, both or neither.
         */
        post: operations["create_project"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Project
         * @description The project with that id.
         */
        get: operations["get_project"];
        put?: never;
        post?: never;
        /**
         * Delete Project
         * @description Remove a project and everything under it.
         *
         *     Metadata only: content blobs are shared and are never deleted. Without
         *     `confirm=true` this answers 409 `CONFIRMATION_REQUIRED` and destroys nothing.
         */
        delete: operations["delete_project"];
        options?: never;
        head?: never;
        /**
         * Update Project
         * @description Rename a project, change its description, or both.
         *
         *     An omitted or null field is left alone. A new name renames the project's
         *     dataset with it; a blank description clears it.
         */
        patch: operations["update_project"];
        trace?: never;
    };
    "/projects/{project_id}/assets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Project Assets
         * @description Every asset ingested into the project, most recently ingested first.
         *
         *     The third asset listing: the other two window a *batch* and the curated
         *     *trunk*, and neither answers "show me this project". A page asking for six
         *     sample tiles passes `limit=6` and reads `total` for the rest.
         *
         *     **Newest run first, and stable inside a run** — within one ingest the order
         *     is source, then file, then frame index, then id, so a clip's frames come back
         *     in order and a directory's stills in filename order. Two calls never
         *     disagree.
         *
         *     `source_id` narrows the listing to one source, in the same order, and
         *     `total` then counts that source — so a client filtering by source pages and
         *     counts exactly as it would the whole project. An unknown project is 404
         *     `PROJECT_NOT_FOUND`, and a source that is not this project's is 404
         *     `SOURCE_NOT_FOUND`, never an empty page.
         *
         *     `total` is every asset matched, never the size of this page.
         */
        get: operations["list_project_assets"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/assets/{asset_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Asset
         * @description One ingested item, by id.
         *
         *     An unknown project is 404 `PROJECT_NOT_FOUND` and an unknown asset is 404
         *     `ASSET_NOT_FOUND`. An asset belonging to a different project answers the
         *     second of those rather than 403, like every cross-scope reference here.
         *
         *     `content_hash` identifies the bytes and `thumbnail_hash` the cached preview,
         *     but neither is a URL — the two routes below are, and they take this asset's
         *     id.
         */
        get: operations["get_asset"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/assets/{asset_id}/batches": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Asset Batches
         * @description Every batch that carries this asset, oldest membership first.
         *
         *     **The membership edge walked backwards.** Every other read goes from a batch
         *     to its assets; this asks which rounds of work an asset has been through, and
         *     it is what a correction batch's lineage looks like from the asset's side —
         *     the original and its corrections, in the order they were cut.
         *
         *     A dedicated route rather than a field on `AssetOut`, and the reason is cost:
         *     a listing of fifty thousand assets would pay one join per row for a fact
         *     almost no reader of that listing wants. This is asked about one asset, by
         *     somebody looking at that asset.
         *
         *     An asset in no batch answers `{"items": [], "total": 0}` — the ordinary state
         *     of anything ingested without a target, and not a 404. The 404 here is for the
         *     asset or the project, which is resolved first: 404 `PROJECT_NOT_FOUND` or 404
         *     `ASSET_NOT_FOUND`. A batch deleted between that read and its progress is 404
         *     `BATCH_NOT_FOUND`, and asking again answers without it.
         */
        get: operations["list_asset_batches"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/assets/{asset_id}/calibration": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Asset Calibration
         * @description The asset's own calibration, and the one that applies to it.
         *
         *     `override` is the asset's own, null when it inherits; `effective` is the
         *     override when there is one, else its source's, null when neither is stated.
         *     An unknown project is 404 `PROJECT_NOT_FOUND` and an unknown asset 404
         *     `ASSET_NOT_FOUND`.
         */
        get: operations["get_asset_calibration"];
        /**
         * Set Asset Calibration
         * @description State this asset's own calibration, overriding its source's and replacing any override.
         *
         *     The only way a calibration reaches an imported asset, which has no source.
         *     One other than the calibration in effect for the asset (its override, else
         *     its source's) is refused with 409 `CALIBRATION_IN_USE` while the asset holds
         *     3D labels, which were drawn against it; stating the identical one again
         *     changes nothing. A point
         *     cloud, which has no camera, is 409 `CALIBRATION_NOT_APPLICABLE`.
         *     One measured at a size other than the asset's is 422
         *     `CALIBRATION_RESOLUTION_MISMATCH`; a rotation that is not a proper rotation,
         *     or a non-positive focal length, is 422 `VALIDATION_ERROR`. An unknown
         *     project is 404 `PROJECT_NOT_FOUND` and an unknown asset 404 `ASSET_NOT_FOUND`.
         */
        put: operations["set_asset_calibration"];
        post?: never;
        /**
         * Clear Asset Calibration
         * @description Remove the asset's override, so it inherits its source's again. None is a 204 too.
         *
         *     Refused with 409 `CALIBRATION_IN_USE` when the asset holds 3D labels and its
         *     source has no calibration to fall back to, or a different one, and with 422
         *     `CALIBRATION_RESOLUTION_MISMATCH` when the source's calibration was measured
         *     at a size other than the asset's. An unknown project is 404
         *     `PROJECT_NOT_FOUND` and an unknown asset 404 `ASSET_NOT_FOUND`.
         */
        delete: operations["clear_asset_calibration"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/assets/{asset_id}/content": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Asset Content
         * @description The asset's own bytes, streamed.
         *
         *     The original that was ingested, not a re-encode — for a video frame that is
         *     the JPEG the materializer wrote, which is the picture an annotator drew on and the
         *     picture an exporter ships.
         *
         *     `Content-Type` comes from what the ingest actually probed. An asset written
         *     before the pipeline recorded a format is served as
         *     `application/octet-stream`, because inventing one would be worse than
         *     admitting it. A point-cloud scan is served as `application/octet-stream`
         *     too, the PCD or PLY file as ingested: neither has a registered media type,
         *     and the asset's `point_cloud.format` says which it is.
         *
         *     Cached forever and never revalidated: identity is content, so these bytes
         *     cannot change. The `ETag` is the content hash.
         *
         *     An unknown project or asset is 404 — `PROJECT_NOT_FOUND` and
         *     `ASSET_NOT_FOUND` — and those are the only two. 404 `WORKSPACE_CORRUPT` is
         *     not among the answers: a recorded hash with no blob behind it is a guarantee
         *     failing, and is 500.
         */
        get: operations["get_asset_content"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/assets/{asset_id}/depth": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Asset Depth
         * @description The descriptor of the asset's depth map.
         *
         *     None is 404 `DEPTH_NOT_FOUND`; an unknown project 404 `PROJECT_NOT_FOUND`, an
         *     unknown asset 404 `ASSET_NOT_FOUND`.
         */
        get: operations["get_asset_depth"];
        /**
         * Set Asset Depth
         * @description Attach the asset's depth map, replacing any it carried.
         *
         *     Its `origin` is `measured` when `measured` is true, else `imported`; a
         *     supplied map is never recorded as `estimated`.
         *
         *     Non-finite pixels are invalid; zero or negative is 422 `DEPTH_MAP_INVALID`,
         *     another size 422 `DEPTH_RESOLUTION_MISMATCH`, a scan 409
         *     `DEPTH_NOT_APPLICABLE`, a `source` over 200 characters 422 `INVALID_NAME`. A
         *     `ray` map is converted to z-depth with the asset's calibration: 409
         *     `CALIBRATION_MISSING` without one, 422 `CALIBRATION_RESOLUTION_MISMATCH` when
         *     it was measured at another size. Each conversion is listed in `losses`.
         */
        put: operations["set_asset_depth"];
        post?: never;
        /**
         * Clear Asset Depth
         * @description Remove the asset's depth map. None is a 204 too; a release keeps the copy it froze.
         */
        delete: operations["clear_asset_depth"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/assets/{asset_id}/depth/data": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Asset Depth Data
         * @description The depth map's samples as VSDEPTH1: magic, u32 width and height, f32 metres row-major.
         *
         *     The `ETag` is the content hash; a matching `If-None-Match` is 304.
         */
        get: operations["get_asset_depth_data"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/assets/{asset_id}/depth/estimate": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Estimate Asset Depth
         * @description Attach the depth a model estimates for the asset, recorded with `origin` `estimated`.
         *
         *     The connection must be offered `depth`. The map's
         *     `source` is `<model_id>@<revision>`: an estimate, not a measurement. It
         *     replaces an estimate; over a measured or imported map it is 409
         *     `DEPTH_WOULD_REPLACE_SUPPLIED` unless `replace_supplied` is true. An image with
         *     no pixel size is 409 `DEPTH_NOT_APPLICABLE`, a connection without its weights 409
         *     `INFERENCE_CONNECTION_NOT_SET_UP`.
         */
        post: operations["estimate_asset_depth"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/assets/{asset_id}/embeddings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Asset Embeddings
         * @description The vectors the asset carries, oldest first, and whether each is still current.
         *
         *     A vector is current when its key is the one its asset or annotation would get now under
         *     the curated model and the region rule given here; a moved box, a changed image or
         *     another rule leaves it stale. A stale vector stays stored. Reads no weights. An unknown
         *     project or asset is `PROJECT_NOT_FOUND` or `ASSET_NOT_FOUND`.
         */
        get: operations["list_asset_embeddings"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/assets/{asset_id}/occurrences": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Asset Occurrences
         * @description Every frame occurrence of this asset, across every sequence source it sits in.
         *
         *     Identical bytes imported into two sequences are one asset at occurrences of
         *     both, and each source keeps its own tracks. Ordered by source registration,
         *     then position. An asset no sequence holds answers `{"items": [], "total": 0}`.
         *     An unknown project is 404 `PROJECT_NOT_FOUND` and an unknown asset 404
         *     `ASSET_NOT_FOUND`.
         */
        get: operations["list_asset_occurrences"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/assets/{asset_id}/points": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Asset Points
         * @description A point-cloud scan thinned to at most `max_points`, as a compact binary buffer.
         *
         *     Every `ceil(n / max_points)`-th of the scan's `n` finite points, in file
         *     order, so one asset and one budget always answer the same bytes. Little-endian
         *     throughout: a 16-byte header (the magic `VSPC`, then u32 version `1`, u32
         *     count and u32 flags, bit 0 intensity, bit 1 rgb, bit 2 origin), then f64
         *     origin `x, y, z` if flagged, then f32 `x, y, z` per point relative to that
         *     origin, then f32 intensity per point if flagged, then u8 `r, g, b` per point
         *     if flagged. A point is the origin plus its position; without bit 2 the origin
         *     is zero. An axis whose median point lies 8192 or more from zero is offset by
         *     that median rounded to a whole unit, so float32 keeps a georeferenced scan's
         *     precision. The scan's full count and bounds are the asset's `point_cloud`.
         *
         *     `max_points` defaults to 500000; outside 1000 to 2000000 it is 422
         *     `VALIDATION_ERROR`, never clamped. An image asset is 404 `ASSET_NOT_FOUND`,
         *     as is an unknown asset; an unknown project is 404 `PROJECT_NOT_FOUND`. A
         *     stored scan this installation can no longer read is 422 `UNSUPPORTED_MEDIA`
         *     or `CORRUPT_MEDIA`.
         *
         *     Sent `Cache-Control: private, no-cache` with an `ETag` naming the scan's
         *     content hash, the budget and this build, and a request whose `If-None-Match`
         *     names it is answered 304 with no body, before the scan is read.
         */
        get: operations["get_asset_points"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/assets/{asset_id}/thumbnail": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Asset Thumbnail
         * @description The asset's cached preview, streamed. Always JPEG.
         *
         *     A preview is a cache, so this reads one and never renders one. An asset with
         *     no preview is 404 `THUMBNAIL_NOT_CACHED` — which has three causes with one
         *     remedy: the asset predates the cache, its bytes would not render, or no run
         *     has reached it yet. `POST /projects/{project_id}/thumbnail-backfill-jobs`
         *     fills what it can. The other two 404s are the
         *     ordinary ones, resolved before the cache is consulted: 404 `PROJECT_NOT_FOUND`
         *     and 404 `ASSET_NOT_FOUND`, which say the thing itself is not here rather than
         *     that its preview is missing.
         *
         *     An image's preview is cached the same way `content` is, and for the same
         *     reason. A scan's is drawn from above in its source's frame, which can be
         *     declared again, so it is sent `Cache-Control: private, no-cache` and a
         *     request whose `If-None-Match` names the current `ETag` is answered 304 with
         *     no body. The `ETag` is the thumbnail hash, which is a cache key and not an
         *     identity: two machines may hold different preview bytes for one image, so
         *     never compare these across workspaces.
         */
        get: operations["get_asset_thumbnail"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/batches": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Batches
         * @description Every batch of that project, in the order they were created.
         */
        get: operations["list_batches"];
        put?: never;
        /**
         * Create Batch
         * @description Start a draft batch over a chosen set of the project's assets.
         *
         *     **A batch is still born from an ingest in the ordinary case**, and this does
         *     not change that: an ingest run puts what it gathered into one, which is where
         *     almost every batch comes from. What had no surface at all was curating one
         *     out of an arbitrary subset — the shape a correction batch is, and the shape
         *     anybody re-cutting work by hand needs.
         *
         *     The batch is a `draft`, so its membership stays editable and approval is what
         *     freezes it and pins the schema. `asset_ids` may be empty: a batch nobody has
         *     filled yet is a legitimate intermediate state, and approving one is what
         *     `EmptyBatch` refuses.
         */
        post: operations["create_batch"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/batches/pre-label": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Pre Label Project Batches
         * @description Ask a model to label every untouched asset across this project's open batches.
         *
         *     **One row per open job of each selected batch, and the job is the unit.**
         *     This launch fans out over the project's batches that are open for
         *     annotation — every one of them, or exactly the `batch_ids` named — and
         *     within each over the jobs still open, queueing for each the same
         *     `annotation.pre_label` row `POST /jobs/{job_id}/pre-label` queues, or
         *     joining the one already queued or running for that job (`joined`). A
         *     finished job is passed over, so a selected batch whose every job is
         *     complete contributes no row. Each row is polled, cancelled and remembered
         *     per job, exactly as a single-job launch is: `GET /background-jobs/{id}`
         *     for progress counted in that job's assets, `JobOut.pre_label_run`
         *     afterwards. Nothing here reports one total across jobs, because nothing
         *     here is one run.
         *
         *     **Refused whole, up front, and no refusal creates a row.** The connection
         *     is checked first, as the single-batch launch checks it: an unknown
         *     connection is 404 `INFERENCE_CONNECTION_NOT_FOUND`, one not set up yet is
         *     409 `INFERENCE_CONNECTION_NOT_SET_UP`, a model that answers places rather
         *     than words is 422 `UNSUPPORTED_PROMPT`, a `task` it has no offer for is 422
         *     `UNSUPPORTED_TASK`, as is a `label_policy` of `single_label` for a run that
         *     does not only classify, and a `geometries` naming a shape
         *     the model does not produce is 422 `GEOMETRY_NOT_PRODUCED`; a `class_minimum_confidence` value
         *     outside [0, 1] is 422 `INVALID_CONFIDENCE_FLOOR` before any of these. Then the
         *     selection: an unknown project is 404 `PROJECT_NOT_FOUND`; a named batch
         *     outside this project is 404 `BATCH_NOT_FOUND`; a named batch not
         *     `in_annotation`, a project with no open batch at all, or an empty
         *     `batch_ids`, is 409 `BATCH_NOT_IN_ANNOTATION`; any selected batch whose
         *     pinned schema has no class the selected shapes can be written as is 409
         *     `SCHEMA_HAS_NO_DETECTABLE_CLASS`, and the message names the batch so the
         *     caller can leave it out by name and ask again; a class named in `class_minimum_confidence` is
         *     then checked against each selected job's pinned schema, as for one batch, and one batch lacking
         *     it refuses the whole launch; a selected job with a live run asked
         *     differently is 409 `PRE_LABEL_RUN_CONFLICT`, while an equivalent live run is joined.
         *
         *     **One refusal can come after rows were written**: a differently asked run
         *     another caller starts on a later job while this launch is queueing (409
         *     `PRE_LABEL_RUN_CONFLICT`), or a job whose live run kept changing (503
         *     `WORKSPACE_BUSY`). The rows already queued or joined stay live, and
         *     `detail.launched` lists each — `batch_id`, `annotation_job_id`, the row's
         *     `job_id` and `joined` — so the caller is told of every one.
         *
         *     What each run writes, passes over and counts is the single-batch launch's
         *     contract, `geometries` included; read `POST /batches/{batch_id}/pre-label`.
         */
        post: operations["pre_label_project_batches"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/curation-views": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Curation Views
         * @description Every view of the project, oldest first.
         */
        get: operations["list_curation_views"];
        put?: never;
        /**
         * Create Curation View
         * @description Store a view under a name; `mode=frozen` computes and freezes its result now.
         *
         *     The spec is stored with every default written out. Refusals and each kind's
         *     parameters: `docs/content/curation.md`.
         */
        post: operations["create_curation_view"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/curation-views/{name}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Curation View
         * @description A revision, its evidence against the workspace now, and a page of its items. Read-only.
         *
         *     Never recomputes: missing or stale evidence is reported, not refreshed.
         */
        get: operations["get_curation_view"];
        /**
         * Revise Curation View
         * @description Add a revision with a new spec; earlier revisions are kept unchanged.
         */
        put: operations["revise_curation_view"];
        post?: never;
        /**
         * Delete Curation View
         * @description Remove the view, its revisions and their items, and nothing a view names.
         */
        delete: operations["delete_curation_view"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/curation-views/{name}/freeze": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Freeze Curation View
         * @description Compute the newest spec and store its ordered result as a frozen revision.
         */
        post: operations["freeze_curation_view"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/curation-views/{name}/item-status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Set Curation Item Status
         * @description Record one item's review status. Bookkeeping on the view only: nothing else changes.
         */
        post: operations["set_curation_item_status"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/curation-views/{name}/run": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Run Curation View
         * @description Compute the newest spec again and store the result as a new revision.
         *
         *     A view whose newest revision is frozen is refused: freeze it instead.
         */
        post: operations["run_curation_view"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/dataset": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Project Dataset
         * @description The project's dataset.
         *
         *     Singular, and there is never a second one: the dataset is created with the
         *     project and its name moves with it. This is the route that turns a project id
         *     into the dataset id everything under `/datasets` needs.
         */
        get: operations["get_project_dataset"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/embeddings/assets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Embed Assets
         * @description Embed each whole image named with SigLIP 2, storing a vector beside each asset.
         *
         *     A vector already stored under the same content, model and preprocessing is reused,
         *     never recomputed. Refused with `PROJECT_NOT_FOUND` or `ASSET_NOT_FOUND` for one that is
         *     not there, `UNSUPPORTED_MEDIA` for an asset that is not an image, and `EMBEDDING_INVALID`
         *     for no asset, more than 10,000 or a vector the model got wrong, and `CORRUPT_MEDIA` for an
         *     image that cannot be decoded. A failure part way can leave the vectors of earlier groups
         *     stored. The service also knows
         *     `ANNOTATION_NOT_FOUND` and `ANNOTATION_NOT_AT_OCCURRENCE`, which a request that names
         *     only assets never raises. The weights must already be in the Hugging Face cache:
         *     otherwise `INFERENCE_CONNECTION_NOT_SET_UP`.
         */
        post: operations["embed_assets"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/embeddings/near-duplicates": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Find Near Duplicates
         * @description Exact duplicates by content digest, and near duplicates by stored embedding.
         *
         *     Compares the current vectors of the curated model already stored; no model runs and
         *     nothing is deleted, merged or written. Each vector retrieves its `candidates` nearest
         *     and the pairs at least `threshold` form groups in which every pair clears it; a pair
         *     across groups is a bridge, and marks both groups `chained`. A region comparison over a
         *     release, or more than 1,000 vectors, is `EMBEDDING_INVALID`; an unknown project or
         *     release is `PROJECT_NOT_FOUND` or `RELEASE_NOT_FOUND`. The service also knows
         *     `DATASET_NOT_FOUND` and `ANALYTICS_SCOPE_UNSUPPORTED`, which a request here never raises.
         *     See `docs/content/quality.md#near-duplicates`.
         */
        post: operations["find_near_duplicates"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/embeddings/regions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Embed Confirmed Regions
         * @description Embed every 2D region of the confirmed images of a batch, or of images named.
         *
         *     A region is embedded only when a person has confirmed its asset; the regions of other
         *     assets are left out and not reported. A region with no pixels to crop is reported
         *     `excluded` with reason `no_pixels`. Name `batch_id` or `asset_ids`, not both: both or
         *     neither, an empty `asset_ids` or more than 10,000 regions is `EMBEDDING_INVALID`, and an
         *     image that cannot be decoded `CORRUPT_MEDIA`; a failure part way can leave the vectors of
         *     earlier groups stored. Refused with `PROJECT_NOT_FOUND`, `BATCH_NOT_FOUND` or
         *     `ASSET_NOT_FOUND` for one that is not there. The weights must already be in the Hugging
         *     Face cache: otherwise `INFERENCE_CONNECTION_NOT_SET_UP`.
         */
        post: operations["embed_confirmed_regions"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/embeddings/search": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Search Similar
         * @description The dataset images, or regions, nearest one already embedded asset or region, or a text.
         *
         *     The subject's own current vector under the curated model is the query; nothing is uploaded
         *     or written, and for an asset or region subject no model runs. A `text` query runs the
         *     curated SigLIP 2 text tower, which encodes it once, never stored, into the same space and
         *     ranks `kind` vectors: English, at most 300 characters and 64 tokens, no prompt template. An
         *     asset searches asset vectors and a region searches region vectors. Candidates are the
         *     dataset's trunk, or a release's images with `release_id`; `filters` and `exclude_self`
         *     narrow them before they are ranked by cosine, best first, ties by asset, annotation,
         *     occurrence and key. Pages run to rank 1,000. A subject with no current vector is
         *     `EMBEDDING_NOT_FOUND`; a region search over a release, a split filter with no folds, a
         *     subject naming both or neither, a text beside either, or `kind` without text is
         *     `EMBEDDING_INVALID`; a blank, over-long, control or invisible-character text is
         *     `TEXT_QUERY_INVALID`; an encoder that is not the stored vectors' admitted pair is
         *     `TEXT_ENCODER_UNSUPPORTED`, and uncached weights `INFERENCE_CONNECTION_NOT_SET_UP`; an
         *     unknown project, asset, annotation or release is `PROJECT_NOT_FOUND`, `ASSET_NOT_FOUND`,
         *     `ANNOTATION_NOT_FOUND` or `RELEASE_NOT_FOUND`; a cursor of another search is
         *     `ANALYTICS_TOKEN_INVALID`, and one issued before a vector or label changed
         *     `ANALYTICS_SELECTION_STALE`. The service also knows `DATASET_NOT_FOUND` and
         *     `ANALYTICS_SCOPE_UNSUPPORTED`, which a request here, scoped to its project's own dataset or
         *     a release, never raises. See `docs/content/quality.md#similarity-search`.
         */
        post: operations["search_similar"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/preprocessing-preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Preview Preprocessing
         * @description Render one asset through a spec, the way an export would write it.
         *
         *     The same kernel path as an export, over the one asset as if it were in the
         *     train fold, so every variant the spec declares can be seen whether or not a
         *     release exists. The image is capped to 512 pixels on its longer side, with
         *     the annotations scaled to match, and comes back base64-encoded beside its
         *     `media_type`. Never cached: the spec is the request's own. With `showcase`
         *     true the variant's draws are fixed at each step's declared strength, so
         *     the picture shows what a step does rather than one seeded draw of it.
         *
         *     An unknown project is 404 `PROJECT_NOT_FOUND` and an asset outside it 404
         *     `ASSET_NOT_FOUND`. A step that cannot transform a geometry the asset carries
         *     is 409 `PREPROCESSING_STEP_UNSUPPORTED_GEOMETRY`, and a step needing a source
         *     size the asset never recorded, or an asset whose bytes are gone, is 409
         *     `EXPORT_SOURCE_UNREADABLE`; a `mosaic` variant is 422
         *     `AUGMENTATION_PREVIEW_UNSUPPORTED`. `target` narrows the labels as an export to it
         *     does; an unknown one is 404 `EXPORT_TARGET_NOT_FOUND`, and one two installed
         *     formats declare 500 `EXPORT_TARGET_CONFLICT`. A rendered image in
         *     an encoding this server cannot name is 422 `UNSUPPORTED_MEDIA`, and a step
         *     kind no installed driver applies is 500 `PREPROCESSING_DRIVER_NOT_FOUND`. An
         *     asset carrying a 3D label with no calibration is 409 `CALIBRATION_MISSING`,
         *     and one whose calibration was measured at another size is 422
         *     `CALIBRATION_RESOLUTION_MISMATCH`.
         */
        post: operations["preview_preprocessing"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/preprocessing-recipes": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Preprocessing Recipes
         * @description Every recipe of the project, oldest first. An unknown project is 404 `PROJECT_NOT_FOUND`.
         *
         *     Each row's `used_by` is read from the queue once for the whole page, not per row.
         */
        get: operations["list_preprocessing_recipes"];
        put?: never;
        /**
         * Create Preprocessing Recipe
         * @description Store a new recipe under a name.
         *
         *     A recipe binds at export time, by name, and the export keeps the spec by
         *     value. An unknown project is 404 `PROJECT_NOT_FOUND`; a name the project
         *     already uses is 409 `PREPROCESSING_RECIPE_NAME_TAKEN`; a name that is not a
         *     slug is 422 `INVALID_NAME`, and a spec that breaks the recipe grammar is a
         *     422 `VALIDATION_ERROR` naming the rule.
         */
        post: operations["create_preprocessing_recipe"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/preprocessing-recipes/{name}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Preprocessing Recipe
         * @description The recipe under that name.
         *
         *     An unknown project is 404 `PROJECT_NOT_FOUND` and an unknown name 404
         *     `PREPROCESSING_RECIPE_NOT_FOUND`.
         */
        get: operations["get_preprocessing_recipe"];
        /**
         * Update Preprocessing Recipe
         * @description Replace the recipe whole, and rename it when the body's `name` differs.
         *
         *     Whole-value: the spec is one value with cross-field rules, so there is no
         *     field-at-a-time edit. Nothing downstream depends on the stored value — an
         *     export keeps its own copy — so no revision is asked for. An unknown project
         *     is 404 `PROJECT_NOT_FOUND`, an unknown name 404
         *     `PREPROCESSING_RECIPE_NOT_FOUND`; a rename onto a name the project already
         *     uses is 409 `PREPROCESSING_RECIPE_NAME_TAKEN`, and a new name that is not
         *     a slug is 422 `INVALID_NAME`.
         */
        put: operations["update_preprocessing_recipe"];
        post?: never;
        /**
         * Delete Preprocessing Recipe
         * @description Remove the recipe.
         *
         *     No confirmation: every export that used it kept its own copy, so nothing
         *     that exists is lost. An unknown project is 404 `PROJECT_NOT_FOUND` and an
         *     unknown name 404 `PREPROCESSING_RECIPE_NOT_FOUND`.
         */
        delete: operations["delete_preprocessing_recipe"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/progress": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Project Progress
         * @description How many of the project's assets sit in each annotation state, across every batch.
         *
         *     The project-wide sibling of `GET /jobs/{job_id}/progress`; `unannotated` is
         *     what is left to do. Every state is a field, including the ones nobody is in,
         *     and a project with no batches reports zeros. An unknown project is 404
         *     `PROJECT_NOT_FOUND`.
         */
        get: operations["get_project_progress"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/schema": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Active Schema
         * @description The version in force: the highest one.
         *
         *     A project that has no schema yet answers 404 `SCHEMA_NOT_FOUND`, which is a
         *     different code from the 404 `PROJECT_NOT_FOUND` an unknown project gets.
         *     Same status, two situations.
         */
        get: operations["get_active_schema"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/schema/blocking-assets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * List Blocking Assets
         * @description The frames behind `POST /preview`'s `blockers`, so a client can reach them.
         *
         *     `preview` answers *how many* annotations block this proposal and under which
         *     classes; this answers *which frames carry them*, from the same walk, so a
         *     count and a listing of one narrowing cannot disagree.
         *
         *     **The proposal is the whole class list, not a filter.** Which `(class, shape)`
         *     pairs are guarded is derived here from the diff, exactly as `preview` derives
         *     them — a client sending its own pairs could send a set the guard does not
         *     match, which is the disagreement this route exists to prevent.
         *
         *     Each item names the frame, how many of *its* annotations the change would
         *     orphan, which blocking classes they carry, and every batch holding it.
         *     `batch_ids` is a list because an asset put in a batch and later in a
         *     correction of it is in both. A frame blocking under two classes is one item,
         *     so `total` is not the sum of `preview`'s per-class `assets`.
         *
         *     `total` is every blocking frame, never the size of this page; an offset past
         *     the end is an empty list and a 200. An additive proposal blocks on nothing
         *     and answers an empty page.
         *
         *     **The order is insertion order** — the order the assets were first recorded,
         *     which nothing here re-sorts. It is stable across calls, which is what makes
         *     paging with `offset` safe; it is not the order any other asset listing
         *     publishes.
         *
         *     A POST for `preview`'s reason: a class list does not belong in a query
         *     string. It is still a read — nothing is written, nothing is locked — and
         *     `description` and `provenance` are accepted and ignored, so a client
         *     previews, lists and publishes the identical document.
         *
         *     An unknown project is 404 `PROJECT_NOT_FOUND`.
         */
        post: operations["list_blocking_assets"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/schema/compare": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Compare Schema Versions
         * @description What one version did to another: the kernel's own classification.
         *
         *     A route rather than arithmetic a client could do for itself, because the rule
         *     is not obvious and there is exactly one correct spelling of it. Adding an
         *     *optional* attribute is additive while adding a *required* one is not;
         *     widening a `select` is additive and narrowing it is not; a rename reads as one
         *     removal plus one addition, because `Annotation.label_class` is matched by
         *     exact string too. A second implementation of that in a client would be free to
         *     drift from the one the API then enforces.
         *
         *     `is_destructive` and `destructive_classes` are the verdict, and they are what
         *     to branch on — a client re-deriving them from `changes` is re-implementing the
         *     thing this endpoint exists to avoid. Destructive here means "an annotation
         *     that was valid under `from` may not be valid under `to`", which is what
         *     decides whether applying or re-pinning needs `allow_destructive=true`.
         *
         *     Comparing a version with itself is an empty, non-destructive diff. Order
         *     matters: `from=1&to=2` and `from=2&to=1` are different questions, and the
         *     second is how you ask what going *back* would cost.
         *
         *     Either version missing is 404 `SCHEMA_NOT_FOUND`; an unknown project is 404
         *     `PROJECT_NOT_FOUND`. Same status, two situations, told apart by `code`.
         */
        get: operations["compare_schema_versions"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/schema/drafts/{kind}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Schema Draft
         * @description The schema version this project is still writing, of that kind.
         *
         *     A project holds at most one draft per kind and they are shared: there are no
         *     per-user drafts, because the workspace has no users — a credential is not a
         *     person. `curated` is the one a schema editor writes; `annotation` is the one
         *     that accumulates while somebody is labeling and needs a class.
         *
         *     404 `SCHEMA_DRAFT_NOT_FOUND` means nobody has started one, which is the
         *     ordinary state of most projects. It is deliberately not the same refusal as
         *     an unknown project, which is 404 `PROJECT_NOT_FOUND`: the codes are what tell
         *     "there is nothing written yet" from "there is no such project".
         */
        get: operations["get_schema_draft"];
        /**
         * Save Schema Draft
         * @description Write the whole draft, creating it if there is none.
         *
         *     The body is the entire draft; there is no partial edit, for the reason there
         *     is none of a version. Classes here are **not** validated as a contract would
         *     be: a class with no name and no geometry is stored exactly as sent, which is
         *     what lets somebody put the work down mid-sentence.
         *
         *     `revision` is the revision this write was decided against, and omitting it
         *     asks to create. Either one refused answers 409 `STALE_WRITE`, which means
         *     somebody else wrote the draft first and this write was judged against an
         *     answer that had expired. Read it again and resubmit — nothing is merged, and
         *     nothing is overwritten.
         *
         *     `based_on`, unlike `classes` and `note`, is **kept** when the field is
         *     omitted, so a write that does not mention it cannot erase the signal that
         *     the draft is behind the active version. Sending it as `null` records that
         *     the draft was seeded from no version.
         *
         *     The response carries the new `revision`, which is what the next write and the
         *     publish must name.
         */
        put: operations["save_schema_draft"];
        post?: never;
        /**
         * Discard Schema Draft
         * @description Throw the draft away.
         *
         *     Unconditional and revisionless, unlike every other write here: discarding is
         *     what somebody does having decided the work is not wanted, and making them
         *     read it first would be a round trip whose only purpose is to delete what it
         *     fetched. Discarding a draft that is not there is a 204 as well — the state
         *     afterwards is the state that was asked for.
         */
        delete: operations["discard_schema_draft"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/schema/drafts/{kind}/publish": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Publish Schema Draft
         * @description Turn the draft into the next schema version, and clear it.
         *
         *     The classes are the draft's, so nothing is sent here but the revision — which
         *     is what makes it impossible to publish something other than what the draft
         *     holds. The draft's note becomes the version's commit message and its kind
         *     becomes the version's `provenance`.
         *
         *     Every refusal `POST /versions` can give, this can give, for the same reasons
         *     and with the same overrides: 409 `DESTRUCTIVE_SCHEMA_CHANGE` until
         *     `allow_destructive=true`, and 409 `SCHEMA_CHANGE_WOULD_ORPHAN` with no
         *     override at all. One more is its own: 422 `INVALID_SCHEMA` when a class in
         *     the draft is not finished — a blank name, no geometry, a select with no
         *     options — naming it by position, `classes.3`. A draft is allowed to hold
         *     those; a version is not.
         *
         *     409 `STALE_WRITE` means the draft moved since `revision` was read, and no
         *     version was created. 409 `SCHEMA_VERSION_CONFLICT` means something else
         *     published while this call was deciding the next version number; that one is
         *     worth resending unchanged, since the retry re-reads the maximum.
         *
         *     The draft is gone afterwards even when nothing was written: publishing the
         *     contract already in force answers with the version already in force, and the
         *     draft that proposed it has nothing left to say.
         */
        post: operations["publish_schema_draft"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/schema/preview": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Preview Schema Change
         * @description Say what publishing these classes would do, without publishing anything.
         *
         *     Writes nothing, and answers both gates at once. `diff` is the classification
         *     `GET /compare` returns — whether this narrows the contract, and over which
         *     classes — so `diff.is_destructive` decides whether the publish needs
         *     `allow_destructive=true`.
         *
         *     **`is_refused` is the answer no flag changes.** True means annotations already
         *     exist under a class this proposal drops, so `POST /versions` answers 409
         *     `SCHEMA_CHANGE_WOULD_ORPHAN` however it is called, and `blockers` names each
         *     such class with how many annotations and how many assets carry it. That is the
         *     **same structure** the refusal itself puts in `detail`, so one renderer serves
         *     the warning and the refusal. Retrying with `allow_destructive=true` against a
         *     refused preview is the loop `code` exists to prevent.
         *
         *     A POST because the proposal is the whole class list and a class list does not
         *     belong in a query string. It is still a read: nothing is written, nothing is
         *     locked, and nothing is reserved. Somebody can label a class between this call
         *     and the publish, in which case the publish refuses and **that** refusal is the
         *     authoritative one — this removes the round trip that was doomed before it was
         *     sent, not the need to handle being refused.
         *
         *     The body is the same shape `POST /versions` takes, so a client previews and
         *     publishes the identical document. `description` and `provenance` are accepted
         *     and ignored: neither enters a diff, and requiring a client to strip them would
         *     make the two calls differ for no reason.
         */
        post: operations["preview_schema_change"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/schema/versions": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Schema Versions
         * @description Every version, oldest first. An empty page is the ordinary starting state.
         */
        get: operations["list_schema_versions"];
        put?: never;
        /**
         * Create Schema Version
         * @description Append the next version of the project's schema, and catch the open batches up.
         *
         *     The body is the whole proposed version; versions are never edited in place.
         *
         *     **A version that only widens the contract moves every open batch onto it**,
         *     in the same transaction, and `advanced_batches` names the ones that moved. A
         *     wider contract cannot invalidate a label already drawn, so nothing is at risk
         *     — which is exactly why a narrowing version moves nothing, `allow_destructive`
         *     or not. A batch is *open* if it is `approved` or `in_annotation`; a draft has
         *     no pin yet and takes the active version at approval, and a completed batch's
         *     pin is the record of what its work was judged against.
         *
         *     `advanced_batches` is empty when nothing followed, which is ordinary. A client
         *     that renders "published" without it cannot tell a version that moved two
         *     batches from one that moved none.
         *
         *     **Sending the classes that are already in force writes nothing.** The answer
         *     is the version that was already active, and it is not an error: the version
         *     a client holds afterwards is the one in force either way, which is the only
         *     thing it asked for. Identical means the classes match exactly — names,
         *     geometries, colours, attributes and order — so a colour change is a change
         *     and does publish a version.
         *
         *     `description` is this version's commit message — written once, here, and
         *     never afterwards, because a version is immutable and there is no route that
         *     edits one. Blank is legal and comes back as null. `created_at` is stamped by
         *     the server, so it is a response field and not a request one.
         *
         *     `provenance` says which kind of work is publishing: `curated` for a version
         *     authored in a schema editor, `annotation` for one that fell out of adding a
         *     class while labeling. It is stored exactly as sent and never inferred, so a
         *     client with no opinion omits it and the version records null — which readers
         *     group with `curated`. It gates nothing and changes no behaviour; it exists so
         *     a version history can separate the milestones from the runs.
         *
         *     Removing a class or an attribute answers 409 `DESTRUCTIVE_SCHEMA_CHANGE`
         *     until `allow_destructive=true` says so deliberately. If annotations already
         *     exist under an affected class it answers 409 `SCHEMA_CHANGE_WOULD_ORPHAN`
         *     instead, and **no flag overrides that one** — which is why a client branches
         *     on `code` and not on the status.
         *
         *     The third 409 is the one that *is* worth an immediate retry: two writers
         *     racing for the same next version number is `SCHEMA_VERSION_CONFLICT`, and
         *     resending the identical request re-reads the maximum and lands on the one
         *     after it. No flag is involved, and none is needed.
         */
        post: operations["create_schema_version"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/schema/versions/{version}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Schema Version
         * @description One version of a project's schema.
         */
        get: operations["get_schema_version"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/sources": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Sources
         * @description Every source of that project, in registration order.
         */
        get: operations["list_sources"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/sources/images": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Register Image Source
         * @description Offer a project a folder of stills.
         *
         *     The parts are staged as one directory and that directory becomes the source.
         *     Uploading the same files again returns the **same** source rather than a
         *     second one: staging is content-addressed, so identical bytes under identical
         *     filenames land on the same path, and registration is idempotent on that path.
         *
         *     Nothing is decoded here — what the files turn out to be is read at ingest,
         *     and a file that is not an image is reported there rather than refused now.
         *
         *     `name` exists because the staged path's basename is a digest; a blank one is
         *     422 `INVALID_NAME`, refused by the kernel's own `InvalidName` — the domain
         *     already refuses with a mapped error, so no wire validator restates it. One
         *     longer than 255 characters is 422 `VALIDATION_ERROR`, a bound the domain
         *     does not have.
         *
         *     A body over 16 GiB, or a part over 4 GiB, is 413 `UPLOAD_TOO_LARGE`, and
         *     nothing is staged. A body sent without a `Content-Length` is counted as it
         *     arrives and refused once it passes the cap, not read to its end first.
         */
        post: operations["register_image_source"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/sources/point-clouds": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Register Point Cloud Source
         * @description Offer a project a folder of point-cloud scans, declaring the frame they are written in.
         *
         *     Staged and deduplicated exactly as `POST /projects/{project_id}/sources/images`
         *     is: the same files uploaded again return the **same** source. Nothing is
         *     parsed here — each file's format is read from its header at ingest, and a
         *     file that is not a PCD or PLY scan is reported there rather than refused now.
         *
         *     Uploading the same files with another `frame` replaces the declaration,
         *     unless a scan of the source already holds a 3D label: that is 409
         *     `CALIBRATION_IN_USE`, because the label would be re-read in other axes.
         *
         *     A missing `frame`, or one that is not `lidar_flu`, `camera_rdf` or
         *     `lidar_rfu`, is 422 `VALIDATION_ERROR`, as is a `name` longer than 255 characters; a blank
         *     `name` is 422 `INVALID_NAME`. An unknown project is 404 `PROJECT_NOT_FOUND`. An
         *     upload over the size caps is 413 `UPLOAD_TOO_LARGE`, as it is for images.
         */
        post: operations["register_point_cloud_source"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/stats": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Project Stats
         * @description What the project holds, counted — overall and per label class.
         *
         *     Counts **everything ingested**, whatever batch it landed in and whether or
         *     not anybody has promoted it. `GET /datasets/{dataset_id}/stats` is the
         *     sibling that counts the curated trunk, and the two disagree by design: a
         *     project mid-annotation has assets here and none there.
         *
         *     `class_count` is what the active schema version declares, so a project that
         *     has just authored an ontology and labeled nothing reports its classes.
         *     `annotated_pct` is `0` for a project with no assets, never `null`.
         *
         *     `classes` lists only classes somebody has actually used, ordered by name.
         */
        get: operations["get_project_stats"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/thumbnail-backfill-jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Launch Thumbnail Backfill
         * @description Queue a preview pass over the project, and answer at once with the job to poll.
         *
         *     Renders a preview for every asset that has none: the remedy for the
         *     thumbnail route's `THUMBNAIL_NOT_CACHED`. An unknown project is 404
         *     `PROJECT_NOT_FOUND`, answered before any job is queued.
         *     The `Location` header names the job; poll `GET /background-jobs/{id}` until
         *     `state` is `succeeded`, and read what the pass found from `result`: `examined`,
         *     the ids `filled`, the ids `missing` (no bytes left in the workspace) and the
         *     `unreadable` assets that will not render, each with its reason. Those are the
         *     fields the CLI and MCP backfill report.
         *
         *     **One live pass per project.** A launch while one is queued or running answers
         *     with that same job rather than starting a second, and a pass over a healthy
         *     project examines nothing.
         *
         *     Raises:
         *         ProjectNotFound: no such project in this workspace, answered before any
         *             job is queued.
         */
        post: operations["launch_thumbnail_backfill"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/video-imports": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Start Video Import
         * @description Declare a clip, and open a session to receive the frames cut out of it.
         *
         *     The body is metadata only: what the caller's decoder read off the container,
         *     and the cut it is about to materialize. **No video bytes are sent here or
         *     anywhere else** — this server decodes nothing, so the file stays on the
         *     machine it is already on.
         *
         *     `metadata` is recorded as the new source's provenance: what the clip *was*,
         *     rather than a promise about bytes somebody else can reproduce. Two decoders
         *     genuinely disagree over the same frame, which is why `materializer` is worth
         *     naming — it says what produced these ones.
         *
         *     The one number **not** taken on trust is `expected_frame_count`. `ranges` is
         *     canonicalized against the declared duration and the grid points are counted
         *     here, so "every frame arrived" at commit is a fact this server computed
         *     rather than a claim it was handed. A selection holding no frame at all —
         *     narrower than one interval at `extraction_fps` — is 422 rather than an empty
         *     batch nobody meant.
         *
         *     **Where the frames will land is settled here too**, on the same terms
         *     `POST /sources/{source_id}/ingest-jobs` settles it. `batch_id` adds them to a
         *     draft batch that already exists, which is how a second clip joins the first
         *     one's batch; `batch_name` names a batch the commit will create; passing
         *     neither uses the clip's own name, and passing both is 422. A `batch_name`
         *     that is not a name is 422 `INVALID_NAME`, a `batch_id` naming no batch in
         *     this project is 404 `BATCH_NOT_FOUND` — as is an unknown project, 404
         *     `PROJECT_NOT_FOUND` — and one naming a batch past `draft` —
         *     an approved batch has been cut into jobs already — is 409
         *     `BATCH_NOT_EDITABLE`. Every one of them is answered *here* rather than at
         *     commit: the alternative is telling somebody their target was unusable after
         *     they have spent minutes decoding a clip.
         *
         *     `group_label` declares the clip one capture group, which a split with
         *     `group_by="group_label"` keeps in one fold. It is written on each frame the
         *     commit creates and never rewritten, so a frame the project already holds keeps
         *     its first label; a blank one is 422 `INVALID_NAME`.
         *
         *     `display_name`, `batch_name`, `materializer`, `group_label` and `metadata.codec` are each
         *     at most 255 characters, and a longer one is 422 `VALIDATION_ERROR`.
         *
         *     Every import registers a source of its own, so starting twice over one file
         *     is two sources and never a collision. Identical frames still deduplicate by
         *     content, which is the only thing that deduplicates them.
         *
         *     **Opening a session writes rows, so two limits guard it.** A cut whose
         *     whole-clip grid holds more frames than one session may stage is 422
         *     `VIDEO_IMPORT_TOO_LARGE` — every field of such a body is individually in
         *     bounds, and it is their product that is not. A project already holding the
         *     most open sessions it may is 409 `TOO_MANY_OPEN_VIDEO_IMPORTS`; commit or
         *     abort one of them, or leave it to the sweep that this same call runs over
         *     sessions nothing has touched for a day.
         */
        post: operations["start_video_import"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/projects/{project_id}/video-ingests": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Start Video Ingest
         * @description Upload a clip and queue its decoding on this server; answer at once with the job to poll.
         *
         *     Needs the system video decoder on the server (on `PATH`, or at
         *     `VISIONSET_FFMPEG` and `VISIONSET_FFPROBE`); without it this is 500
         *     `VIDEO_DECODER_UNAVAILABLE`, whose message names what to install. The browser
         *     import (`POST /projects/{project_id}/video-imports`) needs no decoder here.
         *
         *     The frames are drawn on the browser's grid — `fps` per second, only between
         *     `start_seconds` and `end_seconds` or within `ranges` when given, at `scale`
         *     percent — or as exact counts instead: `sample_count` over the whole clip, or
         *     a `count` on every range. Either way they go through the same video-import
         *     session, so the source, provenance and batch are the ones a browser import
         *     makes, with the decoder build as `materializer`. The same build and options
         *     give the same frames.
         *
         *     Poll `GET /background-jobs/{id}` — the `Location` header names it — until
         *     `state` is `succeeded`; `result` then holds `import_id`, `source_id`,
         *     `batch_id`, `frame_count`, `materializer` and `cancelled`. `processed` and
         *     `total` count frames. `POST /background-jobs/{id}/cancel` stops the decode
         *     at the next frame, aborts the import, and nothing reaches the project. A
         *     cancel that arrives after the last frame, while the import commits, can find
         *     the batch already made: the job then reads `cancelled` while `result` names
         *     the `batch_id` with `cancelled` false, and the batch is the one to discard.
         *
         *     Refused before a job exists: an unknown project is 404 `PROJECT_NOT_FOUND`,
         *     a file that is not a clip the decoder reads is 422 `VIDEO_NOT_DECODABLE`; a
         *     window or ranges holding no frame or ending before they start, overlapping
         *     counted ranges, and counts combined with `fps`, uncounted ranges or a window
         *     are 422 `VALIDATION_ERROR`; and an upload over the size caps is 413
         *     `UPLOAD_TOO_LARGE`. A blank `batch_name`,
         *     a cut over the import limits, or a project holding too many open imports
         *     fails the job with the code a video import would answer. The uploaded clip
         *     is deleted however the request or the job ends.
         */
        post: operations["start_video_ingest"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/recipe-presets": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Recipe Presets
         * @description Every ready-made recipe a draft can start from, for the tasks and label kinds each serves.
         *
         *     A preset is an ordinary spec built from the registered operations: create a
         *     recipe with its `spec`, edit it like any other, and save it under a name.
         *     Nothing balances unless a recipe asks for it, so no preset does.
         */
        get: operations["list_recipe_presets"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/releases/{release_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Release
         * @description The release with that id.
         *
         *     `schema_version`, `asset_count` and `annotation_count` are a read cache of
         *     facts that also live inside the manifest, kept out here so listing a
         *     dataset's releases does not open a blob per row. `verify` is what cross-checks
         *     them.
         */
        get: operations["get_release"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/releases/{release_id}/analytics/query": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Query Release Analytics
         * @description Measure one metric over a release's frozen contents. Read-only: nothing is written.
         *
         *     An unserved metric is `status=unavailable` with a reason, never an error. Limits and
         *     refusals: `docs/content/analytics.md`.
         */
        post: operations["query_release_analytics"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/releases/{release_id}/assignment": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Release Assignment
         * @description Materialize the release's split recipe into train/val/test folds.
         *
         *     Computed from the frozen manifest, never the live dataset, so editing the
         *     trunk cannot change a published release's folds.
         *
         *     Deterministic, and keyed on each asset's *content hash* rather than its id, so
         *     identical bytes land in the same fold and cannot straddle a train/test
         *     boundary, and, when the recipe groups, identical bytes under two group labels
         *     join the two groups. The recipe is the manifest's own where it carries one,
         *     so editing the release row cannot move a fold.
         *     Nothing is stored; asking twice gives the same answer.
         *
         *     A release published without a recipe is 404 `NO_SPLIT_RECIPE`, which is not
         *     a defect: no recipe means one undivided set, and answering all-train would
         *     look like a recipe that said so. An unknown release is 404 `RELEASE_NOT_FOUND`.
         */
        get: operations["get_release_assignment"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/releases/{release_id}/export": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Export Release
         * @description Queue the release for writing, and answer 202 at once with the job to poll.
         *
         *     Poll `GET /background-jobs/{id}`, which the `Location` header names, until
         *     `state` is `succeeded`, then `GET /background-jobs/{id}/artifact` for the
         *     archive. It changes nothing a later read can see; re-exporting overwrites
         *     the previous archive.
         *
         *     **Exactly one of `target` and `format`**; both or neither is a 422
         *     `VALIDATION_ERROR`. A target is the model the release will train
         *     (`GET /export-targets`) and resolves to its format; an export addressed to
         *     one carries only the geometries its trainer has a task for, and its report
         *     names the target.
         *
         *     **Every refusal a request can make is made now and creates no job**, so a
         *     job id is one that will run. An unknown target, format or release is 404
         *     `EXPORT_TARGET_NOT_FOUND`, `EXPORT_FORMAT_NOT_FOUND` or `RELEASE_NOT_FOUND`.
         *     A format that cannot carry everything the release holds is 409
         *     `LOSSY_EXPORT_NOT_CONSENTED`; retry with `allow_lossy=true`. One that would
         *     write none of the release's labels is 409 `EXPORT_SOURCE_UNREADABLE`
         *     whatever `allow_lossy` says, naming what a target or format must carry
         *     instead. A target two installed formats both declare is 500
         *     `EXPORT_TARGET_CONFLICT`, a mis-set export budget variable 500
         *     `EXPORT_BUDGET_INVALID`, and a manifest blob that is gone 500
         *     `WORKSPACE_CORRUPT`.
         *
         *     **`include_class` or `exclude_class`**, repeatable and never both, writes
         *     some of the release's frozen classes, carried by value in the job; the
         *     removal is not a loss `allow_lossy` covers. One the release cannot take is
         *     422 `INVALID_CLASS_SELECTION`.
         *
         *     **`recipe` applies a pre-processing recipe of the project**, carried by value
         *     as it stood at this request, so editing or deleting it afterwards changes
         *     nothing: 409 `AUGMENTATION_REQUIRES_SPLIT` for an augmenting recipe over a
         *     release published without a split, 409
         *     `PREPROCESSING_STEP_UNSUPPORTED_GEOMETRY` for a step that cannot move a
         *     geometry the export would carry, 409 `AUGMENTATION_INCOMPATIBLE` for a step
         *     the target's task or the registry cannot vouch for over a label the export
         *     would carry, 409 `EXPORT_SOURCE_UNREADABLE` for a step needing a source size
         *     the manifest never recorded or any recipe on an export that writes scans,
         *     409 `AUGMENTATION_DONORS_INSUFFICIENT` or `AUGMENTATION_TRACKS_UNSUPPORTED`
         *     for a `mosaic` short of train images or over sequence frames,
         *     409 `EXPORT_BUDGET_EXCEEDED` over the export budget (files or estimated
         *     size), 404 `PREPROCESSING_RECIPE_NOT_FOUND` for a name the project lacks,
         *     and 500 `PREPROCESSING_DRIVER_NOT_FOUND` for a step kind no installed driver
         *     applies. The report written into the output records the recipe, its hash,
         *     the class selection, and which written file came from which asset.
         */
        post: operations["export_release"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/releases/{release_id}/export-compatibility": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Check Export
         * @description Say what the named target or format would drop from this release, without writing anything.
         *
         *     The pre-flight for `POST /releases/{release_id}/export`: same arguments, and
         *     the same report the export refuses with and writes into its output. It
         *     writes nothing and always answers the same.
         *
         *     Exactly one of `target` and `format`. A target narrows its format to the
         *     geometries its trainer has a task for, and `target` on the report says
         *     which question it answers. An unknown target, format or release is 404
         *     `EXPORT_TARGET_NOT_FOUND`, `EXPORT_FORMAT_NOT_FOUND` or `RELEASE_NOT_FOUND`.
         *
         *     `include_class` and `exclude_class` are the export's, refused alike (422
         *     `INVALID_CLASS_SELECTION`); `class_selection` reports them, never as a loss.
         *
         *     `recipe` is refused as the export refuses it: 404
         *     `PREPROCESSING_RECIPE_NOT_FOUND`, 409 `AUGMENTATION_REQUIRES_SPLIT`,
         *     `AUGMENTATION_DONORS_INSUFFICIENT`, `AUGMENTATION_TRACKS_UNSUPPORTED`,
         *     `PREPROCESSING_STEP_UNSUPPORTED_GEOMETRY`, `EXPORT_SOURCE_UNREADABLE` or
         *     `EXPORT_BUDGET_EXCEEDED`. A `fill` or `center_crop` resize is the one
         *     step that loses labels: one it cuts away is dropped, one it cuts down
         *     degraded, and either needs `allow_lossy`.
         *
         *     `compatible` is this release's verdict, not the format's blanket `lossy`
         *     flag from `GET /formats`. `consent_required` answers "will export refuse
         *     without `allow_lossy=true`": true when the release is not `compatible`, when
         *     `uncarried` names a task-relevant facet a lossy format does not write
         *     (attributes, tracks, calibration, ...; confidence, provenance and groups are
         *     reported but never ask), or when a lossy format does not say what it loses.
         *     `refusal` is set, and `consent_required` false, when the export would write
         *     none of the labels or the recipe has a step the target's task or the
         *     registry cannot vouch for over a label it would carry
         *     (`POST .../recipe-assessment` lists every offending step, class and
         *     geometry); export refuses those, whatever the consent, as 409
         *     `EXPORT_SOURCE_UNREADABLE` or `AUGMENTATION_INCOMPATIBLE`.
         *
         *     A target two installed formats both declare is 500 `EXPORT_TARGET_CONFLICT`,
         *     a mis-set export budget variable 500 `EXPORT_BUDGET_INVALID`, a step kind no
         *     installed driver applies 500 `PREPROCESSING_DRIVER_NOT_FOUND`, and a manifest
         *     blob that is gone 500 `WORKSPACE_CORRUPT`.
         */
        get: operations["check_export"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/releases/{release_id}/manifest": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Release Manifest
         * @description The frozen document itself, byte for byte.
         *
         *     Streamed straight off the blob store rather than re-serialized, so what
         *     arrives hashes to `manifest_hash`.
         *
         *     Cached forever and never revalidated: the document is named by its own digest,
         *     so these bytes cannot change. The `ETag` is that digest.
         */
        get: operations["get_release_manifest"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/releases/{release_id}/quality": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Release Quality
         * @description The quality report for this frozen release, and for one export context when named.
         *
         *     `target` or `format` (at most one, both is 422) makes it a `target` report with the known export
         *     loss. It re-reads every blob and never changes the release; its review-state findings read
         *     current batch records. An unknown release is 404 `RELEASE_NOT_FOUND`, an unknown format or
         *     target 404 `EXPORT_FORMAT_NOT_FOUND` or `EXPORT_TARGET_NOT_FOUND`.
         *     Codes and limits are in the quality report guide (`docs/content/quality.md`).
         */
        get: operations["get_release_quality"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/releases/{release_id}/recipe-assessment": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Assess Recipe
         * @description Say what a draft recipe would do to this release, for one target or format.
         *
         *     The body is the spec itself, saved or not. The answer is every verdict the
         *     recipe receives over what the export would carry, per step, class, geometry
         *     and modality, with reasons, then either the files an export of it would
         *     write (source images, augmented variants, each fold's images, and the labels
         *     a `fill` or `center_crop` resize cuts away or down) or the `code` and
         *     `message` that export would refuse with. The format runs over what the
         *     export would hand it, into a scratch directory removed afterwards, so what
         *     it leaves out or refuses is counted as the job would meet it.
         *
         *     `estimated_bytes` is the recorded sizes of the source blobs summed over the
         *     files written, null when one is missing. More files, or a larger estimate,
         *     than the export budget allows is a refusal with code `EXPORT_BUDGET_EXCEEDED`.
         *
         *     A recipe problem is never an error status here. `refusal` is set exactly
         *     when an export of the same spec, with `allow_lossy=true`, would refuse it.
         *     Consent is not judged: an export without `allow_lossy` is refused for a
         *     format's or a cropping resize's loss before the recipe, and
         *     `GET /releases/{release_id}/export-compatibility` is that answer.
         *
         *     Exactly one of `target` and `format`; both or neither is 422
         *     `VALIDATION_ERROR`, as is a spec that breaks the recipe grammar.
         *     `include_class` and `exclude_class` are the export's, refused alike as 422
         *     `INVALID_CLASS_SELECTION`. An
         *     unknown release, target or format is 404 `RELEASE_NOT_FOUND`,
         *     `EXPORT_TARGET_NOT_FOUND` or `EXPORT_FORMAT_NOT_FOUND`. A target two
         *     installed formats both declare is 500 `EXPORT_TARGET_CONFLICT`, a mis-set
         *     export budget variable 500 `EXPORT_BUDGET_INVALID`, and a release whose
         *     manifest blob is gone 500 `WORKSPACE_CORRUPT`. It writes nothing and
         *     answers the same every time for the same spec.
         */
        post: operations["assess_recipe"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/releases/{release_id}/split-report": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Release Split Report
         * @description Say what the release's split recipe cut, per fold, without listing any asset.
         *
         *     Each of `train`, `val` and `test` reports its `assets`, its `units` (the
         *     groups and duplicate sets the recipe cut, which the requested fractions
         *     apply to), its `groups` (distinct group labels or sequence blocks, zero without grouping), its
         *     `annotations` per class name and the `requested` and `actual` fraction of
         *     assets. `actual` differs from `requested` whenever units are unequal in size.
         *
         *     `warnings` are stable `code`s with a message and never refuse anything; the
         *     codes are listed in the releases guide. The vocabulary is open, so a client
         *     must tolerate a code it does not know.
         *
         *     Computed from the frozen manifest, over the same units as `assignment`.
         *     Near-duplicates, and correlated assets nobody declared a group for, are not
         *     detected.
         *
         *     A release published without a recipe is 404 `NO_SPLIT_RECIPE`; an unknown
         *     release is 404 `RELEASE_NOT_FOUND`.
         */
        get: operations["get_release_split_report"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/releases/{release_id}/verify": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Verify Release
         * @description Re-read and re-hash everything this release names.
         *
         *     A report rather than a verdict. `missing` and `corrupt` are never merged: a
         *     blob that is gone was deleted, while one whose bytes no longer hash to its
         *     own name was altered in place, and the remedies differ.
         *
         *     `manifest_intact` is settled first. When it is false, `checked` is zero and
         *     every list is empty: an altered document is not an inventory worth walking.
         *
         *     `cache_mismatches` is where the release row disagrees with the document it
         *     names, which is a bug in this build rather than damage.
         *
         *     It changes nothing, but reads every blob the release names.
         */
        get: operations["verify_release"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/settings": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Workspace Settings
         * @description The version, the MLflow tracking status and the job executor's values.
         *
         *     Read-only, and read from the environment the process started with, so a
         *     change takes a restart. No secret is returned: tracking reports which authentication mode
         *     is configured and whether certificates are, never their values, and the
         *     tracking server only as scheme, host and port.
         */
        get: operations["get_workspace_settings"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/sources/{source_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Source
         * @description The source with that id.
         */
        get: operations["get_source"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/sources/{source_id}/calibration": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Source Calibration
         * @description The camera calibration stated for this source; `calibration` is null when none is.
         *
         *     An unknown source is 404 `SOURCE_NOT_FOUND`.
         */
        get: operations["get_source_calibration"];
        /**
         * Set Source Calibration
         * @description State the camera behind every frame of this source, replacing any already stated.
         *
         *     Replacing it with a different calibration is refused with 409
         *     `CALIBRATION_IN_USE` while an asset inheriting it holds 3D labels, which were
         *     drawn against it; stating the identical one again changes nothing. A
         *     point-cloud source, which has no camera, is 409 `CALIBRATION_NOT_APPLICABLE`.
         *
         *     Every asset of the source that has no calibration of its own inherits it.
         *     Calibration is not part of the source's identity: registering the same files
         *     again returns this source with its calibration untouched.
         *
         *     A calibration measured at a size other than a clip's stored frame size, or
         *     than an asset that would inherit it, is 422 `CALIBRATION_RESOLUTION_MISMATCH`.
         *     A rotation that is not a proper rotation, or a non-positive focal length, is
         *     422 `VALIDATION_ERROR`. An unknown source is 404 `SOURCE_NOT_FOUND`.
         */
        put: operations["set_source_calibration"];
        post?: never;
        /**
         * Clear Source Calibration
         * @description Remove the source's calibration. Clearing one that is not there is a 204 too.
         *
         *     Refused with 409 `CALIBRATION_IN_USE` while an asset inheriting it holds 3D
         *     labels, as is replacing it with a different one. An unknown source is 404
         *     `SOURCE_NOT_FOUND`.
         */
        delete: operations["clear_source_calibration"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/sources/{source_id}/ingest-jobs": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Ingest Jobs
         * @description Every run of that source, in the order they were asked for.
         */
        get: operations["list_ingest_jobs"];
        put?: never;
        /**
         * Start Ingest
         * @description Launch a run over the source and answer at once with the job to poll.
         *
         *     **202, not 201**: the row exists, the work does not. Poll
         *     `GET /ingest-jobs/{id}` — the `Location` header names it — and watch
         *     `processed` climb until `state` is `completed` or `failed`.
         *
         *     A run that could not even be recorded is refused here; everything that goes
         *     wrong afterwards is reported *on the job*, which is the whole point of the
         *     shape. Unreadable files land in `failures` and do not fail the run; only a
         *     condition that stops the run reaching any further file at all is reported in
         *     `error`.
         *
         *     **Only a folder of stills is run here.** A clip goes to
         *     `POST /projects/{project_id}/video-ingests`, or its frames to
         *     `.../video-imports`. A run over a `video` source is 422 `UNSUPPORTED_MEDIA`.
         *
         *     `batch_id` puts what this run gathers into a batch that already exists,
         *     which is how a second source joins the first one's batch. It has to be a
         *     draft — an approved batch has been cut into jobs already, so adding to it is
         *     409 `BATCH_NOT_EDITABLE` — and an unknown one is 404 `BATCH_NOT_FOUND`. Both
         *     are answered here, before the job row is written, as is 404
         *     `SOURCE_NOT_FOUND` for the source this run would read. `batch_name` names a new batch instead,
         *     and one that is blank once stripped is 422 `INVALID_NAME`, one longer than
         *     255 characters 422 `VALIDATION_ERROR`; passing neither uses the source's own name,
         *     and then a run that finds nothing new creates no batch. A run that read nothing
         *     never creates one. Either way the completed job's `batch_id` stays null.
         *
         *     `group_label` declares the run one capture group - a clip, a scene, a
         *     session - and every asset the run creates carries it, so a release split
         *     with `group_by: "group_label"` keeps them in one fold. An asset the project
         *     already held keeps the group it arrived with, none included; a label cannot
         *     be changed after ingest. A blank one, or one holding a control character, is
         *     422 `INVALID_NAME`, before the row is written; one longer than 255 characters
         *     is 422 `VALIDATION_ERROR`.
         */
        post: operations["start_ingest"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/sources/{source_id}/occurrences": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Frame Occurrences
         * @description Every frame occurrence of this source, in position order.
         *
         *     An occurrence is one position of a clip's extraction grid and the asset it
         *     decoded to; identical frames at two positions are one asset at two
         *     occurrences. A source that is not a video, an image sequence or a
         *     point-cloud sequence has none. An unknown source is 404 `SOURCE_NOT_FOUND`.
         */
        get: operations["list_frame_occurrences"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/sources/{source_id}/tracks": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * List Tracks
         * @description Every track of this source, in creation order.
         *
         *     An unknown source is 404 `SOURCE_NOT_FOUND`.
         */
        get: operations["list_tracks"];
        put?: never;
        /**
         * Create Track
         * @description Start an empty track of one class on a video, image-sequence or point-cloud-sequence source.
         *
         *     Not gated on a job: a track observes nothing until a job observes an
         *     annotation with it. The class must be declared by the project's active
         *     schema version. 404: `SOURCE_NOT_FOUND`, `SCHEMA_NOT_FOUND`. 409:
         *     `TRACK_EXTERNAL_ID_TAKEN`, for an `external_id` another track of the source
         *     carries. 422: `SOURCE_NOT_SEQUENCE` for a source that is not a video, an image
         *     sequence or a point-cloud sequence, `LABEL_CLASS_NOT_IN_SCHEMA`, `INVALID_NAME`
         *     for a blank class or external id.
         */
        post: operations["create_track"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/tracks/{track_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Track
         * @description The track with that id, and its observations in position order.
         *
         *     An unknown track is 404 `TRACK_NOT_FOUND`.
         */
        get: operations["get_track"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/tracks/{track_id}/status": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Track Status
         * @description How far one batch's work on the track's observed assets has got.
         *
         *     Derived on every read. Each observation counts once under the progress its
         *     asset holds in the batch, or under `outside` when the batch does not hold
         *     that asset. `settled` is true when the track has at least one observation,
         *     the batch holds every one (`outside` is 0) and each sits on a settled asset.
         *     An unknown track is 404 `TRACK_NOT_FOUND`, and a batch
         *     outside the track's project is 404 `BATCH_NOT_FOUND`.
         */
        get: operations["get_track_status"];
        put?: never;
        post?: never;
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/video-imports/{import_id}": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        /**
         * Get Video Import
         * @description Where an import has got to.
         *
         *     The session is its own progress report. `received_frame_count` counts
         *     *distinct* ordinals rather than appends, so re-sending a frame that is
         *     already staged never moves it. `state` is `open` until the import ends, and
         *     both of its ends — `committed` and `aborted` — are final.
         */
        get: operations["get_video_import"];
        put?: never;
        post?: never;
        /**
         * Abort Video Import
         * @description Throw the session away: no assets, no batch, nothing staged reaches the project.
         *
         *     The staged frames go with it. Aborting an import that is already aborted
         *     changes nothing and still answers 204, because a client cancelling twice
         *     means the same thing once; aborting a **committed** one is 409
         *     `VIDEO_IMPORT_NOT_OPEN`, since its frames are assets somebody may already be
         *     annotating and there is nothing here that could take them back.
         *
         *     The source stays. It is the record that somebody declared this clip, which an
         *     abort does not un-declare, and it owns no assets.
         */
        delete: operations["abort_video_import"];
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/video-imports/{import_id}/commit": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Commit Video Import
         * @description Turn every staged frame into an asset, in one transaction, and answer the batch.
         *
         *     Refused with 409 `VIDEO_IMPORT_INCOMPLETE` while any expected frame is still
         *     missing. That gate is the point of the session: a materialization that died
         *     partway would otherwise produce a batch silently short of a stretch of its
         *     clip, and nothing downstream could detect it — the assets are perfectly good
         *     images and the batch looks like any other.
         *
         *     The staged rows are disposed of here, exactly as an abort disposes of them:
         *     they are assets now, and the session is terminal either way.
         *
         *     **Idempotent.** A repeated commit answers the batch the first one created and
         *     writes nothing, so a client that retried a timed-out request never gets a
         *     second batch. Committing an import that was aborted is 409
         *     `VIDEO_IMPORT_NOT_OPEN`, and an import this workspace does not hold is 404
         *     `VIDEO_IMPORT_NOT_FOUND`, and a project that has vanished since is 404 `PROJECT_NOT_FOUND`.
         *
         *     The batch is the draft the import named with `batch_id`, if it named one, and
         *     otherwise one created here — called by the import's `batch_name` if it
         *     declared one and after its source if not. A target batch that has since been
         *     deleted is 404 `BATCH_NOT_FOUND` and one approved while the clip was decoding
         *     is 409 `BATCH_NOT_EDITABLE`; neither falls back to a batch of its own, which
         *     would put the frames somewhere nobody chose. Two frames with identical bytes
         *     collapse into one asset — a static shot at 1 fps genuinely yields the same image twice, and
         *     content addressing has always said so — so `asset_count` can be shorter than
         *     the frame count, which is the honest report.
         */
        post: operations["commit_video_import"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
    "/video-imports/{import_id}/frames": {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        get?: never;
        put?: never;
        /**
         * Append Video Import Frames
         * @description Stage a chunk of materialized frames, and answer the session's progress.
         *
         *     **A chunk, not a whole extraction**: at most 32 parts per request, and
         *     beyond that is 422 — refused while the body is still being read, so the
         *     part past the cap is never written anywhere. Send as many requests as the
         *     clip needs; they may be sent in any order, and the session's frame count is
         *     what tracks them.
         *
         *     A descriptor count that does not match the part count is 422 — the two
         *     arrays have drifted apart, and nothing here could pick which to believe.
         *
         *     Every frame is decoded before it is stored, so a part that is not a JPEG is
         *     422 `UNSUPPORTED_MEDIA` and one that will not decode at all is 422
         *     `CORRUPT_MEDIA`.
         *
         *     **A part heavier than a frame of this session could be is 422
         *     `UNSUPPORTED_MEDIA` before it is decoded at all** — the ceiling is that
         *     geometry's own raster, which no honest encoding of it exceeds. Parts are
         *     streamed rather than read whole, so a chunk costs one decoded frame rather
         *     than thirty-two.
         *
         *     **A frame must decode to the geometry the session declared** — the clip's
         *     `width`/`height` after `scale_percent` — and anything else is 422
         *     `UNSUPPORTED_MEDIA`. Those are display dimensions, so a clip the container
         *     rotates is already described the way its decoder draws it and needs nothing
         *     special. Comparing a part with its own descriptor is the same check between
         *     two halves of one claim, and it is also made: a descriptor that does not
         *     describe its own bytes is not a frame with bad metadata, it is evidence a
         *     client's grid and this session's have diverged, which is worth finding out
         *     now rather than in a training run.
         *
         *     **Re-sending a frame is free.** The same ordinal carrying the same bytes is a
         *     retry — a chunked upload that lost its connection is the ordinary case — so
         *     it succeeds, writes nothing, and leaves `received_frame_count` where it was.
         *     The same ordinal carrying *different* bytes is 409 `FRAME_CONTENT_CONFLICT`:
         *     abort the import and start again. Appending to an import that has already
         *     ended is 409 `VIDEO_IMPORT_NOT_OPEN`.
         *
         *     **`ordinal` is an extraction-grid index**, not a position within the
         *     selection: it is the frame at `ordinal / extraction_fps` seconds into the
         *     clip, counted from the clip's start. A session cut from 5 s at 1 fps holds
         *     5, 6 and 7 — not 0, 1 and 2 — so an index the session's `ranges` do not
         *     cover is 422 `FRAME_ORDINAL_OUT_OF_RANGE`, whether or not it happens to fall
         *     below `expected_frame_count`, which is a count of frames and never a bound
         *     on their indices.
         *
         *     **`requested_timestamp` must be that ordinal's own grid point**,
         *     `ordinal / extraction_fps`, and the server divides it out of the session's
         *     stored rate rather than taking it on trust — a descriptor saying anything
         *     else contradicts the ordinal it arrived with, and there is no half of that
         *     pair worth believing over the other. `source_timestamp`, when it is present,
         *     is the presentation time of the sample the decoder actually drew for that
         *     grid point, so it is at or before it; a sample after it did not come from
         *     that grid point. Either contradiction is 422 `FRAME_TIMESTAMP_OFF_GRID`, and
         *     it is refused rather than quietly corrected: overwriting the number a client
         *     sent would record a provenance nobody produced.
         */
        post: operations["append_video_import_frames"];
        delete?: never;
        options?: never;
        head?: never;
        patch?: never;
        trace?: never;
    };
}
export type webhooks = Record<string, never>;
export interface components {
    schemas: {
        /**
         * AcceptIntent
         * @description Who stands behind an acceptance, which decides where the labels land.
         * @enum {string}
         */
        AcceptIntent: "reviewed" | "unreviewed";
        /**
         * ActivityEntryOut
         * @description One thing that happened, derived from a timestamp that already existed.
         */
        ActivityEntryOut: {
            /** Count */
            count: number | null;
            kind: components["schemas"]["ActivityKind"];
            /** Label */
            label: string | null;
            /**
             * Occurred At
             * Format: date-time
             */
            occurred_at: string;
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
            /** Project Name */
            project_name: string;
            /**
             * Subject Id
             * Format: uuid
             */
            subject_id: string;
        };
        /**
         * ActivityKind
         * @description What sort of thing a row of the activity feed is.
         *
         *     Four kinds, and two of them are approximations the interface must not
         *     overstate. See :class:`ActivityEntry` for which and why.
         * @enum {string}
         */
        ActivityKind: "release_published" | "batch_promoted" | "ingest" | "schema_version";
        /**
         * AdmissionOut
         * @description What the project has decided about one checkpoint revision, and why.
         */
        AdmissionOut: {
            /** Reason */
            reason: string | null;
            /** State */
            state: string;
        };
        /**
         * AnalyticsBucketOut
         * @description `facet` is a metric's second key: a review state, or a review-queue reason; else null.
         */
        AnalyticsBucketOut: {
            /** Assets */
            assets: number;
            /** Facet */
            facet: string | null;
            /** Key */
            key: string;
            /** Per Asset */
            per_asset: number | null;
            selection: components["schemas"]["SelectionRefOut"];
            /** Value */
            value: number;
        };
        /**
         * AnalyticsComparisonBody
         * @description One metric over two sides of one project. Read-only whatever the mode.
         */
        AnalyticsComparisonBody: {
            baseline: components["schemas"]["AnalyticsComparisonSideBody"];
            /**
             * Bins
             * @default 20
             */
            bins: number;
            embedding_model?: components["schemas"]["AnalyticsEmbeddingModel"] | null;
            /**
             * @default {
             *       "classes": [],
             *       "geometry_kinds": [],
             *       "splits": []
             *     }
             */
            filters: components["schemas"]["AnalyticsFiltersBody"];
            group_by?: components["schemas"]["AnalyticsGroupBy"] | null;
            metric: components["schemas"]["AnalyticsMetric"];
            /** @default read */
            mode: components["schemas"]["AnalyticsMode"];
            proposed: components["schemas"]["AnalyticsComparisonSideBody"];
        };
        /**
         * AnalyticsComparisonOut
         * @description Both sides' unchanged results, whether they compare, the deltas, and the asset overlap.
         */
        AnalyticsComparisonOut: {
            baseline: components["schemas"]["AnalyticsResultOut"];
            /** Compatible */
            compatible: boolean;
            /** Deltas */
            deltas: components["schemas"]["AnalyticsDeltaOut"][];
            /** Incompatibilities */
            incompatibilities: components["schemas"]["AnalyticsIncompatibilityOut"][];
            metric: components["schemas"]["AnalyticsMetric"];
            overlap: components["schemas"]["AnalyticsOverlapOut"];
            proposed: components["schemas"]["AnalyticsResultOut"];
            /** Schema Version */
            schema_version: number;
        };
        /**
         * AnalyticsComparisonSideBody
         * @description One side: a `scope`, or a `selection` token that narrows its own scope. Exactly one.
         */
        AnalyticsComparisonSideBody: {
            scope?: components["schemas"]["AnalyticsScopeBody"] | null;
            /** Selection */
            selection?: string | null;
        };
        /**
         * AnalyticsCoverageOut
         * @description Assets for most metrics; annotations, model labels or vectors where a metric says so.
         */
        AnalyticsCoverageOut: {
            /** Measured */
            measured: number;
            /** Missing */
            missing: number;
            /** Stale */
            stale: number;
            /** Total */
            total: number;
        };
        /**
         * AnalyticsDeltaOut
         * @description `delta` is proposed minus baseline; null when a side lacks the cell or they do not compare.
         *
         *     A row is one bucket `key` and `facet`, the metric's second key or null.
         */
        AnalyticsDeltaOut: {
            /** Baseline */
            baseline: number | null;
            /** Delta */
            delta: number | null;
            /** Facet */
            facet: string | null;
            /** Key */
            key: string;
            /** Proposed */
            proposed: number | null;
        };
        /** AnalyticsDenominatorOut */
        AnalyticsDenominatorOut: {
            /** Name */
            name: string;
            /** Value */
            value: number;
        };
        /**
         * AnalyticsEmbeddingModel
         * @description The embedding model a client names: `curated` is the workspace's curated model.
         * @enum {string}
         */
        AnalyticsEmbeddingModel: "curated";
        /**
         * AnalyticsFiltersBody
         * @description Narrow what is counted. An empty list does not filter.
         */
        AnalyticsFiltersBody: {
            /**
             * Classes
             * @default []
             */
            classes: string[];
            /**
             * Geometry Kinds
             * @default []
             */
            geometry_kinds: components["schemas"]["GeometryType"][];
            /**
             * Splits
             * @default []
             */
            splits: ("train" | "val" | "test")[];
        };
        /**
         * AnalyticsGroupBy
         * @description The one dimension a metric's buckets are keyed by.
         * @enum {string}
         */
        AnalyticsGroupBy: "class" | "geometry_kind" | "split" | "width" | "height" | "aspect_ratio" | "issue" | "split_pair" | "similarity" | "provenance" | "sharpness" | "brightness" | "contrast" | "clipped_fraction" | "short_edge" | "uniqueness" | "representativeness" | "outlier_score";
        /** AnalyticsHistogramOut */
        AnalyticsHistogramOut: {
            /** Counts */
            counts: number[];
            /** Edges */
            edges: number[];
        };
        /**
         * AnalyticsIncompatibilityOut
         * @description One reason the sides do not compare bucket for bucket, rendered as each side has it.
         */
        AnalyticsIncompatibilityOut: {
            /** Baseline */
            baseline: string | null;
            /** Field */
            field: string;
            /** Proposed */
            proposed: string | null;
        };
        /**
         * AnalyticsMetric
         * @description A metric in the analytics catalogue.
         * @enum {string}
         */
        AnalyticsMetric: "class_counts" | "geometry_distribution" | "quality_issue_counts" | "diversity" | "split_leakage" | "disagreement" | "comparison" | "class_distribution" | "split_breakdown" | "image_dimensions" | "object_count_histogram" | "spatial_distribution" | "review_status_breakdown" | "reviewed_negatives" | "label_verification" | "confidence_distribution" | "review_queue" | "class_confusion" | "precision_recall" | "image_quality_distribution" | "embedding_score_distribution";
        /** AnalyticsMetricInfoOut */
        AnalyticsMetricInfoOut: {
            /** Available */
            available: boolean;
            /** Group By */
            group_by: components["schemas"]["AnalyticsGroupBy"][];
            name: components["schemas"]["AnalyticsMetric"];
            /** Reason */
            reason: string | null;
            /** Unit */
            unit: string;
        };
        /**
         * AnalyticsMetricPage
         * @description The analytics catalogue; an unavailable metric says why.
         */
        AnalyticsMetricPage: {
            /** Items */
            items: components["schemas"]["AnalyticsMetricInfoOut"][];
            /** Total */
            total: number;
        };
        /**
         * AnalyticsMode
         * @description `read` uses stored evidence only; `compute` may derive from it. Neither infers or writes.
         * @enum {string}
         */
        AnalyticsMode: "read" | "compute";
        /** AnalyticsOverlapOut */
        AnalyticsOverlapOut: {
            only_baseline: components["schemas"]["SelectionRefOut"];
            only_proposed: components["schemas"]["SelectionRefOut"];
            shared: components["schemas"]["SelectionRefOut"];
        };
        /** AnalyticsProvenanceOut */
        AnalyticsProvenanceOut: {
            /** Algorithm */
            algorithm: string;
            embedding_model: components["schemas"]["EmbeddingModelOut"] | null;
            /** Params Hash */
            params_hash: string;
            /** Thresholds */
            thresholds: {
                [key: string]: number;
            } | null;
            /** Version */
            version: number;
        };
        /**
         * AnalyticsQueryBody
         * @description One metric over this scope. Read-only whatever the mode.
         */
        AnalyticsQueryBody: {
            /**
             * Bins
             * @default 20
             */
            bins: number;
            /** Cursor */
            cursor?: string | null;
            embedding_model?: components["schemas"]["AnalyticsEmbeddingModel"] | null;
            /**
             * @default {
             *       "classes": [],
             *       "geometry_kinds": [],
             *       "splits": []
             *     }
             */
            filters: components["schemas"]["AnalyticsFiltersBody"];
            group_by?: components["schemas"]["AnalyticsGroupBy"] | null;
            /**
             * Limit
             * @default 50
             */
            limit: number;
            metric: components["schemas"]["AnalyticsMetric"];
            /** @default read */
            mode: components["schemas"]["AnalyticsMode"];
        };
        /**
         * AnalyticsResultOut
         * @description What a query measured, over what, by which algorithm, and how completely.
         */
        AnalyticsResultOut: {
            /** Buckets */
            buckets: components["schemas"]["AnalyticsBucketOut"][];
            coverage: components["schemas"]["AnalyticsCoverageOut"] | null;
            denominator: components["schemas"]["AnalyticsDenominatorOut"] | null;
            /** Denominators */
            denominators: components["schemas"]["AnalyticsDenominatorOut"][];
            group_by: components["schemas"]["AnalyticsGroupBy"] | null;
            histogram: components["schemas"]["AnalyticsHistogramOut"] | null;
            metric: components["schemas"]["AnalyticsMetric"];
            /** Next Cursor */
            next_cursor: string | null;
            provenance: components["schemas"]["AnalyticsProvenanceOut"] | null;
            /** Reason */
            reason: string | null;
            /** Schema Version */
            schema_version: number;
            scope: components["schemas"]["AnalyticsScopeOut"];
            selection: components["schemas"]["SelectionRefOut"] | null;
            status: components["schemas"]["AnalyticsStatus"];
            /** Unit */
            unit: string | null;
        };
        /**
         * AnalyticsScopeBody
         * @description A dataset's trunk or a release, by id.
         */
        AnalyticsScopeBody: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            kind: components["schemas"]["AnalyticsScopeKind"];
        };
        /**
         * AnalyticsScopeKind
         * @description What an analytics query reads. `view` is reserved and refused.
         * @enum {string}
         */
        AnalyticsScopeKind: "dataset" | "release" | "view";
        /** AnalyticsScopeOut */
        AnalyticsScopeOut: {
            /**
             * Computed At
             * Format: date-time
             */
            computed_at: string;
            /** Evidence Revision */
            evidence_revision: string;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            kind: components["schemas"]["AnalyticsScopeKind"];
        };
        /**
         * AnalyticsStatus
         * @description Whether a result could be measured; `unavailable` and `stale` carry a reason.
         * @enum {string}
         */
        AnalyticsStatus: "available" | "unavailable" | "stale";
        /**
         * AnnotationCreate
         * @description One annotation to store, judged against the version its batch pinned.
         */
        AnnotationCreate: {
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /**
             * Attributes
             * @default {}
             */
            attributes: {
                [key: string]: boolean | number | string;
            };
            /** Confidence */
            confidence?: number | null;
            /** Geometry */
            geometry: components["schemas"]["BboxBody"] | components["schemas"]["ObbBody"] | components["schemas"]["PolygonBody"] | components["schemas"]["PolylineBody"] | components["schemas"]["KeypointsBody"] | components["schemas"]["Polyline3DBody"] | components["schemas"]["Cuboid3DBody"] | components["schemas"]["MaskBody"] | components["schemas"]["ClassificationBody"];
            /** Label Class */
            label_class: string;
            /** Model Ref */
            model_ref?: string | null;
            /**
             * Provenance
             * @enum {string}
             */
            provenance: "human" | "model" | "import";
            suggested_by?: components["schemas"]["SuggestedByBody"] | null;
        };
        /**
         * AnnotationJobState
         * @description Lifecycle: pending -> in_progress -> completed.
         *
         *     ``JOB_TRANSITIONS`` below is the whole of what is legal; ``JobService`` owns
         *     the moves.
         * @enum {string}
         */
        AnnotationJobState: "pending" | "in_progress" | "completed";
        /**
         * AnnotationOut
         * @description One stored annotation, in the asset's own pixel frame.
         */
        AnnotationOut: {
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /** Attributes */
            attributes: {
                [key: string]: boolean | number | string;
            };
            /** Confidence */
            confidence: number | null;
            /** Geometry */
            geometry: components["schemas"]["BboxBody"] | components["schemas"]["ObbBody"] | components["schemas"]["PolygonBody"] | components["schemas"]["PolylineBody"] | components["schemas"]["KeypointsBody"] | components["schemas"]["Polyline3DBody"] | components["schemas"]["Cuboid3DBody"] | components["schemas"]["MaskBody"] | components["schemas"]["ClassificationBody"];
            /**
             * Id
             * Format: uuid
             */
            id: string;
            inference: components["schemas"]["InferenceProvenanceOut"] | null;
            /** Job Id */
            job_id: string | null;
            /** Label Class */
            label_class: string;
            /** Model Ref */
            model_ref: string | null;
            /**
             * Provenance
             * @enum {string}
             */
            provenance: "human" | "model" | "import";
            /** Schema Version */
            schema_version: number;
        };
        /**
         * AnnotationPage
         * @description A page of annotations.
         */
        AnnotationPage: {
            /** Items */
            items: components["schemas"]["AnnotationOut"][];
            /** Total */
            total: number;
        };
        /**
         * AnnotationUpdate
         * @description One stored annotation, replaced whole.
         */
        AnnotationUpdate: {
            /**
             * Attributes
             * @default {}
             */
            attributes: {
                [key: string]: boolean | number | string;
            };
            /** Confidence */
            confidence?: number | null;
            /** Geometry */
            geometry: components["schemas"]["BboxBody"] | components["schemas"]["ObbBody"] | components["schemas"]["PolygonBody"] | components["schemas"]["PolylineBody"] | components["schemas"]["KeypointsBody"] | components["schemas"]["Polyline3DBody"] | components["schemas"]["Cuboid3DBody"] | components["schemas"]["MaskBody"] | components["schemas"]["ClassificationBody"];
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Label Class */
            label_class: string;
            /** Model Ref */
            model_ref?: string | null;
            /**
             * Provenance
             * @enum {string}
             */
            provenance: "human" | "model" | "import";
        };
        /**
         * AppliedParameters
         * @description The parameter values this answer was actually produced with.
         */
        AppliedParameters: {
            /** Tolerance */
            tolerance: number;
        };
        /**
         * AssetAction
         * @description What can be asked of one asset inside a batch.
         *
         *     ``ANNOTATE`` is the odd one and the important one: it is not a progress move
         *     but the right to write labels at all, which is ``WRITABLE_PROGRESS`` and the
         *     batch gate together. ``OBSERVE`` is the right to add one of the asset's
         *     labels to a track: ``annotate``, less what :data:`ASSET_WITHHOLDINGS`
         *     withholds. The other six each name one edge of
         *     ``ASSET_PROGRESS_TRANSITIONS`` — see :data:`ASSET_MOVES`.
         * @enum {string}
         */
        AssetAction: "annotate" | "observe" | "skip" | "restore" | "confirm" | "submit_for_review" | "accept" | "return_to_annotator" | (string & {});
        /**
         * AssetCalibrationOut
         * @description An asset's own override, and the calibration that applies to it.
         */
        AssetCalibrationOut: {
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            effective: components["schemas"]["CalibrationOut"] | null;
            override: components["schemas"]["CalibrationOut"] | null;
        };
        /**
         * AssetClassCountOut
         * @description How many labels of one class sit on a single asset.
         */
        AssetClassCountOut: {
            /** Annotations */
            annotations: number;
            /** Label Class */
            label_class: string;
        };
        /**
         * AssetDepthOut
         * @description The descriptor of an asset's depth map: z-depth in metres on the asset's pixel grid.
         */
        AssetDepthOut: {
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /** Content Hash */
            content_hash: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Height */
            height: number;
            /** Max Depth M */
            max_depth_m: number | null;
            /** Min Depth M */
            min_depth_m: number | null;
            origin: components["schemas"]["DepthOrigin"];
            /** Source */
            source: string | null;
            /** Valid Pixel Count */
            valid_pixel_count: number;
            /** Width */
            width: number;
        };
        /**
         * AssetEmbedRequest
         * @description Embed each whole image named; a vector already stored under its key is reused.
         */
        AssetEmbedRequest: {
            /** Asset Ids */
            asset_ids: string[];
        };
        /**
         * AssetOut
         * @description One ingested item: a still image, or a single point-cloud scan.
         *
         *     An image carries ``width``, ``height`` and ``format``; a point cloud carries
         *     ``point_cloud`` and null in all three.
         */
        AssetOut: {
            /** Content Hash */
            content_hash: string;
            format: components["schemas"]["ImageFormat"] | null;
            /** Frame Index */
            frame_index: number | null;
            /** Frame Timestamp */
            frame_timestamp: number | null;
            /** Group Label */
            group_label: string | null;
            /** Has Depth */
            has_depth: boolean;
            /** Height */
            height: number | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Ingested At */
            ingested_at: string | null;
            /**
             * Modality
             * @enum {string}
             */
            modality: "image" | "point_cloud";
            point_cloud: components["schemas"]["PointCloudMetadataOut"] | null;
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
            /** Source Id */
            source_id: string | null;
            /** Thumbnail Hash */
            thumbnail_hash: string | null;
            /** Width */
            width: number | null;
        };
        /**
         * AssetPage
         * @description A page of assets.
         */
        AssetPage: {
            /** Items */
            items: components["schemas"]["AssetOut"][];
            /** Total */
            total: number;
        };
        /**
         * AssetProgress
         * @description Per-asset annotation progress inside a job.
         * @enum {string}
         */
        AssetProgress: "unannotated" | "pre_labeled" | "annotated" | "skipped" | "review_pending" | "accepted";
        /**
         * AssetProgressOut
         * @description Where one asset of a job has got to.
         */
        AssetProgressOut: {
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            progress: components["schemas"]["AssetProgress"];
        };
        /**
         * AssetProgressSet
         * @description The state to record for one asset.
         */
        AssetProgressSet: {
            progress: components["schemas"]["AssetProgress"];
        };
        /**
         * AssetSort
         * @description How a batch's asset listing is ordered.
         * @enum {string}
         */
        AssetSort: "membership" | "confidence";
        /**
         * AssociationParametersBody
         * @description What links one frame's boxes to the next. Every field may be left out.
         */
        AssociationParametersBody: {
            /**
             * Iou Threshold
             * @default 0.5
             */
            iou_threshold: number;
            /**
             * Max Gap
             * @default 2
             */
            max_gap: number;
            /**
             * Minimum Track Length
             * @default 1
             */
            minimum_track_length: number;
        };
        /**
         * AttentionItemOut
         * @description One thing in the workspace that is waiting on somebody.
         */
        AttentionItemOut: {
            /** Count */
            count: number | null;
            /** Detail */
            detail: string | null;
            kind: components["schemas"]["AttentionKind"];
            /** Label */
            label: string;
            /** Processed */
            processed: number | null;
            /** Project Id */
            project_id: string | null;
            /** Project Name */
            project_name: string | null;
            /**
             * Subject Id
             * Format: uuid
             */
            subject_id: string;
            /** Total */
            total: number | null;
        };
        /**
         * AttentionKind
         * @description What sort of thing a row of the attention list is.
         *
         *     A ``StrEnum`` rather than a plain ``str`` on the ``SourceKind`` test: no
         *     writer outside this build produces one, the value decides how a row renders,
         *     and the set grows deliberately. Contrast ``DatasetChange.operation``, which
         *     is a plain ``str`` precisely because a log outlives the build that wrote it.
         * @enum {string}
         */
        AttentionKind: "review_pending" | "pre_labeled" | "job_failed" | "job_running";
        /**
         * AttributeBody
         * @description A typed attribute on a label class.
         */
        AttributeBody: {
            /** Default */
            default?: boolean | number | string | null;
            /**
             * Kind
             * @enum {string}
             */
            kind: "string" | "number" | "boolean" | "select";
            /** Name */
            name: string;
            /** Options */
            options?: string[] | null;
            /**
             * Required
             * @default false
             */
            required: boolean;
        };
        /**
         * AugmentFamily
         * @description Whether an augmentation moves pixels or only changes their values.
         * @enum {string}
         */
        AugmentFamily: "spatial" | "photometric";
        /**
         * AugmentOp
         * @description An augmentation a recipe can apply when generating variants.
         * @enum {string}
         */
        AugmentOp: "hflip" | "brightness_contrast" | "rot90" | "vflip" | "rotate" | "hue_saturation" | "gamma" | "grayscale" | "channel_shift" | "autocontrast" | "gaussian_blur" | "motion_blur" | "noise" | "jpeg" | "downscale" | "coarse_dropout" | "shadow" | "vignette" | "translate" | "zoom" | "shear" | "random_crop" | "random_resized_crop" | "object_safe_crop" | "mosaic" | "fog" | "perspective" | "chromatic_aberration";
        /**
         * AugmentOperationOut
         * @description One registered version of one augmentation, as the registry declares it.
         *
         *     `op` and `version` are what an `augment` step names. `geometries`, `tasks`
         *     and `modalities` are what it can serve; anything not listed is refused.
         *     `drivers` names the built-in drivers that apply it, and `preview` whether a
         *     preview's `showcase` can show it at its declared strength. `reads_labels`
         *     says it chooses its draw from the image's labels too, `reads_donors` from
         *     other train images. `depth` is what it does to an image's depth map:
         *     `unchanged`, `resampled` nearest-neighbour with the picture, or `dropped`
         *     from its variants.
         */
        AugmentOperationOut: {
            depth: components["schemas"]["DepthRule"];
            /** Drivers */
            drivers: string[];
            family: components["schemas"]["AugmentFamily"];
            /** Geometries */
            geometries: components["schemas"]["GeometryType"][];
            loss: components["schemas"]["LossPolicy"];
            /** Modalities */
            modalities: ("image" | "point_cloud")[];
            op: components["schemas"]["AugmentOp"];
            /** Parameters */
            parameters: components["schemas"]["AugmentParameterOut"][];
            /** Preview */
            preview: boolean;
            /** Reads Donors */
            reads_donors: boolean;
            /** Reads Labels */
            reads_labels: boolean;
            semantics: components["schemas"]["SemanticEffect"];
            /** Tasks */
            tasks: components["schemas"]["Task"][];
            /** Version */
            version: number;
        };
        /**
         * AugmentOperationPage
         * @description Every registered augmentation operation, by op and then version.
         */
        AugmentOperationPage: {
            /** Items */
            items: components["schemas"]["AugmentOperationOut"][];
            /** Total */
            total: number;
        };
        /**
         * AugmentParameterOut
         * @description One parameter an augmentation declares, with its type, default and range.
         *
         *     `minimum` and `maximum` bound a number inclusively unless
         *     `exclusive_minimum` opens the lower bound; null is unbounded. `inert` marks a
         *     parameter the step carries and validates but the operation never reads.
         *     `amount` is the step's own field; every other parameter goes in `params`.
         */
        AugmentParameterOut: {
            /** Default */
            default: boolean | number;
            /** Description */
            description: string;
            /** Exclusive Minimum */
            exclusive_minimum: boolean;
            /** Inert */
            inert: boolean;
            kind: components["schemas"]["ParameterKind"];
            /** Maximum */
            maximum: number | null;
            /** Minimum */
            minimum: number | null;
            /** Name */
            name: string;
        };
        /**
         * AugmentStepBody
         * @description One augmentation applied when generating variants.
         *
         *     `amount` bounds the brightness and contrast factors, drawn uniformly from
         *     `[1 - amount, 1 + amount]`, and means nothing to any other op.
         *     `version` names the registered version of `op` the step runs, and `params`
         *     the parameters that version declares beyond `amount`, as
         *     `GET /augmentation-operations` lists them. An unregistered version or an
         *     undeclared or out-of-range parameter is refused.
         */
        AugmentStepBody: {
            /**
             * Amount
             * @default 0.2
             */
            amount: number;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            kind: "augment";
            op: components["schemas"]["AugmentOp"];
            /**
             * Params
             * @default {}
             */
            params: {
                [key: string]: boolean | number;
            };
            /**
             * Version
             * @default 1
             */
            version: number;
        };
        /**
         * BackgroundJobOut
         * @description One unit of background work, and how far it has got.
         */
        BackgroundJobOut: {
            /** Attempt */
            attempt: number;
            /** Cancel Requested */
            cancel_requested: boolean;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Error */
            error: string | null;
            /** Error Code */
            error_code: string | null;
            /** Failures */
            failures: components["schemas"]["ItemFailureOut"][];
            /** Finished At */
            finished_at: string | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Processed */
            processed: number;
            /** Result */
            result: {
                [key: string]: components["schemas"]["JsonValue"];
            };
            /** Started At */
            started_at: string | null;
            state: components["schemas"]["BackgroundJobState"];
            /** Total */
            total: number | null;
            /** Type */
            type: string;
        };
        /**
         * BackgroundJobPage
         * @description A page of background jobs.
         */
        BackgroundJobPage: {
            /** Items */
            items: components["schemas"]["BackgroundJobOut"][];
            /** Total */
            total: number;
        };
        /**
         * BackgroundJobState
         * @description Lifecycle: queued -> running -> (succeeded | failed | cancelled).
         *
         *     Five states rather than four. ``cancelled`` is not a flavour of ``failed``
         *     because the two answer different questions for the person reading a list:
         *     a failure is something to look into, a cancellation is something somebody
         *     did. Merging them would make "why did this stop?" unanswerable from the row.
         * @enum {string}
         */
        BackgroundJobState: "queued" | "running" | "succeeded" | "failed" | "cancelled";
        /**
         * BalancePolicy
         * @description How a balanced recipe sets each class's target count of training labels.
         *
         *     ``uniform`` raises every class toward the train fold's largest class.
         *     ``class_target`` raises the classes it names toward the counts it names,
         *     and leaves every other class to whatever co-occurrence gives it.
         * @enum {string}
         */
        BalancePolicy: "uniform" | "class_target";
        /**
         * BalanceReportOut
         * @description What a balance plans over the train fold: variants, images given one, and every class.
         *
         *     `after` adds the copies the planned variants carry, before any loss a lossy
         *     step causes, so a class sharing images with a rare one rises with it. A
         *     class with no train label stays at 0 whatever its target.
         */
        BalanceReportOut: {
            /** Classes */
            classes: components["schemas"]["BalancedClassOut"][];
            /** Images */
            images: number;
            policy: components["schemas"]["BalancePolicy"];
            /** Variants */
            variants: number;
        };
        /**
         * BalancedClassOut
         * @description One class's training labels before and after a balance, and its target if it has one.
         */
        BalancedClassOut: {
            /** After */
            after: number;
            /** Before */
            before: number;
            /** Label Class */
            label_class: string;
            /** Target */
            target: number | null;
        };
        /**
         * BatchAction
         * @description What can be asked of a batch. Declaration order is display order.
         * @enum {string}
         */
        BatchAction: "approve" | "start" | "complete" | "repin" | "promote" | "create_correction" | "pre_label" | "edit_membership" | "delete" | (string & {});
        /**
         * BatchApprove
         * @description How to cut the batch into jobs. One job for the whole batch by default.
         */
        BatchApprove: {
            /** Partition */
            partition?: (components["schemas"]["SingleJobBody"] | components["schemas"]["BySizeBody"] | components["schemas"]["BySegmentsBody"]) | null;
        };
        /**
         * BatchAssetOut
         * @description One item of a batch, with the job that carries it and where it has got to.
         *
         *     `annotation_count` is every label on this asset. `min_confidence` is the lowest
         *     confidence among the labels a model wrote, or `null` when none carries one; the
         *     scale is the one the model that wrote them scores on — a text-prompt detector's
         *     prompt affinity, a point-prompt segmenter's mask quality.
         */
        BatchAssetOut: {
            /** Allowed Actions */
            allowed_actions: components["schemas"]["AssetAction"][];
            /** Annotation Count */
            annotation_count: number;
            /** Bulk Confirmed */
            bulk_confirmed: boolean;
            /** Classes */
            classes: string[];
            /** Content Hash */
            content_hash: string;
            format: components["schemas"]["ImageFormat"] | null;
            /** Frame Index */
            frame_index: number | null;
            /** Frame Timestamp */
            frame_timestamp: number | null;
            /** Group Label */
            group_label: string | null;
            /** Has Depth */
            has_depth: boolean;
            /** Height */
            height: number | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Ingested At */
            ingested_at: string | null;
            /** Job Id */
            job_id: string | null;
            /** Min Confidence */
            min_confidence: number | null;
            /**
             * Modality
             * @enum {string}
             */
            modality: "image" | "point_cloud";
            /** Model Classes */
            model_classes: string[];
            /** Model Count */
            model_count: number;
            /** Observed */
            observed: components["schemas"]["ObservedLabelOut"][];
            point_cloud: components["schemas"]["PointCloudMetadataOut"] | null;
            progress: components["schemas"]["AssetProgress"] | null;
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
            /** Source Id */
            source_id: string | null;
            /** Thumbnail Hash */
            thumbnail_hash: string | null;
            /** Unscored Model Count */
            unscored_model_count: number;
            /** Width */
            width: number | null;
            /** Withheld Actions */
            withheld_actions: components["schemas"]["WithheldActionsOut"][];
        };
        /**
         * BatchAssetPage
         * @description A page of the assets in a batch.
         */
        BatchAssetPage: {
            /** Items */
            items: components["schemas"]["BatchAssetOut"][];
            /** Total */
            total: number;
        };
        /**
         * BatchCorrection
         * @description A correction of a completed batch: a name, and optionally a subset.
         */
        BatchCorrection: {
            /** Asset Ids */
            asset_ids?: string[];
            /** Name */
            name: string;
        };
        /**
         * BatchCreate
         * @description A new draft batch: a name, and the assets to start it with.
         */
        BatchCreate: {
            /** Asset Ids */
            asset_ids?: string[];
            /** Name */
            name: string;
        };
        /**
         * BatchFinishedOut
         * @description A batch closed together with its jobs, and how many jobs that closed.
         */
        BatchFinishedOut: {
            batch: components["schemas"]["BatchOut"];
            /** Jobs Completed */
            jobs_completed: number;
        };
        /**
         * BatchMembership
         * @description Which assets to put in, or take out of, a draft batch.
         */
        BatchMembership: {
            /** Asset Ids */
            asset_ids: string[];
        };
        /**
         * BatchMembershipOut
         * @description A membership edit's outcome: the batch afterwards, and what actually moved.
         */
        BatchMembershipOut: {
            batch: components["schemas"]["BatchOut"];
            /** Changed */
            changed: string[];
        };
        /**
         * BatchOut
         * @description A curated slice of a project's assets that moves through annotation together.
         */
        BatchOut: {
            /** Allowed Actions */
            allowed_actions: components["schemas"]["BatchAction"][];
            /** Asset Count */
            asset_count: number;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Modalities */
            modalities: ("image" | "point_cloud")[];
            /** Name */
            name: string;
            /** Parent Batch Id */
            parent_batch_id: string | null;
            pre_label_run: components["schemas"]["PreLabelRunOut"] | null;
            progress: components["schemas"]["ProgressCounts"];
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
            /** Promoted Asset Count */
            promoted_asset_count: number;
            /** Schema Version */
            schema_version: number | null;
            state: components["schemas"]["BatchState"];
        };
        /**
         * BatchPage
         * @description A page of batches.
         */
        BatchPage: {
            /** Items */
            items: components["schemas"]["BatchOut"][];
            /** Total */
            total: number;
        };
        /**
         * BatchState
         * @description Lifecycle: draft -> approved -> in_annotation -> completed.
         *
         *     Membership is editable in ``draft`` and nowhere else: approval freezes the
         *     batch, pins its schema version and cuts it into jobs. ``BatchService`` owns
         *     the moves; ``BATCH_TRANSITIONS`` below is the whole of what is legal.
         * @enum {string}
         */
        BatchState: "draft" | "approved" | "in_annotation" | "completed";
        /**
         * BboxBody
         * @description An axis-aligned rectangle: top-left corner plus size, in asset pixels.
         */
        BboxBody: {
            /** Height */
            height: number;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "bbox";
            /** Width */
            width: number;
            /** X */
            x: number;
            /** Y */
            y: number;
        };
        /**
         * BboxGeometry
         * @description An axis-aligned rectangle: top-left corner plus size.
         *
         *     ``width`` and ``height`` must be strictly positive — a zero-area box is as
         *     meaningless as a negative one, so neither is accepted. A box may extend
         *     beyond an asset's frame, but cannot be wholly disjoint when that asset
         *     records its dimensions.
         */
        BboxGeometry: {
            /** Height */
            height: number;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "bbox";
            /** Width */
            width: number;
            /** X */
            x: number;
            /** Y */
            y: number;
        };
        /**
         * BlockingAssetOut
         * @description One frame standing in the way of a narrowing, and where to reach it.
         */
        BlockingAssetOut: {
            /** Annotations */
            annotations: number;
            asset: components["schemas"]["AssetOut"];
            /** Batch Ids */
            batch_ids: string[];
            /** Label Classes */
            label_classes: string[];
        };
        /**
         * BlockingAssetPage
         * @description A page of the frames blocking a narrowing.
         */
        BlockingAssetPage: {
            /** Items */
            items: components["schemas"]["BlockingAssetOut"][];
            /** Total */
            total: number;
        };
        /** Body_append_video_import_frames */
        Body_append_video_import_frames: {
            /**
             * Descriptors
             * @description One entry per part of `files`, in the same order, as a JSON array of {"ordinal": n, "requested_timestamp": s, "source_timestamp": s|null, "width": w, "height": h} objects. `ordinal` is the extraction-grid index, counted from the start of the clip rather than of the selection. `requested_timestamp` is the grid point ordinal/extraction_fps; `source_timestamp` is the presentation time of the sample the decoder actually drew, or null if it reported none.
             */
            descriptors: string;
            /**
             * Files
             * @description The frames, as one multipart part each, JPEG.
             */
            files: string[];
        };
        /** Body_register_image_source */
        Body_register_image_source: {
            /**
             * Files
             * @description The images, as one multipart part each.
             */
            files: string[];
            /**
             * Name
             * @description What to call the source. Without one it is named by its staged directory, whose basename is a content digest — 64 hex characters nobody can read. Registering the same files again with a new name renames the existing source rather than creating a second one.
             */
            name?: string | null;
        };
        /** Body_register_point_cloud_source */
        Body_register_point_cloud_source: {
            /**
             * Files
             * @description The PCD and PLY scans, as one multipart part each.
             */
            files: string[];
            /** @description The axis convention the scans and their 3D labels are written in: `lidar_flu` (x forward, y left, z up), `camera_rdf` (x right, y down, z forward) or `lidar_rfu` (x right, y forward, z up). */
            frame: components["schemas"]["ScanFrame"];
            /**
             * Name
             * @description What to call the source; without one it is named by its staged directory's content digest. A new name for the same files renames the existing source.
             */
            name?: string | null;
        };
        /** Body_set_asset_depth */
        Body_set_asset_depth: {
            /**
             * @description `z` (default) or `ray`: distance along the ray.
             * @default z
             */
            convention: components["schemas"]["DepthConvention"];
            /**
             * File
             * Format: binary
             * @description VSDEPTH1 bytes, a 32-bit float image, or a 16-bit integer image.
             */
            file: string;
            /**
             * Invalid Value
             * @description The count meaning no measurement; integer image only.
             */
            invalid_value?: number | null;
            /**
             * Measured
             * @description Declare the map a measurement; otherwise it is `imported`.
             * @default false
             */
            measured: boolean;
            /**
             * Scale
             * @description Metres per count; required for an integer image.
             */
            scale?: number | null;
            /**
             * Source
             * @description The sensor or model it came from.
             */
            source?: string | null;
        };
        /** Body_start_video_ingest */
        Body_start_video_ingest: {
            /**
             * Batch Name
             * @description Name the batch the frames land in. Defaults to the clip's name.
             */
            batch_name?: string | null;
            /**
             * End Seconds
             * @description Stop at this many seconds into the clip.
             */
            end_seconds?: number | null;
            /**
             * File
             * Format: binary
             * @description The clip, as one multipart part.
             */
            file: string;
            /**
             * Fps
             * @description Frames drawn per second of clip; 1 when omitted and no counts are given.
             */
            fps?: number | null;
            /**
             * Group Label
             * @description Declare the clip one capture group, written on every new frame.
             */
            group_label?: string | null;
            /**
             * Ranges
             * @description A JSON array of `{start_seconds, end_seconds, count}` objects, each a half-open stretch of the clip; an omitted bound is the clip's own. Without `count` they are cut on the `fps` grid; with `count` each is exactly that many evenly spaced samples and must not overlap another. Every range has a count, or none does. Excludes `start_seconds` and `end_seconds`.
             */
            ranges?: string | null;
            /**
             * Sample Count
             * @description Exactly this many evenly spaced samples over the whole clip, instead of the `fps` grid. Excludes `fps`, `ranges` and the window.
             */
            sample_count?: number | null;
            /**
             * Scale
             * @description Store frames at this percent of the clip's size.
             * @default 100
             */
            scale: number;
            /**
             * Start Seconds
             * @description Ingest from this many seconds into the clip.
             */
            start_seconds?: number | null;
        };
        /**
         * BySegmentsBody
         * @description Exactly these segments, which must reproduce the batch with nothing over.
         */
        BySegmentsBody: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            kind: "by_segments";
            /** Segments */
            segments: string[][];
        };
        /**
         * BySizeBody
         * @description Jobs of a fixed number of assets each; the last one takes the remainder.
         */
        BySizeBody: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            kind: "by_size";
            /** Size */
            size: number;
        };
        /**
         * CalibrationBody
         * @description A camera calibration, replaced whole. The sensor frame is OpenCV's.
         */
        CalibrationBody: {
            distortion?: components["schemas"]["DistortionBody"] | null;
            extrinsics: components["schemas"]["SensorExtrinsicsBody"];
            intrinsics: components["schemas"]["CameraIntrinsicsBody"];
        };
        /**
         * CalibrationOut
         * @description A camera calibration. The sensor frame is OpenCV's: x right, y down, z forward.
         */
        CalibrationOut: {
            distortion: components["schemas"]["DistortionOut"] | null;
            extrinsics: components["schemas"]["SensorExtrinsicsOut"];
            intrinsics: components["schemas"]["CameraIntrinsicsOut"];
        };
        /**
         * CameraIntrinsicsBody
         * @description Pinhole intrinsics in pixels, and the image size they were measured at.
         */
        CameraIntrinsicsBody: {
            /** Cx */
            cx: number;
            /** Cy */
            cy: number;
            /** Fx */
            fx: number;
            /** Fy */
            fy: number;
            /** Height */
            height: number;
            /**
             * Skew
             * @default 0
             */
            skew: number;
            /** Width */
            width: number;
        };
        /**
         * CameraIntrinsicsOut
         * @description Pinhole intrinsics in pixels, and the image size they were measured at.
         */
        CameraIntrinsicsOut: {
            /** Cx */
            cx: number;
            /** Cy */
            cy: number;
            /** Fx */
            fx: number;
            /** Fy */
            fy: number;
            /** Height */
            height: number;
            /** Skew */
            skew: number;
            /** Width */
            width: number;
        };
        /**
         * ChangeKind
         * @description Whether a change preserves the meaning of existing annotations.
         * @enum {string}
         */
        ChangeKind: "additive" | "destructive";
        /**
         * ClassBalanceBody
         * @description How many variants each train image gets, planned toward each class's target.
         *
         *     `uniform` raises every class toward the train fold's largest; `class_target`
         *     raises the classes `targets` names toward those label counts. The spec's
         *     `variants_per_asset` is then the most one image gets, and `max_variants`
         *     caps the whole export.
         */
        ClassBalanceBody: {
            /** Max Variants */
            max_variants?: number | null;
            policy: components["schemas"]["BalancePolicy"];
            /**
             * Targets
             * @default {}
             */
            targets: {
                [key: string]: number;
            };
        };
        /**
         * ClassCompatibilityOut
         * @description One class of a release, judged against one format's capabilities.
         */
        ClassCompatibilityOut: {
            /** Annotations */
            annotations: number;
            /** Assets */
            assets: number;
            augmented_by?: components["schemas"]["AugmentOp"] | null;
            cropped_by?: components["schemas"]["ResizeStrategy"] | null;
            geometry: components["schemas"]["GeometryType"];
            /** Label Class */
            label_class: string;
            /** Reason */
            reason?: string | null;
            status: components["schemas"]["ClassExportStatus"];
        };
        /**
         * ClassCountOut
         * @description How much of one label class the trunk holds.
         */
        ClassCountOut: {
            /** Annotations */
            annotations: number;
            /** Assets */
            assets: number;
            /** Label Class */
            label_class: string;
        };
        /**
         * ClassExportStatus
         * @description What one format does with one class: writes it, reduces it, or drops it.
         * @enum {string}
         */
        ClassExportStatus: "supported" | "degraded" | "dropped";
        /** ClassSelectionOut */
        ClassSelectionOut: {
            /** Affected Assets */
            affected_assets: number;
            /** Exclude */
            exclude: string[];
            /** Excluded Classes */
            excluded_classes: components["schemas"]["ExcludedClassOut"][];
            /** Exported Classes */
            exported_classes: string[];
            /** Include */
            include: string[];
            /** Removed Annotations */
            removed_annotations: number;
            /** Removed Tracks */
            removed_tracks: number;
        };
        /**
         * ClassificationBody
         * @description A whole-asset tag: a class with no coordinates.
         */
        ClassificationBody: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "classification_tag";
        };
        /**
         * ClassificationGeometry
         * @description A whole-asset tag: the annotation carries a class but no coordinates.
         *
         *     It exists as a variant rather than as ``geometry: None`` so that every
         *     annotation has a geometry with a discriminator, and so the union stays the
         *     single place that answers "what shape is this label?".
         */
        ClassificationGeometry: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "classification_tag";
        };
        /**
         * ClipRange
         * @description One stretch of a clip to extract, half-open: start_seconds <= t < end_seconds.
         */
        ClipRange: {
            /** End Seconds */
            end_seconds: number;
            /** Start Seconds */
            start_seconds: number;
        };
        /**
         * ComponentRole
         * @description What one model of a composite pipeline contributed to a label.
         * @enum {string}
         */
        ComponentRole: "detector" | "segmenter" | "pose_estimator";
        /**
         * ConnectionAction
         * @description What can be asked of an inference connection. Order is display order.
         * @enum {string}
         */
        ConnectionAction: "download_weights" | "check_integrity" | "test_endpoint" | "update" | "update_model" | "delete" | (string & {});
        /**
         * ConnectionCreate
         * @description What a caller supplies to configure a connection.
         *
         *     ``setup_state`` is absent on purpose: it is derived from the kind by the
         *     service, because it says what the kind still needs rather than what the
         *     caller wants. Accepting it would let a client declare weights present that
         *     were never fetched, so supplying it is refused along with any other field
         *     this shape does not declare.
         */
        ConnectionCreate: {
            connection_type: components["schemas"]["ConnectionType"];
            /** Credential Env */
            credential_env?: string | null;
            /** Device */
            device?: string | null;
            /** Endpoint Url */
            endpoint_url?: string | null;
            /** Model Id */
            model_id: string;
            /** Model Revision */
            model_revision: string;
            /** Name */
            name: string;
            origin?: components["schemas"]["ModelOrigin"] | null;
            precision?: components["schemas"]["Precision"] | null;
            /** Provider Id */
            provider_id?: string | null;
        };
        /**
         * ConnectionOut
         * @description One configured place a model can be asked to predict.
         */
        ConnectionOut: {
            /** Allowed Actions */
            allowed_actions: components["schemas"]["ConnectionAction"][];
            /** Capabilities */
            capabilities: components["schemas"]["ModelCapability"][];
            connection_type: components["schemas"]["ConnectionType"];
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Credential Env */
            credential_env: string | null;
            /** Device */
            device: string | null;
            download: components["schemas"]["WeightDownloadOut"] | null;
            /** Endpoint Url */
            endpoint_url: string | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            integrity_check: components["schemas"]["IntegrityCheckOut"] | null;
            /** Model Id */
            model_id: string;
            /** Model Revision */
            model_revision: string;
            /** Name */
            name: string;
            /** Offers */
            offers?: components["schemas"]["OfferOut"][];
            origin: components["schemas"]["ModelOrigin"];
            precision: components["schemas"]["Precision"] | null;
            /** Produces */
            produces: components["schemas"]["GeometryType"][];
            /** Provider Id */
            provider_id: string | null;
            setup_state: components["schemas"]["ConnectionSetupState"];
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            weights_cache: components["schemas"]["WeightsCacheOut"] | null;
        };
        /**
         * ConnectionPage
         * @description A page of inference connections.
         */
        ConnectionPage: {
            /** Items */
            items: components["schemas"]["ConnectionOut"][];
            /** Total */
            total: number;
        };
        /**
         * ConnectionSetupState
         * @description Whether a connection is ready to be asked for a prediction.
         *
         *     ``not_set_up`` means something local is still missing — weights that were
         *     never fetched. It is the state a ``local`` connection is born in, and the one
         *     a successful weight download clears, as its **last** step: a run that fails
         *     partway leaves the row exactly where it was, so there is no third state
         *     meaning "half fetched" and no window in which a caller could read one.
         *
         *     Deliberately **not** a reachability answer. Whether an endpoint responds is a
         *     question with a fresh answer every time it is asked, so it belongs to a test
         *     call and its result, never to a stored row that would start lying the moment
         *     the network moved.
         * @enum {string}
         */
        ConnectionSetupState: "not_set_up" | "ready";
        /**
         * ConnectionType
         * @description Where a connection's model runs.
         *
         *     A ``StrEnum`` rather than a plain ``str`` on ``SourceKind``'s test: nothing
         *     outside this build writes the value, the kernel branches on it, and the set
         *     grows only by a deliberate kernel change — a hosted connection type arriving
         *     later is exactly that change.
         * @enum {string}
         */
        ConnectionType: "local" | "http";
        /**
         * ConnectionUpdate
         * @description A partial edit. Every field omitted or null means *leave this alone*.
         *
         *     ``connection_type`` is absent because the kind is not editable — see
         *     ``InferenceConnectionService.update``. A field cannot be *cleared* through
         *     this shape, which is the honest consequence of null meaning "unchanged": the
         *     parameters that could be cleared are exactly the ones the kind requires, so
         *     clearing one would produce a row the domain refuses anyway. The one
         *     exception is ``credential_env``, the one optional parameter a person removes
         *     as readily as sets: the empty string clears it.
         */
        ConnectionUpdate: {
            /** Credential Env */
            credential_env?: string | null;
            /** Device */
            device?: string | null;
            /** Endpoint Url */
            endpoint_url?: string | null;
            /** Model Id */
            model_id?: string | null;
            /** Model Revision */
            model_revision?: string | null;
            /** Name */
            name?: string | null;
            precision?: components["schemas"]["Precision"] | null;
            /** Provider Id */
            provider_id?: string | null;
        };
        /**
         * Cuboid3DBody
         * @description A box: a center, a size and a yaw.
         *
         *     `center` is the box's geometric centre; `size` is `[length, width, height]`,
         *     each strictly positive, with `length` along the heading and `width` across
         *     it. `yaw` is radians within `[-pi, pi]`, refused outside it rather than
         *     wrapped. No image-frame bounds check applies.
         *
         *     On an image the box is in metres in the camera sensor frame (x right, y
         *     down, z forward): `height` runs along y, `yaw` turns about +y and the heading
         *     is `(cos yaw, 0, -sin yaw)`. It is read against the asset's effective
         *     calibration: with none the write is `CALIBRATION_MISSING`, and with one
         *     measured at another resolution `CALIBRATION_RESOLUTION_MISMATCH`.
         *
         *     On a point-cloud scan the box is in the frame its source declares and needs
         *     no calibration: `height` runs along that frame's up axis, `yaw` turns
         *     counter-clockwise about up seen from above, and at 0 the heading is the
         *     frame's forward axis — `(cos yaw, sin yaw, 0)` on `lidar_flu`, `(-sin yaw,
         *     cos yaw, 0)` on `lidar_rfu`. On `camera_rdf` `height` runs along -y and the
         *     heading is `(-sin yaw, 0, cos yaw)`: +z at 0, not the image convention's +x.
         *     A source declaring no frame is `CALIBRATION_MISSING`.
         */
        Cuboid3DBody: {
            /** Center */
            center: [
                number,
                number,
                number
            ];
            /** Size */
            size: [
                number,
                number,
                number
            ];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "cuboid_3d";
            /** Yaw */
            yaw: number;
        };
        /**
         * Cuboid3DGeometry
         * @description A box in its asset's sensor frame: a center, a size and a yaw, in metres.
         *
         *     The frame is the camera's OpenCV frame (x right, y down, z forward), and the
         *     box is interpretable only against the asset's effective calibration, so no
         *     image-frame bounds check applies.
         *
         *     ``center`` is the box's geometric centre. ``size`` is ``(length, width,
         *     height)``: ``length`` runs along the heading, ``width`` across it, and
         *     ``height`` along the sensor's y axis, every one strictly positive. ``yaw`` is
         *     a right-handed rotation in radians about the sensor's +y (down) axis, within
         *     ``[-pi, pi]`` and not normalised: a value outside is refused rather than
         *     wrapped, so what is stored is what was sent. At ``yaw = 0`` the heading is
         *     sensor +x; in general it is ``(cos yaw, 0, -sin yaw)``, KITTI's
         *     ``rotation_y`` convention. Roll and pitch are not modelled; a full rotation
         *     would extend this shape, not replace it.
         *
         *     A sibling of every other variant, never a subclass, and it has no
         *     ``visibility``: per-vertex visibility describes an ordered path, which a box
         *     is not.
         */
        Cuboid3DGeometry: {
            /** Center */
            center: [
                number,
                number,
                number
            ];
            /** Size */
            size: [
                number,
                number,
                number
            ];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "cuboid_3d";
            /** Yaw */
            yaw: number;
        };
        /**
         * CuratedModelOut
         * @description A checkpoint a driver offers by name, and what it can be asked for.
         */
        CuratedModelOut: {
            /** Access Note */
            access_note: string | null;
            /** Access Url */
            access_url: string | null;
            admission: components["schemas"]["AdmissionOut"];
            /** Bytes Needed */
            bytes_needed: number | null;
            /** Capability */
            capability: string;
            /** Family */
            family: string;
            /** Hint */
            hint: string;
            /** Model Id */
            model_id: string;
            /** Model Revision */
            model_revision: string;
            /** Provider Id */
            provider_id: string;
            runtime: components["schemas"]["RuntimeDecisionOut"];
            weights_cache: components["schemas"]["WeightsCacheOut"] | null;
        };
        /** CurationEvidenceCheckOut */
        CurationEvidenceCheckOut: {
            /** Component */
            component: string;
            /** Current */
            current: string | null;
            status: components["schemas"]["CurationFreshness"];
            /** Stored */
            stored: string | null;
        };
        /**
         * CurationFreshness
         * @description How stored evidence compares with the evidence now.
         *
         *     ``missing`` is evidence that was never captured or can no longer be read, such as a
         *     revision never run or a scope that is gone.
         * @enum {string}
         */
        CurationFreshness: "fresh" | "stale" | "missing";
        /** CurationItemOut */
        CurationItemOut: {
            /** Annotation Id */
            annotation_id: string | null;
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /** Group */
            group: string | null;
            /** Key */
            key: string;
            /** Occurrence Id */
            occurrence_id: string | null;
            /** Position */
            position: number;
            /** Related Asset Id */
            related_asset_id: string | null;
            /** Score */
            score: number | null;
            status: components["schemas"]["CurationItemStatus"];
            /** Status At */
            status_at: string | null;
        };
        /**
         * CurationItemStatus
         * @description Where an item stands in a person's review of the view. Recorded on the view only.
         * @enum {string}
         */
        CurationItemStatus: "pending" | "reviewed" | "skipped";
        /**
         * CurationItemStatusBody
         * @description One item's review status, by its key, in the newest revision unless `revision` names one.
         */
        CurationItemStatusBody: {
            /** Key */
            key: string;
            /** Revision */
            revision?: number | null;
            status: components["schemas"]["CurationItemStatus"];
        };
        /**
         * CurationRevisionOut
         * @description One immutable revision. `evidence` is null until it is computed.
         */
        CurationRevisionOut: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Evidence */
            evidence: {
                [key: string]: string;
            } | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Items */
            items: number;
            mode: components["schemas"]["CurationViewMode"];
            /** Number */
            number: number;
            /** Result Digest */
            result_digest: string | null;
            spec: components["schemas"]["CurationSpecOut"];
            /** Spec Digest */
            spec_digest: string;
            /**
             * View Id
             * Format: uuid
             */
            view_id: string;
        };
        /**
         * CurationSort
         * @description ``ranked`` keeps the computation's own order; ``asset`` orders by asset, then occurrence.
         * @enum {string}
         */
        CurationSort: "ranked" | "asset";
        /**
         * CurationSpecBody
         * @description What a view computes and over what; omitted fields take the kind's defaults.
         *
         *     A vector kind reads the `curated` model whether or not it is named. Each kind's
         *     fields: `docs/content/curation.md`.
         */
        CurationSpecBody: {
            embedding_model?: components["schemas"]["AnalyticsEmbeddingModel"] | null;
            /**
             * @default {
             *       "classes": [],
             *       "geometry_kinds": [],
             *       "splits": []
             *     }
             */
            filters: components["schemas"]["AnalyticsFiltersBody"];
            kind: components["schemas"]["CurationViewKind"];
            /**
             * Parameters
             * @default {}
             */
            parameters: {
                [key: string]: boolean | number | string | string[] | null;
            };
            scope: components["schemas"]["AnalyticsScopeBody"];
            /** Seed */
            seed?: number | null;
            /** @default ranked */
            sort: components["schemas"]["CurationSort"];
            /**
             * Thresholds
             * @default {}
             */
            thresholds: {
                [key: string]: number;
            };
            /**
             * Version
             * @default 1
             */
            version: number;
            /**
             * Weights
             * @default {}
             */
            weights: {
                [key: string]: number;
            };
        };
        /**
         * CurationSpecOut
         * @description The stored spec with every default written out; the model is the one it read.
         */
        CurationSpecOut: {
            embedding_model: components["schemas"]["EmbeddingModelOut"] | null;
            filters: components["schemas"]["AnalyticsFiltersBody"];
            kind: components["schemas"]["CurationViewKind"];
            /** Parameters */
            parameters: {
                [key: string]: unknown;
            };
            scope: components["schemas"]["AnalyticsScopeBody"];
            /** Seed */
            seed: number | null;
            sort: components["schemas"]["CurationSort"];
            /** Thresholds */
            thresholds: {
                [key: string]: number;
            };
            /** Version */
            version: number;
            /** Weights */
            weights: {
                [key: string]: number;
            };
        };
        /**
         * CurationViewCreate
         * @description A new view: its name, its spec, and whether to freeze its result now.
         */
        CurationViewCreate: {
            /** @default query */
            mode: components["schemas"]["CurationViewMode"];
            /** Name */
            name: string;
            spec: components["schemas"]["CurationSpecBody"];
        };
        /**
         * CurationViewDetailOut
         * @description A revision, its evidence against the workspace now, and a page of its items.
         *
         *     Reading never recomputes: `freshness` is `missing` when the revision holds no result,
         *     `stale` when the scope, algorithm or vectors moved since, and `fresh` otherwise.
         */
        CurationViewDetailOut: {
            /** Counts */
            counts: {
                [key: string]: number;
            };
            /** Evidence */
            evidence: components["schemas"]["CurationEvidenceCheckOut"][];
            freshness: components["schemas"]["CurationFreshness"];
            /** Items */
            items: components["schemas"]["CurationItemOut"][];
            revision: components["schemas"]["CurationRevisionOut"];
            /** Total */
            total: number;
            view: components["schemas"]["CurationViewOut"];
        };
        /**
         * CurationViewKind
         * @description Which curation computation a view runs.
         * @enum {string}
         */
        CurationViewKind: "analytics_selection" | "review_queue" | "subset_preview" | "near_duplicates" | "split_leakage";
        /**
         * CurationViewMode
         * @description ``query`` is rerun on request; ``frozen`` keeps the result it captured.
         * @enum {string}
         */
        CurationViewMode: "query" | "frozen";
        /** CurationViewOut */
        CurationViewOut: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
            /** Revisions */
            revisions: number;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * CurationViewPage
         * @description A project's saved curation views, oldest first.
         */
        CurationViewPage: {
            /** Items */
            items: components["schemas"]["CurationViewOut"][];
            /** Total */
            total: number;
        };
        /** CurationViewRevise */
        CurationViewRevise: {
            /** @default query */
            mode: components["schemas"]["CurationViewMode"];
            spec: components["schemas"]["CurationSpecBody"];
        };
        /** CurationViewStateOut */
        CurationViewStateOut: {
            revision: components["schemas"]["CurationRevisionOut"];
            view: components["schemas"]["CurationViewOut"];
        };
        /**
         * DatasetAssetOut
         * @description One member of the trunk, with its labels summarised and its provenance.
         *
         *     `annotation_count` is every label on this asset and `label_classes` the
         *     distinct classes among them, sorted by name — what a tile shows before anyone
         *     asks for the labels themselves, which `GET
         *     /datasets/{dataset_id}/assets/{asset_id}/annotations` serves. `class_counts`
         *     is the same classes with how many labels each holds on this asset.
         *
         *     `promoted_at` and `promoted_by_batch_id` come from the `promote` entry in the
         *     dataset's change log that brought the asset in — the latest, for an asset
         *     removed and promoted again — and are null when no entry names it.
         *     `release_tags` lists the releases whose manifest names the asset, oldest
         *     first; empty for an asset no release has captured.
         */
        DatasetAssetOut: {
            /** Annotation Count */
            annotation_count: number;
            /** Class Counts */
            class_counts: components["schemas"]["AssetClassCountOut"][];
            /** Content Hash */
            content_hash: string;
            format: components["schemas"]["ImageFormat"] | null;
            /** Frame Index */
            frame_index: number | null;
            /** Frame Timestamp */
            frame_timestamp: number | null;
            /** Group Label */
            group_label: string | null;
            /** Has Depth */
            has_depth: boolean;
            /** Height */
            height: number | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Ingested At */
            ingested_at: string | null;
            /** Label Classes */
            label_classes: string[];
            /**
             * Modality
             * @enum {string}
             */
            modality: "image" | "point_cloud";
            point_cloud: components["schemas"]["PointCloudMetadataOut"] | null;
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
            /** Promoted At */
            promoted_at: string | null;
            /** Promoted By Batch Id */
            promoted_by_batch_id: string | null;
            /** Release Tags */
            release_tags: string[];
            /** Source Id */
            source_id: string | null;
            /** Thumbnail Hash */
            thumbnail_hash: string | null;
            /** Width */
            width: number | null;
        };
        /**
         * DatasetAssetPage
         * @description A page of trunk members.
         */
        DatasetAssetPage: {
            /** Items */
            items: components["schemas"]["DatasetAssetOut"][];
            /** Total */
            total: number;
        };
        /**
         * DatasetChangeOut
         * @description One entry in the trunk's append-only log.
         */
        DatasetChangeOut: {
            /** Actor */
            actor: string | null;
            /**
             * Dataset Id
             * Format: uuid
             */
            dataset_id: string;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Occurred At
             * Format: date-time
             */
            occurred_at: string;
            /** Operation */
            operation: string;
            /** Subject Ids */
            subject_ids: string[];
        };
        /**
         * DatasetChangePage
         * @description A page of change-log entries.
         */
        DatasetChangePage: {
            /** Items */
            items: components["schemas"]["DatasetChangeOut"][];
            /** Total */
            total: number;
        };
        /**
         * DatasetOut
         * @description A project's curated trunk of training data.
         */
        DatasetOut: {
            /** Description */
            description: string | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
        };
        /**
         * DatasetStatsOut
         * @description What the trunk currently holds, counted.
         */
        DatasetStatsOut: {
            /** Annotated Asset Count */
            annotated_asset_count: number;
            /** Annotation Count */
            annotation_count: number;
            /** Asset Count */
            asset_count: number;
            /** Classes */
            classes: components["schemas"]["ClassCountOut"][];
            /**
             * Dataset Id
             * Format: uuid
             */
            dataset_id: string;
        };
        /**
         * DepthAttachmentOut
         * @description The depth map an attach or estimate stored, and each conversion it made, if any.
         */
        DepthAttachmentOut: {
            depth: components["schemas"]["AssetDepthOut"];
            /** Losses */
            losses: components["schemas"]["DepthLossOut"][];
        };
        /**
         * DepthConvention
         * @description What a supplied distance measures: along the camera's forward axis, or along the ray.
         * @enum {string}
         */
        DepthConvention: "z" | "ray";
        /**
         * DepthEstimateRequest
         * @description Which connection estimates the asset's depth.
         */
        DepthEstimateRequest: {
            /**
             * Connection Id
             * Format: uuid
             */
            connection_id: string;
            /**
             * Replace Supplied
             * @default false
             */
            replace_supplied: boolean;
        };
        /**
         * DepthLossKind
         * @description A conversion made on the way in, so the stored map is not the supplied bytes.
         * @enum {string}
         */
        DepthLossKind: "ray_to_z" | "integer_counts" | "model_resampled";
        /**
         * DepthLossOut
         * @description One conversion an attach made, so the stored map is not the supplied values.
         */
        DepthLossOut: {
            kind: components["schemas"]["DepthLossKind"];
            /** Reason */
            reason: string;
        };
        /**
         * DepthOrigin
         * @description Where a stored depth map came from, recorded by the service that wrote it.
         *
         *     ``measured`` is a supplied map its supplier declared a measurement, such as a
         *     sensor's; ``imported`` is a supplied map nobody declared measured;
         *     ``estimated`` is a model's answer, written only by depth estimation. No
         *     surface that takes a supplied file can record ``estimated``, and ``source``
         *     stays a free label beside it.
         * @enum {string}
         */
        DepthOrigin: "measured" | "imported" | "estimated";
        /**
         * DepthRule
         * @description What a recipe step does to an image's depth map, declared rather than inferred.
         *
         *     ``unchanged``: the step moves no pixel, so every pixel keeps its distance.
         *     ``resampled``: the step moves pixels by an affine map, and the depth map
         *     follows through the same map nearest-neighbour, so each output pixel holds
         *     one source pixel's distance or none, never a blend, and a pixel the map
         *     leaves bare holds none. An affine map of the image plane keeps its third
         *     row, so the camera's forward axis stays where it was and every carried
         *     distance is still the z-depth of the point it measures; the intrinsics
         *     change, and no variant carries a calibration. ``dropped``: the step's
         *     variants are written without a depth map, because no such map exists for
         *     it - a projective warp is a different view, whose z-depths differ, and a
         *     mosaic holds four cameras in one picture.
         * @enum {string}
         */
        DepthRule: "unchanged" | "resampled" | "dropped";
        /**
         * DetectRequest
         * @description Find every instance of one class on one image, through which connection.
         *
         *     Shaped like `SuggestRequest`, and for its reason everything is in the body.
         */
        DetectRequest: {
            /** Allowed Geometries */
            allowed_geometries: components["schemas"]["GeometryType"][];
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /**
             * Connection Id
             * Format: uuid
             */
            connection_id: string;
            /** Label Class */
            label_class: string;
            /**
             * Minimum Confidence
             * @default 0.35
             */
            minimum_confidence: number;
            /** Phrase */
            phrase?: string | null;
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
        };
        /**
         * DetectedCandidate
         * @description One instance the model found, as the class it would be written as.
         *
         *     Carries no `contour`: a detection is not reduced from an outline, so there
         *     is nothing to re-simplify.
         */
        DetectedCandidate: {
            /** Confidence */
            confidence: number;
            /** Geometry */
            geometry: components["schemas"]["BboxGeometry"] | components["schemas"]["ObbGeometry"] | components["schemas"]["PolygonGeometry"] | components["schemas"]["PolylineGeometry"] | components["schemas"]["KeypointsGeometry"] | components["schemas"]["Polyline3DGeometry"] | components["schemas"]["Cuboid3DGeometry"] | components["schemas"]["MaskGeometry"] | components["schemas"]["ClassificationGeometry"];
            /** Id */
            id: string;
            /** Label */
            label: string;
            /** Label Class */
            label_class: string;
        };
        /**
         * DetectionDiscardsOut
         * @description Regions the model answered with that are not among the candidates, by why.
         */
        DetectionDiscardsOut: {
            /** Below Minimum Confidence */
            below_minimum_confidence: number;
            /** Incompatible Geometry */
            incompatible_geometry: number;
            /** Out Of Bounds */
            out_of_bounds: number;
            /** Over Limit */
            over_limit: number;
            /** Unmapped Label */
            unmapped_label: number;
        };
        /**
         * DetectionOut
         * @description What the model found, or an honest nothing. Nothing is written.
         *
         *     `candidates` is ordered by confidence, highest first, then by the top and
         *     the left of each geometry. Empty is an ordinary answer. Overlapping
         *     candidates are not merged.
         */
        DetectionOut: {
            /** Candidates */
            candidates: components["schemas"]["DetectedCandidate"][];
            discarded: components["schemas"]["DetectionDiscardsOut"];
            /** Limit */
            limit: number;
            /** Model Ref */
            model_ref: string;
            /** Phrase */
            phrase: string;
        };
        /**
         * DeviceOut
         * @description A device the runtime reported.
         */
        DeviceOut: {
            /** Id */
            id: string;
            /** Index */
            index: number | null;
            /** Kind */
            kind: string;
            /** Memory Bytes */
            memory_bytes: number | null;
            /** Name */
            name: string | null;
            /** Uuid */
            uuid: string | null;
        };
        /**
         * DeviceProbeOut
         * @description `status`: `not_probed`, `probed`, `no_accelerator`, `runtime_not_installed`,
         *     `unsupported_platform` or `probe_failed`. A listing never probes.
         */
        DeviceProbeOut: {
            /** Cuda Visible Devices */
            cuda_visible_devices: string | null;
            /** Devices */
            devices: components["schemas"]["DeviceOut"][];
            /** Status */
            status: string;
        };
        /**
         * DistortionBody
         * @description OpenCV radial-tangential distortion coefficients.
         */
        DistortionBody: {
            /** K1 */
            k1: number;
            /** K2 */
            k2: number;
            /**
             * K3
             * @default 0
             */
            k3: number;
            /**
             * Model
             * @default plumb_bob
             * @constant
             */
            model: "plumb_bob";
            /** P1 */
            p1: number;
            /** P2 */
            p2: number;
        };
        /**
         * DistortionOut
         * @description OpenCV radial-tangential distortion coefficients.
         */
        DistortionOut: {
            /** K1 */
            k1: number;
            /** K2 */
            k2: number;
            /** K3 */
            k3: number;
            /**
             * Model
             * @constant
             */
            model: "plumb_bob";
            /** P1 */
            p1: number;
            /** P2 */
            p2: number;
        };
        /**
         * DownloadSizeOut
         * @description What fetching a model's weights would cost, before anybody fetches them.
         *
         *     Answered from the publishing hub's file listing, so asking costs a metadata
         *     request and never a download. The pair is echoed back for ``SuggestionOut``'s
         *     reason: a form that had to remember which model it asked about would be
         *     keeping a second copy of something the response can simply state.
         */
        DownloadSizeOut: {
            /** Cached Bytes */
            cached_bytes: number;
            /** File Count */
            file_count: number;
            /** Model Id */
            model_id: string;
            /** Model Revision */
            model_revision: string;
            /** Needed Bytes */
            needed_bytes: number;
            /** Total Bytes */
            total_bytes: number;
        };
        /**
         * DraftAttributeBody
         * @description One attribute of a class somebody is still writing.
         *
         *     Every field is optional, including `kind`, and no rule spanning two of them
         *     is checked. A draft is not a contract: an attribute that has been named but
         *     not yet typed is an ordinary moment in building one, and refusing to store it
         *     would lose exactly the work a draft exists to keep. Every rule
         *     `AttributeBody` states is checked when the draft is published.
         */
        DraftAttributeBody: {
            /** Default */
            default?: boolean | number | string | null;
            /** Kind */
            kind?: ("string" | "number" | "boolean" | "select") | null;
            /**
             * Name
             * @default
             */
            name: string;
            /** Options */
            options?: string[] | null;
            /**
             * Required
             * @default false
             */
            required: boolean;
        };
        /**
         * DraftKeypointSpecBody
         * @description A keypoint spec somebody is still writing: names may be blank and edges may dangle.
         *
         *     Every rule `KeypointSpecBody` states is checked when the draft is published.
         */
        DraftKeypointSpecBody: {
            /**
             * Names
             * @default []
             */
            names: string[];
            /**
             * Skeleton
             * @default []
             */
            skeleton: [
                number,
                number
            ][];
        };
        /**
         * DraftLabelClassBody
         * @description One class being written: a name that may be blank, shapes that may be none.
         *
         *     `geometries` has no minimum here and does on `LabelClassBody`, which is the
         *     difference between the two types. Publishing the draft applies the minimum.
         */
        DraftLabelClassBody: {
            /**
             * Attributes
             * @default []
             */
            attributes: components["schemas"]["DraftAttributeBody"][];
            /** Color */
            color?: string | null;
            /**
             * Geometries
             * @default []
             */
            geometries: components["schemas"]["GeometryType"][];
            keypoints?: components["schemas"]["DraftKeypointSpecBody"] | null;
            /**
             * Name
             * @default
             */
            name: string;
            text?: components["schemas"]["DraftTextSpecBody"] | null;
        };
        /**
         * DraftTextSpecBody
         * @description A text designation somebody is still writing: the transcription may be unnamed yet.
         *
         *     Every rule `TextSpecBody` states is checked when the draft is published.
         */
        DraftTextSpecBody: {
            /** Legibility */
            legibility?: string | null;
            /** Reading Order */
            reading_order?: string | null;
            /**
             * Transcription
             * @default
             */
            transcription: string;
        };
        /**
         * EmbeddingEvidenceOut
         * @description The trunk's stored vectors judged against one model and region rule. Changes nothing.
         */
        EmbeddingEvidenceOut: {
            /** Assets */
            assets: number;
            /** Assets Current */
            assets_current: number;
            /** Assets Stale Only */
            assets_stale_only: number;
            /** Assets Without */
            assets_without: number;
            extraction: components["schemas"]["RegionExtractionOut"];
            model: components["schemas"]["EmbeddingModelOut"];
            /** Provenance */
            provenance: components["schemas"]["EmbeddingProvenanceOut"][];
            /** Regions Current */
            regions_current: number;
            /** Regions Eligible */
            regions_eligible: number;
            /** Stale */
            stale: components["schemas"]["StaleEmbeddingOut"][];
            /** Stale Total */
            stale_total: number;
            /** Subject Id */
            subject_id: string;
            /** Truncated */
            truncated: boolean;
            /** Vectors Stale */
            vectors_stale: number;
            /** Vectors Stored */
            vectors_stored: number;
            /** Version */
            version: number;
        };
        /**
         * EmbeddingListOut
         * @description The vectors an asset carries, judged against the model and region rule asked.
         */
        EmbeddingListOut: {
            /** Items */
            items: components["schemas"]["EmbeddingOut"][];
            model: components["schemas"]["EmbeddingModelOut"];
        };
        /**
         * EmbeddingModelOut
         * @description What produced a vector: the model, its pinned revision and its preprocessing hash.
         */
        EmbeddingModelOut: {
            /** Model Id */
            model_id: string;
            /** Preprocessing Hash */
            preprocessing_hash: string;
            /** Revision */
            revision: string;
        };
        /**
         * EmbeddingOut
         * @description The descriptor of one stored vector and whether it is still the one its subject gets now.
         */
        EmbeddingOut: {
            /** Annotation Id */
            annotation_id: string | null;
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /** Content Hash */
            content_hash: string;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /** Current */
            current: boolean;
            /** Dimension */
            dimension: number;
            /** Key */
            key: string;
            /** Kind */
            kind: string;
            /** Model Id */
            model_id: string;
            /** Occurrence Id */
            occurrence_id: string | null;
            /** Preprocessing Hash */
            preprocessing_hash: string;
            /** Revision */
            revision: string;
        };
        /**
         * EmbeddingOutcomeOut
         * @description What became of one subject: `computed`, `reused` or `excluded`, and why when excluded.
         */
        EmbeddingOutcomeOut: {
            /** Annotation Id */
            annotation_id: string | null;
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /** Key */
            key: string | null;
            /** Kind */
            kind: string;
            /** Occurrence Id */
            occurrence_id: string | null;
            /** Reason */
            reason: string | null;
            /** Status */
            status: string;
        };
        /**
         * EmbeddingOutlierOut
         * @description One vector unlike its neighbours: a signal for a person to look at, never a defect.
         */
        EmbeddingOutlierOut: {
            /** Annotation Id */
            annotation_id: string | null;
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /** Key */
            key: string;
            /** Knn Distance */
            knn_distance: number;
            /** Lof */
            lof: number;
            /** Occurrence Id */
            occurrence_id: string | null;
            /** Reason */
            reason: string;
            /** Score */
            score: number;
            /** Severity */
            severity: string;
        };
        /**
         * EmbeddingOutlierReportOut
         * @description The trunk's current vectors of one kind scored against their neighbours. Changes nothing.
         */
        EmbeddingOutlierReportOut: {
            /** Compared */
            compared: number;
            /** Current */
            current: number;
            /** Digest */
            digest: string;
            /** Evidence Version */
            evidence_version: number;
            extraction: components["schemas"]["RegionExtractionOut"];
            /** Flagged */
            flagged: number;
            /** Kind */
            kind: string;
            limits: components["schemas"]["QualityLimitsOut"];
            model: components["schemas"]["EmbeddingModelOut"];
            /** Outliers */
            outliers: components["schemas"]["EmbeddingOutlierOut"][];
            parameters: components["schemas"]["OutlierParametersOut"];
            /** Reason */
            reason: string | null;
            /** Stale */
            stale: number;
            /** Status */
            status: string;
            /** Subject Id */
            subject_id: string;
            /** Truncated */
            truncated: boolean;
            /** Unusable */
            unusable: number;
            /** Version */
            version: number;
        };
        /**
         * EmbeddingProvenanceOut
         * @description How many stored vectors one model, revision and preprocessing produced.
         */
        EmbeddingProvenanceOut: {
            /** Model Id */
            model_id: string;
            /** Preprocessing Hash */
            preprocessing_hash: string;
            /** Revision */
            revision: string;
            /** Vectors */
            vectors: number;
        };
        /**
         * EmbeddingRepresentativenessReportOut
         * @description How unique and how representative the trunk's vectors of one kind are. Changes nothing.
         */
        EmbeddingRepresentativenessReportOut: {
            /** Compared */
            compared: number;
            /** Current */
            current: number;
            /** Digest */
            digest: string;
            /** Evidence Version */
            evidence_version: number;
            extraction: components["schemas"]["RegionExtractionOut"];
            /** Groups */
            groups: components["schemas"]["RepresentativenessGroupOut"][];
            /** Groups Total */
            groups_total: number;
            /** Kind */
            kind: string;
            limits: components["schemas"]["QualityLimitsOut"];
            /** Missing */
            missing: number;
            model: components["schemas"]["EmbeddingModelOut"];
            parameters: components["schemas"]["RepresentativenessParametersOut"];
            /** Reason */
            reason: string | null;
            /** Stale */
            stale: number;
            /** Status */
            status: string;
            /** Subject Id */
            subject_id: string;
            /** Truncated */
            truncated: boolean;
            /** Unusable */
            unusable: number;
            /** Version */
            version: number;
        };
        /**
         * EmbeddingRunOut
         * @description What an embedding request did, per subject in the order asked, with the counts.
         */
        EmbeddingRunOut: {
            /** Computed */
            computed: number;
            /** Excluded */
            excluded: number;
            model: components["schemas"]["EmbeddingModelOut"];
            /** Outcomes */
            outcomes: components["schemas"]["EmbeddingOutcomeOut"][];
            /** Reused */
            reused: number;
        };
        /**
         * EmbeddingSubjectKind
         * @enum {string}
         */
        EmbeddingSubjectKind: "asset" | "region";
        /**
         * EmbeddingSubsetReportOut
         * @description A recommended subset of the trunk's vectors: a preview only.
         */
        EmbeddingSubsetReportOut: {
            /** Baselines */
            baselines: components["schemas"]["SubsetQualityOut"][];
            /** Classes */
            classes: components["schemas"]["SubsetClassOut"][];
            /** Compared */
            compared: number;
            /** Current */
            current: number;
            /** Digest */
            digest: string;
            /** Evidence Version */
            evidence_version: number;
            extraction: components["schemas"]["RegionExtractionOut"];
            /** Kind */
            kind: string;
            /** Missing */
            missing: number;
            model: components["schemas"]["EmbeddingModelOut"];
            /** Note */
            note: string;
            parameters: components["schemas"]["SubsetParametersOut"];
            /** Picks */
            picks: components["schemas"]["SubsetPickOut"][];
            /** Preview */
            preview: boolean;
            quality: components["schemas"]["SubsetQualityOut"] | null;
            /** Reason */
            reason: string | null;
            /** Selected */
            selected: number;
            /** Stale */
            stale: number;
            /** Status */
            status: string;
            /** Subject Id */
            subject_id: string;
            /** Unusable */
            unusable: number;
            /** Version */
            version: number;
        };
        /**
         * ErrorBody
         * @description The one error shape this API emits, at every status.
         */
        ErrorBody: {
            /**
             * Code
             * @description Stable machine-readable code. Branch on this, not on the status.
             */
            code: string;
            /**
             * Detail
             * @description Extra structure whose shape depends on the code; absent when there is none.
             */
            detail?: {
                [key: string]: unknown;
            } | null;
            /**
             * Message
             * @description Human-readable sentence. Wording is not part of the contract.
             */
            message: string;
        };
        /**
         * ExactDuplicateGroupOut
         * @description Members holding identical bytes.
         */
        ExactDuplicateGroupOut: {
            /** Asset Ids */
            asset_ids: string[];
            /** Content Hash */
            content_hash: string;
        };
        /** ExcludedClassOut */
        ExcludedClassOut: {
            /** Annotations */
            annotations: number;
            /** Assets */
            assets: number;
            /** Name */
            name: string;
        };
        /**
         * ExecutorStatusOut
         * @description How the job executor is tuned. Every `value` is null when `problem` is set.
         */
        ExecutorStatusOut: {
            /** Problem */
            problem: string | null;
            /** Variables */
            variables: components["schemas"]["ExecutorVariableOut"][];
        };
        /**
         * ExecutorVariableOut
         * @description One executor knob: the environment variable, its value here, and its default.
         */
        ExecutorVariableOut: {
            /** Default */
            default: number;
            /** Name */
            name: string;
            /** Value */
            value: number | null;
        };
        /**
         * ExportCompatibilityOut
         * @description What one format would drop from one release, worked out before writing.
         *
         *     `target` names the trainer the release was judged for, and is null when it
         *     was judged against the format alone.
         */
        ExportCompatibilityOut: {
            class_selection?: components["schemas"]["ClassSelectionOut"] | null;
            /** Classes */
            classes: components["schemas"]["ClassCompatibilityOut"][];
            /** Compatible */
            compatible: boolean;
            /** Consent Required */
            consent_required: boolean;
            /** Degraded Annotations */
            degraded_annotations: number;
            /** Degraded Assets */
            degraded_assets: number;
            /** Dropped Modalities */
            dropped_modalities: components["schemas"]["ModalityCompatibilityOut"][];
            /** Excluded Annotations */
            excluded_annotations: number;
            /** Excluded Assets */
            excluded_assets: number;
            /** Format */
            format: string;
            /** Format Is Lossy */
            format_is_lossy: boolean;
            /** Format Notes */
            format_notes?: string[];
            /** Refusal */
            refusal?: string | null;
            /**
             * Release Id
             * Format: uuid
             */
            release_id: string;
            /** Target */
            target?: string | null;
            /** Uncarried */
            uncarried?: string[];
            /** Untagged Assets */
            untagged_assets: number;
        };
        /**
         * ExportTargetOut
         * @description One model a person can train on, and the installed format that writes for it.
         *
         *     `name` is what `POST /releases/{release_id}/export?target=` takes; `format`
         *     is the format it resolves to, one of `GET /formats`. `tasks` is the trainer's
         *     own vocabulary and may name tasks no geometry here can feed; `geometries` is
         *     what an export addressed to this target carries; `depth` says it carries
         *     images' depth maps.
         */
        ExportTargetOut: {
            /**
             * Depth
             * @default false
             */
            depth: boolean;
            /** Family */
            family: string;
            /** Format */
            format: string;
            /**
             * Geometries
             * @default []
             */
            geometries: string[];
            hints: components["schemas"]["PreprocessingHintsOut"];
            /** Label */
            label: string;
            /** Name */
            name: string;
            /**
             * Tasks
             * @default []
             */
            tasks: components["schemas"]["Task"][];
        };
        /**
         * ExportTargetPage
         * @description A page of export targets.
         */
        ExportTargetPage: {
            /** Items */
            items: components["schemas"]["ExportTargetOut"][];
            /** Total */
            total: number;
        };
        /**
         * FormatEvidenceOut
         * @description One recorded test behind a format's verification status.
         *
         *     `kind` is `fixture`, `schema`, `round_trip` or `independent_reader`. `test` is
         *     the pytest node that proves it. `gate` is where it runs: `python` (the default
         *     CI suite), `format-smoke` (CI with the optional format groups) or `opt-in`
         *     (only where a developer supplies data or tools; it does not count towards
         *     `validated`). `reader` and `external` describe an independent reader: a
         *     third-party library when `external` is true, a test-local parser written from
         *     the published format otherwise. `requires` names the optional dependency
         *     group the test needs.
         */
        FormatEvidenceOut: {
            /** External */
            external: boolean | null;
            /** Gate */
            gate: string;
            /** Kind */
            kind: string;
            /** Reader */
            reader: string | null;
            /** Requires */
            requires: string | null;
            /** Test */
            test: string;
        };
        /**
         * FormatMatrixOut
         * @description Every installed format plugin, once per direction, with its verification status.
         */
        FormatMatrixOut: {
            /** Descriptor Version */
            descriptor_version: number;
            /** Items */
            items: components["schemas"]["FormatMatrixRowOut"][];
            /** Total */
            total: number;
        };
        /**
         * FormatMatrixRowOut
         * @description One installed format plugin in one direction, and what is known about it.
         *
         *     `direction` is `export` or `import`; `availability` is `both`, `export_only`
         *     or `import_only`. `depth` is how a depth map is written or read, `exact` or
         *     `quantised`, and null for none. For an exporter, the geometries, `lossy` and `targets` are
         *     the plugin's own declarations; an importer declares none, so its geometries
         *     are the verification descriptor's record and `lossy` is null — an import
         *     reports what it drops per run. `status` is `validated` (a test CI runs backs
         *     it), `implemented` (recorded, but no test CI runs) or `no_recorded_evidence`
         *     (a plugin the descriptor does not cover, such as a third-party one).
         */
        FormatMatrixRowOut: {
            /** Aliases */
            aliases: string[];
            /** Availability */
            availability: string;
            /** Degraded Geometries */
            degraded_geometries: string[];
            /** Depth */
            depth?: string | null;
            /** Dialects */
            dialects: string[];
            /** Direction */
            direction: string;
            /** Evidence */
            evidence: components["schemas"]["FormatEvidenceOut"][];
            /** Format */
            format: string;
            /** Geometries */
            geometries: string[];
            /** Lossy */
            lossy: boolean | null;
            /** Modalities */
            modalities: string[];
            /** Notes */
            notes: string | null;
            /** Status */
            status: string;
            /** Targets */
            targets: string[];
            /** Task */
            task: string | null;
            /** Unsupported Geometries */
            unsupported_geometries: string[];
        };
        /**
         * FormatOut
         * @description An installed export format, and what it can express.
         */
        FormatOut: {
            /**
             * Degraded Geometries
             * @default []
             */
            degraded_geometries: string[];
            /** Depth */
            depth?: string | null;
            /**
             * Geometries
             * @default []
             */
            geometries: string[];
            /** Lossy */
            lossy: boolean;
            /**
             * Modalities
             * @default []
             */
            modalities: string[];
            /** Name */
            name: string;
            /**
             * Targets
             * @default []
             */
            targets: string[];
        };
        /**
         * FormatPage
         * @description A page of export formats.
         */
        FormatPage: {
            /** Items */
            items: components["schemas"]["FormatOut"][];
            /** Total */
            total: number;
        };
        /**
         * FrameOccurrenceOut
         * @description One position of a sequence source, and the asset that position decoded to.
         */
        FrameOccurrenceOut: {
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Position */
            position: number;
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
            /** Timestamp */
            timestamp: number | null;
        };
        /**
         * FrameOccurrencePage
         * @description A page of frame occurrences, in position order.
         */
        FrameOccurrencePage: {
            /** Items */
            items: components["schemas"]["FrameOccurrenceOut"][];
            /** Total */
            total: number;
        };
        /**
         * GeometryOut
         * @description One geometry an annotation can carry on this server.
         */
        GeometryOut: {
            name: components["schemas"]["GeometryType"];
        };
        /**
         * GeometryPage
         * @description A page of the geometries an annotation can carry.
         */
        GeometryPage: {
            /** Items */
            items: components["schemas"]["GeometryOut"][];
            /** Total */
            total: number;
        };
        /**
         * GeometryType
         * @enum {string}
         */
        GeometryType: "bbox" | "obb" | "polygon" | "mask" | "polyline" | "keypoints" | "cuboid_3d" | "polyline_3d" | "classification_tag";
        /**
         * HomeOut
         * @description Everything the workspace's front page asks for, in one answer.
         */
        HomeOut: {
            /** Activity */
            activity: components["schemas"]["ActivityEntryOut"][];
            /** Attention */
            attention: components["schemas"]["AttentionItemOut"][];
            /** Projects */
            projects: components["schemas"]["ProjectSummaryOut"][];
            resume: components["schemas"]["ResumeTargetOut"] | null;
            totals: components["schemas"]["WorkspaceTotalsOut"];
        };
        /**
         * ImageFormat
         * @description Every still-image encoding a dataset may contain. See the module docstring.
         *
         *     A ``StrEnum`` rather than a ``Literal``, unlike ``Asset.modality``, which
         *     nothing outside the kernel extends. This set is **frozen
         *     at JPEG and PNG**: acceptance is wider — anything Pillow decodes is read —
         *     but everything else is normalized into these two at ingest. It costs the
         *     persistence layer nothing — a ``StrEnum`` member *is* a ``str``, and the
         *     tables already store every other enum as ``String``.
         * @enum {string}
         */
        ImageFormat: "jpeg" | "png";
        /**
         * ImageSignalEvidenceOut
         * @description One flagged asset; `measured` and `threshold` are null when it could not be measured.
         */
        ImageSignalEvidenceOut: {
            /** Asset Id */
            asset_id: string;
            /** Measured */
            measured: number | null;
            /** Threshold */
            threshold: number | null;
        };
        /**
         * ImageSignalOut
         * @description Every asset that raised one code. Always `info`: a signal, not a confirmed defect.
         */
        ImageSignalOut: {
            /** Code */
            code: string;
            /** Count */
            count: number;
            /** Evidence */
            evidence: components["schemas"]["ImageSignalEvidenceOut"][];
            /** Message */
            message: string;
            /** Remedy */
            remedy: string;
            severity: components["schemas"]["QualitySeverity"];
            /** Truncated */
            truncated: boolean;
        };
        /**
         * ImageSignalReportOut
         * @description Image signals of a dataset's trunk. Read-only, deterministic, and without time.
         */
        ImageSignalReportOut: {
            /** Assets */
            assets: number;
            /** Flagged */
            flagged: number;
            limits: components["schemas"]["QualityLimitsOut"];
            /** Measured */
            measured: number;
            /** Signals */
            signals: components["schemas"]["ImageSignalOut"][];
            /** Skipped */
            skipped: number;
            /** Subject Id */
            subject_id: string;
            thresholds: components["schemas"]["ImageSignalThresholdsOut"];
            /** Truncated */
            truncated: boolean;
            /** Version */
            version: number;
        };
        /**
         * ImageSignalThresholdsOut
         * @description The thresholds a report was measured against.
         */
        ImageSignalThresholdsOut: {
            /** Max Aspect Ratio */
            max_aspect_ratio: number;
            /** Max Brightness */
            max_brightness: number;
            /** Max Clipped Fraction */
            max_clipped_fraction: number;
            /** Min Brightness */
            min_brightness: number;
            /** Min Contrast */
            min_contrast: number;
            /** Min Sharpness */
            min_sharpness: number;
            /** Min Short Edge */
            min_short_edge: number;
        };
        /**
         * InferenceComponentBody
         * @description One stage of a composite pipeline. `parameters` never hold a prompt's contents.
         */
        InferenceComponentBody: {
            /** Model Id */
            model_id: string;
            /** Model Revision */
            model_revision: string;
            /** Parameters */
            parameters?: {
                [key: string]: boolean | number | string;
            };
            /** Prompt */
            prompt?: string | null;
            /** Role */
            role: string;
            /** Runtime */
            runtime?: string | null;
            /** Task */
            task?: string | null;
        };
        /**
         * InferenceProvenanceOut
         * @description How a model produced a label. A null field was not recorded; it never means "none".
         */
        InferenceProvenanceOut: {
            /** Components */
            components?: components["schemas"]["InferenceComponentBody"][];
            /** Minimum Confidence */
            minimum_confidence?: number | null;
            /** Model Id */
            model_id: string;
            /** Model Revision */
            model_revision: string;
            /** Prompt */
            prompt: string | null;
            /** Runtime */
            runtime: string | null;
            /** Task */
            task: string | null;
        };
        /**
         * IngestFailureKind
         * @description What became of one item the run could not simply read, split by remedy.
         *
         *     An enum rather than a plain ``str``, on exactly ``SourceKind``'s terms: the
         *     set is closed, no writer outside this build produces a value, and the kernel
         *     branches on it. What makes it worth a type at all is that a report has to be
         *     **grouped**, not read — ``CorruptMedia``'s docstring is explicit that a
         *     report unable to separate the kinds would bury real data loss under ordinary
         *     operator noise, and a reason sentence cannot be grouped on.
         *
         *     There is no partial read: a run reads one file at a time and a file either
         *     decoded or did not. The kind that used to say "some of this clip reached your
         *     batch" went with server-side video decoding — a clip is materialized by a
         *     client now, and a materialization that stops halfway leaves an uncommitted
         *     ``VideoImport`` rather than a half-filled batch.
         * @enum {string}
         */
        IngestFailureKind: "unsupported" | "corrupt" | "unreadable" | "skipped";
        /**
         * IngestFailureOut
         * @description What became of one item the run could not simply read.
         */
        IngestFailureOut: {
            kind: components["schemas"]["IngestFailureKind"];
            /** Name */
            name: string;
            /** Reason */
            reason: string;
        };
        /**
         * IngestJobOut
         * @description One run of one source, and how far it has got.
         */
        IngestJobOut: {
            /** Batch Id */
            batch_id: string | null;
            /** Batch Name */
            batch_name: string | null;
            /** Error */
            error: string | null;
            /** Failures */
            failures: components["schemas"]["IngestFailureOut"][];
            /** Group Label */
            group_label: string | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Processed */
            processed: number;
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
            state: components["schemas"]["IngestState"];
            /** Total */
            total: number | null;
        };
        /**
         * IngestJobPage
         * @description A page of ingest jobs.
         */
        IngestJobPage: {
            /** Items */
            items: components["schemas"]["IngestJobOut"][];
            /** Total */
            total: number;
        };
        /**
         * IngestStart
         * @description What launching a run needs, which is almost nothing.
         */
        IngestStart: {
            /** Batch Id */
            batch_id?: string | null;
            /** Batch Name */
            batch_name?: string | null;
            /** Group Label */
            group_label?: string | null;
        };
        /**
         * IngestState
         * @description Lifecycle: pending -> running -> (completed | failed) -> running.
         *
         *     ``IngestService`` owns the moves; ``INGEST_TRANSITIONS`` below is the whole
         *     of what is legal.
         * @enum {string}
         */
        IngestState: "pending" | "running" | "completed" | "failed";
        /**
         * IntegrityCheckOut
         * @description A connection's snapshot re-read: which job, how far, and how it ended.
         *
         *     `WeightDownloadOut`'s sibling over the same files, and present on the same
         *     terms: whenever a check has ever been asked for on this connection, describing
         *     the most recent one. It is how a client shows a run it did not itself start —
         *     a reload, a second tab, another machine, or `visionset inference
         *     check-integrity` in a terminal — rather than a job id somebody happened to
         *     keep.
         *
         *     Polling it never affects the run. The job is dispatched to a worker process
         *     the server owns; no client disconnect cancels or pauses it.
         *
         *     **Files, where a download counts bytes.** A check owns its loop and knows how
         *     many files the revision names before it opens the first one, so it reports
         *     what it actually counts. Neither borrows the other's name.
         *
         *     **The verdict is not here.** A pass leaves `setup_state` at `ready`; a failure
         *     has already recorded its verdict and stood the connection down by the time
         *     `state` says `failed`. So what a reader acts on is the connection's own state
         *     and the actions it now declares, and what this adds is the sentence saying
         *     why.
         */
        IntegrityCheckOut: {
            /** Error */
            error: string | null;
            /** Error Code */
            error_code: string | null;
            /** Files Read */
            files_read: number;
            /** Files Total */
            files_total: number | null;
            /**
             * Job Id
             * Format: uuid
             */
            job_id: string;
            state: components["schemas"]["BackgroundJobState"];
        };
        /**
         * ItemFailureOut
         * @description One item a job could not process, and why.
         */
        ItemFailureOut: {
            /** Name */
            name: string;
            /** Reason */
            reason: string;
        };
        /**
         * JobAction
         * @description What can be asked of an annotation job. Declaration order is display order.
         * @enum {string}
         */
        JobAction: "start" | "pre_label" | "complete" | (string & {});
        /**
         * JobAssign
         * @description The name to record for this job, or null to clear it.
         */
        JobAssign: {
            /** Assignee */
            assignee: string | null;
        };
        /**
         * JobOut
         * @description One annotator's unit of work over a segment of a batch, and its most recent
         *     pre-labeling run, `null` where none ever ran.
         */
        JobOut: {
            /** Allowed Actions */
            allowed_actions: components["schemas"]["JobAction"][];
            /** Asset Count */
            asset_count: number;
            /** Assignee */
            assignee: string | null;
            /**
             * Batch Id
             * Format: uuid
             */
            batch_id: string;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            pre_label_run: components["schemas"]["PreLabelRunOut"] | null;
            state: components["schemas"]["AnnotationJobState"];
        };
        /**
         * JobPage
         * @description A page of annotation jobs.
         */
        JobPage: {
            /** Items */
            items: components["schemas"]["JobOut"][];
            /** Total */
            total: number;
        };
        /**
         * JobPreLabelRequest
         * @description A pre-label request for one job, which may narrow the run to a window of its assets.
         */
        JobPreLabelRequest: {
            asset_range?: components["schemas"]["PreLabelRangeBody"] | null;
            /** Class Minimum Confidence */
            class_minimum_confidence?: {
                [key: string]: number;
            } | null;
            /**
             * Connection Id
             * Format: uuid
             */
            connection_id: string;
            /** Geometries */
            geometries?: components["schemas"]["GeometryType"][] | null;
            label_policy?: components["schemas"]["LabelPolicy"] | null;
            /** Minimum Confidence */
            minimum_confidence?: number | null;
            /** Prompt */
            prompt?: string | null;
            /**
             * Replace Model Labels
             * @default false
             */
            replace_model_labels: boolean;
            /** Task */
            task?: string | null;
        };
        JsonValue: unknown;
        /**
         * KeyframeBody
         * @description A seed as the run read it; `revision` is its label's content at that moment.
         */
        KeyframeBody: {
            /**
             * Annotation Id
             * Format: uuid
             */
            annotation_id: string;
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            geometry_type: components["schemas"]["GeometryType"];
            /** Label Class */
            label_class: string;
            /**
             * Occurrence Id
             * Format: uuid
             */
            occurrence_id: string;
            /** Position */
            position: number;
            /** Revision */
            revision: string;
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
        };
        /**
         * KeyframeRefBody
         * @description A confirmed label at one occurrence, to seed the run from.
         */
        KeyframeRefBody: {
            /**
             * Annotation Id
             * Format: uuid
             */
            annotation_id: string;
            /**
             * Occurrence Id
             * Format: uuid
             */
            occurrence_id: string;
        };
        /**
         * KeypointSpecBody
         * @description The named points of a keypoints class, in order, and the edges joining them.
         *
         *     `names[i]` names point `i` of every keypoints annotation of the class, so an
         *     annotation carries exactly one point per name, in this order. Names are
         *     stripped, never blank, and unique ignoring case. `skeleton` lists undirected
         *     edges as pairs of indices into `names`: an edge joins two different points
         *     and no pair appears twice in either order. It says how the points are drawn
         *     and constrains no coordinate.
         */
        KeypointSpecBody: {
            /** Names */
            names: string[];
            /**
             * Skeleton
             * @default []
             */
            skeleton: [
                number,
                number
            ][];
        };
        /**
         * KeypointsBody
         * @description At least one keypoint as finite `(x, y)` asset pixels, in order.
         *
         *     The position in `points` is the keypoint's identity. When the class declares
         *     a keypoint spec, `points` carries exactly one point per name, in the spec's
         *     order, or the write is refused with `KEYPOINT_COUNT_MISMATCH`; without one,
         *     any count of at least one is accepted. Points are never reordered, padded or
         *     truncated. `visibility` follows the polyline's rules exactly: one state per
         *     point (0 unlabeled, 1 occluded, 2 visible), or absent; never null.
         */
        KeypointsBody: {
            /** Points */
            points: [
                number,
                number
            ][];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "keypoints";
            /** Visibility */
            visibility?: components["schemas"]["VertexVisibility"][];
        };
        /**
         * KeypointsGeometry
         * @description An ordered set of at least one ``(x, y)`` keypoint in pixels.
         *
         *     **The position in the list is the keypoint's identity.** When the class
         *     declares a :class:`~visionset.kernel.domain.schema.KeypointSpec`, point ``i``
         *     is the keypoint the spec names at ``i`` and the count must equal the spec's;
         *     that rule needs the schema, so the annotation writer checks it. Nothing ever
         *     sorts, deduplicates or truncates the list: two keypoints may share a pixel.
         *
         *     Coordinates are finite. ``visibility`` is the polyline's optional
         *     :class:`VertexVisibility` field under the same validator, one state per
         *     point, so an unlabeled keypoint keeps its slot and says so with ``0``.
         */
        KeypointsGeometry: {
            /** Points */
            points: [
                number,
                number
            ][];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "keypoints";
            /** Visibility */
            visibility?: components["schemas"]["VertexVisibility"][];
        };
        /**
         * LabelClassBody
         * @description One labelable class, and the geometries an annotation of it may carry.
         */
        LabelClassBody: {
            /**
             * Attributes
             * @default []
             */
            attributes: components["schemas"]["AttributeBody"][];
            /** Color */
            color?: string | null;
            /** Geometries */
            geometries: components["schemas"]["GeometryType"][];
            keypoints?: components["schemas"]["KeypointSpecBody"] | null;
            /** Name */
            name: string;
            text?: components["schemas"]["TextSpecBody"] | null;
        };
        /**
         * LabelKind
         * @description A row of the published compatibility table: one kind of label a dataset can hold.
         *
         *     Open on the wire because it travels only as a recipe preset's list of the
         *     kinds it serves, which a client renders member by member.
         * @enum {string}
         */
        LabelKind: "classification" | "bbox" | "obb" | "polygon" | "mask" | "lane" | "keypoints" | "image_3d" | "scan" | "text" | "panoptic" | (string & {});
        /**
         * LabelPolicy
         * @description How many whole-image tags a classifier may answer per image.
         *
         *     ``MULTI_LABEL`` answers every class scoring at least the floor.
         *     ``SINGLE_LABEL`` answers at most one: the highest-scoring class, only if it
         *     reaches the floor, ties going to the class asked first. A model that does
         *     not classify ignores it.
         * @enum {string}
         */
        LabelPolicy: "single_label" | "multi_label";
        /**
         * Liveness
         * @description What can be proven about the process a ``running`` row names.
         *
         *     ``unknown`` is never read as dead: a row with no owner process, a worker
         *     spelled some other way, another machine's process, or a probe the platform
         *     refused all land here.
         * @enum {string}
         */
        Liveness: "alive" | "gone" | "unknown";
        /**
         * LossPolicy
         * @description Whether an augmentation can cut a label it supports down or away.
         *
         *     ``lossless`` never does, over every geometry it declares. ``lossy`` may,
         *     and a recipe holding it asks for the same explicit consent a cropping
         *     resize does.
         * @enum {string}
         */
        LossPolicy: "lossless" | "lossy";
        /**
         * MaskBody
         * @description A binary pixel mask over the whole asset, as COCO compressed RLE.
         *
         *     `size` is `[height, width]` in pixels and must equal the asset's pixel
         *     dimensions (422 `ANNOTATION_GEOMETRY_OUT_OF_BOUNDS` otherwise); each side is at most
         *     32768 and the area at most 100000000 pixels. `counts` is the COCO compressed
         *     RLE string — runs over the pixels in column-major order, first run
         *     background, `1` foreground — at most 1048576 characters, and its runs must
         *     sum to exactly `height * width`. A malformed or oversized mask is 422
         *     `VALIDATION_ERROR`. A stored mask is canonical, so a response may spell
         *     `counts` differently from the request and still hold the same pixels. An
         *     all-background mask is valid. Uncompressed run lists are not accepted here.
         */
        MaskBody: {
            /** Counts */
            counts: string;
            /** Size */
            size: [
                number,
                number
            ];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "mask";
        };
        /**
         * MaskGeometry
         * @description A binary pixel mask over the whole asset, run-length encoded inline.
         *
         *     ``size`` is ``(height, width)`` in pixels — COCO's order — and must equal
         *     the asset's pixel dimensions, so a mask has no origin or scale of its own:
         *     pixel ``(x, y)`` of the mask is pixel ``(x, y)`` of the asset. Each side is
         *     between 1 and :data:`~visionset.kernel.domain.rle.MAX_MASK_SIDE` and the
         *     area at most :data:`~visionset.kernel.domain.rle.MAX_MASK_PIXELS`.
         *
         *     ``counts`` is COCO's compressed RLE string, its canonical form at most
         *     :data:`~visionset.kernel.domain.rle.MAX_MASK_COUNTS_LENGTH` characters,
         *     over the pixels in column-major order, first run background, ``1`` foreground; see
         *     :mod:`~visionset.kernel.domain.rle`. It is validated against ``size`` on
         *     construction — the runs must sum to exactly ``height * width`` — and
         *     re-encoded canonically, so equal masks always carry equal ``counts`` and a
         *     read may spell a mask differently from a non-canonical write. An all
         *     background mask is valid, and holes and disconnected regions are simply
         *     pixels: nothing about a mask's topology is lost.
         *
         *     One mask is one annotation of one class. A semantic class-id map becomes
         *     one mask per class present; see
         *     :func:`~visionset.kernel.domain.raster_mask.split_class_map`.
         */
        MaskGeometry: {
            /** Counts */
            counts: string;
            /** Size */
            size: [
                number,
                number
            ];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "mask";
        };
        /**
         * ModalityCompatibilityOut
         * @description The assets of one modality a format cannot write, counted whole.
         */
        ModalityCompatibilityOut: {
            /** Annotations */
            annotations: number;
            /** Assets */
            assets: number;
            /**
             * Modality
             * @enum {string}
             */
            modality: "image" | "point_cloud";
            /** Reason */
            reason: string;
        };
        /**
         * ModelCapability
         * @description What a connection's model can be asked for: the kind of prompt it takes.
         * @enum {string}
         */
        ModelCapability: "point_suggest" | "text_detect" | "class_list" | "unprompted" | "box_suggest" | "text_recognize" | "visual_prompt" | (string & {});
        /**
         * ModelOrigin
         * @description Where a connection's weights come from — who published them, not who runs them.
         *
         *     A different axis from ``ConnectionType`` (where the model *runs*) and from
         *     ``provider_id`` (which *driver* runs it): a hub checkpoint served locally and
         *     the same checkpoint behind somebody's endpoint share an origin and nothing
         *     else. Closed, on ``ConnectionType``'s test: a caller states it on creation,
         *     so a client must be able to enumerate what it may send, and the set grows
         *     only by a deliberate kernel change — the next origin is exactly that change.
         * @enum {string}
         */
        ModelOrigin: "huggingface" | "custom" | "robomous";
        /**
         * NearDuplicateBody
         * @description Compare the dataset's images, or its regions, by their current stored vectors.
         */
        NearDuplicateBody: {
            /**
             * Candidates
             * @default 10
             */
            candidates: number;
            /**
             * Context Margin
             * @default 0.1
             */
            context_margin: number;
            /** @default asset */
            kind: components["schemas"]["EmbeddingSubjectKind"];
            /**
             * Limit
             * @default 50
             */
            limit: number;
            /**
             * Mask Outside
             * @default false
             */
            mask_outside: boolean;
            /**
             * Min Side
             * @default 32
             */
            min_side: number;
            /** Release Id */
            release_id?: string | null;
            /**
             * Square
             * @default true
             */
            square: boolean;
            /**
             * Threshold
             * @default 0.95
             */
            threshold: number;
        };
        /**
         * NearDuplicateGroupOut
         * @description Subjects every pair of which is at least the threshold, and each pair's score.
         */
        NearDuplicateGroupOut: {
            /** Chained */
            chained: boolean;
            /** Max Score */
            max_score: number;
            /** Members */
            members: components["schemas"]["NearDuplicateSubjectOut"][];
            /** Min Score */
            min_score: number;
            /** Pairs */
            pairs: components["schemas"]["NearDuplicatePairOut"][];
        };
        /**
         * NearDuplicatePairOut
         * @description Two compared vectors and their cosine.
         */
        NearDuplicatePairOut: {
            left: components["schemas"]["NearDuplicateSubjectOut"];
            right: components["schemas"]["NearDuplicateSubjectOut"];
            /** Score */
            score: number;
        };
        /**
         * NearDuplicateSubjectOut
         * @description One compared vector: an image, or a region on a frame occurrence when it names one.
         */
        NearDuplicateSubjectOut: {
            /** Annotation Id */
            annotation_id: string | null;
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /** Key */
            key: string;
            /** Occurrence Id */
            occurrence_id: string | null;
        };
        /**
         * NearDuplicatesOut
         * @description Exact duplicates by content digest and near duplicates by cosine. Changes nothing.
         */
        NearDuplicatesOut: {
            /** Bridges */
            bridges: components["schemas"]["NearDuplicatePairOut"][];
            /** Bridges Total */
            bridges_total: number;
            /** Candidates */
            candidates: number;
            /** Evidence Revision */
            evidence_revision: string;
            /** Exact */
            exact: components["schemas"]["ExactDuplicateGroupOut"][];
            /** Exact Total */
            exact_total: number;
            extraction: components["schemas"]["RegionExtractionOut"] | null;
            /** Groups */
            groups: components["schemas"]["NearDuplicateGroupOut"][];
            /** Groups Total */
            groups_total: number;
            /** Identity */
            identity: string;
            /** Index Version */
            index_version: number;
            /** Metric */
            metric: string;
            model: components["schemas"]["EmbeddingModelOut"];
            /** Saturated */
            saturated: number;
            scope: components["schemas"]["SimilarityScopeOut"];
            /** Score */
            score: string;
            /** Subject Kind */
            subject_kind: string;
            /** Threshold */
            threshold: number;
            /** Truncated */
            truncated: boolean;
            /** Unembedded */
            unembedded: number;
            /** Vectors */
            vectors: number;
            /** Version */
            version: number;
        };
        /**
         * ObbBody
         * @description A rotated rectangle in asset pixels: centre, side lengths and angle.
         *
         *     `cx`, `cy` are the centre; `width` and `height` are strictly positive; the
         *     width side runs along `(cos angle, sin angle)` with `angle` in radians and
         *     y down, so a positive angle turns clockwise on screen. Every value must be
         *     finite. A stored box is canonical: `width >= height` (sides swapped and
         *     `pi/2` added to the angle otherwise), `angle` in `[-pi/2, pi/2)`, and a
         *     square's angle in `[-pi/4, pi/4)`. A response may therefore spell a box
         *     differently from the request that wrote it, and still draw the same pixels.
         */
        ObbBody: {
            /** Angle */
            angle: number;
            /** Cx */
            cx: number;
            /** Cy */
            cy: number;
            /** Height */
            height: number;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "obb";
            /** Width */
            width: number;
        };
        /**
         * ObbGeometry
         * @description A rotated rectangle in pixels: a centre, a size and an angle.
         *
         *     ``cx`` and ``cy`` are the rectangle's centre, ``width`` and ``height`` its
         *     side lengths, every one in the asset's pixel frame (x right, y down), and
         *     ``angle`` the direction of the width side in radians: the width side runs
         *     along ``(cos angle, sin angle)`` and the height side along
         *     ``(-sin angle, cos angle)``, so a positive angle turns clockwise on screen.
         *     ``width`` and ``height`` must be strictly positive and every value finite.
         *
         *     One rectangle has many spellings — adding ``pi`` to the angle, or swapping
         *     the sides and adding ``pi/2``, draws the same pixels — so every value is
         *     stored in one canonical form, applied on construction:
         *
         *     1. when ``width < height`` the sides swap and ``angle`` gains ``pi/2``, so
         *        ``width >= height`` always;
         *     2. ``angle`` is reduced modulo ``pi`` into ``[-pi/2, pi/2)``;
         *     3. a square (``width == height``) reduces it further, modulo ``pi/2``
         *        into ``[-pi/4, pi/4)``;
         *     4. a negative zero angle is stored as ``0.0``.
         *
         *     Equivalent spellings therefore serialize to the same bytes up to the
         *     rounding of the reduction itself, and a canonical value is a fixed point.
         *     :func:`obb_corners` gives the four corners, which are the rectangle exactly.
         *
         *     A sibling of :class:`BboxGeometry`, never a subclass: an axis-aligned box
         *     is a different claim, and no ``case BboxGeometry()`` may reach this by
         *     inheritance. Reducing one to an axis-aligned box always loses the angle.
         */
        ObbGeometry: {
            /** Angle */
            angle: number;
            /** Cx */
            cx: number;
            /** Cy */
            cy: number;
            /** Height */
            height: number;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "obb";
            /** Width */
            width: number;
        };
        /**
         * ObservationCreate
         * @description An occurrence for the track to observe, and the annotation drawn there.
         */
        ObservationCreate: {
            /**
             * Annotation Id
             * Format: uuid
             */
            annotation_id: string;
            /**
             * Occurrence Id
             * Format: uuid
             */
            occurrence_id: string;
        };
        /**
         * ObservationsRemove
         * @description The occurrences whose observations leave the track, all together or not at all.
         */
        ObservationsRemove: {
            /** Occurrence Ids */
            occurrence_ids: string[];
        };
        /**
         * ObservedLabelOut
         * @description An annotation of this asset a track observes, and the class that track keeps it to.
         */
        ObservedLabelOut: {
            /**
             * Annotation Id
             * Format: uuid
             */
            annotation_id: string;
            /** Label Class */
            label_class: string;
            /**
             * Track Id
             * Format: uuid
             */
            track_id: string;
        };
        /** OccurrenceRefOut */
        OccurrenceRefOut: {
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /** Occurrence Id */
            occurrence_id: string | null;
        };
        /**
         * OccurrenceRefPage
         * @description Occurrences behind a selection, by asset then occurrence id.
         */
        OccurrenceRefPage: {
            /** Items */
            items: components["schemas"]["OccurrenceRefOut"][];
            /** Total */
            total: number;
        };
        /**
         * OfferOut
         * @description One question a model answers: a task, the prompt it is asked with, its shapes.
         *
         *     Indivisible: a model offering boxes for words and masks for a point does not
         *     answer boxes for a point, so a client filters on offers whole and never pairs
         *     a task from one with a prompt or a shape from another.
         */
        OfferOut: {
            /** Modality */
            modality: string;
            /** Produces */
            produces: components["schemas"]["GeometryType"][];
            /** Prompt */
            prompt: string;
            /** Task */
            task: string;
        };
        /**
         * OriginComponentBody
         * @description A pipeline stage and the connection that ran it.
         */
        OriginComponentBody: {
            component: components["schemas"]["InferenceComponentBody"];
            /**
             * Connection Id
             * Format: uuid
             */
            connection_id: string;
        };
        /**
         * OutlierMethod
         * @enum {string}
         */
        OutlierMethod: "lof" | "knn";
        /**
         * OutlierParametersOut
         * @description How the vectors were judged.
         */
        OutlierParametersOut: {
            /** K */
            k: number;
            /** Max Knn Distance */
            max_knn_distance: number;
            /** Max Lof */
            max_lof: number;
            /** Method */
            method: string;
        };
        /**
         * ParameterKind
         * @description The JSON type an augmentation parameter takes.
         * @enum {string}
         */
        ParameterKind: "float" | "int" | "bool";
        /**
         * PipelineStageOut
         * @description One stage, and what its connection runs now.
         */
        PipelineStageOut: {
            /**
             * Connection Id
             * Format: uuid
             */
            connection_id: string;
            /** Id */
            id: string;
            /** Model Id */
            model_id: string;
            /** Model Revision */
            model_revision: string;
            role: components["schemas"]["ComponentRole"];
        };
        /**
         * PipelineValidateRequest
         * @description A pipeline specification to check, and the prompt kind its detector would be asked with.
         */
        PipelineValidateRequest: {
            /** Pipeline */
            pipeline: unknown;
            /** Prompt */
            prompt?: string | null;
        };
        /**
         * PipelineValidationOut
         * @description A pipeline every check passed. Its id is the SHA-256 of the canonical specification.
         */
        PipelineValidationOut: {
            /** Pipeline Id */
            pipeline_id: string;
            /** Produces */
            produces: components["schemas"]["GeometryType"][];
            /** Prompt */
            prompt: string;
            /** Stages */
            stages: components["schemas"]["PipelineStageOut"][];
        };
        /**
         * PointCloudBoundsOut
         * @description The box a scan's points span, in its source's declared frame and unit.
         */
        PointCloudBoundsOut: {
            /** Maximum */
            maximum: [
                number,
                number,
                number
            ];
            /** Minimum */
            minimum: [
                number,
                number,
                number
            ];
        };
        /**
         * PointCloudFormat
         * @description Every point-cloud encoding a directory ingest reads, decided by the header bytes.
         *
         *     Headered formats only, because ingest never trusts a suffix: a KITTI
         *     ``.bin`` has no header to sniff and arrives through a format importer.
         * @enum {string}
         */
        PointCloudFormat: "pcd" | "ply";
        /**
         * PointCloudMetadataOut
         * @description What one scan turned out to be: its encoding, its points, where they lie.
         */
        PointCloudMetadataOut: {
            bounds: components["schemas"]["PointCloudBoundsOut"];
            /** Fields */
            fields: string[];
            format: components["schemas"]["PointCloudFormat"];
            /** Point Count */
            point_count: number;
        };
        /**
         * PolygonBody
         * @description A closed polygon of at least three points. The closing edge is implicit.
         */
        PolygonBody: {
            /** Points */
            points: [
                number,
                number
            ][];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "polygon";
        };
        /**
         * PolygonGeometry
         * @description A closed polygon, as at least three ``(x, y)`` vertices.
         *
         *     The closing edge is implicit: the last point joins the first, and repeating
         *     the first point at the end is NOT expected. Self-intersection is not
         *     validated — M1 accepts any ring of three or more points, and rejecting
         *     degenerate shapes is left to a later milestone.
         */
        PolygonGeometry: {
            /** Points */
            points: [
                number,
                number
            ][];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "polygon";
        };
        /**
         * Polyline3DBody
         * @description An open path of at least two `(x, y, z)` points, in order.
         *
         *     On an image, points are metres in the camera sensor frame (x right, y down,
         *     z forward), read against the asset's effective calibration; with none the
         *     write is refused with `CALIBRATION_MISSING`. On a point-cloud scan they are
         *     in the frame its source declares (`lidar_flu`, `lidar_rfu`, `camera_rdf`)
         *     and need no calibration; a source declaring no frame is `CALIBRATION_MISSING`.
         *     No image-frame bounds check applies. `visibility` follows the 2D polyline's
         *     rules exactly.
         */
        Polyline3DBody: {
            /** Points */
            points: [
                number,
                number,
                number
            ][];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "polyline_3d";
            /** Visibility */
            visibility?: components["schemas"]["VertexVisibility"][];
        };
        /**
         * Polyline3DGeometry
         * @description An open path of at least two ``(x, y, z)`` vertices in its asset's 3D frame.
         *
         *     A sibling of :class:`PolylineGeometry`, never a subclass: every
         *     ``case PolylineGeometry()`` and ``isinstance`` check reads 2D pixel points,
         *     and a 3D path must not reach one by inheritance.
         *
         *     On an image, points are metres in the camera's OpenCV frame (x right, y down,
         *     z forward; see :mod:`~visionset.kernel.domain.calibration`), read against the
         *     asset's effective calibration. On a point-cloud scan they are in the frame
         *     its source declares, in that scan's units, and need no calibration. Either
         *     way no image-frame bounds check applies: a point behind the camera, or
         *     outside the frame, is a legal 3D label. The path rules are the 2D
         *     polyline's — ordered, degenerate only when every point is the same point —
         *     and ``visibility`` is the same :class:`VertexVisibility` field under the
         *     same validator.
         */
        Polyline3DGeometry: {
            /** Points */
            points: [
                number,
                number,
                number
            ][];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "polyline_3d";
            /** Visibility */
            visibility?: components["schemas"]["VertexVisibility"][];
        };
        /**
         * PolylineBody
         * @description An open path of at least two points, in order. Nothing joins the ends.
         *
         *     `visibility` is one state per point — the integer 0 unlabeled, 1 occluded,
         *     2 visible — or absent when nobody said; never null. A geometry is replaced
         *     whole, so an update that leaves it out clears it: resend it to keep it. One
         *     whose length differs from `points` is refused.
         */
        PolylineBody: {
            /** Points */
            points: [
                number,
                number
            ][];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "polyline";
            /** Visibility */
            visibility?: components["schemas"]["VertexVisibility"][];
        };
        /**
         * PolylineGeometry
         * @description An open path, as at least two ``(x, y)`` vertices in order.
         *
         *     The contrast with :class:`PolygonGeometry` is the whole definition: a polygon
         *     is a *ring* whose closing edge is implicit, and a polyline is a *path* whose
         *     ends stay apart. Nothing joins the last point to the first, and a caller that
         *     repeats the first point at the end has drawn a closed path — which is a legal
         *     polyline, and not the same value as the polygon with those vertices.
         *
         *     **The order of the points is the geometry**, not an incidental detail of how
         *     they were collected. A lane runs from one end to the other, and reversing the
         *     list is a different annotation of the same pixels. There is nothing to
         *     validate in that — an ordered sequence is ordered — which is worth saying
         *     because the ordering rule a lane *format* wants is a different rule: TuSimple
         *     requires points sorted by ascending Y, and :mod:`visionset.formats.lanes`
         *     enforces that at the boundary where it applies. Putting it here would make one
         *     format's invariant a condition of storing a lane at all, and would refuse
         *     every horizontal path in a domain that has no idea what a road is.
         *
         *     Degeneracy is refused in exactly one case, the analogue of the zero-area box
         *     :class:`BboxGeometry` already declines: a path whose points are all the same
         *     point has no length and describes nothing. Consecutive duplicates within a
         *     longer path are left alone — they arrive from real digitizers and from honest
         *     resampling, and they cost a renderer nothing — and self-intersection is not
         *     validated here for the same reason it is not validated for a polygon.
         *
         *     ``visibility`` is optional per-vertex data, one :class:`VertexVisibility` per
         *     point and in the same order. ``None`` means *nobody said*, which is a
         *     different claim from every vertex visible, and it is **omitted** from every
         *     serialization rather than written as ``null`` — so a polyline without it
         *     dumps to exactly the bytes it did before the field existed, and every
         *     manifest hash over such content is unchanged. The omission depends on the
         *     value, never on how the model was constructed, which is what keeps
         *     :func:`~visionset.kernel.domain.release.canonical_bytes` stable across a
         *     round trip. A transform that moves points keeps the list aligned; one that
         *     reversed the path would have to reverse it too.
         */
        PolylineGeometry: {
            /** Points */
            points: [
                number,
                number
            ][];
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            type: "polyline";
            /** Visibility */
            visibility?: components["schemas"]["VertexVisibility"][];
        };
        /**
         * PreLabelAbandonRequest
         * @description The pre-labeling run to abandon, exactly as `JobOut.pre_label_run` showed it.
         *
         *     `run_id` is that run's `job_id` and `owner` its `owner`. Either no longer
         *     matching the job's running run answers 409 `PRE_LABEL_RUN_STALE`, so a
         *     decision made on an old reading never settles a newer run.
         */
        PreLabelAbandonRequest: {
            /** Owner */
            owner: string;
            /**
             * Run Id
             * Format: uuid
             */
            run_id: string;
        };
        /**
         * PreLabelClassGeometryOut
         * @description One asked class, and the shapes a run writes it in.
         */
        PreLabelClassGeometryOut: {
            /** Geometries */
            geometries: components["schemas"]["GeometryType"][];
            /** Name */
            name: string;
        };
        /**
         * PreLabelConfirmationOut
         * @description What one bulk confirmation of a job's pre-labeled frames did.
         *
         *     `confirmed` are the frames moved `pre_labeled` -> `annotated`, the `confirm`
         *     edge, in job order; their labels keep `provenance: "model"`. `below_threshold`
         *     and `unscored` count the `pre_labeled` frames a `min_confidence` passed over:
         *     a model score under it, or a model label with no score at all.
         *     `not_model_labeled` counts those passed over whatever the threshold: no label,
         *     or one a model did not write.
         */
        PreLabelConfirmationOut: {
            /** Below Threshold */
            below_threshold: number;
            /** Confirmed */
            confirmed: string[];
            /**
             * Job Id
             * Format: uuid
             */
            job_id: string;
            /** Min Confidence */
            min_confidence: number | null;
            /** Not Model Labeled */
            not_model_labeled: number;
            /** Unscored */
            unscored: number;
        };
        /**
         * PreLabelConfirmationSet
         * @description Which pre-labeled frames to confirm: all of them, or those a threshold vouches for.
         */
        PreLabelConfirmationSet: {
            /** Min Confidence */
            min_confidence?: number | null;
        };
        /**
         * PreLabelExclusionOut
         * @description A class in a batch's pinned schema that a pre-labeling run will not ask for.
         *
         *     Both reasons are properties of the class as the schema declares it read
         *     against the model's `produces`, so the remedy is a schema edit or a
         *     different model: give the class one of the shapes the model answers in, or
         *     drop the `required` flag from the attribute a prediction cannot supply.
         *
         *     `reasons` can carry both at once, and every reason that holds is listed —
         *     a class told only that it admits no shape the model produces, then given
         *     one, would otherwise stay silently absent from the next run's prompt.
         */
        PreLabelExclusionOut: {
            /** Conflicts With */
            conflicts_with: string[];
            /** Name */
            name: string;
            /** Reasons */
            reasons: components["schemas"]["PreLabelExclusionReason"][];
        };
        /**
         * PreLabelExclusionReason
         * @description Why a schema's class is not among the words a run asks for.
         *
         *     Open because it travels as a list a client renders member by member rather
         *     than switches on: a release that finds a third way a class cannot hold a
         *     detection must not cost an older client the whole plan, and the class it
         *     names is visibly left out whether or not that client can word the reason.
         * @enum {string}
         */
        PreLabelExclusionReason: "no_producible_geometry" | "required_attribute" | "name_collision" | "incompatible_skeleton" | "not_a_text_class" | (string & {});
        /**
         * PreLabelFanOutItemOut
         * @description One job's row in a launch that fanned out over several.
         */
        PreLabelFanOutItemOut: {
            /**
             * Annotation Job Id
             * Format: uuid
             */
            annotation_job_id: string;
            /**
             * Batch Id
             * Format: uuid
             */
            batch_id: string;
            /** Batch Name */
            batch_name: string;
            job: components["schemas"]["BackgroundJobOut"];
            /** Joined */
            joined: boolean;
        };
        /**
         * PreLabelFanOutOut
         * @description Every job the launch fanned out over, one row each, in batch then segment order.
         */
        PreLabelFanOutOut: {
            /** Items */
            items: components["schemas"]["PreLabelFanOutItemOut"][];
            /** Total */
            total: number;
        };
        /**
         * PreLabelPlanOut
         * @description The words a run would ask a model for over this batch, and the shapes it would write.
         *
         *     A run's prompt is the batch's schema, narrowed to the classes the
         *     model's declared shapes can be written as. That narrowing is invisible in
         *     the run's result — a schema whose `vehicle` class requires a `color`
         *     attribute yields no vehicles and no explanation — so it is published here,
         *     before a run starts, with the left-out classes named beside the asked-for
         *     ones.
         *
         *     Every class the schema declares appears in exactly one of the two
         *     lists, both in the schema's own declaration order. A batch whose schema has
         *     no askable class at all is refused rather than answered with an empty
         *     `asked_classes`: pre-labeling it is impossible, not merely unproductive.
         */
        PreLabelPlanOut: {
            /** Asked Classes */
            asked_classes: string[];
            /** Class Geometries */
            class_geometries: components["schemas"]["PreLabelClassGeometryOut"][];
            /** Excluded Classes */
            excluded_classes: components["schemas"]["PreLabelExclusionOut"][];
            /** Produces */
            produces: components["schemas"]["GeometryType"][];
            /** Prompt */
            prompt: string;
            /** Schema Pinned */
            schema_pinned: boolean;
            /** Schema Version */
            schema_version: number;
            /** Tasks */
            tasks: string[];
        };
        /**
         * PreLabelRangeBody
         * @description A window over one job's assets, in the job's stored membership order.
         */
        PreLabelRangeBody: {
            /** Count */
            count: number;
            /** Start */
            start: number;
        };
        /**
         * PreLabelRequest
         * @description Which model should pre-label this batch, how sure it has to be, and whether it
         *     may replace its own earlier labels.
         */
        PreLabelRequest: {
            /** Class Minimum Confidence */
            class_minimum_confidence?: {
                [key: string]: number;
            } | null;
            /**
             * Connection Id
             * Format: uuid
             */
            connection_id: string;
            /** Geometries */
            geometries?: components["schemas"]["GeometryType"][] | null;
            label_policy?: components["schemas"]["LabelPolicy"] | null;
            /** Minimum Confidence */
            minimum_confidence?: number | null;
            /** Prompt */
            prompt?: string | null;
            /**
             * Replace Model Labels
             * @default false
             */
            replace_model_labels: boolean;
            /** Task */
            task?: string | null;
        };
        /**
         * PreLabelRunOut
         * @description The most recent pre-labeling run: which job, how far, and what it found.
         *
         *     `annotation_job_id` is the job the run is over; `job_id` is the queue row to
         *     poll.
         *
         *     Present whenever pre-labeling has ever been asked for, and describing the
         *     most recent run — including one this session did not launch. A dialog
         *     reopened after a reload, in a second tab, or after a run started from the
         *     terminal reads the same state from here rather than from a job id a
         *     component happened to keep.
         *
         *     **Assets, where a download counts bytes and a check counts files.** The
         *     handler owns a loop over the job's untouched assets and knows the whole
         *     set before the first forward pass, so both its progress and its total are
         *     counted in the unit its own work is over.
         *
         *     **The outcome, once the job has one.** `stopped_early`, `assets_labeled`,
         *     `regions_discarded`, `regions_out_of_bounds`, `annotations_replaced` and
         *     `assets_protected` are the handler's own account of what a settled run did.
         *     They are `null` while the job is still `queued` or `running`, and `null`
         *     where it ended `failed` before producing one — but a `cancelled` run still
         *     carries them: stopping partway is a coherent outcome for a handler whose
         *     contract is to write only where nothing has been written.
         */
        PreLabelRunOut: {
            /**
             * Annotation Job Id
             * Format: uuid
             */
            annotation_job_id: string;
            /** Annotations Replaced */
            annotations_replaced: number | null;
            /** Assets Labeled */
            assets_labeled: number | null;
            /** Assets Processed */
            assets_processed: number;
            /** Assets Protected */
            assets_protected: number | null;
            /** Assets Total */
            assets_total: number | null;
            /** Error */
            error: string | null;
            /** Error Code */
            error_code: string | null;
            /**
             * Job Id
             * Format: uuid
             */
            job_id: string;
            /** Owner */
            owner: string | null;
            owner_liveness: components["schemas"]["Liveness"] | null;
            /** Regions Discarded */
            regions_discarded: number | null;
            /** Regions Out Of Bounds */
            regions_out_of_bounds: number | null;
            state: components["schemas"]["BackgroundJobState"];
            /** Stopped Early */
            stopped_early: boolean | null;
        };
        /**
         * Precision
         * @description The numeric precision a local connection asks its weights to be loaded in.
         *
         *     A closed vocabulary rather than the free text this field started as, on
         *     ``ConnectionType``'s test: the set is small, the kernel is what decides
         *     whether a member is usable on a given device, and it grows only by a
         *     deliberate kernel change — bf16 arriving later is exactly that change.
         *
         *     Free text here was not neutrality but a gap. ``fp32x`` was accepted and then
         *     ignored; so was ``fp16`` beside ``cpu``, which the adapters silently drop
         *     (see :func:`precisions_for`). A field whose wrong values are absorbed rather
         *     than refused is a field that cannot tell somebody they are configuring a run
         *     that will not happen.
         * @enum {string}
         */
        Precision: "fp16" | "fp32";
        /**
         * PreprocessingHintsOut
         * @description What a target's trainer expects of its input images. Hints, never requirements.
         *
         *     `recommended_size` is `[width, height]`. `trainer_resizes` says the trainer
         *     resizes on its own, so resizing beforehand is an optimization rather than a
         *     need; `augmentation_common` says augmentation is the ordinary practice when
         *     training this target.
         */
        PreprocessingHintsOut: {
            /** Augmentation Common */
            augmentation_common: boolean;
            /** Recommended Size */
            recommended_size?: [
                number,
                number
            ] | null;
            /** Recommended Strategy */
            recommended_strategy?: string | null;
            /** Trainer Resizes */
            trainer_resizes: boolean;
        };
        /**
         * PreprocessingPreviewBody
         * @description One asset to render through a spec, and which variant of it.
         *
         *     `variant` 0 is the base image; `1` to `spec.variants_per_asset` are the
         *     augmented outputs. A variant the spec does not make is refused.
         *
         *     When `showcase` is true the variant's draws are fixed — hflip and vflip
         *     mirror, rot90 makes one quarter turn, rotate turns `max_degrees`
         *     counter-clockwise, brightness and contrast use the full `amount` — so the
         *     image shows the step at its declared strength rather than one seeded
         *     draw; exports never use it.
         */
        PreprocessingPreviewBody: {
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /**
             * Showcase
             * @default false
             */
            showcase: boolean;
            spec: components["schemas"]["RecipeSpecBody"];
            /** Target */
            target?: string | null;
            /**
             * Variant
             * @default 0
             */
            variant: number;
        };
        /**
         * PreprocessingPreviewOut
         * @description One asset through a recipe, rendered for a screen.
         *
         *     `image_base64` is the transformed image, encoded as `media_type`, capped to
         *     512 pixels on its longer side with `annotations` scaled to match. `width`
         *     and `height` are the rendered size and `export_width` and `export_height`
         *     the size the export writes; `downsampled` says the cap shrank it, so the
         *     bytes are not the export's. The sizes are null only when the asset never
         *     recorded a size and no resize step decided one. `original_width` and
         *     `original_height` are the size the asset recorded, null when it recorded
         *     none. `frame_index` and `source_name` say where the sample came from — the
         *     frame of a clip, and the name of the source it was ingested from — and are
         *     null for a still image or an asset with no recorded source.
         *
         *     `content_hash`, `recipe_hash` and `variant` are the key an export report
         *     records the variant's plan under, and `draws` is that plan: one entry per
         *     augmentation step, empty for the base image. With `showcase` true the draws
         *     are each step at its declared strength, which no export writes. `losses`
         *     names every label the steps cut away or down on this image.
         */
        PreprocessingPreviewOut: {
            /** Annotations */
            annotations: components["schemas"]["PreviewAnnotationOut"][];
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /** Content Hash */
            content_hash: string;
            /** Downsampled */
            downsampled: boolean;
            /** Draws */
            draws: components["schemas"]["SampledDrawOut"][];
            /** Export Height */
            export_height: number | null;
            /** Export Width */
            export_width: number | null;
            /** Frame Index */
            frame_index: number | null;
            /** Height */
            height: number | null;
            /** Image Base64 */
            image_base64: string;
            /** Losses */
            losses: components["schemas"]["PreviewLossOut"][];
            /** Media Type */
            media_type: string;
            /** Original Height */
            original_height: number | null;
            /** Original Width */
            original_width: number | null;
            /** Recipe Hash */
            recipe_hash: string;
            /** Showcase */
            showcase: boolean;
            /** Source Name */
            source_name: string | null;
            /** Variant */
            variant: number;
            /** Width */
            width: number | null;
        };
        /**
         * PreprocessingRecipeCreate
         * @description A new recipe: its name and what it does.
         *
         *     `name` is a slug — lowercase letters, digits, dots, hyphens and
         *     underscores, starting with a letter or digit, at most 64 characters —
         *     unique within the project.
         */
        PreprocessingRecipeCreate: {
            /** Name */
            name: string;
            spec: components["schemas"]["RecipeSpecBody"];
        };
        /**
         * PreprocessingRecipeOut
         * @description A named pre-processing recipe of a project.
         *
         *     A recipe binds at export time — `POST /releases/{release_id}/export?recipe=`
         *     takes `name` — and the export keeps the spec by value, so editing or
         *     deleting a recipe never alters a past export. There is no state and no
         *     `allowed_actions`: every operation is always offered. `used_by` is null
         *     when no succeeded export ran a recipe of this name.
         */
        PreprocessingRecipeOut: {
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
            spec: components["schemas"]["RecipeSpecBody"];
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
            used_by: components["schemas"]["RecipeUsageOut"] | null;
        };
        /**
         * PreprocessingRecipePage
         * @description A page of pre-processing recipes.
         */
        PreprocessingRecipePage: {
            /** Items */
            items: components["schemas"]["PreprocessingRecipeOut"][];
            /** Total */
            total: number;
        };
        /**
         * PreprocessingRecipeUpdate
         * @description The whole recipe, replaced. `name` renames it when it differs from the path.
         */
        PreprocessingRecipeUpdate: {
            /** Name */
            name: string;
            spec: components["schemas"]["RecipeSpecBody"];
        };
        /**
         * PreviewAnnotationOut
         * @description One label as the export would write it, placed on the transformed image.
         *
         *     `id` is the source annotation's id for the base image and `"{id}-aug{k}"`
         *     for variant `k`, so a rendered label traces to the label it came from.
         */
        PreviewAnnotationOut: {
            /** Attributes */
            attributes: {
                [key: string]: boolean | number | string;
            };
            /** Confidence */
            confidence: number | null;
            /** Geometry */
            geometry: components["schemas"]["BboxBody"] | components["schemas"]["ObbBody"] | components["schemas"]["PolygonBody"] | components["schemas"]["PolylineBody"] | components["schemas"]["KeypointsBody"] | components["schemas"]["Polyline3DBody"] | components["schemas"]["Cuboid3DBody"] | components["schemas"]["MaskBody"] | components["schemas"]["ClassificationBody"];
            /** Id */
            id: string;
            /** Label Class */
            label_class: string;
            /** Model Ref */
            model_ref: string | null;
            /**
             * Provenance
             * @enum {string}
             */
            provenance: "human" | "model" | "import";
            /** Schema Version */
            schema_version: number;
        };
        /**
         * PreviewLossOut
         * @description A label a step cut away (`dropped`), or cut down, hid or hazed and kept, on the shown image.
         *
         *     `step` is `resize` for a cropping resize, which every image of the asset
         *     loses alike, or the augmentation's `op`, which affected the shown variant
         *     alone; `fog` keeps an image-level tag whole under a haze.
         */
        PreviewLossOut: {
            /**
             * Annotation Id
             * Format: uuid
             */
            annotation_id: string;
            /** Dropped */
            dropped: boolean;
            /** Label Class */
            label_class: string;
            /** Step */
            step: string;
        };
        /**
         * ProgressCounts
         * @description How many assets sit in each annotation state.
         */
        ProgressCounts: {
            /** Accepted */
            accepted: number;
            /** Annotated */
            annotated: number;
            /** Pre Labeled */
            pre_labeled: number;
            /** Review Pending */
            review_pending: number;
            /** Skipped */
            skipped: number;
            /** Total */
            total: number;
            /** Unannotated */
            unannotated: number;
        };
        /**
         * ProjectCreate
         * @description What creating a project needs.
         */
        ProjectCreate: {
            /** Description */
            description?: string | null;
            /** Name */
            name: string;
        };
        /**
         * ProjectDigestOut
         * @description A project's numbers for a listing row, computed by the kernel.
         *
         *     `asset_count` is every asset in the project, in the dataset or not;
         *     `annotated_asset_count` those carrying at least one annotation, and
         *     `annotated_fraction` their share in 0..1 (0 for a project with no assets).
         *     `class_count` is the classes of the active schema version, 0 with none.
         *
         *     `frames_left` and `frames_in_review` count frames across the project's
         *     `in_annotation` batches: still to be labeled, and waiting on a reviewer.
         *     `dataset_asset_count` is the dataset's size now, and `latest_release` its
         *     newest release, null if there is none. `last_activity_at` is the newest of
         *     an asset's arrival, a schema version, a release and a promotion, null when
         *     none is recorded.
         *
         *     `stage` says where the project is, first match wins: `empty` (no assets),
         *     `in_review` (frames await review), `annotating` (frames await labeling),
         *     `to_promote` (a completed batch has labeled assets not yet in the dataset),
         *     `unreleased` (the dataset is non-empty and has no release, or has changed
         *     since the newest one), `not_started` (assets, but nothing in the dataset),
         *     `up_to_date`. It describes the project and is not a capability: it says
         *     nothing about what may be done, and a client must not use it to enable or
         *     disable an action.
         */
        ProjectDigestOut: {
            /** Annotated Asset Count */
            annotated_asset_count: number;
            /** Annotated Fraction */
            annotated_fraction: number;
            /** Asset Count */
            asset_count: number;
            /** Batch Count */
            batch_count: number;
            /** Class Count */
            class_count: number;
            /** Dataset Asset Count */
            dataset_asset_count: number;
            /** Frames In Review */
            frames_in_review: number;
            /** Frames Left */
            frames_left: number;
            /** Last Activity At */
            last_activity_at: string | null;
            latest_release: components["schemas"]["ReleaseDigestOut"] | null;
            stage: components["schemas"]["ProjectStage"];
        };
        /**
         * ProjectListItemOut
         * @description A project as the list carries it: every `ProjectOut` field, plus its digest.
         *
         *     Only `GET /projects` returns this. The single-project routes stay on
         *     `ProjectOut`, because the digest costs a walk of the project's batches and
         *     jobs that a read, a create or a rename has no use for.
         */
        ProjectListItemOut: {
            /** Created At */
            created_at: string | null;
            /** Description */
            description: string | null;
            digest: components["schemas"]["ProjectDigestOut"];
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Thumbnail Asset Id */
            thumbnail_asset_id: string | null;
            /** Thumbnail Hash */
            thumbnail_hash: string | null;
        };
        /**
         * ProjectOut
         * @description A project.
         *
         *     `thumbnail_asset_id` names the image that stands for the project in a
         *     listing — the first asset of its earliest batch that has one — and
         *     `thumbnail_hash` is that asset's cached preview. Both are null for a
         *     project with no images; the id set with a null hash means the asset has no
         *     cached preview, so there is nothing to fetch.
         *
         *     `created_at` is when the project was made, in UTC; null for a project
         *     written before the workspace recorded it.
         */
        ProjectOut: {
            /** Created At */
            created_at: string | null;
            /** Description */
            description: string | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Name */
            name: string;
            /** Thumbnail Asset Id */
            thumbnail_asset_id: string | null;
            /** Thumbnail Hash */
            thumbnail_hash: string | null;
        };
        /**
         * ProjectPage
         * @description A page of projects, each with its digest.
         */
        ProjectPage: {
            /** Items */
            items: components["schemas"]["ProjectListItemOut"][];
            /** Total */
            total: number;
        };
        /**
         * ProjectPreLabelRequest
         * @description Which model should pre-label this project's open batches, and which batches.
         *
         *     `batch_ids` absent means every batch of the project that is open for
         *     annotation; present means exactly those — a batch outside the project is
         *     404, one not open is 409, an empty list names nothing and is 409 too, and
         *     the request is refused whole, never partly launched.
         */
        ProjectPreLabelRequest: {
            /** Batch Ids */
            batch_ids?: string[] | null;
            /** Class Minimum Confidence */
            class_minimum_confidence?: {
                [key: string]: number;
            } | null;
            /**
             * Connection Id
             * Format: uuid
             */
            connection_id: string;
            /** Geometries */
            geometries?: components["schemas"]["GeometryType"][] | null;
            label_policy?: components["schemas"]["LabelPolicy"] | null;
            /** Minimum Confidence */
            minimum_confidence?: number | null;
            /** Prompt */
            prompt?: string | null;
            /** Task */
            task?: string | null;
        };
        /**
         * ProjectStage
         * @description Where a project is in the road from images to a released dataset.
         *
         *     A **description**, derived per call by ``ProjectService.digests`` from facts
         *     the kernel already holds, and nothing more. It is not a state the project
         *     is *in*: there is no ``project.stage`` column, no transition table and no
         *     transition to refuse, and it must never be consulted to gate an action —
         *     what may be done is decided by ``capabilities.py`` and the transition tables
         *     in the domain, never by a label that summarises them. A client that
         *     disabled a button because a project reads ``annotating`` would be a second
         *     legality table that the first one never heard of.
         *
         *     Evaluated **first match wins**, in this order, which is the whole of the
         *     rule and why the members are listed in it:
         *
         *     1. ``empty`` - the project holds no assets.
         *     2. ``in_review`` - some frame in an ``in_annotation`` batch is waiting on a
         *        reviewer (``AssetProgress.REVIEW_PENDING``).
         *     3. ``annotating`` - some frame in an ``in_annotation`` batch is neither
         *        settled nor waiting on review: labeling an annotator still has to do.
         *     4. ``to_promote`` - a ``completed`` batch holds an asset ``promote`` would
         *        still add: one in ``PROMOTABLE_PROGRESS`` that is not in the trunk.
         *     5. ``unreleased`` - the trunk is non-empty and either no release exists or
         *        the trunk was changed after the newest release was cut.
         *     6. ``not_started`` - assets exist but none of the above holds: only draft or
         *        approved batches, or nothing promoted.
         *     7. ``up_to_date`` - otherwise: the newest release is the trunk as it stands.
         *
         *     Review outranks labeling because a reviewer's frame is finished work waiting
         *     on somebody else, and naming it first tells that somebody there is a queue.
         * @enum {string}
         */
        ProjectStage: "empty" | "in_review" | "annotating" | "to_promote" | "unreleased" | "not_started" | "up_to_date";
        /**
         * ProjectStatsOut
         * @description What the project holds, counted — everything ingested, not only the trunk.
         */
        ProjectStatsOut: {
            /** Annotated Asset Count */
            annotated_asset_count: number;
            /** Annotated Pct */
            annotated_pct: number;
            /** Annotation Count */
            annotation_count: number;
            /** Asset Count */
            asset_count: number;
            /** Class Count */
            class_count: number;
            /** Classes */
            classes: components["schemas"]["ClassCountOut"][];
            /**
             * Last Ingest At
             * @description Timestamp of the most recent asset ingest. Null when unknown (assets ingested before v0.1.0).
             */
            last_ingest_at?: string | null;
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
        };
        /**
         * ProjectSummaryOut
         * @description One project, as a shortcut rather than as the project list.
         */
        ProjectSummaryOut: {
            /** Annotated Fraction */
            annotated_fraction: number;
            /** Asset Count */
            asset_count: number;
            /** Name */
            name: string;
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
        };
        /**
         * ProjectUpdate
         * @description A partial edit. A field omitted or null means *leave this alone*.
         *
         *     `name` renames the project's dataset with it. `description` set to a blank
         *     string clears it.
         */
        ProjectUpdate: {
            /** Description */
            description?: string | null;
            /** Name */
            name?: string | null;
        };
        /**
         * PropagationDirection
         * @description Which way from each seed its object is carried.
         * @enum {string}
         */
        PropagationDirection: "forward" | "backward" | "bidirectional";
        /**
         * PropagationOriginBody
         * @description What a run was made against. Sent back unchanged to review or accept from it.
         */
        PropagationOriginBody: {
            /** Algorithm */
            algorithm: string;
            /**
             * Connection Id
             * Format: uuid
             */
            connection_id: string;
            direction: components["schemas"]["PropagationDirection"];
            /** End */
            end: number;
            /**
             * Job Id
             * Format: uuid
             */
            job_id: string;
            /** Known */
            known: string[];
            /** Label Class */
            label_class: string;
            /** Model Id */
            model_id: string;
            /** Model Ref */
            model_ref: string;
            /** Model Revision */
            model_revision: string;
            /** Runtime */
            runtime: string | null;
            /** Schema Version */
            schema_version: number;
            /** Seeds */
            seeds: components["schemas"]["KeyframeBody"][];
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
            /** Start */
            start: number;
        };
        /**
         * PropagationProposalBody
         * @description Where one seed's object is at one occurrence. Sent back unchanged.
         */
        PropagationProposalBody: {
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /** Attributes */
            attributes?: {
                [key: string]: boolean | number | string;
            };
            /** Confidence */
            confidence: number;
            /** Content Hash */
            content_hash: string;
            /** Geometry */
            geometry: components["schemas"]["BboxBody"] | components["schemas"]["ObbBody"] | components["schemas"]["PolygonBody"] | components["schemas"]["PolylineBody"] | components["schemas"]["KeypointsBody"] | components["schemas"]["Polyline3DBody"] | components["schemas"]["Cuboid3DBody"] | components["schemas"]["MaskBody"] | components["schemas"]["ClassificationBody"];
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Occurrence Id
             * Format: uuid
             */
            occurrence_id: string;
            /** Position */
            position: number;
            /** Rank */
            rank: number;
            /**
             * Seed Annotation Id
             * Format: uuid
             */
            seed_annotation_id: string;
            /**
             * Seed Occurrence Id
             * Format: uuid
             */
            seed_occurrence_id: string;
        };
        /**
         * PropagationProposalSetOut
         * @description What a run proposed, in position then rank order. Nothing is stored.
         */
        PropagationProposalSetOut: {
            /** Discarded */
            discarded: number;
            /** Frames Run */
            frames_run: number;
            origin: components["schemas"]["PropagationOriginBody"];
            /** Proposals */
            proposals: components["schemas"]["PropagationProposalBody"][];
            /** Skipped */
            skipped: components["schemas"]["SkippedOccurrenceOut"][];
        };
        /**
         * ProposalAcceptRequest
         * @description The proposals to store, the origin they were made against, and who stands behind them.
         */
        ProposalAcceptRequest: {
            /** @default unreviewed */
            intent: components["schemas"]["AcceptIntent"];
            origin: components["schemas"]["ProposalOriginBody"];
            /** Proposals */
            proposals: components["schemas"]["ProposalBody"][];
        };
        /**
         * ProposalAcceptanceOut
         * @description What an acceptance stored, and how many selected proposals were already stored.
         */
        ProposalAcceptanceOut: {
            /** Already Accepted */
            already_accepted: number;
            /** Written */
            written: components["schemas"]["AnnotationOut"][];
        };
        /**
         * ProposalBody
         * @description One proposal selected for acceptance, exactly as it was proposed.
         */
        ProposalBody: {
            /** Confidence */
            confidence: number;
            /** Geometry */
            geometry: components["schemas"]["BboxBody"] | components["schemas"]["ObbBody"] | components["schemas"]["PolygonBody"] | components["schemas"]["PolylineBody"] | components["schemas"]["KeypointsBody"] | components["schemas"]["Polyline3DBody"] | components["schemas"]["Cuboid3DBody"] | components["schemas"]["MaskBody"] | components["schemas"]["ClassificationBody"];
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Label */
            label?: string | null;
            /** Label Class */
            label_class: string;
            /** Mask Confidence */
            mask_confidence?: number | null;
            /** Task */
            task: string | null;
        };
        /**
         * ProposalOriginBody
         * @description What a proposal set was made against. Sent back unchanged to accept from it.
         */
        ProposalOriginBody: {
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /** Class Minimum Confidence */
            class_minimum_confidence?: {
                [key: string]: number;
            } | null;
            /** Components */
            components?: components["schemas"]["OriginComponentBody"][];
            /**
             * Connection Id
             * Format: uuid
             */
            connection_id: string;
            /** Content Hash */
            content_hash: string;
            /**
             * Job Id
             * Format: uuid
             */
            job_id: string;
            /** Minimum Confidence */
            minimum_confidence?: number | null;
            /** Model Id */
            model_id: string;
            /** Model Ref */
            model_ref: string;
            /** Model Revision */
            model_revision: string;
            /** Prompt */
            prompt: string;
            /** Runtime */
            runtime: string | null;
            /** Schema Version */
            schema_version: number;
            /** Task */
            task: string | null;
        };
        /**
         * ProposalOut
         * @description One region the model proposed, as the class it would be written as. Not stored.
         */
        ProposalOut: {
            /** Confidence */
            confidence: number;
            /** Geometry */
            geometry: components["schemas"]["BboxBody"] | components["schemas"]["ObbBody"] | components["schemas"]["PolygonBody"] | components["schemas"]["PolylineBody"] | components["schemas"]["KeypointsBody"] | components["schemas"]["Polyline3DBody"] | components["schemas"]["Cuboid3DBody"] | components["schemas"]["MaskBody"] | components["schemas"]["ClassificationBody"];
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Label */
            label: string | null;
            /** Label Class */
            label_class: string;
            /** Mask Confidence */
            mask_confidence?: number | null;
            /** Task */
            task: string | null;
        };
        /**
         * ProposalRequest
         * @description Which model to ask about one asset of a job, and what to ask it for.
         */
        ProposalRequest: {
            /** Class Geometries */
            class_geometries?: {
                [key: string]: components["schemas"]["GeometryType"][];
            } | null;
            /** Class Minimum Confidence */
            class_minimum_confidence?: {
                [key: string]: number;
            } | null;
            /**
             * Connection Id
             * Format: uuid
             */
            connection_id: string;
            /** Geometries */
            geometries?: components["schemas"]["GeometryType"][] | null;
            label_policy?: components["schemas"]["LabelPolicy"] | null;
            /** Minimum Confidence */
            minimum_confidence?: number | null;
            /** Phrases */
            phrases?: {
                [key: string]: string;
            } | null;
            /** Pipeline */
            pipeline?: unknown;
            /** Pose Connection Id */
            pose_connection_id?: string | null;
            /** Prompt */
            prompt?: string | null;
            /** Segmenter Connection Id */
            segmenter_connection_id?: string | null;
            /** Task */
            task?: string | null;
        };
        /**
         * ProposalSetOut
         * @description What a model proposed for one asset. Nothing is written; accept to store some of it.
         *
         *     `plan` is the plan a pre-label run with the same connection and selection
         *     over the job's batch asks under.
         */
        ProposalSetOut: {
            /**
             * Instances Unsegmented
             * @default 0
             */
            instances_unsegmented: number;
            origin: components["schemas"]["ProposalOriginBody"];
            plan: components["schemas"]["PreLabelPlanOut"];
            /** Proposals */
            proposals: components["schemas"]["ProposalOut"][];
            /** Regions Already Tagged */
            regions_already_tagged: number;
            /** Regions Discarded */
            regions_discarded: number;
            /** Regions Out Of Bounds */
            regions_out_of_bounds: number;
        };
        /**
         * ProposalStatus
         * @enum {string}
         */
        ProposalStatus: "pending" | "accepted" | "rejected" | "stale";
        /**
         * ProviderOut
         * @description An installed inference driver: what it serves, and what it offers by name.
         */
        ProviderOut: {
            /** Curated */
            curated: components["schemas"]["CuratedModelOut"][];
            /** Families */
            families: {
                [key: string]: string;
            };
            /** Offers */
            offers?: {
                [key: string]: components["schemas"]["OfferOut"][];
            };
            /** Provider Id */
            provider_id: string;
            /** Runtime */
            runtime: {
                [key: string]: components["schemas"]["RuntimeDecisionOut"];
            };
        };
        /**
         * ProviderPage
         * @description A page of installed inference drivers, and this machine's local runtime.
         */
        ProviderPage: {
            /** Items */
            items: components["schemas"]["ProviderOut"][];
            runtime: components["schemas"]["RuntimeProfileOut"];
            /** Total */
            total: number;
        };
        /**
         * QualityCountsOut
         * @description Issues per severity.
         */
        QualityCountsOut: {
            /** Blocking */
            blocking: number;
            /** Info */
            info: number;
            /** Warning */
            warning: number;
        };
        /**
         * QualityIssueOut
         * @description One finding of a quality report, and who enforces it.
         */
        QualityIssueOut: {
            /** Code */
            code: string;
            /** Consent */
            consent: string | null;
            /** Count */
            count: number;
            /** Enforced */
            enforced: boolean;
            /** Evidence */
            evidence: string[];
            /** Evidence Total */
            evidence_total: number;
            /** Guard */
            guard: string | null;
            /** Message */
            message: string;
            /** Remedy */
            remedy: string;
            scope: components["schemas"]["QualityScope"];
            severity: components["schemas"]["QualitySeverity"];
            /** Truncated */
            truncated: boolean;
        };
        /**
         * QualityLimitsOut
         * @description What bounds the report.
         */
        QualityLimitsOut: {
            /** Evidence Per Issue */
            evidence_per_issue: number;
        };
        /**
         * QualityReportOut
         * @description A versioned, deterministic quality report. It never mutates data and carries no time.
         */
        QualityReportOut: {
            /** Assets */
            assets: number;
            /** Class Counts */
            class_counts: components["schemas"]["ClassCountOut"][];
            counts: components["schemas"]["QualityCountsOut"];
            /** Format */
            format: string | null;
            /** Issues */
            issues: components["schemas"]["QualityIssueOut"][];
            limits: components["schemas"]["QualityLimitsOut"];
            scope: components["schemas"]["QualityScope"];
            /** Subject Id */
            subject_id: string;
            /** Target */
            target: string | null;
            /** Truncated */
            truncated: boolean;
            /** Version */
            version: number;
        };
        /**
         * QualityScope
         * @description Which artifact was judged, and where an issue was found.
         * @enum {string}
         */
        QualityScope: "draft" | "release" | "target";
        /**
         * QualitySeverity
         * @description What an issue means for publishing and exporting.
         * @enum {string}
         */
        QualitySeverity: "blocking" | "warning" | "info";
        /**
         * ReasonCode
         * @description Why a step is conditional or refused for a label. A new reason is a new member.
         *
         *     Open on the wire because it travels only as an entry's list of reasons, which
         *     a client renders member by member: a reason an older client never compiled
         *     against must not cost it the whole assessment.
         * @enum {string}
         */
        ReasonCode: "modality_unsupported" | "geometry_unsupported" | "task_unsupported" | "semantics_unrepresentable" | "driver_unavailable" | "loss_requires_consent" | "requires_split" | "unknown_combination" | "format_unsupported" | (string & {});
        /**
         * RecipeAssessmentOut
         * @description What a recipe would do to one release, for one target or format.
         *
         *     Exactly one of `counts` and `refusal` is set. `resolution` lists every
         *     verdict either way, so a refused recipe still says which steps and labels
         *     are at fault. `depth` is null when the export is handed no depth map.
         */
        RecipeAssessmentOut: {
            balance: components["schemas"]["BalanceReportOut"] | null;
            counts: components["schemas"]["RecipeCountsOut"] | null;
            depth: components["schemas"]["RecipeDepthOut"] | null;
            /** Format */
            format: string;
            refusal: components["schemas"]["RecipeRefusalOut"] | null;
            /**
             * Release Id
             * Format: uuid
             */
            release_id: string;
            /** Resolution */
            resolution: components["schemas"]["StepCompatibilityOut"][];
            /** Target */
            target: string | null;
        };
        /**
         * RecipeCountsOut
         * @description The files an export of the recipe writes, and the labels a cropping resize costs.
         *
         *     `train_images`, `val_images` and `test_images` count each fold's files, a
         *     train image's variants included, and are null for a release published
         *     without a split. `augment_dropped_labels` and `augment_clipped_labels`
         *     count the variant copies an augmentation cuts away, or cuts down or hazes.
         *     `estimated_bytes` is an estimate, not a count: the recorded sizes of the
         *     source blobs summed over the files written, null when one is missing.
         */
        RecipeCountsOut: {
            /** Augment Clipped Labels */
            augment_clipped_labels: number;
            /** Augment Dropped Labels */
            augment_dropped_labels: number;
            /** Augmented Files */
            augmented_files: number;
            /** Clipped Labels */
            clipped_labels: number;
            /** Dropped Labels */
            dropped_labels: number;
            /** Estimated Bytes */
            estimated_bytes: number | null;
            /** Source Files */
            source_files: number;
            /** Test Images */
            test_images: number | null;
            /** Train Images */
            train_images: number | null;
            /** Val Images */
            val_images: number | null;
        };
        /**
         * RecipeDepthOut
         * @description What an export of the recipe does to the depth maps it is handed.
         *
         *     `maps` counts the assets handed with one; `written` says the format writes
         *     depth maps at all. `resampled_by` names the steps that move a map with its
         *     picture, nearest-neighbour, and `dropped_by` the steps that leave it out of
         *     every variant; the base images keep theirs.
         */
        RecipeDepthOut: {
            /** Dropped By */
            dropped_by: string[];
            /** Maps */
            maps: number;
            /** Resampled By */
            resampled_by: string[];
            /** Written */
            written: boolean;
        };
        /**
         * RecipePresetOut
         * @description A ready-made recipe to start a draft from: its spec and what it serves.
         *
         *     `spec` is an ordinary recipe; creating a recipe from it copies the spec.
         *     `tasks` are the trainer tasks it suits, empty for a preset aimed at a label
         *     kind no task trains, and `kinds` the label kinds every step supports.
         */
        RecipePresetOut: {
            /** Description */
            description: string;
            /** Kinds */
            kinds: components["schemas"]["LabelKind"][];
            /** Name */
            name: string;
            spec: components["schemas"]["RecipeSpecBody"];
            /** Tasks */
            tasks: components["schemas"]["Task"][];
            /** Title */
            title: string;
        };
        /**
         * RecipePresetPage
         * @description Every recipe preset, in the order a picker lists them.
         */
        RecipePresetPage: {
            /** Items */
            items: components["schemas"]["RecipePresetOut"][];
            /** Total */
            total: number;
        };
        /**
         * RecipeRefusalOut
         * @description The refusal an export of the recipe would answer with: its error code and message.
         */
        RecipeRefusalOut: {
            /** Code */
            code: string;
            /** Message */
            message: string;
        };
        /**
         * RecipeSpecBody
         * @description What a recipe does to every exported image, and how many variants it makes.
         *
         *     At most one `resize` step, and it comes first. `variants_per_asset` counts
         *     augmented outputs — 0 to 8 — and requires at least one `augment` step,
         *     which in turn requires at least one variant; each augmentation appears at
         *     most once. `target` records which export target's hints the recipe was
         *     written from and is informational: a recipe applies to any export.
         */
        RecipeSpecBody: {
            balance?: components["schemas"]["ClassBalanceBody"] | null;
            /**
             * Steps
             * @default []
             */
            steps: (components["schemas"]["ResizeStepBody"] | components["schemas"]["AugmentStepBody"])[];
            /** Target */
            target?: string | null;
            /**
             * Variants Per Asset
             * @default 0
             */
            variants_per_asset: number;
        };
        /**
         * RecipeUsageOut
         * @description Which succeeded exports ran a recipe: how many, and the newest one.
         *
         *     Matched by the name the export's recipe snapshot carries, so a renamed
         *     recipe leaves its earlier exports behind and a new recipe under a deleted
         *     one's name inherits them. Only exports queued through
         *     `POST /releases/{release_id}/export` are counted. `target` is null for an
         *     export that named a format rather than a target.
         */
        RecipeUsageOut: {
            /** Export Count */
            export_count: number;
            /** Format */
            format: string;
            /**
             * Release Id
             * Format: uuid
             */
            release_id: string;
            /** Release Tag */
            release_tag: string;
            /** Target */
            target: string | null;
        };
        /**
         * RegionEmbedRequest
         * @description Embed the 2D regions of the confirmed assets of a batch, or of assets named.
         */
        RegionEmbedRequest: {
            /** Asset Ids */
            asset_ids?: string[] | null;
            /** Batch Id */
            batch_id?: string | null;
            /**
             * Context Margin
             * @default 0.1
             */
            context_margin: number;
            /**
             * Mask Outside
             * @default false
             */
            mask_outside: boolean;
            /**
             * Min Side
             * @default 32
             */
            min_side: number;
            /**
             * Square
             * @default true
             */
            square: boolean;
        };
        /**
         * RegionExtractionOut
         * @description The region extraction rule the evidence was judged under.
         */
        RegionExtractionOut: {
            /** Context Margin */
            context_margin: number;
            /** Mask Outside */
            mask_outside: boolean;
            /** Min Side */
            min_side: number;
            /** Square */
            square: boolean;
        };
        /**
         * ReleaseCreate
         * @description What publishing a release needs.
         */
        ReleaseCreate: {
            /**
             * Allow Unreviewed
             * @default false
             */
            allow_unreviewed: boolean;
            /**
             * Exclude Estimated Depth
             * @default false
             */
            exclude_estimated_depth: boolean;
            split?: components["schemas"]["SplitRecipeBody"] | null;
            /** Tag */
            tag: string;
        };
        /**
         * ReleaseDigestOut
         * @description The newest release of a project's dataset, as a list row shows it.
         *
         *     `published_at` is when the release was made, in UTC. `asset_count` is the
         *     size of what was frozen, not of the dataset as it stands now.
         */
        ReleaseDigestOut: {
            /** Asset Count */
            asset_count: number;
            /**
             * Published At
             * Format: date-time
             */
            published_at: string;
            /** Tag */
            tag: string;
        };
        /**
         * ReleaseOut
         * @description An immutable, exportable snapshot of a dataset.
         */
        ReleaseOut: {
            /** Annotation Count */
            annotation_count: number;
            /** Asset Count */
            asset_count: number;
            /**
             * Created At
             * Format: date-time
             */
            created_at: string;
            /**
             * Dataset Id
             * Format: uuid
             */
            dataset_id: string;
            /**
             * Excluded Estimated Depth Count
             * @description Estimated depth maps `exclude_estimated_depth` left out; 0 if none.
             */
            excluded_estimated_depth_count: number;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Manifest Hash */
            manifest_hash: string;
            /** Schema Version */
            schema_version: number;
            split: components["schemas"]["SplitRecipeBody"] | null;
            /** Tag */
            tag: string;
            /**
             * Unreviewed Asset Count
             * @description How many member assets with unreviewed open-batch work this release was published over with `allow_unreviewed`; 0 when no consent was needed. The manifest's `unreviewed_consent.asset_ids` names them.
             */
            unreviewed_asset_count: number;
            /** Visionset Version */
            visionset_version: string;
        };
        /**
         * ReleasePage
         * @description A page of releases.
         */
        ReleasePage: {
            /** Items */
            items: components["schemas"]["ReleaseOut"][];
            /** Total */
            total: number;
        };
        /**
         * ReleaseVerificationOut
         * @description What re-hashing everything a release names turned up.
         */
        ReleaseVerificationOut: {
            /** Cache Mismatches */
            cache_mismatches: string[];
            /** Checked */
            checked: number;
            /** Corrupt */
            corrupt: string[];
            /** Manifest Hash */
            manifest_hash: string;
            /** Manifest Intact */
            manifest_intact: boolean;
            /** Missing */
            missing: string[];
            /** Ok */
            ok: boolean;
            /**
             * Release Id
             * Format: uuid
             */
            release_id: string;
        };
        /**
         * RepresentativenessClusterOut
         * @description A cluster of a group; a small one is a minority, never a defect.
         */
        RepresentativenessClusterOut: {
            /** Id */
            id: number;
            /** Mean Distance */
            mean_distance: number;
            medoid: components["schemas"]["RepresentativenessSubjectOut"];
            /** Share */
            share: number;
            /** Size */
            size: number;
        };
        /**
         * RepresentativenessGroupOut
         * @description The vectors of one group (one class when grouped by class), judged among themselves.
         */
        RepresentativenessGroupOut: {
            /** Clusters */
            clusters: components["schemas"]["RepresentativenessClusterOut"][];
            /** Compared */
            compared: number;
            /** Coverage */
            coverage: number | null;
            /** Label */
            label: string | null;
            /** Least Represented */
            least_represented: components["schemas"]["RepresentativenessSubjectOut"][];
            /** Missing */
            missing: number;
            /** Most Unique */
            most_unique: components["schemas"]["RepresentativenessSubjectOut"][];
            /** Reason */
            reason: string | null;
            /** Status */
            status: string;
            /** Truncated */
            truncated: boolean;
        };
        /**
         * RepresentativenessGrouping
         * @enum {string}
         */
        RepresentativenessGrouping: "none" | "label_class";
        /**
         * RepresentativenessParametersOut
         * @description How the vectors were scored; none of the defaults is calibrated.
         */
        RepresentativenessParametersOut: {
            /** Clusters */
            clusters: number | null;
            /** Coverage Radius */
            coverage_radius: number;
            /** Group By */
            group_by: string;
            /** K */
            k: number;
            /** Min Group Size */
            min_group_size: number;
            /** Seed */
            seed: number;
        };
        /**
         * RepresentativenessSubjectOut
         * @description One vector and its scores: a signal for a person to look at, never a defect.
         */
        RepresentativenessSubjectOut: {
            /** Annotation Id */
            annotation_id: string | null;
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /** Cluster */
            cluster: number;
            /** Key */
            key: string;
            /** Occurrence Id */
            occurrence_id: string | null;
            /** Reason */
            reason: string;
            /** Representativeness */
            representativeness: number;
            /** Severity */
            severity: string;
            /** Uniqueness */
            uniqueness: number;
        };
        /**
         * ResizeStepBody
         * @description Bring every exported image to one size, by one strategy.
         *
         *     `strategy` is `stretch`, `letterbox`, `fill` (cover the size, crop the
         *     overflow centred) or `center_crop` (a centred window at the source's own
         *     scale). `pad_value` is the grey a letterbox pads with, and the grey
         *     `center_crop` pads an axis the source is too small to fill; it means
         *     nothing to `stretch` or `fill`. Sizes are 32 to 8192 pixels a side.
         */
        ResizeStepBody: {
            /** Height */
            height: number;
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            kind: "resize";
            /**
             * Pad Value
             * @default 114
             */
            pad_value: number;
            strategy: components["schemas"]["ResizeStrategy"];
            /** Width */
            width: number;
        };
        /**
         * ResizeStrategy
         * @description How an image reaches a requested size.
         *
         *     ``stretch`` scales each axis independently onto the size; ``letterbox``
         *     scales by the limiting axis and pads the rest, preserving aspect ratio.
         *     ``fill`` scales by the other axis so the image covers the size and crops
         *     the overflow, centred; ``center_crop`` cuts a centred window at the
         *     source's own scale, padding an axis the source is too small to fill.
         * @enum {string}
         */
        ResizeStrategy: "stretch" | "letterbox" | "fill" | "center_crop";
        /**
         * ResumeKind
         * @description What an open batch is being offered for, and so what `next_asset_id` is.
         *
         *     `annotate` - a frame nobody has judged, whether nobody has labeled it or
         *     only a model has, which is that frame. `review` - every frame is judged
         *     and some await a reviewer, which is the first of those. `open` - neither,
         *     and `next_asset_id` is null.
         * @enum {string}
         */
        ResumeKind: "annotate" | "review" | "open";
        /**
         * ResumeTargetOut
         * @description The batch to carry on with, what for, and where inside it to land.
         *
         *     `thumbnail_asset_id` names the frame that stands for the batch on the card
         *     and `thumbnail_hash` is that asset's cached preview. Both are null for a
         *     batch with no assets; the id set with a null hash means the asset has no
         *     cached preview, so there is nothing to fetch.
         */
        ResumeTargetOut: {
            /** Annotated */
            annotated: number;
            /**
             * Batch Id
             * Format: uuid
             */
            batch_id: string;
            /** Batch Name */
            batch_name: string;
            /**
             * Job Id
             * Format: uuid
             */
            job_id: string;
            kind: components["schemas"]["ResumeKind"];
            /** Next Asset Id */
            next_asset_id: string | null;
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
            /** Project Name */
            project_name: string;
            /** Review Pending */
            review_pending: number;
            /** Thumbnail Asset Id */
            thumbnail_asset_id: string | null;
            /** Thumbnail Hash */
            thumbnail_hash: string | null;
            /** Total */
            total: number;
        };
        /**
         * ReviewCandidate
         * @description One review task and the evidence for it.
         *
         *     ``unit_id`` is a dataset member's asset id or a frame occurrence of one; ``annotation_id``
         *     the stored label it is about, if any. ``probabilities`` is a full class distribution: at
         *     least two classes, summing to 1 within ``DISTRIBUTION_TOLERANCE``. ``disagreement`` is how
         *     strongly the evidence disagrees with what is stored, in [0, 1]; ``confidence`` a model's
         *     reported confidence in its own label.
         */
        ReviewCandidate: {
            /** Annotation Id */
            annotation_id?: string | null;
            /** Confidence */
            confidence?: number | null;
            /** Disagreement */
            disagreement?: number | null;
            /** Key */
            key: string;
            /** Kind */
            kind: string;
            /** Label Class */
            label_class: string;
            /** Model */
            model?: string | null;
            /** Probabilities */
            probabilities?: {
                [key: string]: number;
            } | null;
            /** Reason */
            reason?: string | null;
            /**
             * Unit Id
             * Format: uuid
             */
            unit_id: string;
        };
        /**
         * ReviewComponentsOut
         * @description The three normalized components an item was ranked on, each in [0, 1].
         */
        ReviewComponentsOut: {
            /** Coverage */
            coverage: number;
            /** Diversity */
            diversity: number;
            /** Uncertainty */
            uncertainty: number;
        };
        /**
         * ReviewItemOut
         * @description One queued candidate at its rank, with why it is there. Never a confirmed error.
         */
        ReviewItemOut: {
            /** Adds Class */
            adds_class: boolean;
            /** Adds Group */
            adds_group: boolean;
            /** Annotation Id */
            annotation_id: string | null;
            /** Annotation Revision */
            annotation_revision: string | null;
            /** Asset Id */
            asset_id: string;
            components: components["schemas"]["ReviewComponentsOut"];
            /** Distance */
            distance: number | null;
            /** Distance Basis */
            distance_basis: string | null;
            /** Evidence */
            evidence: string | null;
            /** Key */
            key: string;
            /** Kind */
            kind: string;
            /** Label Class */
            label_class: string;
            /** Model */
            model: string | null;
            /** Rank */
            rank: number;
            /** Reason */
            reason: string;
            /** Reopened */
            reopened: boolean;
            /** Score */
            score: number;
            /** Sequence Id */
            sequence_id: string | null;
            /** Tied */
            tied: boolean;
            /** Uncertainty */
            uncertainty: number;
            /** Uncertainty Source */
            uncertainty_source: string;
            /** Unit Id */
            unit_id: string;
        };
        /**
         * ReviewQueueBody
         * @description What one queue weighs. Every field is optional; an empty body queues nothing.
         */
        ReviewQueueBody: {
            /**
             * Candidates
             * @default []
             */
            candidates: components["schemas"]["ReviewCandidate"][];
            /** Missing Report */
            missing_report?: {
                [key: string]: unknown;
            } | null;
            /**
             * Reopen
             * @default []
             */
            reopen: string[];
            /**
             * Reopen All
             * @default false
             */
            reopen_all: boolean;
            /**
             * Reviewed
             * @default []
             */
            reviewed: string[];
            /** Suspect Report */
            suspect_report?: {
                [key: string]: unknown;
            } | null;
        };
        /**
         * ReviewQueueOut
         * @description Supplied candidates ranked for a person to review. A ranking only: nothing is written.
         */
        ReviewQueueOut: {
            /** Candidates */
            candidates: number;
            /** Eligible */
            eligible: number;
            embedding_model: components["schemas"]["EmbeddingModelOut"] | null;
            /** Evidence Revision */
            evidence_revision: string;
            /** Gone */
            gone: number;
            /** Held By Quota */
            held_by_quota: number;
            /** Items */
            items: components["schemas"]["ReviewItemOut"][];
            /** Note */
            note: string;
            parameters: components["schemas"]["ReviewQueueParametersOut"];
            /** Queued */
            queued: number;
            /** Remaining */
            remaining: number;
            /** Reopened */
            reopened: number;
            /** Reviewed Excluded */
            reviewed_excluded: number;
            /** Sources */
            sources: components["schemas"]["ReviewSourceOut"][];
            /** Subject Id */
            subject_id: string;
            /** Ties */
            ties: number;
            /** Uncertainty Sources */
            uncertainty_sources: {
                [key: string]: number;
            };
            /** Vector Reason */
            vector_reason: string | null;
            /** Vectors */
            vectors: number;
            /** Version */
            version: number;
            /** Workspace Revision */
            workspace_revision: string;
        };
        /** ReviewQueueParametersOut */
        ReviewQueueParametersOut: {
            /** Max Per Class */
            max_per_class: number | null;
            /** Max Per Sequence */
            max_per_sequence: number | null;
            /** Seed */
            seed: number;
            /** Size */
            size: number;
            /** Uncertainty */
            uncertainty: string;
            weights: components["schemas"]["ReviewWeightsOut"];
        };
        /**
         * ReviewSourceOut
         * @description A report candidates were taken from, and whether its list was cut.
         */
        ReviewSourceOut: {
            /** Count */
            count: number;
            /** Listed */
            listed: number;
            /** Name */
            name: string;
            /** Subject Id */
            subject_id: string;
            /** Truncated */
            truncated: boolean;
            /** Version */
            version: number;
        };
        /** ReviewWeightsOut */
        ReviewWeightsOut: {
            /** Coverage */
            coverage: number;
            /** Diversity */
            diversity: number;
            /** Uncertainty */
            uncertainty: number;
        };
        /**
         * RuntimeDecisionOut
         * @description Whether a model may run on this machine's local runtime, and if not why.
         */
        RuntimeDecisionOut: {
            /** Code */
            code: string | null;
            /** Reason */
            reason: string | null;
            /** Supported */
            supported: boolean;
        };
        /**
         * RuntimeProfileOut
         * @description This machine's local inference runtime.
         *
         *     `tier` is `modern`, `legacy`, `unsupported` or `absent`, read from installed
         *     package metadata without loading the runtime; only `modern` runs a model, and
         *     `reasons` says why any other tier does not. `devices` is what a local
         *     connection may name here, or `null` until a local run in this process has
         *     probed them: a listing never loads the runtime to find out.
         */
        RuntimeProfileOut: {
            /** Architecture */
            architecture: string;
            device_probe: components["schemas"]["DeviceProbeOut"];
            /** Devices */
            devices: string[] | null;
            /** Implementation */
            implementation: string;
            /** Platform */
            platform: string;
            /** Platform Label */
            platform_label: string;
            /** Python */
            python: string;
            /** Reasons */
            reasons: components["schemas"]["RuntimeReasonOut"][];
            /** Tier */
            tier: string;
            /** Versions */
            versions: {
                [key: string]: string | null;
            };
        };
        /**
         * RuntimeReasonOut
         * @description Why the runtime is in its tier: a refusal code and its sentence.
         */
        RuntimeReasonOut: {
            /** Code */
            code: string;
            /** Message */
            message: string;
        };
        /**
         * SampledDrawOut
         * @description What one augmentation step drew for the shown variant.
         *
         *     `values` are the draw's sampled values, a nested one named by its path —
         *     a crop's `window.x`, the second dropout hole's `holes.2.width`. They are
         *     the values an export report's plan records for the same variant.
         */
        SampledDrawOut: {
            /** Op */
            op: string;
            /** Values */
            values: {
                [key: string]: boolean | number | string;
            };
            /** Version */
            version: number;
        };
        /**
         * ScanFrame
         * @description The axis convention a point-cloud source's coordinates are written in.
         *
         *     Declared by the source, never inferred, and never normalised away: a label
         *     on a scan is stored in exactly these axes, and a ``cuboid_3d`` yaw is a
         *     rotation about :attr:`up`, counter-clockwise seen from above.
         * @enum {string}
         */
        ScanFrame: "lidar_flu" | "camera_rdf" | "lidar_rfu";
        /**
         * SchemaChangeOut
         * @description One difference between two schema versions, already judged.
         */
        SchemaChangeOut: {
            /** Attribute */
            attribute: string | null;
            /** Detail */
            detail: string;
            kind: components["schemas"]["ChangeKind"];
            /** Label Class */
            label_class: string;
        };
        /**
         * SchemaChangePreviewOut
         * @description What publishing a proposed version would do, and what would stop it.
         */
        SchemaChangePreviewOut: {
            /** Blockers */
            blockers: components["schemas"]["ClassCountOut"][];
            diff: components["schemas"]["SchemaDiffOut"];
            /** Is Refused */
            is_refused: boolean;
        };
        /**
         * SchemaDiffOut
         * @description Every difference between two schema versions, and the verdict on them.
         */
        SchemaDiffOut: {
            /** Changes */
            changes: components["schemas"]["SchemaChangeOut"][];
            /** Destructive Classes */
            destructive_classes: string[];
            /** Is Destructive */
            is_destructive: boolean;
        };
        /**
         * SchemaDraftBody
         * @description The whole draft. There is no partial edit of one, as there is none of a version.
         *
         *     `revision` is the revision this write was decided against. Omit it to
         *     *create*: a client that has not read the draft has not seen what it would
         *     overwrite, so creating is the only thing it may ask for. Sending a revision
         *     that is no longer stored answers 409 `STALE_WRITE`, and the remedy is to read
         *     the draft again and resubmit.
         */
        SchemaDraftBody: {
            /** Based On */
            based_on?: number | null;
            /**
             * Classes
             * @default []
             */
            classes: components["schemas"]["DraftLabelClassBody"][];
            /**
             * Note
             * @default
             */
            note: string;
            /** Revision */
            revision?: number | null;
        };
        /**
         * SchemaDraftOut
         * @description A schema version somebody is still writing.
         *
         *     One per project per `kind`, shared by everybody with access to the workspace —
         *     there are no per-user drafts, because there are no users. `based_on` is the
         *     version it was seeded from, so a draft whose `based_on` is behind the active
         *     version was written against a contract that has since moved.
         *
         *     `revision` is what a write or a publish must name to be accepted.
         */
        SchemaDraftOut: {
            /** Based On */
            based_on: number | null;
            /** Classes */
            classes: components["schemas"]["DraftLabelClassBody"][];
            kind: components["schemas"]["SchemaProvenance"];
            /** Note */
            note: string;
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
            /** Revision */
            revision: number;
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * SchemaDraftPublish
         * @description Which revision of the draft to publish.
         */
        SchemaDraftPublish: {
            /** Revision */
            revision: number;
        };
        /**
         * SchemaProvenance
         * @description Which kind of work a schema version came from.
         *
         *     `curated` is a version authored deliberately — somebody sat down and decided
         *     what the project labels. `annotation` is one that fell out of adding a class
         *     part-way through labeling an asset. It gates nothing and is part of no
         *     contract comparison; a version history uses it to tell the milestones apart
         *     from the incidental runs between them.
         *
         *     The same two words also say which kind of work a *draft* belongs to, and a
         *     draft publishes under its own kind — so a project holds at most one draft of
         *     each, and the two never publish each other's classes.
         * @enum {string}
         */
        SchemaProvenance: "curated" | "annotation";
        /**
         * SchemaPublicationOut
         * @description A published version, and the open batches that moved onto it.
         */
        SchemaPublicationOut: {
            /**
             * Advanced Batches
             * @default []
             */
            advanced_batches: string[];
            published: components["schemas"]["SchemaVersionOut"];
        };
        /**
         * SchemaVersionCreate
         * @description The whole proposed version. There is no partial edit of a schema.
         */
        SchemaVersionCreate: {
            /**
             * Classes
             * @default []
             */
            classes: components["schemas"]["LabelClassBody"][];
            /** Description */
            description?: string | null;
            provenance?: components["schemas"]["SchemaProvenance"] | null;
        };
        /**
         * SchemaVersionOut
         * @description One version of a project's labeling contract.
         */
        SchemaVersionOut: {
            /** Classes */
            classes: components["schemas"]["LabelClassBody"][];
            /** Created At */
            created_at?: string | null;
            /** Description */
            description?: string | null;
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
            provenance?: components["schemas"]["SchemaProvenance"] | null;
            /** Version */
            version: number;
        };
        /**
         * SchemaVersionPage
         * @description A page of schema versions.
         */
        SchemaVersionPage: {
            /** Items */
            items: components["schemas"]["SchemaVersionOut"][];
            /** Total */
            total: number;
        };
        /**
         * SelectionRefOut
         * @description Resolve at `GET /analytics/selections/{token}/occurrences`. Not an authorization.
         */
        SelectionRefOut: {
            /** Assets */
            assets: number;
            /** Token */
            token: string;
        };
        /**
         * SemanticEffect
         * @description What an augmentation does to what a label *means*, beyond where it is.
         *
         *     ``preserves`` changes no meaning. ``mirrors`` swaps the frame's handedness,
         *     so a class or keypoint named for a side — ``left_turn``, ``right_eye`` —
         *     now names the other one. ``reorients`` turns the frame's axes, so a class
         *     whose meaning is tied to up, down or reading direction may not survive it.
         *     ``recolors`` changes hue, saturation or colour balance, so a class defined
         *     by its colour — a traffic light's state, a ripe fruit — may not survive it.
         *     ``occludes`` hides part of the picture, so what a label covers may no
         *     longer be visible. ``obscures`` lowers the whole picture's visibility, so
         *     an image-level class of weather or visibility - a clear day, light haze -
         *     may no longer be true of it. A compatibility check reads this; the
         *     operation never renames anything.
         * @enum {string}
         */
        SemanticEffect: "preserves" | "mirrors" | "reorients" | "recolors" | "occludes" | "obscures";
        /**
         * SensorExtrinsicsBody
         * @description Sensor to rig: a row-major 3x3 rotation and a translation in metres.
         */
        SensorExtrinsicsBody: {
            /** Rotation */
            rotation: [
                [
                    number,
                    number,
                    number
                ],
                [
                    number,
                    number,
                    number
                ],
                [
                    number,
                    number,
                    number
                ]
            ];
            /** Translation */
            translation: [
                number,
                number,
                number
            ];
        };
        /**
         * SensorExtrinsicsOut
         * @description Sensor to rig: a row-major 3x3 rotation and a translation in metres.
         */
        SensorExtrinsicsOut: {
            /** Rotation */
            rotation: [
                [
                    number,
                    number,
                    number
                ],
                [
                    number,
                    number,
                    number
                ],
                [
                    number,
                    number,
                    number
                ]
            ];
            /** Translation */
            translation: [
                number,
                number,
                number
            ];
        };
        /**
         * SequenceAcceptRequest
         * @description The proposals a person selected, and the origin they were proposed against.
         */
        SequenceAcceptRequest: {
            origin: components["schemas"]["PropagationOriginBody"];
            /** Proposals */
            proposals: components["schemas"]["PropagationProposalBody"][];
        };
        /**
         * SequenceOutcome
         * @description How a run ended.
         * @enum {string}
         */
        SequenceOutcome: "completed" | "cancelled";
        /**
         * SequenceProposalRequest
         * @description Carry one object from its keyframes through positions `start` to `end` of a sequence.
         */
        SequenceProposalRequest: {
            /**
             * Connection Id
             * Format: uuid
             */
            connection_id: string;
            direction: components["schemas"]["PropagationDirection"];
            /** End */
            end: number;
            /** Runtime */
            runtime?: string | null;
            /** Seeds */
            seeds: components["schemas"]["KeyframeRefBody"][];
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
            /** Start */
            start: number;
        };
        /** SequenceProposalStateOut */
        SequenceProposalStateOut: {
            proposal: components["schemas"]["PropagationProposalBody"];
            status: components["schemas"]["ProposalStatus"];
        };
        /**
         * SequenceReviewOut
         * @description Each distinct proposal with its status, in the order sent.
         */
        SequenceReviewOut: {
            /** Proposals */
            proposals: components["schemas"]["SequenceProposalStateOut"][];
        };
        /**
         * SequenceReviewRequest
         * @description Proposals of one run to read the status of; `rejected` is the caller's, never stored.
         */
        SequenceReviewRequest: {
            origin: components["schemas"]["PropagationOriginBody"];
            /** Proposals */
            proposals: components["schemas"]["PropagationProposalBody"][];
            /** Rejected */
            rejected?: string[];
        };
        /**
         * SequenceRunOut
         * @description A propose run as it stands. Its proposals are here once it completed or was cancelled.
         */
        SequenceRunOut: {
            /** Done */
            done: number | null;
            /** Error Code */
            error_code: string | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            outcome: components["schemas"]["SequenceOutcome"] | null;
            proposals: components["schemas"]["PropagationProposalSetOut"] | null;
            state: components["schemas"]["BackgroundJobState"];
            /** Total */
            total: number | null;
            /** Unanswered */
            unanswered: number;
        };
        /**
         * SimilarityHitOut
         * @description A candidate and its score; a region on a frame occurrence names it.
         */
        SimilarityHitOut: {
            /** Annotation Id */
            annotation_id: string | null;
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /** Key */
            key: string;
            /** Occurrence Id */
            occurrence_id: string | null;
            /** Score */
            score: number;
        };
        /**
         * SimilarityScopeOut
         * @description What was searched: the project's dataset trunk or one of its releases.
         */
        SimilarityScopeOut: {
            /**
             * Id
             * Format: uuid
             */
            id: string;
            kind: components["schemas"]["AnalyticsScopeKind"];
        };
        /**
         * SimilaritySearchBody
         * @description Search by an asset or an annotation's region that has a current vector, or by text.
         */
        SimilaritySearchBody: {
            /** Annotation Id */
            annotation_id?: string | null;
            /** Asset Id */
            asset_id?: string | null;
            /**
             * Context Margin
             * @default 0.1
             */
            context_margin: number;
            /** Cursor */
            cursor?: string | null;
            /**
             * Exclude Self
             * @default true
             */
            exclude_self: boolean;
            /**
             * @default {
             *       "classes": [],
             *       "geometry_kinds": [],
             *       "splits": []
             *     }
             */
            filters: components["schemas"]["AnalyticsFiltersBody"];
            kind?: components["schemas"]["EmbeddingSubjectKind"] | null;
            /**
             * Limit
             * @default 50
             */
            limit: number;
            /**
             * Mask Outside
             * @default false
             */
            mask_outside: boolean;
            /**
             * Min Side
             * @default 32
             */
            min_side: number;
            /** Occurrence Id */
            occurrence_id?: string | null;
            /** Release Id */
            release_id?: string | null;
            /**
             * Square
             * @default true
             */
            square: boolean;
            /** Text */
            text?: string | null;
        };
        /**
         * SimilaritySearchOut
         * @description One page of the candidates nearest the subject, best first. Changes nothing.
         */
        SimilaritySearchOut: {
            /** Considered */
            considered: number;
            /** Evidence Revision */
            evidence_revision: string;
            extraction: components["schemas"]["RegionExtractionOut"] | null;
            /** Hits */
            hits: components["schemas"]["SimilarityHitOut"][];
            /** Identity */
            identity: string;
            /** Metric */
            metric: string;
            model: components["schemas"]["EmbeddingModelOut"];
            /** Next Cursor */
            next_cursor: string | null;
            scope: components["schemas"]["SimilarityScopeOut"];
            /** Score */
            score: string;
            /** Size */
            size: number;
            /** Subject Kind */
            subject_kind: string;
            text: components["schemas"]["TextQueryOut"] | null;
            /** Version */
            version: number;
        };
        /**
         * SingleJobBody
         * @description One job for the whole batch.
         */
        SingleJobBody: {
            /**
             * @description discriminator enum property added by openapi-typescript
             * @enum {string}
             */
            kind: "single";
        };
        /**
         * SkippedOccurrenceOut
         * @description A reached occurrence that got no proposal; `progress` is null when the job lacks it.
         */
        SkippedOccurrenceOut: {
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /**
             * Occurrence Id
             * Format: uuid
             */
            occurrence_id: string;
            /** Position */
            position: number;
            progress: components["schemas"]["AssetProgress"] | null;
        };
        /**
         * SourceCalibrationOut
         * @description A source's calibration, null when none is stated.
         */
        SourceCalibrationOut: {
            calibration: components["schemas"]["CalibrationOut"] | null;
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
        };
        /**
         * SourceKind
         * @description The shapes of raw input VisionSet accepts.
         *
         *     An enum, where ``DatasetChange.operation`` and ``VideoMetadata.codec`` are
         *     plain ``str``. That doctrine turns on one question — *can something outside
         *     this build write the value?* A change-log entry outlives the release that
         *     wrote it and a codec name is whatever the decoder that read it decides to
         *     call it, so both have to stay readable when they name something this build
         *     never heard of.
         *
         *     Neither applies here. ``SourceService`` and ``VideoImportService`` are the
         *     only two doors to a ``Source``, so no foreign writer exists;
         *     the kernel **branches** on this value, in the invariant tying
         *     :attr:`Source.video` to
         *     :attr:`SourceKind.VIDEO`, and a branch on a magic string is the shape this
         *     codebase replaces with a table; and the set grows by a deliberate kernel
         *     change with a service method behind it. That is ``ImageFormat`` /
         *     ``BatchState`` / ``IngestState`` territory, and it costs persistence nothing
         *     — a ``StrEnum`` member *is* a ``str``.
         * @enum {string}
         */
        SourceKind: "image_directory" | "video" | "point_cloud_directory" | "image_sequence" | "point_cloud_sequence";
        /**
         * SourceOut
         * @description A registered origin: a folder of stills, a clip, or a folder of point-cloud scans.
         */
        SourceOut: {
            frame: components["schemas"]["ScanFrame"] | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            kind: components["schemas"]["SourceKind"];
            /** Name */
            name: string;
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
            /**
             * Registered At
             * Format: date-time
             */
            registered_at: string;
            video: components["schemas"]["VideoProvenanceOut"] | null;
        };
        /**
         * SourcePage
         * @description A page of sources.
         */
        SourcePage: {
            /** Items */
            items: components["schemas"]["SourceOut"][];
            /** Total */
            total: number;
        };
        /**
         * SplitAssignmentOut
         * @description The folds a release's recipe produces over its frozen asset set.
         */
        SplitAssignmentOut: {
            /** Test */
            test: string[];
            /** Train */
            train: string[];
            /** Val */
            val: string[];
        };
        /**
         * SplitFoldReportOut
         * @description One fold of a cut: how much it holds, and what is labelled in it.
         */
        SplitFoldReportOut: {
            /** Actual */
            actual: number;
            /** Annotations */
            annotations: {
                [key: string]: number;
            };
            /** Assets */
            assets: number;
            /** Groups */
            groups: number;
            /** Requested */
            requested: number;
            /** Units */
            units: number;
        };
        /**
         * SplitGrouping
         * @description What a split keeps in one fold: an import's group label, or a block of a sequence.
         * @enum {string}
         */
        SplitGrouping: "group_label" | "sequence";
        /**
         * SplitRecipeBody
         * @description Train/val/test fractions and the seed that makes the cut reproducible.
         *
         *     `group_by: "group_label"` keeps an import's group label (a nuScenes scene) in
         *     one fold; `group_by: "sequence"`, which needs `block_size`, keeps each block of
         *     that many consecutive positions of a clip or imported sequence in one fold.
         *     Fractions then count groups or blocks. Omitted, the split is per asset.
         *     Identical bytes always share a fold.
         */
        SplitRecipeBody: {
            /** Block Size */
            block_size?: number | null;
            group_by?: components["schemas"]["SplitGrouping"] | null;
            /**
             * Seed
             * @default 0
             */
            seed: number;
            /** Test */
            test: number;
            /** Train */
            train: number;
            /** Val */
            val: number;
        };
        /**
         * SplitReportOut
         * @description What a release's recipe cut, per fold, and what to watch for in it.
         */
        SplitReportOut: {
            /** Assets */
            assets: number;
            /** Bridged Labels */
            bridged_labels: number;
            /** Merged By Content */
            merged_by_content: number;
            recipe: components["schemas"]["SplitRecipeBody"];
            test: components["schemas"]["SplitFoldReportOut"];
            train: components["schemas"]["SplitFoldReportOut"];
            /** Unlabelled Assets */
            unlabelled_assets: number;
            val: components["schemas"]["SplitFoldReportOut"];
            /** Warnings */
            warnings: components["schemas"]["SplitWarningOut"][];
        };
        /**
         * SplitWarningOut
         * @description Something about a cut worth a person's attention; it never refuses a publish.
         */
        SplitWarningOut: {
            /** Code */
            code: string;
            /** Message */
            message: string;
        };
        /**
         * StaleEmbeddingOut
         * @description A stored vector whose key no subject would get now, and why.
         */
        StaleEmbeddingOut: {
            /** Annotation Id */
            annotation_id: string | null;
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /** Key */
            key: string;
            /** Kind */
            kind: string;
            /** Occurrence Id */
            occurrence_id: string | null;
            /** Reason */
            reason: string;
        };
        /**
         * StepCompatibilityOut
         * @description One step's verdict over one kind of label the export carries, or over the step itself.
         *
         *     `label_class` and `geometry` are null on an entry about the step as a
         *     whole: no driver, no split, an unregistered version, or assets of a
         *     modality the step cannot read. `reasons` is empty exactly when `verdict` is
         *     `supported`. `annotations` counts the labels the step meets: every one for
         *     a resize, the train fold's for an augmentation.
         */
        StepCompatibilityOut: {
            /** Annotations */
            annotations: number;
            geometry: components["schemas"]["GeometryType"] | null;
            /** Label Class */
            label_class: string | null;
            /** Message */
            message: string;
            /** Modality */
            modality: ("image" | "point_cloud") | null;
            /** Reasons */
            reasons: components["schemas"]["ReasonCode"][];
            /** Step */
            step: string;
            verdict: components["schemas"]["Verdict"];
            /** Version */
            version: number | null;
        };
        /**
         * SubsetClassOut
         * @description One class of the compared vectors.
         */
        SubsetClassOut: {
            /** Label */
            label: string;
            /** Members */
            members: number;
            /** Selected */
            selected: number;
            /** Short */
            short: boolean;
        };
        /**
         * SubsetMethod
         * @enum {string}
         */
        SubsetMethod: "kcenter" | "facility";
        /**
         * SubsetParametersOut
         * @description How the subset was chosen.
         */
        SubsetParametersOut: {
            /** Budget */
            budget: number;
            /** Max Per Class */
            max_per_class: number | null;
            /** Method */
            method: string;
            /** Min Per Class */
            min_per_class: number | null;
            /** Seed */
            seed: number;
        };
        /**
         * SubsetPickOut
         * @description One recommended subject.
         */
        SubsetPickOut: {
            /** Annotation Id */
            annotation_id: string | null;
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /** Distance */
            distance: number | null;
            /** Key */
            key: string;
            /** Label Class */
            label_class: string | null;
            /** Occurrence Id */
            occurrence_id: string | null;
            /** Rank */
            rank: number;
            /** Reason */
            reason: string;
        };
        /**
         * SubsetQualityOut
         * @description How well a set stands for the compared vectors.
         */
        SubsetQualityOut: {
            /** Classes Present */
            classes_present: number;
            /** Classes Selected */
            classes_selected: number;
            /** Coverage Radius */
            coverage_radius: number;
            /** Mean Distance */
            mean_distance: number;
            /** Name */
            name: string;
            /** Redundancy */
            redundancy: number;
        };
        /**
         * SuggestParameter
         * @description A setting that shapes a suggestion. Order is display order.
         * @enum {string}
         */
        SuggestParameter: "tolerance" | (string & {});
        /**
         * SuggestPoint
         * @description One click, in the asset's own pixel coordinates.
         *
         *     An object rather than a two-element array because a JSON ``[x, y]`` is a
         *     shape a generated client types as ``number[]`` and a reader has to guess the
         *     order of. The domain's own tuples are fine — Python has positional meaning —
         *     but the wire is read by people.
         *
         *     Must be on the asset: `x` in `[0, width]` and `y` in `[0, height]`, both
         *     ends included. The bounds cannot be stated as field constraints, because
         *     they belong to the asset the request names rather than to the point, so a
         *     coordinate off the picture is refused by the route with
         *     `PROMPT_POINT_OUT_OF_BOUNDS` rather than by this schema.
         */
        SuggestPoint: {
            /** X */
            x: number;
            /** Y */
            y: number;
        };
        /**
         * SuggestRequest
         * @description Where somebody clicked, on what, through which connection.
         *
         *     Everything travels in the body rather than in the path: the call names an
         *     asset *and* a connection, and neither owns the other. Putting one in the path
         *     would make it look like the parent of the request, which is how a URL is
         *     read.
         */
        SuggestRequest: {
            /** Allowed Geometries */
            allowed_geometries: components["schemas"]["GeometryType"][];
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /**
             * Connection Id
             * Format: uuid
             */
            connection_id: string;
            /** Negative */
            negative?: components["schemas"]["SuggestPoint"][];
            /** Positive */
            positive: components["schemas"]["SuggestPoint"][];
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
            /**
             * Tolerance
             * @default 1
             */
            tolerance: number;
        };
        /**
         * SuggestedByBody
         * @description Which inference connection suggested a model's label, and how it was asked.
         *
         *     The server records the connection's own model, revision and driver; nothing
         *     here names a model. The prompt's contents are never sent or stored.
         */
        SuggestedByBody: {
            /** Components */
            components?: components["schemas"]["OriginComponentBody"][];
            /**
             * Connection Id
             * Format: uuid
             */
            connection_id: string;
            /** Prompt */
            prompt: string;
            /** Task */
            task?: string | null;
        };
        /**
         * SuggestedRegion
         * @description One proposed shape, and the contour it was reduced from.
         */
        SuggestedRegion: {
            /** Contour */
            contour: [
                number,
                number
            ][];
            /** Geometry */
            geometry: components["schemas"]["BboxGeometry"] | components["schemas"]["ObbGeometry"] | components["schemas"]["PolygonGeometry"] | components["schemas"]["PolylineGeometry"] | components["schemas"]["KeypointsGeometry"] | components["schemas"]["Polyline3DGeometry"] | components["schemas"]["Cuboid3DGeometry"] | components["schemas"]["MaskGeometry"] | components["schemas"]["ClassificationGeometry"];
        };
        /**
         * SuggestionOut
         * @description What the model proposes, or an honest nothing.
         *
         *     `regions` is empty when there is no suggestion, and that is an ordinary
         *     answer rather than an error: a click can land on sky, the model can be less
         *     sure than the caller asked for, the shape found can be one this class cannot
         *     hold, and the tolerance as set can leave nothing. A 404 or a 409 for any of
         *     those would be telling the caller they did something wrong when they did not.
         *
         *     `model_ref` is echoed on every answer, including the empty one, because it
         *     is what an accepted suggestion has to carry into its annotation — and a
         *     caller that had to remember which connection it asked would be keeping a
         *     second copy of something the response can simply state. `confidence` is the
         *     same: one number for the answer, because the model scored one mask and the
         *     pieces cut out of it are that same claim seen in parts.
         *
         *     `parameters` names which settings have any effect on the kind of shape this
         *     request will come back in, so a client renders exactly those and works none
         *     of it out for itself. It is empty for a box class, which is how a client is
         *     told to render no adjustments at all. It is present on an empty answer too,
         *     which is what lets somebody who adjusted their way into nothing adjust their
         *     way back out.
         */
        SuggestionOut: {
            applied: components["schemas"]["AppliedParameters"];
            /** Confidence */
            confidence: number;
            /** Model Ref */
            model_ref: string;
            /** Parameters */
            parameters: components["schemas"]["SuggestParameter"][];
            /** Regions */
            regions: components["schemas"]["SuggestedRegion"][];
        };
        /**
         * SuspectAnnotationReportOut
         * @description Suspect annotations of a dataset's trunk, highest score first. Read-only.
         */
        SuspectAnnotationReportOut: {
            /** Annotations */
            annotations: number;
            /** Class Count */
            class_count: number;
            /** Count */
            count: number;
            /** Duplicate Count */
            duplicate_count: number;
            /** Findings */
            findings: components["schemas"]["SuspectFindingOut"][];
            /** Flagged */
            flagged: number;
            /** Geometry Count */
            geometry_count: number;
            limits: components["schemas"]["QualityLimitsOut"];
            /** Models */
            models: string[];
            /** Predictions */
            predictions: number;
            /** Subject Id */
            subject_id: string;
            thresholds: components["schemas"]["SuspicionThresholdsOut"];
            /** Truncated */
            truncated: boolean;
            /** Unmeasured */
            unmeasured: number;
            /** Unreviewed */
            unreviewed: number;
            /** Version */
            version: number;
        };
        /**
         * SuspectFindingOut
         * @description A suspicion about one reviewed label, with its evidence; never a confirmed error.
         */
        SuspectFindingOut: {
            /** Annotation Id */
            annotation_id: string;
            /** Asset Id */
            asset_id: string;
            /** Confidence */
            confidence: number | null;
            /** Iou */
            iou: number;
            /** Kind */
            kind: string;
            /** Label Class */
            label_class: string;
            /** Model */
            model: string | null;
            /** Reason */
            reason: string;
            /** Related Class */
            related_class: string;
            /** Related Id */
            related_id: string;
            /** Score */
            score: number;
            /** Unit Id */
            unit_id: string;
        };
        /**
         * SuspectPrediction
         * @description One prediction a model already made, at an asset or a frame occurrence.
         */
        SuspectPrediction: {
            bbox: components["schemas"]["BboxGeometry"];
            /** Confidence */
            confidence?: number | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Label Class */
            label_class: string;
            /** Model */
            model: string;
            /**
             * Unit Id
             * Format: uuid
             */
            unit_id: string;
        };
        /**
         * SuspectPredictions
         * @description The predictions one report weighs; ids are distinct within a model.
         */
        SuspectPredictions: {
            /**
             * Predictions
             * @default []
             */
            predictions: components["schemas"]["SuspectPrediction"][];
        };
        /** SuspicionThresholdsOut */
        SuspicionThresholdsOut: {
            /** Duplicate Iou */
            duplicate_iou: number;
            /** Geometry Iou */
            geometry_iou: number;
            /** Match Iou */
            match_iou: number;
            /** Min Confidence */
            min_confidence: number;
        };
        /**
         * Task
         * @description A trainer-side task an export target accepts.
         *
         *     Open on the wire because it travels only as a target's task list, which a
         *     client renders member by member: a trainer gaining a task must not cost an
         *     older client the whole catalog.
         * @enum {string}
         */
        Task: "detect" | "segment" | "classify" | "pose" | "obb" | "semantic" | "depth" | "text_recognize" | (string & {});
        /**
         * TextQueryOut
         * @description The text searched with, the text side that encoded it, and the limits it is read under.
         */
        TextQueryOut: {
            /** Language */
            language: string;
            /** Limits */
            limits: string;
            model: components["schemas"]["EmbeddingModelOut"];
            /** Text */
            text: string;
        };
        /**
         * TextSpecBody
         * @description Which attributes of a text class are its transcription, legibility and reading order.
         *
         *     Each name is an attribute declared on the same class. `transcription` names a
         *     `string` attribute holding what the region reads; an empty string is a valid
         *     reading. `legibility` names a `boolean` attribute, true for a legible region
         *     and false for an unreadable or ignore-in-training one, never an empty
         *     transcription. `reading_order` names a
         *     `number` attribute. The three names are different attributes.
         */
        TextSpecBody: {
            /** Legibility */
            legibility?: string | null;
            /** Reading Order */
            reading_order?: string | null;
            /** Transcription */
            transcription: string;
        };
        /**
         * TrackClassBody
         * @description The class a track and every annotation it observes take.
         */
        TrackClassBody: {
            /** Label Class */
            label_class: string;
        };
        /**
         * TrackCreate
         * @description A new, empty track of one class.
         */
        TrackCreate: {
            /** External Id */
            external_id?: string | null;
            /** Label Class */
            label_class: string;
        };
        /**
         * TrackMerge
         * @description The track to absorb.
         */
        TrackMerge: {
            /**
             * Track Id
             * Format: uuid
             */
            track_id: string;
        };
        /**
         * TrackObservationOut
         * @description One occurrence a track observes, and the annotation drawn there.
         */
        TrackObservationOut: {
            /**
             * Annotation Id
             * Format: uuid
             */
            annotation_id: string;
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /**
             * Occurrence Id
             * Format: uuid
             */
            occurrence_id: string;
            /** Position */
            position: number;
            /** Timestamp */
            timestamp: number | null;
        };
        /**
         * TrackOut
         * @description One object followed through a sequence source, with its observations in position order.
         */
        TrackOut: {
            /** External Id */
            external_id: string | null;
            geometry_kind?: components["schemas"]["GeometryType"] | null;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Label Class */
            label_class: string;
            /** Observations */
            observations: components["schemas"]["TrackObservationOut"][];
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
        };
        /**
         * TrackPage
         * @description A page of tracks.
         */
        TrackPage: {
            /** Items */
            items: components["schemas"]["TrackOut"][];
            /** Total */
            total: number;
        };
        /**
         * TrackProposalAcceptRequest
         * @description The proposed tracks a person accepts, and the origin they were proposed against.
         */
        TrackProposalAcceptRequest: {
            origin: components["schemas"]["TrackProposalOriginBody"];
            /** Tracks */
            tracks: components["schemas"]["TrackProposalBody"][];
        };
        /**
         * TrackProposalAcceptanceOut
         * @description The tracks an acceptance stored, and how many selected were already stored.
         */
        TrackProposalAcceptanceOut: {
            /** Already Accepted */
            already_accepted: number;
            /** Annotations Written */
            annotations_written: number;
            /** Tracks */
            tracks: components["schemas"]["TrackOut"][];
        };
        /**
         * TrackProposalBody
         * @description One proposed track: a class and its frames in position order. Sent back unchanged.
         */
        TrackProposalBody: {
            /** Frames */
            frames: components["schemas"]["TrackProposalFrameBody"][];
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /** Label Class */
            label_class: string;
        };
        /**
         * TrackProposalFrameBody
         * @description One occurrence a proposed track observes, and the box proposed there.
         */
        TrackProposalFrameBody: {
            /**
             * Annotation Id
             * Format: uuid
             */
            annotation_id: string;
            /**
             * Asset Id
             * Format: uuid
             */
            asset_id: string;
            /** Confidence */
            confidence: number;
            /** Content Hash */
            content_hash: string;
            geometry: components["schemas"]["BboxBody"];
            /** Label */
            label?: string | null;
            /**
             * Occurrence Id
             * Format: uuid
             */
            occurrence_id: string;
            /** Position */
            position: number;
        };
        /**
         * TrackProposalOriginBody
         * @description What a tracking run was made against. Sent back unchanged to accept from it.
         */
        TrackProposalOriginBody: {
            /** Algorithm */
            algorithm: string;
            /**
             * Connection Id
             * Format: uuid
             */
            connection_id: string;
            /** End */
            end: number;
            /**
             * Job Id
             * Format: uuid
             */
            job_id: string;
            /** Minimum Confidence */
            minimum_confidence: number;
            /** Mode */
            mode: string;
            /** Model Id */
            model_id: string;
            /** Model Ref */
            model_ref: string;
            /** Model Revision */
            model_revision: string;
            parameters: components["schemas"]["AssociationParametersBody"];
            /** Prompt */
            prompt: string;
            /** Runtime */
            runtime: string | null;
            /** Schema Version */
            schema_version: number;
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
            /** Start */
            start: number;
        };
        /**
         * TrackProposalRequest
         * @description Which detector to run over which positions of a sequence, and how to link its boxes.
         */
        TrackProposalRequest: {
            association?: components["schemas"]["AssociationParametersBody"] | null;
            /**
             * Connection Id
             * Format: uuid
             */
            connection_id: string;
            /** End */
            end: number;
            /** Minimum Confidence */
            minimum_confidence?: number | null;
            /** @default detection_association */
            mode: components["schemas"]["TrackingMode"];
            /** Prompt */
            prompt?: string | null;
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
            /** Start */
            start: number;
        };
        /**
         * TrackProposalSetOut
         * @description The tracks a run proposed over a range. Nothing is written; accept to store some.
         */
        TrackProposalSetOut: {
            /** Detections Discarded */
            detections_discarded: number;
            /** Detections Out Of Bounds */
            detections_out_of_bounds: number;
            /** Detections Unlinked */
            detections_unlinked: number;
            /** Frames Run */
            frames_run: number;
            origin: components["schemas"]["TrackProposalOriginBody"];
            /** Stopped At */
            stopped_at: number | null;
            stopped_progress: components["schemas"]["AssetProgress"] | null;
            /** Tracks */
            tracks: components["schemas"]["TrackProposalBody"][];
        };
        /**
         * TrackSplit
         * @description Where to cut: this occurrence and every later one move to a new track.
         */
        TrackSplit: {
            /**
             * Occurrence Id
             * Format: uuid
             */
            occurrence_id: string;
        };
        /**
         * TrackSplitOut
         * @description The shortened track, and the new one holding the cut-off observations.
         */
        TrackSplitOut: {
            created: components["schemas"]["TrackOut"];
            kept: components["schemas"]["TrackOut"];
        };
        /**
         * TrackStatusOut
         * @description How far one batch's work on a track's observed assets has got.
         */
        TrackStatusOut: {
            /**
             * Batch Id
             * Format: uuid
             */
            batch_id: string;
            /** Outside */
            outside: number;
            progress: components["schemas"]["ProgressCounts"];
            /** Settled */
            settled: boolean;
            /**
             * Track Id
             * Format: uuid
             */
            track_id: string;
        };
        /**
         * TrackingAuth
         * @description Which authentication the MLflow client would send, in MLflow's own precedence.
         * @enum {string}
         */
        TrackingAuth: "none" | "basic" | "token" | "client_certificate";
        /**
         * TrackingMode
         * @description How a sequence is tracked: linking per-frame detections, or carrying a mask forward.
         * @enum {string}
         */
        TrackingMode: "detection_association" | "mask_propagation";
        /**
         * TrackingServerOut
         * @description The tracking server's scheme, host and port. Never its path, query or credentials.
         *
         *     `host` is null for a scheme that names no host, such as a local store;
         *     `port` is null unless the address names one.
         */
        TrackingServerOut: {
            /** Host */
            host: string | null;
            /** Port */
            port: number | null;
            /** Scheme */
            scheme: string;
        };
        /**
         * TrackingStatusOut
         * @description Whether MLflow tracking is on, and what it would need to run — never a secret.
         *
         *     With tracking off only the flag is read, so `experiment`, `server` and `auth`
         *     are null and both certificate flags are false. `auth` names which
         *     authentication is configured, in MLflow's precedence: basic needs both a
         *     username and a password, and wins over a token. `problem` is the refusal a
         *     run would meet, worded as its remedy; null when there is none.
         */
        TrackingStatusOut: {
            auth: components["schemas"]["TrackingAuth"] | null;
            /** Ca Bundle Configured */
            ca_bundle_configured: boolean;
            /** Client Certificate Configured */
            client_certificate_configured: boolean;
            /** Client Installed */
            client_installed: boolean;
            /** Enabled */
            enabled: boolean;
            /** Experiment */
            experiment: string | null;
            /** Problem */
            problem: string | null;
            server: components["schemas"]["TrackingServerOut"] | null;
        };
        /**
         * UncertaintyMethod
         * @enum {string}
         */
        UncertaintyMethod: "entropy" | "margin";
        /**
         * Verdict
         * @description What one step does with one kind of label.
         * @enum {string}
         */
        Verdict: "supported" | "conditional" | "refused";
        /**
         * VertexVisibility
         * @description What is known about one vertex of a path: COCO keypoint visibility's three states.
         *
         *     The integers are COCO's own ``v`` values, so a keypoint exporter writes them
         *     unchanged. ``UNLABELED`` is a vertex nobody judged, which is not the same
         *     claim as ``OCCLUDED`` (judged, and hidden) — a format with a binary flag has
         *     to decide what an unjudged vertex becomes, and each one says so where it
         *     writes it.
         *
         *     Closed and integer on the wire: it is accepted in requests, so it can never
         *     be an open vocabulary, and a client switching on three numbers needs no
         *     string table.
         * @enum {integer}
         */
        VertexVisibility: 0 | 1 | 2;
        /**
         * VideoImportOut
         * @description A browser-driven import: how many frames are expected, and how many arrived.
         */
        VideoImportOut: {
            /** Batch Id */
            batch_id: string | null;
            /** Expected Frame Count */
            expected_frame_count: number;
            /**
             * Id
             * Format: uuid
             */
            id: string;
            /**
             * Project Id
             * Format: uuid
             */
            project_id: string;
            /** Received Frame Count */
            received_frame_count: number;
            /**
             * Source Id
             * Format: uuid
             */
            source_id: string;
            /**
             * Started At
             * Format: date-time
             */
            started_at: string;
            state: components["schemas"]["VideoImportState"];
            /**
             * Updated At
             * Format: date-time
             */
            updated_at: string;
        };
        /**
         * VideoImportStart
         * @description Everything a session needs to be opened, which is metadata and no bytes.
         *
         *     `batch_id` and `batch_name` are the two ways of naming where the frames
         *     land, exactly as on `POST /sources/{source_id}/ingest-jobs`: the first joins
         *     a draft batch that already exists, the second names one the commit creates,
         *     and neither lets the batch take the clip's own name. Sending both is
         *     refused rather than resolved — a body that names a batch *and* asks for a new
         *     one says two different things, and picking one of them silently is how
         *     somebody's frames end up somewhere they did not choose.
         */
        VideoImportStart: {
            /** Batch Id */
            batch_id?: string | null;
            /** Batch Name */
            batch_name?: string | null;
            /** Display Name */
            display_name: string;
            /**
             * Extraction Fps
             * @default 1
             */
            extraction_fps: number;
            /** Group Label */
            group_label?: string | null;
            /** Materializer */
            materializer?: string | null;
            metadata: components["schemas"]["VideoMetadataBody"];
            /**
             * Ranges
             * @default []
             */
            ranges: components["schemas"]["ClipRange"][];
            /**
             * Scale Percent
             * @default 100
             */
            scale_percent: number;
        };
        /**
         * VideoImportState
         * @description Lifecycle: ``open`` -> (``committed`` | ``aborted``). Both ends are final.
         *
         *     No transition table beside it, unlike ``BatchState`` or ``IngestState``.
         *     Those have enough edges — and enough callers asking "may I?" before moving —
         *     that the legality is a fact worth declaring once and testing as a whole. This
         *     has two edges out of one state and exactly one service that moves it, so a
         *     table would be a lookup restating the guard next to it.
         *
         *     There is no edge back to ``open``, and that is the invariant the session
         *     exists to protect. A committed session has already turned its staged frames
         *     into assets somebody may be annotating; an aborted one has thrown its frames
         *     away. Re-opening either would mean appending frames to a count that has
         *     already been spent.
         * @enum {string}
         */
        VideoImportState: "open" | "committed" | "aborted";
        /**
         * VideoMetadataBody
         * @description What a client's decoder read off the clip, as displayed.
         *
         *     `fps` is the rate the clip was **shot** at, not the rate it is being cut at
         *     — that one is `extraction_fps`, and it belongs to the import rather than to
         *     the file. Omit it, or send `null`, when the decoder reports no single rate: a
         *     variable-frame-rate clip has none, and the extraction rate standing in for it
         *     would record a property the clip does not have.
         */
        VideoMetadataBody: {
            /** Codec */
            codec: string;
            /** Duration Seconds */
            duration_seconds: number;
            /** Fps */
            fps?: number | null;
            /** Height */
            height: number;
            /** Width */
            width: number;
        };
        /**
         * VideoProvenanceOut
         * @description What a clip turned out to be, and the cut it is decomposed by.
         *
         *     `ranges` is the canonical form of the selection the source was registered
         *     with — clamped to the clip, sorted, overlaps merged — and empty means the
         *     whole clip. Like `extraction_fps`, it is part of the source's identity. An
         *     exact-count cut has `sample_counts` instead of a rate, and its ranges are
         *     stored sorted but never clamped or merged.
         *
         *     `scale_percent` is the percent of the native size extracted frames are
         *     stored at; 100 means unscaled. `width` and `height` stay the clip's own —
         *     what is stored is each dimension scaled by this percent. Also part of the
         *     source's identity.
         *
         *     `policy_version` and `materializer` describe the *decomposition* rather than
         *     the clip, and both are `null` for a source registered before either existed.
         *     Frame bytes are not reproducible across decoders, so rather than promise a
         *     reproducibility nobody can keep, a source says which spelling of the sampling
         *     rules was in force and what drew the frames — which is only legible to a
         *     client if it is published, so it is.
         */
        VideoProvenanceOut: {
            /** Codec */
            codec: string;
            /** Duration Seconds */
            duration_seconds: number;
            /** Extraction Fps */
            extraction_fps: number | null;
            /** Fps */
            fps: number | null;
            /** Height */
            height: number;
            /** Materializer */
            materializer: string | null;
            /** Policy Version */
            policy_version: number | null;
            /** Ranges */
            ranges: components["schemas"]["ClipRange"][];
            /** Sample Counts */
            sample_counts: number[];
            /** Scale Percent */
            scale_percent: number;
            /** Width */
            width: number;
        };
        /**
         * WeightDownloadOut
         * @description A connection's weight transfer: which job, how far it has got, how it ended.
         *
         *     Present whenever a download has ever been asked for on this connection, and
         *     describing the most recent one. It is how a client shows a transfer it did not
         *     itself start: a download outlives the request that launched it and the page
         *     that asked, so a reload, a second tab or another machine all read the same
         *     progress from here rather than from a job id somebody happened to keep.
         *
         *     Polling this — through the connection or through
         *     `GET /background-jobs/{job_id}` — never affects the run. The job is dispatched
         *     to a worker process the server owns; no client disconnect cancels or pauses
         *     it, and closing the browser during a download is not a way to stop one.
         *
         *     **It is not a setup state.** `setup_state` says whether the weights are
         *     *here*; this says whether something is currently fetching them. The two are
         *     separate on purpose: a connection is `ready` only once a snapshot is complete,
         *     so there is no moment at which one is half set up.
         */
        WeightDownloadOut: {
            /** Bytes Done */
            bytes_done: number;
            /** Bytes Total */
            bytes_total: number | null;
            /** Error */
            error: string | null;
            /** Error Code */
            error_code: string | null;
            /**
             * Job Id
             * Format: uuid
             */
            job_id: string;
            state: components["schemas"]["BackgroundJobState"];
        };
        /**
         * WeightsAvailability
         * @description Whether a pinned snapshot is usable from the shared cache now.
         * @enum {string}
         */
        WeightsAvailability: "available" | "unverified" | "incomplete" | "missing" | "damaged";
        /**
         * WeightsCacheOut
         * @description What the shared Hugging Face cache holds of one pinned snapshot, read offline.
         */
        WeightsCacheOut: {
            /** Bytes Cached */
            bytes_cached: number;
            /** Bytes Total */
            bytes_total: number | null;
            /** Files Damaged */
            files_damaged: number;
            /** Files Expected */
            files_expected: number | null;
            /** Files Missing */
            files_missing: number;
            status: components["schemas"]["WeightsAvailability"];
        };
        /**
         * WithheldActionsOut
         * @description Actions a writable asset does not declare, and the refusal code asking for one gets.
         */
        WithheldActionsOut: {
            /** Actions */
            actions: components["schemas"]["AssetAction"][];
            /** Code */
            code: string;
        };
        /**
         * WorkspaceSettingsOut
         * @description The read-only settings of the process answering, from the environment it started with.
         *
         *     Changing any of them takes a restart. Nothing here is editable over HTTP.
         */
        WorkspaceSettingsOut: {
            executor: components["schemas"]["ExecutorStatusOut"];
            tracking: components["schemas"]["TrackingStatusOut"];
            /** Version */
            version: string;
        };
        /**
         * WorkspaceTotalsOut
         * @description Four counts over the whole workspace.
         */
        WorkspaceTotalsOut: {
            /** Annotations */
            annotations: number;
            /** Assets */
            assets: number;
            /** Projects */
            projects: number;
            /** Releases */
            releases: number;
        };
    };
    responses: never;
    parameters: never;
    requestBodies: never;
    headers: never;
    pathItems: never;
}
export type $defs = Record<string, never>;
export interface operations {
    compare_analytics: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AnalyticsComparisonBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnalyticsComparisonOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_selection_occurrences: {
        parameters: {
            query?: {
                /** @description How many occurrences to return. */
                limit?: number;
                /** @description How many items to skip. Counts from the start of the collection. */
                offset?: number;
            };
            header?: never;
            path: {
                token: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["OccurrenceRefPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_augmentation_operations: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AugmentOperationPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_background_jobs: {
        parameters: {
            query?: {
                /** @description Only jobs in these states. Repeat the parameter for several. Omitted, every job is returned. */
                state?: components["schemas"]["BackgroundJobState"][] | null;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BackgroundJobPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_background_job: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BackgroundJobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_background_job_artifact: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The file the job produced. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/octet-stream": unknown;
                    "application/zip": unknown;
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    cancel_background_job: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BackgroundJobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_batch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                batch_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    delete_batch: {
        parameters: {
            query?: {
                /** @description Required to destroy data. The kernel refuses the request without it. */
                confirm?: boolean;
            };
            header?: never;
            path: {
                batch_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    approve_batch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                batch_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["BatchApprove"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_batch_assets: {
        parameters: {
            query?: {
                /** @description How many items to return. Everything from `offset` on by default. */
                limit?: number | null;
                /** @description How many items to skip. Counts from the start of the collection. */
                offset?: number;
                /** @description Keep only assets in these states. Repeat the parameter per state. */
                progress?: components["schemas"]["AssetProgress"][] | null;
                /** @description `membership` is stored order; `confidence` is lowest model confidence first, unscored last, ties in membership order. */
                sort?: components["schemas"]["AssetSort"];
                /** @description Keep only the assets this job carries. Omit for the whole batch. */
                job?: string | null;
            };
            header?: never;
            path: {
                batch_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchAssetPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    add_batch_assets: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                batch_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BatchMembership"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchMembershipOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    remove_batch_assets: {
        parameters: {
            query: {
                /** @description An asset to remove from the batch. Repeat the parameter per id. */
                id: string[];
            };
            header?: never;
            path: {
                batch_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchMembershipOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    complete_batch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                batch_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    create_correction_batch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                batch_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BatchCorrection"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    finish_batch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                batch_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchFinishedOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_batch_jobs: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                batch_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    pre_label_plan: {
        parameters: {
            query: {
                connection_id: string;
                /** @description Which of the model's shapes the run would write — `PreLabelRequest.geometries`, for the plan. Repeat the parameter per shape. Omit for every shape the model produces. */
                geometries?: components["schemas"]["GeometryType"][] | null;
                task?: string | null;
                prompt?: string | null;
            };
            header?: never;
            path: {
                batch_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PreLabelPlanOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    pre_label_batch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                batch_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PreLabelRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PreLabelFanOutOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    promote_batch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                batch_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AssetPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    repin_batch: {
        parameters: {
            query?: {
                allow_destructive?: boolean;
            };
            header?: never;
            path: {
                batch_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    start_batch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                batch_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_dataset: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DatasetOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_analytics_metrics: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnalyticsMetricPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    query_dataset_analytics: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AnalyticsQueryBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnalyticsResultOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_dataset_assets: {
        parameters: {
            query?: {
                /** @description How many items to return. Everything from `offset` on by default. */
                limit?: number | null;
                /** @description How many items to skip. Counts from the start of the collection. */
                offset?: number;
                /** @description Keep only assets whose file name contains this text. */
                q?: string | null;
                /** @description Keep only assets carrying a label of any class named. Repeatable. */
                label_class?: string[] | null;
                /** @description Keep only the assets this release of the dataset names. */
                release_id?: string | null;
            };
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DatasetAssetPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    remove_dataset_asset: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_dataset_asset_annotations: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnnotationPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_dataset_changes: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DatasetChangePage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    dataset_embedding_evidence: {
        parameters: {
            query?: {
                context_margin?: number;
                min_side?: number;
                square?: boolean;
                mask_outside?: boolean;
            };
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EmbeddingEvidenceOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    dataset_image_signals: {
        parameters: {
            query?: {
                min_short_edge?: number | null;
                max_aspect_ratio?: number | null;
                min_sharpness?: number | null;
                min_brightness?: number | null;
                max_brightness?: number | null;
                max_clipped_fraction?: number | null;
                min_contrast?: number | null;
            };
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ImageSignalReportOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    dataset_outliers: {
        parameters: {
            query?: {
                kind?: components["schemas"]["EmbeddingSubjectKind"];
                method?: components["schemas"]["OutlierMethod"] | null;
                k?: number | null;
                max_lof?: number | null;
                max_knn_distance?: number | null;
                context_margin?: number;
                min_side?: number;
                square?: boolean;
                mask_outside?: boolean;
            };
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EmbeddingOutlierReportOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    dataset_quality: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QualityReportOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_releases: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReleasePage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    publish_release: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReleaseCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReleaseOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    dataset_representativeness: {
        parameters: {
            query?: {
                kind?: components["schemas"]["EmbeddingSubjectKind"];
                k?: number | null;
                clusters?: number | null;
                min_group_size?: number | null;
                coverage_radius?: number | null;
                seed?: number | null;
                group_by?: components["schemas"]["RepresentativenessGrouping"] | null;
                context_margin?: number;
                min_side?: number;
                square?: boolean;
                mask_outside?: boolean;
            };
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EmbeddingRepresentativenessReportOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    dataset_review_queue: {
        parameters: {
            query?: {
                size?: number | null;
                seed?: number | null;
                uncertainty?: components["schemas"]["UncertaintyMethod"] | null;
                uncertainty_weight?: number | null;
                diversity_weight?: number | null;
                coverage_weight?: number | null;
                max_per_class?: number | null;
                max_per_sequence?: number | null;
                use_vectors?: boolean;
            };
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ReviewQueueBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReviewQueueOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    dataset_stats: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DatasetStatsOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    dataset_subset: {
        parameters: {
            query: {
                budget: number;
                kind?: components["schemas"]["EmbeddingSubjectKind"];
                method?: components["schemas"]["SubsetMethod"] | null;
                seed?: number | null;
                min_per_class?: number | null;
                max_per_class?: number | null;
                context_margin?: number;
                min_side?: number;
                square?: boolean;
                mask_outside?: boolean;
            };
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EmbeddingSubsetReportOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    dataset_suspect_annotations: {
        parameters: {
            query?: {
                min_confidence?: number | null;
                match_iou?: number | null;
                geometry_iou?: number | null;
                duplicate_iou?: number | null;
            };
            header?: never;
            path: {
                dataset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SuspectPredictions"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SuspectAnnotationReportOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_export_targets: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExportTargetPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_formats: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FormatPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    format_matrix: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FormatMatrixOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_geometries: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["GeometryPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    health: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": {
                        [key: string]: string;
                    };
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_home: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["HomeOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_inference_connections: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectionPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    create_inference_connection: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConnectionCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectionOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_inference_connection: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                connection_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectionOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    delete_inference_connection: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                connection_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    update_inference_connection: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                connection_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ConnectionUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectionOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    check_connection_integrity: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                connection_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BackgroundJobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    download_connection_weights: {
        parameters: {
            query?: {
                /** @description Re-fetch the files an integrity check finds damaged. Off by default: only an explicit `true` replaces files already in the shared cache. */
                repair?: boolean;
            };
            header?: never;
            path: {
                connection_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BackgroundJobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    test_connection_endpoint: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                connection_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ConnectionOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description An http connection's endpoint did not answer */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    detect_instances: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DetectRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DetectionOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description An http connection's endpoint did not answer */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    inference_download_size: {
        parameters: {
            query: {
                model_id: string;
                model_revision: string;
            };
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DownloadSizeOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    validate_inference_pipeline: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PipelineValidateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PipelineValidationOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_providers: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProviderPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    suggest_region: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SuggestRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SuggestionOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description An http connection's endpoint did not answer */
            502: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_ingest_job: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IngestJobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    resume_ingest: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IngestJobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_job: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    add_annotations: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AnnotationCreate"][];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnnotationPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    delete_annotations: {
        parameters: {
            query: {
                /** @description An annotation to delete. Repeat the parameter per id. */
                id: string[];
            };
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    update_annotations: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AnnotationUpdate"][];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnnotationPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_asset_annotations: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnnotationPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    set_asset_progress: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AssetProgressSet"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AssetProgressOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    propose_annotations: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProposalRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProposalSetOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    accept_proposals: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProposalAcceptRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProposalAcceptanceOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    assign_job: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["JobAssign"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    complete_job: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    confirm_pre_labeled: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["PreLabelConfirmationSet"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PreLabelConfirmationOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    next_pending_assets: {
        parameters: {
            query?: {
                /** @description How many waiting assets to hand out. Fewer if fewer remain. */
                n?: number;
            };
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AssetPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    pre_label_job: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["JobPreLabelRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BackgroundJobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    abandon_pre_label_run: {
        parameters: {
            query?: {
                /** @description Required to destroy data. The kernel refuses the request without it. */
                confirm?: boolean;
            };
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PreLabelAbandonRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_job_progress: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProgressCounts"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    propose_sequence_job: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SequenceProposalRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BackgroundJobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    accept_sequence_proposals: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SequenceAcceptRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProposalAcceptanceOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    review_sequence_proposals: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SequenceReviewRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SequenceReviewOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_sequence_run: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SequenceRunOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    start_job: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["JobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    propose_tracks_job: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TrackProposalRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BackgroundJobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    accept_track_proposals: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TrackProposalAcceptRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrackProposalAcceptanceOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_track_proposals: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
                run_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrackProposalSetOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    start_track: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ObservationCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrackOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    delete_track: {
        parameters: {
            query?: {
                /** @description Also delete every annotation the track observes. */
                with_annotations?: boolean;
            };
            header?: never;
            path: {
                job_id: string;
                track_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    set_track_class: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
                track_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TrackClassBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrackOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    merge_tracks: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
                track_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TrackMerge"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrackOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    observe_track: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
                track_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ObservationCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrackOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    unobserve_track: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
                track_id: string;
                occurrence_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    split_track: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
                track_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TrackSplit"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrackSplitOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    unobserve_track_many: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                job_id: string;
                track_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ObservationsRemove"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrackOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_projects: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProjectPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    create_project: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProjectCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProjectOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_project: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProjectOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    delete_project: {
        parameters: {
            query?: {
                /** @description Required to destroy data. The kernel refuses the request without it. */
                confirm?: boolean;
            };
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    update_project: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProjectUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProjectOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_project_assets: {
        parameters: {
            query?: {
                /** @description How many items to return. Everything from `offset` on by default. */
                limit?: number | null;
                /** @description How many items to skip. Counts from the start of the collection. */
                offset?: number;
                /** @description Only the assets this source produced. A source of another project is 404. */
                source_id?: string | null;
            };
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AssetPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_asset: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AssetOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_asset_batches: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_asset_calibration: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AssetCalibrationOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    set_asset_calibration: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CalibrationBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AssetCalibrationOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    clear_asset_calibration: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_asset_content: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The bytes, streamed. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/octet-stream": unknown;
                    "image/jpeg": unknown;
                    "image/png": unknown;
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_asset_depth: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AssetDepthOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    set_asset_depth: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_set_asset_depth"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DepthAttachmentOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The upload is over the size a request may hold */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    clear_asset_depth: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_asset_depth_data: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The VSDEPTH1 bytes. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/octet-stream": unknown;
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    estimate_asset_depth: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["DepthEstimateRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DepthAttachmentOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_asset_embeddings: {
        parameters: {
            query?: {
                context_margin?: number;
                min_side?: number;
                square?: boolean;
                mask_outside?: boolean;
            };
            header?: never;
            path: {
                project_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EmbeddingListOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_asset_occurrences: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FrameOccurrencePage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_asset_points: {
        parameters: {
            query?: {
                /** @description The most points to return; the scan is thinned by a whole stride to fit. */
                max_points?: number;
            };
            header?: never;
            path: {
                project_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The thinned scan, as the VSPC buffer. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/octet-stream": unknown;
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_asset_thumbnail: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                asset_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The cached preview, streamed. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "image/jpeg": unknown;
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_batches: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    create_batch: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["BatchCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    pre_label_project_batches: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["ProjectPreLabelRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PreLabelFanOutOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_curation_views: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CurationViewPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    create_curation_view: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CurationViewCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CurationViewStateOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_curation_view: {
        parameters: {
            query?: {
                revision?: number | null;
                status?: components["schemas"]["CurationItemStatus"] | null;
                limit?: number;
                /** @description How many items to skip. Counts from the start of the collection. */
                offset?: number;
            };
            header?: never;
            path: {
                project_id: string;
                name: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CurationViewDetailOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    revise_curation_view: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                name: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CurationViewRevise"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CurationViewStateOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    delete_curation_view: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                name: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    freeze_curation_view: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                name: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CurationViewStateOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    set_curation_item_status: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                name: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CurationItemStatusBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CurationItemOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    run_curation_view: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                name: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["CurationViewStateOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_project_dataset: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["DatasetOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    embed_assets: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AssetEmbedRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EmbeddingRunOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    find_near_duplicates: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["NearDuplicateBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["NearDuplicatesOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    embed_confirmed_regions: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RegionEmbedRequest"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["EmbeddingRunOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    search_similar: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SimilaritySearchBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SimilaritySearchOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    preview_preprocessing: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PreprocessingPreviewBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PreprocessingPreviewOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_preprocessing_recipes: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PreprocessingRecipePage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    create_preprocessing_recipe: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PreprocessingRecipeCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PreprocessingRecipeOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_preprocessing_recipe: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                /** @description The recipe's name, unique within the project. */
                name: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PreprocessingRecipeOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    update_preprocessing_recipe: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                /** @description The recipe's name, unique within the project. */
                name: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["PreprocessingRecipeUpdate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["PreprocessingRecipeOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    delete_preprocessing_recipe: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                /** @description The recipe's name, unique within the project. */
                name: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_project_progress: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProgressCounts"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_active_schema: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SchemaVersionOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_blocking_assets: {
        parameters: {
            query?: {
                /** @description How many items to return. Everything from `offset` on by default. */
                limit?: number | null;
                /** @description How many items to skip. Counts from the start of the collection. */
                offset?: number;
            };
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SchemaVersionCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BlockingAssetPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    compare_schema_versions: {
        parameters: {
            query: {
                /** @description The version to compare *from*, 1..N. */
                from: number;
                /** @description The version to compare *to*, 1..N. */
                to: number;
            };
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SchemaDiffOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_schema_draft: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                /** @description Which kind of work the draft belongs to. */
                kind: components["schemas"]["SchemaProvenance"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SchemaDraftOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    save_schema_draft: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                /** @description Which kind of work the draft belongs to. */
                kind: components["schemas"]["SchemaProvenance"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SchemaDraftBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SchemaDraftOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    discard_schema_draft: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                /** @description Which kind of work the draft belongs to. */
                kind: components["schemas"]["SchemaProvenance"];
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    publish_schema_draft: {
        parameters: {
            query?: {
                /** @description Required when the new version narrows the labeling contract. */
                allow_destructive?: boolean;
            };
            header?: never;
            path: {
                project_id: string;
                /** @description Which kind of work the draft belongs to. */
                kind: components["schemas"]["SchemaProvenance"];
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SchemaDraftPublish"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SchemaPublicationOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    preview_schema_change: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SchemaVersionCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SchemaChangePreviewOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_schema_versions: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SchemaVersionPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    create_schema_version: {
        parameters: {
            query?: {
                /** @description Required when the new version narrows the labeling contract. */
                allow_destructive?: boolean;
            };
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["SchemaVersionCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SchemaPublicationOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_schema_version: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
                /** @description A schema version, 1..N. */
                version: number;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SchemaVersionOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_sources: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourcePage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    register_image_source: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_register_image_source"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourceOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The upload is over the size a request may hold */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    register_point_cloud_source: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_register_point_cloud_source"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourceOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The upload is over the size a request may hold */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_project_stats: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ProjectStatsOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    launch_thumbnail_backfill: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BackgroundJobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    start_video_import: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["VideoImportStart"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VideoImportOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    start_video_ingest: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                project_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_start_video_ingest"];
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BackgroundJobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The upload is over the size a request may hold */
            413: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_recipe_presets: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RecipePresetPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_release: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                release_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReleaseOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    query_release_analytics: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                release_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["AnalyticsQueryBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["AnalyticsResultOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_release_assignment: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                release_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SplitAssignmentOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    export_release: {
        parameters: {
            query?: {
                /** @description Required when the format cannot carry everything the release holds. */
                allow_lossy?: boolean;
                /** @description A recipe of the release's project, as `GET /projects/{project_id}/preprocessing-recipes` names it. Omit for no transform. */
                recipe?: string | null;
                /** @description A name from `GET /export-targets`. */
                target?: string | null;
                /** @description A name from `GET /formats`. */
                format?: string | null;
                include_class?: string[];
                exclude_class?: string[];
            };
            header?: never;
            path: {
                release_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BackgroundJobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    check_export: {
        parameters: {
            query?: {
                /** @description A recipe of the release's project, as `GET /projects/{project_id}/preprocessing-recipes` names it. Omit for no transform. */
                recipe?: string | null;
                /** @description A name from `GET /export-targets`. */
                target?: string | null;
                /** @description A name from `GET /formats`. */
                format?: string | null;
                include_class?: string[];
                exclude_class?: string[];
            };
            header?: never;
            path: {
                release_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ExportCompatibilityOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_release_manifest: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                release_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description The canonical manifest document, byte for byte. */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": unknown;
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_release_quality: {
        parameters: {
            query?: {
                /** @description A name from `GET /export-targets`. */
                target?: string | null;
                /** @description A name from `GET /formats`. */
                format?: string | null;
            };
            header?: never;
            path: {
                release_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["QualityReportOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    assess_recipe: {
        parameters: {
            query?: {
                /** @description A name from `GET /export-targets`. */
                target?: string | null;
                /** @description A name from `GET /formats`. */
                format?: string | null;
                include_class?: string[];
                exclude_class?: string[];
            };
            header?: never;
            path: {
                release_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["RecipeSpecBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["RecipeAssessmentOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_release_split_report: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                release_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SplitReportOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    verify_release: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                release_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ReleaseVerificationOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_workspace_settings: {
        parameters: {
            query?: never;
            header?: never;
            path?: never;
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["WorkspaceSettingsOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_source: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourceOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_source_calibration: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourceCalibrationOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    set_source_calibration: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["CalibrationBody"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["SourceCalibrationOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    clear_source_calibration: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_ingest_jobs: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IngestJobPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    start_ingest: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: {
            content: {
                "application/json": components["schemas"]["IngestStart"] | null;
            };
        };
        responses: {
            /** @description Successful Response */
            202: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["IngestJobOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_frame_occurrences: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["FrameOccurrencePage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    list_tracks: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrackPage"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    create_track: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                source_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "application/json": components["schemas"]["TrackCreate"];
            };
        };
        responses: {
            /** @description Successful Response */
            201: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrackOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_track: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                track_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrackOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_track_status: {
        parameters: {
            query: {
                /** @description The batch whose work on the track to count. */
                batch_id: string;
            };
            header?: never;
            path: {
                track_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["TrackStatusOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    get_video_import: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                import_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VideoImportOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    abort_video_import: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                import_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            204: {
                headers: {
                    [name: string]: unknown;
                };
                content?: never;
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    commit_video_import: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                import_id: string;
            };
            cookie?: never;
        };
        requestBody?: never;
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["BatchOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
    append_video_import_frames: {
        parameters: {
            query?: never;
            header?: never;
            path: {
                import_id: string;
            };
            cookie?: never;
        };
        requestBody: {
            content: {
                "multipart/form-data": components["schemas"]["Body_append_video_import_frames"];
            };
        };
        responses: {
            /** @description Successful Response */
            200: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["VideoImportOut"];
                };
            };
            /** @description Missing or invalid bearer token */
            401: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description No such resource */
            404: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The resource's state refuses this request */
            409: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The request payload is not processable */
            422: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description Unhandled server error, with an incident id */
            500: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
            /** @description The workspace is busy; retry after the header says */
            503: {
                headers: {
                    [name: string]: unknown;
                };
                content: {
                    "application/json": components["schemas"]["ErrorBody"];
                };
            };
        };
    };
}

/** A member of an open vocabulary, or a value a compatible release added after this build. */
export type OpenMember<A extends string> = A | (string & {});

/** The members this build compiled against, per vocabulary the contract may grow. */
export interface KnownMembers {
  AssetAction: "annotate" | "observe" | "skip" | "restore" | "confirm" | "submit_for_review" | "accept" | "return_to_annotator";
  BatchAction: "approve" | "start" | "complete" | "repin" | "promote" | "create_correction" | "pre_label" | "edit_membership" | "delete";
  ConnectionAction: "download_weights" | "check_integrity" | "test_endpoint" | "update" | "update_model" | "delete";
  JobAction: "start" | "pre_label" | "complete";
  LabelKind: "classification" | "bbox" | "obb" | "polygon" | "mask" | "lane" | "keypoints" | "image_3d" | "scan" | "text" | "panoptic";
  ModelCapability: "point_suggest" | "text_detect" | "class_list" | "unprompted" | "box_suggest" | "text_recognize" | "visual_prompt";
  PreLabelExclusionReason: "no_producible_geometry" | "required_attribute" | "name_collision" | "incompatible_skeleton" | "not_a_text_class";
  ReasonCode: "modality_unsupported" | "geometry_unsupported" | "task_unsupported" | "semantics_unrepresentable" | "driver_unavailable" | "loss_requires_consent" | "requires_split" | "unknown_combination" | "format_unsupported";
  SuggestParameter: "tolerance";
  Task: "detect" | "segment" | "classify" | "pose" | "obb" | "semantic" | "depth" | "text_recognize";
}
