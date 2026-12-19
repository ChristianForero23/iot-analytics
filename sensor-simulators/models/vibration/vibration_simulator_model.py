from __future__ import annotations

import json
import sys
import types
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge


AXES = ("X", "Y", "Z")


def register_legacy_pickle_aliases() -> None:
    sys.modules.setdefault("Models", types.ModuleType("Models"))
    sys.modules.setdefault("Models.vibration", types.ModuleType("Models.vibration"))
    sys.modules["Models.vibration.vibration_simulator_model"] = sys.modules[__name__]


class VibrationBatchSimulator:
    """Inference simulator for X/Y/Z structural vibration batches.

    Contains only what is needed to load the `.pkl` and generate data.
    Training lives in training/vibration/vibration_simulator_model.py.
    """

    def __init__(
        self,
        model: Ridge,
        feature_columns: list[str],
        residual_covariance: np.ndarray,
        residual_scale: float,
        seed_states: np.ndarray,
        metadata: list[dict[str, str]],
        training_summary: dict[str, object],
        random_state: int = 42,
    ) -> None:
        self.model = model
        self.feature_columns = feature_columns
        self.residual_covariance = residual_covariance
        self.residual_scale = residual_scale
        self.seed_states = seed_states
        self.metadata = metadata
        self.training_summary = training_summary
        self.random_state = random_state

    def save(self, path: str | Path) -> Path:
        output_path = Path(path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, output_path)
        return output_path

    @staticmethod
    def load(path: str | Path) -> "VibrationBatchSimulator":
        register_legacy_pickle_aliases()
        simulator = joblib.load(path)
        if not isinstance(simulator, VibrationBatchSimulator):
            raise TypeError(f"The file {path} does not contain a VibrationBatchSimulator.")
        return simulator

    def _next_log_state(self, previous_log_state: np.ndarray, rng: np.random.Generator) -> np.ndarray:
        predicted = self.model.predict(previous_log_state.reshape(1, -1))[0]
        noise = rng.multivariate_normal(
            np.zeros(len(self.feature_columns)),
            self.residual_covariance,
        )
        next_state = predicted + (noise * self.residual_scale)
        return np.nan_to_num(next_state, nan=0.0, posinf=0.0, neginf=0.0)

    def _state_to_flat_row(self, state: np.ndarray) -> dict[str, float]:
        values = np.clip(np.expm1(state), 0, None)
        return {
            column: round(float(value), 6)
            for column, value in zip(self.feature_columns, values, strict=True)
        }

    def _build_output_record(
        self,
        state: np.ndarray,
        timestamp: pd.Timestamp,
        interval_seconds: float,
        metadata_index: int,
    ) -> dict[str, object]:
        flat_row = self._state_to_flat_row(state)
        metadata = self.metadata[metadata_index % len(self.metadata)]
        axes = self._axes_from_flat_row(flat_row)
        return {
            "timestamp": timestamp.isoformat(timespec="milliseconds"),
            "pointId": metadata["pointId"],
            "sessionId": metadata["sessionId"],
            "sampleIntervalSeconds": float(interval_seconds),
            "axes": axes,
            "axes_json": json.dumps(axes, ensure_ascii=False),
            **flat_row,
        }

    @staticmethod
    def _axes_from_flat_row(flat_row: dict[str, float]) -> list[dict[str, float | str]]:
        axes = []
        for axis in AXES:
            prefix = axis.lower()
            axes.append(
                {
                    "axis": axis,
                    "vmax": flat_row[f"{prefix}_vmax_mm_s"],
                    "peakToPeak": flat_row[f"{prefix}_peak_to_peak_mm_s"],
                    "frequency": flat_row[f"{prefix}_frequency_hz"],
                    "rms": flat_row[f"{prefix}_rms_mm_s"],
                    "vectorPeak": flat_row[f"{prefix}_vector_peak_mm_s"],
                }
            )
        return axes

    def generate(
        self,
        n: int = 1000,
        interval_seconds: float = 3.5,
        start: str | pd.Timestamp = "2026-01-01T00:00:00",
        random_state: int | None = None,
        seed_index: int | None = None,
        stochastic: bool = True,
    ) -> pd.DataFrame:
        if n <= 0:
            raise ValueError("n must be greater than 0.")
        if interval_seconds <= 0:
            raise ValueError("interval_seconds must be greater than 0.")

        rng = np.random.default_rng(self.random_state if random_state is None else random_state)
        if seed_index is None:
            seed_index = int(rng.integers(0, len(self.seed_states)))
        seed_index = seed_index % len(self.seed_states)

        state = self.seed_states[seed_index].copy()
        timestamps = pd.Timestamp(start) + pd.to_timedelta(
            np.arange(n) * float(interval_seconds),
            unit="s",
        )

        rows = []
        for index in range(n):
            if index > 0:
                if stochastic:
                    state = self._next_log_state(state, rng)
                else:
                    state = self.model.predict(state.reshape(1, -1))[0]

            rows.append(
                self._build_output_record(
                    state=state,
                    timestamp=timestamps[index],
                    interval_seconds=interval_seconds,
                    metadata_index=seed_index + index,
                )
            )

        return pd.DataFrame(rows)

    def stream(
        self,
        interval_seconds: float = 3.5,
        start: str | pd.Timestamp = "2026-01-01T00:00:00",
        random_state: int | None = None,
        seed_index: int | None = None,
        stochastic: bool = True,
    ):
        """Yield one synthetic reading at a time while preserving autoregressive state."""
        if interval_seconds <= 0:
            raise ValueError("interval_seconds must be greater than 0.")

        rng = np.random.default_rng(self.random_state if random_state is None else random_state)
        if seed_index is None:
            seed_index = int(rng.integers(0, len(self.seed_states)))
        seed_index = seed_index % len(self.seed_states)

        state = self.seed_states[seed_index].copy()
        timestamp = pd.Timestamp(start)
        index = 0

        while True:
            if index > 0:
                if stochastic:
                    state = self._next_log_state(state, rng)
                else:
                    state = self.model.predict(state.reshape(1, -1))[0]

            yield self._build_output_record(
                state=state,
                timestamp=timestamp,
                interval_seconds=interval_seconds,
                metadata_index=seed_index + index,
            )

            timestamp = timestamp + pd.to_timedelta(float(interval_seconds), unit="s")
            index += 1

    @staticmethod
    def export_jsonl(data: pd.DataFrame, path: str | Path) -> Path:
        output_path = Path(path)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with output_path.open("w", encoding="utf-8") as file:
            for record in data.to_dict("records"):
                record = dict(record)
                record.pop("axes_json", None)
                file.write(json.dumps(record, ensure_ascii=False) + "\n")
        return output_path
