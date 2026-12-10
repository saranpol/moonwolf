#!/usr/bin/env python3
"""voice.py [mood ...] — render tools/lines.json to site/audio/<mood>/<lang>/<key>.mp3 with Cloud TTS Chirp3-HD.

Chirp3-HD is a reading voice (no prompt), so it cannot ad-lib. One request per line, cached by text hash in
~/.cache/moonwolf-tts, so only edited lines are re-voiced. Prints the characters billed this run (the Chirp3-HD
free tier is 1M characters a month; the whole script is ~25K for all moods and both languages).
"""
import hashlib, json, os, subprocess, sys, warnings
warnings.filterwarnings('ignore')
os.environ.pop('GOOGLE_APPLICATION_CREDENTIALS', None)   # points at a missing file on this Mac; ADC works without it
HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, '..', 'site')
CACHE = os.path.expanduser('~/.cache/moonwolf-tts'); os.makedirs(CACHE, exist_ok=True)
spec = json.load(open(os.path.join(HERE, 'lines.json'), encoding='utf-8'))
_cli = []

def synth(text, lang, voice, rate):
    from google.cloud import texttospeech as g
    import google.auth
    if not _cli:
        creds, _ = google.auth.default(quota_project_id='pae-verr'); _cli.append(g.TextToSpeechClient(credentials=creds))
    r = _cli[0].synthesize_speech(input=g.SynthesisInput(text=text),
                                  voice=g.VoiceSelectionParams(language_code=lang, name=f'{lang}-Chirp3-HD-{voice}'),
                                  audio_config=g.AudioConfig(audio_encoding=g.AudioEncoding.LINEAR16, sample_rate_hertz=24000, speaking_rate=rate))
    return r.audio_content[44:] if r.audio_content[:4] == b'RIFF' else r.audio_content

moods = sys.argv[1:] or list(spec['moods'])
billed = 0
for mood in moods:
    m = spec['moods'][mood]
    for lang, code, voice in (('th', 'th-TH', m['voice_th']), ('en', 'en-US', m['voice_en'])):
        out = os.path.join(SITE, 'audio', mood, lang); os.makedirs(out, exist_ok=True)
        for key, per in spec['lines'].items():
            text = per[mood][lang]
            h = hashlib.md5(f'{code}|{voice}|{m["rate"]}|{text}'.encode()).hexdigest()
            pcm = os.path.join(CACHE, h + '.pcm')
            if not os.path.exists(pcm):
                open(pcm, 'wb').write(synth(text, code, voice, m['rate'])); billed += len(text)
            mp3 = os.path.join(out, key + '.mp3')
            # trim leading/trailing silence, short fade, loudness to about -16 LUFS, mono 48 kbps
            subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 's16le', '-ar', '24000', '-ac', '1', '-i', pcm, '-af',
                            'silenceremove=start_periods=1:start_threshold=-50dB,areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse,'
                            'loudnorm=I=-16:TP=-1.5:LRA=11,afade=t=in:d=0.02,apad=pad_dur=0.25',
                            '-ar', '24000', '-ac', '1', '-c:a', 'libmp3lame', '-b:a', '48k', mp3], check=True)
        print(f'{mood}/{lang}: {len(spec["lines"])} clips', file=sys.stderr)
print('characters billed this run:', billed)
