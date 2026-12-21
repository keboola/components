FROM python:3.7.2-slim
ENV PYTHONIOENCODING utf-8

COPY . /code/

# No apt: the Debian 9 stretch archive keys have expired. constraints.txt pins every library to the released
# image's versions; all of them install without a compiler.
RUN pip install -c /code/constraints.txt pip
RUN pip install -c /code/constraints.txt flake8

RUN pip install -c /code/constraints.txt -r /code/requirements.txt

WORKDIR /code/


CMD ["python", "-u", "/code/src/component.py"]
