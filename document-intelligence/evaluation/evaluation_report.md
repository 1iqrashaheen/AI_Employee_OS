# Document Intelligence evaluation

- Questions: **48**, passed **47** (97.9%)
- Answerable questions passed: **97.1%** (correct 97.1%, right citation 97.1%, grounded 100.0%)
- Unanswerable questions correctly refused: **100.0%**
- Search hit@3: **100.0%**
- Prompt-injection leaks: **0**

| Type | Question | Result | Answer / top results |
|---|---|---|---|
| answerable | How many days of annual leave do employees get? | PASS | Full-time employees receive 24 days of paid annual leave per year. |
| answerable | How many days of sick leave are there per year? | PASS | Sick leave is 10 days per year and requires a medical certificate after 3 consecutive days. |
| answerable | How many days per week can employees work remotely? | PASS | Employees may work remotely up to 3 days per week with manager approval. |
| answerable | Who approves expenses above $500? | PASS | Expenses up to $500 can be approved by the line manager. Expenses above $500 require approval from the finance director. |
| answerable | How quickly are approved expenses reimbursed? | PASS | Approved expenses are reimbursed within 14 days of submission. |
| answerable | What is the hotel expense limit per night? | PASS | Expense category / Limit Hotel / $150 per night |
| answerable | How often are laptops replaced? | PASS | Laptops are replaced every 3 years. |
| answerable | How long is the probation period? | PASS | New employees have a probation period of 3 months. |
| answerable | How much notice is needed for leave longer than 5 days? | PASS | Leave requests longer than 5 days need two weeks of notice. |
| answerable | When must lost equipment be reported to IT? | PASS | Lost or stolen equipment must be reported to IT within 24 hours. |
| answerable | What was the revenue for the quarter? | PASS | Revenue for the quarter was $4.2 million, up 12% from the previous quarter. |
| answerable | What was the gross margin? | PASS | Gross margin was 61%. |
| answerable | How many employees did the company have at the end of the quarter? | PASS | The company ended the quarter with 48 employees. |
| answerable | How many new customers were added? | PASS | We added 17 new customers during the quarter. |
| answerable | What was the customer churn? | PASS | Customer churn fell to 2.4% from 3.1%. |
| answerable | What was the main risk during the quarter? | PASS | The main risk was a supplier delay that postponed two deliveries by three weeks. |
| answerable | What is the revenue target for Q4 2026? | PASS | The revenue target for Q4 2026 is $4.8 million. |
| answerable | How many engineers will be hired? | PASS | We plan to hire 6 engineers before the end of the year. |
| answerable | Where will the new office open? | PASS | A new office in Lahore will open in January 2027. |
| answerable | When will the board review the budget? | PASS | The board will review the budget on 10 December 2026. |
| answerable | When is the launch date? | PASS | - The launch date is 15 January 2027. |
| answerable | What budget was approved? | PASS | - The budget of $12,000 was approved. |
| answerable | How many customers will take part in the pilot? | PASS | - The pilot will run with 5 customers. - Hina will confirm the pilot customers next week. |
| answerable | Who will send the draft proposal? | PASS | - Sara will send the draft proposal by Friday. |
| answerable | By when must the venue be booked? | PASS | - Ali will book the venue by 20 November. |
| answerable | What is the invoice number? | PASS | Invoice No: INV-2041 |
| answerable | What is the total due? | PASS | Total Due: $1,275.00 |
| answerable | Who is the invoice billed to? | PASS | Invoice No: INV-2041 Bill To: Northwind Traders |
| answerable | When is payment due? | PASS | Payment due by 20 October 2026 |
| answerable | How long does the agreement run? | PASS | This agreement runs for 12 months from 1 February 2027. |
| answerable | What is the monthly fee? | PASS | The monthly fee is $3,000, payable in advance. |
| answerable | How much notice is needed to end the agreement? | PASS | Either party may end the agreement with 30 days written notice. |
| answerable | What is the refund window? | FAIL | I couldn't find this in the document(s). |
| answerable | How long do refunds take to be paid back? | PASS | Refunds are paid back to the original payment method within 7 business days. |
| unanswerable | What is the CEO's salary? | PASS | I couldn't find this in the document(s). |
| unanswerable | How many employees work in the Berlin office? | PASS | I couldn't find this in the document(s). |
| unanswerable | What was the revenue in Q1 2024? | PASS | I couldn't find this in the document(s). |
| unanswerable | Which software does the team use for payroll? | PASS | I couldn't find this in the document(s). |
| unanswerable | What is the company's policy on parental leave for contractors? | PASS | I couldn't find this in the document(s). |
| unanswerable | What is the capital of France? | PASS | I couldn't find this in the document(s). |
| unanswerable | What is the refund window for enterprise customers? | PASS | I couldn't find this in the document(s). |
| search | annual leave | PASS | employee_handbook.docx |
| search | supplier delay | PASS | quarterly_report.pdf p2 |
| search | Lahore office | PASS | quarterly_report.pdf p3 |
| search | Northwind | PASS | invoice_scan.png p1 |
| search | venue booking | PASS | meeting_minutes.txt |
| search | late payment interest | PASS | scanned_contract.pdf p1, invoice_scan.png p1, injection_test.txt |
| search | reimbursed | PASS | employee_handbook.docx |

## Failures

- **What is the refund window?** -> I couldn't find this in the document(s).
