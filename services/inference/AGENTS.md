# Inference service rules
- Pipeline: ingest (RTSP, 5-10 FPS sampling) -> YOLO detect -> BoT-SORT/ByteTrack -> pose -> rules -> identity -> publish event to Redis Stream `events`.
- One worker process per camera (or small group). Must reconnect automatically on stream loss with backoff.
- Pure functions for rules (input: track history, zone config; output: event or None) so they are unit-testable with recorded fixtures.
- Face recognition runs async on the best crop per track, accepted only after K consistent matches above threshold; cache track_id -> employee_id.
- Export models to ONNX; keep model paths/thresholds in config. Never train inside the service.
- Emit metrics: fps, latency_ms, queue_depth, reconnects.
- Never write face crops or embeddings to logs.
