# Tuning log

Development claims only: 14 with an agent-found problem, 10 clean, 6 with a code-found problem.
Each version gets at most three prompt revisions. A change to shared wording counts as one for every version.
The version kept is the one with the most agent-found claims right, then the fewest clean claims wrongly queried.

Decided before revision 1 was written: the "too easy" rule in the design (13 of 14 right and at most 1 clean claim wrongly queried) applies to the single agent's score after any revision, not only the first run. The claims can be rebuilt in the harder form once.

| Revision | Version | Agent-found right | Clean wrongly queried | Notes |
|---|---|---|---|---|
| 0 | single | 6/14 | 0/10 | Finds the planted problem but often reports the other type too. In 12 of 30 claims it misread a field, nearly always by copying prices into the part names. |
