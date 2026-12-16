"""사진 전처리와 좌표를 보존하는 영어 OCR입니다. 실행 작업은 함수/메서드를 명시적으로 호출할 때만 수행합니다."""
from .models import OCRPage
import csv
import io
import os
import subprocess

class OCRProcessor:
    """사진 보정과 Tesseract 영어 OCR을 수행하고 단어 좌표를 보존합니다."""

    @staticmethod
    def executable():
        return os.getenv('TESSERACT_CMD', 'tesseract')

    @staticmethod
    def languages():
        result = subprocess.run([tesseract_exe(), '--list-langs'], capture_output=True, text=True, timeout=20, check=True)
        languages = result.stdout.splitlines()[1:]
        if 'eng' not in languages:
            raise RuntimeError('Tesseract의 eng.traineddata를 찾을 수 없습니다.')
        return languages

    @staticmethod
    def process(data, number, rotation=0):
        from PIL import Image, ImageOps
        with Image.open(io.BytesIO(data), formats=['JPEG', 'PNG']) as image:
            image = ImageOps.exif_transpose(image).convert('RGB')
            if rotation:
                image = image.rotate(rotation, Image.Resampling.BICUBIC, expand=True, fillcolor='white')
            if image.width * image.height > 24000000:
                image.thumbnail((4800, 4800))
            encoded = io.BytesIO()
            image.save(encoded, format='PNG')
        args = [tesseract_exe(), 'stdin', 'stdout', '--oem', '1', '-l', 'eng', '--psm', '3', 'tsv']
        result = subprocess.run(args, input=encoded.getvalue(), capture_output=True, timeout=90, check=True)
        lines = {}
        for row in csv.DictReader(io.StringIO(result.stdout.decode('utf-8', errors='replace')), delimiter='\t'):
            word = (row.get('text') or '').strip()
            if row['level'] != '5' or not word:
                continue
            line = tuple((row[key] for key in ('block_num', 'par_num', 'line_num')))
            lines.setdefault(line, []).append({'word': word, 'confidence': float(row['conf']), 'bbox': [int(row[key]) for key in ('left', 'top', 'width', 'height')]})
        text, words, previous = ('', [], None)
        for line, entries in lines.items():
            if previous is not None:
                text += '\n\n' if previous[:2] != line[:2] else '\n'
            for index, entry in enumerate(entries):
                if index:
                    text += ' '
                start = len(text)
                text += entry['word']
                words.append({**entry, 'start': start, 'end': len(text)})
            previous = line
        return OCRPage(number, text, text, words)
tesseract_exe = OCRProcessor.executable
tesseract_languages = OCRProcessor.languages
ocr_page = OCRProcessor.process
