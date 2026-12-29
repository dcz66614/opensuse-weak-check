# Taxonomy audit (census dead atoms, unsatisfiable entries)

Atoms/declarants: plain-name 1,499/733 · modalias 8,015/121 ·
packageand 263/240 · namespace 80/49 · paren-capability 58/54 ·
file-path 43/22 · soname 1/1. Modalias (hardware-match Supplements
triggers) and packageand (conjunction triggers) are solver-native
and excluded from genuine; the remaining namespace atoms (80:
perl(...), rubygem(...), autoyast(...)) are ordinary capability
namespaces, not triggers. Genuine counts only dead plain names
(733/15,746 census, 4/36 pilot, 7/240 main), a lower bound:
file/capability/soname dead atoms are F but not genuine because
primary metadata does not enumerate every file/capability. The
single dead soname is libyaml-cpp.so.0.8()(64bit) (kailee
Recommends); the tokenizer keeps `(64bit)` attached so it no longer
leaks a plain `64bit` atom.
Per-field genuine declarants: Recommends 408/3,144 (13.0%),
Suggests 291/6,204 (4.7%), Enhances 3/468 (0.6%),
Supplements 54/6,565 (0.8%). Entry unsat: Recommends 1,023/8,983;
Suggests 543/8,563; Enhances 253/733; Supplements 8,136/14,387
(modalias/packageand-inflated).
Rot framing: a dead plain name is not automatically unintentional
rot. Categories seen: renamed/removed (python313-cupy,
texlive-collection-genericrecommended x87 declarants),
versioned-name (FlightGear-docs-2024.1.7), legacy/binary name
(kinit; pilot still 3/36 without it), external-repo (Packman
fully explains 14/733), other-product (openSUSE-repos-Aeon/Kalpa),
conditional/version-gated (below), hardware-triggered masked
(suse-prime modalias + nvidia_driver version marker; 1 of 733
genuine declarants has no single pivotal dead plain atom).
Conditional rot (satisfiable if/unless/else entries with dead plain
triggered target, masked OR alternatives excluded): 4 census
declarants, 5 atoms (appmenu-gtk2-module, appmenu-gtk3-module,
libcontainers-policy-openSUSE, python314-backports.zstd,
system-group-trusted), 0 in pilot/main; none in Packman. Two are
product/version-gated and may not fire on this snapshot
(patterns-base-base Leap/product, python314-urllib3
python314-base < 3.14 vs frame 3.14.11): 4 is an upper bound.
Hard plain-name dead: 2/15,746, both the intentional sentinel
`this-is-only-for-build-envs` (gettext-tools-mini, systemd-mini);
apparent hard rot 0.
External audit: 16/1,202 distinct genuine dead atoms in Packman,
14/733 declarants fully explained, sensitivity 719/15,746.
Examples in summary.json; audit in EXTERNAL_AUDIT.json.

Census: F 1,173/15,746, genuine 733/15,746, strict 692/15,746.
