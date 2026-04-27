import redis
import json
import os
from dagster import (
    sensor,
    RunRequest,
    SensorEvaluationContext,
    DefaultSensorStatus,
    SkipReason,
)
@sensor(
    job_name="full_news_pipeline",
    minimum_interval_seconds=120,
    default_status=DefaultSensorStatus.STOPPED,
)
def redis_trigger_sensor(
    context: SensorEvaluationContext,
):
    """Monitor Redis for manual triggers"""
    try:
        url = os.getenv("REDIS_URL", "redis://localhost:6379")
        r = redis.from_url(url)
        trigger = r.get("dagster:trigger:collect")
        if trigger:
            r.delete("dagster:trigger:collect")
            data = json.loads(trigger)
            yield RunRequest(
                run_key=f"trigger_{data.get('ts', 'now')}",
            )
        else:
            yield SkipReason("No trigger")
        r.close()
    except Exception as e:
        yield SkipReason(f"Error: {e}")