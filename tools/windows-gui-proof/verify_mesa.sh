#!/usr/bin/env bash
# Test-only. Official signed packages and exact SHA-256 lock; no installation or system changes.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RELAYHUSH_GUI_LAB:-} == 1 && ${RUNNER_OS:-} == Windows ]]
export PATH=/usr/bin:/bin
lab="$(cygpath -u "$RELAYHUSH_GUI_LAB_ROOT")"
lock="$(cygpath -u "$GITHUB_WORKSPACE")/tools/windows-gui-proof/packages.tsv"
[[ -d "$lab" && -f "$lock" && ! -e "$lab/downloads" && ! -e "$lab/app" ]]
mkdir -p "$lab/downloads" "$lab/app" "$lab/gnupg" "$lab/home"
export HOME="$lab/home" GNUPGHOME="$lab/gnupg"
chmod 700 "$GNUPGHOME"
# Bootstrap from the preinstalled official MSYS2 Windows-runner public keyring;
# only the disposable GPG directory is written; never import remote keys.
pacman-key --gpgdir "$GNUPGHOME" --init
pacman-key --gpgdir "$GNUPGHOME" --populate msys2
count=0
: > "$lab/dll-sha256.tsv"
while IFS=$'\t' read -r name version file expected deps; do
  [[ "$name" =~ ^mingw-w64-ucrt-x86_64-[a-zA-Z0-9+._-]+$ && "$file" =~ ^[a-zA-Z0-9+._~-]+\.pkg\.tar\.zst$ && "$expected" =~ ^[a-f0-9]{64}$ && -n "$deps" ]]
  base="https://mirror.msys2.org/mingw/ucrt64/$file"
  pkg="$lab/downloads/$file"
  curl -fsSL --proto '=https' --proto-redir '=https' --max-time 120 --retry 2 "$base" -o "$pkg"
  curl -fsSL --proto '=https' --proto-redir '=https' --max-time 30 --retry 2 "$base.sig" -o "$pkg.sig"
  printf '%s  %s\n' "$expected" "$pkg" | sha256sum --check --status
  gpg --no-options --homedir "$GNUPGHOME" --no-auto-key-retrieve --batch --status-fd 1 --verify "$pkg.sig" "$pkg" > "$lab/signature-status" 2> "$lab/signature-diagnostics"
  grep -q '^\[GNUPG:\] VALIDSIG ' "$lab/signature-status"
  grep -Eq '^\[GNUPG:\] TRUST_(FULLY|ULTIMATE)( |$)' "$lab/signature-status"
  ! grep -Eq '^\[GNUPG:\] (BADSIG|ERRSIG|REVKEYSIG|EXPKEYSIG|KEYEXPIRED|SIGEXPIRED)' "$lab/signature-status"
  signer=$(awk '$2=="VALIDSIG"{print $3}' "$lab/signature-status")
  [[ "$signer" =~ ^[A-F0-9]{40,64}$ ]]
  bsdtar -xOf "$pkg" .PKGINFO > "$lab/pkginfo"
  grep -Fxq "pkgname = $name" "$lab/pkginfo"
  grep -Fxq "pkgver = $version" "$lab/pkginfo"
  actual_deps=$(sed -n 's/^depend = //p' "$lab/pkginfo" | LC_ALL=C sort | paste -sd, -)
  [[ "${actual_deps:--}" == "$deps" ]]
  # Verify dependency closure and constraints against the frozen manifest.
  while IFS= read -r dep; do
    depname=${dep%%[=<>]*}
    depversion=$(awk -F '\t' -v n="$depname" '$1==n{print $2}' "$lock")
    [[ -n "$depversion" ]]
    if [[ "$dep" == *'='* ]]; then
      expected_version=${dep#*=}
      if [[ "$dep" == *'>='* ]]; then [[ $(vercmp "$depversion" "$expected_version") -ge 0 ]];
      elif [[ "$dep" == *'<='* ]]; then [[ $(vercmp "$depversion" "$expected_version") -le 0 ]];
      else [[ $(vercmp "$depversion" "$expected_version") == 0 ]]; fi
    elif [[ "$dep" == *'>'* ]]; then [[ $(vercmp "$depversion" "${dep#*>}") -gt 0 ]]
    elif [[ "$dep" == *'<'* ]]; then [[ $(vercmp "$depversion" "${dep#*<}") -lt 0 ]]; fi
  done < <(sed -n 's/^depend = //p' "$lab/pkginfo")
  bsdtar -tf "$pkg" > "$lab/entries"
  # Copy only regular DLL bytes by stdout, not archive extraction to system/registry.
  while IFS= read -r entry; do
    [[ "$entry" =~ ^ucrt64/bin/([a-zA-Z0-9+._-]+\.dll)$ ]] || continue
    dll=${BASH_REMATCH[1]}
    dest="$lab/app/$dll"
    [[ ! -e "$dest" ]]
    bsdtar -xOf "$pkg" "$entry" > "$dest"
    [[ -s "$dest" && $(head -c 2 "$dest") == MZ ]]
    digest=$(sha256sum "$dest" | cut -d' ' -f1)
    printf '%s\t%s\t%s\n' "$dll" "$digest" "$name" >> "$lab/dll-sha256.tsv"
  done < "$lab/entries"
  count=$((count+1))
  printf 'VERIFIED_SIGNED_PACKAGE %s %s SHA256=%s SIGNER=%s\n' "$name" "$version" "$expected" "$signer"
done < "$lock"
[[ $count == 20 && -s "$lab/app/opengl32.dll" && -s "$lab/app/libgallium_wgl.dll" ]]
printf 'MESA_DEPENDENCY_CLOSURE_VERIFIED %s packages\n' "$count"
