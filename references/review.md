# Adversarial review (do it before coding)

Reread the spec as someone who wants to find the bug before it exists. For each domain, answer silently and **fix the spec** wherever there is a gap:

1. **Failure halfway:** if operation A succeeded and B failed, what is the final state? Is there a compensation rule or a transaction?
2. **Repetition:** the same request arrives twice (double click, retry, duplicate webhook). What happens?
3. **Concurrency:** two users edit the same record; which one wins?
4. **States:** is there a possible transition that is neither forbidden nor allowed? Is there a state with no way out?
5. **Permissions:** for each action, who can and who cannot? An actor tries to act on someone else's data.
6. **Empties and limits:** zero items, one item, many items, huge text, zero or negative value.
7. **Time:** deadlines, expiration, time zone, day/month rollover, dates in the past.
8. **Money and numbers:** rounding, currency, order of discounts/taxes.
9. **Deletion:** what happens to related data, history and uniqueness?
10. **Contradictions:** can two rules (or a rule and a non-functional requirement) not both be true at the same time?
11. **Invisible actor:** scheduled jobs, webhooks, admin/support and integrations are also actors with permissions.
12. **Stories:** is each P1 story testable on its own? Does every acceptance scenario have a rule behind it?
13. **Plan:** does any decision (`D..`) contradict a rule, NF or assumption? Does every contract cite the rules it enforces?
14. **Out of scope:** is something the user probably expects missing from both the scope and the out of scope?

Review output: new or adjusted rules, new assumptions (`A..`) and questions for the user. Do not write a separate report.
