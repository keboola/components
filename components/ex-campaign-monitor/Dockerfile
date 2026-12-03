# The old base image is gone; it was built on this one.
FROM python:3.6.4-jessie

COPY . /code/
#COPY /data/ /data/

RUN pip install -c /code/constraints.txt flake8

RUN pip install -c /code/constraints.txt -r /code/requirements.txt

WORKDIR /code/


CMD ["python", "-u", "/code/src/component.py"]
