from functools import lru_cache
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import SystemMessage, HumanMessage
from app.config import settings

@lru_cache(maxsize=1)
def chat_model():
    if not settings.gemini_api_key:
        raise RuntimeError('GEMINI_API_KEY is required')
    return ChatGoogleGenerativeAI(model=settings.gemini_chat_model,
                                  google_api_key=settings.gemini_api_key,
                                  temperature=0)

def respond(system, question):
    output = chat_model().invoke([SystemMessage(content=system), HumanMessage(content=question)]).content
    if isinstance(output, str):
        return output
    if isinstance(output, list):
        return ' '.join(x.get('text', '') for x in output if isinstance(x, dict)).strip()
    return str(output)
