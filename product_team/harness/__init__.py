"""One call to a model through a harness.

A harness is the program that runs an agent: it gives the model its tools and its sandbox.
The rest of the program describes a call in neutral words (`Call`) and reads back what
happened (`Outcome`). Everything that is specific to one harness lives in its own file here.
"""
from dataclasses import dataclass, field


@dataclass
class Call:
    role: str                      # who is called, for the record
    instructions: str              # the role's full instructions
    message: str                   # what it is asked now
    workdir: str                   # the project folder
    schema: dict = None            # the structure of the result; None for a plain text answer
    tools: list = field(default_factory=list)   # neutral names: read, search, write, edit, shell, web, browser, device
    model: str = ""
    effort: str = ""
    sandbox: bool = True
    network_hosts: list = field(default_factory=list)
    can_ask: dict = field(default_factory=dict)  # role -> {"summary", "instructions", "model", "effort"}
    browser: bool = False          # give the role the browser tool
    sources: bool = False          # give the role the tool that saves a copy of a web page
    record: str = ""               # folder where the prompt and the result are kept
    limits: dict = None            # what the role may read, write and reach, from the guard; None for a call with no tools
    timeout: int = 7200


@dataclass
class Outcome:
    ok: bool
    result: dict = None            # the structured result
    text: str = ""                 # the plain answer
    error: str = ""
    error_kind: str = ""           # "", "limit" (a usage limit), "harness" (the call failed), "no_result"
    retry_at: float = 0            # for a limit: when it resets, if the harness said so
    tokens_in: int = 0             # fresh input tokens
    tokens_out: int = 0
    cache_read: int = 0
    cache_write: int = 0
    cost: float = 0.0              # as the harness reports it
    seconds: float = 0.0
    turns: int = 0
    model: str = ""
    side_calls: list = field(default_factory=list)  # questions to other roles, browser walks and saved pages during the call
    actions: list = field(default_factory=list)     # every tool call of the role: {"tool", "target", "ok", "why", "chars", "ms"}

    @property
    def tokens_total_in(self):
        return self.tokens_in + self.cache_read + self.cache_write


DEFAULT = "claude-code"
# Set in the environment of every call an adapter makes. The team's own commands refuse to run where it is set:
# a role does not start, approve or change a run.
INSIDE_A_CALL = "PRODUCT_TEAM_INSIDE_A_CALL"


def load(name="", **options):
    """The harness adapter with this name. An empty name means the default one."""
    name = name or DEFAULT
    if name == "claude-code":
        from . import claude_code
        return claude_code.Harness(**options)
    if name == "standin":
        from . import standin
        return standin.Harness(**options)
    raise ValueError(f"There is no harness adapter named {name}. Available: claude-code, standin.")
