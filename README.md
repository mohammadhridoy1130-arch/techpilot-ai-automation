# TechPilot AI — Free Manual-Publishing Production

This repository generates one English-language, US-focused YouTube Short package each day.

## Publishing model
- Videos are generated automatically by GitHub Actions.
- **YouTube uploads are manual.** Review the video and upload it yourself in YouTube Studio.
- The workflow does not call the YouTube Data API and does not need YouTube OAuth Client ID, Client Secret, or Refresh Token secrets.
- YouTube Analytics is a manual-review report only. Private channel analytics are not fetched.

## Required secret
- `GEMINI_API_KEY` — used for script and narration generation.

## Schedule
The daily workflow is scheduled for 02:00 UTC (08:00 Bangladesh time). You can also start it manually from GitHub Actions.

## Output
Download the `TechPilot-AI-YouTube-Upload-Package` artifact from a successful workflow run. It contains the finished vertical video, thumbnail, captions, narration, metadata, research notes, and review reports.

This project uses a free-first approach. GitHub Actions and Gemini free-tier availability/quotas are subject to their providers' limits; no paid service is intentionally required.
