from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
AIR_QUALITY_SCRIPT = ROOT / "simulation" / "air_quality" / "simulate_air_quality.py"
NOISE_SCRIPT = ROOT / "simulation" / "noise" / "simulate_noise.py"
VIBRATION_SCRIPT = ROOT / "simulation" / "vibration" / "simulate_vibration.py"


def build_command(
    script: Path,
    args: argparse.Namespace,
    startup_delay_seconds: float,
) -> list[str]:
    command = [
        sys.executable,
        str(script),
        "--limit",
        str(args.limit),
        "--random-state",
        str(args.random_state),
        "--startup-delay-seconds",
        str(startup_delay_seconds),
        "--mqtt-timeout-seconds",
        str(args.mqtt_timeout_seconds),
        "--mqtt-qos",
        str(args.mqtt_qos),
    ]

    if args.dry_run:
        command.append("--dry-run")
    if not args.stop_on_publish_error:
        command.append("--continue-on-publish-error")
    if args.deterministic:
        command.append("--deterministic")
    if args.interval_seconds is not None:
        command.extend(["--interval-seconds", str(args.interval_seconds)])

    return command


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Runs the ML simulation for air, noise and vibration using secrets/devices.json."
        )
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=0,
        help="Number of cycles per sensor. 0 means run indefinitely.",
    )
    parser.add_argument(
        "--interval-seconds",
        type=float,
        default=None,
        help="Overrides the interval of all simulators.",
    )
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--random-state", type=int, default=42)
    parser.add_argument("--deterministic", action="store_true")
    parser.add_argument(
        "--mqtt-timeout-seconds",
        type=float,
        default=10.0,
        help="Timeout for MQTT connect/publish before failing with a clear error.",
    )
    parser.add_argument(
        "--mqtt-qos",
        type=int,
        choices=(0, 1),
        default=0,
        help="MQTT QoS. Use 0 for high-frequency simulated telemetry.",
    )
    parser.add_argument(
        "--stop-on-publish-error",
        action="store_true",
        help="Stops all simulators if an MQTT publish fails.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    commands = [
        build_command(AIR_QUALITY_SCRIPT, args, startup_delay_seconds=0.0),
        build_command(NOISE_SCRIPT, args, startup_delay_seconds=1.0),
        build_command(VIBRATION_SCRIPT, args, startup_delay_seconds=2.0),
    ]
    processes = []

    try:
        for command in commands:
            print("[START] " + " ".join(command), flush=True)
            processes.append(subprocess.Popen(command, cwd=ROOT))

        running = set(processes)
        while running:
            for process in list(running):
                code = process.poll()
                if code is None:
                    continue
                running.remove(process)
                if code != 0:
                    print(
                        f"[ERROR] Simulator exited with code {code}. "
                        "Stopping the other processes...",
                        flush=True,
                    )
                    for other in running:
                        if other.poll() is None:
                            other.terminate()
                    for other in running:
                        if other.poll() is None:
                            other.wait(timeout=10)
                    raise SystemExit(code)
            time.sleep(0.2)
    except KeyboardInterrupt:
        print("\n[STOP] Stopping simulators...", flush=True)
        for process in processes:
            if process.poll() is None:
                process.terminate()
        for process in processes:
            if process.poll() is None:
                process.wait(timeout=10)
        raise SystemExit(130)


if __name__ == "__main__":
    main()
