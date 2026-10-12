from tqdm import tqdm
import logging


class LoggingTqdm(tqdm):
    # from: https://github.com/tqdm/tqdm/issues/313#issuecomment-850698822
    def __init__(
            self,
            *args,
            logger: logging.Logger = None,
            mininterval: float = 300,
            maxinterval: int = 310,
            bar_format: str = '{desc}{percentage:3.0f}% {n_fmt}/{total_fmt} [{elapsed}<{remaining}, ' '{rate_fmt}{'
                              'postfix}]',
            desc: str = 'progress:',
            **kwargs):
        self._logger = logger
        super().__init__(
            *args,
            mininterval=mininterval,
            maxinterval=maxinterval,
            bar_format=bar_format,
            desc=desc,
            **kwargs
        )

    @property
    def logger(self):
        if self._logger is not None:
            return self._logger
        return LOGGER

    def display(self, msg=None, pos=None):
        if not self.n:
            # skip progress bar before having processed anything
            return
        if not msg:
            msg = self.__str__()
        self.logger.info('%s', msg)


LOGGER = logging.getLogger(__name__)
