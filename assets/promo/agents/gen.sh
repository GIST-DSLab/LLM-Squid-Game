#!/bin/zsh
# Generate one sprite per prompt with the Codex image tool, four at a time. usage: gen.sh [name ...]
# Every prompt gets the character (Image 1) and the coin model (Image 2); ref/pose_<name>.png, if there, is Image 3.
cd "${0:A:h}"
if [[ $1 == --one ]]; then
  n=$2; pose=(); [[ -f ref/pose_$n.png ]] && pose=(--image ref/pose_$n.png)
  CODEX_HOME=$HOME/.codex codex exec --skip-git-repo-check -s workspace-write --image ref/stand_blue.png --image ref/coins.png $pose - < prompts/$n.txt > logs/$n.txt 2>&1
  echo "$n exit $?"; exit
fi
names=("$@"); [[ ${#names} -eq 0 ]] && names=(${$(ls prompts)%.txt})
print -l $names | xargs -P 4 -n 1 "${0:A}" --one
