# P196 brief — openSUSE weak-dependency dead names

Mechanism: libzypp weak deps never fail installation when the target
name no longer exists; renamed/removed targets silently stop firing.
Distinct from P195 Fedora Enhances/Supplements NO-GO (2/36): P196 is a
fresh preregistered pilot widened to all four weak fields on openSUSE.
"Genuine" = dead plain name vs default repos: an upper bound on
unintentional rot (external-repo, other-product, versioned-name and
legacy-name cases included; sensitivities in RESULTS.md).

Frozen frame: Tumbleweed 20261227 oss+non-oss primary metadata
(SHA256 in RESULTS.md), universe 599,458 names+Provides, eligible
15,746 declarants. Estimand per PROTOCOL.md (rich-dep aware,
versions ignored; genuine = dead plain name only).

Pilot genuine-F 4/36 (Wilson 4.4-25.3%; 3/36 excluding the contested
kinit legacy-name case, still at gate), gate >=3/36 GO.
Main240 genuine-F 7/240 (2.9%, Wilson 1.4-5.9%). Wilson intervals
ignore declarant clustering on shared dead atoms (census top atom
x87 declarants), so they understate generalisation uncertainty.
Census genuine 733/15,746 (4.7%), strict 692/15,746, F 1,173/15,746.
Per-field genuine declarants: Recommends 408/3,144 (13.0%),
Suggests 291/6,204 (4.7%), Enhances 3/468, Supplements 54/6,565 —
rot is a forward-field phenomenon.
Modalias (8,015 atoms/121 declarants) and packageand (263/240)
Supplements triggers are solver-native and excluded from genuine by
design; never quote raw F without that exclusion. Remaining
namespace atoms are 80 ordinary capability namespaces.
Hard plain-name dead census 2/15,746, both the intentional
`this-is-only-for-build-envs` sentinel (apparent hard rot 0).
Conditional rot (dead plain target in triggered if/unless/else
branch, masked alternatives excluded): 4/15,746 census upper bound
(2 product/version-gated), 0 pilot/main, reported separately.
Packman audit: 14/733 genuine declarants fully explained;
sensitivity 719/15,746 (4.6%). See RESULTS.md/EXTERNAL_AUDIT.json.
