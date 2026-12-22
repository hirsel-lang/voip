# Playout workloads

Run on Linux with Python 3 and Hirsel on PATH, or set `HIRSEL` to the compiler.
Use a quiet host for deadlines. From the repository root, set `PCM` to the
local copy of WebRTC's `audio_coding/testfile32kHz.pcm`. The runner checks
the whole file before building a release executable. A missing file, wrong
digest, empty run or mismatched schedule fails the command.

```sh
PCM=/path/to/testfile32kHz.pcm
python3 bench/run.py "$PCM" 0_Pl_0_Drift quick
python3 bench/run.py "$PCM" 10_Pl_10_Drift full
python3 bench/run.py "$PCM" ppm quick
python3 bench/run.py "$PCM" bursts quick
python3 bench/run.py "$PCM" dred 6
python3 bench/run.py "$PCM" voice
python3 bench/run.py "$PCM" all
```

The [source fixture](https://storage.googleapis.com/chromium-webrtc-resources/7e391aede4d688dea3d4f07651672e961ceec466)
has SHA256 `6f4061c17d9037d284cb5eaec9697d2fb28ce179658fc32ac19bfeca25489f8b`.
Keep it outside this repository.

## NetEq schedules

Both named cases accept `quick` (100,000 ms) and `full` (10,000,000 ms).
The input loops over the first ten seconds of 32 kHz mono PCM. Each
60 ms packet carries 1,920 big-endian L16 samples. At each 10 ms tick,
insert all packets due, then pull 320 samples. The stress case uses 66 ms
packet spacing followed by 54 ms spacing. The generator switches sign
after the halfway pull, retaining the already scheduled header. It drops
16-bit wire sequence numbers congruent to 1 modulo 10, including after
rollover. The harness independently checks pull, packet and drop counts
and the header at which the generator changes sign.

These are Hirsel playout times for the WebRTC workloads. To obtain stock
NetEq results separately, run the unmodified WebRTC performance tests at
[3710345e71](https://github.com/webrtc-mirror/webrtc/tree/3710345e71ad3a7c1f4ed4efef152fd4fc24869a/modules/audio_coding/neteq)
on the same host and input with matching lengths. See the [BSD notice](webrtc/LICENSE)
and [patent grant](webrtc/PATENTS) for the ported schedule and audio loop.

The timed loop includes L16 packing, admission, decoding, clock correction
and pulls. The first packet is prepared before timing. A missing L16 packet
plays as silence. `concealed` counts those packets. `starved_samples` counts
zero-filled output when no packet is ready. The simulation stops at the last
pull without draining the tail. `ppm` separately exercises +100 then −100 ppm
with precise arrival times. `bursts` loses runs of two to five packets.

## Voice

`voice` runs `plain`, `fec`, `neural` and `dred` with one and six speakers.
Each can also run individually with `1` or `6`. Each speaker uses a different
offset into the same loop, resampled to mono 48 kHz. Pre-encode 250 packets of
20 ms per speaker. Each simulated wire slot is exactly 80 bytes including one
length byte and zero padding, or 32 kbit/s before any network headers. The
variable Opus payload size is reported separately. DTX is enabled. Plain Opus
uses decoder complexity zero. FEC adds a 10% loss estimate and in-band FEC.
Both neural arms use complexity seven and a 10% loss estimate. Only the DRED
arm requests ten units of redundancy.

All modes replay the same schedule with jitter, isolated losses, bursts,
reordering and late packets. Admission uses actual monotonic wake times.
At 60 ms the decoder worker has 14 ms to publish dated PCM. It reserves
10 ms for a recovery attempt including fallback. A separate mixer wakes
6 ms before the 80 ms output deadline and consumes only the matching block.
Even and odd publications use separate slots so that a late wake can still
read the previous block. A missing block plays as silence.
The runner checks codec lookahead and playout delay across the matrix.

Each JSON line reports process CPU time between the two worker barriers,
including the mixer and excluding encoding and scoring. Producer wall times
include the work from starting decode through publication. `decode_*` stops
before publication. The three failure counts distinguish late publication,
a missing mix input and late rendering. The worker's Linux scheduler wait
counter can be zero when scheduler accounting is disabled.

Multiply `concealed`, `recovered` and `attempted` by 20 for speaker-ms.
Only a successful DRED decode counts as recovered. In-band FEC can return
PLC with the same status, so its attempts remain separate. `snr_mdb` is
the mix signal-to-noise ratio in thousandths of a dB against the source sum
aligned by codec lookahead. It is a waveform comparison. Perceptual scores,
listening and physical device latency require separate measurements.
