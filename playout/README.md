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
`min_wait_ns` and `max_wait_ns`. `play` returns frames as soon as they are in
order, so the caller paces the output. It does not stretch or shorten audio, and
it does not fill an output that runs dry while no later packet has arrived.

```sh
hirsel test playout --all --locked \
  --grant Foreign=hirsel.ai/opus_dnn@1/opus_dnn/Opus
```
