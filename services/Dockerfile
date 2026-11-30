FROM python:3.12-slim

RUN pip install --no-cache-dir uv

WORKDIR /app

COPY api/requirements.txt /app/requirements.txt
ENV UV_SYSTEM_PYTHON=1
RUN uv pip install -r /app/requirements.txt

COPY api /app

RUN useradd --create-home --uid 1000 --shell /bin/bash brasaland \
  && chown -R brasaland:brasaland /app

EXPOSE 8000

USER brasaland

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
