"""Request / response models for the search API."""

from __future__ import annotations

from enum import Enum

from pydantic import BaseModel, Field


class SearchType(str, Enum):
    FUZZY = "fuzzy"
    SEMANTIC = "semantic"
    BOTH = "both"


class TimeFilterType(str, Enum):
    LAST_N_HOURS = "last_n_hours"
    LAST_N_DAYS = "last_n_days"
    SINCE = "since"


class TimeFilter(BaseModel):
    type: TimeFilterType
    value: int | str = Field(
        ...,
        description=(
            "Integer for last_n_hours / last_n_days, "
            "ISO-8601 datetime string for since"
        ),
    )


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    search_type: SearchType = SearchType.BOTH
    n_results: int = Field(
        10,
        ge=1,
        le=100,
        description="Max results (applies to each search type independently)",
    )
    time_filter: TimeFilter | None = Field(
        None,
        description="Optional time window. If omitted, searches all data.",
    )
    source: str | None = Field(
        None, description="Optional source name filter (Mongo only)"
    )
    max_edits: int = Field(
        1,
        ge=0,
        le=2,
        description="Fuzzy tolerance: 0 = exact (with char normalization), 1-2 = allow missing/extra chars",
    )
