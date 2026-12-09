# Flatbush After Hours

B41 speeds on Livingston Street–Grand Army Plaza, with a default 9 p.m.–6 a.m. view, daily trends, all 24 hours, a date/hour heatmap, coverage flags, and CSV downloads.

This standalone project contains the dashboard and its collection pipeline, adapted from the original Flatbush tracker.

Repository: https://github.com/johnngone/flatbush-bus-analysis

## Preview

From this directory:

```powershell
python -m pip install -r requirements.txt
python -m http.server 8765 --directory dist
```

Open http://localhost:8765. No frontend build or npm install is needed. Run `npm test` for the collector and analytics checks.

## Privacy

Public files and commit history are checked by `python scripts/check_privacy.py --history`. The check rejects personal home-directory paths, email addresses other than the generic automation bot identity, common access-token formats, and private-key headers. The deployment workflow runs this check before publishing. Local caches, screenshots, environment files, and Python bytecode are excluded from Git. MTA credentials belong only in the Actions secret or collector environment. The collector does not print request URLs or upstream exception bodies.

## Publish on GitHub Pages and start automatic collection

1. Create a repository you control, using `main` as the default branch. Push this project to it (the initial local repository includes the compact B41 raw archive needed for restart-safe processing).
2. In repository **Settings → Pages**, choose **GitHub Actions** as the source.
3. Request an MTA Bus Time developer key at https://register.developer.obanyc.com/ . Add it in **Settings → Secrets and variables → Actions → New repository secret**, named `MTA_BUSTIME_API_KEY`. Never put the key in `dist`, `config.json`, a browser URL, or a committed file.
4. Enable Actions if GitHub prompts you. Under **Actions → Collect B41 and deploy dashboard**, run the workflow with collection checked. Confirm both collection and deployment succeed. The Pages URL appears in the deployment step and repository Pages settings.

The workflow polls only B41 every 30 seconds for six minutes at approximately :11 and :41 of **every UTC hour**, including all New York overnight hours. It saves compact raw B41 snapshots, rebuilds estimates, and deploys `dist/`. Samples are intermittent: this is about 12 sampled minutes per hour, not uninterrupted surveillance. It stores all directions and all hours going forward. New days do not need to be entered by hand.

GitHub Pages can serve automatically updated data, but it cannot run a permanent collector itself. GitHub Actions performs collection. Scheduled runs can be delayed, dropped, or disabled after inactivity in public repositories. Check Actions periodically; the page shows old sample timestamps and a stale state when collection stops. Actions billing/quotas depend on repository visibility and account plan. An imported preview does **not** become live just because the page refreshes.

The page re-fetches `dist/data/hourly.json` every 60 seconds while visible. This does not make MTA calls or expose your key. The imported archive is labeled as an archive until actual collection succeeds.

The default 14-day date range advances when observations arrive for a new date. If you choose dates manually, your range stays fixed during refreshes. Reset restores the rolling range.

While the repository secret is missing, the workflow publishes the existing archive and reports that live collection is waiting for configuration. Adding the secret enables collection on the next scheduled run, or immediately through a manual workflow run.

If you host the dashboard somewhere else and want it to follow your GitHub collector, set `dist/config.json`'s `dataUrl` to your public repository's raw URL, for example `https://raw.githubusercontent.com/YOUR-NAME/YOUR-REPO/main/dist/data/hourly.json`. That data source must permit browser CORS requests. The default relative URL works directly on Pages without that configuration.

## Denser, continuous overnight collection

For an always-on computer/server, use the same code without the six-minute burst limit:

```powershell
$env:MTA_BUSTIME_API_KEY = 'your-key'
python scripts/tracker.py --continuous
```

This polls every 30 seconds and refreshes local `dist/data/hourly.json`. Keep the process running via your operating system's service/task manager. If you also serve `dist` from that computer, its dashboard updates as collection progresses. To publish continuous results on GitHub Pages, a separate push/deployment task is still needed; this command does not push Git commits. Choose one writer: do not run the GitHub collector against the same data at the same time.

## Historical data and limits

This copy imports actual observations from Josh Greenman's public `bus-data` branch at pinned commit `52a3999794c33a68f4b5fc807c0dceb8b10f6a52`, rather than fabricating sample charts. Each `data/days/*.json` records the imported revision. The initial import has 533 usable hour/direction estimates on 33 dates: October 27–November 6 and November 9–16 at 9 and 10 p.m.; November 24–December 7 at 6 a.m.–10 p.m. Source files were unavailable for November 28 at 6 and 7 a.m., and some other cells have too few valid pairs for an estimate. Check the on-page heatmap for exact coverage. The most recent imported sample is December 7 at 10:44 p.m. Eastern.

The upstream collector generally ran 6 a.m.–10:59 p.m. The 7 a.m.–7 p.m. Flatbush spotlight is additionally restricted at aggregation time and uses fixed comparison dates. Its processed spotlight does not automatically extend just because raw snapshots continue to arrive. Missing midnight–6 a.m. history cannot be recovered from a current live feed. This project starts accumulating that history only after its own collector is running.

Import more existing public archive hours explicitly:

```powershell
python scripts/import_archive.py --start 2026-12-01 --end 2026-12-07 --hours 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22
```

The importer downloads whole-fleet upstream hourly files before retaining only B41; broad backfills can transfer substantial data. Missing source hours are reported and remain gaps. It merges the downloaded snapshots with existing local raw data and rebuilds per-day summaries. Re-run `python scripts/tracker.py --build` to rebuild the dashboard summary from per-day files.

## Method

Based on the corridor projection and GPS-pair approach in Josh Greenman's `scripts/flatbush/corridor.py`. The reference B41 GTFS shape (`B410126`) was downloaded December 8, 2026 from the MTA Brooklyn GTFS feed; the required coordinates are in `data/corridor.json`. The collector does not follow arbitrary future reroutes or road geometry changes; refresh that reference if the corridor or shape changes.

- Keep B41, within 35 m of the reference shape. Discard layovers and fixes more than 180 seconds old (or over 30 seconds in the future) relative to polling.
- Match consecutive, deduplicated recorded timestamps per bus, 15–180 seconds apart. Do not bridge gaps, trip changes, or implausible motion above 22 m/s (49 mph).
- Infer direction from progress along the shape; stationary pairs inherit neighboring direction without crossing an invalid pair. Clip elapsed time and distance to the corridor. Split at clock-hour boundaries. Stops and lights remain in elapsed time.
- Hourly speed = total distance / total bus time. Require at least 60 bus-seconds and three valid pairs for an estimate. Flag limited samples below two buses, five sampled minutes, or five bus-minutes.
- Sampling duration counts distinct 30-second poll bins, not uninterrupted wall-clock coverage. A bus can contribute many pairs; pair count is not independent trip count.
- Daily and headline speeds pool distance/time within each clock hour, then take the harmonic mean of the available hourly speeds. Missing hours are never treated as zero. Partial windows are labeled and should not be compared as if they had the same time coverage.
- Overnight windows are labeled by their evening date. Weekday/weekend refers to that start date. Both repeated fall-DST hours pool into one clock-hour bucket; the skipped spring hour stays empty. Holidays are not separately classified.

These are descriptive GPS speed estimates, not official MTA segment speeds or proof of a causal bus-lane effect. This project makes no independent claim about lane operating regulations.

## Sources and attribution

- Original Flatbush tracker and analysis: https://joshgreenman1973.github.io/experiments/nyc-bus-tracker/flatbush.html
- Original code and public archive: https://github.com/joshgreenman1973/experiments/tree/main/nyc-bus-tracker
- MTA Bus Time API: https://bustime.mta.info/wiki/Developers/SIRIVehicleMonitoring
- Brooklyn GTFS: https://rrgtfsfeeds.s3.amazonaws.com/gtfs_b.zip
- GitHub scheduling limitations: https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule

No automatic upstream syncing is enabled. Historical imports are explicit; live collection, once configured, uses your own MTA key.
