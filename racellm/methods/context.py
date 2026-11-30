"""What a method gets for one task. Every LLM call goes through chat(), so the harness can log
it and add up tokens no matter how many calls a method makes."""

from __future__ import annotations

import threading
from dataclasses import dataclass, field

from racellm.llm.client import ChatClient, Completion, Usage
from racellm.llm.settings import Sampling
from racellm.prompts import Prompt
from racellm.tasks import Task


@dataclass
class Context:
    task: Task
    program: str            # cleaned, line-numbered source: what the model sees
    prompt: Prompt
    client: ChatClient
    sampling: Sampling
    variables: dict = field(default_factory=dict)    # more per-task template variables, e.g. facts
    facts_error: str = ""                            # why the facts could not be extracted, if they could not
    shown: str = ""                                  # the program as shown, without line numbers
    view: object = None                              # racellm.facts.ShownFacts, when facts were extracted
    calls: list = field(default_factory=list)        # one log entry per chat() call
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def messages(self, **variables) -> list:
        return self.prompt.messages(self.program, **{**self.variables, **variables})

    def chat(self, messages: list, **overrides) -> Completion:
        sampling = self.sampling.with_(**overrides) if overrides else self.sampling
        completion = self.client.chat(messages, sampling)
        with self._lock:
            self.calls.append({"params": sampling.payload(), "messages": messages,
                               "completion": completion.to_log()})
        return completion

    @property
    def usage(self) -> Usage:
        total = Usage()
        for call in self.calls:
            total = total + Usage(**call["completion"]["usage"])
        return total
