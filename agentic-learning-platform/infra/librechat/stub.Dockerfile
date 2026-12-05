FROM python:3.12-slim
WORKDIR /workspace
COPY backend/requirements.txt /workspace/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt
COPY backend/app /workspace/app
COPY infra/librechat/bridge_proxy.py /workspace/bridge_proxy.py
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
