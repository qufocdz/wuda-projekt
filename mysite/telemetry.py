# mysite/telemetry.py

import os
import logging

from opentelemetry import trace, metrics
from opentelemetry.sdk.resources import Resource

from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor

from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader

from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import (
    OTLPSpanExporter,
)

from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import (
    OTLPMetricExporter,
)

from opentelemetry.instrumentation.django import DjangoInstrumentor
from opentelemetry.instrumentation.logging import LoggingInstrumentor


# Konfiguracja
OTEL_ENDPOINT = os.getenv(
    "OTEL_EXPORTER_OTLP_ENDPOINT",
    "http://172.17.0.1:4317",
)

SERVICE_NAME = os.getenv("OTEL_SERVICE_NAME", "polls")

resource = Resource.create({
    "service.name": SERVICE_NAME,
})


# =========================
# TRACES
# =========================

trace_provider = TracerProvider(resource=resource)

span_exporter = OTLPSpanExporter(
    endpoint=OTEL_ENDPOINT,
    insecure=True,
)

trace_provider.add_span_processor(
    BatchSpanProcessor(span_exporter)
)

trace.set_tracer_provider(trace_provider)


# =========================
# METRICS
# =========================

metric_exporter = OTLPMetricExporter(
    endpoint=OTEL_ENDPOINT,
    insecure=True,
)

metric_reader = PeriodicExportingMetricReader(
    metric_exporter,
    export_interval_millis=10000,
)

meter_provider = MeterProvider(
    resource=resource,
    metric_readers=[metric_reader],
)

metrics.set_meter_provider(meter_provider)


# =========================
# WŁASNE METRYKI POLLS
# =========================

meter = metrics.get_meter("polls")

votes_counter = meter.create_counter(
    name="polls_votes_total",
    description="Liczba oddanych glosow",
    unit="1",
)

vote_errors_counter = meter.create_counter(
    name="polls_vote_errors_total",
    description="Liczba bledow podczas glosowania",
    unit="1",
)

# Histogram czasu wykonywania operacji głosowania
vote_duration = meter.create_histogram(
    name="polls_vote_duration_seconds",
    description="Czas wykonywania operacji glosowania",
    unit="s",
)


def record_vote(question_id=None):
    """Zapisuje informacje o oddanym głosie."""

    attributes = {}

    if question_id is not None:
        attributes["question_id"] = str(question_id)

    votes_counter.add(1, attributes)


def record_vote_error():
    """Zapisuje błąd podczas głosowania."""

    vote_errors_counter.add(1)


def record_vote_duration(duration):
    """Zapisuje czas operacji głosowania."""

    vote_duration.record(duration)


# =========================
# DJANGO INSTRUMENTATION
# =========================

DjangoInstrumentor().instrument()

LoggingInstrumentor().instrument(
    set_logging_format=True
)

logging.getLogger(__name__).info(
    "OpenTelemetry initialized for %s",
    SERVICE_NAME,
)
