import os
import time

from dotenv import load_dotenv
from google import genai
from google.genai import errors, types

from src.retrieval.retriever import retrieve

load_dotenv()

SYSTEM_PROMPT = (
    "Tu es un assistant d'entreprise. Réponds UNIQUEMENT à partir des extraits "
    "numérotés fournis. Cite chaque information avec son numéro entre crochets, "
    "par exemple [1]. Si la réponse n'est pas dans les extraits, réponds exactement : "
    "\"Je ne trouve pas cette information dans les documents.\" "
    "Réponds dans la langue de la question."
)

RETRYABLE_CODES = {429, 500, 503}


def build_context(hits: list[dict]) -> str:
    blocks = []
    for number, hit in enumerate(hits, start=1):
        meta = hit["metadata"]
        blocks.append(
            f"[{number}] (source : {meta['source']}, page {meta['page']})\n{hit['text']}"
        )
    return "\n\n".join(blocks)


def call_with_retry(client, model: str, contents: str, config, attempts: int = 3):
    for attempt in range(attempts):
        try:
            return client.models.generate_content(
                model=model, contents=contents, config=config
            )
        except errors.APIError as error:
            if error.code not in RETRYABLE_CODES or attempt == attempts - 1:
                raise
            time.sleep(min(2 ** (attempt + 1), 10))


def generate_with_fallback(client, models: list[str], contents: str, config):
    last_error = None
    for model in models:
        try:
            return call_with_retry(client, model, contents, config)
        except errors.APIError as error:
            if error.code not in RETRYABLE_CODES:
                raise
            last_error = error
    raise last_error


def generate_answer(question: str, top_k: int = 6) -> dict:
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
            max_output_tokens=800,
        ),
    )
    return {"answer": response.text, "sources": hits}