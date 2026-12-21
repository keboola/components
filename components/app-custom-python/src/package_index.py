import ipaddress
import logging
import os
from dataclasses import dataclass
from urllib.parse import unquote, urlparse

from keboola.component.exceptions import UserException

from subprocess_runner import SubprocessRunner

PIP_REPOSITORIES_KEY = "pip_repositories"
DEFAULT_PORTS = {"http": 80, "https": 443}


@dataclass
class PipRepository:
    url: str
    add_trusted_host: bool = False
    credentials: str | None = None

    @property
    def host(self) -> str:
        """host[:port] as written in the URL. Used in the log only."""
        return urlparse(self.url).netloc

    @property
    def trusted_host(self) -> str:
        """host[:port] the way uv matches UV_INSECURE_HOST: lowercase host, no default port."""
        parsed = urlparse(self.url)
        port = parsed.port
        if port is None or port == DEFAULT_PORTS.get(parsed.scheme.lower()):
            return parsed.hostname
        return f"{parsed.hostname}:{port}"

    @property
    def username(self) -> str:
        # Python Transformation puts the value into the URL and pip percent-decodes it, so decode it the same way
        return unquote((self.credentials or "").partition(":")[0])

    @property
    def password(self) -> str:
        return unquote((self.credentials or "").partition(":")[2])


def _is_ip_v6(hostname: str) -> bool:
    try:
        return ipaddress.ip_address(hostname).version == 6
    except ValueError:
        return False


def _is_valid_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        parsed.port  # raises ValueError for a port that is not a number
    except ValueError:
        return False
    return bool(parsed.hostname)


def _split_url_credentials(url: str) -> tuple[str, str | None]:
    """Move user:password out of the URL, so uv never gets a URL with a secret it could print."""
    parsed = urlparse(url)
    userinfo, at, host = parsed.netloc.rpartition("@")
    if not at:
        return url, None
    return parsed._replace(netloc=host).geturl(), userinfo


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
        url, url_credentials = _split_url_credentials(url)
        add_trusted_host = item.get("add_trusted_host", False)
        if not isinstance(add_trusted_host, bool):
            raise UserException(
                f'Invalid "{PIP_REPOSITORIES_KEY}" in {source}: "add_trusted_host" must be true or false.'
            )
        credentials = item.get("#credentials")
        if credentials is not None and not isinstance(credentials, str):
            raise UserException(f'Invalid "{PIP_REPOSITORIES_KEY}" in {source}: "#credentials" must be a string.')
        repository = PipRepository(
            url=url, add_trusted_host=add_trusted_host, credentials=credentials or url_credentials
        )
        if add_trusted_host and _is_ip_v6(urlparse(url).hostname):
            raise UserException(
                f'Invalid "{PIP_REPOSITORIES_KEY}" in {source}: "add_trusted_host" does not work with an IPv6 address. '
                f"Use a host name, or set it to false and give the index a trusted certificate."
            )
        repositories.append(repository)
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
    that start the user script. Each index is named, so its credentials go into UV_INDEX_<NAME>_USERNAME/PASSWORD
    and never into a URL that uv could print or write into uv.lock.
    """
    if not repositories:
        return {}
    named = [(f"keboola-pip-repository-{number}", repository) for number, repository in enumerate(repositories, 1)]
    env = {
        "UV_DEFAULT_INDEX": f"{named[0][0]}={named[0][1].url}",
        # Python 3.12-3.14 are installed in the image; with a mirror the job may have no internet access
        "UV_PYTHON_DOWNLOADS": "never",
    }
    if len(named) > 1:
        env["UV_INDEX"] = " ".join(f"{name}={repository.url}" for name, repository in named[1:])
    for name, repository in named:
        if repository.credentials:
            env_name = name.upper().replace("-", "_")
            env[f"UV_INDEX_{env_name}_USERNAME"] = repository.username
            if repository.password:
                env[f"UV_INDEX_{env_name}_PASSWORD"] = repository.password
    insecure_hosts = [repository.trusted_host for repository in repositories if repository.add_trusted_host]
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
            if repository.password:
                SubprocessRunner.add_secret(repository.password)
    os.environ.update(uv_index_environment(repositories))
    logging.info(
        "Installing Python packages from the configured package index: %s",
        ", ".join(repository.host for repository in repositories),
    )
