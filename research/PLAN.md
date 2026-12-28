# Plan: does AI reduce entry-level hiring?

Written on 28 December 2026, before any hiring result was calculated. Later changes are listed at the end, with the reason.

## Question

Since ChatGPT was released (30 November 2022), has hiring of workers aged 22-25 fallen more in occupations highly exposed to
generative AI than in less exposed ones, compared with the same gap for workers aged 35-49?

## What is already known

- [Brynjolfsson, Chandar and Chen (August 2026)](https://digitaleconomy.stanford.edu/app/uploads/2026/08/Canaries_August2026.pdf) use private
  payroll records. Employment of 22-25s in exposed jobs fell relative to other jobs, mostly through less hiring.
- [Bhardwaj (2026)](https://arxiv.org/pdf/2612.08082) finds a smaller fall (about 9%) in the public Current Population Survey (CPS). It
  measures where people work, "not hiring".

**What this adds.** The CPS interviews the same homes in consecutive months. Linking people from one month to the next shows who has
just been hired, so the hiring question can be tested with public data.

## Data

- CPS basic monthly files, January 2020 to the latest month. All use the 2018 occupation codes. October 2025 was never collected.
- People are linked on household and line number, and kept if sex matches and age changes by -1 to +2 years.
- AI exposure: the GPT-4 beta score of [Eloundou et al.](https://github.com/openai/GPTs-are-GPTs), averaged to census occupations.
- High exposure is the top two fifths of employment (ages 22-64) in the base year.

## Main test

- **Outcome:** hires from non-employment: employed this month, not employed last month. This is counted in the new job's occupation.
- **Years** run December to November. The base year is December 2021 to November 2022.
- **Model:** Poisson regression on hires by occupation, age group and year, with fixed effects for occupation x age group,
  occupation x year and age group x year. The estimate is high exposure x young x after.
- **After** is December 2022 onward. The year-by-year version shows when any change begins.
- **Uncertainty:** standard errors clustered by occupation, because exposure varies by occupation.

## Decision rule

- **Evidence of a fall:** the main estimate is negative, its 95% range excludes zero, and the placebo test finds nothing.
- **No clear effect:** the 95% range includes zero. The smallest effect the test could reliably detect will be reported.
- Other results are secondary and will not replace the main one.

## Secondary results

1. All hires, including moves from one employer to another. 2. Employment, to compare with earlier papers.
3. Moves from work to non-employment, to separate less hiring from more job loss.

## Checks

1. **Placebo date:** pretend the release was December 2021, using data up to November 2022 only.
2. **Placebo group:** ages 50-64 against 35-49.
3. Leave out computer occupations.
4. Leave out 2020 and 2021.
5. Compare only within broad occupation groups (group x young x year effects). This absorbs shocks such as interest rates
   that hit whole groups, for example technology or construction.
6. Exposure as a continuous score, and the human-rated version of it.
7. Ages 22-27 instead of 22-25.

## Limits known in advance

- This cannot prove that AI is the cause. Other shocks after 2022 may have hit the same occupations.
- Few young hires are observed in any one occupation, so estimates will be imprecise.
- Linking misses people who move home, and young people move often.

## Changes after the plan was saved

- **Three tests added after seeing the results.** The two score checks showed a fall while the main test did not. The score was therefore also
  tested with the placebo date, without 2020 and 2021, and within broad occupation groups. They are labelled "Added later".
- **Hires start in February 2020,** because January 2020 has no earlier month to link to. The same applies to November 2025, after the missing October.
- Nothing else changed. The main test and the decision rule are as planned.
