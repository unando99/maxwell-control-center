#!/usr/bin/env bash
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
[[ $EUID != 0 ]] || exit 1
wireplumber --version | grep -Eq '0\.[5-9]\.|[1-9][0-9]*\.' || { echo 'Requires WirePlumber 0.5 or newer'; exit 1; }
card=$(pactl list short cards | awk '$2 ~ /^alsa_card.usb-Audeze_LLC_Audeze_Maxwell_Dongle/ {print $2; exit}')
[[ -n $card ]] || { echo 'Connect your Maxwell dongle first'; exit 1; }
command -v amixer >/dev/null || { echo 'Install alsa-utils to provide amixer, then retry.' >&2; exit 1; }
maxwell_cards=()
for id_file in /proc/asound/card[0-9]*/usbid; do
    [[ -r $id_file ]] || continue
    read -r usb_id < "$id_file"
    [[ ${usb_id,,} == 3329:4b19 ]] || continue
    alsa_card=${id_file%/usbid}
    maxwell_cards+=("${alsa_card##*card}")
done
if (( ${#maxwell_cards[@]} != 1 )); then
    echo 'Connect exactly one Maxwell 1 PlayStation dongle (3329:4b19) and retry.' >&2
    exit 1
fi
alsa_card=${maxwell_cards[0]}
amixer -c "$alsa_card" sget PCM,0 >/dev/null
amixer -c "$alsa_card" sget PCM,1 >/dev/null

echo 'Only use with Maxwell 1 PlayStation dongle 3329:4b19, with output 1 verified as Game.'
echo 'Setup sets both Maxwell hardware playback controls to 100%. Lower your headset volume before continuing.'
read -r -p 'Apply Pro Audio, restart audio, and set both playback controls to 100%? [y/N] ' answer
[[ $answer == y || $answer == Y ]] || exit 1
state="$HOME/.local/share/maxwell-control/install-state"
mkdir -p -- "$state"
if [[ ! -f $state/audio-profile ]]; then
    previous_profile=$(pactl --format=json list cards | /usr/bin/python3 -c '
import json, sys
print(next(card["active_profile"] for card in json.load(sys.stdin) if card["name"] == sys.argv[1]))
' "$card")
    [[ -n $previous_profile ]] || { echo 'Could not read the current Maxwell audio profile.' >&2; exit 1; }
    printf '%s\n' "$card" "$previous_profile" > "$state/audio-profile"
fi
for channel in 0 1; do
    snapshot="$state/pcm-$channel"
    if [[ ! -f $snapshot ]]; then
        values=$(LC_ALL=C amixer -c "$alsa_card" sget "PCM,$channel" |
            awk '/(Front Left|Front Right): Playback/ {print $4}')
        mapfile -t playback <<< "$values"
        if (( ${#playback[@]} != 2 )) || [[ ! ${playback[0]} =~ ^[0-9]+$ || ! ${playback[1]} =~ ^[0-9]+$ ]]; then
            echo "Could not read both playback levels for PCM,$channel." >&2
            exit 1
        fi
        printf '%s\n' "${playback[@]}" > "$snapshot"
    fi
done
pactl set-card-profile "$card" pro-audio
path="$HOME/.config/wireplumber/wireplumber.conf.d/51-audeze-maxwell.conf"
mkdir -p "$(dirname "$path")"
if [[ -e $path ]] && ! cmp -s "$path" config/51-audeze-maxwell.conf; then cp -n "$path" "$path.bak" || true; fi
install -m 644 config/51-audeze-maxwell.conf "$path"
systemctl --user restart wireplumber
sleep 2
read -r usb_id < "/proc/asound/card$alsa_card/usbid"
[[ ${usb_id,,} == 3329:4b19 ]] || { echo 'Maxwell ALSA card changed during setup. Rerun Game/Chat setup.' >&2; exit 1; }
for control in PCM,0 PCM,1; do
    amixer -c "$alsa_card" sset "$control" 100%
done
echo 'Both Maxwell hardware playback controls are set to 100%.'
wpctl status
echo 'Choose Maxwell Game and Microphone as defaults in desktop settings; select Chat in Discord.'
