FROM python:3.13-slim
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
CMD ["uvicorn","app.main:app","--loop","asyncio","--host","0.0.0.0","--port","8000","--ws","websockets","--ws-max-size","65536","--no-access-log"]
