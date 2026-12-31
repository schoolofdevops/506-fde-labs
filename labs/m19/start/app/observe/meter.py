"""The same facts as OpenTelemetry metric instruments, held in the page's memory (module 16, optional section).

Counters add up what happened (requests, model spend, abstentions, draft outcomes) and one histogram keeps the request times in
buckets. They are read on demand from GET /_lab/metrics. They start from zero when the page starts: the span file is what survives.
"""
from __future__ import annotations

from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import InMemoryMetricReader


class Meters:
    def __init__(self) -> None:
        self.reader = InMemoryMetricReader()
        self.provider = MeterProvider(metric_readers=[self.reader], shutdown_on_exit=False)
        meter = self.provider.get_meter("fde-lab")
        self.requests = meter.create_counter("app.requests", unit="1", description="page requests, by status class")
        self.duration = meter.create_histogram("app.request.duration", unit="ms", description="page request time")
        self.spend = meter.create_counter("app.model.cost_units", unit="1", description="model tokens in plus tokens out")
        self.abstentions = meter.create_counter("app.assist.abstentions", unit="1", description="assist runs that gave no draft")
        self.outcomes = meter.create_counter("app.draft.outcomes", unit="1", description="what analysts did with a draft")

    def snapshot(self) -> list[dict]:
        """Every data point as a dict: name, attributes, and a value (counter) or a count and a sum (histogram)."""
        data = self.reader.get_metrics_data()
        rows: list[dict] = []
        if data is None:
            return rows
        for resource in data.resource_metrics:
            for scope in resource.scope_metrics:
                for metric in scope.metrics:
                    for point in metric.data.data_points:
                        row = {"name": metric.name, "unit": metric.unit or "", "attributes": dict(point.attributes or {})}
                        if hasattr(point, "value"):
                            row["value"] = point.value
                        else:
                            row["count"], row["sum"] = point.count, point.sum
                        rows.append(row)
        return sorted(rows, key=lambda r: (r["name"], sorted(r["attributes"].items())))

    def shutdown(self) -> None:
        self.provider.shutdown()
