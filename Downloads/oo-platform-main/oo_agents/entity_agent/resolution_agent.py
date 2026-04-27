"""Entity Resolution Agent.

Receives extracted entities from the Entity Extraction Agent and uses
function tools to search the canonical registry, decide whether each
entity already exists, and either link to the existing one or create
a new canonical entry.
"""

import json
from typing import Annotated

from pydantic import Field

from agents import Agent, Runner, function_tool, set_tracing_disabled

from oo_agents.entity_agent.models import NewsAnnotation

set_tracing_disabled(False)

MODEL_ID = "gpt-4.1-mini"

RESOLUTION_INSTRUCTIONS = """\
You are OO Entity Resolution Agent.

You receive a JSON object with:
- "news_id": the ID of the news item (may be null).
- "entities": a list of entities extracted from a news headline.

Your job is to resolve each entity against our canonical entity registry.

For EVERY entity you receive, follow these steps IN ORDER:

1. Call search_entities with the entity's English name.
2. Call search_entities with the entity's Arabic name.
3. Review the search results carefully:
   - If a result clearly refers to the same real-world entity (same name, \
same country, same type), call link_news_to_entity with that existing \
entity's _id.  This also adds the surface form as an alias.
   - If NO result matches, call create_entity to register it as a brand-new \
canonical entity.  This automatically links it to the news too.

IMPORTANT RULES:
- Process EVERY entity — do not skip any.
- Do NOT merge two genuinely different entities just because they share a \
country (e.g. "Tehran" and "Iran" are separate entities). And persons are different from the country/
- When in doubt, CREATE a new entity rather than incorrectly merging.
- After processing all entities, return the final NewsAnnotation with \
canonical_id set on every entity.


We have entities types:
- country
- city
- person
- organization
- other

Example:
"Military Advisor to the Supreme Leader of Iran" is different from "Iran".

We could have city of "Tel Aviv" and we could have country of "Israel". Both should be in entitites one as a country and other as a city.

"""


@function_tool
def search_entities(
    query: Annotated[
        str,
        Field(
            description="Name (English or Arabic) to search for in the entity registry."
        ),
    ],
) -> str:
    """Fuzzy-search the canonical entity registry and return matching entities as JSON."""
    from core.entity_resolver import EntityResolver
    from infrastructure.mongodb.mongo_handler import MongoDBHandler

    with MongoDBHandler() as mongo:
        resolver = EntityResolver(mongo)
        results = resolver.search_entities(query)

    return json.dumps(results, ensure_ascii=False, indent=2, default=str)


@function_tool
def create_entity(
    name_en: Annotated[str, Field(description="English name of the entity")],
    name_ar: Annotated[str, Field(description="Arabic name of the entity")],
    entity_type: Annotated[
        str,
        Field(description="One of: country, city, person, organization, other"),
    ],
    description: Annotated[str, Field(description="Short factual description")],
    country_en: Annotated[
        str, Field(description="English name of the related country")
    ],
    country_ar: Annotated[str, Field(description="Arabic name of the related country")],
    news_id: Annotated[
        str | None,
        Field(description="News ID to link to this new entity (null if none)"),
    ] = None,
) -> str:
    """Create a new canonical entity in the registry and optionally link it to a news item."""
    from core.entity_resolver import EntityResolver
    from infrastructure.mongodb.mongo_handler import MongoDBHandler
    from oo_agents.entity_agent.models import Entity, EntityType

    entity = Entity(
        name_en=name_en,
        name_ar=name_ar,
        entity_type=EntityType(entity_type),
        description=description,
        country_en=country_en,
        country_ar=country_ar,
    )

    with MongoDBHandler() as mongo:
        resolver = EntityResolver(mongo)
        cid = resolver.insert_canonical(entity)
        if news_id:
            resolver.link_news_entity(news_id, cid, name_en)

    return json.dumps(
        {"canonical_id": cid, "name_en": name_en, "status": "created"},
        ensure_ascii=False,
    )


@function_tool
def link_news_to_entity(
    news_id: Annotated[str, Field(description="The news item ID")],
    entity_id: Annotated[str, Field(description="The canonical entity _id to link to")],
    alias_en: Annotated[
        str,
        Field(description="English surface form to add as alias"),
    ],
    alias_ar: Annotated[
        str,
        Field(description="Arabic surface form to add as alias"),
    ],
) -> str:
    """Link a news item to an existing canonical entity and add aliases."""
    from core.entity_resolver import EntityResolver
    from infrastructure.mongodb.mongo_handler import MongoDBHandler

    with MongoDBHandler() as mongo:
        resolver = EntityResolver(mongo)
        resolver.add_alias(entity_id, alias_en, alias_ar)
        resolver.link_news_entity(news_id, entity_id, alias_en)

    return json.dumps(
        {"entity_id": entity_id, "news_id": news_id, "status": "linked"},
        ensure_ascii=False,
    )


resolution_agent = Agent(
    name="OO Entity Resolution Agent",
    instructions=RESOLUTION_INSTRUCTIONS,
    model=MODEL_ID,
    tools=[search_entities, create_entity, link_news_to_entity],
    output_type=NewsAnnotation,
)


async def run(entities_json: str) -> NewsAnnotation:
    """Run the resolution agent on pre-extracted entities."""
    result = await Runner.run(resolution_agent, entities_json)
    return result.final_output
