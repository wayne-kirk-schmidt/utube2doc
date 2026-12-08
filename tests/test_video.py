import importlib.util
import json
import csv
from pathlib import Path
import sys
import pytest
import cv2
import numpy as np
from pypdf import PdfReader

SCRIPT = Path(__file__).resolve().parents[1] / 'bin/utube2doc.py'
spec = importlib.util.spec_from_file_location('utube2doc', SCRIPT)
app = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = app
spec.loader.exec_module(app)

@pytest.fixture
def video(tmp_path):
    path = tmp_path / 'sample.avi'
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'MJPG'), 10, (64, 64))
    assert writer.isOpened()
    for value in (0, 0, 255, 255):
        for _ in range(10):
            writer.write(np.full((64,64,3), value, dtype=np.uint8))
    writer.release()
    return path

@pytest.mark.parametrize('difference,retained', [(9,2),(100,1)])
def test_processing(video,tmp_path,monkeypatch,difference,retained):
    monkeypatch.setattr(sys,'argv',[str(SCRIPT),'-i',str(video),'-s','1','-d',str(difference),'-o',str(tmp_path/'runs')])
    assert app.main()==0
    output=next((tmp_path/'runs').iterdir())
    manifest=json.loads((output/'log/presentation.json').read_text())
    assert {p.name for p in output.iterdir()} == {'png','pdf','log','mp4','mp3','txt'}
    assert all(p.is_dir() for p in output.iterdir())
    assert (output / manifest['local_video']).read_bytes() == video.read_bytes()
    assert all((output / f['frame']).is_file() for f in manifest['frames'])
    assert len(manifest['frames'])==retained
    assert len(PdfReader(output/'pdf/presentation.pdf').pages)==retained
    assert len(list(csv.DictReader((output/'log/presentation.csv').open())))==4
    assert len(list(output.glob('png/*.png')))==retained
    assert manifest['frames'][0]['start']==0
    assert manifest['frames'][-1]['end']==4
    assert manifest['transcript_status']=='not_requested'
    if retained==2: assert manifest['frames'][1]['start']==2

@pytest.mark.parametrize('args', [['-s','0'],['-d','101'],['-u','https://example.com'],['-i','missing.mp4']])
def test_invalid(args,monkeypatch):
    monkeypatch.setattr(sys,'argv',[str(SCRIPT),*args])
    assert app.main()!=0

def test_timestamp():
    assert app.timestamp(3661.125)=='01:01:01,125'

def test_explain(capsys):
    assert app.explain('all','markdown')==0
    assert '## extract_frames' in capsys.readouterr().out

def test_collision(tmp_path):
    assert app.create_output(tmp_path)!=app.create_output(tmp_path)

@pytest.mark.parametrize('level', [0, 3, 5, 9])
def test_logging(video, tmp_path, monkeypatch, capsys, level):
    monkeypatch.setattr(sys, 'argv', [str(SCRIPT), '-i', str(video), '-s', '1', '-o', str(tmp_path/'runs'), '-v', str(level)])
    assert app.main() == 0
    captured = capsys.readouterr()
    assert 'Sampled 4 frames' in captured.out
    assert ('Generating PDF' in captured.err) == (level >= 3)
    assert ('Frame progress' in captured.err) == (level >= 5)
    assert ('PDF page 1' in captured.err) == (level >= 9)
    assert ('sample 0.000s' in captured.err) == (level >= 6)
    assert 'Generating PDF' not in captured.out
    log = next((tmp_path/'runs').glob('*/log/utube2doc.log.*')).read_text()
    assert 'PDF page 1' in log
    if level == 0:
        assert not captured.err
    if level >= 3:
        for stage in ('Using local video', 'Extracting and comparing frames', 'Generating CSV', 'Generating JSON manifest', 'Transcription not requested', 'Application completed exit=0'):
            assert stage in captured.err

@pytest.mark.parametrize('white,expected', [(0,2),(60,1)])
def test_white_filter(video,tmp_path,monkeypatch,white,expected):
    monkeypatch.setattr(sys,'argv',[str(SCRIPT),'-i',str(video),'-s','1','-w',str(white),'-o',str(tmp_path/'runs')])
    assert app.main()==0
    output=next((tmp_path/'runs').iterdir())
    manifest=json.loads((output/'log/presentation.json').read_text())
    assert manifest['filter_counts']['retained']==expected
    rows=list(csv.DictReader((output/'log/presentation.csv').open()))
    if white:
        assert [r['reason'] for r in rows]==['white_background','white_background','retained','ssim']
        assert rows[0]['difference']==''
        assert manifest['frames'][0]['start']==2
    assert len(PdfReader(output/'pdf/presentation.pdf').pages)==expected


def test_translation_mock(tmp_path,monkeypatch):
    import types
    import logging
    for name in ('txt','log'):
        (tmp_path/name).mkdir()
    segments=[dict(start=0,end=1,text='Hello'),dict(start=1,end=2,text='World')]
    original=json.dumps(dict(language='en',segments=segments))
    source=tmp_path/'log/transcript.json'
    source.write_text(original)
    engine=types.SimpleNamespace(translate=lambda text:'JP '+text)
    en=types.SimpleNamespace(code='en',get_translation=lambda target:engine)
    ja=types.SimpleNamespace(code='ja')
    package=types.ModuleType('argostranslate')
    package.translate=types.SimpleNamespace(get_installed_languages=lambda:[en,ja])
    monkeypatch.setitem(sys.modules,'argostranslate',package)
    frames=[dict(start=0,end=2)]
    result=app.translate_transcript(tmp_path,['en','ja'],frames,logging.getLogger('test'))
    translated=json.loads((tmp_path/'log/transcript.en-ja.json').read_text())
    assert [(s['start'],s['end']) for s in translated['segments']]==[(0,1),(1,2)]
    assert source.read_text()==original
    assert frames[0]['translation']=='JP Hello JP World'
    assert all((tmp_path/p).is_file() for p in result['files'])
