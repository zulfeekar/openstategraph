"""What `create_deep_agent` actually assembles **in this installation** —
organisms-first-class/81.

`docs/decisions/deep-agent-slots.md` is the record a configuration surface will
be built from, and its whole value is that it does not promise what the library
cannot do. So the sentences of that document that can be executed are executed
here rather than asserted there — the version, the bare stack, the full stack,
the two conditional slots, and above all the **two silent gaps**, which are the
findings the surface must respect:

- `skills=` against the default `StateBackend` loads nothing and says nothing;
- `memory=` against a backend that cannot see the source is skipped with no
  error.

Both are the reason `organisms-first-class/32` gates those slots. The day the
library starts reading the host disk, or starts complaining, these go red and
the document gets corrected instead of quietly becoming a lie.

No provider credential exists here, so every run below uses a fake chat model.
That proves what is assembled and what the tools return; it proves nothing
about how a real model behaves with a slot, and the document says so.
"""

from __future__ import annotations

import os
import tomllib
from importlib import metadata
from importlib import util as import_util
from pathlib import Path
from typing import Any

import pytest
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage
from packaging.version import Version

deepagents_graph = pytest.importorskip("deepagents.graph")

MEASURED_FROM = "0.7.5"
"""The oldest release every executed claim here has been run against."""

MEASURED_BELOW = "0.7.55"
"""The first release nobody here has run. `[deep]` in `pyproject.toml` stops at
the same number, and `test_the_extra_admits_exactly_what_was_measured` holds
the two together."""


def inventory_covers(version: str) -> bool:
    """Whether the facts in this file were measured on `version`.

    This used to run to `0.8`, on the argument that a patch line does not
    redesign a harness. It did: between 0.7.13 and 0.7.54 the assembled stack
    changed five times and `read_file` changed shape once. So the bound is the
    measured one, and moving it means running this file, not reading a diff.
    """
    return Version(MEASURED_FROM) <= Version(version) < Version(MEASURED_BELOW)


#: What `create_deep_agent` assembles, each keyed by the release it holds
#: *from*. Every 0.7.5-0.7.54 release was run on 2026-12-21; these are the ones
#: where the stack moved.
BARE_STACKS: tuple[tuple[str, tuple[str, ...]], ...] = (
    (
        "0.7.5",
        (
            "FilesystemMiddleware",
            "SubAgentMiddleware",
            "SummarizationMiddleware",
            "PatchToolCallsMiddleware",
            "AnthropicPromptCachingMiddleware",
        ),
    ),
    (
        "0.7.19",
        (
            "FilesystemMiddleware",
            "SubAgentMiddleware",
            "SummarizationMiddleware",
            "PatchToolCallsMiddleware",
            "AnthropicPromptCachingMiddleware",
            "UnsupportedContentMiddleware",
        ),
    ),
    (
        "0.7.27",
        (
            "FilesystemMiddleware",
            "SubAgentMiddleware",
            "_ParentNotifierMiddleware",
            "SummarizationMiddleware",
            "PatchToolCallsMiddleware",
            "AnthropicPromptCachingMiddleware",
            "UnsupportedContentMiddleware",
        ),
    ),
    (
        "0.7.33",
        (
            "FilesystemMiddleware",
            "SubAgentMiddleware",
            "_ParentNotifierMiddleware",
            "SummarizationMiddleware",
            "PatchToolCallsMiddleware",
            "AnthropicPromptCachingMiddleware",
            "UnsupportedContentMiddleware",
            "ModelRefusalMiddleware",
        ),
    ),
    (
        "0.7.50",
        (
            "FilesystemMiddleware",
            "SubAgentMiddleware",
            "_ParentNotifierMiddleware",
            "SummarizationMiddleware",
            "PatchToolCallsMiddleware",
            "AnthropicPromptCachingMiddleware",
            "OpenAIPromptCachingMiddleware",
            "UnsupportedContentMiddleware",
            "ModelRefusalMiddleware",
        ),
    ),
)

SKILLS_MOVED_IN = "0.7.22"
"""Skills went from the first slot to just before prompt caching here, so that
skill tool disclosure sees the summarized conversation. The documented order
says the same: /oss/python/deepagents/customization, "Full stack", item 8."""


def _installed() -> Version:
    return Version(metadata.version("deepagents"))


def _installed_bare_stack() -> list[str]:
    """The newest measured stack this installation is at or past."""
    stack = [names for since, names in BARE_STACKS if Version(since) <= _installed()][-1]
    # Appended only when `langchain-openai` ships the class (read in
    # `middleware/_prompt_caching.py`), so an older or absent one drops it.
    if import_util.find_spec("langchain_openai.middleware.prompt_caching") is None:
        stack = tuple(n for n in stack if n != "OpenAIPromptCachingMiddleware")
    return list(stack)


def _installed_full_stack() -> list[str]:
    """The bare stack with the slots `skills=`, `memory=`, `interrupt_on=` add."""
    stack = _installed_bare_stack()
    caching = stack.index("AnthropicPromptCachingMiddleware")
    after_caching = max(i for i, n in enumerate(stack) if "PromptCaching" in n) + 1
    stack[after_caching:after_caching] = ["MemoryMiddleware", "HumanInTheLoopMiddleware"]
    stack.insert(caching if _installed() >= Version(SKILLS_MOVED_IN) else 0, "SkillsMiddleware")
    return stack


class _Fake(GenericFakeChatModel):
    """A chat model that accepts tool binding and records what it was sent.

    `GenericFakeChatModel.bind_tools` raises `NotImplementedError`, which the
    agent factory hits before any middleware runs — so without this the stack
    cannot be exercised at all.
    """

    def bind_tools(self, tools: Any, **_kwargs: Any) -> "_Fake":
        type(self).bound_tools = [getattr(t, "name", str(t)) for t in tools]
        return self

    def _generate(self, messages: Any, *args: Any, **kwargs: Any) -> Any:
        type(self).system_text = "\n".join(
            str(m.content) for m in messages if type(m).__name__ == "SystemMessage"
        )
        return super()._generate(messages, *args, **kwargs)


def _fake(*replies: str) -> _Fake:
    return _Fake(messages=iter([AIMessage(content=r) for r in (replies or ("ok",))]))


def _assembled(**kwargs: Any) -> list[str]:
    """The middleware names `create_deep_agent` hands to `create_agent`."""
    captured: list[str] = []
    original = deepagents_graph.create_agent

    def spy(*args: Any, **kw: Any) -> Any:
        captured.extend(m.name for m in kw["middleware"])
        return original(*args, **kw)

    deepagents_graph.create_agent = spy
    try:
        deepagents_graph.create_deep_agent(_fake(), **kwargs)
    finally:
        deepagents_graph.create_agent = original
    return captured


class TestTheInstalledPackage:
    def test_the_installed_version_is_one_this_inventory_speaks_for(self) -> None:
        installed = metadata.version("deepagents")
        assert inventory_covers(installed), (
            f"deepagents {installed} is outside {MEASURED_FROM}.."
            f"<{MEASURED_BELOW}; re-measure "
            "docs/decisions/deep-agent-slots.md before widening this."
        )

    def test_the_range_rejects_what_nobody_ran(self) -> None:
        assert not inventory_covers("0.7.4")
        assert inventory_covers("0.7.5")
        assert inventory_covers("0.7.54")
        assert not inventory_covers("0.7.55")
        assert not inventory_covers("1.0.0")

    def test_the_extra_admits_exactly_what_was_measured(self) -> None:
        pyproject = Path(__file__).resolve().parents[1] / "pyproject.toml"
        extras = tomllib.loads(pyproject.read_text())["project"]["optional-dependencies"]
        assert f"deepagents>={MEASURED_FROM},<{MEASURED_BELOW}" in extras["deep"]

    def test_the_offered_slots_are_the_whole_signature(self) -> None:
        """The drift the version equality was catching by accident, caught on
        purpose: a keyword added to `create_deep_agent` inside 0.7.x is a slot
        the decision record does not describe, and every ticket filed off that
        record would be reasoning from a short list.
        """
        import inspect

        assert list(
            inspect.signature(deepagents_graph.create_deep_agent).parameters
        ) == [
            "model",
            "tools",
            "system_prompt",
            "middleware",
            "subagents",
            "skills",
            "memory",
            "permissions",
            "backend",
            "interrupt_on",
            "response_format",
            "state_schema",
            "context_schema",
            "checkpointer",
            "store",
            "debug",
            "name",
            "cache",
        ]

    def test_there_is_no_planning_middleware(self) -> None:
        """`graph.py`'s module docstring advertises "planning" middleware and
        the package ships none. The todo list is LangChain's, and reaches a
        deep agent only through `middleware=` — which is what corrects ticket
        33's premise.
        """
        import deepagents.middleware as mw

        assert not hasattr(mw, "TodoListMiddleware")

        from langchain.agents.middleware import TodoListMiddleware

        assert [t.name for t in TodoListMiddleware().tools] == ["write_todos"]


class TestTheStackAsBuilt:
    def test_bare_stack(self) -> None:
        assert _assembled() == _installed_bare_stack()

    def test_full_stack_in_order(self, tmp_path: Any) -> None:
        assert _assembled(
            skills=[str(tmp_path)],
            memory=[str(tmp_path / "AGENTS.md")],
            interrupt_on={"write_file": True},
        ) == _installed_full_stack()

    def test_prompt_caching_is_registered_per_installed_provider(self) -> None:
        """Bedrock and Fireworks caching are appended only when their package
        imports, and neither is installed here. OpenAI's joined in 0.7.50, on
        the same terms.
        """
        assert import_util.find_spec("langchain_aws") is None
        assert import_util.find_spec("langchain_fireworks") is None
        caching = [n for n in _assembled() if "PromptCaching" in n]
        assert caching == [n for n in _installed_bare_stack() if "PromptCaching" in n]

    def test_a_name_collision_replaces_the_library_instance_in_place(self) -> None:
        """Which is how our compiler's summarization reaches a deep agent —
        and why turning summarization on *replaces* the library's tuned
        instance rather than adding to it.
        """
        from langchain.agents.middleware import SummarizationMiddleware

        model = _fake()
        mine = SummarizationMiddleware(
            model=model, trigger=("tokens", 1234), keep=("messages", 7)
        )
        captured: list[Any] = []
        original = deepagents_graph.create_agent

        def spy(*args: Any, **kw: Any) -> Any:
            captured.extend(kw["middleware"])
            return original(*args, **kw)

        deepagents_graph.create_agent = spy
        try:
            deepagents_graph.create_deep_agent(model, middleware=[mine])
        finally:
            deepagents_graph.create_agent = original

        # In place means the stack is otherwise the library's own, slot for slot.
        assert [m.name for m in captured] == _installed_bare_stack()
        assert captured[_installed_bare_stack().index("SummarizationMiddleware")] is mine


class TestWhatStateBackendCannotDo:
    """The gap `organisms-first-class/32` gates, measured rather than argued."""

    def test_skills_load_nothing_and_say_nothing(self, tmp_path: Any) -> None:
        skill = tmp_path / "skills" / "greet"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\nname: greet\ndescription: say hi to the user\n---\n\nSay hi.\n"
        )

        agent = deepagents_graph.create_deep_agent(
            _fake(), skills=[str(tmp_path / "skills")]
        )
        agent.invoke({"messages": [{"role": "user", "content": "hi"}]})

        # The section is present, the skill is not, and nothing was raised.
        assert "## Skills System" in _Fake.system_text
        assert "greet" not in _Fake.system_text

    def test_the_same_directory_loads_through_a_filesystem_backend(
        self, tmp_path: Any
    ) -> None:
        from deepagents.backends import FilesystemBackend

        skill = tmp_path / "greet"
        skill.mkdir(parents=True)
        (skill / "SKILL.md").write_text(
            "---\nname: greet\ndescription: say hi to the user\n---\n\nSay hi.\n"
        )

        agent = deepagents_graph.create_deep_agent(
            _fake(), skills=["/"], backend=FilesystemBackend(root_dir=str(tmp_path))
        )
        agent.invoke({"messages": [{"role": "user", "content": "hi"}]})

        assert "greet" in _Fake.system_text

    def test_memory_reaches_the_model_only_through_a_backend_that_sees_it(
        self, tmp_path: Any
    ) -> None:
        from deepagents.backends import FilesystemBackend

        (tmp_path / "AGENTS.md").write_text("# House rules\nBe terse.\n")
        host_path = str(tmp_path / "AGENTS.md")

        # Default StateBackend: file_not_found, skipped in silence.
        agent = deepagents_graph.create_deep_agent(_fake(), memory=[host_path])
        agent.invoke({"messages": [{"role": "user", "content": "hi"}]})
        assert "House rules" not in _Fake.system_text

        agent = deepagents_graph.create_deep_agent(
            _fake(),
            memory=["/AGENTS.md"],
            backend=FilesystemBackend(root_dir=str(tmp_path)),
        )
        agent.invoke({"messages": [{"role": "user", "content": "hi"}]})
        assert "House rules" in _Fake.system_text


class TestTheWorkspaceThatDoesExist:
    def test_a_written_file_lives_in_graph_state(self) -> None:
        """"No workspace" needs narrowing: `StateBackend` is one, it
        checkpoints, and what it lacks is durability and a way out of the run.
        """
        model = _Fake(
            messages=iter(
                [
                    AIMessage(
                        content="",
                        tool_calls=[
                            {
                                "name": "write_file",
                                "args": {"file_path": "/notes.txt", "content": "hello"},
                                "id": "1",
                            }
                        ],
                    ),
                    AIMessage(content="done"),
                ]
            )
        )
        out = deepagents_graph.create_deep_agent(model).invoke(
            {"messages": [{"role": "user", "content": "go"}]}
        )
        assert out["files"]["/notes.txt"]["content"] == "hello"

    def test_execute_is_never_offered_without_a_sandbox(self) -> None:
        """It is not bound to the model, and refuses by name if called anyway."""
        model = _Fake(
            messages=iter(
                [
                    AIMessage(
                        content="",
                        tool_calls=[
                            {"name": "execute", "args": {"command": "echo hi"}, "id": "1"}
                        ],
                    ),
                    AIMessage(content="done"),
                ]
            )
        )
        out = deepagents_graph.create_deep_agent(model).invoke(
            {"messages": [{"role": "user", "content": "go"}]}
        )
        assert "execute" not in _Fake.bound_tools
        assert "task" in _Fake.bound_tools
        refusal = next(
            m for m in out["messages"] if type(m).__name__ == "ToolMessage"
        )
        assert "SandboxBackendProtocol" in str(refusal.content)


def test_this_file_needs_no_credential() -> None:
    """Stated as a test so the claim in the decision record has a way to fail:
    everything above runs against a fake model, so a machine with no provider
    key measures exactly what a machine with one would.
    """
    assert not os.environ.get("DEEPAGENTS_TEST_REQUIRES_KEY")
