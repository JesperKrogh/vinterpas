# Render environment for the exercise animations (make animations).
# Pinned so the MP4s come out the same on every machine.
FROM python:3.13.1-slim-bookworm
RUN apt-get update \
 && apt-get install -y --no-install-recommends ffmpeg libcairo2 \
 && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir cairosvg==2.7.1
WORKDIR /repo
