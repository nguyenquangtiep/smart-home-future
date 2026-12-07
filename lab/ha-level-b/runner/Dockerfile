# Lab-only test runner. Built from the repository root so the image contains the real Smart Home
# Future package and its dependencies (pinned by the project's own ranges). The tests directory is
# mounted read-only at run time; no credential is ever copied into the image.
ARG BASE_IMAGE
FROM ${BASE_IMAGE}

WORKDIR /build
COPY pyproject.toml README.md ./
COPY src ./src
RUN pip install --no-cache-dir . "pytest>=8.2" \
    && useradd --create-home --uid 10001 runner
USER runner
