FROM python:3.13-slim

WORKDIR /app

# 先安装依赖，利用 Docker 构建缓存加快后续重新构建速度
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制后端与前端代码，并确保 videos 目录存在
COPY main.py .
COPY static ./static
RUN mkdir -p /app/videos

EXPOSE 8000

CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
