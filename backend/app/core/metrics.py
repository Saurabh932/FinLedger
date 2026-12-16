from prometheus_client import Counter, Gauge

analytics_cache_operations = Counter(
    "finledger_analytics_cache_operations_total",
    "Analytics cache operation outcomes",
    labelnames=["operation", "result"],
)
database_up = Gauge(
    "finledger_database_up",
    "Whether the metrics endpoint can query PostgreSQL",
)
redis_up = Gauge(
    "finledger_redis_up",
    "Whether the metrics endpoint can reach Redis",
)
worker_up = Gauge(
    "finledger_worker_up",
    "Whether a Celery worker responds to the readiness probe",
)
statement_export_jobs = Gauge(
    "finledger_statement_export_jobs",
    "Number of durable statement export jobs by state",
    labelnames=["status"],
)
