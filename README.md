# AMAN Display migration for Linux Python 3.6.8

## Changes
- Python 2 exception/print syntax migrated in `AMAN_Display.py`.
- TCP payload bytes decoded before the legacy SOAP text-framing step.
- Invalid XML no longer triggers reuse of the previous parsed message in `main_process`.
- `BifConnection.SendToBif` uses `sendall` rather than `send`.
- `ProcessXmlLine` uses explicit `is not None` for termination elements.
- `SequenceEntries` now handles insert/update/removal by identifier without skipping adjacent removals.
- Package layout uses `AMAN_lib/__init__.py`.

## Offline tests
Copy your original `BACKENDIF-0_2026-12-15-09-45-00_1468735.log.xml` next to the tests (not included in ZIP). Run:

    python3.6 -m unittest -v test_aman_py36

No third-party packages needed. Tested on Python 3.12 (12 tests pass) and syntax checked using Python 3.6 grammar. **Not executed on a Python 3.6.8 interpreter or against live AMAN.**

## Known limitations
- Raw `AF_PACKET` capture needs Linux and appropriate permissions (usually CAP_NET_RAW).
- Existing packet sniffer does not reassemble TCP streams by sequence number. Packet loss, fragmentation, retransmission, and multiple simultaneous connections can still lead to missing/incorrect XML.
- Initial download and live packet capture are not synchronized.
- Snapshot-vs-delta semantics and timestamp ordering are not verified against the AMAN interface contract.
- Existing display calls `clear` for every update and assumes timestamp strings.
- Do not deploy to an operational environment without staging validation, sample traffic replay, and review of the actual AMAN BIF schema.

## External adaptation paths (preparation for DTG)
Edit `app_config.ini` to point to the three files in their respective Linux folders. No files need to be copied into the application directory.

    [adaptation_paths]
    star = /path/to/star.cfg
    arrival_routes = /path/to/app_routes_common.cfg
    navpoints = /path/to/navpoints.dat

Check paths without connecting to AMAN:

    python3.6 AMAN_Display.py --check-config

Or use a different INI file:

    python3.6 AMAN_Display.py --config /path/to/my_config.ini --check-config

Paths can be absolute, relative to the INI file, or use environment variables. This prepares the DTG extension; the existing live display does not read the adaptation files yet, so its behavior is unchanged.
