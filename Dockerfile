FROM python:3.12-slim
WORKDIR /app

RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
RUN pip install --no-cache-dir sentence-transformers
RUN pip install --no-cache-dir qdrant-client
RUN pip install --no-cache-dir ollama
RUN pip install --no-cache-dir fastapi "uvicorn[standard]"
RUN pip install --no-cache-dir streamlit requests
