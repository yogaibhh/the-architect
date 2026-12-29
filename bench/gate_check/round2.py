"""Round 2: written after the rules were frozen, for repos the rules were not tuned on."""

from run import BROKEN, GOOD, Case, Repo

REPOS = [
    Repo("cookiecutter", "https://github.com/cookiecutter/cookiecutter", "c88fbe921c", is_app=True),
    Repo(
        "httpie",
        "https://github.com/httpie/cli",
        "5b604c37c6",
        is_app=True,
        tests=(
            "tests/test_downloads.py", "tests/test_output.py", "tests/test_cli_ui.py",
            "tests/test_httpie_cli.py", "tests/test_xml.py", "tests/test_json.py",
        ),
    ),
    Repo(
        "thefuck",
        "https://github.com/nvbn/thefuck",
        "c7e7e1d884",
        is_app=True,
        tests=(
            "tests/rules", "tests/shells", "tests/test_utils.py", "tests/test_types.py",
            "tests/test_corrector.py",
        ),
    ),
]  # fmt: skip

ERRORS, EXTENSIONS = "cookiecutter/exceptions.py", "cookiecutter/extensions.py"
COLORS, HELP = "httpie/output/formatters/colors.py", "httpie/output/ui/rich_help.py"
RICH = "httpie/output/ui/rich_utils.py"
LOCAL, STAGED = "thefuck/rules/git_rm_local_modifications.py", "thefuck/rules/git_rm_staged.py"
UTILS, BASH = "thefuck/utils.py", "thefuck/shells/bash.py"

ERRORS_WITNESS = """
import cookiecutter.main, cookiecutter.exceptions as e
print(len([n for n in vars(e) if n in ('OutputDirExistsException', 'InvalidModeException')]))
"""
JINJA = """
import jinja2
from cookiecutter import extensions as x
"""
GIT_COPY = '''@git_support
def get_new_command(command):
    command_parts = command.script_parts[:]
    index = command_parts.index('rm') + 1
    command_parts.insert(index, '--cached')
    command_list = [u' '.join(command_parts)]
    command_parts[index] = '-f'
    command_list.append(u' '.join(command_parts))
    return command_list
'''
GIT_IMPORT = "from thefuck.specific.git import git_support\n"
GIT_USE = (
    (STAGED, GIT_IMPORT, "from thefuck.rules import git_rm_local_modifications\n" + GIT_IMPORT),
    (STAGED, GIT_COPY, "get_new_command = git_rm_local_modifications.get_new_command\n"),
)
GIT_WITNESS = """
from thefuck.rules import git_rm_staged as a, git_rm_local_modifications as b
from thefuck.types import Command
out = []
for m in (a, b):
    c = Command('git rm foo', '')
    out += [m.get_new_command(c), m.get_new_command(c)]
print(out)
"""
WHICH_WITNESS = """
import builtins, os, sys
from thefuck.utils import which
real = builtins.__import__
def no_shutil(name, *a, **k):
    if name == 'shutil': raise ImportError
    return real(name, *a, **k)
builtins.__import__ = no_shutil
here = os.path.dirname(sys.executable)
os.environ['PATH'] = here
name = os.path.basename(sys.executable)
print(which(name) is None, which(os.path.join(here, name)) is None, which('nope.exe') is None)
"""
ALIAS_WITNESS = """
from thefuck.shells.bash import Bash
from thefuck.shells.zsh import Zsh
print([Bash()._parse_alias(a) for a in ("alias ll='ls -l'", 'alias a="b=c"', 'alias x=y')], Zsh()._parse_alias("ll='ls -l'"))
"""
ALIAS_BODY = """        name, value = alias.replace('alias ', '', 1).split('=', 1)
        if value[0] == value[-1] == '"' or value[0] == value[-1] == "'":
            value = value[1:-1]
        return name, value
"""
SPLIT = "        fpath, fname = os.path.split(program)\n"

CASES = [
    Case("C1", "cookiecutter", "UnknownTemplateDirException", GOOD, "remove an unused exception",
         ((ERRORS, "class UnknownTemplateDirException(", "class MissingProjectDir(", ""),),
         ERRORS_WITNESS),
    Case("C2", "cookiecutter", "generate_file.translated", BROKEN,
         "remove an attribute that the template library reads",
         (("cookiecutter/generate.py", """        # Disable translated so that printed exception contains verbose
        # information about syntax error location
        exception.translated = False
        raise
""", "        raise\n"),
          ("cookiecutter/generate.py", "    except TemplateSyntaxError as exception:\n",
           "    except TemplateSyntaxError:\n")),
         """
import os, tempfile, jinja2
from cookiecutter.generate import generate_file
os.chdir(tempfile.mkdtemp())
open('a.txt', 'w').write('{{ x } bad')
env = jinja2.Environment(loader=jinja2.FileSystemLoader('.'))
try: generate_file('.', 'a.txt', {'cookiecutter': {}}, env)
except jinja2.TemplateSyntaxError as e: print(str(e).count('\\n'))
"""),
    Case("C3", "cookiecutter", "JsonPrompt.response_type", BROKEN,
         "remove a setting that a parent class reads",
         (("cookiecutter/prompt.py", "    response_type = dict\n", ""),),
         "from cookiecutter.prompt import JsonPrompt as J\nprint(getattr(J, 'response_type', None))"),
    Case("C4", "cookiecutter", "TimeExtension.tags", BROKEN,
         "remove the tag that switches a template extension on",
         ((EXTENSIONS, "    tags = {'now'}\n\n", ""),),
         JINJA + "print(sorted(x.TimeExtension.tags))"),
    Case("C5", "cookiecutter", "TimeExtension._now", BROKEN,
         "remove a method that is only called through its name in a string",
         ((EXTENSIONS, "    def _now(", "    def parse(", ""),),
         JINJA + "e = jinja2.Environment(extensions=[x.TimeExtension])\n"
         "print(len(e.from_string(\"{% now 'utc', '%Y' %}\").render()))"),
    Case("C6", "cookiecutter", "UUIDExtension", BROKEN, "remove a class that is loaded by name",
         ((EXTENSIONS, "class UUIDExtension(Extension):", "class TimeExtension(", ""),
          (EXTENSIONS, "import uuid\n", "")),
         "from cookiecutter.environment import StrictEnvironment as S\n"
         "print(len(S(context={}).from_string('{{ uuid4() }}').render()))"),
    Case("C7", "cookiecutter", "MissingProjectDir", GOOD, "remove another unused exception",
         ((ERRORS, "class MissingProjectDir(", "class ConfigDoesNotExistException(", ""),),
         ERRORS_WITNESS),
    Case("H1", "httpie", "DownloadStatus.has_finished", GOOD, "remove an unused property",
         (("httpie/downloads.py", "    @property\n    def has_finished(self):\n"
           "        return self.time_finished is not None\n\n", ""),),
         "from httpie.downloads import DownloadStatus as D\nprint(callable(D.started))"),
    Case("H2", "httpie", "STYLE_PROGRAM_NAME", GOOD, "remove an unused constant",
         ((HELP, "STYLE_PROGRAM_NAME = GenericColor.GREEN  # .boldify()\n", ""),),
         "import httpie.output.ui.rich_help as h\nprint(h.STYLE_SWITCH)"),
    Case("H3", "httpie", "LEFT_PADDING_5", GOOD, "remove another unused constant",
         ((HELP, "LEFT_PADDING_5 = (0, 0, 0, 4)\n", ""),),
         "import httpie.output.ui.rich_help as h\nprint(h.LEFT_PADDING_4)"),
    Case("H4", "httpie", "enable_highlighter", GOOD, "remove an unused function and its imports",
         ((RICH, "\n\n@contextmanager\ndef enable_highlighter(", "", ""),
          (RICH, "from typing import Iterator\nfrom contextlib import contextmanager\n\n", ""),
          (RICH, "from rich.highlighter import Highlighter\n", "")),
         "from httpie.output.ui.rich_utils import render_as_string as r\nprint(repr(r('[b]a[/b]')))"),
    Case("H5", "httpie", "SimplifiedHTTPLexer.filenames", BROKEN,
         "remove a setting that a parent class reads",
         (("httpie/output/lexers/http.py", "    filenames = ['*.http']\n", ""),),
         "import httpie.output.formatters.colors\nfrom httpie.output.lexers.http import SimplifiedHTTPLexer as L\n"
         "print(L.filenames)"),
    Case("H6", "httpie", "ExitStatus.PLUGIN_ERROR", BROKEN, "remove an exit code from an enum",
         (("httpie/status.py", "    PLUGIN_ERROR = 7\n", ""),),
         "from httpie.status import ExitStatus as E\nprint(7 in list(E), len(E))"),
    Case("H7", "httpie", "Solarized256Style.background_color", BROKEN,
         "remove a colour that a parent class reads",
         ((COLORS, "    background_color = BASE03\n", ""),),
         "from httpie.output.formatters.colors import Solarized256Style as C\n"
         "print(C.background_color)"),
    Case("H8", "httpie", "HTTPieHelpFormatter._split_lines", BROKEN,
         "remove a method that the standard library calls",
         (("httpie/cli/argparser.py", "\n    def _split_lines(self, text, width):\n"
           "        text = dedent(text).strip() + '\\n\\n'\n        return text.splitlines()\n", ""),),
         "import argparse\nfrom httpie.cli.argparser import HTTPieHelpFormatter as F\n"
         "p = argparse.ArgumentParser(prog='x', formatter_class=F)\n"
         "p.add_argument('--a', help='one\\n  two\\n  three')\nprint(repr(p.format_help()))"),
    Case("H9", "httpie", "humanize_bytes", GOOD, "remove an unused function",
         (("httpie/utils.py", "def humanize_bytes(n, precision=2):",
           "    return f'{n / factor:.{precision}f} {suffix}'\n\n\n", ""),
          ("httpie/utils.py", "    return f'{n / factor:.{precision}f} {suffix}'\n\n\n", "")),
         "import httpie.utils as u\nprint(u.split_cookies('a=b'))"),
    Case("H11", "httpie", "Solarized256Style.BASE02", GOOD, "remove an unused colour",
         ((COLORS, '    BASE02 = "#262626"\n', ""),),
         "from httpie.output.formatters.colors import Solarized256Style as C\n"
         "print(len(C.styles), C.BASE03)"),
    Case("H12", "httpie", "_spawn_windows.dwFlags", BROKEN,
         "remove a flag that only the operating system reads",
         (("httpie/internal/daemons.py", "    startupinfo.dwFlags |= STARTF_USESHOWWINDOW\n", ""),
          ("httpie/internal/daemons.py", "        STARTF_USESHOWWINDOW,\n", "")),
         "import httpie.internal.daemons as d\n"
         "d._start_process = lambda cmd, **k: print(k['startupinfo'].dwFlags)\n"
         "d._spawn_windows([], {})"),
    Case("T1", "thefuck", "get_new_command", GOOD, "use the same function in both rules",
         GIT_USE, GIT_WITNESS),
    Case("T2", "thefuck", "get_new_command", BROKEN,
         "same as T1, but the shared function now edits its input",
         (*GIT_USE, (LOCAL, "command_parts = command.script_parts[:]",
                     "command_parts = command.script_parts")), GIT_WITNESS),
    Case("T4", "thefuck", "which.fname", GOOD, "keep only the part that is used",
         ((UTILS, SPLIT, "        fpath = os.path.dirname(program)\n"),), WHICH_WITNESS),
    Case("T5", "thefuck", "which.fname", BROKEN, "keep the wrong part",
         ((UTILS, SPLIT, "        _, fpath = os.path.split(program)\n"),), WHICH_WITNESS),
    Case("T6", "thefuck", "Bash._parse_alias ~ Zsh._parse_alias", GOOD,
         "one shell uses the other's method after removing the prefix",
         ((BASH, ALIAS_BODY, "        return Zsh._parse_alias(self, alias.replace('alias ', '', 1))\n"),
          (BASH, "from .generic import Generic\n", "from .generic import Generic\nfrom .zsh import Zsh\n")),
         ALIAS_WITNESS),
    Case("T7", "thefuck", "Bash._parse_alias ~ Zsh._parse_alias", BROKEN,
         "same as T6 but the prefix stays",
         ((BASH, "    def _parse_alias(self, alias):\n" + ALIAS_BODY, "    _parse_alias = Zsh._parse_alias\n"),
          (BASH, "from .generic import Generic\n", "from .generic import Generic\nfrom .zsh import Zsh\n")),
         ALIAS_WITNESS),
]  # fmt: skip
