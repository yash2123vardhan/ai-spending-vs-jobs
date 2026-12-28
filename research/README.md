# Does AI reduce entry-level hiring?

**Short answer: not clearly, in public data so far.** After ChatGPT was released, hiring of 22-25s in AI-exposed jobs fell by an
estimated 8% relative to other jobs and older workers. The 95% range runs from a 21% fall to an 8% rise, so the change could be zero.

![Hiring of 22-25s in AI-exposed jobs by year](hiring_by_year.png)

## What is new here

A recent paper used the same public survey but measured where people work, "not hiring" ([Bhardwaj, 2026](https://arxiv.org/pdf/2612.08082)).
The survey interviews the same homes in consecutive months. This project links people from one month to the next, which shows who was
**just hired**. The [plan](PLAN.md) was [saved before any result was calculated](https://github.com/yash2123vardhan/ai-spending-vs-jobs/commit/0b59dc9).

## Results

Each row compares high-exposure with low-exposure jobs, young with older workers, and after with before December 2022.

| Test | Change | 95% range | Reading |
|---|---:|---:|---|
| **Main: hired from outside work** | **-8%** | **-21% to +8%** | **No clear effect** |
| All hires, including moves between employers | -6% | -17% to +7% | No clear effect |
| Employment | -10% | -14% to -6% | Clear fall |
| Leaving work | -16% | -28% to -1% | Fell too |

- **Employment did fall,** close to the 9% that Bhardwaj finds with a different method.
- **It is not explained by more people leaving work.** The number of young people leaving exposed jobs fell as well. That
  fits [Stanford's payroll study](https://digitaleconomy.stanford.edu/app/uploads/2026/08/Canaries_August2026.pdf), which points to weaker hiring.
- **But the hiring fall cannot be confirmed here.** This test could reliably detect only a fall of about 20% or more, so a smaller one may be real.

## Checks

| Check | Change | 95% range |
|---|---:|---:|
| Pretend the release was December 2021 | -2% | -20% to +20% |
| Ages 50-64 against 35-49 | -5% | -17% to +8% |
| Without computer occupations | -8% | -22% to +8% |
| Without 2020 and 2021 | -4% | -24% to +21% |
| Only within broad occupation groups | +18% | -10% to +55% |
| Ages 22-27 | -5% | -17% to +9% |
| Exposure as a score, per standard deviation | -8% | -13% to -2% |
| Human-rated score, per standard deviation | -7% | -12% to -1% |

**Two checks do show a fall, and they are not strong enough to change the answer.** Both use exposure as a detailed score instead of
high or low. Three more tests, added after seeing this, show that the result is fragile:

| Added later, using the score | Change | 95% range |
|---|---:|---:|
| Pretend the release was December 2021 | -5% | -13% to +4% |
| Without 2020 and 2021 | -5% | -13% to +5% |
| Only within broad occupation groups | +1% | -14% to +18% |

The fall disappears when similar jobs are compared with each other. It may therefore reflect what happened to whole fields, such as
technology or office work, and not AI itself.

## Method

- **Data:** Current Population Survey, January 2020 to November 2026, 82 monthly files. October 2025 was never collected. About 89% of the
  people who could be linked to the month before were linked. The main test rests on 8,862 young hires.
- **Hire:** employed this month and not employed last month, counted in the new job's occupation.
- **AI exposure:** the GPT-4 score of [Eloundou et al.](https://github.com/openai/GPTs-are-GPTs). High exposure means the top two fifths of 2022
  employment. Occupations without a score hold 1.3% of employment and are left out.
- **Model:** Poisson regression with three sets of fixed effects, for occupation $o$, age group $a$ and year $t$:

$$E[\text{hires}_{oat}] = \exp\left(\beta \cdot \text{High}_o \cdot \text{Young}_a \cdot \text{After}_t + \alpha_{oa} + \gamma_{ot} + \delta_{at}\right)$$

- **Standard errors** are clustered by occupation. Percentages are $100(e^{\beta}-1)$.
- **Test of the code:** on made-up data with a 30% fall built in, it found 29.8% on average. With no fall, it found 0.6%.

## Limits

- **This does not prove or rule out an AI effect.** Interest rates, the technology slump and remote work changed over the same years.
- **It is imprecise.** Few young hires are seen in any one occupation.
- **Linking misses people who move home,** and young people move often. The weights are not adjusted for this.
- **The year before the release was unusual,** because hiring was still recovering from the pandemic.
- **Several tests were run.** With this many, one or two can look significant by chance.
- **Not peer reviewed,** and built with Claude, made by Anthropic, an AI company.

## Next step

Payroll or job-posting data by employer would show hiring directly and in much larger numbers. Adding survey years before 2020 would give a
calmer "before" period, but needs a careful match between old and new occupation codes.

## Run it

```bash
python scripts/hiring_test.py   # results and chart, from the saved counts
python scripts/fetch_cps.py     # rebuild the counts (downloads about 9 GB)
```

All results are in [`results.csv`](results.csv) and [`yearly.csv`](yearly.csv).
