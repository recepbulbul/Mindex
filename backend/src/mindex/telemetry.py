"""Tracing of LLM calls (NF4): OpenTelemetry spans, exported to a self-hosted Langfuse.

Every decision, post-mortem and embedding call runs inside `span(...)`. Without
`configure_tracing` (tests, CI, a machine without Langfuse keys) the provider is
OpenTelemetry's no-op one: spans are not recorded, have no trace id and nothing touches the
network, so a run behaves exactly as it did before tracing existed. With the three
`MINDEX_LANGFUSE_*` settings the spans go to Langfuse's OTLP endpoint in a background batch;
an unreachable Langfuse loses traces, never a run.

Spans carry `mindex.*` attributes (experiment, agent, day number, prompt version, attempt,
outcome) and the prompt and raw answer as the model saw them: asset codes and day numbers,
never real symbols or calendar dates (look-ahead protocol).

The module keeps its own provider instead of OpenTelemetry's global one, so "no keys" means
no-op whatever another library registers.
"""

import base64
import json
from collections.abc import Generator, Mapping, Sequence
from contextlib import contextmanager
from contextvars import ContextVar

import structlog
from opentelemetry import trace
from opentelemetry.trace import Span, TracerProvider
from opentelemetry.util.types import AttributeValue

from mindex.config import Settings

OUTCOME = "mindex.outcome"  # "ok", a failure kind, or the exception's class name
OK = "ok"
MODEL = "gen_ai.request.model"
INPUT_TOKENS = "gen_ai.usage.input_tokens"
OUTPUT_TOKENS = "gen_ai.usage.output_tokens"
# On `llm.call` spans of a cached client: True when the answer came from `llm_responses` (the
# span's duration is then a lookup, not a model latency), False when the server was asked.
CACHE_HIT = "mindex.cache_hit"
# Langfuse's names for what it shows on an observation (the rest lands in its metadata).
SESSION = "langfuse.session.id"  # groups an experiment's traces
OBSERVATION_TYPE = "langfuse.observation.type"
OBSERVATION_INPUT = "langfuse.observation.input"
OBSERVATION_OUTPUT = "langfuse.observation.output"
OTLP_PATH = "/api/public/otel/v1/traces"

log = structlog.get_logger(__name__)

_NOOP: TracerProvider = trace.NoOpTracerProvider()
_provider: TracerProvider = _NOOP
_scope: ContextVar[Mapping[str, AttributeValue]] = ContextVar("mindex_trace_scope")


def set_provider(provider: TracerProvider | None) -> None:
    """Where spans go from now on; None switches tracing off (tests)."""
    global _provider
    _provider = _NOOP if provider is None else provider


def configure_tracing(settings: Settings) -> bool:
    """Export spans to Langfuse if its host and both keys are set; otherwise stay a no-op.
    Safe to call more than once (CLI and API start-up)."""
    host, public = settings.langfuse_host, settings.langfuse_public_key
    secret = settings.langfuse_secret_key.get_secret_value()
    if not (host and public and secret):
        return False
    if _provider is not _NOOP:
        return True
    # Imported here: a run without Langfuse never loads the SDK or the exporter.
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider as SdkTracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    token = base64.b64encode(f"{public}:{secret}".encode()).decode()
    exporter = OTLPSpanExporter(
        endpoint=host.rstrip("/") + OTLP_PATH, headers={"Authorization": f"Basic {token}"}
    )
    provider = SdkTracerProvider(resource=Resource.create({"service.name": "mindex"}))
    provider.add_span_processor(BatchSpanProcessor(exporter))  # flushed at interpreter exit
    set_provider(provider)
    log.info("tracing_enabled", langfuse_host=host)
    return True


@contextmanager
def scope(**attributes: AttributeValue | None) -> Generator[None]:
    """`mindex.<name>` attributes for every span started inside (e.g. the experiment id)."""
    merged = {**_scope.get({}), **{k: v for k, v in attributes.items() if v is not None}}
    token = _scope.set(merged)
    try:
        yield
    finally:
        _scope.reset(token)


@contextmanager
def span(name: str, **attributes: AttributeValue | None) -> Generator[Span]:
    """A span with the enclosing scopes' and spans' attributes plus its own; its duration is
    the latency. An exception passing through sets the outcome to its class name."""
    with scope(**attributes):
        merged = _scope.get()
        tags: dict[str, AttributeValue] = {f"mindex.{k}": v for k, v in merged.items()}
        if "experiment" in merged:
            tags[SESSION] = merged["experiment"]
        tracer = _provider.get_tracer("mindex")
        with tracer.start_as_current_span(name, attributes=tags) as current:
            try:
                yield current
            except BaseException as exc:
                current.set_attribute(OUTCOME, type(exc).__name__)
                raise


def trace_id(current: Span) -> str | None:
    """The span's trace id as Langfuse shows it (32 hex digits); None when tracing is off."""
    context = current.get_span_context()
    return format(context.trace_id, "032x") if context.is_valid else None


def annotate(attributes: Mapping[str, AttributeValue]) -> None:
    """Add attributes to the span that is current, if any (the HTTP clients report the model
    and token counts this way, without knowing who started the span)."""
    trace.get_current_span().set_attributes(attributes)


def record_prompt(current: Span, messages: Sequence[Mapping[str, str]]) -> None:
    """Mark the span as an LLM generation and attach its (already anonymised) prompt."""
    if current.is_recording():
        current.set_attribute(OBSERVATION_TYPE, "generation")
        current.set_attribute(OBSERVATION_INPUT, json.dumps(messages, ensure_ascii=False))


def token_usage(usage: object) -> dict[str, AttributeValue]:
    """Token counts of an OpenAI-style `usage` object; empty if the server sent none."""
    if not isinstance(usage, dict):
        return {}
    names = {"prompt_tokens": INPUT_TOKENS, "completion_tokens": OUTPUT_TOKENS}
    return {
        attr: value
        for key, attr in names.items()
        if isinstance(value := usage.get(key), int)  # pyright: ignore[reportUnknownMemberType, reportUnknownVariableType]
    }
