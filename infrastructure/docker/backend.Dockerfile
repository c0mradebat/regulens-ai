FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr && rm -rf /var/lib/apt/lists/*
WORKDIR /srv/backend
COPY backend/requirements*.txt backend/constraints.txt ./
# Set INSTALL_OPTIONAL=1 for Docling and Langfuse (adds PyTorch).
ARG INSTALL_OPTIONAL=0
RUN pip install --no-cache-dir -r requirements.txt -c constraints.txt \
 && if [ "$INSTALL_OPTIONAL" = "1" ]; then pip install --no-cache-dir -r requirements-optional.txt; fi
COPY backend/ ./
COPY data/sample_documents /srv/data/sample_documents
COPY data/evaluation_datasets /srv/data/evaluation_datasets
COPY data/taxonomy /srv/data/taxonomy
RUN useradd -m regulens && mkdir -p /srv/data/storage && chown -R regulens /srv/data/storage
USER regulens
ENV PYTHONUNBUFFERED=1 OMP_NUM_THREADS=2
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
