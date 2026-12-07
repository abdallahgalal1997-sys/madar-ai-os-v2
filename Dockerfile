FROM python:3.12-slim-bookworm

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /opt/madar
RUN apt-get update && apt-get install -y --no-install-recommends tzdata \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd -g 10001 madar && useradd -u 10001 -g madar -M -s /usr/sbin/nologin madar \
    && install -d -m 0700 -o madar -g madar /var/lib/madar /var/lib/madar-backups \
    && install -m 0600 -o madar -g madar /dev/null /var/lib/madar/.initialized \
    && install -m 0600 -o madar -g madar /dev/null /var/lib/madar-backups/.initialized
COPY requirements-push.txt ./requirements-push.txt
COPY requirements-excel.txt ./requirements-excel.txt
RUN --mount=type=secret,id=pip_ca \
    if [ -r /run/secrets/pip_ca ]; then export PIP_CERT=/run/secrets/pip_ca; fi; \
    python -m pip install --no-cache-dir -r requirements-push.txt -r requirements-excel.txt
COPY madar/ ./madar/
COPY web/ ./web/
RUN chmod -R a+rX madar web
USER 10001:10001
EXPOSE 8000
CMD ["python", "-m", "madar.server"]
