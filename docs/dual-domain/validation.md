# Question bank checks

The draft has 32 assessment items, eight training questions across four exercises, and 16 exercise-level hints. Run the independent arithmetic check from the repository root with `python3 docs/dual-domain/verify_bank.py`. It enumerates equiprobable offspring for genetics and traces signed tooth passage for gear trains. For each of the 40 questions it checks all four choices against the calculation and requires exactly one match. It also checks the worked example results, form order, answer positions and IMI scoring fixture. The script transcribes the scenarios from the bank, so rerun the content review when wording or values change. The tables here record the separate check of the displayed choices and the assumptions used.

The genetics items apply complete dominance and independent assortment to fictional plant traits. The crosses below use ordered allelic draws so that, for example, the two paths producing a heterozygote both count. [OpenStax Biology 2e, Laws of Inheritance](https://openstax.org/books/biology-2e/pages/12-3-laws-of-inheritance)

## Form matching

Within each domain, use the same skill slots on the same pages. Slot 08 is last on the first page and slot 07 is last on the second page. Easier items come first on each page. Slot numbers are inventory IDs and are hidden on the participant screen. Times are desk estimates for solving each item including reading and entering an option, based on the steps in the table. The two forms may still behave differently with learners.

| X | Y | Page | Skill and matched operations | Intended difficulty | Estimated seconds per item, either form |
| --- | --- | --- | --- | --- | --- |
| GX01 | GY01 | 1 | Enumerate one heterozygous × homozygous cross, then count the stated genotype. Recessive target in X, dominant in Y. | Easy | 12–20 |
| GX03 | GY03 | 1 | Find one exact genotype probability at each locus, then multiply 1/2 by 1/4. | Medium | 18–30 |
| GX06 | GY06 | 1 | Restrict a four-outcome cross to three dominant offspring, then count the requested genotype. X has two eligible matches, Y has one. | Medium | 18–30 |
| GX08 | GY08 | 1 | Screen candidates against one marginal and one joint recessive probability. In both forms, one wrong candidate matches only the joint probability. | Hard | 25–45 |
| GX02 | GY02 | 2 | Translate two dominant parents and one recessive offspring into constraints on both parents. | Easy | 12–22 |
| GX04 | GY04 | 2 | Combine a dominant phenotype and a recessive phenotype by multiplying 3/4 by 1/2. | Medium | 18–30 |
| GX05 | GY05 | 2 | Add the probabilities of the two mutually exclusive ways exactly one recessive trait occurs. Marginals are 1/4 and 1/2 in either order. | Medium | 22–36 |
| GX07 | GY07 | 2 | Restrict to nine double-dominant outcomes, then count two-locus genotype matches. X has four matches, Y has two. | Hard | 25–45 |
| MX01 | MY01 | 1 | Apply one tooth ratio and one flip to a signed speed. X and Y use different ratios and input directions. | Easy | 12–20 |
| MX03 | MY03 | 1 | Apply two ratios to turns, carry motion across one shared shaft, and count two flips. | Medium | 20–32 |
| MX06 | MY06 | 1 | Work backward through a single mesh to a driven tooth count. The output is slower in X and faster in Y. | Medium | 17–28 |
| MX08 | MY08 | 1 | Screen four layouts for both speed and direction, using tooth ratios and flip parity. One distractor meets speed, another direction. | Hard | 25–45 |
| MX02 | MY02 | 2 | Cancel one intermediate gear, then check direction after two meshes. | Easy | 14–23 |
| MX04 | MY04 | 2 | Compare an idler path to a compound path. Their output speed ratio reduces to the ratio of the two shaft gear sizes, 2 in X and 1/2 in Y. | Medium | 22–38 |
| MX05 | MY05 | 2 | Cancel an intermediate gear, copy motion across a shaft, apply a second ratio and count three flips. | Medium | 22–36 |
| MX07 | MY07 | 2 | Find the shaft speed, then solve the final gear ratio for the driving tooth count. | Hard | 23–38 |

Stems plus options are 123/141 whitespace-separated tokens for genetics X pages 1/2 and 122/141 for genetics Y. Both transmissions forms have 184/193. This checks reading burden between forms within a domain. It also shows why the proposed two-minute cap needs testing, especially on transmissions page 2. The upper ends of the time ranges sum to 125–135 s for the four page types, before any navigation or reference lookup. Each form contains two correct A, B, C and D options, and each paired item changes correct position. The result uses one exact key per item and no fractional credit.

## Genetics answer and distractor checks

| Item | Key and calculation | Other options |
| --- | --- | --- |
| GX01 | **B** · Rr × rr gives Rr, Rr, rr, rr. Thus 2/4 = 1/2. | A uses the rr rate from two heterozygotes. C treats the cross as unable to pass on r twice. D uses the familiar 3/4 dominant-phenotype rate from another cross. |
| GY01 | **C** · Vv × VV gives VV, VV, Vv, Vv. Thus 2/4 = 1/2. | A counts 3/4 rather than two of four draws. B excludes VV even though both parents can pass V. D uses the VV rate from two heterozygotes. |
| GX02 | **D** · Each smooth parent must carry s. Ss × Ss can produce ss. | A and C contain an SS parent, which always passes S. B can produce ss but one parent is wrinkled. |
| GY02 | **A** · Both toothed parents must carry h. Hh × Hh can produce hh. | B and C contain an HH parent, which always passes H. D can produce hh but one parent has smooth edges. |
| GX03 | **A** · P(aa) = 1/2 and P(BB) = 1/4. Product = 1/8. | B is just P(BB). C is just P(aa). D assigns 1/4 to both loci. |
| GY03 | **D** · P(CC) = 1/4 and P(dd) = 1/2. Product = 1/8. | A assigns 1/4 to both loci. B is just P(dd). C is just P(CC). |
| GX04 | **C** · P(purple) = 3/4 and P(rr) = 1/2. Product = 3/8. | A counts only PP and rr. B uses the seed marginal only. D uses the flower marginal only. |
| GY04 | **B** · P(ff) = 1/2 and P(glossy) = 3/4. Product = 3/8. | A uses the leaf marginal only. C uses the petal marginal only. D counts only ff and GG. |
| GX05 | **B** · Yellow only is (1/4)(1/2) = 1/8. Pale only is (3/4)(1/2) = 3/8. Sum = 1/2. | A gives the overlap, also equal to yellow only in this cross. C is the inclusive union. D adds the two marginals and counts the overlap twice. |
| GY05 | **D** · White only is (1/2)(3/4) = 3/8. Round only is (1/2)(1/4) = 1/8. Sum = 1/2. | A is the inclusive union. B adds the two marginals and counts the overlap twice. C gives the overlap, also equal to round only. |
| GX06 | **A** · The tall draws are TT, Tt, Tt. Two of three match Tt. | B gives unconditional P(Tt). C counts TT among tall offspring. D gives P(tall), the denominator before conditioning. |
| GY06 | **C** · The dark draws are DD, Dd, Dd. One of three matches DD. | A counts Dd among dark offspring. B gives unconditional P(DD). D counts the two different eligible genotype labels as equally likely. |
| GX07 | **D** · Nine of 16 draws show both dominant traits. Four of those nine are LlMm. | A is unconditional P(LlMm). B conditions at one locus only. C counts LLMM among the nine. |
| GY07 | **B** · Nine of 16 draws show both dominant traits. Two of those nine are CCDd. | A is unconditional P(CCDd). C counts CCDD among the nine. D gives the heterozygote probability at one locus among dominant offspring at that locus. |
| GX08 | **C** · With aaBb, P(aa) = 1/2 and P(aabb) = (1/2)(1/4) = 1/8. | A gives (1/2, 0). B gives (1/4, 1/8). D gives (1/2, 1/4). |
| GY08 | **A** · With ccDd, P(dd) = 1/4 and P(ccdd) = (1/2)(1/4) = 1/8. | B gives (1/2, 1/8). C gives (1/4, 0). D gives (1/4, 1/16). |
| GT1-1 | **C** · Each required homozygous genotype occurs with probability 1/4. Product = 1/16. | A uses one marginal. B counts two of the sixteen cells. D counts a dominant phenotype at J rather than JJ. |
| GT1-2 | **A** · Three of four draws per locus are dominant. Product = 9/16. | B uses one marginal. C gives the probability of heterozygosity at one locus. D is the complement of both dominant. |
| GT2-1 | **B** · Neither recessive occurs in 9/16 draws, so at least one occurs in 7/16. | A counts only both recessives. C adds the marginals without accounting for the overlap. D counts neither. |
| GT2-2 | **D** · Among the seven recessive-phenotype draws from GT2-1, one has both recessive traits, giving 1/7. | A uses the full set of 16 draws. B uses the denominator for one recessive locus, giving 1/4. C treats the two labels “one recessive” and “two recessives” as equally likely. |

## Transmissions answer and distractor checks

Multiply speed or turns by the driver-to-driven tooth ratio at each external mesh, with a sign flip. Both gears on a shared shaft keep the same signed speed. For inverse layouts, one can also trace the output of each offered design and compare it with the target.

| Item | Key and calculation | Other options |
| --- | --- | --- |
| MX01 | **C** · 150 × 18/30 = 90 rpm. One mesh gives CCW. | A keeps the input direction. B keeps the input speed. D reverses the ratio. |
| MY01 | **B** · 120 × 16/24 = 80 rpm. One mesh gives CW. | A reverses the ratio. C keeps the input speed. D keeps the input direction. |
| MX02 | **B** · 120 × 12/36 × 36/24 = 60 rpm. Two meshes give CCW. | A flips direction once. C uses the magnitude at the idler. D reverses the overall ratio. |
| MY02 | **D** · 90 × 20/10 × 10/30 = 60 rpm. Two meshes give CW. | A reverses the overall ratio. B flips the direction once. C uses the magnitude at the idler. |
| MX03 | **D** · B and C make 10 × 16/40 = 4 turns CCW. D makes 4 × 30/20 = 6 turns CW. | A gives the first stage magnitude and final direction. B uses one flip. C replaces the compound path with the endpoint ratio 16/20. |
| MY03 | **A** · B and C make 20 × 18/24 = 15 turns CW. D makes 15 × 12/36 = 5 turns CCW. | B uses the endpoint ratio 18/36. C uses one flip. D gives the first stage magnitude and final direction. |
| MX04 | **D** · The idler output has 18/36 = 1/2 of input speed. The compound output has (18/24)(48/36) = 1 of input speed. The compound-to-idler ratio is 2. | A claims a ratio of 4. B claims 1/2. C treats the two shaft gears as an idler and claims 1. |
| MY04 | **A** · The idler output has 20/40 = 1/2 of input speed. The compound output has (20/30)(15/40) = 1/4 of input speed. The compound-to-idler ratio is 1/2. | B claims 1. C claims 2. D claims 1/4. |
| MX05 | **A** · C and D turn at 96 × 16/24 = 64 rpm CW. E turns at 64 × 18/36 = 32 rpm CCW. | B misses a flip. C stops the speed calculation at the shaft. D skips B → C when calculating speed. |
| MY05 | **C** · C and D turn at 90 × 15/25 = 54 rpm CCW. E turns at 54 × 14/21 = 36 rpm CW. | A stops the speed calculation at the shaft. B skips B → C when calculating speed. D misses a flip. |
| MX06 | **A** · Required teeth = 24 × 150/100 = 36. | B inverts the speed ratio and gives a 225 rpm output. C applies the scale factor twice and gives 200/3 rpm. D gives 150 rpm. |
| MY06 | **C** · Required teeth = 30 × 80/120 = 20. | A gives 80 rpm. B inverts the speed ratio and gives 160/3 rpm. D gives 48 rpm. |
| MX07 | **C** · The shaft speed is 120 × 18/36 = 60 rpm. Required C teeth = 30 × 48/60 = 24. | A uses input speed rather than shaft speed and would give 24 rpm. B copies the tooth count of B and gives 72 rpm. D copies the target rpm into the tooth count and gives 96 rpm. |
| MY07 | **B** · The shaft speed is 90 × 24/36 = 60 rpm. Required C teeth = 42 × 30/60 = 21. | A gives 40 rpm. C copies the driven tooth count and gives 60 rpm. D uses input speed rather than shaft speed and gives 20 rpm. |
| MX08 | **B** · Direct 20 → 40 gives 120 × 20/40 = 60 rpm CCW. | A gives 80 rpm CCW. C gives 60 rpm CW. D gives 36 rpm CW. |
| MY08 | **D** · Direct 18 → 27 gives 150 × 18/27 = 100 rpm CW. | A gives 100 rpm CCW. B gives 50 rpm CCW. C gives 90 rpm CW. |
| MT1-1 | **D** · 140 × 24/32 = 105 rpm CCW on B and C's shared shaft. | A keeps CW. B treats C as the gear meshed with A. C carries the input speed across the mesh. |
| MT1-2 | **B** · 105 × 28/20 = 147 rpm CW after the second flip. | A keeps the shaft direction. C uses B's teeth in the last mesh. D reverses the final ratio. |
| MT2-1 | **C** · Including A → B, the direct layout has two flips and ends CCW. The idler layout has three flips and ends CW. | A and B require the direct layout to end CW. D excludes the idler layout despite its three flips. |
| MT2-2 | **A** · The shaft speed is 72 rpm. The output speed is 72 × C/40, also with the idler. The required tooth count is 30. | B uses the input speed in place of shaft speed and gives 27 rpm. C gives 72 rpm. D copies the target rpm and gives 97.2 rpm. |

## Hint progression check

| Exercise | Orientation | Approach | Worked example | Complete solution |
| --- | --- | --- | --- | --- |
| GT1 | Identifies letter pairs and the genotype/trait distinction. | Gives a crossing-grid method and directs learners to multiply. | Uses a different cross with one homozygous parent at F. Computes the exact genotype (1/8) and both dominant traits (3/4). | Enumerates the J and K outcomes for the exercise and gives 1/16 and 9/16. |
| GT2 | Directs attention to no-recessive outcomes and the restricted sample. | Specifies complement, joint probability and the conditional denominator. | Uses a cross with recessive probabilities 1/2 and 1/4. Works the union (5/8), overlap (1/8) and conditional result (1/5). | Computes 7/16 and 1/7 for the study cross and explains both denominators. |
| MT1 | Identifies meshes and the shaft along the path. | Specifies ratio, flip, shaft carryover and final ratio. | Uses different tooth counts and input speed. Computes shaft motion at 56 rpm CCW and output at 42 rpm CW. | Computes 105 rpm CCW at C and 147 rpm CW at D. |
| MT2 | Separates target speed and direction. | Specifies flip counting and isolates the second-stage ratio. | Uses another train and target. Works through direction with an idler and finds 18 teeth. | Computes the shaft motion and finds the 30-tooth gear with one idler. |

Each orientation names what to inspect. Each approach adds an executable method. The examples demonstrate that method on another problem instance while leaving the exercise values unevaluated. Level 4 applies it to the actual exercise and answers both questions. Assessments reuse the reasoning through different crosses, trait conditions, shaft layouts or tooth counts. The verifier checks that the keyed practice option text does not recur as a keyed assessment option in the same domain.
