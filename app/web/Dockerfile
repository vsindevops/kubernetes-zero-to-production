# nginx that runs as a normal user (uid 101) and listens on 8080.
FROM nginxinc/nginx-unprivileged:1.30.6-alpine@sha256:f5116ed4606f3eb015dd4a8e28cb9b351476dc0ad4bc6e9f93b19cec130cdf03

LABEL org.opencontainers.image.source="https://github.com/vsindevops/kubernetes-zero-to-production" \
      org.opencontainers.image.description="Scoreboard web: the page, and the door to the API" \
      org.opencontainers.image.licenses="MIT"

COPY default.conf.template /etc/nginx/templates/default.conf.template
COPY index.html /usr/share/nginx/html/index.html

# Where the API is. Override it when the API lives somewhere else.
# No trailing slash: nginx must pass /api/... through unchanged.
ENV API_URL=http://localhost:8000

EXPOSE 8080
