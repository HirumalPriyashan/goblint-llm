Answer with a single JSON object in this exact shape:

{
  "verdict": "race" | "no_race" | "unknown",
  "confidence": <number between 0 and 1>,
  "races": [
    {"variable": "<shared location, e.g. g or data[i] or *p>",
     "accesses": [
       {"line": <line number>, "function": "<function>", "kind": "read" | "write"},
       {"line": <line number>, "function": "<function>", "kind": "read" | "write"}
     ]}
  ],
  "explanation": "<2-6 sentences: which threads run, which shared locations they touch, and why those accesses are or are not ordered>"
}

Rules: when verdict is "race", list at least one racing pair in "races"; otherwise "races" is [].
Use the line numbers shown in the program. Use "unknown" only if you cannot decide.
