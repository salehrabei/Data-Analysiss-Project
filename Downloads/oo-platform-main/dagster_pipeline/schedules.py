from dagster import ScheduleDefinition, DefaultScheduleStatus
from .jobs import full_news_pipeline

every_15_min = ScheduleDefinition(
    name="collect_every_15_min",
    job=full_news_pipeline,
    cron_schedule="*/1 * * * *",
    default_status=DefaultScheduleStatus.STOPPED,
)