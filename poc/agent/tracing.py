"""OpenTelemetry tracing for the agent, in the OpenInference conventions that Arize Phoenix displays.

Every agent run is one trace: a root span (kind AGENT) with a child span per model call (LLM), per tool
call (TOOL) and per guardrail decision (GUARDRAIL). Spans go to Phoenix over OTLP/HTTP; the address is
PHOENIX_TRACES_URL (default http://127.0.0.1:6006/v1/traces). TRACING=off switches export off.
Tests pass their own in-memory exporter instead.
J2EE comparison (conceptual): a request-scoped audit interceptor that records every remote call with its
timing, but in an open format any viewer can read.
"""
import json
import os

from openinference.semconv.resource import ResourceAttributes
from openinference.semconv.trace import OpenInferenceSpanKindValues as Kind
from openinference.semconv.trace import SpanAttributes as A
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor, SimpleSpanProcessor

PROJECT = "poc7-agent"   # the project name Phoenix files the traces under
KIND = A.OPENINFERENCE_SPAN_KIND
AGENT, LLM, TOOL, GUARDRAIL = Kind.AGENT.value, Kind.LLM.value, Kind.TOOL.value, Kind.GUARDRAIL.value


def make_tracer_provider(exporter=None) -> TracerProvider:
    """A provider that exports to Phoenix, or to `exporter` (tests), or nowhere (TRACING=off)."""
    provider = TracerProvider(resource=Resource.create({"service.name": "poc7-agent",
                                                         ResourceAttributes.PROJECT_NAME: PROJECT}))
    if exporter is not None:
        provider.add_span_processor(SimpleSpanProcessor(exporter))
    elif os.environ.get("TRACING", "on").lower() != "off":
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
        url = os.environ.get("PHOENIX_TRACES_URL", "http://127.0.0.1:6006/v1/traces")
        provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=url)))
    return provider


def as_text(value, limit: int = 4000) -> str:
    """Span attributes must be strings or numbers; long values are cut so a trace stays readable."""
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[:limit] + f"... [{len(text) - limit} more characters]"
