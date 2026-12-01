FROM python:3.8.6-slim
# Debian 10 (buster) is end of life: its packages moved to archive.debian.org. (CFTL-1041 CI probe, never merged)
RUN sed -i -e 's|http://deb.debian.org|http://archive.debian.org|g' -e 's|http://security.debian.org|http://archive.debian.org|g' /etc/apt/sources.list
ENV PYTHONIOENCODING utf-8

COPY /src /code/src/
COPY /tests /code/tests/
COPY /scripts /code/scripts/
COPY requirements.txt /code/requirements.txt
COPY flake8.cfg /code/flake8.cfg
COPY deploy.sh /code/deploy.sh

# install gcc to be able to build packages - e.g. required by regex, dateparser, also required for pandas
RUN apt-get update && apt-get install -y build-essential
RUN apt-get install -y git

RUN pip install flake8

RUN pip install -r /code/requirements.txt

WORKDIR /code/


CMD ["python", "-u", "/code/src/component.py"]
