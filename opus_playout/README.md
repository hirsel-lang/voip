# hirsel.ai/opus_playout

This package connects the [native Opus decoder](https://github.com/hirsel-lang/opus/tree/cd82b876af847c9ebb5d6182d0650bccd61959e7/opus)
to [playout](../playout/README.md) for offline work. The native decoder runs
in the caller's address space. Keep the contained codec on live traffic.
The voip receiver and its DRED path still use the contained implementation.

## Preparing a stream

Give each speaker a separate decoder and queue. For 48 kHz mono with 20 ms
packets and in-band FEC, prepare the state before starting the producer.

```hirsel
let mut decoder = result.unwrap(opus_playout.new(Mono, 960, true))
let callbacks = opus_playout.codec(decoder)
let mut pcm: Bytes = list.new()
list.fill(mut pcm, 3840, 0)
```

Use the same channel count and frame duration in the queue. The decoder
accepts mono or stereo, with 120 to 5,760 samples per channel in multiples
of 120. It holds its own history, scratch space and temporary sample buffer.
Only preparation allocates. The callbacks write interleaved little-endian
f32 into the exact caller buffer and have no foreign or device grants.

The caller authenticates and admits packets, extends wrapping counters,
records monotonic arrival times and owns mute and epoch changes. For an
offline replay, feed the accepted payload to `playout.admit` and call
`playout.play_due` on the producer at the active stream cadence. Supply a
fresh clock reading and a recovery budget for each speaker. Publish only
ready samples to the mixer. Raise the epoch when old queued audio and
predictor history must be discarded.

Pass one-byte DTX through decode. A gap can use FEC from the next packet
if it has arrived in time. `Attempted` includes the decoder's internal PLC
when no repair data was present. A malformed packet or a duration mismatch
uses concealment once. This adapter does not read DRED.

See the [decoder comparison](../bench/README.md#native-and-contained-decoders)
and [callback laws](laws.hirsel) for complete examples.
