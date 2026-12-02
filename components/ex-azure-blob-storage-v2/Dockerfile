# kbcstorage comes from a fork commit and computes its version with setuptools_scm, which needs git, and the newest
# setuptools_scm does not run on Python 3.7. Build its wheel here, with the version of the released image (CFTL-960).
FROM python:3.7.2-slim AS kbcstorage
ARG KBCSTORAGE_COMMIT=0f16fa30cb93e6dc99b16e983c139f9c3abee67e
RUN pip install pip==22.2.2 setuptools_scm==5.0.2 \
    && SETUPTOOLS_SCM_PRETEND_VERSION=0.4.2.dev11+g0f16fa3 pip wheel --no-deps --no-build-isolation -w /wheels \
       https://github.com/davidesner/sapi-python-client/archive/${KBCSTORAGE_COMMIT}.zip

FROM python:3.7.2-slim
ENV PYTHONIOENCODING utf-8

COPY . /code/
COPY --from=kbcstorage /wheels /wheels

# No apt: the Debian 9 stretch archive keys have expired. constraints.txt pins every library to the released
# image's versions; all of them install from wheels without a compiler (CFTL-960).
RUN pip install -c /code/constraints.txt pip

RUN pip install -c /code/constraints.txt flake8

RUN pip install -c /code/constraints.txt --find-links /wheels -r /code/requirements.txt

WORKDIR /code/


CMD ["python", "-u", "/code/src/component.py"]
