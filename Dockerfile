FROM python:3.12-slim

# Apply the operating system fixes that are already available, so the scan shows the
# application dependencies rather than base-image packages with a published fix.
RUN apt-get update \
 && apt-get -y upgrade \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /srv

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app/ ./app/

RUN useradd --create-home --uid 10001 inventory
USER inventory

ENV PORT=8000
EXPOSE 8000
CMD ["python", "-m", "app.main"]
