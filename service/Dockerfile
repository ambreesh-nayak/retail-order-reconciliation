FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 LAB_BIND_HOST=0.0.0.0
WORKDIR /app
COPY requirements.txt ./
RUN python -m pip install --no-cache-dir --upgrade pip==26.2     && python -m pip install --no-cache-dir -r requirements.txt
COPY app.py lab.json schema.sql ./
USER 10001:10001
EXPOSE 8081
CMD ["python","app.py"]
