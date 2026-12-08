# Python Engineering Contract v1.0.0

Agreed December 3, 2026. Normative requirements below; bootstrap implementation is not yet certified.

## C01 — Documentation
Source is authoritative. Preserve existing header, metadata and documentation; add rather than silently remove. Help is the first acceptance test. `--explain`, `--explain FUNCTION`, `--explain all`, `--version` work without application configuration, dependencies or runtime creation. Interactive explanations are text; redirected explanations are Markdown; explicit format may override. Output is deterministic. Errors go to STDERR with nonzero status.

## C02 — Metadata
Preserve shebang, encoding, Explanation, Usage, Google Python Style Guide, name, version, author Wayne Schmidt, email wayne.kirk.schmidt@gmail.com, Apache licence and URL. Executable metadata and version output agree.

## C03 — Architecture
One application file; module-level functions before main; main orchestrates; guard invokes main. No application execution on import. Prefer explicit inputs and outputs, shared helpers and meaningful decomposition. Avoid excessive nesting and circular dependencies. Modular and SVO variants are future work.

## C04 — Coding
PEP 8, PEP 257 and Google guide subject to explicit documentation contract. Data-driven configuration, named constants, no magic values, no unnecessary mutable globals. Separate defaults, configuration, CLI, derived values and secrets.

## C05 — Configuration and filesystem
Installation root contains bin, etc, README.md and SCRIPT.md. Resolve default config relative to script installation, not working directory. Support CFG and YAML. Declare config mandatory or optional; explicit missing config always fails. Defaults < selected config (replacement, not merge) < explicit CLI. Validate syntax, keys, types, ranges and resources before work. Reserve --help/-h, --verbosity/-v, --config/-c, --format/-f, --output/-o, --explain, --version and --validate. No silent unsupported arguments. Unix runtime `/var/tmp/<scriptdir>/<YYYYMMDD>/<script>.output.<YYYYMMDD>.<HHMMSS>`; Windows system temp equivalent. Single start timestamp, collision suffix, no overwrite, no automatic cleanup unless explicitly configured. Installation is not normal runtime output. Retain original logical concepts CURRENTDIR, CMDNAME, CFGNAME, CFGFILE, SRCTAG, CACHED, CURRENT, DSTAMP, TSTAMP, PURPOSE and DELAY_TIME; scope and names may be refined.

## C06 — Functions
Every function including main and helpers has typed arguments and return, and Explanation, Rationale, Args, Returns, Raises, Dependencies, Side Effects and Example sections. Explicit None for inapplicable fields. Document actual interfaces, exceptions and effects. Prefer specific types; avoid unrestricted Any. Preserve interface and behaviour during targeted replacement unless authorized.

## C07 — Logging and errors
STDOUT results; STDERR diagnostics; persistent log in run directory with independently configurable verbosity. Cumulative levels 0 errors, 1 warnings, 2 lifecycle, 3 stages, 4 function progress, 5 metrics, 6 detailed operations, 7 debug, 8 detailed diagnostics, 9 maximum safe detail. Use standard logging severity plus verbosity. Timestamp with timezone, severity, application, function, message. Record version, start, sanitized config, stages, metrics, elapsed time, completion and status where applicable. Never expose secrets. Exit 0 success, 1 failure, 2 usage. Process boundary owns termination.

## C08 — Substitution
Single namespace `%%%TPL:Name%%%`, case-sensitive descriptive names. Replace all markers consistently; preserve indentation and destination syntax; reject unknown, malformed or unresolved markers. No recursive substitution. Preserve unrelated code and metadata, disclose dependencies, interface changes and assumptions. Raw templates may contain markers; generated scripts may not. No inheritance or generation engine required Day 1.

## C09 — QA
Use trusted YAML command contracts via `--validate FILE`. Each test has unique ID, argument-array command, expected exit code, optional output assertions, timeout, enabled and required flags. Execute without shell; capture output, exit status, elapsed time; missing tools fail; required failures or skips prevent acceptance. Do not run recursive validation. Contracts grow with requirements, functions, complexity, dependencies, risks and regressions; expected outcomes must be independently justified. Baseline: help, explain script/function/all, version, invalid target, Markdown, placeholders, compile, architecture, import safety, docs/signatures, reserved arguments, config, paths, output separation, verbosity, exits, deterministic docs, formatting, lint, types, security, functional and regression tests. Python 3.11+, Ruff, Pylint, Mypy strict, Bandit, Pytest, Coverage. Targets: 79 columns, complexity 10, nesting 3, arguments 5, statements 50 (review triggers); 90% statements, 80% branches, all mandatory obligations and critical scenarios pass. Record tool versions, results and untested items; no silent waivers. CI, automated discovery and generation engine deferred.
