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


logger = logging.getLogger(__name__)

_initialized = False


def init_telemetry():
    """
    Inicjalizuje OpenTelemetry w procesie workera Gunicorna.
    """

    global _initialized

    # Zabezpieczenie przed wielokrotną inicjalizacją
    if _initialized:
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
    # DJANGO INSTRUMENTATION
    # =========================

    DjangoInstrumentor().instrument()

    # =========================
    # LOGGING INSTRUMENTATION
    # =========================

    LoggingInstrumentor().instrument(
        set_logging_format=True,
    )

    _initialized = True

    logger.info(
        "OpenTelemetry initialized: service=%s version=%s endpoint=%s",
        service_name,
        service_version,
        endpoint,
    )