# SupplyMap

A free, public-data map of who supplies whom, one industry at a time, with every link traced to its source. The website lives in `site/` (see "The public website" below); everything else here keeps its data fresh.

The SEC pipeline reads the latest 10-K, 10-Q and 20-F filings for every company in an industry list. It finds the sentences that name another company on the map and turns each one into a suggested link (supplies, competes or holds a stake), plus customer-concentration facts like NVIDIA's "Customer A: 22% of revenue". Nothing reaches the map until you approve it.

## Setup (once)

You need Python 3.9 or newer. There's nothing to install.

```bash
export SEC_USER_AGENT="Your Name you@email.com"   # the SEC blocks requests without this
export ANTHROPIC_API_KEY="..."                     # optional: Claude classifies each mention
```

Without an API key, keyword rules classify the mentions. They're fast and free but blunter: for example, they label a sentence mentioning both a competitor and a customer as "competes". With a key, Claude reads each sentence. That costs a fraction of a cent per mention, and you can change the model with `CLAUDE_MODEL`.

## Industries

Each industry has its own company list in `industries/<name>/companies.json` and its own results in `data/<name>/`. There are five so far: `ai-chips` (the default), `oil-gas-shipping`, `ev-batteries` (lithium miners, battery makers, car chips and parts, carmakers, charging), `medicines` (suppliers to drug makers, drug makers, distributors, pharmacies and insurers) and `energy` (turbines, solar and wind, uranium and new reactors, grid gear, energy storage, power producers, utilities, and the big power buyers). Each industry has 3 to 7 stages, set in its `industry.json`. Add the industry name after any command:

```bash
python pipeline.py run oil-gas-shipping
python pipeline.py review oil-gas-shipping
python pipeline.py export oil-gas-shipping
```

To add an industry, make a new folder under `industries/` with:
- `companies.json`. Each company has a `col` from 0 to 4 (its category on the map), a one-line `role` in plain words and a `domain` (its website, used for its logo).
- `industry.json`: its `title` and the names of its five `columns`, which `export` copies into `map_data.json`.
- Optionally `seed_approved.json`, hand-researched links to start the map with.

The scheduled job picks up every folder on its own, and a company can sit in more than one industry (Microsoft is in AI chips and Energy); new filings then update both.

## Daily use

```bash
python pipeline.py run       # download new filings and find candidate links
python pipeline.py review    # y approve · n reject · e edit the wording · s skip · q quit
python pipeline.py export    # approved links -> data/<industry>/map_data.json
```

For AI chips, the first run starts from `industries/ai-chips/seed_approved.json`, which holds the 43 links and 16 facts researched by hand, so you only ever review what's new. When a filing confirms a link that's already on the map, review labels it "already on the map". Approving it adds the filing as a second source.

## Updating the map

Nothing to do by hand: the scheduled job exports every industry's `map_data.json` after each run, and the `Publish website` workflow rebuilds the site from it. Filings are cached in `data/<industry>/filings`, so reruns only download what's new. Suggestions you already approved or rejected never come back.

To run it on your own computer every night at 7:00 (macOS or Linux), add this line with `crontab -e`:

```
0 7 * * * cd /path/to/supplymap && SEC_USER_AGENT="Your Name you@email.com" python3 pipeline.py run ai-chips >> data/run.log 2>&1
```

## Being first: live filings and live tankers

**New filings within minutes.** `python pipeline.py watch` checks the SEC's live feed of new filings every 5 minutes, for every company in every industry. When a tracked company files a 10-K, 10-Q, 20-F, 8-K or 6-K, it downloads it right away, finds candidate links, and adds an entry to `data/<industry>/new_filings.json`. Add `--once` for a single check, which suits a scheduled job.

**Live tankers.** `python ships.py` takes a snapshot from Digitraffic, Finland's free and open ship-position feed (no sign-up, no key). It covers the Gulf of Finland, the route to Russia's Baltic oil ports. It counts tankers in the area, how many are heading to Ust-Luga, Primorsk, Vysotsk or St Petersburg, how many sit deep in the water (likely loaded), and how many declare no destination ("for orders"). It also flags ships of tracked tanker companies, using fleet names from their own filings (`ships/fleets.json`). Each run writes `ships/latest.json` and adds a row to `ships/history.csv`.

`python ships.py --source aisstream` listens to six global chokepoints (Hormuz, the Persian Gulf terminals, Bab el-Mandeb, Suez, Malacca, the US Gulf Coast) instead. It needs a free key from aisstream.io saved as `ships/aisstream_key.txt` and `pip install websockets`. AISStream paused new sign-ups in December 2026, so this waits until they reopen.

Ship data shows position, speed, declared destination and how deep a ship sits, but not whose cargo it carries.

**Fresh news for every company.** `python news.py` reads free news for every company in every industry: a Google News headline feed per company, the company's own press-release feed if `press_feed` is set, and new SEC filings caught by `watch`. `python news.py --loop` repeats every 10 minutes. It keeps only headlines that name the company, merges the same story from different outlets, tags every tracked company a headline names, and keeps 30 days in `data/<industry>/news.json`. We store the headline, source, time and link, never article text. `export` adds the newest 400 stories to `map_data.json`.

New companies get news automatically once they're in a `companies.json`. Optional fields per company:
- `news_query`: the search to use when the name alone is ambiguous, e.g. `"Shell" oil OR LNG`.
- `news_context`: words a headline must contain (or the ticker) to count, for common-word names like Frontline.
- `press_feed`: the URL of the company's press-release feed.

`news_filters.json` drops low-value stock chatter (auto-generated "is it a buy?" pieces, quote pages) by source or headline pattern. Edit it freely. With `ANTHROPIC_API_KEY` set, Claude also writes a one-line summary per story and suggests supplier, customer or stake links from headlines for review. The news reader never sends your SEC contact details to news sites.

## The public website

`site/` holds the website: one page (`index.html`, `app.js`, `style.css`) with the map, a company list, company pages and news for every industry, plus the tanker tracker under oil. Company pages show the TradingView share-price chart, quarterly revenue and profit (green for profit, red for loss), key facts, every connection with its source, and news.

`python build_site.py` builds it into `_site/` with all the data and logos it needs; try it locally with `python -m http.server -d _site 8000`. The `Publish website` workflow rebuilds and publishes it to GitHub Pages after every data update. One-time setup: in the repository's Settings > Pages, set Source to "GitHub Actions". It's an open beta for now: everything is visible, with no accounts or Pro plan yet.

## Revenue and profit

`python financials.py` saves the last quarters of revenue and net income for every company to `data/<industry>/financials.json`, and `export` copies them into `map_data.json`. Numbers come from the SEC's XBRL data (the companies' own 10-Q, 10-K and 20-F filings) when the company files with the SEC and `SEC_USER_AGENT` is set, otherwise from Yahoo Finance's public fundamentals feed. Fourth quarters, which only appear inside the full-year 10-K, are worked out as the year minus the first three quarters. Quarters are named by the day they ended, since fiscal years differ. The scheduled job runs it once a day.

## Logos

`python logos.py` saves each company's own website icon as `logos/<domain>.png`, trying Google's favicon service, icon.horse and DuckDuckGo and keeping the biggest. It only fetches logos that aren't saved yet (`--refresh` redoes them all) and writes `logos/index.json` with each logo's width, so a page can show initials instead of a tiny or missing one. A few sites block these services (AMD and TSMC, for example); those companies keep their initials. If a service hands back a stand-in letter instead of the real logo, add `"logo": false` to that company in `companies.json` and delete its file. The scheduled job runs it too.

## Adding companies

Add an entry to `industries/<name>/companies.json`. `cik` is the company's SEC number, which you can look up at sec.gov/edgar/searchedgar/companysearch. Use `null` for companies that don't file with the SEC, like Samsung or OpenAI: other companies' filings still mention them. `check` is a word from the company's official SEC name. If the CIK points to a different company, the run skips it and tells you.

## Limits worth knowing

- Many companies don't name their customers, and the SEC only requires a disclosure when a customer passes 10% of revenue. NVIDIA, for instance, calls its biggest buyers "Customer A, B, C". The pipeline captures those as facts, but naming them still takes analyst work.
- Foreign companies (TSMC, ASML) file a 20-F once a year, so their links refresh less often.
- The SEC allows up to 10 requests per second. The script stays under that and retries on errors.

## Tests

```bash
python -m unittest discover tests
```

The tests run offline against real excerpts from Lam Research's 10-Ks and mocked SEC and Claude responses.
