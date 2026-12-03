FROM python:3.12-slim
WORKDIR /app
RUN mkdir -p /app/ostler && touch /app/ostler/__init__.py
COPY __init__.py server.py services.py /app/ostler/standin/
ENV PORT=8080
EXPOSE 8080
HEALTHCHECK --interval=2s --timeout=2s --retries=30 CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8080/admin/health')"]
CMD ["python", "-m", "ostler.standin.server"]
