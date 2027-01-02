FROM mcr.microsoft.com/playwright/python:v1.63.0-noble
WORKDIR /app
RUN pip install --no-cache-dir playwright==1.63.0 telethon==1.46.0 aiohttp
COPY browser_worker_v2.py server.py ./
CMD ["python", "-u", "server.py"]
