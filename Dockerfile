FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git build-essential nodejs golang-go ripgrep patch && rm -rf /var/lib/apt/lists/*
ENV CC=gcc CXX=g++ HOME=/tmp GOPATH=/tmp/go PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
