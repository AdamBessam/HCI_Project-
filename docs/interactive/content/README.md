# Visual learning checkpoint

Start with [Sending a pixel picture](compression.md) and [Turning a toy windmill](transmissions.md). Each has the lesson storyboard, reference, four sample pre-test questions, one practice exercise with four hints, four post-test questions and the answer review. X first is just one possible order. Each sample represents one page, with the same slots in either direction.

We propose keeping compression. Recognising a run should be easy for someone who has seen it. Finding where two rows overlap and deciding which boundaries disappear require reading the actual picture. Changing the path adds a decision about where counting starts again. We compare the number of entries under a fixed cost per entry. Real file sizes depend on the format. The gear tasks use motion and relative size, so learning how to group pixels gives no direct solution. Both tasks still involve following a sequence.

## Matching matrix

Read the two IDs in each row as a pair on page 1. Times are design estimates including reading. The keys and the reasons for all four choices are below each topic's questions. Practice has no alternative form. Both conditions use exactly the same exercise and hints.

| Items | Goal and prerequisite | What to do | Estimated load | Shortcut or ambiguity and diagram check |
|---|---|---|---|---|
| PX01 / PY01 | Encode after learning what ends a run | Track four stretches in order | Low, 20 s | All options span seven cells. Keep equal cell spacing and omit dividers between runs. |
| PX02 / PY02 | Reconstruct using lengths | Place each black pair and find their shared column | Medium, 25 s | Count from 1. Showing filled cells or aligning labels to their true widths gives away the overlap. |
| PX03 / PY03 | Predict an edit after learning about boundaries | Inspect both neighbours. X removes two changes, Y adds two. | Medium, 25 s | The lesson moves one boundary. Here the number changes. Label every position uniformly and never animate the flip. |
| PX04 / PY04 | Compare paths using line resets | Count a first entry for each line, then add changes in each direction | Higher, 35 s | Each subtotal occurs twice in the choices. No path traces, totals or coloured line breaks. Watch for counting fatigue. |
| MX01 / MY01 | Follow touching teeth after learning reversal | Reverse twice and report both directions | Low, 15 s | The end alone rules out just two choices. Keep the same front view. Only the handle gets an arrow. |
| MX02 / MY02 | Predict turns from relative sizes | Half as many turns in X, twice as many in Y | Low to medium, 20 s | Size suggests faster or slower. Require a count. No moving dots or partial turn markers. |
| MX03 / MY03 | Check a label using both connection rules | Trace speed and direction separately, then identify the false part | Medium, 30 s | Equal ends in X can mislead. Y starts on a rod. Label the rod explicitly and omit motion cues on both followers. |
| MX04 / MY04 | Choose a replacement after learning about a middle gear | Work backwards from two turns. Divide the number of passing teeth by two. | Higher, 35 s | The existing wheel is replaceable. Show no target outline, fixed gap or scaled options. |
| PT1 | Repair a row using local neighbours | Merge the two white pairs with the edited square | Medium, 30 s | Label positions, keep the original visible. Never preview the repair on hover. |
| PT2 | Apply the line reset after editing | Add the two row totals independently | Higher, 45 s | The matching colours meet across a line break. A continuous trace would imply a false join. |
| MT1 | Combine a contact and a fixed rod | Halve, reverse, then carry both results along the rod | Medium, 35 s | Different sizes on the rod make a second ratio tempting. Show the rod, hide the resulting motion. |
| MT2 | Transfer through the final contact | Halve again and reverse again | Higher, 40 s | Simply copying the input gives eight turns. No live output or turning bucket. |

The practice estimates leave time for reading the setup, opening hints and revisiting choices within 180 seconds. PT2 and MT2 depend on earlier reasoning. Inspect paired errors within each exercise. Do not treat them as independent measurements.

## Review before expanding

Keep the 120 second page cap for the pilot. The budgets above leave 15 seconds for pixels and 20 for gears. The first pixel item has 49 space-separated tokens including numbers and separators. Check whether participants can scan the four messages easily. Only expand after review. For page 2 we would mix an easier error diagnosis with a new constraint on an edit or a mechanism. A second practice exercise should focus on a different operation, such as choosing a path or repairing a mechanism.

Recruit novices and students who have practised compression. Try both form orders and topic orders. Ask a few participants to explain their choices untimed before testing the timers with fresh participants. Check where they start counting, whether they can identify a rod, and what they would do immediately after each hint. Test direct access to levels 2 and 3 without reading earlier hints.

Look at pre-test scores by familiarity, blanks by position, timeouts, hint use and the error choices in both directions. If familiar students already solve the boundary and path questions without hesitation, try a constrained repair before adding larger grids. If novices mostly run out of time on the last item, check reading and layout before changing timers. Compare X and Y in the same test position. In particular, splitting and joining runs or doubling and halving may differ in difficulty. No human equivalence or timing results yet.

## Desk checks

Run `python3 docs/interactive/content/verify.py` from the repository root with Python 3.10 or later. It reconstructs answers from scenes, compares paired prompt and option lengths and checks the static gear sketches. It screens pixel scenes for rotations, reflections and colour swaps and gear scenes for reversed layouts, including worked examples. It does not interpret arbitrary prompt edits or inspect a live renderer. Recheck the text against the assumptions in the solver after any change.

See [the scene proposal](contract.md). These JSON samples contain keys and review instructions. Keep them out of the participant bundle. No change to the running study.
