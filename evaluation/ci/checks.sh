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
check replay-ground 120 python tests/test_relief_replay.py ReliefReplay.test_legacy_repair_uses_the_whole_scan_before_cropping
check live-python 240 python -m unittest discover -s integrations/web-viewer/live -v
check live-node 60 node --test integrations/web-viewer/live/test_client.mjs
viewer=integrations/web-viewer
if [[ ${BRISTLE_VIEWER_PREPARED:-0} == 1 ]] ||
   check viewer-install 180 npm --prefix "$viewer" ci --no-audit --no-fund; then
    check viewer-tests 120 npm --prefix "$viewer" test
    check viewer-build 120 npm --prefix "$viewer" run build
else
    echo "- Viewer tests/build: unrun (installation failed)" >> "$out/checks.md"
fi
if [[ $tier == full || $tier == companions ]]; then
    check backing-registration 180 python outputs/paint-physics/bench/registered_backing_checks.py "$out/backing-registration.json"
    check authoring-pilot 180 python evaluation/authoring/test_pilot.py -v
    if [[ -n ${BRISTLE_CHROMIUM:-} && -x $BRISTLE_CHROMIUM ]]; then
        check authoring-browser 240 python evaluation/authoring/test_visual_review.py -v
    else
        echo "- Authoring browser: optional unavailable (set BRISTLE_CHROMIUM to an installed Chromium)." >> "$out/checks.md"
    fi
fi
if [[ $tier == full ]]; then
    check root-tests 900 python -m unittest discover -s tests
else
    echo "- Full root tests and public regress: unselected (manual full)" >> "$out/checks.md"
fi
echo "- Browser coverage is listed in the evaluation receipt and the authoring check above. Hardware GPU and paid authoring: unselected." >> "$out/checks.md"
exit "$failed"
