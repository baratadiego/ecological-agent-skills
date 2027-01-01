# ecological-agent-skills DevContainer
# Full R + Python geospatial environment
# SPDX-License-Identifier: GPL-3.0-or-later

FROM rocker/geospatial:4

LABEL maintainer="Francisco Diego Barros Barata"
LABEL description="ecological-agent-skills: R 4+ + Python 3.11+ + geospatial stack"

# ── System dependencies ──────────────────────────────────────────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-venv python3-pip python3-dev \
    libgdal-dev libgeos-dev libproj-dev libudunits2-dev \
    git curl jq nodejs npm \
    && rm -rf /var/lib/apt/lists/*

# ── Python virtual environment ───────────────────────────────────────────────
ENV VIRTUAL_ENV=/opt/venv
RUN python3 -m venv $VIRTUAL_ENV
ENV PATH="$VIRTUAL_ENV/bin:$PATH"

# ── Python dependencies ──────────────────────────────────────────────────────
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /tmp/requirements.txt && \
    pip install --no-cache-dir pytest pytest-cov

# ── R packages (CRAN) ───────────────────────────────────────────────────────
RUN install2.r --error --skipinstalled \
    terra sf units dplyr ggplot2 patchwork scales readr yaml janitor \
    jsonlite knitr rmarkdown \
    MASS glmmTMB pwr vegan unmarked \
    gbm randomForest maxnet ENMeval blockCV dismo \
    rgbif rinat auk robis rredlist CoordinateCleaner \
    testthat

# ── Workspace ────────────────────────────────────────────────────────────────
WORKDIR /workspace
ENV PYTHONPATH="/workspace/skills"
ENV R_LIBS_USER="/usr/local/lib/R/site-library"
ENV OMP_NUM_THREADS=4
