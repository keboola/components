FROM python:3.12.15-slim-trixie
ENV PYTHONIOENCODING=utf-8

COPY . /code/

# install gcc to be able to build packages - e.g. required by regex, dateparser, also required for pandas
RUN apt-get update && apt-get install -y curl

RUN pip install -c /code/constraints.txt flake8

RUN pip install -c /code/constraints.txt -r /code/requirements.txt

WORKDIR /code/


CMD ["python", "-u", "/code/src/component.py"]
