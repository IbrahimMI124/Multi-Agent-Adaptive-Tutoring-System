FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY agentic-learning-platform/backend/requirements.txt /tmp/requirements.txt
COPY devops/docker/constraints.txt /tmp/constraints.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt -c /tmp/constraints.txt && pip check && useradd --uid 10001 --create-home app && mkdir /data && chown app:app /data
COPY --chown=app:app agentic-learning-platform/backend/app /app/app
USER 10001
EXPOSE 8001
CMD ["uvicorn", "app.workbench:create_app", "--factory", "--host", "0.0.0.0", "--port", "8001"]
