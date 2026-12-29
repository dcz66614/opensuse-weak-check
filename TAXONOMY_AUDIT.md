# Taxonomy audit (census dead atoms, unsatisfiable entries)

plain-name 1,499 · namespace 8,341 · file-path 43 ·
paren-capability 75 · soname 1. Namespace mass is libzypp Supplements
modalias(...)/packageand(...) solver-native triggers, excluded from
genuine. Genuine counts only dead plain names (733/15,746 census,
4/36 pilot, 7/240 main), a lower bound: file/capability/soname dead
atoms are F but not genuine because primary metadata does not
enumerate every file/capability. The single dead soname is
libyaml-cpp.so.0.8()(64bit) (kailee Recommends); r1 tokenizer keeps
`(64bit)` attached so it no longer leaks a plain `64bit` atom.
Entry unsat: Recommends 1,023/8,983; Suggests 543/8,563;
Enhances 253/733; Supplements 8,136/14,387 (namespace-inflated).
Conditional rot (satisfiable if/unless/else entries with dead plain
triggered target): 4 census declarants, 5 atoms
(appmenu-gtk2-module, appmenu-gtk3-module,
libcontainers-policy-openSUSE, python314-backports.zstd,
system-group-trusted), 0 in pilot/main; none in Packman.
External audit: 16/1,202 distinct genuine dead atoms in Packman,
14/733 declarants fully explained, sensitivity 719/15,746.
Examples in summary.json; audit in EXTERNAL_AUDIT.json.

Census: F 1,173/15,746, genuine 733/15,746, strict 692/15,746.
