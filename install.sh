#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
[[ $EUID != 0 ]] || { echo 'Run as your regular desktop user, not root.'; exit 1; }
if (( $# == 0 )); then
    while true; do
        printf '\nMaxwell Control Center Installer\n'
        cat <<'MENU'
1) Install or update Maxwell Control Center
2) Repair the backend and USB permissions
3) Set up Game/Chat audio
4) Run headset diagnostics
5) Uninstall Maxwell Control Center
0) Exit
MENU
        read -r -p 'Choose an option: ' choice || exit 0
        case "$choice" in
            1) action=(bash ./install.sh --install) ;;
            2) action=(bash ./install-backend.sh) ;;
            3) action=(bash ./setup-audio.sh) ;;
            4)
                backend="$HOME/.local/bin/audezeforlinux"
                if [[ ! -x $backend ]]; then
                    backend="$(type -P audezeforlinux || true)"
                fi
                if [[ -z $backend ]]; then
                    echo 'Backend missing. Choose option 1 or 2 to install it.'
                    continue
                fi
                action=("$backend" doctor)
                ;;
            5) action=(bash ./uninstall.sh) ;;
            0) exit 0 ;;
            *) echo 'Choose a number from 0 to 5.'; continue ;;
        esac
        if ! "${action[@]}"; then
            echo 'Action did not complete. See the details above.'
        fi
    done
fi

skip_deps=false
setup_audio=false
for option in "$@"; do
    case "$option" in
        --install) ;;
        --skip-deps) skip_deps=true ;;
        --setup-audio) setup_audio=true ;;
        --help) echo 'Usage: bash install.sh [--install] [--skip-deps] [--setup-audio]'; exit 0 ;;
        *) printf 'Unknown option: %s\n' "$option" >&2; exit 2 ;;
    esac
done

qt_ready() { /usr/bin/python3 -c 'import PyQt6.QtWidgets' 2>/dev/null; }
packages=()
if command -v pacman >/dev/null; then
    python_package=python
    qt_package=python-pyqt6
    pactl_package=libpulse
else
    python_package=python3
    qt_package=python3-pyqt6
    pactl_package=pulseaudio-utils
    if command -v zypper >/dev/null; then qt_package=python3-qt6; fi
fi
[[ -x /usr/bin/python3 ]] || packages+=("$python_package")
qt_ready || packages+=("$qt_package")
command -v pactl >/dev/null || packages+=("$pactl_package")
if (( ${#packages[@]} )); then
    if $skip_deps; then
        printf 'Missing GUI dependencies: %s\n' "${packages[*]}" >&2
        exit 1
    fi
    printf 'Installing missing GUI dependencies: %s\n' "${packages[*]}"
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
        echo 'Install the listed dependencies using your package manager and rerun.' >&2
        exit 1
    fi
fi
qt_ready && command -v pactl >/dev/null || { echo 'Python, PyQt6 or pactl is still unavailable.' >&2; exit 1; }

mkdir -p "$HOME/.local/bin" "$HOME/.local/share/applications" "$HOME/.local/share/maxwell-control"
install -m 644 src/maxwell-control.py "$HOME/.local/share/maxwell-control/main.py"
install -m 644 src/read-headset-status.py "$HOME/.local/share/maxwell-control/read-headset-status.py"
install -m 644 VERSION "$HOME/.local/share/maxwell-control/VERSION"
install -Dm 755 uninstall.sh "$HOME/.local/share/maxwell-control/uninstall/uninstall.sh"
install -Dm 644 config/51-audeze-maxwell.conf "$HOME/.local/share/maxwell-control/uninstall/config/51-audeze-maxwell.conf"
cat > "$HOME/.local/bin/maxwell-control" <<'LAUNCH'
#!/bin/sh
export PATH="$HOME/.local/bin:$PATH"
exec /usr/bin/python3 "$HOME/.local/share/maxwell-control/main.py" "$@"
LAUNCH
chmod 755 "$HOME/.local/bin/maxwell-control"
cat > "$HOME/.local/share/applications/maxwell-control.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Maxwell Control Center
Comment=Unofficial Audeze Maxwell controls
Exec="$HOME/.local/bin/maxwell-control"
Icon=audio-headphones
Terminal=false
Categories=AudioVideo;Settings;
DESKTOP
autostart_file="${XDG_CONFIG_HOME:-$HOME/.config}/autostart/maxwell-control.desktop"
if [[ -f "$autostart_file" ]] && grep -Fxq "Exec=\"$HOME/.local/bin/maxwell-control\"" "$autostart_file"; then
    sed -i '/^Exec=/s/$/ --start-in-tray/' "$autostart_file"
fi
echo 'Maxwell Control Center GUI installed.'
backend_options=()
if $skip_deps; then backend_options+=(--skip-deps); fi
if ! bash ./install-backend.sh "${backend_options[@]}"; then
    echo 'The GUI is installed. Resolve the backend issue above and rerun install.sh.' >&2
    exit 1
fi

if $setup_audio; then
    bash ./setup-audio.sh
else
    echo 'For optional Game/Chat configuration, choose option 3 in the installer menu.'
fi
echo 'Launch Maxwell Control Center from your application menu.'
