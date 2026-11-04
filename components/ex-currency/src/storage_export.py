"""Exports one Storage table to a local CSV with bounded memory.

The Storage API is called with `requests`; the exported slices are streamed from S3 one at a time with botocore.
The full Storage client (kbcstorage) is not used on purpose: it imports the AWS, Azure and GCP SDKs and downloads
slices in parallel threads, which does not fit the app's 100 MB memory limit. The source projects of this app live
on AWS stacks only, so only the S3 download is implemented.
"""

import logging
import os
import time

import botocore.session
import requests
from botocore.config import Config
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

logger = logging.getLogger(__name__)

CHUNK_SIZE = 1024 * 1024
TIMEOUT = (10, 120)


class TableNotFound(Exception):
    pass


class StorageExporter:
    def __init__(self, storage_url: str, token: str):
        self._base_url = storage_url.rstrip("/") + "/v2/storage"
        self._session = requests.Session()
        retry = Retry(total=5, backoff_factor=1, status_forcelist=(500, 502, 503, 504), allowed_methods=("GET",))
        self._session.mount("https://", HTTPAdapter(max_retries=retry))
        self._session.headers["X-StorageApi-Token"] = token

    def export_table(self, table_id: str, out_dir: str) -> str:
        """Writes `<out_dir>/<table name>`: a quoted header row, then the exported rows as Storage returns them."""
        table = self._get(f"/tables/{table_id}")
        # uncompressed, the same option set 1.1.1 used: Storage caches exports per option set, and a gzip export of
        # the same snapshot can list its slices in another order, which would reorder the rows
        job = self._post(f"/tables/{table_id}/export-async", data={"gzip": 0})
        job = self._wait_for_job(job["id"])
        file_info = self._get(f"/files/{job['results']['file']['id']}", params={"federationToken": "true"})

        destination = os.path.join(out_dir, table["name"])
        with open(destination, "wb") as out_file:
            out_file.write((",".join(f'"{column}"' for column in table["columns"]) + "\n").encode("utf-8"))
            self._download(file_info, out_file)
        return destination

    def _download(self, file_info: dict, out_file) -> None:
        if file_info.get("provider") != "aws":
            raise RuntimeError(f"Unsupported file storage provider of the export: {file_info.get('provider')}")
        credentials = file_info["credentials"]
        s3 = botocore.session.get_session().create_client(
            "s3",
            region_name=file_info["region"],
            aws_access_key_id=credentials["AccessKeyId"],
            aws_secret_access_key=credentials["SecretAccessKey"],
            aws_session_token=credentials["SessionToken"],
            config=Config(max_pool_connections=1, retries={"max_attempts": 5, "mode": "standard"}),
        )
        bucket = file_info["s3Path"]["bucket"]
        if file_info["isSliced"]:
            # the manifest URL is presigned: no Storage token goes to S3
            manifest = requests.get(file_info["url"], timeout=TIMEOUT)
            manifest.raise_for_status()
            # entries are s3://<bucket>/<key>, written in manifest order like the PHP and Python Storage clients do
            keys = [entry["url"].split("/", 3)[3] for entry in manifest.json()["entries"]]
        else:
            keys = [file_info["s3Path"]["key"]]
        for key in keys:
            body = s3.get_object(Bucket=bucket, Key=key)["Body"]
            for chunk in body.iter_chunks(CHUNK_SIZE):
                out_file.write(chunk)

    def _wait_for_job(self, job_id) -> dict:
        retries = 1
        while True:
            job = self._get(f"/jobs/{job_id}")
            if job["status"] == "success":
                return job
            if job["status"] == "error":
                raise RuntimeError(f"Storage export job {job_id} failed: {job['error']['message']}")
            retries += 1
            time.sleep(min(2**retries, 20))

    def _get(self, path: str, params: dict | None = None) -> dict:
        response = self._session.get(self._base_url + path, params=params, timeout=TIMEOUT)
        if response.status_code == 404 and path.startswith("/tables/"):
            raise TableNotFound(path)
        response.raise_for_status()
        return response.json()

    def _post(self, path: str, data: dict) -> dict:
        response = self._session.post(self._base_url + path, data=data, timeout=TIMEOUT)
        if response.status_code == 404:
            raise TableNotFound(path)
        response.raise_for_status()
        return response.json()
