import logging
import os
from dataclasses import dataclass
from urllib.parse import urlparse, urlunparse

from keboola.component.exceptions import UserException

from subprocess_runner import SubprocessRunner

PIP_REPOSITORIES_KEY = "pip_repositories"


@dataclass
class PipRepository:
    url: str
    add_trusted_host: bool = False
    credentials: str | None = None

    @property
    def host(self) -> str:
        """host[:port] without credentials; IPv6 hosts keep their brackets."""
        return urlparse(self.url).netloc.rpartition("@")[2]

    @property
    def index_url(self) -> str:
        """The URL with the credentials inserted, as Python Transformation builds it for pip.conf."""
        if not self.credentials:
            return self.url
        return urlunparse(urlparse(self.url)._replace(netloc=f"{self.credentials}@{self.host}"))


def _is_valid_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        parsed.port  # raises ValueError for a port that is not a number
    except ValueError:
        return False
    return bool(parsed.hostname)


def _parse_repositories(raw, source: str) -> list[PipRepository]:
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise UserException(f'Invalid "{PIP_REPOSITORIES_KEY}" in {source}: expected a list of repositories.')
    repositories = []
    for item in raw:
        url = item.get("url") if isinstance(item, dict) else None
        if not isinstance(url, str) or not _is_valid_url(url):
            raise UserException(f'Invalid "{PIP_REPOSITORIES_KEY}" in {source}: every repository needs a valid "url".')
        repositories.append(
            PipRepository(
                url=url,
                add_trusted_host=bool(item.get("add_trusted_host", False)),
                credentials=item.get("#credentials") or None,
            )
        )
    return repositories


def get_pip_repositories(parameters: dict, image_parameters: dict) -> list[PipRepository]:
    """Same sources and order as Python Transformation: configuration parameters first, then image parameters."""
    return [
        *_parse_repositories((parameters or {}).get(PIP_REPOSITORIES_KEY), "the configuration parameters"),
        *_parse_repositories((image_parameters or {}).get(PIP_REPOSITORIES_KEY), "the image parameters"),
    ]


def uv_index_environment(repositories: list[PipRepository]) -> dict[str, str]:
    """
    Map the repositories to uv settings: the first one replaces PyPI as the default index, the others are extra
    indexes. uv ignores pip.conf, so the environment is the only way to reach every uv call, including those
    that start the user script.
    """
    if not repositories:
        return {}
    env = {
        "UV_DEFAULT_INDEX": repositories[0].index_url,
        # Python 3.12-3.14 are installed in the image; with a mirror the job may have no internet access
        "UV_PYTHON_DOWNLOADS": "never",
    }
    if len(repositories) > 1:
        env["UV_INDEX"] = " ".join(repository.index_url for repository in repositories[1:])
    insecure_hosts = [repository.host for repository in repositories if repository.add_trusted_host]
    if insecure_hosts:
        env["UV_INSECURE_HOST"] = " ".join(insecure_hosts)
    return env


def configure_package_index(parameters: dict, image_parameters: dict) -> None:
    """Set the uv index environment for this process and every uv subprocess. Without repositories, do nothing."""
    repositories = get_pip_repositories(parameters, image_parameters)
    if not repositories:
        return
    for repository in repositories:
        if repository.credentials:
            SubprocessRunner.add_secret(repository.credentials)
    os.environ.update(uv_index_environment(repositories))
    logging.info(
        "Installing Python packages from the configured package index: %s",
        ", ".join(repository.host for repository in repositories),
    )
