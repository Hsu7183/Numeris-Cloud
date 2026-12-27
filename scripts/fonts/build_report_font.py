"""Rebuild the bundled Noto Sans TC Light subset when adding new report labels.

Run with fontTools 4.69.1 and the path to NotoSansTC[wght].ttf from
https://github.com/google/fonts/tree/main/ofl/notosanstc
Upstream Git blob 82943579ad39c281212df8f14ac999824694a6ab, SIL OFL 1.1.
Only the resulting TTF is needed to print the reports.
"""
from pathlib import Path
import sys

from fontTools import subset
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont


def build(source):
    folder = Path(__file__).resolve().parent
    chars = set(range(32, 127))
    for path in folder.parent.iterdir():
        if path.suffix in ('.py', '.cjs') and ('report' in path.name or 'daily' in path.name):
            chars.update(ord(c) for c in path.read_text(encoding='utf-8') if ord(c) > 127)
    font = TTFont(source, recalcTimestamp=False)
    missing = chars.difference(font.getBestCmap())
    if missing:
        raise ValueError(f'Missing characters: {sorted(map(chr, missing))}')
    options = subset.Options()
    options.layout_features = []
    options.name_IDs += [13, 14]
    sub = subset.Subsetter(options)
    sub.populate(unicodes=chars)
    sub.subset(font)
    instantiateVariableFont(font, {'wght': 300}, inplace=True, updateFontNames=True)
    font.save(folder / 'NotoSansTC-Light.ttf')


if __name__ == '__main__':
    build(sys.argv[1])
