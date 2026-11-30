"""Analysis methods: how the harness turns a program into an Answer using the LLM.

    base      Method (the interface), MethodResult
    context   Context: everything a method may use for one task (program, prompt, chat())
    registry  @register / get / available
    direct    one call with the chosen prompt (with a JSON-repair retry)
    vote      self-consistency: N samples, majority verdict
    verified  direct, then code checks and an LLM judge on the answer (racellm.verify), then a policy

To add a method, write a module here with a @register'ed Method subclass and import it below.
"""

from racellm.methods import direct, verified, vote  # noqa: F401  (registers the built-in methods)
from racellm.methods.registry import available, create, get  # noqa: F401
