FROM pypy:3.8-slim
# Debian 11 (bullseye) is end of life: its packages moved to archive.debian.org.
RUN sed -i -e 's|http://deb.debian.org|http://archive.debian.org|g' -e 's|http://security.debian.org|http://archive.debian.org|g' /etc/apt/sources.list
ENV PYTHONIOENCODING utf-8

COPY . /code/

# install gcc to be able to build packages - e.g. required by regex, dateparser, also required for pandas
RUN apt-get update && apt-get install -y build-essential

RUN pip install -c /code/constraints.txt flake8

# requirements
RUN pypy -m ensurepip
RUN pypy -m pip install -c /code/constraints.txt pip wheel
RUN pypy -m pip install -c /code/constraints.txt -r /code/requirements.txt

WORKDIR /code/

CMD ["pypy", "-u", "/code/src/component.py"]