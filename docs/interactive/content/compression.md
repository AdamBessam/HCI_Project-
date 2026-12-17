# Sending a pixel picture

■ black, □ white. Number squares from 1 at the left.

## Lesson

### Send a badge

■■■□□■

Imagine texting a tiny badge to a friend who can only read words. Instead of naming every square, say how long each colour lasts. This is run-length encoding.

*Demo.* Step across the row. Grow a bracket under matching squares. Close it before each colour change. Leave “3 black · 2 white · 1 black” below the row.

### Draw it back

■■■□□■

Your friend draws three black squares, then two white ones, then one black. All six squares are back in place.

*Demo.* Keep the message. Clear the row, then fill one group per tap on Draw. Label positions 1 to 6.

### Move a boundary

■■■□□■

Turn square 3 white. The first stretch shrinks and the next grows. We still need three entries.

*Demo.* On tap flip square 3. Slide the boundary left one place. Show “2 black · 3 white · 1 black”. Undo restores the original.

### Try another path

■□■<br>■□■

The stripes take six entries across but only three down. Each new line starts fresh, even if the last colour matches.

*Demo.* Toggle Rows and Columns. Trace one line per tap, lift the pointer at every reset. Label each line with its entry count. Show 3 + 3 across and 1 + 1 + 1 down.

## Quick reference

**Read** Each square is a pixel. Count from 1. Read rows from left to right, starting at the top. For columns, read down each one, starting on the left.

**Write** A run is an unbroken stretch of one colour. Write its length and colour. Start a new run at a colour change and always at a new line. One pixel counts too.

**Rebuild** Draw as many squares as each number says, in order. Each run costs one entry here. Fewer entries means a shorter message.

## Sample pre-test (X)

**PX01** Which message describes this row?

■■□■■■□

A. 2 black · 2 white · 2 black · 1 white<br>
B. 2 black · 1 white · 3 black · 1 white<br>
C. 3 black · 1 white · 2 black · 1 white<br>
D. 2 black · 1 white · 2 black · 2 white

**PX02** Read each message from the left. Which column is black in both?

1 white · 2 black · 4 white<br>2 white · 2 black · 3 white

A. 2<br>
B. 4<br>
C. 5<br>
D. 3

**PX03** Flip square 4 to the other colour. How many entries will this row need?

□■■□■■□□

A. 4<br>
B. 5<br>
C. 3<br>
D. 7

**PX04** How many entries do you need across the rows and down the columns?

■■□□<br>□■■□<br>□□■■

A. 7 across, 8 down<br>
B. 7 across, 7 down<br>
C. 8 across, 7 down<br>
D. 8 across, 8 down

## Practice • Repair a broken stripe

A badge has two rows. Square 3 in the top row should be white. Read each row from the left.

□□■□□■<br>■■□□□■

**PT1** Which message gives the repaired top row?

A. 4 white · 2 black<br>
B. 5 white · 1 black<br>
C. 6 white<br>
D. 2 white · 1 black · 2 white · 1 black

**PT2** How many entries does the whole repaired badge need?

A. 4<br>
B. 6<br>
C. 7<br>
D. 5

### 1. Find the smudge

Look just left and right of the smudge. What colour would all three squares be after the repair?

### 2. Make two lists

Write the repaired top row in groups. Start a fresh list for the bottom row. Check that the lengths in each list add up to six.

### 3. Try a smaller badge

■□■■<br>■□□□

Take ■□■■ above ■□□□. Paint the gap in the top row black. The top now needs one entry, 4 black. The bottom still needs two, 1 black and 3 white. Count the rows separately even where black meets black.

### 4. See the repair

The two white pairs join the repaired square to make 5 white. One black follows. The bottom row is 2 black, 3 white, 1 black. That makes 2 + 3 = 5 entries. The black squares on different rows stay separate.

## Sample post-test (Y)

**PY01** Which message describes this row?

□■■□□□■

A. 2 white · 1 black · 3 white · 1 black<br>
B. 1 white · 2 black · 2 white · 2 black<br>
C. 1 white · 3 black · 2 white · 1 black<br>
D. 1 white · 2 black · 3 white · 1 black

**PY02** Read each message from the left. Which column is black in both?

3 white · 2 black · 2 white<br>2 white · 2 black · 3 white

A. 4<br>
B. 3<br>
C. 2<br>
D. 5

**PY03** Flip square 4 to the other colour. How many entries will this row need?

□■□□□■■□

A. 5<br>
B. 7<br>
C. 3<br>
D. 6

**PY04** How many entries do you need across the rows and down the columns?

■■□□<br>■□■□<br>■□□□

A. 7 across, 8 down<br>
B. 7 across, 7 down<br>
C. 8 across, 7 down<br>
D. 8 across, 8 down

## Review key

Each row explains the choices in display order. See [the matching matrix](README.md) for the reasoning and visual checks.

|Item|Key|A|B|C|D|
|---|---|---|---|---|---|
|PX01|B|Extends first gap|Breaks after cells 2, 3 and 6|Swaps black lengths|Ends second black stretch early|
|PX02|D|Top only|Bottom only|One past bottom stretch|Top covers 2–3 and bottom 3–4|
|PX03|C|Removes only one boundary|Keeps both boundaries|The black stretches join, leaving white, black, white|Adds two boundaries|
|PX04|A|Rows 2+3+2, columns 2+2+2+2|Misses one vertical change|Swaps paths|Adds a row split|
|PY01|D|Extends first gap|Starts final black stretch early|Extends first black stretch|Breaks after cells 1, 3 and 6|
|PY02|A|Top covers 4–5 and bottom 3–4|Bottom only|Counts the initial gap|Top only|
|PY03|B|Keeps the old count|White splits into white, black, white, adding two|Removes two boundaries|Adds only one boundary|
|PY04|C|Swaps paths|Misses a change across|Rows 2+4+2, columns 1+2+3+1|Splits a solid column|
|PT1|B|Drops the repainted cell from white|First five now white|Erases last pixel too|Keeps the smudge|
|PT2|D|Joins across rows|Keeps one extra boundary|Uses original picture|Two on top plus three below|
