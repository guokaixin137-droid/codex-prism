"""Classify command metadata locally. Never execute, expand, or retain input."""
import re
import shlex

_READ = set("rg grep egrep fgrep ag ack git-grep ls ll tree pwd find fd locate which whereis "
            "cat bat head tail less more sed awk wc du df file stat readlink realpath jq yq "
            "cut sort uniq diff cmp strings nl tac zcat ripgrep dir findstr "
            "get-childitem get-content get-item get-location get-command select-string test-path".split())
_TEST = set("pytest py.test unittest tox nosetests jest vitest mocha ava rspec phpunit "
            "ctest bats xctest swift-test invoke-pester vstest.console".split())
_DOC = re.compile(r"(?:\.(?:md|mdx|markdown|rst|txt|adoc|tex|org|docx?)|(?:^|[/\\])(?:readme|changelog|license|contributing))$", re.I)
_PATCH = re.compile(r"^\*\*\* (?:Add File|Delete File|Update File|Move to):\s*(.+)$", re.M)
_ASSIGN = re.compile(r"[a-zA-Z_]\w*=")
_TEST_SCRIPT = re.compile(r"^(?:test|tests|e2e|unit|check)(?:[:.-]|$)")


def _write(paths):
    return "docs" if paths and all(_DOC.search(p.strip()) for p in paths) else "coding"


def classify_changes(paths):
    """Classify a set of changed files; only an all-document set is docs."""
    if isinstance(paths, str):
        paths = [paths]
    return _write([str(p) for p in paths] if paths else [])


def classify_patch(text):
    """Classify paths in raw apply_patch headers, ignoring the patch body."""
    return _write(_PATCH.findall(text)) if isinstance(text, str) else "coding"


def _windows_shell(name, args, depth):
    # Only inspect explicit command payloads. Leave scripts, encoded commands
    # and command-like strings passed as ordinary arguments alone.
    flags = ("/c", "/k") if name == "cmd" else ("-command", "-c")
    for i, flag in enumerate(args[:-1]):
        key = flag.lower()
        if key in ("-file", "-f", "-encodedcommand", "-enc", "-e"):
            break
        if key in flags:
            body = args[i+1:]
            if len(body) > 1:
                return _single(body, depth + 1, shell=True)
            text = body[0].strip()
            if name != "cmd" and re.match(r"^&\s*\{", text) and text.endswith("}"):
                text = text[text.index("{")+1:-1]
            return _shell(text, depth + 1)
    return "tool"


def _powershell_write(args):
    # Prefer named destinations even when the value comes first.
    for i, key in enumerate(args[:-1]):
        if key.lower() in ("-path", "-literalpath", "-filepath"):
            return _write([args[i+1]])
    return _write(args[:1])


def _single(args, depth, shell=False, test_pipe=False):
    # Redirection is an operator only for a shell command, never a literal argv.
    outputs = []
    if shell:
        for i, arg in enumerate(args[:-1]):
            dest = args[i + 1]
            if (arg in (">", ">>", ">|", "&>", "&>>") and not dest.startswith("/dev/")
                    and dest.lower() not in ("nul", "$null")):
                outputs.append(dest)
    while args:
        base = args[0].replace("\\", "/").rsplit("/", 1)[-1].lower()
        name = re.sub(r"\.(?:exe|cmd|bat|ps1)$", "", base)
        if _ASSIGN.match(args[0]):
            args = args[1:]
        elif name in ("env", "sudo", "command", "time", "exec", "npx", "bunx", "xcrun"):
            args = args[1:]
            while args and args[0].startswith("-"):
                args = args[2:] if args[0] in ("-u", "-C", "--unset", "--chdir") else args[1:]
        elif name in ("uv", "poetry", "pipenv", "bundle") and args[1:2] in (["run"], ["exec"]):
            args = args[2:]
        else:
            break
    if not args:
        return _write(outputs) if outputs else "tool"
    rest = args[1:]
    first = rest[0] if rest else ""
    if name in ("powershell", "pwsh", "cmd") and depth < 4:
        return _windows_shell(name, rest, depth)
    if name in ("bash", "sh", "zsh", "dash", "ksh", "fish") and depth < 4:
        for i, flag in enumerate(rest[:-1]):
            if re.fullmatch(r"-[a-zA-Z]*c[a-zA-Z]*", flag):
                return _shell(rest[i + 1], depth + 1)
    if name in _TEST or re.fullmatch(r"pytest-?\d+(?:\.\d+)*", name):
        return "testing"
    if re.fullmatch(r"(?:python|py)[\d.]*", name):
        while rest:
            if rest[0] in ("-B", "-I", "-u", "-O", "-q", "-s", "-E", "-Xutf8"):
                rest = rest[1:]
            elif rest[0] == "-X":
                rest = rest[2:]
            elif name == "py" and re.fullmatch(r"-(?:V:)?3(?:\.\d+)?(?:-32|-64)?", rest[0]):
                rest = rest[1:]
            else:
                break
        if len(rest) >= 2 and rest[0] == "-m" and rest[1] in _TEST | {"py_compile", "compileall"}:
            return "testing"
    if name in ("node", "nodejs") and first in ("--check", "--test", "-c"):
        return "testing"
    if name in ("go", "cargo", "swift", "dotnet", "playwright", "make", "gradle", "gradlew", "mvn", "deno", "bun"):
        if first in ("test", "check", "verify", "test:unit"):
            return "testing"
    if name in ("npm", "yarn", "pnpm", "bun"):
        script = rest[1] if first in ("run", "run-script") and len(rest) > 1 else first
        if _TEST_SCRIPT.match(script) or script == "t":
            return "testing"
        if script in ("exec", "dlx") and len(rest) > 1:
            return _single(rest[1:], depth, shell)
    if name in ("apply_patch", "apply-patch"):
        return classify_patch("\n".join(rest))
    if name in ("tee", "tee-object", "out-file") and test_pipe:
        # Recording an upstream test's output is still part of that test.
        return "testing"
    if outputs:
        return _write(outputs)
    if name in ("set-content", "add-content", "clear-content", "out-file", "tee-object", "new-item"):
        return _powershell_write(rest)
    if name in ("tee", "vim", "vi", "nvim", "nano", "emacs", "touch"):
        return _write([p for p in rest if not p.startswith("-")])
    if name == "sed" and any(x.startswith(("-i", "--in-place")) for x in rest):
        return _write(rest[-1:])
    if name in _READ or (name == "git" and first in ("show", "diff", "log", "status", "grep", "ls-files", "blame")):
        return "search"
    return "tool"


def _shell(source, depth):
    # Preserve Windows path segments that POSIX shlex would otherwise join.
    # Keep operator escapes (e.g. \;) intact for the existing shell parser.
    source = re.sub(r"(?<=[\w.:-])\\(?=[\w.-])", "/", source)
    # shlex normally strips the quotes from arguments like grep '>' file.
    source = re.sub(r"""(?<!\S)(?:(['"])[;&|<>\n]+\1|\\[;&|<>])(?=\s|$)""", "_", source)
    # Keep a heredoc as data, even if it contains apparent shell commands.
    match = re.search(r"(?<!<)<<-?\s*['\"]?([a-zA-Z_]\w*)['\"]?[^\n]*\n", source)
    body = ""
    if match:
        payload = source[match.end():]
        end = re.search(r"^\t*" + match[1] + r"[ \t]*$", payload, re.M)
        body = payload[:end.start()] if end else payload
        source = source[:match.end()-1]
    tokens = shlex.shlex(source, posix=True, punctuation_chars=";&|<>\n")
    tokens.whitespace_split = True
    tokens.whitespace = " \t\r"
    group, result, test_pipe = [], "tool", False
    for token in list(tokens) + [";"]:
        if not re.fullmatch(r"[;&|\n]+", token):
            group.append(token)
            continue
        if group:
            kind = _single(group + ([body] if body else []), depth, True, test_pipe)
            if kind in ("testing", "coding", "docs") or (result == "tool" and kind == "search"):
                result = kind
                test_pipe = kind == "testing"
            group = []
        if token.rstrip("\n") not in ("|", "|&"):
            test_pipe = False
    return result


def classify_command(cmd):
    """Return one of coding, search, testing, docs, tool. No command text escapes."""
    try:
        if isinstance(cmd, str):
            return _shell(cmd, 0)
        if isinstance(cmd, (list, tuple)) and all(isinstance(x, str) for x in cmd):
            return _single(list(cmd), 0)
    except (ValueError, RecursionError):
        pass
    return "tool"
