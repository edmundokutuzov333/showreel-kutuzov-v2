# Webmasters motion film: timing and art direction

**Format:** 1080 × 1350, 4:5, 30 fps, 20 seconds.

## Motion score

| Time | Movement | Flyer behaviour | Background and sound |
|---|---|---|---|
| 00:00–00:04.4 | Establish visual velocity | Two-poster exchanges, large hero card with offset orbit card; staggered pair changes | Abstract plate, subtle push/crop drift, sub pulse and digital arpeggio build |
| 00:04.4–00:09.6 | First acceleration | Five-card orbit with repeated hero fly-through; offset image order | Graph plate transition through crossfade and light slit; first low impact |
| 00:09.6–00:15.2 | Maximum density | All available flyers enter staggered asymmetric orbit; rapid hero switches | Abstract/graph plate alternation with scan-line motion and transition impacts |
| 00:15.2–00:20.0 | Final assembly and release | Alternating flyer order stacks into a final ensemble burst, then clears | Final riser and sub layer resolve into controlled fade; no end-card typography |

## Layer model

1. Background: original video decoded on the frame clock, scaled to cover the portrait canvas, reframed and graded.
2. Flyer surfaces: original JPEGs are fitted without cropping the artwork, then rotated and scaled on transparent planes with subtle drift, offset shadows and alpha curves.
3. Motion field: low-contrast scan lines, transition light slits, restrained edge-lens squeeze and RGB split inspired by the supplied warp reference.
4. Audio: deterministic procedural score from oscillators, filtered noise, impacts, digital clicks and a final riser.

No added copy, captions, watermarks, logos or external audio.

## Engineering guardrails

- Explicit names for both MP4 plates and deterministic JPEG prefix discovery.
- The non-image `test` marker is excluded.
- Render timestamps derive from frame number divided by frame rate.
- Alpha compositing clips source bounds so flyers may safely move outside the frame.
- ffprobe acceptance requires H.264, AAC, 1080×1350, 30 fps and 20 seconds within 80 ms.
- The current repository tree has nine JPEG flyers, not ten. No tenth design is fabricated.
