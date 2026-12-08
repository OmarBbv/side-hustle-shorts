# side-hustle-shorts

Daily 30-second vertical videos (YouTube Shorts + TikTok) about data-driven side hustles, made entirely in GitHub Actions.

1. `gen_spec.py` runs the matching Apify actor for fresh data and asks Claude for a new script (every number must come from the data or a sourced price fact; otherwise the script is rejected).
2. `audio.py` makes the voiceover (Chatterbox TTS, built-in voice) and a generated music bed.
3. `render.js` renders `template.html` frame by frame with Playwright and encodes with ffmpeg (1080x1920, 30 fps).
4. `upload_buffer.py` schedules the video through the Buffer API.

Secrets: `ANTHROPIC_API_KEY`, `APIFY_TOKEN`, `BUFFER_API_KEY`.
Voiceovers are AI-generated and every description says so. No income guarantees.
