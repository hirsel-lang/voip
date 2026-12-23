# hirsel.ai/voip

A bounded 48 kHz audio pipeline for one fixed-duration Opus stream. It accepts
interleaved little-endian float32 PCM and produces SRTP datagrams. The receiver
authenticates datagrams, handles replay and reordering, and writes PCM into a
caller-owned frame buffer. The application supplies the transport, monotonic
time, SRTP sessions, and negotiated stream parameters.

- `voip.sender` configures bitrate, expected loss, in-band FEC and DRED.
  `voip.send` encodes one PCM frame and returns one SRTP datagram.
- `voip.receiver` configures decoder complexity, FEC, DRED and the reorder
  window. `voip.receive` admits a datagram and `voip.play` returns the next
  ready frame and its RTP timestamp, or `None` if no frame is ready. Poll while
  the stream is quiet so pending gaps can expire. Pace the returned PCM using
  the frame duration and the playback device.
- `capture.open` opens a Miniaudio capture device. `capture.pull` stages short
  reads and delivers one complete PCM frame. An application can supply its own
  frame source simply by calling `voip.send` with that source's PCM.

Both ends use the same SSRC, payload type, initial SRTP index, RTP timestamp,
channel layout, and frame duration for each stream. Use a fresh SRTP session
and the negotiated, direction-specific key material. The receive timestamp
must advance by one frame per packet. RTP timestamps and sequence numbers
wrap normally. Set decoder complexity to 6 for LACE or 7 for NoLACE on
wideband SILK, as defined by libopus.

[`hirsel.ai/playout`](playout/README.md) holds packets, waits for late ones and
decides what each missing frame is replaced with. It knows nothing about RTP,
SRTP or Opus, so a caller with its own transport can use it directly.
`Silence` marks a packet that arrived without audio, which is not loss.

The reorder wait follows measured interarrival variation and stays between
the configured minimum and maximum. Choose a window of 1–128 sequence
positions and a maximum protected datagram size. The receive path holds at
most one window of packets, including those ready to play. It
rejects oversized or out-of-window datagrams and applies backpressure while a
batch is ready. Keep a datagram if it may need to be retried after `Drain` or
`Window`. An unsupported sequence jump can require a new stream. A lost
frame is recovered using DRED when the following packet covers it, then
in-band FEC for a single-frame lookback, then PLC. Libopus may perform PLC
inside the FEC call if the packet has no FEC.

The DTX law passes encoded silence and speech through SRTP with monotonic
arrival times. A separate simulation replays seeded loss bursts, reordering,
stragglers and stalls. It checks that every frame plays once, in order, within
the configured waits. The capture and duplex playout law uses Miniaudio's
null backend, so it needs no audio hardware. On Linux, running the laws requires the PipeWire client library.

```sh
hirsel test . --all --locked --grant Clock \
  --grant Foreign=hirsel.ai/opus_dnn@1/opus_dnn/Opus \
  --grant Foreign=hirsel.ai/miniaudio@1/miniaudio/Audio
```

On Apple Silicon only the `playout` laws run, and CI runs them there. `voip`, and
the laws of `opus_playout`, are Linux only for now: they use Opus packages that
ship Contained WebAssembly modules, which Hirsel does not support on
`aarch64-apple-darwin` yet.
