# Selected metrics from profile_export_aiperf.json (schema 1.7, aiperf 0.15.0).
# Missing values stay null ("unavailable"), never 0.
def m($k): if has($k) then {value: .[$k].avg, p95: (.[$k].p95 // null), unit: .[$k].unit} else null end;
{
  aiperf_version, schema_version, is_complete, was_cancelled,
  requests_completed: (.completed_request_count.avg // null),
  request_error_rate_pct: (.request_error_rate.avg // null),
  error_summary,
  ttft_ms: m("time_to_first_token"),
  itl_ms: m("inter_token_latency"),
  request_latency_ms: m("request_latency"),
  output_tokens_per_sec: m("output_token_throughput"),
  request_throughput: m("request_throughput"),
  output_sequence_length: m("output_sequence_length"),
  benchmark_duration_sec: (.benchmark_duration.avg // null)
}
