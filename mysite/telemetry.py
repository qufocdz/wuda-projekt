import os
import logging

from django.apps import apps
from opentelemetry import metrics, trace
from opentelemetry.metrics import Observation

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

logger = logging.getLogger(__name__)

_STATE = {
    "initialized": False,
    "meter": None,
    "tracer": None,
    "votes_counter": None,
    "vote_errors_counter": None,
    "vote_duration_histogram": None,
}

def init_telemetry():
    """
    Inicjalizuje OpenTelemetry w procesie workera Gunicorna.
    """

    # Zabezpieczenie przed wielokrotną inicjalizacją
    if _STATE["initialized"]:
        return

    endpoint = os.getenv(
        "OTEL_EXPORTER_OTLP_ENDPOINT",
        "http://172.17.0.1:4317",
    )

    service_name = os.getenv(
        "OTEL_SERVICE_NAME",
        "polls",
    )

    service_version = os.getenv(
        "OTEL_SERVICE_VERSION",
        "1.0.0",
    )

    # =========================
    # RESOURCE
    # =========================

    resource = Resource.create({
        "service.name": service_name,
        "service.version": service_version,
    })

    # =========================
    # TRACES
    # =========================

    tracer_provider = TracerProvider(
        resource=resource,
    )

    span_exporter = OTLPSpanExporter(
        endpoint=endpoint,
        insecure=True,
    )

    tracer_provider.add_span_processor(
        BatchSpanProcessor(span_exporter)
    )

    trace.set_tracer_provider(tracer_provider)

    # =========================
    # METRICS
    # =========================

    metric_exporter = OTLPMetricExporter(
        endpoint=endpoint,
        insecure=True,
    )

    metric_reader = PeriodicExportingMetricReader(
        exporter=metric_exporter,
        export_interval_millis=10000,
    )

    meter_provider = MeterProvider(
        resource=resource,
        metric_readers=[metric_reader],
    )

    metrics.set_meter_provider(meter_provider)

       # =========================
    # CUSTOM METRICS
    # =========================

    _STATE["meter"] = metrics.get_meter("polls.metrics")

    _STATE["tracer"] = trace.get_tracer("polls.tracing")

    # Counter - liczba oddanych głosów
    _STATE["votes_counter"] = _STATE["meter"].create_counter(
        name="polls.votes",
        description="Total number of successfully submitted votes",
        unit="{vote}",
    )

    # Counter - błędne próby głosowania
    _STATE["vote_errors_counter"] = _STATE["meter"].create_counter(
        name="polls.vote.errors",
        description="Total number of invalid voting attempts",
        unit="{error}",
    )

    # Histogram - czas obsługi głosowania
    _STATE["vote_duration_histogram"] = _STATE["meter"].create_histogram(
        name="polls.vote.duration",
        description="Time spent processing a voting request",
        unit="s",
    )

    # ObservableGauge - liczba pytań w bazie
    def get_questions_count(_options):
        question_model = apps.get_model("polls", "Question")

        return [
            Observation(
                value=question_model.objects.count(),
            )
        ]

    _STATE["meter"].create_observable_gauge(
        name="polls.questions",
        callbacks=[get_questions_count],
        description="Current number of questions in the database",
        unit="{question}",
    )

    # =========================
    # DJANGO INSTRUMENTATION
    # =========================

    DjangoInstrumentor().instrument()

    # =========================
    # LOGGING INSTRUMENTATION
    # =========================

    LoggingInstrumentor().instrument(
        set_logging_format=True,
    )

    _STATE["initialized"] = True

    logger.info(
        "OpenTelemetry initialized: service=%s version=%s endpoint=%s",
        service_name,
        service_version,
        endpoint,
    )

def get_instrument(name):
    """
    Returns a telemetry instrument by its name.
    """
    return _STATE[name]
