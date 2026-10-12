from dataclasses import dataclass


@dataclass
class Account:
    tenant_id: str = ""
    site_url: str = ""
    library_name: str = ""


@dataclass
class Settings:
    file_path: str
    new_files_only: bool = False
    # Legacy default: when the key is absent from an existing configuration the
    # component keeps recursing into subfolders, exactly as it always has.
    include_subfolders: bool = True


@dataclass
class Destination:
    custom_tag: str = ""
    permanent: bool = False


@dataclass
class Configuration:
    account: Account
    settings: Settings
    destination: Destination
