"""The only file that talks to the AI model."""
import os
from dotenv import load_dotenv

load_dotenv()
DEFAULT_MODEL = "google_genai:gemini-3.5-flash-lite"


class MissingKeyError(RuntimeError):
    pass


def get_llm():
    from langchain.chat_models import init_chat_model
    model = os.getenv("LLM_MODEL", DEFAULT_MODEL)
    key = "OPENAI_API_KEY" if model.startswith("openai:") else "GOOGLE_API_KEY"
    if not os.getenv(key):
        raise MissingKeyError(f"{key} is missing. Open the .env file and paste your key.")
    return init_chat_model(model, temperature=0, timeout=60, max_retries=2)


def chat(messages: list, tools: list, allow_tools: bool = True):
    """Send a conversation. The model answers, or asks to use some of the tools."""
    choice = None if allow_tools else "none"
    return get_llm().bind_tools(tools, tool_choice=choice).invoke(messages)


def ask(system: str, user: str, schema):
    """Send one request and get back a filled-in Pydantic object."""
    result = get_llm().with_structured_output(schema).invoke(
        [("system", system), ("human", user)]
    )
    if result is None:
        raise ValueError("The model returned no usable answer. Try again.")
    return result
