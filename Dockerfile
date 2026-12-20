FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATABASE_URL=sqlite:////data/cadence.sqlite3 HF_HOME=/data/models CADENCE_JOB_DB=/data/jobs.sqlite3
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 cadence && mkdir /data && chown cadence /data
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt
COPY interviewer ./interviewer
COPY question_model.py ./
USER cadence
EXPOSE 8100
HEALTHCHECK --interval=30s --timeout=10s --start-period=45s CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8100/health',timeout=8)"
CMD ["python", "-m", "uvicorn", "interviewer.api:app", "--host", "0.0.0.0", "--port", "8100"]
