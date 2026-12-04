"""apt-get for QGIS packages: finish an upgrade that stops because QGIS moved a file between two of its own packages. No UI.

Going from QGIS 3.44 to 4.x on Debian stops with ``trying to overwrite '/usr/share/qgis/.../PyQGIS.api', which is also in package
python3-qgis-common`` and leaves the packages half upgraded. By then the old owner of the file has been replaced, so asking apt to
finish what is pending succeeds. ``qgis_apt`` is plain ``apt-get``; only when that fails does it run ``apt-get -f install`` (never
removing a package, never forcing dpkg) and try once more. It also picks up an installation that was left half upgraded earlier.
"""

SH = r'''qgis_apt() {
    apt-get "$@" && return 0
    echo "apt-get stopped: finishing the pending packages, then trying once more."
    apt-get -f install -y --no-remove || return 1
    apt-get "$@"
}
'''
