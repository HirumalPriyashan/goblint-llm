Answer with a single JSON object in this exact shape:

{
  "explanation": "which threads run, which shared locations they touch, and why those accesses are or are not ordered",
  "races": [
    {"variable": "<shared location, e.g. g or data[i] or *p>",
     "accesses": [
       {"line": <line number>, "function": "<function>", "kind": "read" | "write"},
       {"line": <line number>, "function": "<function>", "kind": "read" | "write"}
     ]}
  ],
  "verdict": "race" | "no_race" | "unknown",
  "confidence": <number between 0 and 1>
}
