FROM python:3.7.17-slim-bookworm
ENV PYTHONIOENCODING utf-8

COPY . /code/

# install gcc to be able to build packages - e.g. required by regex, dateparser, also required for pandas
RUN apt-get update && apt-get install -y build-essential

RUN pip install flake8==3.8.1 mccabe==0.6.1 pycodestyle==2.6.0 pyflakes==2.2.0 importlib-metadata==1.6.0 zipp==3.1.0

RUN pip install -r /code/requirements.txt

WORKDIR /code/


CMD ["python", "-u", "/code/src/component.py"]
