# These older project revisions depend on Python 3.8. The controller runs separately.
FROM python:3.8.20-slim-bookworm
WORKDIR /opt/bench
COPY requirements.txt .
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY probe.py .
ENV PYTHONDONTWRITEBYTECODE=1 PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONHASHSEED=0 TZ=UTC HOME=/tmp
USER 65534:65534
WORKDIR /tmp
ENTRYPOINT ["python", "-B", "/opt/bench/probe.py"]
