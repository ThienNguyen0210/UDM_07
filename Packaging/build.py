"""Build a per-user Windows x64 installer from a clean Python environment."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / 'build'


def icon():
    image = Image.new('RGBA', (256, 256))
    pen = ImageDraw.Draw(image)
    pen.rounded_rectangle((4, 4, 251, 251), 52, '#101318', outline='#353c49', width=5)
    for x, y, height in [(58, 133, 48), (112, 85, 65), (166, 112, 39)]:
        pen.rounded_rectangle((x, y, x + 30, y + height), 6, '#fcd535')
        pen.line((x + 15, y - 23, x + 15, y + height + 23), fill='#fcd535', width=6)
    pen.polygon([(155, 67), (209, 39), (201, 90)], fill='#14c784')
    path = BUILD / 'market.ico'
    image.save(path, sizes=[(n,n) for n in (16, 24, 32, 48, 64, 128, 256)])
    return path


def build(version):
    if not re.fullmatch(r'\d{1,4}\.\d{1,4}\.\d{1,4}', version):
        raise ValueError('Expected major.minor.build')
    os.chdir(ROOT)
    BUILD.mkdir(exist_ok=True)
    compiler = os.environ.get('ISCC') or shutil.which('ISCC') or r'C:\Program Files (x86)\Inno Setup 6\ISCC.exe'
    if not Path(compiler).is_file():
        sys.exit('Set ISCC to the path of the Inno Setup compiler (ISCC.exe)')
    # Prime and bundle the verified tokenizer vocabulary for offline use.
    import tiktoken
    cache = BUILD / 'tokens'
    os.environ['TIKTOKEN_CACHE_DIR'] = str(cache)
    tiktoken.get_encoding('o200k_base')
    logo = icon()
    metadata = BUILD / 'version.txt'
    metadata.write_text(version, encoding='ascii')
    subprocess.run([sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--windowed',
                    '--onedir', '--log-level', 'WARN', '--name', 'MarketPulse', '--specpath', str(BUILD),
                    '--icon', str(logo), '--add-data', f'{logo};.', '--add-data', f'{metadata};.',
                    '--add-data', f'{cache};tokens', '--hidden-import', 'tiktoken_ext.openai_public',
                    '--collect-submodules', 'mistune', str(ROOT / 'Code/app.py')], check=True)
    subprocess.run([compiler, '/Qp', '/DAppVersion=' + version, 'Packaging/installer.iss'], check=True)
    print(ROOT / 'dist/MarketPulse-Setup.exe')


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--version', default='1.0.0')
    build(parser.parse_args().version)
