FROM python:3.12-slim
WORKDIR /code
ENV PYTHONDONTWRITEBYTECODE=1
COPY extension_server/requirements.txt extension_server/
COPY cert_pipeline/requirements.txt cert_pipeline/
COPY tests/requirements.txt tests/
RUN python -m pip install --disable-pip-version-check --no-cache-dir --only-binary=:all: -r tests/requirements.txt
COPY extension_server/*.py extension_server/
COPY cert_pipeline/*.py cert_pipeline/
COPY tests/*.py tests/
COPY examples/fcc.csv examples/fcc-correction.csv examples/kc.csv examples/
COPY demo.py LICENSE ./
USER 65532:65532
CMD ["python", "demo.py"]
