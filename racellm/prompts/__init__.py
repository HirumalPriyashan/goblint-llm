"""Prompt templates (templates/*.md) and how they become chat messages.

A prompt named X is templates/X.system.md + templates/X.user.md. Files starting with "_" are
shared fragments, available inside any template as $fragment_name (e.g. $race_definition).
The user template receives $program. Add a prompt by adding two files: no code change.
"""

from racellm.prompts.library import Prompt, available, load  # noqa: F401
