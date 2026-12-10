# Webmasters motion film

Isolated 20-second, 4:5 film renderer using the original repository assets in `frontend/public/webmasters`.

## Creative direction

A kinetic technology editorial film without added copy or logos. Two original MP4 plates alternate through four five-second movements. The nine available flyers are treated as physical print objects: hero entrances, depth-stacked orbit passes, staggered card clusters and a final ensemble burst. Smooth acceleration, scale, rotation, layered shadows, subtle image-plane drift, scan lines, light slits and restrained edge-lens/RGB split translate the supplied warp-carousel motion reference into a film composition, without embedding its component UI.

An original electronic score is synthesised at render time: 94 BPM sub pulse, modal digital arpeggio, metallic partials, filtered noise sweeps, micro-clicks, three sub impacts and a short final riser. The master is peak-limited and encoded as AAC.

## Architecture decision

1. Browser capture / React: fast iteration, but frame pacing, GPU variance and capture behaviour reduce deterministic export reliability.
2. New Three.js / Remotion renderer: best for a fully 3D scene, but adds runtime and dependency complexity for footage and artwork that are fundamentally planar.
3. **Python + OpenCV + FFmpeg (selected):** deterministic frame clock, explicit compositing and transforms, direct use of original files, procedural soundtrack in the same render and standard MP4 delivery. It is the smallest dependable production surface for this specific art direction.

The existing Three.js archive renderer and `scripts/render_neural_intro.py` remain untouched.

## Requirements and render

Python 3.10+, numpy, opencv-python, scipy, FFmpeg with libx264 and AAC, and ffprobe.

```bash
python -m pip install numpy opencv-python scipy pytest
python scripts/render_webmasters_film.py \
  --assets frontend/public/webmasters \
  --out output/webmasters-motion-20s-4x5.mp4 \
  --manifest output/webmasters-motion-20s-4x5.json
```

Default output: 1080x1350, 30 fps, exactly 20 seconds, H.264 High Profile CRF 16, AAC 256 kbps at 48 kHz. ffprobe validates duration, dimensions and streams; a SHA-256 manifest is emitted.

## Tests

```bash
python -m py_compile scripts/render_webmasters_film.py
pytest -q tests/test_webmasters_renderer.py
```

The focused tests cover 4:5 geometry, easing, alpha-compositing clipping, required background files, ignoring the stray `test` marker, flyer RGBA surface geometry, lens-warp output integrity and exact 20-second procedural-audio duration.

## Asset inventory discrepancy

The current `main` tree contains the two specified MP4 files and **nine** JPEG flyers. The remaining entry is a 7-byte plain-text file called `test`, so it is excluded. No tenth design is fabricated. Discovery will automatically include a tenth JPEG when one is committed into the asset folder.

This work is isolated on `feat/webmasters-motion-film-2026`; no original artwork or `main` files are modified.
