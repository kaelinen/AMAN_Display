# LSZH AMAN Display - working historical track-mile baseline

## Snapshot and scope
This package preserves the source code corresponding to the user's successful live CAT062 / AMAN / historical nearest-neighbour demonstration (22 Dec 2026). No prediction logic or matching thresholds have been changed for this package. The supplied files are a reconstruction from the previously delivered versions, not a byte-for-byte copy of the user's Windows deployment. Back up the working installation before testing this package.

Observed live example: CAT062 UDP=2575, errors=0, MATCHED=7, HIST_EST predictions=7. Holdout baseline: 347 historical sessions, 184589 samples; MAE 4.26 NM, P90 10.90 NM, coverage 96.5% on held-out samples.

## Files
- AMAN_Display_TrackMiles.py: entry point and CLI
- AMAN_lib/: required AMAN XML, sequence, status, display, config, distance modules
- LiveCAT062.py, TrackCorrelator.py, cat062_decoder.py: surveillance receiver and matching
- HistoricalLiveTrackMiles.py, HistoricalTrackMilePredictor.py: historical baseline
- TrackMiles.py: original nominal-route fallback when --trackmile-db is omitted
- app_config.ini.example: example only; adapt to your actual configuration paths
- MANIFEST_SHA256.txt: file checksums

## External files NOT included
- Your actual `lszh_trajectories.sqlite` containing 347 historical estimated-track-mile sessions and 184589 samples. The small SQLite file from the development environment is not your actual training database and has deliberately NOT been bundled. Back up the database separately.
- Your real app_config.ini and three site-specific navigation/configuration files (`star.cfg.txt`, `app_routes_common.cfg.txt`, `navpoints.dat.txt`) with their existing server locations. Preserve your own working files and paths.
- Any local secrets or credentials. None are bundled.

## Restore / run on Windows
1. Make a complete backup of the CURRENT WORKING application folder and `lszh_trajectories.sqlite` before copying files.
2. Extract into a NEW directory (not over the working baseline).
3. Copy your working `app_config.ini` into the new directory. If needed, use app_config.ini.example as a reference and update the three paths. Do not blindly overwrite the working config.
4. Keep your full historical SQLite database in its existing location.
5. Run with Python 3.6.8 or your proven Windows Python runtime:

   py -u AMAN_Display_TrackMiles.py --config "app_config.ini" --cat062-group 239.193.28.3 --cat062-port 6935 --cat062-interface 0.0.0.0 --cat062-offset 4 --dtg-reference live --trackmile-db "C:\tmp\LSZH Excel Track Importer\lszh_trajectories.sqlite"

6. Verify CAT062 errors=0, matched aircraft and `HIST_EST k=10` in `DTG_TRACK`. `DTG_PRED` remains independent. Do not run two multicast listeners concurrently on the same machine without checking socket behaviour.

## Notes
The model loads SQLite read-only at startup. `HIST_EST` means estimated distance to a threshold-proximity surveillance endpoint, not verified touchdown. A matched CAT062 observation and a runway are required. The holdout accuracy does not establish live operational accuracy. This is a non-operational research prototype.

## Reproducibility
Compare SHA256 checksums in MANIFEST_SHA256.txt after extraction. For an exact backup of the already running installation, archive the original Windows directory and database separately; this package cannot capture local modifications that were never uploaded.
