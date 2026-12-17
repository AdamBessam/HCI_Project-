# Hint control study protocol, 17 December 2026

Draft for team review and pilot planning. The question bank has had a desk check. We have no participant or pilot results for this version.

## Design

We ask whether the way learners access hints changes their immediate learning gain. Each participant works through two blocks, one on Mendelian genetics and one on mechanical transmissions. They use each interface once.

- **System-controlled**. The first request reveals level 1. Each further request reveals the next level until level 4.
- **Learner-controlled**. The learner can directly open any level from 1 to 4, including level 4 on the first request.

Use the same titles, level content and four numbered levels for each exercise in both interfaces. In both, hints are optional, revealed hints remain available for review, and a learner can submit without viewing any hints. Reset hint state for each exercise. Make an eligible level immediately available. There is no cooldown and there are two conditions. Keep the question layout, timers, instructions, number of exercises, reference controls and feedback policy the same. In the condition tutorial, demonstrate the controls without revealing study content.

The word *tutor* in the existing questionnaire refers to the interface used to access the hints. Use that term consistently when introducing the interface.

## Content handoff

The draft banks are [genetics.json](../../content/dual-domain/genetics.json) and [transmissions.json](../../content/dual-domain/transmissions.json). Each has `schemaVersion`, `id`, `title`, `reference`, `forms` and `training`. The two form arrays are ordered for the two timed pages. Each assessment and training question has four options with stable IDs A–D and one `correctOptionId` for server scoring. Each training exercise has an introductory prompt, two questions and four shared exercise-level hints. Deliver the hint text at its eligible reveal and keep keys on the scoring side. Use the same immutable version for rendering and scoring a session.

The [validation notes](validation.md) include the matching matrix, answer and distractor checks, and hint progression. The [pilot plan](pilot.md) covers the desk review, rehearsal and human checks.

## Allocation

Use permuted cycles of 16 allocations, with one occurrence of every combination of these four binary choices in each cycle. Shuffle the allocations with a recorded seed before assignment. Assign the next concealed allocation in enrollment order.

| Allocation factor | Values |
| --- | --- |
| First domain | Genetics / transmissions |
| System-controlled domain | Genetics / transmissions |
| Genetics sequence | X pre, Y post / Y pre, X post |
| Transmissions sequence | X pre, Y post / Y pre, X post |

Condition order follows from the first two factors. The two form directions are allocated independently. Keep the two training exercises in bank order in each domain. Log the planned and actual allocation and show counts by cell, including missing pairs. For planning, 16 assigned participants fill one cycle and 32 fill two. Set the sample size, closing date and stopping rule after the pilot and before enrollment. Determine them from available time and the paired effect size we want to detect. Keep any later extension independent of the study outcomes.

## Session flow

1. Obtain the course-required consent and record prior familiarity for both topics using the same scale (never studied, seen but not practised, practised, comfortable solving similar problems). Record prior participation in a pilot or exposure to the study materials. Give the same instructions on allowed resources to everyone. Participants can use the provided reference and blank scratch paper. Use the same rule for calculators in both blocks (the draft allows a basic calculator). Use a neutral practice screen to show timed pages and the reference control.
2. Open the assigned domain block with untimed reference reading. Start the first assessment page only when the participant confirms readiness. The reference sheet is accessible from block entry through the block, including on **both assessments**. Keep the same placement and content on all pages and in both conditions. Reference access during a timed page shares that page's clock. Introduce the reference without working through any assessment or training item with the participant.
3. Give the pre-test, eight questions in two forward-only pages of four. Each page has a **provisional two-minute cap**. Allow choice changes and review _within_ the page until manual submit or timeout. The server starts each timer when it activates the step (`step_started`). It activates the first pre-test page only after the participant confirms readiness. Save selections on submit and at timeout. Provide neither tutor hints nor correctness feedback during assessment.
4. Introduce the assigned hint controls and give two training exercises in bank order, each with a **provisional three-minute cap**. Participants can answer either question at any point and use the domain reference and tutor as needed. Score the final selections and record hint exposures. To keep feedback exposure defined by the assigned interface, the tutor supplies worked help through the hints. Give the same neutral acknowledgment on submit or timeout.
5. Immediately before post, ask “What percentage of the eight questions on the next assessment do you expect to answer correctly?” Accept an integer from 0 to 100. Show that each correct answer is worth 12.5 percentage points. Keep the reference available and hold post-test content until this answer is saved.
6. Give the other form using the same rules as pre. Then administer the seven Perceived Choice items and the separate manipulation check for this block before any score is shown.
7. Offer a two-minute break between domains. After both blocks and both questionnaires, ask the optional explanatory questions, then debrief. Keep scores, keys and worked assessment solutions off the study screens until both blocks and questionnaires are finished.

Timed work totals 28 minutes at the provisional caps (two assessments at four minutes and two exercises at three minutes in each block). Check the full-session duration separately. Consent, introductions, transitions, the break and questionnaires use additional time.

## Perceived Choice and explanatory questions

Use the seven original study items from [content/texts.json](../../content/texts.json) at `questionnaire.items`. Copy the existing wording, order, IDs `imi_pc_1` through `imi_pc_7` and 1–7 anchors (“not at all true” to “very true”). This is the study's existing tutor-specific adaptation of the IMI Perceived Choice scale. [Center for Self-Determination Theory, Intrinsic Motivation Inventory](https://selfdeterminationtheory.org/intrinsic-motivation-inventory/)

Store the raw item ratings. For items 2, 3, 4, 5 and 7 use `8 − raw`. Average all seven after reversal when every response is valid. For example, raw values `6, 2, 2, 3, 1, 5, 2` score `41/7`, about 5.86. Use the existing separate manipulation check “How much did the tutor let you decide what to do next?” with its 1–7 anchors (“not at all” to “completely”). Its answer is outside the seven-item average.

Collect explanatory responses after both blocks, using the actual part number and domain name for each of the first two prompts. These prompts are optional and have no numeric score.

| Field | When | Wording |
| --- | --- | --- |
| `help_seeking` | Once per part | Think about the first time you opened a hint in this part. What made you open it then? If you did not open a hint, what made you continue without one? |
| `perceived_usefulness` | Once per part | Which part of the help, if any, changed what you did next? If you did not use any hints, you can say so. |
| `interface_preference` | Once after both | If you were learning a third topic, would you prefer to open hints in order, choose any hint level, or have no preference? What makes you say that? |

Report response counts and recurring reasons with denominators. Compare explanations with recorded hint use where available. Treat free text as an account of the learner's experience. Summarize any extra follow-up probes used in the pilot separately.

## Outcomes and analysis

The participant is the unit of analysis. Auto-score the final selections for the eight scheduled items. An unanswered item on a completed or timed-out page counts as incorrect. A page missing because of withdrawal or an unrecoverable device failure is missing data. Retain all raw choices, timeout and missingness indicators. Include completed timed-out pages in the primary analysis and publish exclusion counts by condition, domain, form and period. Exclude pilots, rehearsals, withdrawals, protocol-version mismatches and sessions missing a usable pre/post pair in either condition. Retain condition pairs regardless of the number of hints opened. Analyze each secondary comparison on its own complete pairs.

- **Primary learning gain.** Score each form as `100 × correct / 8`. For each block compute `post − pre` in percentage points. For each participant compute `system gain − learner gain`. Test whether the mean paired difference is zero using a two-sided paired t-test at .05. Report the mean paired difference and 95% confidence interval, both condition means, the paired standard deviation and the number of pairs. Show the difference distribution and report an exact sign test on nonzero pairs as a sensitivity check (it tests the direction of differences). If the paired variance is zero, report the observed constant and skip the t statistic. [NIST, analysis of paired observations](https://www.itl.nist.gov/div898/handbook/prc/section3/prc311.htm)
- **Time gain.** Sum actual elapsed time for the two pages of each form, from server activation (`started_at_ms`) to accepted submission or timeout (`submitted_at_ms`), capped at 120 seconds per page. This includes page delivery, browser rendering and submission latency. Exclude any interval between the previous submission and the next activation. Compute `pre seconds − post seconds` per condition and compare paired gains `system − learner`. Positive values mean more time was saved with the system-controlled interface. Report timing with score change, timeout and unanswered rates. Describe timing among fully answered forms as a sensitivity check, since early submission or a missed page can change time without showing faster problem solving.
- **Prediction.** Compute `predicted percent − post percent` per block and compare `system − learner`. Positive block errors indicate overprediction. Also report absolute prediction errors descriptively, because positive and negative signed errors can cancel.
- **Perceived Choice.** Compare `system mean − learner mean` using the seven-item score. Report the manipulation-check rating separately.
- **Secondary inference.** Use two-sided paired t-tests on the three secondary paired contrasts (time gain, signed prediction error and Perceived Choice), with Holm adjustment across those three tests. Report effects, unadjusted 95% intervals, raw and adjusted p-values, and pair counts. If a paired contrast has zero variance, describe it and use 1 as its placeholder for Holm so that the family size stays three. Report the manipulation-check contrast and absolute prediction errors descriptively.
- **Sensitivity to allocation.** Report means and pre/post distributions by domain, period and form direction. If cell counts support it, regress the participant's paired gain difference on which domain received system control, whether system control came first, and the two domain-specific form directions coded `+1` if X was pre and `−1` if Y was pre, multiplied in each domain by `+1` for system or `−1` for learner. Report the adjusted intercept with its interval. Show first-block gains by assigned condition within domain as a descriptive check for carryover. Sparse cells limit interpretation.
- **Exploratory help use.** Report no-help rates, time to first reveal among users, level reached, first reveal at level 4, and time from level-4 reveal to submit. Report level-4 access in both conditions and direct first-level-4 access as a learner-controlled affordance. Describe associations with gain as exploratory, since difficulty and prior knowledge can drive both help use and score.

Freeze the protocol, scoring keys, allocation list generation, analysis rules and implementation version before running the study. Export participant ID, cohort, protocol and bank versions, allocation cell and period, domain, condition, form and page IDs, item and option IDs, final choices, server activation and submission timestamps and submit reason, training timestamps and choices, hint reveals and revisits, reference openings and closings, prediction, seven raw IMI responses, manipulation check, explanatory responses and deviations. Use the server clock for durations. The browser’s `problem_shown` event helps diagnose display delays and does not start or reset a timer. Separate pilot and rehearsal data from study data.

## Redesign and limits for the report

The 16 December internal run raised two problems with the Python protocol. Completing three parts took about 65–75 minutes for the tester, and closely related code variants made it hard to separate problem solving from remembering earlier steps. The 17 December redesign uses two blocks and fixed-answer scoring. The blocks use different knowledge: genetics asks learners to combine and condition inheritance outcomes, while transmissions asks them to propagate signed ratios along a gear path. The alternate forms preserve the reasoning and change the inputs, traits or gear layouts. The practice answers differ from the correct assessment answers within each domain. MCQ keys also remove the need to adjudicate multiple equivalent code completions. [16 December pilot amendment](../pilot-amendment-2026-12-16.md)

We removed the wait between hints so that imposed delay cannot directly consume more of the system-controlled practice time. Both interfaces offer the complete solution. The contrast is between opening the same help in order and choosing a level directly. A difference can include the number of clicks, information seen along the way and the choice of where to start. The experiment cannot isolate those mechanisms.

The two domains should reduce direct transfer of domain facts. General strategies can still carry over, such as breaking a problem into steps, finding rules in a reference, working backward, handling ratios and deciding when to ask for help. Interface familiarity, fatigue and prior coursework can also affect the second block. We balance domain, condition and form order and inspect order effects. With one block per condition, the study estimates the average contrast across these two topics. It has limited scope for estimating condition effects separately within each domain or distinguishing fatigue from carryover.

The assessments measure immediate performance with the reference available and without tutor hints. Reopening the sheet, test familiarity, multiple-choice recognition and guessing can affect scores. There is no delayed retention measure or comparison with an untrained group. The gains alone cannot identify how much change comes from the practice itself. The 8-item score moves in 12.5-point steps, and the two-minute pages may make reading and speed part of the outcome. The models assume complete dominance and independent inheritance for the chosen traits, and ideal external gears. Difficulty, timing and form equivalence are design targets pending human checks.
