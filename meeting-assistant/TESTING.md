Testing summary: AI Meeting Assistant

Tester: Fatima Tariq. Meeting date used for the text tests: 2026-11-18 (Wednesday).

Text transcript tests
Test	Input	Expected	Result
Project meeting with relative deadlines	samples/sample1_project_meeting.txt	4 action items, dates 11-19, 11-24, 11-20, 11-20	Pass
No owners or deadlines	samples/sample2_no_owners_deadlines.txt	Owner and deadline empty, nothing invented	Pass. Early run also listed two tasks under key decisions; the prompt was tightened afterwards
No action items	samples/sample3_no_action_items.txt	"No action items found."	Pass (also no key decisions)
Sales meeting	samples/sample4_sales_meeting_upload_test.txt	3 action items with correct owners and dates; next meeting date not turned into a task	Pass
Full launch meeting (participants entered, meeting date 2026-12-02)	Pasted transcript with 4 tasks, 3 decisions and a next-meeting date	4 tasks with correct owners and dates, 3 decisions, next meeting not turned into a task	Pass
Audio test
Test	Expected	Result
Short recorded meeting (about 1 minute, participant names entered)	Correct transcript, decisions, owners, dates	Partial. Transcript, decisions and dates were correct. One owner appeared as "Speaker 2" and one name was misheard ("Osman" instead of "Usman"), because the recording has no reliable speaker identification
Backend save test (shared team backend)
Test	Expected	Result
Save summary as a meeting_summary record	Record created	Pass (confirmed on the live backend)
Create a task without a deadline	Task created	Pass (confirmed on the live backend)
Create a task with a deadline	Task created	Failed at first with HTTP 422: due_date had no timezone. Fixed: the due date is now sent with a timezone (for example 2026-12-04T17:00:00+05:00). After the fix, a summary and 4 tasks with deadlines were saved on the live backend: Pass
Screenshots

Screenshots of the tests above are in the screenshots/ folder.

Example outputs

Real outputs are in samples/example_output.json.