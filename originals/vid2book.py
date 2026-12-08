#!/usr/bin/env python3
"""Extract distinct presentation frames and optionally transcribe a local or downloaded video."""
import argparse
import csv
import json
import logging
import math
import sys
import shutil
import subprocess
from urllib.parse import urlparse
from pathlib import Path

VERSION = '0.2.0'

def positive(value):
    n = float(value)
    if not math.isfinite(n) or n <= 0:
        raise argparse.ArgumentTypeError('must be a finite positive number')
    return n

def threshold(value):
    n = float(value)
    if not 0 <= n <= 100:
        raise argparse.ArgumentTypeError('must be between 0 and 100')
    return n

def timestamp(t):
    ms = round(t * 1000)
    s, ms = divmod(ms, 1000)
    m, s = divmod(s, 60)
    h, m = divmod(m, 60)
    return f'{h:02}:{m:02}:{s:02},{ms:03}'

def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.ArgumentDefaultsHelpFormatter)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument('-i', '--input', type=Path, help='local video file')
    source.add_argument('-u', '--url', help='YouTube video URL (download permitted content only)')
    p.add_argument('-o', '--output', type=Path, default=Path('./output'), help='output directory (new or empty)')
    p.add_argument('-s', '--snapshot', '--interval', type=positive, default=9, help='seconds between samples')
    p.add_argument('-c', '--change', '--threshold', type=threshold, default=9, help='SSIM dissimilarity threshold, strictly greater to retain')
    p.add_argument('-v', '--verbose', action='count', default=0, help='show each comparison; repeat for debug')
    p.add_argument('-t', '--transcript', action='store_true', help='transcribe audio locally with Whisper')
    p.add_argument('-m', '--model', default='base', help='Whisper model')
    p.add_argument('-l', '--language', help='Whisper language code; default auto-detect')
    p.add_argument('--version', action='version', version=VERSION)
    a = p.parse_args()
    if a.input is not None and not a.input.is_file(): p.error(f'input not found: {a.input}')
    if a.url:
        parsed = urlparse(a.url)
        if parsed.scheme not in ('http', 'https') or parsed.hostname not in ('youtube.com', 'www.youtube.com', 'm.youtube.com', 'youtu.be'):
            p.error('provide a valid YouTube HTTP(S) URL')
        for executable in ('yt-dlp', 'ffmpeg'):
            if not shutil.which(executable): p.error(f'{executable} is required for URL input')
    if a.output.exists() and (not a.output.is_dir() or any(a.output.iterdir())):
        p.error('output must be a new or empty directory (prevents overwriting previous experiments)')
    try:
        import cv2
        from skimage.metrics import structural_similarity
        from reportlab.pdfgen import canvas
        from reportlab.lib.pagesizes import landscape, A4
        from reportlab.lib.utils import ImageReader
        if a.transcript:
            import whisper
            if not shutil.which('ffmpeg'): raise RuntimeError('FFmpeg is required for transcription')
    except (ImportError, RuntimeError) as e:
        p.error(str(e))
    a.output.mkdir(parents=True, exist_ok=True)
    log = logging.getLogger('vid2book'); log.setLevel(logging.DEBUG)
    fmt = logging.Formatter('%(asctime)s %(levelname)s %(message)s')
    for handler, level in [(logging.FileHandler(a.output/'presentation.log', encoding='utf-8'), logging.DEBUG), (logging.StreamHandler(), logging.DEBUG if a.verbose > 1 else logging.INFO if a.verbose else logging.WARNING)]:
        handler.setLevel(level); handler.setFormatter(fmt); log.addHandler(handler)
    try:
        if a.url:
            a.input = a.output / 'presentation.mp4'
            log.info('Downloading %s', a.url)
            command = ['yt-dlp', '--no-playlist', '--no-simulate',
                       '-f', 'bv[ext=mp4]+ba[ext=m4a]/b[ext=mp4]',
                       '--merge-output-format', 'mp4',
                       '-o', str(a.input.resolve()), '--', a.url]
            if not a.verbose:
                command[1:1] = ['--quiet', '--no-progress']
            subprocess.run(command, check=True)
            if not a.input.is_file():
                raise RuntimeError('download did not produce presentation.mp4')
        cap = cv2.VideoCapture(str(a.input))
        if not cap.isOpened(): raise RuntimeError('cannot open video')
        fps = cap.get(cv2.CAP_PROP_FPS)
        count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if not math.isfinite(fps) or fps <= 0 or not math.isfinite(count) or count <= 0:
            cap.release(); raise RuntimeError('video has invalid FPS or frame count')
        duration = count / fps
        if a.snapshot < 1/fps:
            cap.release(); raise RuntimeError('snapshot interval must be at least one video frame')
        frames = []; rows = []; ref = None; ref_time = None
        try:
            for n in range(math.ceil(duration/a.snapshot)):
                t = n*a.snapshot
                if t >= duration: break
                if not cap.set(cv2.CAP_PROP_POS_MSEC, t*1000): raise RuntimeError(f'cannot seek to {t}s')
                ok, frame = cap.read()
                if not ok: raise RuntimeError(f'cannot decode sample at {t}s')
                gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
                scale = min(1, 640/gray.shape[1])
                if scale < 1: gray = cv2.resize(gray, (640, max(7, round(gray.shape[0]*scale))), interpolation=cv2.INTER_AREA)
                if min(gray.shape) < 7: raise RuntimeError('frame too small for SSIM')
                score = 0.0 if ref is None else 100*(1-structural_similarity(ref, gray, data_range=255))
                keep = ref is None or score > a.change
                row = dict(timestamp=t, reference=ref_time, difference=round(score, 6), retained=keep)
                rows.append(row)
                log.info('sample %.3fs reference=%s difference=%.3f retained=%s', t, ref_time, score, keep)
                if keep:
                    stamp = f'{int(t):06d}' if float(t).is_integer() else f'{t:013.6f}'
                    name = f'presentation.{stamp}.png'
                    if not cv2.imwrite(str(a.output/name), frame): raise RuntimeError(f'cannot write {name}')
                    frames.append(dict(frame=name, start=t, difference=score)); ref=gray; ref_time=t
        finally: cap.release()
        if not frames: raise RuntimeError('no frames extracted')
        for j, f in enumerate(frames): f['end'] = frames[j+1]['start'] if j+1<len(frames) else duration
        with (a.output/'presentation.csv').open('w', newline='', encoding='utf-8') as out:
            w=csv.DictWriter(out, fieldnames=['timestamp','reference','difference','retained']); w.writeheader(); w.writerows(rows)
        pdf=canvas.Canvas(str(a.output/'presentation.pdf'), pagesize=landscape(A4))
        W,H=landscape(A4)
        for j,f in enumerate(frames,1):
            img=ImageReader(str(a.output/f['frame'])); iw,ih=img.getSize(); scale=min((W-40)/iw,(H-65)/ih)
            pdf.drawImage(img,(W-iw*scale)/2,35+(H-65-ih*scale)/2,iw*scale,ih*scale)
            pdf.setFont('Helvetica',10); pdf.drawString(20,15,f"{timestamp(f['start'])} | Sample {j} of {len(frames)} | SSIM change {f['difference']:.2f}")
            pdf.showPage()
        pdf.save()
        manifest=dict(version=VERSION, source=a.url or str(a.input.resolve()), local_video=str(a.input.resolve()), duration=duration, snapshot=a.snapshot, change=a.change, metric='100*(1-SSIM)', timestamp_type='requested sample time', frames=frames, transcript_status='not_requested')
        def save_manifest():
            (a.output/'presentation.json').write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding='utf-8')
        save_manifest()
        if a.transcript:
            manifest['transcript_status']='in_progress'; save_manifest()
            try:
                wav=a.output/'presentation.wav'
                subprocess.run(['ffmpeg','-nostdin','-v','error','-i',str(a.input),'-vn','-ac','1','-ar','16000','-c:a','pcm_s16le',str(wav)],check=True)
                result=whisper.load_model(a.model).transcribe(str(wav), language=a.language, fp16=False, verbose=False)
                segments=[dict(start=float(s['start']),end=float(s['end']),text=s['text'].strip()) for s in result['segments']]
                (a.output/'presentation.txt').write_text(result['text'].strip()+'\n',encoding='utf-8')
                (a.output/'presentation.srt').write_text('\n\n'.join(f"{j}\n{timestamp(s['start'])} --> {timestamp(s['end'])}\n{s['text']}" for j,s in enumerate(segments,1))+'\n',encoding='utf-8')
                (a.output/'transcript.json').write_text(json.dumps(dict(language=result['language'],segments=segments),ensure_ascii=False,indent=2),encoding='utf-8')
                for f in frames: f['transcript']=' '.join(s['text'] for s in segments if f['start'] <= (s['start']+s['end'])/2 < f['end'])
                manifest['transcript_status']='complete'; save_manifest()
            except Exception:
                manifest['transcript_status']='failed'; save_manifest(); raise
        print(f'Sampled {len(rows)} frames; retained {len(frames)}. Output: {a.output.resolve()}')
        return 0
    except Exception as e:
        log.exception('Processing failed: %s',e); return 1

if __name__ == '__main__':
    sys.exit(main())
