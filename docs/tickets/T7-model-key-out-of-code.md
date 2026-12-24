# T7: Keep the AI service key out of the code

## User story

As the Claims Operations Director, I want the AI key never saved in the code, so that nobody can run up a bill in Juniper Vale's name.

## Status

Update 18 Dec: all Week 1 work is merged to main in [#15](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/15). Re-checked box by box on 22 Dec 2026: 6 of 7 done. Done 23 Dec: 7 of 7 (`.env.example` checked).

Status on 9 Dec: In progress. The key file is kept out of the code and a check blocks any save that contains a key (done). A guard that stops the coding assistant from ever reading the key is being tested.

Pull requests:

- [PR #1](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/1): secret scanning before every save (merged)
- [PR #8](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/8): these tickets (replaces PR #4)

## Background

Dana asked that the key for the AI service never ends up in the code. Anyone who gets hold of it
can run up a bill in Juniper Vale's name, and once it's in the code's history it's very hard to
get back out.

## Done when

- [x] The key lives only in a private settings file on the machine that runs the desk, and that
      file is never saved into the code. (.gitignore ignores .env; README says the app never reads it by itself)
- [x] An example settings file lists the setting's name with no value, so others know what to
      set. (`.env.example`: every setting the code reads, names only, all values blank; checked
      23 Dec, and the six AI and search settings that were missing were added)
- [x] The key isn't written in any code, test, log line, error message or page. (gitleaks finds nothing on this branch's history; error text is redacted in app/modernization/llm_client.py)
- [x] An automatic check runs before every save to the code history and blocks anything that
      looks like a key. Turning it on is one step, written in the README, that each developer
      runs once. A developer can deliberately skip the check, which is why we also scan the
      whole history once. (pre-commit is in the dev group in pyproject.toml and uv.lock; README "Tests and checks" has the one-time `uv run pre-commit install` step; the gitleaks hook is in .pre-commit-config.yaml)
- [x] We've proved the check works: a save with a fake key in it gets blocked. (22 Dec 2026: in a throwaway repo with this .pre-commit-config.yaml and `pre-commit install`, committing a file with a made-up AWS access key and secret was refused: gitleaks reported "leaks found: 2" (rules aws-access-token and generic-api-key) and no commit was made; only the setup commit was in the log)
- [x] We've scanned the existing code history once and it's clean. (gitleaks scan on 22 Dec: this branch's history is clean; the only hits are the fake test keys on a throwaway branch)
- [x] If the key is missing or wrong, the desk still starts and works. Supervisors see the
      "AI summary unavailable" message from T5, not a crash. (tests/test_claim_summary.py, missing-key test)

## Not in this ticket

Moving the key into a proper secrets manager. That comes with production hosting.

## Pointers

The private file is `.env`; the example is `.env.example`. Both the `.gitignore` rule for `.env`
and the gitleaks pre-commit config arrive with
[pull request #1](https://github.com/fde-program/AF-fde-pc-insurance-modernization/pull/1), which
targets the `dev` branch and is waiting for review. Until its changes reach the branch you work
from, don't create `.env` there without first adding it to `.git/info/exclude`, and run
gitleaks by hand. Document `pre-commit install` in the README, and add `pre-commit` to the dev
dependencies. A local hook can be skipped with `--no-verify`, so the one-off history scan and the
done checklist still matter. Never open or print `.env` itself.
