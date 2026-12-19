# Dispatch queue

The executor pool watches this directory. Write one contract per file named `<item-name>.md` carrying all five fields (`FILES:`, `ACCEPT:`, `CONSTRAINTS:`, `MODEL:`, `VERIFY:`).

Before dispatching a retry, check `executor_history.json`: never re-dispatch a refuted `dead_end` approach while the target file's `file_sha256` is unchanged.

This file is the only one that belongs here permanently.
