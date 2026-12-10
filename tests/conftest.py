import importlib
import importlib.util
import sys
import weakref
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

pytest_plugins = ["tests.fixtures.runtime_profiles"]


@pytest.fixture(autouse=True, scope="session")
def typer_command_cache() -> Iterator[None]:
    """Build each Typer app's Click tree once per process, not once per ``invoke``.

    ``CliRunner.invoke`` rebuilds the whole tree on every call, which costs more
    than the command it runs. The tree is safe to reuse: the CLI declares no
    ``envvar=`` and no option default is resolved at build time, and Click keeps
    all per-run state on the ``Context`` it makes in ``main``. The one variable
    Typer reads while building, ``_TYPER_COMPLETE_TEST_DISABLE_SHELL_DETECTION``,
    no test sets. Only ``CliRunner`` is cached; a direct
    ``typer.main.get_command`` still builds afresh.
    """
    if importlib.util.find_spec("typer") is None:
        yield
        return
    import typer.testing

    build: Callable[[Any], Any] = typer.testing._get_command
    built: weakref.WeakKeyDictionary[Any, Any] = weakref.WeakKeyDictionary()

    def cached(app: Any) -> Any:
        if app not in built:
            built[app] = build(app)
        return built[app]

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(typer.testing, "_get_command", cached)
        yield


# The test-only `dummy` exporter's distribution. On `sys.path` rather than in
# PYTHONPATH, so `spawn` workers inherit it and a subprocess running the real
# installed command does not.
sys.path.insert(0, str(Path(__file__).parent / "_plugins"))


@pytest.fixture(autouse=True)
def hub_cache(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A Hugging Face Hub cache of this test's own, never the operator's.

    The environment covers subprocesses and spawned workers. In-process, the
    library has already read it at import, so its resolved constant is patched;
    on a base install there is no library, and the one seam that would ask it is
    answered instead.
    """
    home = tmp_path_factory.mktemp("hf-home")
    cache = home / "hub"
    monkeypatch.setenv("HF_HOME", str(home))
    monkeypatch.setenv("HF_HUB_CACHE", str(cache))
    if importlib.util.find_spec("huggingface_hub") is not None:
        constants = importlib.import_module("huggingface_hub.constants")
        monkeypatch.setattr(constants, "HF_HOME", str(home))
        monkeypatch.setattr(constants, "HF_HUB_CACHE", str(cache))
        if hasattr(constants, "HF_XET_CACHE"):
            monkeypatch.setattr(constants, "HF_XET_CACHE", str(home / "xet"))
        monkeypatch.delenv("HF_HUB_OFFLINE", raising=False)
        monkeypatch.setattr(constants, "HF_HUB_OFFLINE", False)
    elif importlib.util.find_spec("visionset") is not None:
        from visionset.inference import hub_cache as module

        real = module.imported

        def imported(name: str) -> Any:
            if name == "huggingface_hub.constants":
                return SimpleNamespace(HF_HUB_CACHE=str(cache))
            return real(name)

        monkeypatch.setattr(module, "imported", imported)
    return cache
