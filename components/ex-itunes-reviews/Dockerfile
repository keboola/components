# The old base image is gone; it was built on this one. constraints.txt pins every library to the released versions.
FROM python:3.7.3

COPY . /code/
# COPY /data/ /data/

RUN pip install -c /code/constraints.txt flake8
RUN pip install -c /code/constraints.txt -r /code/requirements.txt

# CODE FOLDERS
WORKDIR /code/

# RUN THE MAIN PYTHON SCRIPT
CMD ["python", "-u", "/code/src/component.py"]