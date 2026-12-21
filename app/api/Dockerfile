FROM python:3.14.11-slim-trixie@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e

LABEL org.opencontainers.image.source="https://github.com/vsindevops/kubernetes-zero-to-production" \
      org.opencontainers.image.description="Scoreboard API: keeps the score in PostgreSQL" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py .

ARG VERSION=dev
ENV APP_VERSION=$VERSION \
    MATCH_TITLE="IND vs AUS, 1st T20" \
    TEAM_A=IND \
    TEAM_B=AUS

# Run as a normal user, not root.
USER 10001
EXPOSE 8000
CMD ["python", "main.py"]
