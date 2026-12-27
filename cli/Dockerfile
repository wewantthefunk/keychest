FROM python:3.13-slim

WORKDIR /opt/keychest

COPY VERSION .
COPY keychest ./keychest

ENV PYTHONPATH=/opt/keychest
ENV PYTHONUNBUFFERED=1
ENV KEYCHEST_CONFIG=/etc/keychest/.env
ENV KEYCHEST_CLI_VERSION_FILE=/opt/keychest/VERSION

ENTRYPOINT ["python", "-m", "keychest"]
