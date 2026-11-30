## Correction to my last comment: the packaging speculation was wrong

I wrote that the two pre-existing failures "mean the wheel's declared dependencies are incomplete if the
console script is expected to work after a plain install." That is false, and I should not have left it in.

Flask **is** declared:

```toml
dependencies = [
    "PyYAML>=6.0",
    "jsonschema>=4.19.0",
    "Flask>=3.0",
    ...
]
[project.scripts]
polaris-harness = "polaris_harness.cli:main"
```

The real cause is a stale user-level install shadowing the venv on this machine:

```
$ ./.venv/bin/python -c "import flask; print(flask.__version__)"
3.1.3                                    # the venv has Flask

$ ./.venv/bin/python -c "import shutil; print(shutil.which('polaris-harness'))"
/home/ian/.local/bin/polaris-harness     # NOT ./.venv/bin — a ~/.local --user install

$ head -1 /home/ian/.local/bin/polaris-harness
#!/usr/bin/python3                       # system interpreter, which has no Flask
```

The tests call `subprocess.run(["polaris-harness", "--help"])`, which resolves through `PATH` to that
September-dated `~/.local` install running under `/usr/bin/python3`. So the failure is local environment
drift on my machine, not a defect in the package and not something the branch affects. Nothing further is
needed here; the two failures should pass on a clean checkout where the venv's own `bin` precedes
`~/.local/bin` on `PATH`. I have not verified that on a clean environment, so I am stating the mechanism I
observed rather than asserting the tests pass elsewhere.
