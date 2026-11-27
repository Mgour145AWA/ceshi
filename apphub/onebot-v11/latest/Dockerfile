# ---------- 阶段一：构建 ----------
FROM python:3.12-slim AS builder

WORKDIR /build
RUN pip install --no-cache-dir --upgrade pip

COPY requirements.txt .
# 安装到独立前缀，便于运行时精简复制
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ---------- 阶段二：运行 ----------
FROM python:3.12-slim AS runtime

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app
# 从构建阶段仅拷贝已安装的依赖，减小镜像体积
COPY --from=builder /install /usr/local
COPY app ./app
COPY config ./config

# 以非 root 用户运行
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && mkdir -p /app/data \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 3000

# 健康检查：仅判进程/HTTP 层，不代表 QQ 协议层在线（见 README 分层判据）
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:3000/healthz', timeout=2)" || exit 1

CMD ["python", "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "3000"]
