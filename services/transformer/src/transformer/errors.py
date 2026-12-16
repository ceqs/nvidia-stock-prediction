class ProcessingError(Exception):
    def __init__(self, code, rejected=0):
        self.code = code
        self.rejected = rejected
        super().__init__(code)


class LockBusy(ProcessingError):
    def __init__(self):
        super().__init__('TRANSFORMER_LOCK_BUSY')
