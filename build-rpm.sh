#!/usr/bin/env bash
# Build a noarch RPM of Maxwell Control Center from this checkout.
# Usage: bash build-rpm.sh    (requires rpm-build)
set -euo pipefail
cd -- "$(dirname -- "${BASH_SOURCE[0]}")"
command -v rpmbuild >/dev/null || { echo 'Install rpm-build first: sudo dnf install rpm-build' >&2; exit 1; }

version=$(< VERSION)
spec=packaging/maxwell-control.spec
spec_version=$(awk '/^Version:/ {print $2; exit}' "$spec")
if [[ $version != "$spec_version" ]]; then
    printf 'VERSION (%s) does not match Version in %s (%s). Update both.\n' "$version" "$spec" "$spec_version" >&2
    exit 1
fi

topdir="$PWD/rpmbuild"
rm -rf -- "$topdir"
mkdir -p "$topdir"/{SOURCES,SPECS,BUILD,RPMS,SRPMS}
tar --exclude=./.git --exclude=./rpmbuild \
    --transform "s,^\.,maxwell-control-$version," \
    -czf "$topdir/SOURCES/maxwell-control-$version.tar.gz" .
cp -- "$spec" "$topdir/SPECS/"
rpmbuild --define "_topdir $topdir" -ba "$topdir/SPECS/maxwell-control.spec"
find "$topdir/RPMS" "$topdir/SRPMS" -name '*.rpm' -printf 'Built %p\n'
