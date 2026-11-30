Here is a C program:

```c
$program
```

$judge_facts

Another analysis claims that this program has a data race:

$claim

Check this claim. For each racing pair it lists:
1. Do both lines access the same memory location, as claimed, and is at least one a write?
2. Which threads run each line, and can they run at the same time (thread creation, join)?
3. Does anything order the two accesses: the same lock held at both, a thread creation or join,
   a barrier, a condition variable or semaphore, or both being atomic? Cite the line.

Then judge the claim as a whole: "holds" if at least one listed pair can race, "refuted" if none
can, "unsure" if the program text does not let you decide.

End your reply with this JSON object:

{
  "reason": "what you checked and what decided it",
  "lines": [<line numbers your judgement rests on>],
  "judgement": "holds" | "refuted" | "unsure"
}
