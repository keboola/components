FROM python:3.10-slim AS base
ENV PYTHONIOENCODING utf-8

COPY . /code/

# install gcc to be able to build packages - e.g. required by regex, dateparser, also required for pandas
RUN apt-get update && apt-get install -y build-essential

RUN pip install --upgrade pip

RUN pip install flake8

RUN pip install -r /code/requirements.txt

WORKDIR /code/

# Test tooling (recorded HTTP tests) is installed only here, never in the image that runs in the platform.
FROM base AS test
RUN pip install -r /code/requirements-test.txt
CMD ["/bin/sh", "/code/scripts/build_n_test.sh"]

# The last stage is the default build: the image that is published.
FROM base AS production
CMD ["python", "-u", "/code/src/component.py"]
