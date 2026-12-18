# AMAN ETO-based predicted DTG (Linux, Python 3.6.8)

Configure the three independent paths in `app_config.ini` under `[adaptation_paths]` (`star`, `arrival_routes`, `navpoints`). No adaptation data or operational log is bundled.

Validate: `python3.6 AMAN_Display.py --check-config`
Run: `sudo python3.6 AMAN_Display.py --config /absolute/path/app_config.ini` (raw packet capture needs privileges; prefer Linux CAP_NET_RAW where available).
Tests: `python3.6 -m unittest -v test_aman_py36 test_config_paths test_dtg`. For DTG geometry tests, set `AMAN_TEST_ADAPTATION_DIR` to a directory with `star.cfg.txt`, `app_routes_common.cfg.txt`, `navpoints.dat.txt`; these test filenames are distinct from configured production paths.

DTG_PRED shows nautical miles along the configured approach route between timestamped ETO sequence fixes, updated each second. Only supported route geometry with at least two valid anchors yields PRED. No surveillance input. N/A means missing or stale prediction, unmatched fix, unresolved route, invalid timing or outside ETO interval. Prediction is not observed aircraft position or ATCO track miles. No extrapolation before first or after last fix. Source age limit: 120 seconds.

Limitations: route selection assumes the last component of `starName` is the feeder; the selected approach route is `feeder-runway`. Validate these naming conventions in your AMAN adaptation. Vectoring/holding is unsupported. Existing raw TCP sniffing and initial-snapshot synchronization limitations remain. Run controlled live tests before operational reliance.
