"""evalforge: a live LLM evaluation and red teaming platform.

Core ideas, kept small and honest:
* tasks are versioned data, not code
* every model answer is scored twice: once by a deterministic rubric
  (key point coverage) and once by an LLM judge
* every run is stored in SQLite with a full audit log
* release gates turn the numbers into a pass or fail verdict
"""

__version__ = "0.1.0"
