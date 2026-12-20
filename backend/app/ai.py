from openai import OpenAI
from .config import settings

def client() -> OpenAI:
    if not settings.openai_api_key:
        raise RuntimeError("OPENAI_API_KEY is not configured.")
    return OpenAI(api_key=settings.openai_api_key)

def embed_texts(texts: list[str]) -> list[list[float]]:
    response = client().embeddings.create(model=settings.openai_embedding_model, input=texts)
    return [item.embedding for item in response.data]

def answer_stream(question: str, context: str):
    prompt = ("Answer only from the supplied context. If the context does not contain the answer, "
              "say that the indexed documents do not provide enough information. Do not invent facts. "
              "Cite supporting sources using the source labels included in the context.\n\n"
              f"CONTEXT:\n{context}\n\nQUESTION:\n{question}")
    return client().chat.completions.create(model=settings.openai_chat_model, stream=True, temperature=0.1,
        messages=[{"role":"system","content":"You are KnowFlow, a careful enterprise knowledge assistant."},
                  {"role":"user","content":prompt}])
