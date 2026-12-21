# The old base image is gone; it was built on this one.
FROM python:3.6.4-jessie
ENV PYTHONIOENCODING utf-8

COPY . /code/
RUN pip install -c /code/constraints.txt flake8

RUN pip install -c /code/constraints.txt -r /code/requirements.txt

WORKDIR /data/


CMD ["python", "-u", "/code/component.py"]
