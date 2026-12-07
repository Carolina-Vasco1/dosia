FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY src ./src
COPY data ./data
RUN pip install --no-cache-dir -e ".[mqtt]"
ENV DOSIA_DATA_DIR=/app/data
CMD ["uvicorn", "dosia.bootstrap.main:app", "--host", "0.0.0.0", "--port", "8000"]
