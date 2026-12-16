FROM python:3.12-slim-trixie
RUN apt-get update && apt-get install -y --no-install-recommends build-essential nodejs golang-go ripgrep patch && rm -rf /var/lib/apt/lists/* && python -m pip install --no-cache-dir pytest
ENV CC=gcc CXX=g++ HOME=/tmp GOPATH=/tmp/go PYTHONDONTWRITEBYTECODE=1
WORKDIR /app
