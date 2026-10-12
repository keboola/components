import logging
import glob
import os

from keboola.component.base import ComponentBase
from keboola.component.exceptions import UserException

from decompress import Decompressor
from configuration import Configuration


class Component(ComponentBase):
    """
    Extends base class for general Python components. Initializes the CommonInterface
    and performs configuration validation.

    For easier debugging the data folder is picked up by default from `../data` path,
    relative to working directory.

    If `debug` parameter is present in the `config.json`, the default logger is set to verbose DEBUG mode.
    """

    def __init__(self):
        super().__init__()
        self.params = Configuration(**self.configuration.parameters)
        self.graceful: bool = self.params.graceful
        self.compression_type: str = self.params.compression_type
        self.zlib_window_size: int = self.params.zlib_window_size
        self.password: str = self.params.password_7z
        self.remove_ext: bool = self.params.remove_extension
        self.extract_to_folder: bool = self.params.extract_to_folder

    def run(self) -> None:
        """
        Main execution code
        """
        logging.info("Extraction starting.")

        d = Decompressor(
            password=self.password,
            graceful=self.graceful,
            zlib_window_size=self.zlib_window_size
        )
        try:
            for file in self._get_in_files():
                file_out_path = self._get_out_path(file, self.extract_to_folder, self.remove_ext)

                if file.lower().endswith(".manifest"):
                    continue

                d.run_decompressor(file, file_out_path, self.compression_type)
        finally:
            # Unregistering formats is here for easier tests writing.
            d.unregister_formats()

        logging.info("Extraction done.")

    def _get_in_files(self) -> list[str]:
        files = glob.glob(os.path.join(self.files_in_path, "**/*"), recursive=True)
        return [f for f in files if not os.path.isdir(f)]

    def _get_out_path(self, filepath: str, extract_to_folder: bool, remove_ext: bool) -> str:
        relative_dir = os.path.dirname(filepath).replace(self.files_in_path, "").lstrip("/").lstrip("\\")
        filename = os.path.basename(filepath)
        out_path = os.path.join(self.files_out_path, relative_dir)

        if extract_to_folder is True:
            if remove_ext:
                filename = filename.split(".")[0]
            out_path = os.path.join(self.files_out_path, relative_dir, filename)

        return out_path


"""
        Main entrypoint
"""
if __name__ == "__main__":
    try:
        comp = Component()
        # this triggers the run method by default and is controlled by the configuration.action parameter
        comp.execute_action()
    except UserException as exc:
        logging.exception(exc)
        exit(1)
    except Exception as exc:
        logging.exception(exc)
        exit(2)
