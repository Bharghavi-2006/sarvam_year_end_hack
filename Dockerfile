FROM python:3.12-slim
WORKDIR /app
# CPU wheel first, so requirements do not pull the much larger CUDA build
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
COPY requirements.txt .
# chromadb is pinned to the version that wrote data/chroma
RUN pip install --no-cache-dir -r requirements.txt chromadb==1.5.9
# bake the embedding model into the image
RUN python -c "from sentence_transformers import SentenceTransformer as S; S('BAAI/bge-small-en-v1.5')"
COPY app app
COPY web web
# one worker: running audits and login limits live in process memory
# proxy headers are trusted from any IP because only Caddy can reach this port
CMD ["uvicorn", "app.api:app", "--host", "0.0.0.0", "--port", "8000", "--forwarded-allow-ips", "*"]
