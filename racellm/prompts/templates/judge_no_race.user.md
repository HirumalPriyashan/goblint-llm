Here is a C program:

```c
$program
```

$judge_facts

Another analysis claims that this program has no data race:

$claim

Look for a data race it missed:
1. Shared locations: each global, heap object or escaped local that more than one thread can
   reach.
2. For each, look for two accesses from different threads (or two instances of one thread
   function), at least one a write, with nothing that orders them.
3. Re-read every line you would cite and confirm it says what you claim.

Then judge the claim: "refuted" if you found such a pair (list it in "races"), "holds" if every
pair is ordered, "unsure" if the program text does not let you decide.

End your reply with this JSON object:

{
  "reason": "you checked and what decided it",
  "races": [
    {"variable": "<shared location, e.g. g or data[i] or *p>",
     "accesses": [
       {"line": <line number>, "function": "<function>", "kind": "read" | "write"},
       {"line": <line number>, "function": "<function>", "kind": "read" | "write"}
     ]}
  ],
  "judgement": "holds" | "refuted" | "unsure"
}

When the judgement is not "refuted", "races" is [].
