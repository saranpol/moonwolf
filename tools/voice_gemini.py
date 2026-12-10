#!/usr/bin/env python3
"""voice_gemini.py <mood> <lang> [--model M] [--chunk N] [--only key,key] — directed narration on the FREE Gemini key.

Why not Cloud TTS: the Cloud TTS API is switched off on pae-verr (owner's 21 Nov zero-spend rule: never Cloud TTS
or billed keys). The free AI Studio key gives the same voices with real direction, but only ~10 requests a day
per model, so lines are voiced in chunks (one request = N lines read as separate paragraphs) and cut apart at the
longest pauses. Every clip is then checked by local Whisper against its own line (tools/qc.py) before it ships.

Writes raw takes to ~/.cache/moonwolf-tts/<mood>_<lang>_<i>.wav and clips to site/audio/<mood>/<lang>/<key>.mp3.
"""
import argparse, json, os, re, subprocess, sys, wave, warnings
import numpy as np
warnings.filterwarnings('ignore')
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.abspath(os.path.join(HERE, '..', '..', '..', 'video', 'story')))
from tts_client import client, next_free_key, note_synth, strip_wav_header   # free-key rotation + shared ledger
from google.genai import types

SITE = os.path.join(HERE, '..', 'site')
CACHE = os.path.expanduser('~/.cache/moonwolf-tts'); os.makedirs(CACHE, exist_ok=True)
spec = json.load(open(os.path.join(HERE, 'lines.json'), encoding='utf-8'))
NOTES = {
    'spooky': {'th': 'A Thai village elder telling an old folk tale by a campfire at night. Low, gravelly, slow and hushed, '
                     'with gentle suspense. Native Thai, natural, never shouting.',
               'en': 'An old storyteller telling a folk tale by a campfire at night. Low, gravelly, slow, hushed, gentle suspense.'},
    'host':   {'th': 'A cheeky, high-energy Thai party host (พี่ป่วน) running a game night with friends. Fast, playful, '
                     'teasing, smiling voice, casual spoken Thai.',
               'en': 'A cheeky, high-energy party host running a game night with friends. Quick, playful, teasing, smiling.'},
    'queen':  {'th': 'A regal Moon Queen narrating a fairy tale. Calm, commanding, elegant, mature, measured pace, '
                     'formal storybook Thai.',
               'en': 'A regal Moon Queen narrating a fairy tale. Calm, commanding, elegant, mature, measured.'},
}
VOICE = {'spooky': 'Algenib', 'host': 'Fenrir', 'queen': 'Gacrux'}


def take(text, mood, lang, model):
    notes = NOTES[mood][lang] + ('\nRead each paragraph as a separate line, and leave a long silent pause of about '
                                 'two seconds between paragraphs.')
    if model == 'gemini-3.1-flash-tts-preview':   # the layout that never leaked on 3.1 (story/narrate2.py)
        prompt = ('Voice direction follows. Do not speak any of it. Speak only the text after SCRIPT:.\n' + notes + '\nSCRIPT:\n' + text)
    else:                                          # Google's director layout (3.8 leaked with the one above)
        prompt = ('# AUDIO PROFILE: party game narrator\n\n### DIRECTOR\'S NOTES\n' + notes + '\n\n#### TRANSCRIPT\n' + text)
    kf = next_free_key(model)[0]
    cli = client(None, model)
    r = cli.models.generate_content(model=model, contents=prompt, config=types.GenerateContentConfig(
        response_modalities=['AUDIO'], speech_config=types.SpeechConfig(voice_config=types.VoiceConfig(
            prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=VOICE[mood])))))
    note_synth(model, key=kf)                        # a blocked answer still spends the request
    c = r.candidates[0] if r.candidates else None
    if not c or not c.content or not c.content.parts:
        raise SystemExit(f'NO AUDIO: finish={getattr(c, "finish_reason", None)} feedback={r.prompt_feedback}')
    pcm = strip_wav_header(c.content.parts[0].inline_data.data)
    return np.frombuffer(pcm, dtype=np.int16)


def split(x, texts, sr=24000):
    """Cut a take into len(texts) clips. Candidates are pauses >= 0.24 s (20 ms frames under -42 dBFS); a DP picks
    the cuts that favour long pauses AND clip lengths close to each line's share of the take (by script length).
    Plain "n-1 longest pauses" mis-cut 3.8-lite takes, whose line breaks are barely longer than '...' pauses."""
    n = len(texts); f = sr // 50
    frames = x[:len(x) // f * f].astype(np.float32).reshape(-1, f)
    quiet = 20 * np.log10(np.sqrt((frames ** 2).mean(1)) / 32768 + 1e-9) < -42
    cand, i = [], 0
    while i < len(quiet):
        if quiet[i]:
            j = i
            while j < len(quiet) and quiet[j]: j += 1
            if i > 0 and j < len(quiet) and j - i >= 12: cand.append(((i + j) / 2 * 0.02, (j - i) * 0.02))
            i = j
        else: i += 1
    if len(cand) < n - 1: return None, []
    T = len(x) / sr
    w = [len(re.sub(r'[\s\.\,\!\?…]', '', t)) + 6 * t.count('...') + 4 for t in texts]
    e = [T * v / sum(w) for v in w]
    pos = [0.0] + [c[0] for c in cand] + [T]; gap = [0.0] + [c[1] for c in cand] + [0.0]
    m = len(pos); INF = 1e18
    # best[k][j]: cost with the k-th cut at candidate j (j=0 is the start)
    best = [[INF] * m for _ in range(n + 1)]; back = [[-1] * m for _ in range(n + 1)]
    best[0][0] = 0
    for k in range(1, n + 1):
        js = [m - 1] if k == n else range(1, m - 1)
        for j in js:
            for p in range(0 if k == 1 else 1, j):
                if best[k - 1][p] >= INF: continue
                d = pos[j] - pos[p]
                c = best[k - 1][p] + 3 * ((d - e[k - 1]) / e[k - 1]) ** 2 - 2 * gap[j]
                if c < best[k][j]: best[k][j] = c; back[k][j] = p
    cuts, j = [], m - 1
    for k in range(n, 0, -1):
        cuts.append(j); j = back[k][j]
    cuts = sorted(cuts)
    edges = [0] + [int(pos[c] * sr) for c in cuts]
    return [x[edges[k]:edges[k + 1]] for k in range(n)], [round(gap[c], 2) for c in cuts[:-1]]


def save(seg, path):
    tmp = path + '.wav'
    with wave.open(tmp, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(seg.astype(np.int16).tobytes())
    subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', tmp, '-af',
                    'silenceremove=start_periods=1:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse,'
                    'loudnorm=I=-16:TP=-1.5:LRA=11,afade=t=in:d=0.02,apad=pad_dur=0.25',
                    '-ar', '24000', '-ac', '1', '-c:a', 'libmp3lame', '-b:a', '48k', path], check=True)
    os.remove(tmp)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('mood'); ap.add_argument('lang')
    ap.add_argument('--model', default='gemini-3.1-flash-tts-preview')
    ap.add_argument('--chunk', type=int, default=19)
    ap.add_argument('--only', default='')
    a = ap.parse_args()
    keys = a.only.split(',') if a.only else list(spec['lines'])
    out = os.path.join(SITE, 'audio', a.mood, a.lang); os.makedirs(out, exist_ok=True)
    for c0 in range(0, len(keys), a.chunk):
        ks = keys[c0:c0 + a.chunk]
        raw = os.path.join(CACHE, f'{a.mood}_{a.lang}_{"-".join(ks)[:80]}.wav')
        if os.path.exists(raw):
            with wave.open(raw) as w: x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16)
        else:
            x = take('\n\n'.join(spec['lines'][k][a.mood][a.lang] for k in ks), a.mood, a.lang, a.model)
            with wave.open(raw, 'wb') as w:
                w.setnchannels(1); w.setsampwidth(2); w.setframerate(24000); w.writeframes(x.tobytes())
        segs, gaps = split(x, [spec['lines'][k][a.mood][a.lang] for k in ks])
        print(f'{a.mood}/{a.lang} chunk {c0 // a.chunk}: {len(x) / 24000:.1f}s, cut gaps {gaps}', file=sys.stderr)
        if segs is None:
            print('  SPLIT FAILED (not enough pauses); raw kept at', raw, file=sys.stderr); continue
        for k, s in zip(ks, segs):
            save(s, os.path.join(out, k + '.mp3'))
            print(f'  {k}: {len(s) / 24000:.1f}s', file=sys.stderr)
