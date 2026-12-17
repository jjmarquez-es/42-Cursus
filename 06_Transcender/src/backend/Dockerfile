# Usar una imagen oficial de Python ligera basada en Debian
FROM python:3.11-slim-trixie

# Evitar que Python escriba archivos .pyc y forzar la salida estándar (logs)
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# Crear y establecer el directorio de trabajo
WORKDIR /app

# Instalar dependencias del sistema necesarias (psycopg2 y libmagic para validación de archivos)
RUN apt-get update && apt-get upgrade -y && apt-get install -y --no-install-recommends \
    gcc \
    libpq-dev \
    postgresql-client \
    libmagic1 \
	libgl1 \
	libglib2.0-0 \
	poppler-utils \
    && rm -rf /var/lib/apt/lists/*

# Copiar el archivo de requerimientos e instalar dependencias
COPY requirements.txt .
# Actualizar herramientas y sus dependencias incluidas (CVE en wheel y jaraco.context).
# Mantener setuptools 80 conserva pkg_resources para dependencias antiguas de OCR.
RUN python -m pip install --no-cache-dir --upgrade \
    "setuptools>=80.10.2,<81" "wheel>=0.46.2" \
    && python -m pip install --no-cache-dir -r requirements.txt

# Copiar el resto del código del backend
COPY . .

# Exponer el puerto interno de la API
EXPOSE 8000

# Comando para arrancar el servidor Uvicorn (sin --reload en producción)
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
