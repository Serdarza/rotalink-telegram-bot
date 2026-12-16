#!/usr/bin/env bash
# state/ ve media/ değişikliklerini repoya geri yazar (Instagram medyayı buradan okur).
set -e
git config user.name "rotalink-bot"
git config user.email "rotalink-bot@users.noreply.github.com"
git add -A state media outbox
if git diff --cached --quiet; then exit 0; fi
git commit -q -m "$1"
for i in 1 2 3; do
  git pull -q --rebase && git push -q && exit 0
  sleep 3
done
exit 1
