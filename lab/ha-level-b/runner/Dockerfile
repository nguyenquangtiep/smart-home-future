# Lab-only test runner. It holds the smoke-test dependencies and the repository is mounted read-only
# at run time, so the image never contains project code, credentials or the HA token.
ARG BASE_IMAGE
FROM ${BASE_IMAGE}

RUN pip install --no-cache-dir "websockets>=17.0,<18" "pytest>=8.2" \
    && useradd --create-home --uid 10001 runner
USER runner
