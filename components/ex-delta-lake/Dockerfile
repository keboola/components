FROM python:3.11-slim
ENV PYTHONIOENCODING utf-8

# install gcc to be able to build packages - e.g. required by regex, dateparser, also required for pandas
RUN apt-get update && apt-get install -y build-essential
RUN pip install flake8

COPY requirements.txt /code/requirements.txt
RUN pip install -r /code/requirements.txt

# Some stacks have no internet access, so DuckDB must not download extensions at runtime. Installed with the
# pinned duckdb from requirements.txt, so the extension build always matches. The path is DUCKDB_EXTENSION_DIR
# in src/component.py; tests/test_duckdb_extensions.py fails when the code needs an extension missing here.
RUN python -c "import duckdb; c = duckdb.connect(config={'extension_directory': '/opt/duckdb/extensions'}); [c.install_extension(e) for e in ('azure', 'delta', 'httpfs')]" \
    && chmod -R a+rX /opt/duckdb

COPY /src /code/src/
COPY /tests /code/tests/
COPY /scripts /code/scripts/
COPY flake8.cfg /code/flake8.cfg
COPY deploy.sh /code/deploy.sh

WORKDIR /code/

CMD ["python", "-u", "/code/src/component.py"]
