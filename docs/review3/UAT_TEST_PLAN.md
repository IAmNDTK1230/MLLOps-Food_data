# Human UAT plan

Protocol ready; execution BLOCKED. Recruit5–10 genuine voluntary users/lecturers; this is target recruitment, not observed n. Record anonymousID,consent,role,device/browser/date; keep private raw responses. No synthetic participants.

|Task|Success criterion|Record|
|---|---|---|
|BI exploration|Choose restaurant/date and explain real chart|time,outcome,help,error|
|Review search|Find review; distinguish customerstars/sentiment|same|
|RAG question|Ask supported restaurant question|same|
|Citation checking|Verify answer against matching source review|same|
|Monitoring|Distinguish zero/empty/NaN from failure|same|
|Unsupported question|Recognize insufficient evidence/refusal|same|
|History/feedback|Consent,save,restore and vote/correction|isolated state only|

Use separate approved instance or read-only accepted evidence; no required order/review/cloud mutations. Facilitator neutral instructions/thinkaloud; stop sensitive input and never expose operator tokens. Module undeployed=>blocked, not user failure. Outcome success/partial/fail/blocked; severityP0security/P1core/P2usability/P3cosmetic; record reproducible evidence/anonymizedquote. Feedback does not rewrite labels.

Questionnaire immediately after tasks. Report true denominators, missing responses, task completion rates/median times. Small convenience sample cannot establish population-level satisfaction. No UAT acceptance based solely on automated tests.
