import json
from typing import Annotated

from pydantic import Field
from ddgs import DDGS

from agents import Agent, Runner, function_tool, set_tracing_disabled

from oo_agents.entity_agent.models import NewsAnnotation

set_tracing_disabled(False)

MODEL_ID = "gpt-4.1-mini"

SYSTEM_INSTRUCTIONS = """\
You are OO Entity Agent. You receive a news headline or snippet and you MUST \
extract every entity (person, country, city, organization) mentioned in it.

Use the duckduckgo_search tool to search for the entities you need more  real-time (current) 
info about them and return the results.

News:
عاجل | مراسل التلفزيون العربي: صفارات الإنذار تدوي في تل أبيب الكبرى بعد رصد إطلاق صواريخ من إيران
Entities: Iran, Israel (Tel Aviv)

News: عاجل | القناة 12 الإسرائيلية: إطلاق رشقة صاروخية باتجاه المطلة ومحيطها تزامنا مع الصاروخ الإيراني
Entities: Iran, Israel (Tel Aviv)

News: عاجل | الحرس الثوري: تنفيذ الموجة 94 من عملية الوعد الصادق 4 بقصف مراكز صناعية وعسكرية ومواقع قادة وقوات إسرائيلية
Entities: Iran, Israel, Iranian Revolutionary Guard

News: عاجل | المملكة العربية السعودية: إطلاق صاروخين من إيران باتجاه المملكة العربية السعودية
Entities: Iran, Saudi Arabia

News: عاجل | سي إن إن: القوات الجوية الأمريكية خسرت 7 طائرات مأهولة على الأقل في الحرب مع #إيران
Entities: Iran, USA, CNN

News: عاجل | مراسل #الجزيرة: دوي انفجارات في العاصمة الإيرانية #طهران تزامنا مع عمليات اعتراض جوي
Entities: Iran (Tehran), Al Jazeera

News: عاجل | وسائل إعلام إيرانية: دوي انفجارات في مناطق من العاصمة #طهران
Entities: Iran (Tehran), Iranian Media

News: عاجل | حكومة #دبي: تم التعامل مع حادث بسيط إثر سقوط شظايا على واجهة مبنى شركة أوراكل في مدينة #دبي للإنترنت دون إصابات
Entities: UAE (Dubai), UAE (Dubai Internet City), Oracle

News: عاجل | الحرس الثوري الإيراني: استهدفنا فجر اليوم مواقع جنوب ووسط وشمال الأراضي المحتلة بصواريخ باليستية ثقيلة ومسيرات
Entities: Iran, Israel, Iranian Revolutionary Guard

News: عاجل | قوة دفاع #البحرين: اعترضنا 8 مسيرات إيرانية خلال الساعات الأربع والعشرين الماضية
Entities: Bahrain, Bahrain Defence Forces

IMPORTANT: You must ALWAYS return at least one entity. Every news item mentions \
at least one country, person, or organization — extract them all.

"""


@function_tool
def duckduckgo_search(
    query: Annotated[str, Field(description="The web search query to run.")],
    max_results: Annotated[
        int, Field(description="Maximum number of results to return.", ge=1, le=10)
    ] = 5,
) -> str:
    """Search the web via DuckDuckGo and return results as JSON."""
    try:
        with DDGS(timeout=5) as ddgs:
            results = list(ddgs.text(query, max_results=max_results))
    except Exception:
        return json.dumps(
            {"query": query, "results": [], "error": "search unavailable"}
        )

    cleaned = [
        {
            "title": item.get("title"),
            "url": item.get("href"),
            "snippet": item.get("body"),
        }
        for item in results
    ]

    return json.dumps(
        {"query": query, "results": cleaned},
        ensure_ascii=False,
        indent=2,
    )


entity_agent = Agent(
    name="OO Entity Agent",
    instructions=SYSTEM_INSTRUCTIONS,
    model=MODEL_ID,
    tools=[duckduckgo_search],
    output_type=NewsAnnotation,
)


async def run(query: str, news_id: str | None = None) -> NewsAnnotation:
    """Extract entities then resolve them against the canonical registry.

    Pipeline:
      1. Entity Extraction Agent  — LLM extracts raw entities from *query*.
      2. Entity Resolution Agent  — LLM searches the registry via tools,
         decides to match or create, and links to *news_id*.
    """
    from oo_agents.entity_agent.resolution_agent import (
        resolution_agent,
    )

    extraction = await Runner.run(entity_agent, query)
    annotation: NewsAnnotation = extraction.final_output

    resolution_input = json.dumps(
        {
            "news_id": news_id,
            "entities": annotation.model_dump(mode="json"),
        },
        ensure_ascii=False,
    )

    resolution = await Runner.run(resolution_agent, resolution_input)
    return resolution.final_output
