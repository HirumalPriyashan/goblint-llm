"""racellm: ask an LLM whether a C program has a data race, the job Goblint does.

Layers, each a subpackage or module with one job:

    config       paths and .env settings
    tasks        the benchmark manifest (tasks_*.tsv) and reading task sources
    llm/         the OpenAI-compatible API: transport, chat client, model catalogue
    source/      turning a C file into the program text the model sees (cleaners, line numbers)
    prompts/     prompt templates and how they become chat messages
    answer/      the answer schema, verdict vocabulary, and parsing model replies
    methods/     analysis strategies (one call, majority vote, ...): plug-ins in a registry
    experiment   one run's configuration and its output names
    pipeline     analysing one task end to end
    record       the JSONL record and per-task log (score.py-compatible)
    runner       running many tasks in parallel, resumable
    sweep        running the same experiment for many models
    report       comparing result files
    cli          the command line
"""
