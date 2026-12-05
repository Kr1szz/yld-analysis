# Reproducible environment for the whole repository (rainfall, sentinel2, pipeline, plugin tests).
# The rasterio / pyogrio / pyproj wheels bundle GDAL and PROJ, so a slim Python image is enough.
#   docker build -t yld-analysis .
#   docker run --rm -v "$PWD:/work" yld-analysis python -m pytest -q                 # offline tests
#   docker run --rm -v "$PWD:/work" -w /work/sentinel2 yld-analysis \
#       python scripts/run_all.py --aoi sringeri --step all --use-manifest             # replay recorded scenes
FROM python:3.14-slim-bookworm

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 MPLBACKEND=Agg PIP_NO_CACHE_DIR=1
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/yld
COPY sentinel2/requirements.lock sentinel2/requirements.lock
COPY pipeline/requirements.lock pipeline/requirements.lock
RUN python -m pip install -r sentinel2/requirements.lock -r pipeline/requirements.lock

WORKDIR /work
CMD ["python", "-m", "pytest", "-q"]
