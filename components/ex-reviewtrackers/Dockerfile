FROM python:3.12.4-slim-bookworm
ENV PYTHONIOENCODING utf-8

COPY . /code/

RUN pip install -c /code/constraints.txt flake8

RUN pip install -c /code/constraints.txt -r /code/requirements.txt



WORKDIR /code/


# Execution
CMD ["python", "-u", "/code/src/component.py"]
#CMD python3 /code/src/component.py
