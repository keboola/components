FROM python:3.6.3-alpine3.6
# constraints.txt pins every library to the released versions.
COPY constraints.txt /tmp/constraints.txt
RUN pip3 install --no-cache-dir -c /tmp/constraints.txt pytest flake8 \
	&& pip3 install --no-cache-dir -c /tmp/constraints.txt https://github.com/keboola/python-docker-application/archive/2.0.1.zip

WORKDIR /code

# Initialize the tree runner
COPY . /code/

# Run the application
CMD python3 -u ./src/main.py --data=/data
