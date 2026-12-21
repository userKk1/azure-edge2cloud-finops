FROM python:3.12-slim
WORKDIR /app
RUN pip install --no-cache-dir "paho-mqtt>=2,<3" "confluent-kafka>=2,<3"
COPY *.py ./
ENV STATE_DIR=/app/state
CMD ["python", "main.py"]