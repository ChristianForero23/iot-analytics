from __future__ import annotations

from datetime import datetime, timezone

import pandas as pd


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace(
        "+00:00",
        "Z",
    )


def parse_timestamp(value: object | None = None) -> datetime:
    if value is None:
        return datetime.now(timezone.utc)

    parsed = pd.Timestamp(value)
    if parsed.tzinfo is None:
        parsed = parsed.tz_localize(timezone.utc)
    else:
        parsed = parsed.tz_convert(timezone.utc)
    return parsed.to_pydatetime()


def format_measurement_date(value: object | None = None) -> str:
    return parse_timestamp(value).strftime("%d/%m/%Y")


def format_measurement_time(value: object | None = None) -> str:
    return parse_timestamp(value).strftime("%I:%M:%S %p")

