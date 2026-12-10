# Webmasters motion film

Engine isolated for a 20-second, 4:5 film using the original assets in `frontend/public/webmasters`.

## Creative direction

Kinetic technology editorial, without copy or added logos. Two source videos alternate as the moving environment in four five-second movements. Original flyers are treated as physical print objects: hero entrances, depth-stacked orbit passes, staggered card clusters and a final ensemble burst. Motion uses smooth acceleration, scale, rotation, layered shadows, image-plane drift, scan lines, light slits and restrained edge-lens/RGB split, inspired by the supplied warped carousel reference without embedding its component UI.

An original procedural electronic score is synthesised per render: 94 BPM sub pulse, modal digital arpeggio, metallic partials, filtered noise sweeps, micro-clicks, three sub impacts and a final riser. Audio is peak-limited and encoded to AAC.

## Architecture decision

1. Browser capture / React motion: fast iteration but less deterministic frame pacing, GPU variance and capture behaviour.
2. Dedicated Three.js/Remotion renderer: strongest for true 3D scenes, but adds runtime and dependency complexity when the source footage and artwork are planar.
3. **Python + OpenCV + FFmpeg (chosen):** deterministic frame clock, explicit compositing and transforms, direct reuse of source files, procedural audio in the same render, and standard MP4 delivery. Smallest reliable operational surface for this composition.

The existing Three.js archive renderer and `scripts/render_neural_intro.py` were left untouched.

## Requirements and execution

Python 3.10+, numpy, opencv-python, scipy, FFmpeg (libx264 + AAC) and ffprobe.

```bash
python -m pip install numpy opencv-python scipy pytest
python scripts/render_webmasters_film.py \
  --assets frontend/public/webmasters \
  --out output/webmasters-motion-20s-4x5.mp4 \
  --manifest output/webmasters-motion-20s-4x5.json
```

Defaults: 1080x1350, 30 fps, exactly 20s, H.264 High Profile CRF 16, AAC 256 kbps at 48kHz. A final ffprobe check validates both streams, exact resolution and duration. SHA-256 is recorded in the manifest.

## Tests

```bash
python -m py_compile scripts/render_webmasters_film.py
pytest -q tests/test_webmasters_renderer.py
```

Tests cover 4:5 geometry, easing, clipped alpha compositing, the two mandatory plates, and exclusion of the stray `test` marker.

## Asset inventory discrepancy

The current `main` tree contains two MP4 files and **nine** JPEG flyers. The other entry is a 7-byte plain-text file named `test`, and is excluded. No tenth image is fabricated; the engine automatically discovers another JPEG when one is committed to the source folder.

The renderer and tests are isolated. No existing archive files, assets, or main-branch code are modified.
