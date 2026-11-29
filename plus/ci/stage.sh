#!/bin/bash
# Titanium+ : one build stage on a free GitHub-hosted runner.
#
# A full Chromium build takes longer than the 6 h job limit, so the build is
# split into stages. Each stage compiles until its time budget runs out, then
# saves the whole build tree (compressed, in parts) to a private draft release.
# The next stage restores it and continues where the previous one stopped.
#
# Usage: plus/ci/stage.sh <arch: arm64|x64> <stage number>
# Env:   RUN_ID, GITHUB_REPOSITORY, GH_TOKEN, JOB_START (epoch seconds),
#        VANADIUM_REF (optional), TPLUS_KEYS (signing keys secret)

set -euo pipefail

ARCH=$1
STAGE=$2
ROOT=$(pwd)
PLUS=$ROOT/plus
CACHE_TAG="build-cache-$RUN_ID-$ARCH"
JOB_LIMIT_MIN=${JOB_LIMIT_MIN:-350}     # GitHub kills jobs at 360 min
SAVE_MARGIN_MIN=${SAVE_MARGIN_MIN:-45}  # time reserved to save the tree
JOB_START=${JOB_START:-$(date +%s)}

log() { echo "::notice::[Titanium+ $ARCH stage $STAGE] $*"; }
out() { echo "$1=$2" >> "${GITHUB_OUTPUT:-/dev/null}"; }

out done false

# ---------------------------------------------------------------- keys
# The APK signing key and the uBlock Origin packing key come from the
# TPLUS_KEYS repository secret (base64 of a tar with the key files).
KEYS="$RUNNER_TEMP/tplus-keys"
if [ -z "${TPLUS_KEYS:-}" ]; then
  echo "::error::Falta o segredo TPLUS_KEYS (Settings > Secrets and variables > Actions)."
  exit 1
fi
mkdir -p "$KEYS" && chmod 700 "$KEYS"
printf '%s' "$TPLUS_KEYS" | base64 -d | tar -x -C "$KEYS"
export TPLUS_KEY_ALIAS=$(cat "$KEYS/key_alias")
export TPLUS_KEYSTORE_PASS=$(cat "$KEYS/keystore.pass")
UBO_KEY_FILE="$KEYS/ubo_crx_key.pem"

# ---------------------------------------------------------------- tools
export DEBIAN_FRONTEND=noninteractive
sudo apt-get update -qq
sudo apt-get install -y -qq lsb-release file git curl python3 python3-pillow \
  imagemagick librsvg2-bin zstd openssl >/dev/null
if [ ! -d "$ROOT/depot_tools" ]; then
  git clone -q --depth 1 https://chromium.googlesource.com/chromium/tools/depot_tools.git "$ROOT/depot_tools"
fi
export PATH="$ROOT/depot_tools:$PATH"
export DEPOT_TOOLS_UPDATE=0
git config --global user.name 'github-actions[bot]'
git config --global user.email 'github-actions[bot]@users.noreply.github.com'

# ---------------------------------------------------------------- system packages
# Every stage runs on a fresh machine, so the packages Chromium's build needs
# (gperf, etc.) are installed each time, from the restored tree's own script.
system_deps() {
  sudo dpkg --add-architecture i386
  sudo apt-get update -qq
  sudo apt-get install -y -qq libgcc-s1:i386 >/dev/null
  ( cd chromium/src && ./build/install-build-deps.sh --no-prompt )
}

# ---------------------------------------------------------------- prepare / restore
prepare() {
  log "fetching and patching sources"
  if [ -n "${VANADIUM_REF:-}" ]; then
    git -C vanadium fetch -q --depth 1 origin "refs/tags/$VANADIUM_REF:refs/tags/$VANADIUM_REF"
    git -C vanadium checkout -q "$VANADIUM_REF"
  fi
  export VERSION=$(grep -m1 -o '[0-9]\+\(\.[0-9]\+\)\{3\}' vanadium/args.gn)
  echo "$VERSION" > "$ROOT/chromium-version.txt"
  log "Chromium $VERSION (Vanadium $(git -C vanadium describe --tags 2>/dev/null || echo pinned))"

  # Same steps as Titanium's build.sh, with a lighter checkout.
  local CHROMIUM_SOURCE=https://chromium.googlesource.com/chromium/src.git
  mkdir -p chromium/src/out/Default
  pushd chromium/src >/dev/null
  git init -q
  git remote add origin $CHROMIUM_SOURCE
  git fetch -q --depth 1 $CHROMIUM_SOURCE +refs/tags/$VERSION:chromium_$VERSION
  git checkout -q $VERSION
  cp "$ROOT/.gclient" ../.gclient
  # PGO profiles are only used by official builds; skip them to save disk.
  sed -i "s/'checkout_pgo_profiles': True/'checkout_pgo_profiles': False/" ../.gclient

  set +u
  source "$ROOT/common.sh"
  export SCRIPT_DIR=$ROOT
  rm -rf $SCRIPT_DIR/vanadium/patches/*trichrome-{apk-build-targets,browser-apk-targets}.patch
  rm -rf $SCRIPT_DIR/vanadium/patches/*{detailed,supported}-language*.patch
  rm -rf $SCRIPT_DIR/vanadium/patches/*javascript-optimizer-{site-setting,settings-UI}.patch
  rm -rf $SCRIPT_DIR/vanadium/patches/*component-updates.patch
  rm -rf $SCRIPT_DIR/vanadium/patches/*{pdf,PDF,for-content-public,toolbar-button,configs-from-config-app,config-app-parsing,new-tab-card,predictive-back}*.patch
  replace "$SCRIPT_DIR/vanadium/patches" "VANADIUM" "TITANIUM"
  replace "$SCRIPT_DIR/vanadium/patches" "Vanadium" "Titanium"
  replace "$SCRIPT_DIR/vanadium/patches" "vanadium" "titanium"
  git am -q --whitespace=nowarn --keep-non-patch $SCRIPT_DIR/vanadium/patches/*.patch

  set -u
  gclient sync -D --no-history --nohooks
  gclient runhooks
  popd >/dev/null
  system_deps
  pushd chromium/src >/dev/null

  # uBlock Origin, bundled the same way as Titanium's own extension.
  python3 "$PLUS/ubo/bundle_ubo.py" "$RUNNER_TEMP/ublock.crx" --key "$UBO_KEY_FILE"
  python3 "$ROOT/extensions/bundle.py" "$ROOT/extensions/dist" ublock "file://$RUNNER_TEMP/ublock.crx"

  # Titanium's patch.sh is written for a shell that keeps going on errors.
  set +eu
  source "$ROOT/patch.sh"
  set -eu
  python3 "$PLUS/apply.py" .

  cp "$ROOT/args.gn" out/Default/args.gn
  python3 "$PLUS/ci/args.py" out/Default/args.gn "$ARCH"
  gn gen out/Default
  popd >/dev/null
  # Git metadata is not needed to keep compiling; dropping it saves space.
  find chromium -name .git -prune -exec rm -rf {} +
}

restore() {
  log "restoring build tree from previous stage"
  mkdir -p "$RUNNER_TEMP/parts"
  gh release download "$CACHE_TAG" -R "$GITHUB_REPOSITORY" -D "$RUNNER_TEMP/parts" -p 'tree.tar.zst.*'
  cat "$RUNNER_TEMP"/parts/tree.tar.zst.* | zstd -d -T0 | tar -x -C "$ROOT"
  rm -rf "$RUNNER_TEMP/parts"
  gh release delete "$CACHE_TAG" -R "$GITHUB_REPOSITORY" -y --cleanup-tag || true
  system_deps
}

save() {
  log "saving build tree for the next stage"
  mkdir -p "$RUNNER_TEMP/parts"
  tar -C "$ROOT" -c chromium chromium-version.txt | zstd -T0 -3 \
    | split -b 1900M -d -a 3 - "$RUNNER_TEMP/parts/tree.tar.zst."
  du -sh "$RUNNER_TEMP/parts"
  gh release create "$CACHE_TAG" -R "$GITHUB_REPOSITORY" --draft \
    --title "build cache $ARCH (run $RUN_ID)" \
    --notes "Temporary build state, deleted automatically." \
    "$RUNNER_TEMP"/parts/tree.tar.zst.*
  rm -rf "$RUNNER_TEMP/parts"
}

package() {
  local VERSION
  VERSION=$(cat "$ROOT/chromium-version.txt")
  pushd chromium/src >/dev/null
  local apk
  apk=$(find out/Default/apks -name 'Chrome*.apk' | head -n1)
  export PATH=$PWD/third_party/jdk/current/bin:$PATH
  local apksigner
  apksigner=$(find third_party/android_sdk/public/build-tools -name apksigner | sort | tail -n1)
  mkdir -p "$ROOT/dist"
  local name="TitaniumPlus-$VERSION-$ARCH.apk"
  "$apksigner" sign --ks "$KEYS/titaniumplus.jks" --ks-pass env:TPLUS_KEYSTORE_PASS \
    --key-pass env:TPLUS_KEYSTORE_PASS --ks-key-alias "$TPLUS_KEY_ALIAS" \
    --out "$ROOT/dist/$name" "$apk"
  popd >/dev/null
  log "built $name"
  out apk "dist/$name"
  out version "$VERSION"
}

if [ "$STAGE" = "1" ]; then prepare; else restore; fi

# ---------------------------------------------------------------- compile
elapsed=$(( ($(date +%s) - JOB_START) / 60 ))
budget=$(( JOB_LIMIT_MIN - SAVE_MARGIN_MIN - elapsed ))
if [ $budget -lt 20 ]; then budget=20; fi
log "compiling for up to $budget minutes"
# Run the build in its own process group so the whole group (autoninja and
# siso) can be stopped cleanly when the time budget is used up.
( cd chromium/src && exec setsid autoninja -C out/Default chrome_public_apk ) &
pid=$!
deadline=$(( $(date +%s) + budget * 60 ))
timed_out=0
while kill -0 "$pid" 2>/dev/null; do
  if [ "$(date +%s)" -ge "$deadline" ]; then
    log "time budget used up, stopping the build to save progress"
    kill -INT -- "-$pid" 2>/dev/null || true
    for _ in $(seq 1 60); do kill -0 "$pid" 2>/dev/null || break; sleep 5; done
    kill -KILL -- "-$pid" 2>/dev/null || true
    timed_out=1
    break
  fi
  sleep 20
done
set +e
wait "$pid"
status=$?
set -e
# Make sure nothing from the build is still writing to the tree.
pkill -KILL -f 'siso|ninja' 2>/dev/null || true

if [ $status -eq 0 ] && [ $timed_out -eq 0 ]; then
  package
  out done true
elif [ $timed_out -eq 1 ]; then
  save
else
  echo "::error::compile failed (exit $status)"
  exit $status
fi
