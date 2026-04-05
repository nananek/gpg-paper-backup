FROM python:3.12-slim

RUN pip install --no-cache-dir reportlab qrcode pillow

WORKDIR /work
COPY gpg-paper-backup.py .

ENTRYPOINT ["python", "gpg-paper-backup.py"]
