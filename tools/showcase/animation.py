# Copyright (C) 2026 cheer
# SPDX-License-Identifier: AGPL-3.0-only
"""Encode a short walk-through from the offline Playwright frames."""
from pathlib import Path
import json
import sys
from PIL import Image

source=Path(sys.argv[1])
durations=json.loads((source/'delays.json').read_text('utf8'))
frames=[]
for i in range(len(durations)):
    with Image.open(source/f'{i}.png') as frame:
        frame=frame.convert('RGB').resize((960,640),Image.Resampling.LANCZOS)
        frames.append(frame.quantize(colors=175, dither=Image.Dither.NONE))
asset=Path(__file__).resolve().parents[2]/'docs/assets/demo.gif'
frames[0].save(asset,save_all=True,append_images=frames[1:],duration=durations,loop=0,optimize=True)
print('Animation:',len(frames),'frames;',asset.stat().st_size,'bytes')
