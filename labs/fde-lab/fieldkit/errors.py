"""One error type for "the environment or the arguments are wrong". It always means exit code 2."""


class UsageError(Exception):
    """Bad arguments, a missing file or an unknown name. The command could not tell, so it exits 2."""
