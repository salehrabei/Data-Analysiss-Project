from pydantic import BaseModel, Field
from enum import Enum


class EntityType(str, Enum):
    COUNTRY = "country"
    CITY = "city"
    PERSON = "person"
    ORGANIZATION = "organization"
    OTHER = "other"


class Entity(BaseModel):
    name_en: str = Field(..., description="English name of the entity")
    name_ar: str = Field(..., description="Arabic name of the entity")
    entity_type: EntityType = Field(..., description="The category of this entity")
    description: str = Field(
        ...,
        description="Factual description of the entity (e.g. official title, role, or purpose)",
    )
    country_en: str = Field(
        ...,
        description="English name of the country this entity belongs to or is itself",
    )
    country_ar: str = Field(
        ...,
        description="Arabic name of the country this entity belongs to or is itself",
    )
    canonical_id: str | None = Field(
        default=None,
        description="MongoDB _id of the canonical entity, set after resolution",
    )


class NewsAnnotation(BaseModel):
    entities: list[Entity] = Field(
        default_factory=list,
        description="All entities extracted from the news",
    )
