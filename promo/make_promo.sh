#!/bin/zsh
set -e
ROOT="/Users/changnum/POL/paeverr/.claude/worktrees/agent-a4f96920962232115/scripts/games/moonwolf"
TMP="$ROOT/promo/tmp"; mkdir -p "$TMP"
colors=(0x101827 0x15243c 0x241c36 0x182f3b 0x101827)
texts=('คืนนี้ ใครจะรอด?' 'โทรศัพท์เครื่องเดียว|เป็นพิธีกรทั้งคืน' 'ทุกคนได้บทลับ|ยกเว้น... สายลับ' 'ใบ้ให้เนียน|ก่อนวงจะจับได้' 'หมาป่าคืนจันทร์|เล่นฟรีที่ wolf.fa.fan')
files=(ww_intro spy_intro spy_clues spy_caught village_win)
for i in {1..5}; do
  d=$(ffprobe -v error -show_entries format=duration -of default=nk=1:nw=1 "$ROOT/site/audio/host/th/${files[$i]}.mp3")
  IFS='|' read -r line1 line2 <<< "${texts[$i]}"
  cat > "$TMP/s$i.svg" <<SVG
<svg xmlns="http://www.w3.org/2000/svg" width="1080" height="1920" viewBox="0 0 1080 1920">
<defs><radialGradient id="g" cx="60%" cy="40%"><stop stop-color="#33496e" stop-opacity=".75"/><stop offset="1" stop-color="#${colors[$i]#0x}" stop-opacity="0"/></radialGradient></defs>
<rect width="1080" height="1920" fill="#${colors[$i]#0x}"/><rect width="1080" height="1920" fill="url(#g)"/>
<circle cx="150" cy="340" r="92" fill="#f4c95d" opacity=".12"/><circle cx="900" cy="1450" r="220" fill="#79b8ff" opacity=".08"/>
<rect x="0" y="0" width="1080" height="16" fill="#f4c95d"/><text x="60" y="105" fill="#f4c95d" font-family="Thonburi" font-size="28" letter-spacing="2">MOONWOLF  /  หมาป่าคืนจันทร์</text>
<text x="540" y="895" text-anchor="middle" fill="#eef3ff" font-family="Thonburi" font-size="82" font-weight="bold">${line1}</text>
<text x="540" y="1005" text-anchor="middle" fill="#eef3ff" font-family="Thonburi" font-size="82" font-weight="bold">${line2}</text>
<text x="540" y="1785" text-anchor="middle" fill="#9caac4" font-family="Thonburi" font-size="28">เสียงบรรยายภาษาไทย · เล่นด้วยโทรศัพท์เครื่องเดียว</text>
</svg>
SVG
  /opt/homebrew/bin/rsvg-convert -w 1080 -h 1920 "$TMP/s$i.svg" -o "$TMP/s$i.png"
  ffmpeg -hide_banner -loglevel error -y -loop 1 -i "$TMP/s$i.png" -t "$d" -an -c:v libx264 -pix_fmt yuv420p -preset veryfast "$TMP/v$i.mp4"
done
printf "file '%s'\n" "$TMP/v1.mp4" "$TMP/v2.mp4" "$TMP/v3.mp4" "$TMP/v4.mp4" "$TMP/v5.mp4" > "$TMP/vlist.txt"
printf "file '%s'\n" "$ROOT/site/audio/host/th/ww_intro.mp3" "$ROOT/site/audio/host/th/spy_intro.mp3" "$ROOT/site/audio/host/th/spy_clues.mp3" "$ROOT/site/audio/host/th/spy_caught.mp3" "$ROOT/site/audio/host/th/village_win.mp3" > "$TMP/alist.txt"
ffmpeg -hide_banner -loglevel error -y -f concat -safe 0 -i "$TMP/alist.txt" -c:a pcm_s16le "$TMP/voice.wav"
ffmpeg -hide_banner -loglevel error -y -f concat -safe 0 -i "$TMP/vlist.txt" -i "$TMP/voice.wav" -filter_complex "[1:a]apad=pad_dur=1,volume=1.0[voice];aevalsrc=0.018*sin(2*PI*196*t)+0.010*sin(2*PI*293.66*t):s=48000:d=34.5[bed];[bed]lowpass=f=900,volume=0.55[bed2];[voice][bed2]amix=inputs=2:duration=first:dropout_transition=0,loudnorm=I=-16:TP=-1.5:LRA=11[a]" -map 0:v -map '[a]' -t 33.67 -r 30 -c:v libx264 -preset medium -crf 20 -pix_fmt yuv420p -c:a aac -b:a 128k -movflags +faststart "$ROOT/promo/moonwolf-promo-vertical.mp4"
rm -rf "$TMP"
printf 'wrote %s\n' "$ROOT/promo/moonwolf-promo-vertical.mp4"
