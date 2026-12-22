#!/usr/bin/env python3
"""Build once, verify the input, then run native playout workloads."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
SHA256 = "6f4061c17d9037d284cb5eaec9697d2fb28ce179658fc32ac19bfeca25489f8b"
NETEQ = ("0_Pl_0_Drift", "10_Pl_10_Drift")
VOICE = ("plain", "fec", "neural", "dred")
PAIRED = ("contained-plain", "native-plain", "native-fec", "contained-fec")
PACED = (*VOICE, *PAIRED)


def schedule(mode, length):
    """Independent packet-count check including the already generated header."""
    duration = 100000 if length == "quick" else 10000000
    stress = mode == NETEQ[1]
    first = 66 if stress else 60
    # Slot j arrives at ceil(j * first / 10) pulls. The first header created
    # after halfway still uses the send time calculated before the switch.
    switch = (duration // 2 - 10) // first + 2
    end = duration - 10
    count = switch + 1 + (end - first * switch) // (54 if stress else 60)
    drops = sum(i % 65536 % 10 == 1 for i in range(count)) if stress else 0
    return dict(packets=count, pulls=duration // 10, drops=drops,
                flipped_at=switch if stress else 0)


def read_cpu(pid):
    # Linux MAKE_PROCESS_CPUCLOCK(pid, CPUCLOCK_SCHED) includes the mixer
    # and counts running time only. The worker waits for the acknowledgement.
    return time.clock_gettime_ns((~pid << 3) | 2)


def run(binary, pcm, mode, size):
    with subprocess.Popen([binary, mode, size], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as proc:
        try:
            proc.stdin.write(pcm[:640000])
            proc.stdin.flush()
            extra = {}
            if mode in PAIRED:
                # The worker sends each padded slot before starting its clocks.
                length = 250 * 80 * int(size)
                wire = proc.stdout.read(length)
                if len(wire) != length:
                    raise RuntimeError(f"{mode} incomplete input stream")
                extra["wire_sha256"] = hashlib.sha256(wire).hexdigest()
            if mode in PACED:
                times = []
                queued = []
                for marker in (b"start", b"end"):
                    if proc.stdout.readline().strip() != marker:
                        raise RuntimeError(f"{mode} did not reach {marker!r}")
                    queued.append(int(Path(f"/proc/{proc.pid}/schedstat").read_text().split()[1]))
                    times.append(read_cpu(proc.pid))
                    proc.stdin.write(b"1")
                    proc.stdin.flush()
                extra["worker_runqueue_ns"] = queued[1] - queued[0]
                extra["process_cpu_ns"] = times[1] - times[0]
            line = proc.stdout.readline().decode().strip()
        finally:
            proc.stdin.close()
        if proc.wait() or not line:
            raise RuntimeError(f"{mode} {size} failed or ran no case")
    row = {k: int(v) for k, v in (pair.split("=") for pair in line.split())}
    if mode in NETEQ:
        for key, expected in schedule(mode, size).items():
            if row[key] != expected:
                raise RuntimeError(f"{mode} {key} {row[key]} expected {expected}")
    if mode in PACED:
        if row["blocks"] != 250 or row["speakers"] != int(size):
            raise RuntimeError("incomplete voice run")
        if row["wire_bytes"] != row["blocks"] * 80 * int(size):
            raise RuntimeError("unmatched wire rate")
        if mode == "dred" and not row["recovered"]:
            raise RuntimeError("no DRED recovery exercised")
        if mode in PAIRED:
            if row["decode_funded_bytes"] or not row["concealed"]:
                raise RuntimeError("unexpected allocation or no loss handling")
            if bool(row["attempted"]) != mode.endswith("-fec"):
                raise RuntimeError("unexpected FEC coverage")
            extra["concealed_ms"] = row["concealed"] * 20
            extra["fec_attempt_ms"] = row["attempted"] * 20
    print(json.dumps(dict(mode=mode, size=size, **row, **extra)), flush=True)
    return {**row, **extra}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("fixture", type=Path)
    parser.add_argument("mode", choices=(*NETEQ, "ppm", "bursts", "voice", *PACED, "compare", "all"))
    parser.add_argument("size", nargs="?", choices=("full", "quick", "1", "6"))
    args = parser.parse_args()
    pcm = args.fixture.read_bytes()
    if hashlib.sha256(pcm).hexdigest() != SHA256:
        parser.error(f"testfile32kHz.pcm must have SHA256 {SHA256}")
    if args.mode == "all":
        cases = [(m, size) for size in ("quick", "full") for m in NETEQ]
        cases += [("ppm", "quick"), ("bursts", "quick")]
    elif args.mode in ("voice", "compare"):
        cases = []
    else:
        valid = ("1", "6") if args.mode in PACED else ("quick", "full")
        if args.size not in valid:
            parser.error(f"{args.mode} needs one of {valid}")
        cases = [(args.mode, args.size)]
    if args.mode in ("all", "voice", "compare") and args.size is not None:
        parser.error("matrix takes no size")
    if args.mode in ("all", "voice"):
        cases += [(m, n) for n in ("1", "6") for m in VOICE]
    if args.mode in ("all", "compare"):
        cases += [(m, "6") for m in PAIRED]
    with tempfile.TemporaryDirectory(dir=ROOT) as temp:
        binary = Path(temp) / "playout-bench"
        subprocess.run([os.environ.get("HIRSEL", "hirsel"), "build", "bench",
                        "--release", "--locked", "-o", str(binary.relative_to(ROOT))],
                       cwd=ROOT, check=True, stdout=sys.stderr)
        delays = set()
        streams = {}
        for mode, size in cases:
            row = run(binary, pcm, mode, size)
            if mode in PACED:
                delays.add((row["lookahead"], row["delay_ns"]))
            if mode in PAIRED:
                kind = mode.split("-")[1]
                if streams.setdefault(kind, row["wire_sha256"]) != row["wire_sha256"]:
                    raise RuntimeError(f"codec inputs differ for {kind}")
        if len(delays) > 1:
            raise RuntimeError("unmatched codec lookahead or playout delay")


if __name__ == "__main__":
    main()
