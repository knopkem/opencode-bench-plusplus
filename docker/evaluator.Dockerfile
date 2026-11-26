# syntax=docker/dockerfile:1.4
# Build with ./bench.py build-eval --tests-dir PRIVATE_SUITE_DIR.
# The named `tests` build context deliberately comes from the private evaluator
# repository so the public agent image never contains evaluation sources.
ARG AGENT_IMAGE=opencode-bench-plusplus-agent:latest
FROM ${AGENT_IMAGE}

ARG EVALUATOR_SUITE_VERSION=local
ARG EVALUATOR_SOURCE_REVISION=local
ARG EXPECTED_P0=3
ARG EXPECTED_P1=7
ARG EXPECTED_P2=6

ENV EVALUATOR_SUITE=locker \
    EVALUATOR_SUITE_VERSION=${EVALUATOR_SUITE_VERSION} \
    EVALUATOR_SOURCE_REVISION=${EVALUATOR_SOURCE_REVISION} \
    EXPECTED_P0=${EXPECTED_P0} \
    EXPECTED_P1=${EXPECTED_P1} \
    EXPECTED_P2=${EXPECTED_P2}

LABEL org.opencode-bench.suite="locker" \
      org.opencode-bench.evaluator-suite-version="${EVALUATOR_SUITE_VERSION}" \
      org.opencode-bench.evaluator-source-revision="${EVALUATOR_SOURCE_REVISION}" \
      org.opencode-bench.expected-p0="${EXPECTED_P0}" \
      org.opencode-bench.expected-p1="${EXPECTED_P1}" \
      org.opencode-bench.expected-p2="${EXPECTED_P2}"

COPY --from=tests / /opt/opencode-bench/tests/
RUN python3 -c "import json, os; manifest = {'suite': os.environ['EVALUATOR_SUITE'], 'version': os.environ['EVALUATOR_SUITE_VERSION'], 'source_revision': os.environ['EVALUATOR_SOURCE_REVISION'], 'expected': {'P0': int(os.environ['EXPECTED_P0']), 'P1': int(os.environ['EXPECTED_P1']), 'P2': int(os.environ['EXPECTED_P2'])}}; open('/opt/opencode-bench/evaluator.json', 'w').write(json.dumps(manifest, indent=2) + '\n')"
