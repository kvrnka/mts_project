FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt requirements-worker.txt ./
RUN pip install --no-cache-dir -r requirements-worker.txt

COPY model.joblib ./
COPY *.py ./

CMD ["python", "-u", "worker.py"]