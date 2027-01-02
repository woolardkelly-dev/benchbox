FROM python:3-alpine
COPY --from=docker:cli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=docker:cli /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/docker-compose
LABEL org.opencontainers.image.title="BenchBox" \
      org.opencontainers.image.description="Media server stack and dashboard, from Kelly's Workbench" \
      org.opencontainers.image.url="https://kellysworkbench.com/benchbox/"
COPY ckpool /app/ckpool
COPY VERSION benchbox.py dashboard.py dashboard.html manifest.webmanifest icon.svg icon-192.png icon-512.png compose.yml /app/
ENTRYPOINT ["python3", "/app/benchbox.py"]
