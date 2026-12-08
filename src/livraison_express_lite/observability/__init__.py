"""Observabilité de l'application : métriques, traces et logs (cours 7, ADR-0008 à 0011).

- `metrics` : métriques Prometheus (SLI de l'API, modèle en service, sécurité) ;
- `tracing` : traces OpenTelemetry exportées vers Jaeger ;
- `structured_logging` : logs JSON corrélés aux traces par `trace_id`, lus par Logstash.

Les trois se corrèlent : une alerte sur une métrique mène à une trace, dont le `trace_id`
retrouve les logs détaillés.
"""
