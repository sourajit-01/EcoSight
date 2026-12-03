FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 curl && rm -rf /var/lib/apt/lists/*
COPY requirements.txt requirements-ops.txt ./
RUN pip install --no-cache-dir -r requirements.txt "celery[redis]>=5.5,<6" && \
    pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu "torch>=2.7,<3"
COPY backend backend
COPY geospatial geospatial
COPY ml ml
COPY artifacts artifacts
RUN adduser --disabled-password --gecos '' --uid 10001 ecosight && mkdir /app/runtime && chown ecosight /app/runtime
USER ecosight
EXPOSE 8000
CMD ["python","-m","uvicorn","backend.main:app","--host","0.0.0.0","--port","8000"]
