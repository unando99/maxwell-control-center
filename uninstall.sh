#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
[[ $EUID != 0 ]] || { echo 'Run as your regular desktop user.' >&2; exit 1; }

app_dir="$HOME/.local/share/maxwell-control"
state="$app_dir/install-state"
config_home=${XDG_CONFIG_HOME:-"$HOME/.config"}
[[ $config_home == /* ]] || config_home="$HOME/.config"
audio_rule="$HOME/.config/wireplumber/wireplumber.conf.d/51-audeze-maxwell.conf"
usb_rule=/etc/udev/rules.d/70-audeze-maxwell.rules
usb_backup="${usb_rule}.maxwell-control-backup"
backend="$app_dir/backend"
backend_link="$HOME/.local/bin/audezeforlinux"

echo 'Quit Maxwell Control Center from the tray before uninstalling.'
echo 'This removes the app, login startup entry, saved app preferences and installer-managed backend.'
read -r -p 'Uninstall Maxwell Control Center? [y/N] ' answer || exit 0
[[ $answer == y || $answer == Y ]] || exit 0

if [[ -f $state/audio-profile || -f $audio_rule ]] &&
   { [[ ! -e $audio_rule ]] || cmp -s -- config/51-audeze-maxwell.conf "$audio_rule"; }; then
    if [[ -f $audio_rule.bak ]]; then
        mv -- "$audio_rule.bak" "$audio_rule"
    else
        rm -f -- "$audio_rule"
    fi
    if ! systemctl --user restart wireplumber; then
        echo 'Could not restart WirePlumber. Log out and back in to reload its configuration.'
    fi
    if [[ ! -f $state/audio-profile ]]; then
        echo 'No previous audio profile was recorded. Select your preferred profile in desktop audio settings.'
    fi
elif [[ -f $audio_rule ]]; then
    echo "Kept the modified WirePlumber rule at $audio_rule."
fi
if [[ -f $state/audio-profile ]]; then
    mapfile -t audio < "$state/audio-profile"
    if (( ${#audio[@]} == 2 )) && pactl set-card-profile "${audio[0]}" "${audio[1]}"; then
        rm -- "$state/audio-profile"
    else
        echo 'Could not restore the saved Maxwell profile. Connect the dongle and rerun this script.'
    fi
fi

shopt -s nullglob
for snapshot in "$state"/pcm-[01]; do
    restored=false
    for id_file in /proc/asound/card[0-9]*/usbid; do
        [[ -r $id_file ]] || continue
        read -r usb_id < "$id_file"
        [[ ${usb_id,,} == 3329:4b19 ]] || continue
        alsa_card=${id_file%/usbid}
        mapfile -t playback < "$snapshot"
        if (( ${#playback[@]} == 2 )) &&
           amixer -c "${alsa_card##*card}" sset "PCM,${snapshot##*-}" "${playback[0]},${playback[1]}"; then
            rm -- "$snapshot"
            restored=true
        fi
        break
    done
    if ! $restored; then
        echo "Could not restore ${snapshot##*/}. Connect your Maxwell dongle and rerun this script."
    fi
done

if [[ -e $usb_rule || -e $state/usb-rule ]]; then
    usb_installed="$state/usb-rule"
    if [[ ! -f $usb_installed ]]; then usb_installed="$backend/udev/70-audeze-maxwell.rules"; fi
    if [[ -f $usb_installed ]] && cmp -s -- "$usb_installed" "$usb_rule"; then
        read -r -p 'Undo the system-wide Maxwell USB rule? [y/N] ' answer || answer=n
        if [[ $answer == y || $answer == Y ]]; then
            if sudo test -f "$usb_backup"; then
                sudo mv -- "$usb_backup" "$usb_rule"
            else
                sudo rm -- "$usb_rule"
            fi
            rm -f -- "$state/usb-rule"
            sudo udevadm control --reload-rules
            sudo udevadm trigger --subsystem-match=usb --attr-match=idVendor=3329
            sudo udevadm trigger --subsystem-match=hidraw
        fi
    elif [[ -e $usb_rule ]]; then
        echo "Kept the USB rule because it could not be matched to an installer copy: $usb_rule"
    fi
fi

if [[ -d $backend && ! -L $backend ]]; then
    if changes="$(git -C "$backend" status --porcelain --untracked-files=normal)" && [[ -z $changes ]]; then
        if [[ -L $backend_link && "$(realpath -m -- "$backend_link")" == "$backend/"* ]]; then
            rm -- "$backend_link"
        fi
        rm -rf -- "$backend"
    else
        echo "Kept the backend checkout at $backend because it contains changes or could not be verified."
    fi
fi
if [[ -f $state/backend-link && -L $backend_link ]] &&
   [[ "$(readlink -- "$backend_link")" == "$(< "$state/backend-link")" ]]; then
    rm -- "$backend_link"
fi
rm -f -- "$state/backend-link"

rm -f -- "$HOME/.local/bin/maxwell-control" \
    "$HOME/.local/share/applications/maxwell-control.desktop" \
    "$app_dir/main.py" "$app_dir/read-headset-status.py" "$app_dir/VERSION" \
    "$config_home/autostart/maxwell-control.desktop" \
    "$config_home/MaxwellControlCenter/MaxwellControlCenter.conf"
remaining=("$state"/*)
if (( ${#remaining[@]} == 0 )); then
    rm -f -- "$app_dir/uninstall/uninstall.sh" "$app_dir/uninstall/config/51-audeze-maxwell.conf"
    rmdir -- "$app_dir/uninstall/config" "$app_dir/uninstall" "$state" 2>/dev/null || true
fi
rmdir -- "$config_home/MaxwellControlCenter" "$app_dir" 2>/dev/null || true
echo 'Maxwell Control Center removed. Shared system packages are still installed.'
