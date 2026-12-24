"""What a role may do inside a call: judged before each action, written down after it.

Pure rules. Nothing here changes a file or makes a call. A harness adapter turns each tool
call of a role into an action and asks `judge`.

The walls are the sandbox and the harness's own permission rules, which the adapter sets from
the same `limits`. This part tells the role the reason at once, so it does not lose a round,
and it covers what those walls do not see: a command that leaves the machine, and how much an
address can carry out with it.

An action is {"do": "read" | "write" | "shell" | "address" | "search" | "other", ...} with a
`path`, a `command`, an `address` or a `query`.
"""
import fnmatch
import ipaddress
import os
import re
import shlex
import tempfile
import urllib.parse

# Folders that hold a person's own things. A role's shell cannot read them, except the project itself.
PERSONAL = ("Documents", "Desktop", "Downloads", "Pictures", "Movies", "Videos", "Music", "Library/Mail", "Library/Messages",
            "Library/Safari", "Library/Mobile Documents", "Library/CloudStorage", "Library/Keychains", "Library/Cookies",
            "Library/Application Support/Google/Chrome", "Library/Application Support/Firefox",
            "Library/Application Support/Microsoft Edge", "Library/Application Support/Arc",
            ".mozilla", ".config/google-chrome", ".config/chromium", ".thunderbird")
# Files and folders that hold keys and what was typed before.
KEYS = (".ssh", ".aws", ".gnupg", ".netrc", ".npmrc", ".pypirc", ".git-credentials", ".config/gh", ".config/gcloud", ".azure",
        ".docker/config.json", ".kube", ".config/op", ".terraform.d", ".zsh_history", ".bash_history", ".local/share/keyrings")
# Names that say a variable holds a secret. Short words count only as a whole word of the name, so AUTHOR and KEYBOARD stay.
SECRET_NAME = re.compile(r"TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL|API_?KEY|PRIVATE_?KEY|ACCESS_?KEY|DATABASE_UR[LI]"
                         r"|(?:^|_)(?:KEY|AUTH|COOKIE|DSN|PASS)(?:_|$)", re.I)

ADDRESS_LIMIT = 400  # characters in a whole web address
CARRIED_LIMIT = 150  # characters after the "?" or the "#": the part of an address that can carry data out
SEARCH_LIMIT = 300   # characters in one web search

OUTBOX = ("Nothing leaves the machine without the user's approval. Do not look for another way to do it: put it in your "
          "result's outbox with the exact command, and go on with work that does not depend on it.")


def matches(path, patterns):
    """True if a path of the project fits one of the patterns. `folder/*` covers everything under the folder."""
    return any(fnmatch.fnmatch(path, pat) or path.startswith(pat.rstrip("*").rstrip("/") + "/") for pat in patterns)


def limits(root, rules, home=None, may_read=(), hide=(), pass_env=()):
    """Everything the walls and the judge need for one call, as plain data.

    `rules` is where the role may write: {"never": [[pattern, reason], ...], "only": [patterns] or None}.
    `may_read` are folders outside the project the user opened to the team, `hide` more places to keep
    from a role's shell, and `pass_env` names of variables a role's shell gets although they look like secrets.
    """
    home = os.path.realpath(home or os.path.expanduser("~"))
    temp = sorted({os.path.realpath(p) for p in (tempfile.gettempdir(), "/tmp") if os.path.isdir(p)})
    hidden = [p for p in (os.path.join(home, name) for name in (*PERSONAL, *KEYS, *hide)) if os.path.exists(p)]
    return {"root": os.path.realpath(root), "temp": temp, "never": [list(r) for r in rules["never"]], "only": rules["only"],
            "hidden": hidden, "may_read": [os.path.realpath(os.path.expanduser(p)) for p in may_read], "pass_env": list(pass_env)}


def clean_env(env, keep=()):
    """The environment for a call, without the variables whose names say they hold a secret.

    `keep` holds names, or beginnings of names ending in `*`, that stay whatever they are called.
    """
    def kept(name):
        return any(name == k or (k.endswith("*") and name.startswith(k[:-1])) for k in keep)
    return {name: value for name, value in env.items() if kept(name) or not SECRET_NAME.search(name)}


# ---------------------------------------------------------------- files

def _real(path, root):
    path = os.path.expanduser(str(path))
    if not os.path.isabs(path):
        path = os.path.join(root, path)  # a call works in the project folder
    return os.path.realpath(path)  # follows links, so a link that points out of the project opens no way out


def _inside(path, folder):
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def _read(path, limits):
    real = _real(path, limits["root"])
    if any(_inside(real, folder) for folder in (limits["root"], *limits["temp"], *limits["may_read"])):
        return True, ""
    return False, (f"{path} is outside the project. You read the project's files and the temporary folder, nothing else on "
                   "this machine. If the work needs that file, say so under questions and go on with an assumption.")


def _write(path, limits):
    real = _real(path, limits["root"])
    if not _inside(real, limits["root"]):  # the project's own rules come first: a project can lie inside the temporary folder
        if any(_inside(real, folder) for folder in limits["temp"]):
            return True, ""
        return False, (f"{path} is outside the project. You write inside the project and in the temporary folder, nothing "
                       "else on this machine.")
    rel = os.path.relpath(real, limits["root"]).replace(os.sep, "/")
    for pattern, reason in limits["never"]:
        if matches(rel, [pattern]):
            return False, f"{rel} is not yours to change. {reason}"
    if limits["only"] is not None and not matches(rel, limits["only"]):
        return False, (f"{rel} is not yours to change. In this work you write only here: {', '.join(limits['only'])}. "
                       "If that file must change, raise it under plan_points with the reason.")
    return True, ""


# ---------------------------------------------------------------- commands

SHELLS = {"sh", "bash", "zsh", "dash", "ksh", "fish"}
WRAPPERS = {"env", "time", "nohup", "nice", "command", "exec", "xargs", "npx", "bunx", "pnpx", "caffeinate", "timeout", "gtimeout",
            "stdbuf", "arch", "builtin"}
NEEDS_USER = {"sudo", "su", "doas"}
GIT_WITH_VALUE = {"-C", "-c", "--git-dir", "--work-tree", "--namespace", "--exec-path"}
GIT_SENDS = {"push", "send-email", "request-pull"}
GH_SENDS = {"api", "auth", "secret", "ssh-key", "gpg-key", "codespace", "variable"}
GH_VERBS = {"create", "edit", "merge", "close", "comment", "delete", "upload", "review", "ready", "reopen", "set", "sync", "fork",
            "rename", "transfer", "run", "rerun", "enable", "disable", "archive", "unarchive", "lock", "unlock", "pin", "add"}
PACKAGE_SENDS = {"publish", "unpublish", "deprecate", "dist-tag", "owner", "access", "login", "adduser", "token", "yank"}
PACKAGE_TOOLS = {"npm", "pnpm", "yarn", "bun", "cargo", "poetry", "hatch", "flit", "uv", "gem", "pod", "twine", "dotnet", "mvn", "gradle", "gradlew"}
DEPLOY_TOOLS = {"firebase", "wrangler", "flyctl", "fly", "heroku", "railway", "amplify", "gcloud", "aws", "az", "kubectl", "helm",
                "terraform", "pulumi", "serverless", "sls", "cdk", "eas", "fastlane", "supabase", "doctl", "gsutil", "s3cmd",
                "rclone", "expo", "netlify", "render", "docker", "podman"}
DEPLOY_VERBS = {"deploy", "publish", "submit", "release", "upload", "apply", "push", "sync", "cp", "mv", "put", "create", "delete",
                "destroy", "update", "login", "promote", "rollback", "invoke", "trigger", "send", "launch", "deliver", "pilot"}
LOCAL_UP = {"docker", "podman", "supabase"}  # `up` starts something on this machine for these; for the others it deploys
ALWAYS_DEPLOYS = {"vercel", "now", "surge", "fastlane"}  # with no word after them, or with a name of the project's own, they send
SAFE_AFTER = {"dev", "build", "help", "--help", "-h", "--version", "-v", "-V", "version", "inspect", "list", "ls", "logs", "whoami",
              "pull", "lanes", "actions", "env"}
REMOTE_COPY = {"scp", "sftp", "ftp", "rsync", "ssh", "telnet", "nc", "ncat", "netcat"}
MAIL = {"mail", "mailx", "sendmail", "msmtp", "mutt", "swaks"}
OPENERS = {"open", "xdg-open", "start"}
HTTP = {"curl", "wget", "http", "https", "xh"}
SENDING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
OWN_PROGRAM = {"product-team", "product_team"}


def _local(host):
    host = (host or "").lower().strip("[]")
    return host in ("localhost", "127.0.0.1", "::1", "0.0.0.0") or host.endswith(".localhost")


def _hosts(words, copies=False):
    """The hosts named in a command's words: full addresses, and `host:port` or `user@host:path`.

    For a program that copies between machines, every `name:path` is a host.
    """
    found = []
    for word in words:
        if "://" in word:
            found.append(urllib.parse.urlsplit(word).hostname or "")
        elif not word.startswith(("-", "/", ".")):
            m = re.match(r"^(?:[\w.-]+@)?(\[[0-9a-fA-F:]+\]|[\w.-]+):(\d+)?(/|~|\.|\w|$)", word)
            if m and (copies or m.group(2) or "@" in word or "." in m.group(1) or _local(m.group(1))):
                found.append(m.group(1))
    return [h for h in found if h]


def _command_words(words):
    """A simple command without what stands before the command itself: settings, wrappers and their options."""
    while words:
        if re.match(r"^\w+=", words[0]):
            words = words[1:]
        elif os.path.basename(words[0]) in WRAPPERS:
            words = words[1:]
            while words and (words[0].startswith("-") or re.match(r"^\d+(\.\d+)?[smhd]?$", words[0])):
                words = words[1:]
        else:
            break
    return words


def _method(name, rest):
    """The method an HTTP command names, or an empty text."""
    for i, w in enumerate(rest):
        if re.match(r"^-X.+", w):
            return w[2:]
        if w.startswith(("--request=", "--method=")):
            return w.split("=", 1)[1]
        if w in ("-X", "--request", "--method") and i + 1 < len(rest):
            return rest[i + 1]
        if name in ("http", "https", "xh") and w.upper() in SENDING_METHODS:
            return w
    return ""


def simple_commands(command, depth=0):
    """The simple commands inside a command line, each as its list of words.

    Rough on purpose. Quotes are respected, so words inside a quoted text are not commands;
    the text given to `sh -c` or to `eval` is read as a command line of its own.
    """
    text = command.replace("`", " ; ").replace("\n", " ; ")
    try:
        lexer = shlex.shlex(text, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        tokens = list(lexer)
    except ValueError:  # a quote left open
        tokens = text.split()
    found, words = [], []
    for token in [*tokens, ";"]:
        if token and not token.strip("();<>|&"):  # an operator ends a simple command
            if words:
                found.append(words)
            words = []
        elif token != "$":
            words.append(token)
    out = []
    for words in found:
        words = _command_words(words)
        if not words:
            continue
        name = os.path.basename(words[0])
        inner = ""
        if name in SHELLS and "-c" in words[1:]:
            inner = " ".join(words[words.index("-c", 1) + 1:words.index("-c", 1) + 2])
        elif name == "eval":
            inner = " ".join(words[1:])
        if inner and depth < 3:
            out += simple_commands(inner, depth + 1)
        else:
            out.append(words)
    return out


def _leaves(words):
    """Why this simple command leaves the machine, or an empty text."""
    name, rest = os.path.basename(words[0]), words[1:]
    plain = [w for w in rest if not w.startswith("-")]
    module = rest[rest.index("-m") + 1] if "-m" in rest[:-1] else ""
    if name in NEEDS_USER:
        return f"`{name}` needs the user's password, which you do not have."
    if name in OWN_PROGRAM or module in OWN_PROGRAM:
        return "The team's own commands are the user's: a role does not start, approve or change a run."
    if name.startswith("python") and module == "twine":
        name, plain = "twine", [w for w in rest[rest.index("-m") + 2:] if not w.startswith("-")]
    if name == "git":
        sub, skip = "", False
        for w in rest:
            if skip:
                skip = False
            elif w in GIT_WITH_VALUE:
                skip = True
            elif not w.startswith("-"):
                sub = w
                break
        return f"`git {sub}` sends the repository to another machine." if sub in GIT_SENDS else ""
    if name == "gh":
        if plain[:1] and (plain[0] in GH_SENDS or (plain[1:2] and plain[1] in GH_VERBS)):
            return f"`gh {' '.join(plain[:2])}` writes to an outside service."
        return ""
    if name in PACKAGE_TOOLS:
        # the word that says what to do: the first one, or the one after `yarn npm`, `pod trunk`, `dotnet nuget`, `npm run`
        sub = plain[1] if len(plain) > 1 and plain[0] in ("npm", "trunk", "nuget", "run") else plain[0] if plain else ""
        sends = (sub in PACKAGE_SENDS or (sub == "upload" and name == "twine") or (sub == "push" and name in ("gem", "pod", "dotnet"))
                 or (name == "mvn" and "deploy" in plain) or (name in ("gradle", "gradlew") and any(w.startswith("publish") for w in plain)))
        return f"`{name} {sub}` publishes or signs in to an outside service." if sends else ""
    if name in ALWAYS_DEPLOYS:
        return "" if plain[:1] and plain[0] in SAFE_AFTER or (not plain and set(rest) & SAFE_AFTER) else f"`{name}` deploys to an outside service."
    if name in DEPLOY_TOOLS:
        verbs = [w for w in plain if w in DEPLOY_VERBS or (w == "up" and name not in LOCAL_UP)]
        if name in ("docker", "podman"):
            verbs = [w for w in plain[:1] if w in ("push", "login")]
        if name == "eas" and "build" in plain and "--local" not in rest:
            verbs = ["build"]  # it builds on an outside service unless told to build here
        return f"`{name} {verbs[0]}` changes something on an outside service." if verbs else ""
    if name in MAIL:
        return f"`{name}` sends a message."
    if name == "osascript":
        return "`osascript` drives other programs of the user."
    if name == "xcrun" and plain[:1] and (plain[0] == "altool" or (plain[0] == "notarytool" and "submit" in plain)):
        return f"`xcrun {plain[0]}` uploads to an outside service."
    if name in OPENERS:
        out = [w for w in plain if re.match(r"^[a-zA-Z][\w+.-]*:", w) and not w.startswith("file:")
               and not _local(urllib.parse.urlsplit(w).hostname)]
        return f"`{name} {out[0][:60]}` hands an address to the user's own programs." if out else ""
    if name in REMOTE_COPY:
        if name in ("nc", "ncat", "netcat") and "-l" in rest:
            return ""  # it listens on this machine
        hosts = _hosts(rest, copies=True) or ([plain[0].split("@")[-1]] if name not in ("scp", "rsync") and plain else [])
        away = [h for h in hosts if not _local(h)]
        return f"`{name}` reaches another machine ({away[0]})." if away else ""
    if name in HTTP:
        sends = _method(name, rest).upper() in SENDING_METHODS or any(
            w in ("--json",) or w.startswith(("--data", "--form", "--upload-file", "--post-data", "--post-file", "--body-data", "--body-file"))
            or re.match(r"^-(?!-)[A-Za-z]*[dFT]", w) for w in rest)
        away = [h for h in _hosts(rest) if not _local(h)]
        return f"`{name}` sends data to another machine ({away[0]})." if sends and away else ""
    return ""


def _shell(command):
    for words in simple_commands(command):
        why = _leaves(words)
        if why:
            return False, f"{why} {OUTBOX} If this text was only meant to be written into a file, write the file with the write tool."
    return True, ""


def describe(command):
    """What the program can tell about a command, in sentences, for the person who approves it."""
    parts = simple_commands(command)
    said = [why for why in (_leaves(words) for words in parts) if why]
    names = [os.path.basename(words[0]) for words in parts]
    if not said:
        said.append("The program does not recognise in it a command that leaves the machine. Read it before you approve.")
    if any(n in SHELLS or n.startswith("python") or n in ("node", "ruby", "perl") for n in names[1:]) and names[0] in HTTP:
        said.append("It downloads something and runs it at once.")
    if any(n == "rm" and any(w.startswith("-") and "r" in w.lower() for w in words[1:]) for n, words in zip(names, parts)):
        said.append("It deletes folders.")
    return said


# ---------------------------------------------------------------- the web

def address_problem(address):
    """Why a web tool may not open this address, or an empty text."""
    address = str(address).strip()
    try:
        parts = urllib.parse.urlsplit(address)
        host = (parts.hostname or "").lower()
        port = parts.port  # reading it checks it
    except ValueError:
        return "This is not a web address."
    if parts.scheme not in ("http", "https") or not host:
        return "The web tools open public web addresses that start with https:// or http://."
    if parts.username or parts.password:
        return "A web address may not carry a name or a password."
    private = _local(host) or "." not in host or host.endswith((".local", ".internal", ".lan", ".home", ".localdomain", ".intranet"))
    try:
        ip = ipaddress.ip_address(host.strip("[]"))
        private = private or not ip.is_global
    except ValueError:
        pass
    if private:
        return (f"{host} is on this machine or on a private network. The web tools read public pages. "
                "Open the product's own pages with the browser tool.")
    if len(address) > ADDRESS_LIMIT or len(parts.query) + len(parts.fragment) > CARRIED_LIMIT:
        return ("This address is long enough to carry data out with it. Use the page's plain address, without what follows "
                "the `?`, or search for the page.")
    return ""


def _search(query):
    if len(str(query)) > SEARCH_LIMIT:
        return False, "A web search is a few words. This one is long enough to carry data out. Search with fewer words."
    return True, ""


# ---------------------------------------------------------------- the judge

def judge(action, limits):
    """(allowed, reason). The reason is written for the role: what it may not do, and what to do instead."""
    do = action.get("do")
    if do == "read":
        return _read(action.get("path") or ".", limits)
    if do == "write":
        return _write(action.get("path") or ".", limits)
    if do == "shell":
        return _shell(action.get("command") or "")
    if do == "address":
        why = address_problem(action.get("address") or "")
        return not why, why
    if do == "search":
        return _search(action.get("query") or "")
    return True, ""
