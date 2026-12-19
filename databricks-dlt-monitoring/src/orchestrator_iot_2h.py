"""Triggers the DLT pipeline every N minutes for a fixed total time, then stops on its own.

Intended to run the pipeline in Triggered mode (not Continuous) with a regular cadence
during a bounded window (e.g. a 2-hour test), without leaving a cluster running 24/7.

A DLT pipeline can only have one update running at a time, so this script
waits for each 'update' to finish (or for the next tick to approach) before triggering the
next one, instead of firing all the triggers at once.

Usage (as a Job's spark_python_task, see resources/orchestrator_job.yml):
    orchestrator_iot_2h.py <pipeline_id> <interval_seconds> <duration_seconds>
"""
import sys
import time

from databricks.sdk import WorkspaceClient

TERMINAL_STATES = {"COMPLETED", "FAILED", "CANCELED"}


def run(pipeline_id: str, interval_seconds: int, duration_seconds: int) -> None:
    w = WorkspaceClient()
    deadline = time.time() + duration_seconds
    tick = 0

    while time.time() < deadline:
        tick += 1
        tick_start = time.time()
        update = w.pipelines.start_update(pipeline_id=pipeline_id)
        print(f"[tick {tick}] update_id={update.update_id} triggered at {time.strftime('%H:%M:%S')}")

        # Wait for it to finish (or for the total time to run out) before considering the
        # next tick, so that queued updates do not pile up on the same pipeline.
        while True:
            state = w.pipelines.get_update(pipeline_id=pipeline_id, update_id=update.update_id).update.state.value
            if state in TERMINAL_STATES:
                print(f"[tick {tick}] update_id={update.update_id} -> {state}")
                break
            if time.time() >= deadline:
                print(f"[tick {tick}] the {duration_seconds}s window ended with the update in state {state}")
                return
            time.sleep(10)

        elapsed = time.time() - tick_start
        sleep_for = interval_seconds - elapsed
        remaining = deadline - time.time()
        if remaining <= 0:
            break
        time.sleep(max(0.0, min(sleep_for, remaining)))

    print(f"{duration_seconds}s window complete. Total ticks triggered: {tick}")


if __name__ == "__main__":
    pipeline_id_arg = sys.argv[1]
    interval_seconds_arg = int(sys.argv[2])
    duration_seconds_arg = int(sys.argv[3])
    run(pipeline_id_arg, interval_seconds_arg, duration_seconds_arg)
