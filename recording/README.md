# VAAYA recording desk

## Start or reset

Use Windows with Node, npm, uv, Edge and FFmpeg on PATH. Run these commands from the repository root. Install the frontend once.

```powershell
npm --prefix frontend ci
uv run --no-project --python 3.12 --with-requirements backend/requirements-dev.txt --with "moto[server]" --with playwright python -u recording/demo.py
```

Wait for the workflow PASS and both servers. Open http://127.0.0.1:5180 in a fresh private window. Port 5173 is the ordinary development site. Stop the demo with Ctrl+C, close the private window, then run the last command again for a clean reset. The emulator keeps its tables and objects in memory. Browser trip data and saved reactions belong to the browser session. The generated photo reel stays on disk.

The script directs the AWS SDK to Moto on loopback port 5019. FastAPI runs on 8019. Use only synthetic inputs. The emulator is accessible to local processes and does not enforce AWS account permissions. Never expose these ports. Production entry points have no rehearsal identity endpoint. Weather and map tiles may require internet. Use the captured stills if a provider is unavailable.

## Operator sheet

The rehearsal assigns an anonymous practice participant automatically. Local-only inputs for the access forms are `practice-steward`, `practice-reviewer`, `practice-source_curator` and `practice-demo_partner`. They have no value outside the disposable server. Keep passwords and signed URLs out of recordings.

## Recording sequence

1. Start at the landing page. Show the headline, scroll to Explore India and use the header selector to open Gulmarg, Kaziranga, Rann of Kutch and Goa. Pause on Goa. Choose Weather, Map and Explore zones. Mention Panjim's limited forecast scope. Keep expired transport information labelled.
2. Choose Reels. Play the illustrative photo reel. Choose Community. Select North Beach Belt and Local recommendation. Enter “Beach access walk · Demo” and “Illustrative community walk. No current access claim.” Attach `frontend/rehearsal.mp4` if you have rights to share the source photo. Confirm permission, leave AI off and click Send for review.
3. Open /review in a second tab. Enter the practice reviewer input off camera. Click Open queue, inspect the pending video and click Approve report. Reload Goa and choose Reels to show the reviewed entry.
4. Choose Missions. Find Baga beach circle, read and acknowledge safety instructions, click Join mission and show the roster confirmation. This is the recruiting example.
5. Switch to /steward. Enter the practice steward input, choose Open workspace and View private activity records for North shore sweep. This is a separate completed rehearsal. Show two check-ins, five synthetic evidence entries, one batch, scan and handover. The startup script already ran independent approval and checked that reward reconciliation preserves one credit. Do not describe this as footage of a cleanup or a live reviewer decision.
6. Open /rewards and show the practice ledger and badges. Return to Goa and select Impact. No weight or real merchant payout is claimed.
7. Open My Trips. In the planner's Destination field choose Goa. Click Add stop twice on different places. Choose the first stop under Stop to affect, click Simulate source change and Use this alternative. Finish on Discover.
8. Keep the local demo strip visible. Use the timed narration in [voice.tsv](voice.tsv). Each line gives the screenshot, seconds and spoken words.

## Automated take and fallback

Run once in a second terminal after a reset. The tour writes a local report, approves it and joins a mission. Reset before a manual take. The renderer replaces the generated output video and voice clips.

```powershell
uv run --no-project --python 3.12 --with-requirements backend/requirements-dev.txt --with "moto[server]" --with playwright python recording/tour.py
powershell.exe -NoProfile -File recording/render.ps1
```

The tour checks the browser paths above at desktop width and checks the four guide widths at 390 px. The renderer uses Windows speech synthesis and FFmpeg for a 2:53 screenshot fallback in `recording/output/VAAYA.mp4`. Use a human voice and live screen capture for a final submission. The output directory and generated reel are excluded from Git.

## Media and claims

The photo reel is a crop and zoom of the existing `frontend/src/images/goa.jpg`. Other guide assets come from the repository. Confirm original usage rights before distributing the video. No independent photographer licence or field consent is supplied here. The footage illustrates the interface. Mission evidence uses synthetic test images from `scripts/staging_workflow.py`. All community, handover and reward data on this server are practice records. IDs are stable for seeded entities. Schedules and signed URLs renew with each launch.

## Preflight results

Run `python recording/design_test.py` with Playwright and Edge installed to check the redesign on the rehearsal server. The Rann of Kutch cover uses [Rudolph.A.furtado's CC0 photograph of Dhordo](https://commons.wikimedia.org/wiki/File%3A%27WHITE_DESERT%27_at_Dhordo_in_Great_Rann_of_Kutch.JPG).

- [x] 68 Python tests passed with the isolated Python 3.12 dependencies above. Replace `-u recording/demo.py` with `-m unittest discover -s tests` to repeat.
- [x] `npm --prefix frontend test`, `npm --prefix frontend run typecheck` and `npm --prefix frontend run build` passed. No frontend lint script is configured.
- [x] Local API rehearsal reached independent approval and reconciled exactly one ledger entry.
- [x] Fresh Edge session completed the trip replay, steward record inspection, four guide checks, video playback, MP4 report submission, moderation, mission join and wallet display. The script saved 21 views.
- [ ] Verify photo rights and listen to narration before sharing.
- [ ] Film live camera, geolocation and reviewer actions if showing those interactions. The automated seed used synthetic API inputs.
- [ ] Validate separately on AWS before making deployment claims.
