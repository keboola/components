# regex==2019.11.1 has no wheel for Python 3.7: built in the full image, which has a compiler and the same Debian.
FROM python:3.7.2 AS wheels
RUN pip wheel --no-deps -w /wheels regex==2019.11.1

FROM python:3.7.2-slim
ENV PYTHONIOENCODING utf-8

COPY . /code/

# No apt: the Debian 9 stretch archive keys have expired. constraints.txt pins every library to the released
# image's versions; only regex needs a compiler (above).
RUN pip install -c /code/constraints.txt pip
COPY --from=wheels /wheels /wheels
RUN pip install /wheels/*.whl
RUN pip install -c /code/constraints.txt flake8

RUN pip install -c /code/constraints.txt -r /code/requirements.txt

WORKDIR /code/


CMD ["python", "-u", "/code/src/component.py"]
