# Path standard

**English** · [한국어](../../../common/standards/path_standard.md)

The path rule referenced in `AGENTS.md` §5.6 is defined here, including its
allowed forms, exceptions, and checks.

A checkout can move. For anything inside the repository, determine the root at
run time and construct paths relative to it. When adding a path, check that it
will still point to the same file after moving the checkout. Use a form from §1
or explain which exception in §2 applies.

## 1. Recommended forms

Different file types resolve paths from different locations.

| Environment or file type | Form | Base |
|---|---|---|
| Python | `PROJECT_ROOT = next(p for p in Path(__file__).resolve().parents if (p / ".git").exists())` | The script file |
| Bash | `ROOT="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"` | The script file |
| Example commands in documentation | Start with `cd "$(git rev-parse --show-toplevel)"` and use paths relative to the result | Repository root |
| Markdown links | Relative links such as `../../` | The Markdown file itself |
| Compose bind mount source | Relative path, checked by `check_compose_bind_paths.py` | The Compose file itself |
| Resources under the home directory but outside the checkout | `Path.home()` or `~` | Home directory |

Markdown links and Compose bind mount sources resolve relative to their own
files, not to the repository root. Update the number of `../` components when
you move a document.

## 2. Three exceptions that allow absolute paths

1. **A launcher requires an absolute path.** If a launcher such as crontab
   cannot resolve a relative path, prepend the root reported by
   `git rev-parse --show-toplevel` rather than hard-coding the checkout location.
2. **An external host resource is outside the home directory.** This applies to
   a mount point or another user's path that cannot be expressed with `~`.
3. **A historical record quotes what happened.** Preserve error messages,
   commands used during a measurement, and original comments exactly. Updating
   a quoted path to today's name would misstate what existed at the time.

For each exception, declare its reason category in the exemption list at the top
of the checker. An undeclared absolute path is still a defect.

Publication identifiers such as IRIs, DOIs, and `rdfs:seeAlso` values identify
resources independently of their location. Keep them unchanged rather than
treating them as relative filesystem paths. Likewise, preserve native-agent
identifiers recorded with the agent's role and references in execution records.
If the same string is used as a file location, working directory, or command
argument, apply the path rules.

## 3. Checks

`scripts/common/data-integrity/check_absolute_paths.py` enforces this standard.

- Declare exemptions in the checker and name the applicable category from §2.
- A single undeclared absolute path under a home directory produces exit code 1.
- `run_all_integrity_checks.py` includes this check for cleanup and reload work.

A growing list of exemptions may indicate that several paths need a shared
convention, rather than separate exceptions.
