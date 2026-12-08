# T7: Keep the model key out of the code

Dana asked that the key for the AI service never ends up in the code. Anyone who gets hold of it
can run up a bill in Juniper Vale's name, and once it's in the repository's history it's very hard
to get back out.

## Done when

- [ ] The key lives only in a `.env` file on the machine that runs the desk. `.env` is listed in
      `.gitignore`, so git never picks it up.
- [ ] `.env.example` lists the variable name with no value, so others know what to set.
- [ ] The code reads the key from the environment. It isn't written in any code, test, config
      file, log line, error message or page.
- [ ] A gitleaks check runs before every commit and blocks any commit that contains a key.
- [ ] We've proved the check works: a commit with a fake key in it gets blocked.
- [ ] We've scanned the existing history once and it's clean.
- [ ] If the key is missing or wrong, the desk still starts and works. Supervisors see the
      "AI summary unavailable" message from T5, not a crash.

## Not in this ticket

Moving the key into a proper secrets manager. That comes with production hosting.

## Pointers

The gitleaks pre-commit config and the `.env` rules are in PR #1 and reach `main` once it's
merged. Until then, branches made from `main` don't have the check, so run it by hand. Never
open or print `.env` itself; check the variable name against `.env.example`.
