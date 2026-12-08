FROM python:3.8.6-slim
# Debian 10 (buster) is end of life: its packages moved to archive.debian.org.
RUN sed -i -e 's|http://deb.debian.org|http://archive.debian.org|g' -e 's|http://security.debian.org|http://archive.debian.org|g' /etc/apt/sources.list
ENV PYTHONIOENCODING utf-8

COPY . /code/

RUN apt-get update && apt-get install -y build-essential
RUN pip install flake8
RUN pip install --ignore-installed -r /code/requirements.txt

WORKDIR /code/

# RUN THE MAIN PYTHON SCRIPT
CMD ["python3", "-u", "/code/src/main.py"]