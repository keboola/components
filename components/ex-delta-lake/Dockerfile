FROM python:3.11-slim
ENV PYTHONIOENCODING utf-8

# install gcc to be able to build packages - e.g. required by regex, dateparser, also required for pandas
RUN apt-get update && apt-get install -y build-essential
RUN pip install flake8

COPY requirements.txt requirements-duckdb-1.3.txt /code/
RUN pip install -r /code/requirements.txt

# The option "DuckDB Version" selects the DuckDB a configuration runs on. One process loads one DuckDB, so the
# second version has its own environment: it sees all the packages above and only replaces duckdb.
RUN python -m venv --system-site-packages /opt/duckdb-1.3 \
    && /opt/duckdb-1.3/bin/pip install --no-cache-dir --ignore-installed -r /code/requirements-duckdb-1.3.txt

# Some stacks have no internet access, so DuckDB must not download extensions at runtime. Each interpreter installs
# the build for its own duckdb (DuckDB keeps them in one folder per version). init_connection() loads every
# extension of the running version; tests/test_duckdb_extensions.py fails when one the code needs is missing.
RUN for py in python /opt/duckdb-1.3/bin/python; do \
        $py -c "import duckdb; c = duckdb.connect(config={'extension_directory': '/opt/duckdb/extensions'}); [c.install_extension(e) for e in ('azure', 'delta', 'httpfs')]" || exit 1; \
    done \
    && chmod -R a+rX /opt/duckdb

COPY /src /code/src/
COPY /tests /code/tests/
COPY /scripts /code/scripts/
COPY flake8.cfg /code/flake8.cfg
COPY deploy.sh /code/deploy.sh

WORKDIR /code/

CMD ["python", "-u", "/code/src/component.py"]
