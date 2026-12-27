ARG BUILD_FROM=python:3.13-alpine
FROM $BUILD_FROM
WORKDIR /app
COPY app/ /app/
CMD ["python3", "/app/server.py"]
