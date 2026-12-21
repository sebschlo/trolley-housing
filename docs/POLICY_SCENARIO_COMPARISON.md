# Policy scenario comparison

Missing Units models the net change in Pennsylvania's housing stock from 2027 to 2031. The five-year baseline of **129,989 permits**, about **106,600 net homes**, extends the 2022–2025 permit average. Each reform is evaluated separately.

| Reform | Low | Central | High | Main driver |
| --- | ---: | ---: | ---: | --- |
| ADU legalization | 2,454 | 9,809 | 24,528 | Homeowner uptake under comparable policies, on lots measured to have room |
| Missing-middle housing | 7,658 | 17,852 | 30,605 | Philadelphia rowhouse conversions, reform-city rates for detached homes, county duplex feasibility |
| 50% cut to Pennsylvania development fees | 219 | 531 | 2,352 | The size of real Pennsylvania fees relative to county development costs, and the housing supply response |

Values are net homes added: permitted new homes times 0.82 net homes per permit for ADUs and fees, and homes added net of the house on the lot for missing middle. The central cases equal about **9.2%**, **16.7%** and **0.5%** of the net baseline. At the competition's $50,000 fee benchmark, the fee cut would add 2,238, 3,732 and 8,209.

### By county type

| County type | Counties | Baseline | ADUs | Missing middle | Fee cut |
| --- | ---: | ---: | ---: | ---: | ---: |
| Philadelphia | 1 | 13,749 | 479 | 4,884 | 93 |
| Allegheny | 1 | 13,888 | 773 | 1,104 | 76 |
| Philadelphia suburbs (Bucks, Chester, Delaware, Montgomery) | 4 | 19,552 | 3,586 | 4,408 | 80 |
| Other urban (291+ people per square mile) | 13 | 34,202 | 3,300 | 5,345 | 171 |
| Rural | 48 | 25,196 | 1,671 | 2,111 | 111 |

Central cases, five-year net homes. Philadelphia carries the largest missing middle addition relative to its baseline (36%), because its single family stock is mostly rowhouses, where conversions are common. Only a quarter of its single family lots have room for a backyard ADU, against 81 to 97 percent in the suburbs and Allegheny.

## What determines the results

- **ADUs.** The model applies uptake of 0.02%, 0.08%, or 0.20% a year to single family homes on lots with room for a unit: at least 1,200 sq ft open, measured from parcels and building footprints in six counties and estimated from the attached share of homes in the rest. It phases in uptake during the first two years. A county ADU feasibility factor moves uptake toward counties where a rented ADU pays, without changing the statewide total. Comparable jurisdictions supply the uptake assumptions. Pennsylvania’s published county permits group new ADUs with other housing.
- **Missing middle.** Attached homes use about 2.4 additional conversions per 1,000 a year, from an observed Philadelphia comparison. Detached homes use 0.27 projects per 1,000 a year, the mean of Portland and Minneapolis after they legalized middle housing. A county feasibility factor scales both. The low case uses Philadelphia's 2010 to 2018 comparison and Minneapolis's rate; the high case uses Portland's rate and lets stronger markets reach twice the Philadelphia rate.
- **Fees.** Pennsylvania's published fees for a new home come to about $4,900 in Philadelphia, $7,100 in a typical township and $14,300 where a township adds a transportation impact fee, far below the $50,000 benchmark. The baseline permit count is multiplied by half that fee as a share of county development cost and by a supply elasticity of 0.3, 0.5, or 1.1. Published U.S. estimates inform the elasticity; they measure ten-year responses, so the five-year effect is more likely near the low case.

## What policymakers can take from the comparison

Missing-middle housing yields the largest addition in the central case, but its range overlaps the ADU range: with all uncertain inputs varying together, missing middle runs about 14,200 to 21,700 and ADUs 6,500 to 18,300 (10th to 90th percentile). Cutting Pennsylvania's actual fees in half adds the least by far, about 440 to 1,120, because the fees are a small part of what a new home costs; even the $50,000 benchmark adds less than either zoning reform. These comparisons help identify which assumptions drive the results. Local zoning eligibility, financing, and construction completion rates fall outside the model’s scope.

See [Model and assumptions](MODEL_AND_ASSUMPTIONS.md) for formulas, the Pennsylvania permit audit, and interpretation limits. See [Data provenance](DATA_PROVENANCE.md) for sources.

## AI disclosure

We used AI assistants throughout this project, mostly GitHub Copilot, ChatGPT (including OpenAI Codex) and Claude. The team made the modeling decisions, checked the results, and is responsible for all submitted code, numbers and text. No AI model or hosted AI service runs inside the tool. See [Disclosures](DISCLOSURES.md).
