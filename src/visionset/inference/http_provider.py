# usage: from visionset.inference import HTTP_PROVIDER_ID, HttpProvider, ask_endpoint
"""The driver for a connection whose model answers behind an HTTP endpoint.

**One URL, two verbs.** ``GET endpoint_url`` describes the endpoint —
``{"model_ref": …, "capability": …}`` — and ``POST endpoint_url`` predicts,
taking the domain's own ``PredictionRequest`` as JSON (image bytes base64) and
answering ``{"answers": [...]}`` with one answer per target, matched by
``asset_id``: an ``AssetPrediction`` for words, and for points the same shape
with ``segments`` of ``{"score", "mask"}`` where the mask is a base64 PNG at the
asset's size and any non-zero pixel is inside. No paths are joined and no
trailing slash matters, which is the whole reason it is one URL. Both carry
``Authorization: Bearer <value>`` when the connection names a
``credential_env`` — the value is read from this process's environment at call
time and is never stored.

**The family an http connection records is what the endpoint declared.** A
local connection's family is the ``model_type`` its config declares, read
literally; this is the same rule against a different declaration. An endpoint
declaring one ``capability`` records that name, and :data:`HTTP_FAMILIES` adapts
it to offers exactly as every single-prompt declaration is adapted. An endpoint
declaring ``offers`` — ``[{"task", "prompt", "produces"}, ...]`` — records them in
the canonical spelling :func:`offers_family` writes, which the same mapping reads
back. Until clients read offers, those offers share one prompt. Anything this
build does not know — a task, a prompt, a shape, a pairing
outside the task table — is refused when it is asked rather than recorded and
then refused on every request.

**The wrong prompt kind is refused here, before any request is made** (on the
first iteration, as the local adapters do — ``predict`` and ``segment`` are
generators, so nothing runs until the caller advances one). The family tells
the runner what the endpoint takes, so a detector handed points refuses in
the port's own vocabulary exactly as the local adapters do — a round trip to
be told the same thing would be a sentence about the network wrapped around a
sentence about the prompt.

**Every failure is one class**, :class:`InferenceEndpointUnavailable`, because
every reading — unreachable, a status, a body outside the contract — has the
same remedy: look at the endpoint. The message names it and what happened.

Transport is the standard library: a JSON request and a JSON answer need no
client library, and a dependency this package does not otherwise carry would
be a second thing to break for one ``POST``.
"""

from __future__ import annotations

import base64
import http.client
import json
import os
import socket
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import IO, Any, Final, TypeVar
from urllib import error
from urllib import request as urllib_request
from urllib.parse import urlsplit
from uuid import UUID

from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from visionset.kernel.domain import (
    ALLOWED_HOSTS_ENV_VAR,
    CREDENTIAL_ENVS_ENV_VAR,
    AssetPrediction,
    AssetSegmentation,
    CompatibilityQuestion,
    CuratedModel,
    Geometry,
    GeometryType,
    InferenceConnection,
    ModelCapability,
    PointPrompt,
    PredictedRegion,
    PredictionRequest,
    PredictionTarget,
    SegmentedMask,
    ServedCapability,
    ServedFamily,
    Task,
    TextPrompt,
    address_problem,
    compatible_offers,
    credential_env_problem,
    endpoint_host_allowed,
    endpoint_host_problem,
    endpoint_url_problem,
    parse_allowed_hosts,
    parse_credential_envs,
    shapes_of,
)
from visionset.kernel.domain.offers import canonical_offers
from visionset.kernel.errors import (
    InferenceConnectionNotRunnable,
    InferenceEndpointUnavailable,
    UnsupportedPrompt,
)
from visionset.kernel.services import InferenceConnectionService, WorkspaceService

HTTP_PROVIDER_ID: Final = "http"

DESCRIBE_TIMEOUT: Final = 10.0
PREDICT_TIMEOUT: Final = 120.0
# ponytail: one timeout for every endpoint; a per-connection timeout when
# somebody's model needs longer than two minutes for one batch.

MAX_RESPONSE_BYTES: Final = 64 * 1024 * 1024
# a 4K mask PNG is well under a megabyte, so this bounds a misbehaving
# endpoint, not a real answer.

# A box and an outline are what the endpoint contract documents a single-capability
# answer arriving as.
_SINGLE_CAPABILITY: Final[Mapping[str, ServedFamily]] = {
    ModelCapability.POINT_SUGGEST.value: ServedFamily(
        capability=ModelCapability.POINT_SUGGEST,
        produces=frozenset({GeometryType.POLYGON, GeometryType.BBOX}),
    ),
    ModelCapability.TEXT_DETECT.value: ServedFamily(
        capability=ModelCapability.TEXT_DETECT,
        produces=frozenset({GeometryType.BBOX, GeometryType.POLYGON}),
    ),
}

DELIVERABLE: Final[Mapping[ModelCapability, Mapping[Task, frozenset[GeometryType]]]] = {
    ModelCapability.POINT_SUGGEST: {
        Task.DETECT: frozenset({GeometryType.BBOX}),
        Task.SEGMENT: frozenset({GeometryType.POLYGON}),
    },
    ModelCapability.TEXT_DETECT: {
        Task.DETECT: frozenset({GeometryType.BBOX}),
        Task.SEGMENT: frozenset({GeometryType.POLYGON, GeometryType.MASK}),
        Task.OBB: frozenset({GeometryType.OBB}),
    },
}
"""What an endpoint's answer can actually become here, per prompt and task.

A point is answered with a mask that ``masks.py`` turns into an outline or its
box, and nothing else. Words are answered with regions in the domain's own
geometry JSON, written after a frame check that knows boxes, outlines, masks and
oriented boxes; keypoints and tags need schema structure an endpoint cannot see.
An offer outside this is refused at negotiation, and a prompt kind the kernel
gains is refused until a runner answers it.
"""


def _undeliverable(declared: ServedFamily) -> list[str]:
    return [
        f"{offer.task.value}/{offer.prompt.value}:{_listed(offer.produces)}"
        for offer in declared.offers
        if offer.task not in (deliverable := DELIVERABLE.get(offer.prompt, {}))
        or not offer.produces <= deliverable[offer.task]
    ]


def offers_family(offers: tuple[ServedCapability, ...]) -> str:
    """The family an endpoint declaring these offers records: one canonical spelling.

    ``detect/text_detect:bbox;segment/text_detect:mask`` — every offer, in the
    kernel's order, so one declaration always records one string.
    """
    return ";".join(
        f"{offer.task.value}/{offer.prompt.value}:"
        + ",".join(sorted(shape.value for shape in offer.produces))
        for offer in canonical_offers(offers)
    )


def _read_offers_family(family: str) -> ServedFamily | None:
    try:
        offers = []
        for spelled in family.split(";"):
            key, _, shapes = spelled.partition(":")
            task, _, prompt = key.partition("/")
            offers.append(
                ServedCapability.model_validate(
                    {"task": task, "prompt": prompt, "produces": shapes.split(",")}
                )
            )
        declared = ServedFamily(offers=tuple(offers))
    except ValueError:
        return None
    if (
        offers_family(declared.offers) != family
        or len(declared.prompts) != 1
        or _undeliverable(declared)
    ):
        return None
    return declared


class _HttpFamilies(Mapping[str, ServedFamily]):
    """The single-capability families by name, and any offer set by its canonical spelling.

    Iterates only the former: an offer set is served when an endpoint declares it,
    and a listing has no endpoint to ask.
    """

    def __getitem__(self, family: str) -> ServedFamily:
        declared = _SINGLE_CAPABILITY.get(family) or _read_offers_family(family)
        if declared is None:
            raise KeyError(family)
        return declared

    def __iter__(self) -> Iterator[str]:
        return iter(_SINGLE_CAPABILITY)

    def __len__(self) -> int:
        return len(_SINGLE_CAPABILITY)


HTTP_FAMILIES: Final[Mapping[str, ServedFamily]] = _HttpFamilies()


@dataclass(frozen=True, slots=True)
class EndpointAnswer:
    """What an endpoint said about itself, as it said it."""

    model_ref: str
    capability: str | None
    offers: tuple[object, ...] | None = None


class _Description(BaseModel):
    model_config = ConfigDict(extra="ignore")
    model_ref: str = Field(min_length=1)
    capability: str | None = Field(default=None, min_length=1)
    offers: tuple[object, ...] | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def _declares_something(self) -> _Description:
        if self.capability is None and self.offers is None:
            raise ValueError("capability or offers: the endpoint must say what it answers")
        return self


class _RemoteRegion(BaseModel):
    model_config = ConfigDict(extra="ignore")
    label: str
    confidence: float = Field(ge=0.0, le=1.0)
    geometry: Geometry


class _RemotePrediction(BaseModel):
    model_config = ConfigDict(extra="ignore")
    asset_id: UUID
    model_ref: str = Field(min_length=1)
    regions: tuple[_RemoteRegion, ...] = ()


class _RemoteSegment(BaseModel):
    model_config = ConfigDict(extra="ignore")
    score: float = Field(ge=0.0, le=1.0)
    mask: str


class _RemoteSegmentation(BaseModel):
    model_config = ConfigDict(extra="ignore")
    asset_id: UUID
    model_ref: str = Field(min_length=1)
    segments: tuple[_RemoteSegment, ...] = ()


def _allowed_hosts() -> frozenset[str]:
    try:
        return parse_allowed_hosts(os.environ.get(ALLOWED_HOSTS_ENV_VAR))
    except ValueError as exc:
        raise InferenceEndpointUnavailable(str(exc)) from exc


def _resolved_problem(url: str) -> str | None:
    """Why the addresses ``url``'s host resolves to may not be contacted.

    Covers a DNS name pointing at a metadata service. Only a plain host gets
    here (:func:`endpoint_url_problem` refuses the rest), so a name that does
    not resolve is not refused: the connect that follows fails on its own and
    says so. The resolver can answer differently a moment later, so this
    narrows rebinding rather than closing it.
    """
    parts = urlsplit(url)
    try:
        answers = socket.getaddrinfo(parts.hostname or "", parts.port, type=socket.SOCK_STREAM)
    except (OSError, UnicodeError, ValueError):
        return None
    for *_, address in answers:
        problem = address_problem(str(address[0]))
        if problem is not None:
            return f"its host resolves to an address it may not reach: {problem}"
    return None


def _host_problem(url: str, *, carries_credential: bool) -> str | None:
    allowed = _allowed_hosts()
    problem = endpoint_url_problem(url) or endpoint_host_problem(
        url, carries_credential=carries_credential, allowed_hosts=allowed
    )
    if problem is not None or endpoint_host_allowed(url, allowed):
        return problem
    return _resolved_problem(url)


def _url_of(connection: InferenceConnection) -> str:
    url = connection.endpoint_url or ""
    # A row stored before the write-time rules can still hold such a URL; the
    # refusal names the connection and never the URL, which may carry a credential.
    problem = _host_problem(url, carries_credential=connection.credential_env is not None)
    if problem is not None:
        raise InferenceEndpointUnavailable(f"connection {connection.name!r}: {problem}")
    return url


def _shown(url: str) -> str:
    """The endpoint's host and port, the only part of its URL a message prints.

    A query string can carry a key that never belonged in the URL, and a
    refusal is printed, logged and returned on the wire.
    """
    try:
        return urlsplit(url).netloc.rpartition("@")[2] or "(unparseable URL)"
    except ValueError:
        return "(unparseable URL)"


def _origin(url: str) -> tuple[str, str, int | None]:
    parts = urlsplit(url)
    default = {"http": 80, "https": 443}.get(parts.scheme)
    return parts.scheme, (parts.hostname or "").lower(), parts.port or default


class _NoForeignRedirects(urllib_request.HTTPRedirectHandler):
    """Refuses a redirect that leaves http(s), or that would carry a credential
    to another origin.

    The default handler follows one anywhere, including ``ftp://``, which is
    not a scheme this driver ever promised to open, and it copies the
    ``Authorization`` header to wherever it lands. A refused redirect
    surfaces as the 3xx status, through the ``HTTPError`` arm below.
    """

    def redirect_request(
        self,
        req: urllib_request.Request,
        fp: IO[bytes],
        code: int,
        msg: str,
        headers: http.client.HTTPMessage,
        newurl: str,
    ) -> urllib_request.Request | None:
        if not newurl.startswith(("http://", "https://")):
            return None
        if req.has_header("Authorization") and _origin(req.full_url) != _origin(newurl):
            return None
        if _host_problem(newurl, carries_credential=req.has_header("Authorization")) is not None:
            return None
        return super().redirect_request(req, fp, code, msg, headers, newurl)


# No proxy from the environment: the host policy judges the host the request is
# actually sent to, and a proxy would be a different one.
_OPENER: Final = urllib_request.build_opener(urllib_request.ProxyHandler({}), _NoForeignRedirects)


def _authorization_of(connection: InferenceConnection) -> str | None:
    """The ``Authorization`` value, read from this process's environment now.

    Read at call time rather than once, because the variable is the operator's
    to rotate. A variable the row names and the process lacks is refused
    **before** anything is sent: the endpoint would refuse the bare request with
    a status that names nothing, and the remedy is here, not there.
    """
    name = connection.credential_env
    if name is None:
        return None
    try:
        allowed = parse_credential_envs(os.environ.get(CREDENTIAL_ENVS_ENV_VAR))
    except ValueError as exc:
        raise InferenceEndpointUnavailable(str(exc)) from exc
    problem = credential_env_problem(name, allowed=allowed)
    if problem is not None:
        raise InferenceEndpointUnavailable(f"connection {connection.name!r}: {problem}")
    value = os.environ.get(name)
    if not value:
        raise InferenceEndpointUnavailable(
            f"connection {connection.name!r} reads its credential from the environment variable "
            f"{name}, which is not set where VisionSet is running; set it there and ask again"
        )
    if value != value.strip() or any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise InferenceEndpointUnavailable(
            f"connection {connection.name!r}: the environment variable {name} holds whitespace "
            "or a control character at its edges or inside it, which cannot go in a header; "
            "set it to the bare token and ask again"
        )
    return f"Bearer {value}"


def _scrubbed(text: str, authorization: str | None) -> str:
    if authorization is None:
        return text
    return text.replace(authorization.removeprefix("Bearer "), "[redacted]")


def _exchange(
    url: str, *, payload: dict[str, Any] | None, timeout: float, authorization: str | None
) -> Any:
    """One round trip, as parsed JSON, or the sentence for why not."""
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    if authorization is not None:
        headers["Authorization"] = authorization
    try:
        asked = urllib_request.Request(
            url, data=data, headers=headers, method="GET" if data is None else "POST"
        )
        with _OPENER.open(asked, timeout=timeout) as response:
            raw = response.read(MAX_RESPONSE_BYTES + 1)
    except error.HTTPError as exc:
        try:
            detail = exc.read().decode("utf-8", "replace").strip()
        except (http.client.HTTPException, OSError):
            detail = ""
        # An endpoint may echo the token it refused; the sentence is stored and shown.
        detail = _scrubbed(detail, authorization)[:200]
        raise InferenceEndpointUnavailable(
            f"endpoint {_shown(url)} answered {exc.code}" + (f": {detail}" if detail else "")
        ) from exc
    except (error.URLError, TimeoutError, OSError, http.client.HTTPException, ValueError) as exc:
        reason = exc.reason if isinstance(exc, error.URLError) else exc
        raise InferenceEndpointUnavailable(
            f"endpoint {_shown(url)} could not be reached: {_scrubbed(str(reason), authorization)}"
        ) from exc
    if len(raw) > MAX_RESPONSE_BYTES:
        raise InferenceEndpointUnavailable(
            f"endpoint {_shown(url)} answered more than {MAX_RESPONSE_BYTES} bytes; "
            "an answer is never "
            "that large"
        )
    try:
        return json.loads(raw)
    except ValueError as exc:
        raise InferenceEndpointUnavailable(
            f"endpoint {_shown(url)} answered something that is not JSON"
        ) from exc


def _first_reason(exc: ValidationError) -> str:
    first = exc.errors()[0]
    where = ".".join(str(part) for part in first["loc"])
    return f"{where}: {first['msg']}" if where else str(first["msg"])


def describe(connection: InferenceConnection) -> EndpointAnswer:
    """Ask the endpoint what it is and what it answers. Records nothing.

    Raises:
        InferenceEndpointUnavailable: it could not be reached, or it described
            itself outside the contract.
    """
    url = _url_of(connection)
    body = _exchange(
        url, payload=None, timeout=DESCRIBE_TIMEOUT, authorization=_authorization_of(connection)
    )
    try:
        described = _Description.model_validate(body)
    except ValidationError as exc:
        raise InferenceEndpointUnavailable(
            f"endpoint {_shown(url)} described itself in a shape this build cannot read — "
            "it must answer "
            f'{{"model_ref": …, "capability": …}} or {{"model_ref": …, "offers": […]}} '
            f"({_first_reason(exc)})"
        ) from exc
    return EndpointAnswer(
        model_ref=described.model_ref, capability=described.capability, offers=described.offers
    )


def negotiated_family(answer: EndpointAnswer, *, url: str) -> str:
    """The family a connection records for what its endpoint declared, or why none.

    A single ``capability`` is recorded by name. ``offers`` are validated whole
    against the kernel's vocabulary and task table and recorded canonically; a
    ``capability`` sent beside them, for older builds, must be one of their prompts.

    Offers are declared under **one prompt**: the published ``capabilities`` and
    ``produces`` lists are unions, which for one prompt mean exactly what they
    always meant and across two would read as pairs nobody declared. The rule lifts
    when clients read ``offers``. Each offer must also be in :data:`DELIVERABLE`.

    Raises:
        InferenceEndpointUnavailable: the declaration names a task, prompt, shape
            or pairing this build does not serve, spans several prompts, or
            contradicts itself.
    """
    shown = _shown(url)
    if answer.offers is None:
        assert answer.capability is not None
        if answer.capability not in _SINGLE_CAPABILITY:
            raise InferenceEndpointUnavailable(
                f"endpoint {shown} declares it answers {answer.capability!r}, which this build "
                f"does not know; it knows {', '.join(sorted(_SINGLE_CAPABILITY))}"
            )
        return answer.capability
    try:
        declared = ServedFamily(
            offers=tuple(ServedCapability.model_validate(raw) for raw in answer.offers)
        )
    except ValidationError as exc:
        raise InferenceEndpointUnavailable(
            f"endpoint {shown} declares an offer this build cannot serve "
            f"({_first_reason(exc)}); nothing was recorded"
        ) from exc
    if len(declared.prompts) > 1:
        raise InferenceEndpointUnavailable(
            f"endpoint {shown} declares offers under several prompts "
            f"({', '.join(prompt.value for prompt in declared.prompts)}); until clients read "
            "offers, an endpoint declares offers under one prompt only — serve each prompt "
            "from its own endpoint. Nothing was recorded"
        )
    undeliverable = _undeliverable(declared)
    if undeliverable:
        raise InferenceEndpointUnavailable(
            f"endpoint {shown} declares {', '.join(undeliverable)}, which an endpoint's answer "
            "cannot be turned into here; nothing was recorded"
        )
    if answer.capability is not None and answer.capability not in declared.prompts:
        raise InferenceEndpointUnavailable(
            f"endpoint {shown} declares capability {answer.capability!r} and offers prompted "
            f"only with {', '.join(prompt.value for prompt in declared.prompts)}; an endpoint "
            "declaring both must agree with itself"
        )
    for legacy, family in _SINGLE_CAPABILITY.items():
        if family == declared:
            return legacy
    return offers_family(declared.offers)


def _payload(request: PredictionRequest) -> dict[str, Any]:
    return {
        "prompt": request.prompt.model_dump(mode="json"),
        "minimum_confidence": request.minimum_confidence,
        "targets": [
            {
                "asset_id": str(target.asset_id),
                "media_type": target.media_type,
                "content": base64.b64encode(target.content).decode("ascii"),
            }
            for target in request.targets
        ],
    }


class _Remote:
    """What both runners share: the row, the reference, the round trip."""

    def __init__(self, connection: InferenceConnection) -> None:
        self._connection = connection

    @property
    def model_ref(self) -> str:
        """What is configured. Every answer carries what actually ran."""
        return f"{self._connection.model_id}@{self._connection.model_revision}"

    def _answers(self, request: PredictionRequest) -> tuple[str, list[Any]]:
        url = _url_of(self._connection)
        body = _exchange(
            url,
            payload=_payload(request),
            timeout=PREDICT_TIMEOUT,
            authorization=_authorization_of(self._connection),
        )
        answers = body.get("answers") if isinstance(body, dict) else None
        if not isinstance(answers, list):
            raise InferenceEndpointUnavailable(
                f'endpoint {_shown(url)} answered without an "answers" list'
            )
        return url, answers


def _require_one_per_target(
    url: str, parsed: Sequence[object], targets: Sequence[PredictionTarget]
) -> None:
    """One parsed answer per target — checked after parsing, so a body that
    cannot be read raises the read failure rather than a count that is merely
    its symptom."""
    if len(parsed) != len(targets):
        raise InferenceEndpointUnavailable(
            f"endpoint {_shown(url)} answered for {len(parsed)} of {len(targets)} targets"
        )


def _not_the_targets_asked(url: str) -> InferenceEndpointUnavailable:
    """The one sentence for an answer whose ids do not match what was asked —
    raised from both the segmenter's per-item check and the shared reordering,
    so there is one wording rather than two that could drift apart."""
    return InferenceEndpointUnavailable(
        f"endpoint {_shown(url)} answered for targets it was not asked about, or missed some it was"
    )


A = TypeVar("A")


def _in_target_order(
    url: str,
    targets: Sequence[PredictionTarget],
    parsed: Sequence[A],
    asset_id_of: Callable[[A], UUID],
) -> Iterator[A]:
    """Exactly one answer per target, in the order asked, whatever order they came."""
    expected = [target.asset_id for target in targets]
    if len(set(expected)) != len(expected):
        yield from parsed
        return
    by_id = {asset_id_of(one): one for one in parsed}
    if set(by_id) != set(expected):
        raise _not_the_targets_asked(url)
    for asset_id in expected:
        yield by_id[asset_id]


class RemoteDetector(_Remote):
    """``ModelProvider`` over an endpoint that answers words with regions."""

    def __init__(
        self,
        connection: InferenceConnection,
        *,
        answers_in: frozenset[GeometryType] | None = None,
    ) -> None:
        """``answers_in`` is what an endpoint that declared offers named for words;
        a region in any other shape refuses the answer. ``None`` is a single
        ``capability`` endpoint, whose regions pass through as they always did and
        are judged per region by whoever writes them."""
        super().__init__(connection)
        self._answers_in = answers_in

    def predict(self, request: PredictionRequest) -> Iterator[AssetPrediction]:
        if not isinstance(request.prompt, TextPrompt):
            raise UnsupportedPrompt(
                f"{self.model_ref} answers text prompts; it was asked with "
                f"{request.prompt.kind!r}, which it has no way to interpret"
            )
        url, answers = self._answers(request)
        parsed: list[AssetPrediction] = []
        for raw in answers:
            try:
                remote = _RemotePrediction.model_validate(raw)
            except ValidationError as exc:
                raise InferenceEndpointUnavailable(
                    f"endpoint {_shown(url)} answered a prediction this build cannot read "
                    f"({_first_reason(exc)})"
                ) from exc
            stray = (
                []
                if self._answers_in is None
                else sorted({r.geometry.type.value for r in remote.regions} - self._answers_in)
            )
            if stray:
                assert self._answers_in is not None
                raise InferenceEndpointUnavailable(
                    f"endpoint {_shown(url)} answered words with {', '.join(stray)}, which it "
                    f"did not declare; it declared {_listed(self._answers_in)}"
                )
            parsed.append(
                AssetPrediction(
                    asset_id=remote.asset_id,
                    model_ref=remote.model_ref,
                    regions=tuple(
                        PredictedRegion(label=r.label, confidence=r.confidence, geometry=r.geometry)
                        for r in remote.regions
                        if r.confidence >= request.minimum_confidence
                    ),
                )
            )
        _require_one_per_target(url, parsed, request.targets)
        yield from _in_target_order(url, request.targets, parsed, lambda one: one.asset_id)


class RemoteSegmenter(_Remote):
    """``PointSegmenter`` over an endpoint that answers points with masks."""

    def segment(self, request: PredictionRequest) -> Iterator[AssetSegmentation]:
        if not isinstance(request.prompt, PointPrompt):
            raise UnsupportedPrompt(
                f"{self.model_ref} answers point prompts; it was asked with "
                f"{request.prompt.kind!r}, which it has no way to interpret"
            )
        url, answers = self._answers(request)
        sizes = {target.asset_id: _size_of(target) for target in request.targets}
        parsed: list[AssetSegmentation] = []
        for raw in answers:
            try:
                remote = _RemoteSegmentation.model_validate(raw)
            except ValidationError as exc:
                raise InferenceEndpointUnavailable(
                    f"endpoint {_shown(url)} answered a segmentation this build cannot read "
                    f"({_first_reason(exc)})"
                ) from exc
            size = sizes.get(remote.asset_id)
            if size is None:
                raise _not_the_targets_asked(url)
            parsed.append(
                AssetSegmentation(
                    asset_id=remote.asset_id,
                    model_ref=remote.model_ref,
                    segments=tuple(
                        SegmentedMask(mask=_rows_of(s.mask, url=url, size=size), score=s.score)
                        for s in remote.segments
                        if s.score >= request.minimum_confidence
                    ),
                )
            )
        _require_one_per_target(url, parsed, request.targets)
        yield from _in_target_order(url, request.targets, parsed, lambda one: one.asset_id)


def _listed(shapes: frozenset[GeometryType]) -> str:
    return ", ".join(sorted(shape.value for shape in shapes))


def _size_of(target: PredictionTarget) -> tuple[int, int]:
    with Image.open(BytesIO(target.content)) as image:
        return image.size


def _rows_of(encoded: str, *, url: str, size: tuple[int, int]) -> list[bytes]:
    """A base64 PNG as rows of ``0``/``1`` bytes at exactly the asset's size.

    ``1`` and not ``255``: the pipeline scans a row with ``index(True)``, and
    any other truthy byte would be missed silently.
    """
    try:
        with Image.open(BytesIO(base64.b64decode(encoded, validate=True))) as image:
            width, height = image.size
            if (width, height) != size:
                raise InferenceEndpointUnavailable(
                    f"endpoint {_shown(url)} answered a {width} by {height} mask "
                    f"for a {size[0]} by "
                    f"{size[1]} asset; a mask is the asset's own size"
                )
            lit = image.convert("L").point(lambda value: 1 if value else 0)
            flat = lit.tobytes()
    except InferenceEndpointUnavailable:
        raise
    except Exception as exc:  # anything Pillow or base64 raises is one answer
        raise InferenceEndpointUnavailable(
            f"endpoint {_shown(url)} answered a mask this build cannot decode; a mask is a base64 "
            f"PNG ({exc})"
        ) from exc
    return [flat[row * width : (row + 1) * width] for row in range(height)]


class HttpProvider:
    """The driver for this project's endpoint contract. Nothing to fetch."""

    provider_id: Final = HTTP_PROVIDER_ID
    families: Final = HTTP_FAMILIES
    curated: Final[tuple[CuratedModel, ...]] = ()

    def build(
        self, connection: InferenceConnection, *, family: str, workspace_root: Path
    ) -> RemoteSegmenter | RemoteDetector:
        declared = HTTP_FAMILIES.get(family)
        if declared is not None:
            prompts = set(declared.prompts)
            if prompts == {ModelCapability.POINT_SUGGEST}:
                return RemoteSegmenter(connection)
            if prompts == {ModelCapability.TEXT_DETECT}:
                words = shapes_of(
                    compatible_offers(
                        declared, CompatibilityQuestion(prompt=ModelCapability.TEXT_DETECT)
                    )
                )
                negotiated = family not in _SINGLE_CAPABILITY
                return RemoteDetector(connection, answers_in=words if negotiated else None)
        raise InferenceConnectionNotRunnable(
            f"provider {HTTP_PROVIDER_ID!r} was asked to build for {family!r}, which it does not "
            f"serve; it serves {', '.join(sorted(HTTP_FAMILIES))}"
        )


def ask_endpoint(workspace: WorkspaceService, connection_id: UUID) -> InferenceConnection:
    """Ask a connection's endpoint what it answers, and record the answer.

    The body the route, the CLI and the MCP tool share, on ``fetch_weights``'s
    reasoning: two implementations of "what testing means" is how surfaces come
    to disagree. The gate runs first, then the question, then the record — so a
    refusal or an unreachable endpoint leaves the row exactly as it was.

    Raises:
        InferenceConnectionNotFound: no such connection.
        InferenceConnectionNotTestable: it has no endpoint to ask.
        InferenceEndpointUnavailable: the endpoint did not answer the contract,
            or declared a capability or offer this build does not serve.
    """
    connections = InferenceConnectionService(workspace)
    connection = connections.require_endpoint_testable(connection_id)
    answer = describe(connection)
    family = negotiated_family(answer, url=connection.endpoint_url or "")
    return connections.record_endpoint_answer(
        connection.id,
        model_family=family,
        provider_id=connection.provider_id or HTTP_PROVIDER_ID,
    )
