FROM python:3.12-slim
WORKDIR /app/replayer
RUN pip install --no-cache-dir "paho-mqtt>=2,<3"
COPY *.py ./
ENV IOT_DIR=/app/data/iot
ENTRYPOINT ["python", "replay.py"]