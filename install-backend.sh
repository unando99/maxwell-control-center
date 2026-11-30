#!/usr/bin/env bash
set -euo pipefail

[[ $EUID != 0 ]] || { echo 'Run as your regular desktop user.' >&2; exit 1; }

skip_deps=false
case "${1:-}" in
    '') ;;
    --skip-deps) skip_deps=true ;;
    *) printf 'Unknown option: %s\n' "$1" >&2; exit 2 ;;
esac

bin_dir="$HOME/.local/bin"
entry="$bin_dir/audezeforlinux"
checkout="$HOME/.local/share/maxwell-control/backend"
backend=''
state="$HOME/.local/share/maxwell-control/install-state"
package_dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
downloads_dir="$HOME/Downloads"
if command -v xdg-user-dir >/dev/null; then
    configured_downloads="$(xdg-user-dir DOWNLOAD || true)"
    if [[ -n $configured_downloads && $configured_downloads != "$HOME" ]]; then
        downloads_dir="$configured_downloads"
    fi
fi
downloads_dir="$(realpath -m -- "$downloads_dir")"
stage=''
trap 'if [[ -n $stage ]]; then rm -rf -- "$stage"; fi' EXIT

# Prefer the same executable the packaged GUI launcher uses.
for candidate in "$entry" "$(type -P audezeforlinux || true)" "$checkout/audezeforlinux"; do
    [[ -n $candidate && -f $candidate && -x $candidate ]] || continue
    resolved="$(realpath -e -- "$candidate")" || continue
    case "$resolved" in
        /tmp/*|/var/tmp/*|/run/user/*|"$HOME/Downloads/"*|"$downloads_dir/"*|"$package_dir/"*) continue ;;
    esac
    backend="$resolved"
    break
done

packages=()
if ! command -v python3 >/dev/null; then
    if command -v pacman >/dev/null; then packages+=(python); else packages+=(python3); fi
fi
if [[ -z $backend ]] && ! command -v git >/dev/null; then packages+=(git); fi

if (( ${#packages[@]} )); then
    if $skip_deps; then
        printf 'Missing backend dependencies: %s\n' "${packages[*]}" >&2
        exit 1
    fi
    printf 'Installing missing packages: %s\n' "${packages[*]}"
    command -v sudo >/dev/null || { echo 'Install these packages with your system administrator account, then rerun.' >&2; exit 1; }
    if command -v dnf >/dev/null; then
        sudo dnf install "${packages[@]}"
    elif command -v apt-get >/dev/null; then
        sudo apt-get update
        sudo apt-get install "${packages[@]}"
    elif command -v pacman >/dev/null; then
        sudo pacman -S --needed "${packages[@]}"
    elif command -v zypper >/dev/null; then
        sudo zypper install "${packages[@]}"
    else
        echo 'Install the listed packages using your package manager, then rerun.' >&2
        exit 1
    fi
fi

if [[ -z $backend ]]; then
    if [[ -e $checkout || -L $checkout ]]; then
        printf 'Backend checkout is incomplete at %s. Move it aside and rerun.\n' "$checkout" >&2
        exit 1
    fi

    mkdir -p -- "$(dirname -- "$checkout")"
    stage="$(mktemp -d -- "${checkout}.stage.XXXXXXXX")"
    git clone https://github.com/junaydirfan/audezeforlinux.git "$stage"
    if [[ -n ${BACKEND_REF:-} ]]; then
        git -C "$stage" checkout --detach "$BACKEND_REF"
    fi
    git -C "$stage" log -1 --oneline
    [[ -x $stage/audezeforlinux ]] || { echo 'Backend executable is missing from the checkout.' >&2; exit 1; }
    printf 'Use this upstream checkout? [y/N] '
    read -r answer
    [[ $answer == y || $answer == Y ]] || exit 1
    mv -T --no-clobber -- "$stage" "$checkout"
    [[ ! -d $stage ]] || { echo 'Another backend checkout appeared. Rerun the installer.' >&2; exit 1; }
    stage=''
    backend="$checkout/audezeforlinux"
fi

if [[ ! -e $entry || -L $entry ]] && [[ "$(realpath -e -- "$entry" 2>/dev/null || true)" != "$backend" ]]; then
    mkdir -p -- "$bin_dir"
    ln -sfnT -- "$backend" "$entry"
    mkdir -p -- "$state"
    printf '%s\n' "$backend" > "$state/backend-link"
fi
printf 'Using backend at %s\n' "$backend"

rule=/etc/udev/rules.d/70-audeze-maxwell.rules
bundled_rule="$(dirname -- "$backend")/udev/70-audeze-maxwell.rules"
if [[ ! -r $rule ]] || { [[ -r $bundled_rule ]] && ! cmp -s -- "$rule" "$bundled_rule"; }; then
    echo 'Setting up USB device permissions. You may be asked for your password.'
    mkdir -p -- "$state"
    if [[ -e $rule && ! -f $state/usb-rule ]]; then
        sudo cp -an -- "$rule" "${rule}.maxwell-control-backup"
    fi
    if [[ -r $bundled_rule ]]; then
        sudo install -o root -g root -m 0644 -- "$bundled_rule" "$rule"
        sudo udevadm control --reload-rules
        sudo udevadm trigger --subsystem-match=usb --attr-match=idVendor=3329
        sudo udevadm trigger --subsystem-match=hidraw
    else
        "$backend" setup-udev
        # Some upstream versions copy a temporary file with mode 0600.
        if [[ ! -r $rule ]]; then sudo chmod 0644 -- "$rule"; fi
    fi
    if [[ -r $rule ]]; then cp -- "$rule" "$state/usb-rule"; fi
fi
[[ -r $rule ]] || { echo 'The installed USB rule is unreadable.' >&2; exit 1; }

echo 'Checking headset and dongle. A powered-on headset is needed for a live connection check.'
if ! "$backend" doctor; then
    echo 'Backend is installed. See the diagnostic output above for the remaining device or permissions issue.' >&2
    exit 1
fi
# Upstream doctor may exit successfully even when its report contains failures.
if ! grep -Fq 'ENV{DEVTYPE}=="usb_device"' "$rule"; then
    echo 'The installed USB rule does not include the dongle reset permission.' >&2
    exit 1
fi
