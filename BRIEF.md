# P196 brief — openSUSE weak-dependency dead names

Mechanism: libzypp weak deps never fail installation when the target
name no longer exists; renamed/removed targets silently stop firing.
Distinct from P195 Fedora Enhances/Supplements NO-GO (2/36): P196 is a
fresh preregistered pilot widened to all four weak fields on openSUSE.

Frozen frame: Tumbleweed 20261227 oss+non-oss primary metadata
(SHA256 in RESULTS.md), universe 599,458 names+Provides, eligible
15,746 declarants. Estimand per PROTOCOL.md (rich-dep aware,
versions ignored; genuine = dead plain name only).

Pilot genuine-F 4/36 (Wilson 4.4-25.3%), gate >=3/36 GO.
Main240 genuine-F 7/240 (2.9%, Wilson 1.4-5.9%).
Census genuine 733/15,746 (4.7%), strict 692/15,746, F 1,173/15,746.
Namespace dead atoms (8,341, modalias/packageand Supplements) are
solver-native and excluded from genuine by design; never quote raw F
without that exclusion. Hard plain-name dead census 2/15,746.
Conditional rot (dead plain target in triggered if/unless/else
branch): 4/15,746 census, 0 pilot/main, reported separately.
Packman audit: 14/733 genuine declarants fully explained;
sensitivity 719/15,746 (4.6%). See RESULTS.md/EXTERNAL_AUDIT.json.
