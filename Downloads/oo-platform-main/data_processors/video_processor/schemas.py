from ..base import ProcessedDocument
from pydantic import Field


class VideoProcessedDocument(ProcessedDocument):
    """Processed document for video."""

    video_path: str = Field(description="The path to the video file.")
    video_url: str = Field(description="The URL of the video.")
    video_title: str = Field(description="The title of the video.")
    video_description: str = Field(description="The description of the video content.")
    video_duration: int = Field(description="The duration of the video in seconds.")
