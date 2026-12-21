# The old base image is gone; it was built on this one. constraints.txt pins every library to the released versions.
FROM python:3.7.2

COPY . /code/
RUN pip install -c /code/constraints.txt flake8
RUN pip install -c /code/constraints.txt https://github.com/keboola/python-docker-application/archive/2.1.0.zip
RUN pip install -c /code/constraints.txt https://bitbucket.org/kds_consulting_team/keboola-python-util-lib/get/0.2.0.zip#egg=kbc
WORKDIR /code/


CMD ["python", "-u", "/code/main.py"]
