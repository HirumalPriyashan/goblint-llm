Does this C program have a data race?

```c
$program
```

Facts about this program, extracted from its syntax by a tool (clang). Line numbers are those
of the program above. The facts cover only what can be read directly off the code: accesses to
variables by name (not accesses through pointers or to heap memory), direct calls (not calls
through function pointers), and calls to thread, lock and atomic functions. They say nothing
about whether two accesses are ordered. Use them as a starting point for steps 1 to 3 and check
them against the code: where they disagree, the code is right.

$facts

$grounded_steps

Then end your reply with the JSON object.

$answer_format
