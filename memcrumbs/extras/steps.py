"""What a shell command line does, by name: the tool, its subcommand, a script; wrappers and plumbing left out. Used to
find work that repeats (suggest_skill, suggest_flow). No argument, path or host leaves this module."""
import re

# commands everyone runs: on their own they are no sign of a routine
EVERYDAY = {"ls", "dir", "cd", "cat", "type", "echo", "pwd", "git", "grep", "rg", "find", "head", "tail", "wc",
            "python", "python3", "py", "node", "npm", "npx", "pip", "uv", "memcrumbs", "get-content", "get-childitem",
            "select-string", "test-path", "set-location", "sort", "uniq", "which", "where", "mkdir", "touch", "code",
            "claude", "sed", "awk", "less", "more", "clear", "sleep", "start-sleep", "get-location", "write-host",
            "write-output", "out-file", "get-item", "bash", "sh", "pwsh", "powershell", "cmd", "true", "false", "exit",
            "measure-object", "select-object", "where-object", "foreach-object", "format-table", "diff", "jq"}
# tools whose first word names the action
SUBCOMMANDS = {"git", "npm", "pip", "docker", "kubectl", "systemctl", "service", "terraform", "helm", "sc", "sc.exe",
               "schtasks", "reg"}
# shell syntax and plumbing are not commands worth a skill
KEYWORDS = {"for", "do", "done", "if", "then", "else", "elif", "fi", "while", "until", "case", "esac", "in", "function",
            "return", "break", "continue", "exit", "foreach", "switch", "try", "catch", "finally", "trap", "[", "[[",
            "test", "!", "{", "}", "(", ")", "time", "sudo", "nohup", "exec", "eval", "local", "declare", "export",
            "set", "unset", "source", ".", "read", "wait", "shift", "true", "false", ":", "param", "begin", "process",
            "end", "else{", "}else"}
SINKS = {"out-null", "sort-object", "out-string", "select-object", "where-object", "foreach-object", "format-table",
         "format-list", "format-wide", "measure-object", "tee-object", "out-file", "write-host", "write-output",
         "cut", "sort", "uniq", "head", "tail", "wc", "grep", "egrep", "awk", "sed", "tee", "xargs", "jq", "tr",
         "column", "less", "more", "printf", "select-string", "convertto-json", "convertfrom-json", "group-object",
         "get-member", "%", "?", "where", "select", "foreach"}
LEADING = {"do", "then", "else", "&", "!", "{", "(", "exec"}
REMOTE = {"ssh", "plink"}
# wrappers run another command: the step is the command they wrap. Value: positional words to skip.
WRAPPERS = {"timeout": 1, "nohup": 0, "env": 0, "time": 0, "sudo": 0, "nice": 0, "stdbuf": 0, "command": 0,
            "builtin": 0, "doas": 0, "caffeinate": 0, "ionice": 0, "chronic": 0, "unbuffer": 0}
TAKES_VALUE = {"-n", "-s", "-k", "-u", "-g", "-c", "-p", "-C", "--signal", "--kill-after", "--user", "--group",
               "--chdir", "-o", "-e", "-i0"}


def unwrap(words):
    """Drop leading wrappers (`timeout 30`, `env A=1`, `sudo -u x`, `nohup`) with their options and values."""
    while words and words[0].lower().removesuffix(".exe") in WRAPPERS:
        skip = WRAPPERS[words[0].lower().removesuffix(".exe")]
        words = words[1:]
        while words and (words[0].startswith("-") or "=" in words[0]):
            opt = words.pop(0)
            if opt in TAKES_VALUE and words:
                words.pop(0)
        words = words[skip:]
    return words


def head(shape):
    """The command a shell part runs: its name (a script's file name), with a subcommand for multi-command tools
    and, for a remote run, the remote command. '' for shell syntax, assignments, expressions and pipeline sinks."""
    words = shape.split()
    while words and (words[0].lower() in LEADING or words[0].lower().removesuffix(".exe") in WRAPPERS):
        words = unwrap(words[1:] if words[0].lower() in LEADING else words)
    if not words:
        return ""
    w = words[0].strip("&'\"")
    if not w or w.lower() in KEYWORDS or "=" in w or w[0] in "$([-@{" or (w[0] == "." and not w[1:2] in ("/", "\\")):
        return ""
    first = re.split(r"[\\/]", w)[-1].lower().removesuffix(".exe")      # python.exe and python are one head
    if not re.match(r"^[a-z][\w.-]+$", first) or first in SINKS or first in KEYWORDS:
        return ""                                  # a lone letter (`n` from an escaped newline) is no command
    if first in SUBCOMMANDS and len(words) > 1 and re.match(r"^[a-z][\w-]*$", words[1]):
        return first + " " + words[1]
    if first in REMOTE:                            # ssh host 'cmd …': the remote command names the step
        rest, skip = [], False
        for x in words[1:]:
            if skip:
                skip = False
            elif x.startswith("-"):
                skip = x in ("-i", "-p", "-l", "-o", "-F", "-J", "-P", "-pw")    # options that take a value
            else:
                rest.append(x)
        inner = unwrap(rest[1:])
        remote = re.split(r"[\\/]", inner[0].strip("'\"")).pop().lower().removesuffix(".exe") if inner else ""
        return first + (" " + remote if re.match(r"^[a-z][\w.-]*$", remote or "-") else "")
    return first
