# utube2doc

![utube2doc — Turn video into knowledge](assets/logo.png)

**Turn video into knowledge.** Convert local videos and YouTube presentations into searchable companion transcripts and compact visual PDF references. Processing uses local computer vision, optional Whisper transcription and optional Argos translation. Version 1.0.0.

## Getting started

Python 3.11 recommended. Install FFmpeg for audio extraction and YouTube merging; ensure `ffmpeg` is on PATH. 

+ On macOS: `brew install ffmpeg`;
+ Ubuntu/Debian: `sudo apt install ffmpeg`;
+ Windows: `winget install Gyan.FFmpeg` (reopen terminal afterwards).

NOTE: Windows installation is not yet validated.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python bin/utube2doc.py --version
python bin/utube2doc.py --help
```

On Windows use `py -3.11 -m venv .venv` and `.venv\Scripts\Activate.ps1` in PowerShell; use `python` thereafter.

### Optional transcription

```bash
python -m pip install -r requirements-transcript.txt
```

Whisper downloads its selected model on first use. FFmpeg is required.

### Optional translation (Project Jenny)

```bash
python -m pip install -r requirements-translation.txt
argospm update
argospm install translate-en_ja
```

This installs transcription dependencies too. Install the relevant Argos model for other language pairs; availability and model licensing vary. Model setup requires internet access; translation runs locally afterwards. `-T` implies `-t`; explicit source sets Whisper language. `auto` detects source via Whisper. Original transcripts are preserved. Translation is machine-generated and may contain errors.

## Examples

```bash
python bin/utube2doc.py -i presentation.mp4 -v 3
python bin/utube2doc.py -u "YOUTUBE_URL" -s 9 -d 6 -w 60 -v 9
python bin/utube2doc.py -u "YOUTUBE_URL" -s 9 -d 6 -w 60 -t -m base -v 9
python bin/utube2doc.py -u "YOUTUBE_URL" -s 9 -d 6 -w 60 -o /var/tmp/output123 -T en ja -m base -v 9
```

Use videos you have permission to download and process. YouTube availability and download restrictions may change. PDF pages are images, not OCR text.

## Options

| Option | Purpose | Default |
|---|---|---|
| `-i / --input` | Local video | — |
| `-u / --url` | YouTube URL (alternative to input) | — |
| `-s / --snapshot` | Sample interval in seconds | 9 |
| `-d / --difference` | SSIM difference threshold, 0–100 | 9 |
| `-w / --white-background` | Minimum near-white coverage, 0–100 | 0 (disabled) |
| `-t / --transcript` | Extract MP3 and transcribe | off |
| `-m / --model` | Whisper model | base |
| `-l / --language` | Whisper language | auto |
| `-T / --translate` | Source and target language codes | off |
| `-o / --output` | Parent directory for unique run | system temporary location |
| `-v / --verbosity` | Console detail 0–9 | 0 |
| `-c / --config` | Configuration file | etc/config.cfg |
| `-f / --format` | Documentation format | automatic |
| `--explain [function or all]` | Source documentation | — |
| `--validate FILE` | Execute trusted YAML QA contract | — |
| `--version`, `--help` | Version and usage | — |

Configuration precedence: defaults, selected configuration, explicit CLI. `white_pixel_minimum = 240` defines the minimum value of each color channel for a near-white pixel. Persistent logging defaults to 9. Recommended white-slide settings: `-s 9 -d 6 -w 60`; these are examples, not changed defaults.

## Pipeline

Video → sampled frames → white coverage gate → SSIM against last retained frame → PNG/PDF/CSV/JSON. Optional video → MP3 → Whisper → original TXT/SRT/JSON → Argos → translated TXT/SRT/JSON. Rejected frames never update the SSIM reference. White filtering can miss dark slides or retain white walls; sampling can miss brief slides. If no frames qualify the run fails explicitly.

## Output

```text
<run>/
  mp4/presentation.mp4       # local input retains its extension
  mp3/presentation.mp3       # optional
  png/presentation.*.png
  pdf/presentation.pdf
  txt/presentation.txt       # optional
  txt/presentation.srt
  txt/presentation.en-ja.txt # optional
  txt/presentation.en-ja.srt
  log/utube2doc.log.*
  log/presentation.csv
  log/presentation.json
  log/transcript.json
  log/transcript.en-ja.json
```

## Validation

```bash
python -m pip install -r requirements-dev.txt
python -m pytest -q
python bin/utube2doc.py --validate etc/pycontract.yml
python bin/utube2doc.py --explain all -f markdown > SCRIPT.md
```

Run validation from the repository root. Only execute trusted QA YAML (it contains executable commands). 

See [validation](validation/README.md), [technical reference](SCRIPT.md) and [engineering contract](pythoncontract.md). 
Version 1.0.0 is a packaging release; full contract certification remains outstanding.

License
=======

Copyright 2026 

* Wayne Kirk Schmidt (wayne.kirk.schmidt@gmail.com)

Licensed under the Apache 2.0 License (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    license-name   Apache 2.0 
    license-url    https://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

Application: [Apache 2.0](LICENSE). Third-party libraries and downloaded models retain their own licenses; 
verify individual model terms before redistribution or commercial use. Models and media are not bundled. 

See [third-party notes](THIRD_PARTY.md).

Support
=======

Feel free to e-mail me with issues to: 

+   wayne.kirk.schmidt@gmail.com
+   [LinkedIn](https://www.linkedin.com/in/waynekirkschmidt)

I will provide "best effort" fixes and extend the scripts.


