"""A ChatClient stand-in that replays canned replies, so tests run offline."""

from racellm.llm.client import Completion, Usage


class FakeClient:
    def __init__(self, replies):
        self.replies = list(replies)
        self.requests = []

    def chat(self, messages, sampling):
        self.requests.append((messages, sampling))
        text = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        return Completion(text=text, finish_reason="stop", model=sampling.model,
                          usage=Usage(100, 20, 1), latency_s=0.01)
