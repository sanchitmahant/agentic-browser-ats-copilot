FROM python:3.11-slim

WORKDIR /app
COPY pyproject.toml requirements.txt ./
RUN pip install --no-cache-dir -e .

COPY src ./src
COPY web ./web

EXPOSE 8000
CMD ["uvicorn", "ats_copilot.api:app", "--host", "0.0.0.0", "--port", "8000"]
