import json, os
from pathlib import Path
from typing import List, Optional
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sentence_transformers import SentenceTransformer
import numpy as np
import httpx

# ---------- загрузка данных ----------
# Читаем JSON с фильмами
DATA = json.loads(Path("data/movies.json").read_text(encoding="utf-8"))

# ---------- модель эмбеддингов ----------
# Загружаем легкую модель для векторизации текста (поиска)
model = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")

def make_text(m):
    # Собираем текст из полей фильма для поиска
    return f"{m['title']} {m['year']} {m['genre']}. {m['description']}"

# Векторизуем все фильмы заранее (при старте сервера)
CORPUS = [make_text(m) for m in DATA]
MATRIX = model.encode(CORPUS, normalize_embeddings=True) 

# ---------- функция поиска ----------
def search(query: str, top_k: int = 3) -> List[dict]:
    # Векторизуем запрос пользователя
    q = model.encode([query], normalize_embeddings=True)[0]
    # Считаем косинусное сходство (скалярное произведение)
    scores = MATRIX @ q                
    # Берем индексы топ-k самых похожих
    idx = np.argsort(-scores)[:top_k]
    # Возвращаем найденные фильмы с их score
    return [{**DATA[i], "score": float(scores[i])} for i in idx]

# ---------- LLM (Ollama) ----------
LLM_URL = os.getenv("LLM_URL", "http://localhost:11434/api/generate")
LLM_MODEL = os.getenv("LLM_MODEL", "qwen2.5:7b")

async def generate_answer(query: str, hits: List[dict]) -> Optional[str]:
    # Формируем контекст из найденных фильмов
    context = "\n".join(f"- {h['title']} ({h['year']}): {h['description']}" for h in hits)
    
    # Промпт для LLM: строго отвечать по контексту
    prompt = (
        "Ты — помощник по подбору фильмов. Ответь пользователю кратко на русском, "
        "используя только фильмы из контекста. Если ничего не подходит — так и скажи.\n\n"
        f"Контекст:\n{context}\n\nВопрос: {query}\nОтвет:"
    )
    
    # Отправляем запрос к Ollama
    async with httpx.AsyncClient(timeout=120) as client:
        try:
            r = await client.post(LLM_URL, json={"model": LLM_MODEL, "prompt": prompt, "stream": False})
            if r.status_code == 200:
                return r.json().get("response", "").strip()
            return f"Ошибка Ollama: {r.status_code}"
        except Exception as e:
            return f"Ollama недоступна: {e}"

# ---------- API ----------
app = FastAPI(title="Movie RAG")

class Query(BaseModel):
    query: str
    top_k: int = 3
    use_llm: bool = True

@app.get("/health")
def health():
    return {"status": "ok", "movies": len(DATA)}

@app.post("/search")
async def search_endpoint(q: Query):
    if not q.query.strip():
        raise HTTPException(400, "empty query")
    hits = search(q.query, q.top_k)
    # Если use_llm = True, идем в нейросеть
    answer = await generate_answer(q.query, hits) if q.use_llm else None
    return {"query": q.query, "answer": answer, "results": hits}