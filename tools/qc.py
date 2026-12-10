#!/usr/bin/env python3
"""qc.py <mood> <lang> [key ...] — local Whisper hears every clip and compares it with its own script line.

Run with the STT venv:  ~/.config/aitoldyou/venv-stt/bin/python tools/qc.py host th
(the whisper slot is RAM-gated automatically by the heavy shim). Prints one row per clip: score (0-1 character
similarity after stripping spaces/punctuation), FAIL under 0.55, and what Whisper heard. Exit 1 if any clip fails.
Writes the verdicts to ~/.cache/moonwolf-tts/qc_<mood>_<lang>.tsv.
"""
import difflib, json, os, re, sys
import mlx_whisper
HERE = os.path.dirname(os.path.abspath(__file__))
spec = json.load(open(os.path.join(HERE, 'lines.json'), encoding='utf-8'))
mood, lang = sys.argv[1], sys.argv[2]
keys = sys.argv[3:] or list(spec['lines'])
norm = lambda s: re.sub(r'[\s\.\,\!\?\-…"\'’]+', '', s.lower())
bad, rows = 0, []
for k in keys:
    f = os.path.join(HERE, '..', 'site', 'audio', mood, lang, k + '.mp3')
    if not os.path.exists(f):
        rows.append((k, 'MISSING', '')); bad += 1; continue
    heard = mlx_whisper.transcribe(f, path_or_hf_repo='mlx-community/whisper-large-v3-turbo', language=lang,
                                   condition_on_previous_text=False)['text'].strip()
    score = difflib.SequenceMatcher(None, norm(spec['lines'][k][mood][lang]), norm(heard)).ratio()
    ok = score >= 0.55
    bad += not ok
    rows.append((k, f'{score:.2f}' + ('' if ok else ' FAIL'), heard))
    print(f'{k:16} {rows[-1][1]:10} {heard}', flush=True)
with open(os.path.expanduser(f'~/.cache/moonwolf-tts/qc_{mood}_{lang}.tsv'), 'w', encoding='utf-8') as fh:
    fh.writelines('\t'.join(r) + '\n' for r in rows)
print(f'{len(keys) - bad}/{len(keys)} pass')
sys.exit(1 if bad else 0)
