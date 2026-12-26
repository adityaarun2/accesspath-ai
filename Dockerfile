FROM python:3.12-slim
WORKDIR /app
COPY pyproject.toml ./
COPY engine engine
RUN pip install --no-cache-dir ".[server]"
COPY server server
RUN useradd --create-home app && chown app /app
USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s CMD python -c "import urllib.request as u; u.urlopen('http://localhost:8000/health', timeout=4)"
CMD ["sh", "-c", "alembic -c server/alembic.ini upgrade head && uvicorn server.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
