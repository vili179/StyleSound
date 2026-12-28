# Hosting the demo for free

Checked on December 28, 2026.

The demo runs on Render's free plan: 512 MB of memory and a tenth of a CPU. It sleeps after 15
minutes without visitors and takes about a minute to wake. Render
[deletes a free database](https://render.com/docs/free) 30 days after it was created, plus 14 days
of grace, and does not back it up. The blind test needed a database that outlives restarts, but it
closes on December 31, 2026. After that nothing a visitor does has to be kept: past outfits and
artist choices are stored in the visitor's own browser.

| Option | Free for good | Cost of using it |
| --- | --- | --- |
| **PostgreSQL inside the demo image** (chosen) | Yes | New data is lost at every restart, which is fine now |
| [Neon](https://neon.com/pricing) | Yes: 1 GB, no card, no expiry | One more account and service that can fail |
| New Render database every month | No, by hand | The demo breaks when someone forgets |

The last stage of the `Dockerfile` loads the songs while the image is built. The `demo` job in CI
starts that image with 512 MB, sends it 40 photos, kills it and starts it again.

## Switching over after the vote

1. After closing time, save the result: `uv run python scripts/save_study.py https://stylesound.onrender.com`.
   The script refuses while voting is open and works the totals out again from the ballots. The
   ballots hold no voter ids. Commit `src/stylesound/study_result.json`.
2. Merge the change that adds the demo image. Render builds and deploys it once CI passes.
3. Check that `/healthz` reports the songs and `/api/study/results` still shows the saved result.

The old database is left alone and expires by itself. Until then the raw votes are still in it, and
going back means reverting one commit.

If visitors' data must be kept one day, create a free Neon project, put its address in Render as
`DATABASE_URL`, and deploy the `web` stage instead of `demo`. The code does not change.
