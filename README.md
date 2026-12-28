# AI spending, layoffs and the revenue it has to earn

Data and a reproducible model covering 2024 to December 2026: what companies spend on AI
infrastructure, how many job cuts they blame on AI, how much revenue the spending needs,
and whether people's fears match the evidence.

![AI-cited layoffs and capital expenditure by quarter](output/01_layoffs_vs_capex.png)

## Key findings

1. **AI is cited in far more job cuts, but not in most of them.** US employers cited AI in 142,393
   announced cuts from January to November 2026, up 160% on the same months of 2025. That is 21% of
   all announced cuts, against 1.7% in 2024. Total cuts fell 41%, partly because 293,753 federal
   DOGE cuts in 2025 did not repeat.
2. **Spending is growing much faster than cash flow.** Microsoft, Alphabet, Amazon and Meta raised
   cash capex 65% in 2025. In 2026 Q3 they spent $202bn, and their combined free cash flow was
   negative (-$26bn).
3. **Layoffs do not pay for the build-out.** At an assumed $300,000 per job, the 2026 cuts at Amazon,
   Meta, Microsoft and Oracle save 1% to 7% of each company's 2026 capex.
4. **The base case needs about $518bn of AI revenue a year.** OpenAI and Anthropic together run at about
   $131bn, a quarter of that. The answer ranges from $276bn to $967bn across the grid, and rises to
   about $960bn if the 35% margin is measured before depreciation.
5. **Fear is overstated about AI layoffs and well founded about hiring.** 27% of US workers worry that
   technology will make their job obsolete, while 1% of laid-off workers name AI as the main reason.
   But in the occupations most exposed to AI, job-finding rates fell about 6 points more than in the
   least exposed.

## Live layoff counter

<!-- LIVE:START -->
| Live count | People | Data through |
|---|---:|---|
| US layoffs in 2026, all causes *(estimate)* | about 20,060,000 | Oct 2026 official, then projected |
| US layoffs in the latest official month | 1,567,000 | Oct 2026 |
| US job cuts where the employer cited AI, 2026 | 142,393 | Nov 2026 |

Updated 2026-12-28.
<!-- LIVE:END -->

**[Open the live counter](https://yash2123vardhan.github.io/ai-spending-vs-jobs/)** to see it tick and to search company notices.

Nobody publishes US layoffs as they happen, so the running total is an estimate: official months from the Bureau of
Labor Statistics, then the latest month's pace. Company names come from California, whose notices are updated twice a week.
Texas is left out because its open data stopped updating in mid-2026.
Everything runs on free services with no key, account or payment card.

## 1. Layoffs

| | 2024 | 2025 | Jan-Nov 2026 |
|---|---:|---:|---:|
| All announced US cuts | 761,358 | 1,206,374 | 692,510 |
| Technology sector | 133,988 | 154,445 | 178,450 |
| Cuts citing AI | 12,742 | 54,836 | 142,393 |
| AI share of all cuts | 1.7% | 4.5% | 20.6% |

[`data/layoff_events.csv`](data/layoff_events.csv) sets what ten company announcements said beside the
finances. Three patterns appear, and the labels are the author's judgement:

- **Moving money to capex:** Meta said its 10% cut helps "offset the other investments".
- **AI doing the work:** Block cut about 40% of staff and pointed to AI tools.
- **Restructuring or overhiring:** Amazon's chief executive said its October 2025 cut was about culture and
  "not even really AI-driven".

**Why the AI count is uncertain**

- Challenger counts *announced* cuts and the reason the *employer* gives. It does not test the reason.
- Companies may prefer to blame AI than weak demand or past overhiring ("AI-washing").
  [Oxford Economics](https://fortune.com/2026/01/07/ai-layoffs-convenient-corporate-fiction-true-false-oxford-economics-productivity/)
  and the [Yale Budget Lab](https://fortune.com/2026/02/02/ai-labor-market-yale-budget-lab-ai-washing/) found
  little sign of large-scale replacement as of early 2026.
- It can also be too low: in early 2025 Challenger logged 20,000 cuts under "technological update" and only 75 under AI.

## 2. Capital expenditure

![Capital expenditure by company](output/02_top_spenders.png)

- **What it buys.** Alphabet puts about 60% of technical infrastructure spending into servers and 40% into
  data centres and networking. Microsoft said about three quarters of its 2026 Q3 capex went to
  short-lived assets, mainly chips. No company was found that reports energy or grid spending separately. One
  outside estimate puts the building, power and cooling at $11-15bn of a $38-60bn, one-gigawatt campus.
- **How fast it ages.** Alphabet writes servers off over six years, Meta over 5.5. Amazon cut some from six
  years to five in 2025, citing the pace of AI, on the same day Meta lengthened its schedule.
- **How it is funded.** Six hyperscalers issued more than $250bn of investment-grade bonds in 2026 to
  mid-November, against $93bn and $19bn in the same periods of 2025 and 2024.
- **OpenAI** expected to spend about $50bn on compute in 2026. It is not added to the total, because it mostly
  rents capacity that other companies here have already paid for.

## 3. The revenue hurdle

![Required revenue by ROIC and margin](output/03_revenue_hurdle.png)

Net capital $K$ is AI capex $I_v$ from each year $v$, less straight-line depreciation. A share $s$ is
short-lived with life $L_s$, and the rest has life $L_l$. Spending falls mid-year, so age $a_v = 2026 - v + 0.5$:

$$K = \sum_v I_v \left[ s\left(1-\frac{a_v}{L_s}\right)^{+} + (1-s)\left(1-\frac{a_v}{L_l}\right)^{+} \right]$$

$$D = \sum_v I_v \left[ \frac{s}{L_s} + \frac{1-s}{L_l} \right]$$

Required revenue $R$ gives the target after-tax return $r$ at operating margin $m$ and tax rate $t$. It can
never be less than profit plus depreciation:

$$R = \max\left( \frac{rK}{m(1-t)},\ \frac{rK}{1-t} + D \right)$$

| Assumption | Base | Basis |
|---|---:|---|
| Target ROIC, margin, tax | 15%, 35%, 18% | Author's choice; first two varied in the grid |
| AI share of Big Five capex, 2024 / 25 / 26 | 55% / 70% / 75% | `[EST]` third-party estimate |
| Short-lived share, lives | 65%, 5.5 and 20 years | Near company disclosures; 20 years is assumed |

**Result:** $1,145bn of gross AI capex, $991bn net, $155bn of yearly depreciation, and **$518bn** of required revenue.

- **In customer terms:** if buyers need 50% more value than they pay, AI must create about $777bn of value a
  year. $518bn also equals about 1.4 billion paid seats at $30 a month.
- **Against actual revenue:** $131bn for the two largest model developers. Adding Microsoft's AI business,
  CoreWeave and Oracle's cloud infrastructure gives $223bn, but that **double counts**, since OpenAI and
  others are their customers.
- **Closing the gap** takes 3.4 years at 50% yearly growth, if no more capital were added.
- **The margin definition matters most.** Shorter server lives barely move the main result, because the margin is
  already after depreciation. If 35% is the margin *before* depreciation, the need is $962bn, or $1,225bn with
  three-year servers.

## 4. Do the fears make sense?

![Sentiment against outcomes](output/04_sentiment_vs_reality.png)

| Group | What they feel | What the data shows | Verdict |
|---|---|---|---|
| **Employed** | 27% fear obsolescence, a record; 34% under 45, 19% at 45+ | 1% of laid-off workers name AI; no clear link between AI exposure and job loss (Cleveland Fed) | **Overstated for now** |
| **Non-users of AI** | *Less* afraid: frequent users are over twice as likely to fear losing their job | In tech, 18% layoff probability against 6% for regular users | **Backwards** |
| **Job seekers** | No survey of this group found | In exposed work, job-finding fell about 6 points more and searches last 13+ weeks, up from 10.5 | **Concern justified** |
| **Students** | 61% pessimistic; 47% of those point to AI | 42.5% of recent graduates are underemployed; 1% of employers consider replacing juniors with AI; hiring plans are up 14% | **Partly justified** |

- **The risk is not being hired, rather than being fired.** The Dallas Fed finds the fall in young people's
  exposed employment comes mainly from fewer new entrants, not layoffs. It would add only about
  0.1 point to national unemployment.
- **College graduates are not the most worried.** 25% fear obsolescence, against 29% of non-graduates.
- **Leaving computer science is an understandable but uncertain bet.** Enrolment fell 8.1% in 2025 and 12.4% in
  2026. Recent computer science graduates had 7.0% unemployment in 2024 data, yet 35% of entry-level
  postings now ask for AI skills.
- **Treat employer optimism with care.** Hiring plans are not hires, and Stanford's payroll study still finds
  employment of 22-25s in exposed jobs down 19% relative to their peers.

## Run it

```bash
git clone <this repository> && cd <folder>
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
python scripts/analysis.py          # results and charts in output/
python scripts/analysis.py --check  # validate the data only
python -m pytest                    # tests
```

The notebook needs Jupyter as well (`pip install jupyter`).

## Live updates

Layoff data refreshes daily with no setup. A second GitHub Action runs every Monday. It fetches quarterly capex for Microsoft, Alphabet, Amazon, Meta and Oracle
from the SEC, runs the tests, redraws the charts and commits any change. To switch it on, add a repository secret
named `SEC_USER_AGENT` with a name and contact email, which the SEC asks for.

**Not automatic:** Challenger's counts of cuts citing AI, 2026 outlooks, AI run-rates and surveys. They have no free official feed, so
edit the CSV files when new reports appear.

## Data

| File | Contents |
|---|---|
| `data/ai_layoffs_capex.csv` | Long format, one figure per row: layoffs, capex, cash flow, debt, asset lives, AI revenue |
| `data/layoff_events.csv` | Company announcements: size, stated reason, financial context |
| `data/workforce_sentiment.csv` | Perceptions and outcomes for employed, unemployed and student groups |
| `data/live_capex.csv` | Created by the capex updater |
| `docs/live_layoffs.json` | Live layoff data, refreshed daily |

Every figure has a source, date and link, plus two labels:

- **`status`**: `REPORTED`, `DERIVED` (arithmetic on reported figures), `[EST]` (estimate or guidance) or
  `[VERIFY]` (missing or needs a manual check; blank if missing).
- **`source_tier`**: `primary` if it comes from the organisation itself, `secondary` if through another publication.

```text
data/  docs/  scripts/  notebooks/  output/  tests/  .github/workflows/
```

## Limitations

- **Many figures are second-hand.** Most capex rows come from sites that compile SEC filings. Check anything marked
  `secondary` before citing it.
- **Capex definitions differ.** 2026 figures for Microsoft and Meta include finance leases and earlier years do not, so
  their 2026 growth is overstated.
- **No company reports AI-only capex.** The AI share is an estimate, and it drives the hurdle.
- **The hurdle ignores indirect gains,** such as better advertising at Meta or internal savings. It also omits
  xAI in 2024 and CoreWeave in 2024-25, which were not located.
- **Run-rates are not revenue.** They multiply a recent period up to a year.
- **Surveys ask different questions of different people.** Gaps between them are indicative. The Gallup layoff
  gap is an association, not proof that using AI protects a job.
- **Most labour data covers the US only.**
- **Possible conflict:** this project was built with Claude, made by Anthropic, whose revenue appears in it.

This is research, not investment advice.
