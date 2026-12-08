# TechPilot AI — Daily Shorts Production Engine

Generates one English-language, United States-focused YouTube Short package each day.

## Channel promise and topic rules
- AI-first creative technology: AI-made games and playable worlds, 2D/3D characters and animation, AI-assisted robots/vehicles/spacecraft concepts, useful apps, prototypes, inventions, and projects that help people.
- Practical AI tools, software and automation are included when they directly help create or build something.
- Research-led priorities: AI agents/agentic coding, AI-built apps and games, new model capabilities with real demos, creative 3D/animation, robotics concepts, and useful human-benefit projects.
- Research examples are used to understand audience-interest patterns, never copied; view counts are not treated as a promise of future performance.
- Avoid routine Excel/spreadsheet/office tutorials, generic productivity filler, fabricated statistics, guaranteed-income claims, and unsupported product capabilities.
- American English and US examples; time-sensitive product claims must be verified or qualified.

## Production engine
- Daily topic selection combines focused US AI research feeds, the channel's all-time no-repeat history, and available channel analytics.
- Scene-by-scene visual planning from the actual narration transcript.
- Pixabay moving footage searched per scene; candidate frames are checked against the spoken scene with Gemini Vision when available.
- If Gemini Vision quota is unavailable, Pixabay metadata matching is explicitly labelled as a fallback.
- Licensed Wikimedia Commons images are the next visual source and are animated with camera motion.
- Original motion graphics are the final fallback and are limited by the workflow quality gate.
- Word-synced kinetic captions, animated hook, scene transitions, cinematic crop/color grade, topic-seeded original music, transition/impact SFX, voice mastering, thumbnail, and source/quality reports.
- The workflow rejects incomplete or excessively graphic-only edits.

## Publishing model
- Videos are generated automatically by GitHub Actions.
- YouTube uploads are manual. Review the video and upload it yourself in YouTube Studio.
- No YouTube Data API upload, OAuth client ID, client secret, or refresh token is required.
- Analytics are reviewed manually in YouTube Studio; private analytics are not fetched.

## GitHub secrets
- GEMINI_API_KEY — required for script generation, Zuri narration and optional frame-level visual matching.
- PIXABAY_API_KEY — the existing optional secret enables moving video footage. Do not create a duplicate secret if it is already configured.

## Schedule
Daily at 02:00 UTC (08:00 Bangladesh time). You can also start it manually from GitHub Actions.

## Output
Download the TechPilot-AI-YouTube-Upload-Package artifact from a successful workflow run. It contains the finished vertical video, thumbnail, SEO details, captions, narration, research notes, scene sources, and review reports.

## Important limits
- GitHub Actions, Gemini and Pixabay free-tier availability/quotas are controlled by their providers.
- Automated quality and monetization checks are preflight checks, not a guarantee of human-perceived quality, views, copyright clearance, or YouTube Partner Program approval.
- Review the finished MP4 before uploading.
