# regex 2019.11.1 (the released version) has no wheel for this Python, so it needs a compiler. The stretch apt archive
# keys have expired, so compile it in the full python:3.7.2-stretch image (same Python, gcc 6.3 already installed).
FROM python:3.7.2-stretch AS wheels
COPY constraints.txt /constraints.txt
RUN pip wheel --no-deps -c /constraints.txt -w /wheels regex

FROM python:3.7.2-slim
ENV PYTHONIOENCODING utf-8

COPY . /code/
COPY --from=wheels /wheels /wheels
# No apt (see above). constraints.txt pins every library to the released image's versions (CFTL-960).
RUN pip install -c /code/constraints.txt flake8
RUN pip install -c /code/constraints.txt --find-links /wheels -r /code/requirements.txt
WORKDIR /code/

CMD ["python", "-u", "/code/src/component.py"]
