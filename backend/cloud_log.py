"""One structured log line for Cloud Logging, as the engines write theirs:
Cloud Run reads a JSON line on stdout as a log entry with its `severity`, and
the other fields land in jsonPayload, so they can be filtered, such as
jsonPayload.event="scene_cleaned_again". Nothing about players goes in."""

import json
import sys


def write(severity: str, event: str, message: str, **fields) -> None:
    line = json.dumps({"severity": severity, "event": event, "message": message, **fields}, default=str)
    sys.stdout.write(line + "\n")
    sys.stdout.flush()
