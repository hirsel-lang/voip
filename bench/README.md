# Playout workloads

Run with Hirsel on PATH. Use a quiet host for deadlines. From the repository
root, set `PCM` to the local copy of WebRTC's `audio_coding/testfile32kHz.pcm`.
The benchmark checks the whole fixture SHA-256 on stdin before running. A
missing file, wrong digest, empty run or mismatched schedule fails the command.

```sh
PCM=/path/to/testfile32kHz.pcm
hirsel build bench --release --locked -o /tmp/playout-bench
/tmp/playout-bench 0_Pl_0_Drift quick < "$PCM"
/tmp/playout-bench 10_Pl_10_Drift full < "$PCM"
/tmp/playout-bench ppm quick < "$PCM"
/tmp/playout-bench bursts quick < "$PCM"
/tmp/playout-bench dred 6 < "$PCM"
/tmp/playout-bench voice < "$PCM"
/tmp/playout-bench compare < "$PCM"
/tmp/playout-bench all < "$PCM"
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

## Native and contained decoders

`compare` runs six speakers in four arms, pairing `contained-plain` with
`native-plain` and `native-fec` with `contained-fec`. Each arm can also run
individually, for example `/tmp/playout-bench native-fec 6 < "$PCM"`.
The 32 kHz NetEq schedules remain separate. This comparison uses the 48 kHz
voice workload above with the same fixture, 32 kbit/s slots and 80 ms delay.

Both decoders come from [the same Opus revision](https://github.com/hirsel-lang/opus/tree/cd82b876af847c9ebb5d6182d0650bccd61959e7).
The native arm uses [opus_playout](../opus_playout/README.md) and the
contained arm uses `hirsel.ai/opus_native` (libopus 1.5.2). All arms use
the same contained encoder. Before timing, the runner hashes all 120,000
wire bytes per six-speaker arm. It rejects different inputs within a pair
and checks lookahead and output delay across arms. Wake times are measured
independently, so compare late packets and budget skips too.

The runner preallocates PCM buffers and checks each paired `play_due` call
under `bound bytes 0`. Admission is checked `noalloc`. The bound covers
Hirsel playout and decode, including FEC and concealment. It excludes
preparation, immutable publication to the mixer and memory managed inside
foreign code. The native callbacks are also compiler-checked `noalloc`.

A shared Linux i9-13900 release run with a separate in-memory mixer produced
the following results. Each arm ran 250 blocks with 312 samples of codec
lookahead. Every arm saw 14 late packets, zero skipped recovery attempts,
zero deadline misses and zero underruns. This is a sample from a shared
machine with other builds running. It establishes no device latency bound.

| Decoder | Mode | Process CPU per 5 s | Max producer block | Explicit PLC | FEC attempted |
|---|---|---:|---:|---:|---:|
| Contained | Plain | 122.8 ms | 0.449 ms | 3,300 speaker-ms | 0 |
| Native | Plain | 204.7 ms | 0.955 ms | 3,300 speaker-ms | 0 |
| Contained | FEC | 129.5 ms | 0.487 ms | 1,840 speaker-ms | 1,460 speaker-ms |
| Native | FEC | 227.2 ms | 1.055 ms | 1,840 speaker-ms | 1,460 speaker-ms |
