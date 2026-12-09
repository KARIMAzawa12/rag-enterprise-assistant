import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

load_dotenv()

SYSTEM_PROMPT = (
    "Tu es un assistant d'entreprise. Réponds UNIQUEMENT à partir des extraits "
    "numérotés fournis. Cite chaque information avec son numéro entre crochets, "
    "par exemple [1]. Si la réponse n'est pas dans les extraits, réponds exactement : "
    "\"Je ne trouve pas cette information dans les documents.\" "
    "Réponds dans la langue de la question."
)

RETRYABLE_CODES = {429, 500, 503}
FALLBACK_CODES = RETRYABLE_CODES | {504}
TRANSIENT_NAMES = {"TimeoutException", "TransportError"}
REQUEST_TIMEOUT_MS = int(os.getenv("GEMINI_TIMEOUT_S", "60")) * 1000


def build_context(hits: list[dict]) -> str:
    blocks = []
    for number, hit in enumerate(hits, start=1):
        meta = hit["metadata"]
        blocks.append(
            f"[{number}] (source : {meta['source']}, page {meta['page']})\n{hit['text']}"
        )
    return "\n\n".join(blocks)


def is_transient_network_error(error: BaseException) -> bool:
    if isinstance(error, (TimeoutError, ConnectionError)):
        return True
    return any(cls.__name__ in TRANSIENT_NAMES for cls in type(error).__mro__)


def _with_timeout(config):
    if getattr(config, "http_options", None) is not None:
        return config
    return config.model_copy(
        update={"http_options": types.HttpOptions(timeout=REQUEST_TIMEOUT_MS)}
    )


def _as_api_error(error: BaseException) -> errors.APIError:
    return errors.ServerError(
        503,
        {"error": {"code": 503, "message": f"Réseau : {type(error).__name__}", "status": "UNAVAILABLE"}},
    )


def call_with_retry(client, model: str, contents: str, config, attempts: int = 3):
    config = _with_timeout(config)
    for attempt in range(attempts):
        try:
            return client.models.generate_content(
                model=model, contents=contents, config=config
            )
        except errors.APIError as error:
            if error.code not in RETRYABLE_CODES or attempt == attempts - 1:
                raise
        except Exception as error:
            if not is_transient_network_error(error):
                raise
            if attempt == attempts - 1:
                raise _as_api_error(error) from error
        time.sleep(min(2 ** (attempt + 1), 10))


def generate_with_fallback(client, models: list[str], contents: str, config):
    last_error = None
    for model in models:
        try:
            return call_with_retry(client, model, contents, config)
        except errors.APIError as error:
            if error.code not in FALLBACK_CODES:
                raise
            last_error = error
    raise last_error


def generate_answer(question: str, top_k: int = 6) -> dict:
    from src.retrieval.retriever import retrieve

    hits = retrieve(question, top_k=top_k)
    client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
    models = [
        name
        for name in (
            os.getenv("GEMINI_MODEL", "gemini-3.8-flash"),
            os.getenv("GEMINI_FALLBACK_MODEL"),
        )
        if name
    ]
    response = generate_with_fallback(
        client,
        models,
        contents=f"Extraits :\n{build_context(hits)}\n\nQuestion : {question}",
        config=types.GenerateContentConfig(
            system_instruction=SYSTEM_PROMPT,
            max_output_tokens=4096,
        ),
    )
    return {"answer": response.text, "sources": hits}