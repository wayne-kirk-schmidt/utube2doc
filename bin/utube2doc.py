#!/usr/bin/env python3
# -*- coding: utf-8 -*-

"""
Explanation:

    Extract distinct presentation frames and optionally transcribe a local or downloaded video.

Usage:
    $ python  utube2doc.py [ options ]

Style:
    Google Python Style Guide:
    http://google.github.io/styleguide/pyguide.html

    @name           utube2doc
    @version        1.0.0
    @author-name    Wayne Schmidt
    @author-email   wayne.kirk.schmidt@gmail.com
    @license-name   Apache
    @license-url    https://www.apache.org/licenses/LICENSE-2.0
"""

from __future__ import annotations

import argparse
import csv
import math
import shutil
from urllib.parse import urlparse
import configparser
import datetime
import inspect
import json
import logging
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from typing import Any

__version__ = '1.0.0'
__author__ = "Wayne Schmidt (wayne.kirk.schmidt@gmail.com)"
EXIT_SUCCESS = 0
EXIT_FAILURE = 1
EXIT_USAGE_ERROR = 2
DELAY_TIME = 9
PURPOSE = 'publish'
SRCTAG = 'utube2doc'
CFGNAME = 'config.cfg'
DATE_FORMAT = '%Y%m%d'
TIME_FORMAT = '%H%M%S'
MAX_VERBOSITY = 9
WHITE_PIXEL_MINIMUM = 240


def build_parser() -> argparse.ArgumentParser:
    """
    Explanation:
        Define command-line interface.

    Rationale:
        Centralize reserved arguments.

    Args:
        None

    Returns:
        Argument parser.

    Raises:
        None

    Dependencies:
        argparse

    Side Effects:
        None

    Example:
        build_parser()
    """
    parser = argparse.ArgumentParser(description='Transform video into structured documentation')
    parser.add_argument('-c', '--config', type=Path)
    parser.add_argument('-v', '--verbosity', type=int, choices=range(10))
    parser.add_argument('-o', '--output', type=Path)
    parser.add_argument('-f', '--format', choices=('text', 'markdown'))
    parser.add_argument('--explain', nargs='?', const='script')
    parser.add_argument('--version', action='version', version=__version__)
    parser.add_argument('--validate', type=Path)
    source = parser.add_mutually_exclusive_group()
    source.add_argument('-i', '--input', type=Path)
    source.add_argument('-u', '--url')
    parser.add_argument('-s', '--snapshot', type=float)
    parser.add_argument('-d', '--difference', type=float)
    parser.add_argument('-w', '--white-background', type=float, help='Minimum near-white pixel coverage (0-100 percent; 0 disables filtering)')
    parser.add_argument('-t', '--transcript', action='store_true', default=None)
    parser.add_argument('-m', '--model')
    parser.add_argument('-l', '--language')
    parser.add_argument('-T', '--translate', nargs=2, metavar=('SRC_LANG', 'DST_LANG'), help='Translate locally using Argos Translate; implies transcription')
    return parser


def explain(target: str, output_format: str | None) -> int:
    """
    Explanation:
        Render source documentation.

    Rationale:
        Keep source as documentation authority.

    Args:
        target: Documentation target.
        output_format: Requested rendering format.

    Returns:
        Exit status.

    Raises:
        ValueError: Unknown target or format.

    Dependencies:
        inspect, sys

    Side Effects:
        Writes STDOUT.

    Example:
        explain("all", "markdown")
    """
    functions = {name: obj for name, obj in globals().items()
                 if inspect.isfunction(obj) and obj.__module__ == __name__}
    markdown = output_format == 'markdown' or (
        output_format is None and not sys.stdout.isatty())
    if output_format == 'json':
        raise ValueError('Explanation supports text or markdown')
    if target not in ('script', 'all') and target not in functions:
        raise ValueError(f'Unknown function: {target}')
    if target in ('script', 'all'):
        print('# Application' if markdown else 'Application')
        print(inspect.getdoc(sys.modules[__name__]))
    if target == 'all' or target in functions:
        names = sorted(functions) if target == 'all' else [target]
        for name in names:
            fn = functions[name]
            print(f'\n## {name}' if markdown else f'\n{name}')
            print(f'`{name}{inspect.signature(fn)}`' if markdown
                  else f'{name}{inspect.signature(fn)}')
            print(inspect.getdoc(fn))
    return EXIT_SUCCESS


def load_config(path: Path | None) -> dict[str, Any]:
    """
    Explanation:
        Load selected configuration.

    Rationale:
        Support CFG and YAML without merging files.

    Args:
        path: Selected file path.

    Returns:
        Configuration mapping.

    Raises:
        OSError, ValueError, configparser.Error: Invalid configuration.

    Dependencies:
        configparser, optional PyYAML

    Side Effects:
        Reads configuration file.

    Example:
        load_config(None)
    """
    default = Path(__file__).resolve().parent.parent / 'etc' / CFGNAME
    selected = path or default
    if not selected.exists() and path is None:
        return {}
    if selected.suffix.lower() in ('.yaml', '.yml'):
        import yaml
        data = yaml.safe_load(selected.read_text(encoding='utf-8'))
        if not isinstance(data, dict):
            raise ValueError('Configuration must be a mapping')
        return data
    config = configparser.RawConfigParser()
    config.optionxform = str
    with selected.open(encoding='utf-8') as stream:
        config.read_file(stream)
    return dict(config.items('Default'))


def initialize_variables(args: argparse.Namespace) -> dict[str, Any]:
    """
    Explanation:
        Resolve and validate effective settings.

    Rationale:
        Apply explicit CLI precedence.

    Args:
        args: Parsed command-line arguments.

    Returns:
        Effective settings.

    Raises:
        ValueError: Invalid settings.

    Dependencies:
        load_config

    Side Effects:
        Reads configuration.

    Example:
        initialize_variables(build_parser().parse_args([]))
    """
    config = load_config(args.config)
    effective: dict[str, Any] = dict(snapshot=9, difference=9, white_background=0, white_pixel_minimum=WHITE_PIXEL_MINIMUM,
        transcript=False, model='base', language=None, verbosity=0,
        log_verbosity=9, output=None, input=None, url=None, translate=None)
    if set(config) - set(effective):
        raise ValueError('Unknown configuration keys')
    effective.update(config)
    for key in effective:
        value = getattr(args, key, None)
        if value is not None:
            effective[key] = value
    for key in ('verbosity', 'log_verbosity'):
        effective[key] = int(effective[key])
        if not 0 <= effective[key] <= MAX_VERBOSITY:
            raise ValueError(f'Invalid {key}')
    for key in ('snapshot', 'difference', 'white_background'):
        effective[key] = float(effective[key])
        if not math.isfinite(effective[key]):
            raise ValueError(f'Invalid {key}')
    if effective['snapshot'] <= 0 or not 0 <= effective['difference'] <= 100:
        raise ValueError('Invalid snapshot or difference')
    if not 0 <= effective['white_background'] <= 100:
        raise ValueError('White background coverage must be between 0 and 100')
    pixel = float(effective['white_pixel_minimum'])
    if not 0 <= pixel <= 255 or not pixel.is_integer():
        raise ValueError('White pixel minimum must be an integer between 0 and 255')
    effective['white_pixel_minimum'] = int(pixel)
    flag = effective['transcript']
    if isinstance(flag, str):
        if flag.lower() not in ('true', 'false'):
            raise ValueError('Invalid transcript flag')
        flag = flag.lower() == 'true'
    if not isinstance(flag, bool):
        raise ValueError('Invalid transcript flag')
    effective['transcript'] = flag
    if effective['language'] == 'auto':
        effective['language'] = None
    if effective['translate']:
        import re
        pair = effective['translate']
        if isinstance(pair, str):
            pair = pair.split()
        if len(pair) != 2 or any(not re.fullmatch(r'[a-z]{2,3}', x) for x in pair) or pair[1] == 'auto':
            raise ValueError('Translation requires two language codes; auto allowed only as source')
        source, target = pair
        if source == target:
            raise ValueError('Translation languages must differ')
        if effective['language'] and source != 'auto' and effective['language'] != source:
            raise ValueError('Translation source conflicts with transcription language')
        effective['translate'] = pair
        effective['transcript'] = True
        if source != 'auto':
            effective['language'] = source
    if bool(effective['input']) == bool(effective['url']):
        raise ValueError('Specify exactly one input or URL')
    if effective['input']:
        effective['input'] = Path(effective['input']).resolve()
        if not effective['input'].is_file():
            raise ValueError('Input not found')
    if effective['url']:
        parsed = urlparse(effective['url'])
        if parsed.scheme not in ('http', 'https') or parsed.hostname not in (
            'youtube.com', 'www.youtube.com', 'm.youtube.com', 'youtu.be'):
            raise ValueError('Provide a valid YouTube HTTP(S) URL')
    if effective['output'] is not None:
        effective['output'] = Path(effective['output'])
    return effective


def create_output(root: Path | None) -> Path:
    """
    Explanation:
        Allocate a unique run directory.

    Rationale:
        Preserve prior runs.

    Args:
        root: Optional output parent.

    Returns:
        Run directory.

    Raises:
        OSError: Cannot allocate directory.

    Dependencies:
        pathlib, datetime, tempfile

    Side Effects:
        Creates directories.

    Example:
        create_output(None)
    """
    current = datetime.datetime.now().astimezone()
    dstamp = current.strftime(DATE_FORMAT)
    tstamp = current.strftime(TIME_FORMAT)
    scriptdir = Path(__file__).resolve().parent.parent.name
    cached = Path(tempfile.gettempdir() if os.name == 'nt' else '/var/tmp')
    parent = root or cached / scriptdir / dstamp
    parent.mkdir(parents=True, exist_ok=True)
    base = f'{SRCTAG}.output.{dstamp}.{tstamp}'
    index = 0
    while True:
        target = parent / (base if index == 0 else f'{base}.{index}')
        try:
            target.mkdir()
            for directory in ("png", "pdf", "log", "mp4", "mp3", "txt"):
                (target / directory).mkdir()
            return target
        except FileExistsError:
            index += 1


def configure_logging(output: Path, console: int, persistent: int) -> logging.Logger:
    """
    Explanation:
        Configure console and persistent diagnostics.

    Rationale:
        Separate results from diagnostics.

    Args:
        output: Execution directory.
        console: Console verbosity.
        persistent: File verbosity.

    Returns:
        Configured logger.

    Raises:
        OSError: Cannot open log.

    Dependencies:
        logging

    Side Effects:
        Creates log file and handlers.

    Example:
        configure_logging(Path("."), 0, 5)
    """
    logger = logging.getLogger(SRCTAG)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        handler.close()
    formatter = logging.Formatter(
        '%(asctime)s %(levelname)s %(name)s %(funcName)s %(message)s',
        datefmt='%Y-%m-%dT%H:%M:%S%z')
    for handler, level in ((logging.StreamHandler(), console),
                           (logging.FileHandler(output / 'log' / f'{SRCTAG}.log.{datetime.datetime.now():%Y%m%d.%H%M%S}'), persistent)):
        handler.setFormatter(formatter)
        handler.addFilter(lambda record, limit=level: getattr(record, 'verbosity', 0 if record.levelno >= logging.ERROR else 1 if record.levelno >= logging.WARNING else 7 if record.levelno <= logging.DEBUG else 2) <= limit)
        logger.addHandler(handler)
    return logger


def validate_contract(path: Path) -> int:
    """
    Explanation:
        Execute trusted YAML test commands.

    Rationale:
        Keep acceptance tests data driven.

    Args:
        path: Selected file path.

    Returns:
        Aggregate exit status.

    Raises:
        ValueError: Invalid contract; OSError: unreadable file.

    Dependencies:
        PyYAML, subprocess

    Side Effects:
        Executes commands and writes STDOUT.

    Example:
        validate_contract(Path("etc/pycontract.yml"))
    """
    import yaml
    data = yaml.safe_load(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or not isinstance(data.get('tests'), list):
        raise ValueError('Invalid test contract')
    tests = data['tests']
    if not tests:
        raise ValueError('Empty test contract')
    script = Path(__file__).resolve()
    values = {'python': sys.executable, 'script': str(script),
              'repo': str(script.parent.parent)}
    seen = set()
    results = []
    for test in tests:
        if not isinstance(test, dict) or not isinstance(test.get('id'), str):
            raise ValueError('Invalid test record')
        if test['id'] in seen:
            raise ValueError('Duplicate test ID')
        seen.add(test['id'])
        command = test.get('command')
        expected = test.get('expected')
        if not isinstance(command, list) or not command or not all(isinstance(x, str) for x in command):
            raise ValueError('Command must be a nonempty string array')
        if not isinstance(expected, dict) or 'exit_code' not in expected or set(expected) - {'exit_code', 'stdout_contains', 'stderr_contains', 'stdout_empty', 'stderr_empty'}:
            raise ValueError('Invalid assertions')
        if '--validate' in command or any(x.startswith('--validate=') for x in command):
            raise ValueError('Recursive validation prohibited')
        if not isinstance(test.get('timeout', 30), (int, float)) or test.get('timeout', 30) <= 0:
            raise ValueError('Invalid timeout')
    for test in tests:
        if not test.get('enabled', True):
            results.append({'id': test['id'], 'status': 'SKIP', 'required': test.get('required', True)})
            continue
        command = [values.get(x[1:-1], x) if x.startswith('{') and x.endswith('}') else x for x in test['command']]
        start = datetime.datetime.now().astimezone()
        try:
            proc = subprocess.run(command, capture_output=True, text=True,
                                  timeout=test.get('timeout', 30), check=False,
                                  cwd=values['repo'], shell=False)
            expected = test['expected']
            passed = proc.returncode == expected['exit_code']
            for channel in ('stdout', 'stderr'):
                actual = getattr(proc, channel)
                if channel + '_contains' in expected:
                    passed &= expected[channel + '_contains'] in actual
                if channel + '_empty' in expected:
                    passed &= (not actual) == expected[channel + '_empty']
            result = {'exit_code': proc.returncode, 'stdout': proc.stdout,
                      'stderr': proc.stderr, 'status': 'PASS' if passed else 'FAIL'}
        except (OSError, subprocess.TimeoutExpired) as exc:
            result = {'status': 'FAIL', 'error': str(exc)}
        result.update(id=test['id'], required=test.get('required', True),
                      elapsed=(datetime.datetime.now().astimezone()-start).total_seconds())
        results.append(result)
    print(json.dumps({'contract': data.get('contract'), 'results': results}, indent=2))
    return EXIT_FAILURE if any(x['required'] and x['status'] != 'PASS' for x in results) else EXIT_SUCCESS


def timestamp(t: float) -> str:
    """
    Explanation:
        Format seconds as an SRT timestamp.

    Rationale:
        Use consistent subtitle and PDF timestamps.

    Args:
        t: Seconds.

    Returns:
        Formatted timestamp.

    Raises:
        None

    Dependencies:
        None

    Side Effects:
        None

    Example:
        timestamp(1.5)

    """
    ms = round(t * 1000)
    seconds, ms = divmod(ms, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f'{hours:02}:{minutes:02}:{seconds:02},{ms:03}'


def resolve_video(settings: dict[str, Any], output: Path, logger: logging.Logger) -> Path:
    """
    Explanation:
        Resolve local video or download permitted YouTube content.

    Rationale:
        Keep acquisition separate from processing.

    Args:
        settings: Effective configuration.
        output: Run directory.
        logger: Diagnostic logger.

    Returns:
        Local video path.

    Raises:
        RuntimeError, OSError, subprocess.CalledProcessError: Acquisition failure.

    Dependencies:
        yt-dlp and FFmpeg for URL input.

    Side Effects:
        May download a video.

    Example:
        resolve_video(settings, output, logger)

    """
    if settings['input']:
        logger.info('Using local video', extra={'verbosity': 3})
        source = Path(settings['input'])
        target = output / 'mp4' / ('presentation' + source.suffix)
        shutil.copy2(source, target)
        return target
    for executable in ('yt-dlp', 'ffmpeg'):
        if not shutil.which(executable):
            raise RuntimeError(f'{executable} is required for URL input')
    target = output / 'mp4' / 'presentation.mp4'
    logger.info('Downloading YouTube video', extra={'verbosity': 3})
    started = time.monotonic()
    subprocess.run(['yt-dlp', '--no-playlist', '--no-simulate',
        '--newline', '--progress', '-f',
        'bv[ext=mp4]+ba[ext=m4a]/b[ext=mp4]', '--merge-output-format',
        'mp4', '-o', str(target.resolve()), '--', settings['url']],
        check=True, stdout=sys.stderr if settings['verbosity'] >= 5 else subprocess.DEVNULL,
        stderr=sys.stderr if settings['verbosity'] >= 5 else subprocess.DEVNULL)
    if not target.is_file():
        raise RuntimeError('Download did not produce presentation.mp4')
    logger.info('Download completed elapsed=%.3fs bytes=%d', time.monotonic()-started, target.stat().st_size, extra={'verbosity': 3})
    return target


def extract_frames(video: Path, output: Path, snapshot: float,
                   difference: float, logger: logging.Logger,
                   white_background: float = 0,
                   white_pixel_minimum: int = WHITE_PIXEL_MINIMUM
                   ) -> tuple[float, list[dict[str, Any]], list[dict[str, Any]]]:
    """
    Explanation:
        Sample video and retain frames exceeding SSIM difference threshold.

    Rationale:
        Compare against last retained frame.

    Args:
        video: Input path.
        output: Run directory.
        snapshot: Sampling seconds.
        difference: Retention threshold.
        white_background: Minimum white coverage percentage; zero disables.
        white_pixel_minimum: Minimum value for each BGR channel.
        logger: Diagnostic logger.

    Returns:
        Duration, retained frames and sample records.

    Raises:
        RuntimeError: Invalid video or failed processing.

    Dependencies:
        OpenCV, scikit-image.

    Side Effects:
        Writes PNG files and logs.

    Example:
        extract_frames(video, output, 9, 9, logger)

    """
    import cv2
    from skimage.metrics import structural_similarity
    cap = cv2.VideoCapture(str(video))
    frames: list[dict[str, Any]] = []
    rows: list[dict[str, Any]] = []
    ref = None
    ref_time = None
    rejected_white = 0
    try:
        if not cap.isOpened():
            raise RuntimeError('Cannot open video')
        fps = cap.get(cv2.CAP_PROP_FPS)
        count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if not math.isfinite(fps) or fps <= 0 or not math.isfinite(count) or count <= 0:
            raise RuntimeError('Video has invalid FPS or frame count')
        duration = count / fps
        logger.info("Video metadata fps=%.3f frames=%.0f duration=%.3fs", fps, count, duration, extra={"verbosity": 5})
        total = math.ceil(duration / snapshot)
        progress_step = max(1, math.ceil(total / 20))
        if snapshot < 1 / fps:
            raise RuntimeError('Snapshot interval must be at least one video frame')
        for n in range(math.ceil(duration / snapshot)):
            t = n * snapshot
            if t >= duration:
                break
            if not cap.set(cv2.CAP_PROP_POS_MSEC, t * 1000):
                raise RuntimeError(f'Cannot seek to {t}s')
            ok, frame = cap.read()
            if not ok:
                raise RuntimeError(f'Cannot decode sample at {t}s')
            white = 100.0 * cv2.countNonZero(cv2.inRange(
                frame, (white_pixel_minimum,) * 3, (255,) * 3
            )) / (frame.shape[0] * frame.shape[1])
            if white_background > 0 and white < white_background:
                rejected_white += 1
                rows.append(dict(timestamp=t, reference=ref_time,
                                 difference=None, retained=False,
                                 white_coverage=round(white, 6),
                                 reason='white_background'))
                logger.info('sample %.3fs white=%.3f rejected=white_background',
                            t, white, extra={'verbosity': 6})
                if (n+1) % progress_step == 0 or n+1 == total:
                    logger.info('Frame progress %d/%d retained=%d', n+1,
                                total, len(frames), extra={'verbosity': 5})
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            scale = min(1, 640 / gray.shape[1])
            if scale < 1:
                gray = cv2.resize(gray, (640, max(7, round(gray.shape[0] * scale))), interpolation=cv2.INTER_AREA)
            if min(gray.shape) < 7:
                raise RuntimeError('Frame too small for SSIM')
            score = 0.0 if ref is None else 100 * (1 - structural_similarity(ref, gray, data_range=255))
            keep = ref is None or score > difference
            rows.append(dict(timestamp=t, reference=ref_time, difference=round(score, 6), retained=keep, white_coverage=round(white, 6), reason="retained" if keep else "ssim"))
            logger.info('sample %.3fs reference=%s white=%.3f difference=%.3f retained=%s', t, ref_time, white, score, keep, extra={'verbosity': 6})
            if keep:
                stamp = f'{int(t):06d}' if float(t).is_integer() else f'{t:013.6f}'
                name = f'png/presentation.{stamp}.png'
                if not cv2.imwrite(str(output / name), frame):
                    raise RuntimeError(f'Cannot write {name}')
                frames.append(dict(frame=name, start=t, difference=score, white_coverage=white))
                ref, ref_time = gray, t
                logger.debug("Wrote frame %s", name, extra={"verbosity": 9})
            if (n+1) % progress_step == 0 or n+1 == total:
                logger.info("Frame progress %d/%d retained=%d", n+1, total, len(frames), extra={"verbosity": 5})
    finally:
        cap.release()
    logger.info('Filter summary sampled=%d white_rejected=%d ssim_rejected=%d retained=%d', len(rows), rejected_white, len(rows)-rejected_white-len(frames), len(frames), extra={'verbosity': 3})
    if not frames:
        raise RuntimeError('No frames qualified; lower or disable white background threshold')
    for j, frame_info in enumerate(frames):
        frame_info['end'] = frames[j+1]['start'] if j+1 < len(frames) else duration
    return duration, frames, rows


def write_documents(output: Path, frames: list[dict[str, Any]],
                    rows: list[dict[str, Any]], logger: logging.Logger) -> None:
    """
    Explanation:
        Write CSV and landscape PDF.

    Rationale:
        Provide structured and readable results.

    Args:
        output: Run directory.
        frames: Retained frame records.
        rows: Sample records.
        logger: Diagnostic logger.

    Returns:
        None

    Raises:
        OSError: Output failure.

    Dependencies:
        ReportLab, csv.

    Side Effects:
        Writes PDF and CSV.

    Example:
        logger.info('Frame extraction completed elapsed=%.3fs sampled=%d retained=%d', time.monotonic()-stage, len(rows), len(frames), extra={'verbosity': 3})
    write_documents(output, frames, rows, logger)

    """
    from reportlab.pdfgen import canvas
    from reportlab.lib.pagesizes import landscape, A4
    from reportlab.lib.utils import ImageReader
    started = time.monotonic()
    logger.info('Generating CSV', extra={'verbosity': 3})
    with (output / 'log' / 'presentation.csv').open('w', newline='', encoding='utf-8') as out:
        writer = csv.DictWriter(out, fieldnames=['timestamp', 'reference', 'difference', 'retained', 'white_coverage', 'reason'])
        writer.writeheader()
        writer.writerows(rows)
    logger.info('CSV completed elapsed=%.3fs', time.monotonic()-started, extra={'verbosity': 3})
    started = time.monotonic()
    logger.info('Generating PDF', extra={'verbosity': 3})
    pdf = canvas.Canvas(str(output / 'pdf' / 'presentation.pdf'), pagesize=landscape(A4))
    width, height = landscape(A4)
    for j, frame in enumerate(frames, 1):
        img = ImageReader(str(output / frame['frame']))
        iw, ih = img.getSize()
        scale = min((width-40)/iw, (height-65)/ih)
        pdf.drawImage(img, (width-iw*scale)/2, 35+(height-65-ih*scale)/2, iw*scale, ih*scale)
        pdf.setFont('Helvetica', 10)
        pdf.drawString(20, 15, f"{timestamp(frame['start'])} | Sample {j} of {len(frames)} | SSIM change {frame['difference']:.2f}")
        pdf.showPage()
        logger.debug("PDF page %d frame=%s", j, frame["frame"], extra={"verbosity": 9})
        if j % max(1, math.ceil(len(frames)/20)) == 0 or j == len(frames):
            logger.info("PDF progress %d/%d", j, len(frames), extra={"verbosity": 5})
    pdf.save()
    logger.info("PDF completed elapsed=%.3fs pages=%d", time.monotonic()-started, len(frames), extra={"verbosity": 3})


def save_manifest(output: Path, manifest: dict[str, Any]) -> None:
    """
    Explanation:
        Persist processing manifest.

    Rationale:
        Record results and transcription status.

    Args:
        output: Run directory.
        manifest: Metadata mapping.

    Returns:
        None

    Raises:
        OSError: Write failure.

    Dependencies:
        json, pathlib.

    Side Effects:
        Writes presentation.json.

    Example:
        save_manifest(output, manifest)

    """
    (output / 'log' / 'presentation.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')


def transcribe(video: Path, output: Path, settings: dict[str, Any],
               frames: list[dict[str, Any]], logger: logging.Logger) -> None:
    """
    Explanation:
        Extract audio and transcribe with Whisper.

    Rationale:
        Associate transcript segments with retained frames.

    Args:
        video: Input path.
        output: Run directory.
        settings: Effective settings.
        frames: Retained frame records.
        logger: Diagnostic logger.

    Returns:
        None

    Raises:
        RuntimeError, subprocess.CalledProcessError: Transcription failure.

    Dependencies:
        FFmpeg, openai-whisper.

    Side Effects:
        Writes audio and transcript files; updates frames.

    Example:
        transcribe(video, output, settings, frames, logger)

    """
    logger.info("Checking transcription dependencies", extra={"verbosity": 3})
    import whisper
    if not shutil.which('ffmpeg'):
        raise RuntimeError('FFmpeg is required for transcription')
    started = time.monotonic()
    logger.info('Extracting audio', extra={'verbosity': 3})
    audio = output / 'mp3' / 'presentation.mp3'
    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-i', str(video), '-vn', '-ac', '1', '-ar', '16000', '-c:a', 'libmp3lame', str(audio)], check=True, stdout=sys.stderr)
    logger.info('Audio extraction completed elapsed=%.3fs', time.monotonic()-started, extra={'verbosity': 3})
    started = time.monotonic()
    logger.info('Loading Whisper model', extra={'verbosity': 3})
    model = whisper.load_model(settings['model'])
    logger.info('Whisper model loaded elapsed=%.3fs', time.monotonic()-started, extra={'verbosity': 3})
    started = time.monotonic()
    logger.info('Transcribing audio', extra={'verbosity': 3})
    result = model.transcribe(str(audio), language=settings['language'], fp16=False, verbose=False)
    logger.info('Transcription completed elapsed=%.3fs', time.monotonic()-started, extra={'verbosity': 3})
    logger.info('Writing transcript artifacts', extra={'verbosity': 3})
    segments = [dict(start=float(s['start']), end=float(s['end']), text=s['text'].strip()) for s in result['segments']]
    (output / 'txt' / 'presentation.txt').write_text(result['text'].strip()+'\n', encoding='utf-8')
    (output / 'txt' / 'presentation.srt').write_text('\n\n'.join(f"{j}\n{timestamp(s['start'])} --> {timestamp(s['end'])}\n{s['text']}" for j,s in enumerate(segments,1))+'\n', encoding='utf-8')
    (output / 'log' / 'transcript.json').write_text(json.dumps(dict(language=result['language'], segments=segments), ensure_ascii=False, indent=2), encoding='utf-8')
    for frame in frames:
        frame['transcript'] = ' '.join(s['text'] for s in segments if frame['start'] <= (s['start']+s['end'])/2 < frame['end'])


def translate_transcript(output: Path, pair: list[str],
                         frames: list[dict[str, Any]], logger: logging.Logger) -> dict[str, Any]:
    """
    Explanation:
        Translate timestamped transcript segments locally using Argos Translate.
    Rationale:
        Preserve original text and timing without paid APIs.
    Args:
        output: Run directory.
        pair: Source and target language codes.
        frames: Retained image records.
        logger: Diagnostic logger.
    Returns:
        Translation metadata with relative artifact paths.
    Raises:
        RuntimeError: Missing translation model or incompatible language.
    Dependencies:
        argostranslate and installed language model.
    Side Effects:
        Writes translated artifacts and updates frame records.
    Example:
        translate_transcript(output, ['en', 'ja'], frames, logger)
    """
    from argostranslate import translate
    started = time.monotonic()
    data = json.loads((output / 'log' / 'transcript.json').read_text(encoding='utf-8'))
    source, target = pair
    source = data['language'] if source == 'auto' else source
    if source == target:
        raise RuntimeError('Detected source equals target language')
    languages = {lang.code: lang for lang in translate.get_installed_languages()}
    if source not in languages or target not in languages:
        raise RuntimeError(f'Install Argos translation model for {source} to {target}')
    engine = languages[source].get_translation(languages[target])
    if engine is None:
        raise RuntimeError(f'No installed translation route for {source} to {target}')
    logger.info('Translation started %s -> %s', source, target, extra={'verbosity': 3})
    segments = []
    for index, segment in enumerate(data['segments'], 1):
        text = engine.translate(segment['text']) if segment['text'] else ''
        segments.append(dict(start=segment['start'], end=segment['end'], text=text))
        logger.info('Translated segment %d/%d', index, len(data['segments']), extra={'verbosity': 5})
    stem = f'presentation.{source}-{target}'
    txt = output / 'txt' / f'{stem}.txt'
    srt = output / 'txt' / f'{stem}.srt'
    metadata = output / 'log' / f'transcript.{source}-{target}.json'
    txt.write_text('\n'.join(s['text'] for s in segments)+'\n', encoding='utf-8')
    srt.write_text('\n\n'.join(f"{j}\n{timestamp(s['start'])} --> {timestamp(s['end'])}\n{s['text']}" for j,s in enumerate(segments,1))+'\n', encoding='utf-8')
    metadata.write_text(json.dumps(dict(source=source, target=target, segments=segments), ensure_ascii=False, indent=2), encoding='utf-8')
    for frame in frames:
        frame['translation'] = ' '.join(s['text'] for s in segments if frame['start'] <= (s['start']+s['end'])/2 < frame['end'])
    logger.info('Translation completed elapsed=%.3fs', time.monotonic()-started, extra={'verbosity': 3})
    return dict(source=source, target=target, files=[p.relative_to(output).as_posix() for p in (txt, srt, metadata)])


def run_application(settings: dict[str, Any], output: Path, logger: logging.Logger) -> int:
    """
    Explanation:
        Orchestrate video processing.

    Rationale:
        Separate workflow from implementation.

    Args:
        settings: Effective settings.
        output: Run directory.
        logger: Diagnostic logger.

    Returns:
        Exit status.

    Raises:
        Exception: Processing failure.

    Dependencies:
        Application processing functions.

    Side Effects:
        Writes artifacts and diagnostics.

    Example:
        run_application(settings, output, logger)

    """
    started = time.monotonic()
    logger.info('Application started version=%s', __version__)
    logger.info('Configuration validated; output directory prepared', extra={'verbosity': 3})
    logger.debug('Settings snapshot=%s difference=%s transcript=%s', settings['snapshot'], settings['difference'], settings['transcript'], extra={'verbosity': 9})
    logger.info('Resolving video and checking dependencies', extra={'verbosity': 3})
    video = resolve_video(settings, output, logger)
    stage = time.monotonic()
    logger.info('Extracting and comparing frames', extra={'verbosity': 3})
    duration, frames, rows = extract_frames(video, output, settings['snapshot'], settings['difference'], logger, settings['white_background'], settings['white_pixel_minimum'])
    logger.info('Frame extraction completed elapsed=%.3fs sampled=%d retained=%d', time.monotonic()-stage, len(rows), len(frames), extra={'verbosity': 3})
    write_documents(output, frames, rows, logger)
    manifest = dict(version=__version__, source=settings['url'] or video.relative_to(output).as_posix(), local_video=video.relative_to(output).as_posix(), duration=duration, snapshot=settings['snapshot'], difference=settings['difference'], white_background=settings['white_background'], white_pixel_minimum=settings['white_pixel_minimum'], filter_counts=dict(sampled=len(rows), white_rejected=sum(r['reason']=='white_background' for r in rows), ssim_rejected=sum(r['reason']=='ssim' for r in rows), retained=len(frames)), metric='100*(1-SSIM)', timestamp_type='requested sample time', frames=frames, transcript_status='not_requested')
    logger.info('Generating JSON manifest', extra={'verbosity': 3})
    save_manifest(output, manifest)
    logger.info('JSON manifest completed', extra={'verbosity': 3})
    if settings['transcript']:
        manifest['transcript_status'] = 'in_progress'
        save_manifest(output, manifest)
        try:
            transcribe(video, output, settings, frames, logger)
        except Exception:
            manifest['transcript_status'] = 'failed'
            save_manifest(output, manifest)
            raise
        manifest['transcript_status'] = 'complete'
        save_manifest(output, manifest)
    else:
        logger.info('Transcription not requested', extra={'verbosity': 3})
    if settings['translate']:
        manifest['translation_status'] = 'in_progress'
        save_manifest(output, manifest)
        try:
            manifest['translation'] = translate_transcript(output, settings['translate'], frames, logger)
        except Exception:
            manifest['translation_status'] = 'failed'
            save_manifest(output, manifest)
            raise
        manifest['translation_status'] = 'complete'
        save_manifest(output, manifest)
    logger.info('Application completed exit=0 elapsed=%.3fs sampled=%d retained=%d', time.monotonic()-started, len(rows), len(frames))
    print(f'Sampled {len(rows)} frames; retained {len(frames)}. Output: {output.resolve()}')
    return EXIT_SUCCESS


def main() -> int:
    """
    Explanation:
        Orchestrate application execution.

    Rationale:
        Keep application boundary explicit.

    Args:
        None

    Returns:
        Process exit status.

    Raises:
        SystemExit: argparse informational or usage exit.

    Dependencies:
        Application functions

    Side Effects:
        Dispatches application or validation.

    Example:
        main()
    """
    started = time.monotonic()
    args = build_parser().parse_args()
    try:
        if args.explain is not None:
            return explain(args.explain, args.format)
        if args.validate is not None:
            return validate_contract(args.validate)
        settings = initialize_variables(args)
        output = create_output(settings['output'])
        logger = configure_logging(output, settings['verbosity'], settings['log_verbosity'])
        return run_application(settings, output, logger)
    except Exception as exc:
        if 'logger' in locals():
            logger.error('Processing failed exit=1 elapsed=%.3fs: %s', time.monotonic()-started, exc)
        else:
            print(f'Error: {exc}', file=sys.stderr)
        return EXIT_FAILURE


if __name__ == '__main__':
    sys.exit(main())
