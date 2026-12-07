# The old base image is gone; it was built on this one. constraints.txt pins every library to the released versions.
FROM python:3.7.3

COPY . /code/

RUN pip install -c /code/constraints.txt flake8

RUN pip install -c /code/constraints.txt -r /code/requirements.txt

WORKDIR /code/

CMD ["python", "-u", "/code/src/main.py"]
