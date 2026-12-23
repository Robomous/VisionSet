# The sequence memory stays in the worker

Status: **accepted** ([#1744](https://github.com/Robomous/VisionSet/issues/1744)). Implemented in
`@visionset/browser-inference`; no VisionSet surface offers it yet.

A SAM 2.1 sequence session builds up a memory of each object it follows: a feature map (1 MiB) and a
pointer (1 KiB) for each frame it may still look back at. That state lives in the inference worker, is
never sent to the page or accepted from it, and belongs to the one session that is open.

## Why it stays

It is the reasoning of [the image embedding](the-image-embedding-stays-in-the-worker.md), with more to
lose. Up to seven feature maps per object feed every step, and the page can do nothing with them.
What the page needs is a mask, so a mask is all that crosses.

ONNX Runtime hands these tensors back to the worker as ordinary arrays, so today the state is in the
worker's own heap even when the graphs run on WebGPU. Keeping it on the device would be a change
inside the worker and not to this decision.

## One session, not a table of them

Opening a session releases the previous one, as preparing an image does without an embedding budget.
Several sessions would each hold their own memory, for a workflow nothing here has, and would share
one serial queue anyway. A host that truly needs two can start two runtimes.

What a session holds is bounded whatever the clip's length: anything no remaining step can select is
released as soon as that is known. The backward pass attends to frames the forward pass tracked, so
those next to the seeded frame are kept until the object has turned round.

## The page drives one step at a time

Each frame is one operation with one reply. The rule that
[a reply whose id is not pending is dropped](the-inference-worker-is-persistent.md) then covers a
sequence without a new kind of message, progress is the replies themselves, and a cancellation never
waits for a whole clip.

That rule protects routing only. An answer can be delivered correctly to a run that was replaced a
moment earlier, so each run is also ended explicitly, and checks that before it hands anything on.

## What this forbids

- returning a session's memory to the page, or accepting one from it;
- continuing a session after a step that failed or was cancelled partway, instead of starting over;
- answering for new seeds with memory the old ones produced;
- yielding a result from a run that has been superseded, closed or cancelled;
- keeping memory that no remaining step can use.

## What would have to change to revisit it

A measured workflow that switches between open sequences often enough for starting over to matter, with
a budget for what each one retains.
