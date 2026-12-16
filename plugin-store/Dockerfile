FROM python:3.11-slim
RUN apt-get update && apt-get upgrade -y && rm -rf /var/lib/apt/lists/* \
    && groupadd -g 10001 store && useradd -u 10001 -g store -m store
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY plugin_store ./plugin_store
COPY wsgi.py .
COPY gunicorn.conf.py .
RUN mkdir -p /data && chown store:store /data
USER 10001:10001
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 STORE_DATABASE_PATH=/data/store.db STORE_TRUSTED_PROXY_HOPS=1
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:80/health',timeout=3)"
CMD ["gunicorn", "--config", "gunicorn.conf.py", "wsgi:app"]
