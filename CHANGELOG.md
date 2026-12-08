# v0.3.3

Correct structured output packaging; six directories, relative manifest paths, copied local input and MP3 transcription.

# v0.3.1 — Observability

- Added stage and duration diagnostics, frame and PDF progress, detailed frame and page messages, and transcription stage diagnostics.
- Added verbosity regression tests. No frame selection algorithm changes.

# Changelog

## 0.3.0 — Test candidate

- Rename vid2book to utube2doc; retain local and YouTube inputs.
- Reserve -c for configuration; replace threshold options with -d/--difference.
- Use numeric verbosity, unique run directories, typed documented functions and YAML QA.
- Preserve SSIM frame selection and PDF/CSV/PNG/JSON/transcription outputs.
- Manifest key `change` renamed `difference`; no legacy CLI aliases.

## 0.4.0 — Project Jenny
- Optional local Argos translation, preserving source transcript and segment timing.

## 0.5.0 — White background filter
- Optional near-white coverage gate before SSIM, with CSV rejection reasons and manifest counts.

## 0.9.0 — Release candidate
- Package the tested 0.5.0 implementation; version metadata, configuration, documentation, branding, optional translation requirements and expanded regression tests.
- No new processing features. Full contract and platform validation remain open.

## 0.9.1 — Distribution refresh
- Repackage the known-good filter script with version metadata updated; no algorithm changes.

## 1.0.0 — Packaging release
- Preserve the user-tested 0.5.0 script, changing only version metadata.
- Consolidate installation, translation preparation, configuration and QA assets.
- Branding remains provisional; full contract and model licensing review remain open.
