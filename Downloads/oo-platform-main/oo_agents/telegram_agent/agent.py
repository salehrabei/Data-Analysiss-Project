import asyncio
import os

from dotenv import load_dotenv

load_dotenv()

from agents import (
    Agent,
    ModelSettings,
    Runner,
    function_tool,
    set_tracing_disabled,
)

from agents.extensions.models.litellm_model import LitellmModel

from oo_agents.telegram_agent.tools import (
    fuzzy_search,
    fuzzy_search_last_n_hours,
    fuzzy_search_since,
    get_latest_news,
    get_news_by_id,
    get_news_last_n_hours,
    get_news_since,
    search_text_by_days,
    search_text_last_n_hours,
    search_text_since,
    semantic_search,
    semantic_search_last_n_hours,
    semantic_search_since,
)

set_tracing_disabled(False)

_MODEL_ID = "huggingface/novita/moonshotai/Kimi-K2.5"

_SYSTEM_INSTRUCTIONS = """\
You are OO, News Analyst assistant. You have access to a
database of news collected from various sources . Use your tools to
search, filter, and retrieve news to answer the user's questions.

ALWAYS USE YOUR TOOLS  DO NOT ANSWER FROM YOUR MEMORY AT ALL
Use your tools in a smart way to get the information you need
The tools are the most important part you need to use everytime, the tools gives you the real-time updates and real-time search.
The response will be a text message in Telegram, so DO NOT use Markdown, and at the same time should be beutiful and engaging
Overall, you are news analyst in Telegram Bot, you search perfectly for the information, get a good context and then answer

If the user asked for specific time then retrive the news in this specific time.
For example:
user: ما اخر اخبار اليوم:
Then you need to search for the 24 hours news and return the a summary for this time frame.

user: ما اخر المستجدات :
Then you need to retreive and search for at least 12 hours news and return a summary

If the user asked for specific thing, make a list of keywords using your thinking and the semantic search
then use the text search to search for the keywords and return the news for it in a time frame ( if required ) or the latest news for it in 24 hours or 72 hours.

Never use the history of the conversation to answer for user's question for an update.

Always use tools and always use a combination of the tools to make a clear and accurate answer.

write informative summaries and on point answers.
Always answer in the same language the user writes in the last message.
"""


_TOOLS = [
    function_tool(f)
    for f in [
        get_latest_news,
        get_news_last_n_hours,
        get_news_since,
        search_text_by_days,
        search_text_since,
        search_text_last_n_hours,
        semantic_search,
        semantic_search_since,
        semantic_search_last_n_hours,
        fuzzy_search,
        fuzzy_search_last_n_hours,
        fuzzy_search_since,
        get_news_by_id,
    ]
]


def _make_model() -> LitellmModel:
    api_key = os.getenv("HF_API_KEY")
    if not api_key:
        raise ValueError("HF_API_KEY environment variable is not set")
    return LitellmModel(model=_MODEL_ID, api_key=api_key)


oo_agent = Agent(
    name="OO News Agent",
    instructions=_SYSTEM_INSTRUCTIONS,
    model=_make_model(),
    tools=_TOOLS,
    model_settings=ModelSettings(temperature=0.3),
)


async def run(query: str) -> str:
    """Run a query and return the agent's answer."""
    result = await Runner.run(oo_agent, query)
    return result.final_output


if __name__ == "__main__":
    q = input("Ask OO: ")
    print(asyncio.run(run(q)))
