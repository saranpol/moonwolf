#!/usr/bin/env python3
"""align.py <mood> <lang> <raw.wav> <key,key,...> — re-cut a multi-line take using Whisper word times.

Run in the STT venv: ~/.config/aitoldyou/venv-stt/bin/python tools/align.py host th ~/.cache/moonwolf-tts/<take>.wav k1,k2
Whisper hears the whole take with word timestamps; the script is matched to the transcript character by character,
each line boundary gets a time, and the cut snaps to the nearest pause (>= 0.12 s) within 1.2 s. Thai word times
drift up to ~1 s, the pause snap absorbs that. Then run qc.py on the keys.
"""
import difflib, json, os, re, subprocess, sys, wave
import numpy as np
import mlx_whisper
HERE = os.path.dirname(os.path.abspath(__file__))
spec = json.load(open(os.path.join(HERE, 'lines.json'), encoding='utf-8'))
mood, lang, raw, keys = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4].split(',')
norm = lambda s: re.sub(r'[\s\.\,\!\?\-…"\'’]+', '', s.lower())
SR = 24000
with wave.open(raw) as w: x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
T = len(x) / SR

r = mlx_whisper.transcribe(raw, path_or_hf_repo='mlx-community/whisper-large-v3-turbo', language=lang,
                           word_timestamps=True, condition_on_previous_text=False)
chars, times = [], []
for seg in r['segments']:
    for wd in seg.get('words', []):
        t = norm(wd['word'])
        for i, ch in enumerate(t):
            chars.append(ch); times.append(wd['start'] + (wd['end'] - wd['start']) * (i + 0.5) / max(1, len(t)))
heard = ''.join(chars)
lines = [norm(spec['lines'][k][mood][lang]) for k in keys]
script = ''.join(lines)
bounds, acc = [], 0
for l in lines[:-1]:
    acc += len(l); bounds.append(acc)
sm = difflib.SequenceMatcher(None, script, heard, autojunk=False)
blocks = sm.get_matching_blocks()


def to_time(si):
    # nearest matched script char to boundary si -> its transcript time
    best = None
    for a, b, size in blocks:
        for off in (0, size - 1):
            if size and (best is None or abs(a + off - si) < abs(best[0] - si)):
                best = (a + off, b + off)
    a, b = best
    return times[min(b, len(times) - 1)] if times else T * si / len(script)


# pauses
f = SR // 50
fr = x[:len(x) // f * f].astype(np.float32).reshape(-1, f)
quiet = 20 * np.log10(np.sqrt((fr ** 2).mean(1)) / 32768 + 1e-9) < -42
pauses, i = [], 0
while i < len(quiet):
    if quiet[i]:
        j = i
        while j < len(quiet) and quiet[j]: j += 1
        if i > 0 and j < len(quiet) and j - i >= 6: pauses.append(((i + j) / 2 * 0.02, (j - i) * 0.02))
        i = j
    else: i += 1

cuts = []
for bi in bounds:
    # time just after the last char of the previous line
    t_end = to_time(bi - 1); t_next = to_time(bi)
    t = (t_end + t_next) / 2
    near = [p for p in pauses if abs(p[0] - t) < 1.2 and (not cuts or p[0] > cuts[-1] + 0.5)]
    pick = max(near, key=lambda p: p[1] - 0.5 * abs(p[0] - t))[0] if near else t
    cuts.append(pick)
edges = [0] + [int(c * SR) for c in cuts] + [len(x)]
out = os.path.join(HERE, '..', 'site', 'audio', mood, lang)
for k, a, b in zip(keys, edges, edges[1:]):
    seg = x[a:b]; path = os.path.join(out, k + '.mp3'); tmp = path + '.wav'
    with wave.open(tmp, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes(seg.tobytes())
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', tmp, '-af',
                    'silenceremove=start_periods=1:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse,'
                    'loudnorm=I=-16:TP=-1.5:LRA=11,afade=t=in:d=0.02,apad=pad_dur=0.25',
                    '-ar', '24000', '-ac', '1', '-c:a', 'libmp3lame', '-b:a', '48k', path], check=True)
    os.remove(tmp)
    print(f'{k:16} {(b - a) / SR:5.1f}s')
