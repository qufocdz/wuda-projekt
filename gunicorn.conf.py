bind = "0.0.0.0:8000"

workers = 2


def post_fork(server, worker):
    """
    Uruchamiane po utworzeniu każdego workera Gunicorna.
    """

    from mysite.telemetry import init_telemetry

    init_telemetry()

    server.log.info(
        "OpenTelemetry initialized in worker PID %s",
        worker.pid,
    )