# P196 preregistration — openSUSE weak-dependency dead names

Registered: 2026-12-29T14:57Z, before downloading or inspecting any openSUSE
metadata counts. Free models only, no Codex.

## Why / distinctness
P195 (Fedora Enhances/Supplements only) was honest NO-GO 2/36 and explicitly
said openSUSE could only be a separate fresh pre-registered pilot. P196 is
that pilot, widened to all four libzypp weak fields. Mechanism: weak deps
(Recommends/Suggests forward; Enhances/Supplements reverse) never fail
installation when their target name no longer exists, so renamed/removed
targets silently stop firing. User pain: recommended companion packages /
supplements quietly never arrive after renames.

## Frame (frozen)
openSUSE Tumbleweed official binary repos, snapshot at download:
- https://download.opensuse.org/tumbleweed/repo/oss/repodata/repomd.xml
- https://download.opensuse.org/tumbleweed/repo/non-oss/repodata/repomd.xml
primary metadata from each, SHA256 recorded in RESULTS/summary.
Resolution universe = all binary package names + all Provides from BOTH
repos (the default-enabled official set), excluding src/nosrc packages.
Eligible declarants = binary packages (arch != src/nosrc) with at least one
entry in rpm:recommends / suggests / enhances / supplements, deduplicated
by (name, arch) keeping the entry set of the highest EVR string.
Pool check: if eligible < 276, pilot still runs but main240 is infeasible
and that is reported, not frame-shopped.

## Estimand
Entry unsatisfiable if no assignment with dead atoms = false satisfies the
rich-dependency expression against the universe (and/with = AND, or/else =
OR, without = AND NOT, not = NOT, if approximated as AND — conservative
toward satisfiable). Version constraints ignored for existence.
- F declarant: >=1 unsatisfiable weak entry.
- Genuine-F: >=1 unsatisfiable entry whose dead atom is a plain package
  name (no '/', no '(', no ':' namespace, not a soname). File-path,
  capability, namespace and soname dead atoms are F but not genuine,
  because primary metadata does not enumerate every file/capability.
- Genuine-strict: genuine dead plain atom in a direct (non-rich) entry.

## Sampling / gate
Eligible sorted by SHA256("P196|name|arch"); pilot = first 36.
Gate: genuine-F >= 3/36 => GO to main240 (next 240, disjoint).
Below gate => honest NO-GO, no main, no frame-shopping.
Census over full eligible frame is exploratory context only, reported
either way, never used to rescue a failed pilot.

## Controls / taxonomy / context
>=12 synthetic evaluator controls: live/dead plain, AND-dead, OR-masked,
without-dead, nested rich, arch capability, file path, namespace,
soname, if/else, with. All must pass before pilot numbers count.
Taxonomy of dead atoms (census): plain-name / file-path / paren-capability /
namespace / soname / other, plus per-field unsat entry counts.
Context: hard rpm:requires unsatisfiable rate on pilot + eligible census
(excluding rpmlib(...)), same evaluator.
Wilson 95% intervals for pilot/main proportions.
