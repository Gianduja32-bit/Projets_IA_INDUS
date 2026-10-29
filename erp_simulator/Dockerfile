# Simulateur ERP du cours : système EXTERNE qui alimente PostgreSQL et MongoDB.
# Il n'appartient pas à l'application livraison_express_lite.
FROM python:3.13-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY *.py ./
RUN useradd --system --uid 10002 --no-create-home --shell /usr/sbin/nologin erp
USER erp
CMD ["python", "erp_simulator.py"]
