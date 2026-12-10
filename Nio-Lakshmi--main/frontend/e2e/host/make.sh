#!/bin/sh
# Builds clean.html and aggressive.html from the shared body.
cd "$(dirname "$0")"
page() { # $1 = extra head, $2 = file, $3 = html attrs
cat > "$2" <<HTML
<!doctype html><html lang="en" $3><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Host page</title>
<style>body{font-family:Georgia,serif;margin:0;background:#fff;color:#222} #site-header{background:#123;color:#fff;padding:12px} a{color:#9cf}</style>$1</head><body>
$(cat body.html)
<script src="host.js"></script>
<script src="${WIDGET_SRC:-/widget.js}" data-api-url="${API_URL:-http://127.0.0.1:8000}" defer></script>
</body></html>
HTML
}
page "" clean.html
page '<link rel="stylesheet" href="aggressive.css"><style>@import url("aggressive.css");</style>' aggressive.html 'dir="rtl"'
