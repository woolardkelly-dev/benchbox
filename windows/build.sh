#!/bin/sh
# Builds BenchBoxSetup.exe (the one file people download) with the tray app inside it.
# Needs Go 1.24 or newer and go-winres (go install github.com/tc-hib/go-winres@v0.3.3). Runs on Linux, Mac or Windows.
set -eu
cd "$(dirname "$0")"
V=$(cat ../app/VERSION)
python3 - <<PY
from PIL import Image
im = Image.open('../app/icon-512.png').convert('RGBA')
im.save('benchbox.ico', sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)], bitmap_format='bmp')
PY
cp benchbox.ico tray/ && cp benchbox.ico setup/
W=$(go env GOPATH)/bin/go-winres
res() { (cd "$1" && shift && "$W" simply --arch amd64 --product-name BenchBox --product-version "$V" --file-version "$V" \
  --copyright "Kelly's Workbench" --icon ../../app/icon-512.png "$@"); }
res tray --manifest gui --file-description "BenchBox tray icon" --original-filename BenchBox.exe
res setup --manifest cli --admin --file-description "BenchBox setup" --original-filename BenchBoxSetup.exe
sed -i "s/Version   = \"[^\"]*\"/Version   = \"$V\"/" shared/shared.go
export GOOS=windows GOARCH=amd64 CGO_ENABLED=0 GOTOOLCHAIN=local
go build -trimpath -ldflags "-s -w -H windowsgui" -o setup/BenchBox.exe ./tray
go build -trimpath -ldflags "-s -w" -o BenchBoxSetup.exe ./setup
rm -f setup/BenchBox.exe
ls -l BenchBoxSetup.exe
