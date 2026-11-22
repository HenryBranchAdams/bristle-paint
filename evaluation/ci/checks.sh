#!/usr/bin/env bash
# Keep individual outcomes and raw logs even if a previous check failed.
set -u
tier=$1
out=$2
mkdir -p "$out"
failed=0
check() {
    local name=$1 seconds=$2 code status
    shift 2
    echo "- $name: running" >> "$out/checks.md"
    timeout --kill-after=10 "$seconds" "$@" > "$out/$name.log" 2>&1
    code=$?
    case "$code" in
        0) status=pass ;;
        124|137) status=timeout; failed=1 ;;
        *) status="failure (exit $code)"; failed=1 ;;
    esac
    echo "- $name: **$status** · $name.log" >> "$out/checks.md"
    return "$code"
}
check harness 180 python -m unittest discover -s evaluation
check ci-policy 120 python -m unittest discover -s evaluation/ci
check live-python 240 python -m unittest discover -s integrations/web-viewer/live -v
check live-node 60 node --test integrations/web-viewer/live/test_client.mjs
viewer=integrations/web-viewer
if check viewer-install 180 npm --prefix "$viewer" ci --no-audit --no-fund; then
    check viewer-tests 120 npm --prefix "$viewer" test
    check viewer-build 120 npm --prefix "$viewer" run build
else
    echo "- Viewer tests/build: unrun (installation failed)" >> "$out/checks.md"
fi
if [[ $tier == full ]]; then
    check root-tests 900 python -m unittest discover -s tests
    check regress 1200 python paint.py regress --output "$out/regression.json"
else
    echo "- Full root tests and regress: unselected (manual full)" >> "$out/checks.md"
fi
echo "- Browser/WebGL and physical GPU: unrun (manual platform checks). Paid authoring: unselected." >> "$out/checks.md"
exit "$failed"
