
The pdf has all the details follow that and perform the task accordingly

I'll start by reading the assignment PDF and unpacking the data pack.


Read 8 files, ran 6 commands, updated tasks
Read 8 files, ran 6 commands, updated tasks
Writing the checker now. I've found solid faults so far, including a clock shifted 6 h, a wind sensor reading about 3.6× low after replacement, and a blocked rain gauge.


Ran 5 commands, read a file
Ran 5 commands, read a file
The checker is done and the report is drafted. I'm now rendering it to check that it fits two A4 pages, then I'll test the checker on altered data.


Ran 4 commands, updated tasks, read 2 files
Ran 4 commands, updated tasks, read 2 files
I've built the checker, flags.csv (28 rows), a two-page report and the README. A fresh clone reproduces the same flags.csv.

Station	Main finding
S02	Pressure steps +6.7 hPa after the board swap
S03	Temperature stuck for 80 h, plus 4 spikes
S04	Rain gauge blocked; temperature reads hot in sun
S05	Map position 20 km off; humidity above 100%
S06	Clock 6 h behind
S07	Wind reads about 3.6× low
S08	Data gap and a duplicated day
The report sends the technician to S04, because its heat error is ongoing and can't be corrected later. Check that you agree, since you'll have to defend it.

Left for you

DECISIONS.md: the brief asks for your own words, and Q5 without AI, so I haven't written it.
README: add your surname, email and video link.
AI logs: export this whole chat into ai_logs/.
GitHub: unzip and push to a public firstname-lastname repo. Keep the git history; its commits credit Claude as co-author.
Video and form: record 3 minutes, then submit within 48 hours of receiving the assignment.
Evidence to check for DECISIONS.md

Least certain (Q2): S04 heat. It worsens from about 7 April and nights aren't warmer. The post was painted on 15 March, which doesn't explain the timing. A side-by-side thermometer reading would help settle it.
AI mistakes (Q3), from this session:
From a chart, I first read the S02 step as about 3.5 hPa. It's 6.7, because the network median I compared against had moved too.
My smoothing put the S07 onset at 17:30; the raw data shows 15:40.
500 stations (Q4): a simulated km/h-to-mph wind change went undetected. The thresholds were also tuned on this one pack.
For the video: S07 is a strong "proudest" flag (sharp drop, matching unit factor, matching log note), and S04 temperature is the "least sure" one.

Before submitting, read check.py and ask me about any rule you couldn't explain aloud.

