#!/bin/sh
# Run from web/video after rendering the TrailerFilm master.
set -eu
rules=../shared/assets/rules
clip="$rules/minigames.mp4"
./node_modules/.bin/remotion render src/index.ts MiniGames "$clip" --codec=h264 --crf=20
ffmpeg -loglevel error -y -ss 3.5 -i "$clip" -frames:v 1 -q:v 3 "$rules/minigames_poster.jpg"
ffmpeg -loglevel error -y -i out/trailer_film.mp4 -i "$clip" \
  -filter_complex '[0:v]scale=1280:720,setsar=1[intro];[intro][1:v]concat=n=2:v=1:a=0[film]' \
  -map '[film]' -map 0:a -af apad -shortest -c:v libx264 -crf 22 -pix_fmt yuv420p \
  -c:a aac -b:a 128k -movflags +faststart ../shared/assets/trailer/trailer.mp4
