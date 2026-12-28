# hirsel.ai/playout

Plays one stream of fixed-duration audio packets in order. It holds packets that
arrive early, waits for late ones, and replaces lost ones through a codec the
caller supplies as plain functions. It does no networking, authentication,
muting or mixing.

- `playout.new` reserves space for `window` packets of at
  most `packet_bytes`.
- `playout.admit` copies in one packet the caller has already accepted. Give it
  the arrival time from a clock that never goes back. It does not allocate.
- `playout.play` writes the next frame, or returns `None` when none is ready.
  Every sequence position plays once and advances the decoder once. Call it
  while the stream is quiet too, so that the wait for a missing packet can end.
- `playout.reset`, or a frame with a higher epoch, drops everything held. The
  decoder is reset before the next frame, and older epochs are refused.

Extend wrapping wire counters before admission. Keep `sequence` and `time`
in the same epoch for the whole stream. Reserve the last u64 sequence number
for the end of the stream. Use one monotonic nanosecond clock for arrivals
and calls to `play`.

| Field | Meaning |
| --- | --- |
| `epoch` | Raise it when the listener should stop hearing the old stream. |
| `sequence` | Counts packets sent. A gap is loss. |
| `arrival_ns` | When this packet arrived at the receiver. |
| `time` | Counts samples per channel. A jump without a sequence gap is a pause. |
| `start` | The first packet after a pause. Its arrival does not count as jitter. |
| `silence` | The packet arrived and has nothing to hear. It is still decoded. |

Give each stream its own decoder and a reusable output buffer of exactly
`4 * config.format.channels * config.frame_samples` bytes. Each successful
`play` returning a frame fills the buffer with interleaved little-endian f32.
For example, 20 ms at 48 kHz mono is 960 samples, or 3840 bytes. The buffer
starts at offset zero. Hand ready PCM to the mixer after decoding.

The codec declares `max_steps` in primitive codec operations per callback.
A position takes at most one reset, one decode or recovery attempt, and one
concealment if the attempt left decoder state untouched. `recovery_samples`
limits how far back a recovery attempt can reach. Neither bound measures CPU
time. See the [Opus adapter](../voip.hirsel) for a complete caller.

`Played.source` distinguishes the results. `Silence` is a packet that arrived.
`Recovered` is lost audio rebuilt from a later packet that was already held.
`Attempted` advanced the decoder, but the codec could not say whether the packet
held the lost audio. `Concealed` is a guess from the audio before it.

The wait for a missing packet follows the measured arrival variation, between
`min_wait_ns` and `max_wait_ns`. `playout.held` returns the number of frame
positions waiting from the next position through the highest admitted packet,
including missing positions between them, so callers can compute queued playout
delay directly.

Setting `Config.target` to `Some(Target(depth, window_ns))` lets the queue
return to `depth` queued frames after a delivery stall without resetting the
decoder. It tracks the smallest post-play depth over each `window_ns` window and
skips at most that standing surplus of sender-marked `silence` frames (never
speech, missing positions, or `start` frames), at most one skipped frame per
`play` call so per-call work stays bounded. Each skipped silent frame is decoded
into the caller buffer and overwritten by the next ready frame, so every
position still advances the decoder once. Skipping never drops below `depth` or
`wait_ns` rounded up to whole frames, and does not affect drift estimation. Leave
`target` as `None` to keep fixed one-for-one playout.

`stats` reports forward clock drift in ppm, reordered admissions, late arrivals,
missing packets, recovery attempts skipped for lack of time, positions skipped
on rejoin (`skipped`) and silent frames skipped for target depth
(`skipped_silence`). A late packet can refer to an already counted missing
position. Avoid adding those counts together.

## Scheduling a producer

Use `play` for untimed draining. For live output call `play_until` from the
decoder worker with a fresh monotonic timestamp and a `Budget`. Set
`deadline_ns` to the latest acceptable completion time and `recovery_ns` to
the caller's bound for inspection, recovery and possible fallback. A covering
packet must be present already. An attempt can start when the whole bound
fits, including an exact fit. The library cannot interrupt a slow callback.

Use `play_due` once per scheduled position on an active fixed-cadence stream.
After startup it commits concealment even without a following packet. Stop
calling it when the sender pauses. For an explicit discontinuity after a
stall, `rejoin` abandons the backlog and resets the decoder before playing
the newest held packet. It returns the number of skipped positions.

For clock correction call `pace` once per decoded buffer. Supply a separate
destination with room for at least `ceil(1.12 * frame_samples)` sample frames
and a correction limit in ppm. Use the returned count when publishing PCM.
The estimate compares at least one second of media with forward arrivals
and ignores reordered packets. Positive drift stretches playback. Linear
interpolation keeps both endpoints, carries fractional samples between calls
and changes pitch slightly. Only the producer does this work.

The [workload commands](../bench/README.md) exercise both clock directions,
burst loss and a separate mixer with one or six talkers.

For offline Opus replay, [opus_playout](../opus_playout/README.md) supplies
the four callbacks using the native decoder. Keep live traffic on the
contained codec. The queue itself has no codec dependency.

```sh
hirsel test playout --all --locked
```
