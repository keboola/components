FROM python:3.7.17-slim-bookworm
ENV PYTHONIOENCODING utf-8

COPY . /code/

# install gcc to be able to build packages - e.g. required by regex, dateparser, also required for pandas
RUN apt-get update && apt-get install -y build-essential

RUN pip install pip==22.3.1

RUN pip install flake8==5.0.4 mccabe==0.7.0 pycodestyle==2.9.1 pyflakes==2.5.0 importlib-metadata==4.2.0 zipp==3.11.0 typing_extensions==4.4.0

RUN pip install -r /code/requirements.txt

WORKDIR /code/


CMD ["python", "-u", "/code/src/component.py"]
