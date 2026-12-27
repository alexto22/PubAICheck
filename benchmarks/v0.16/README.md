# Community comparisons for v0.16

Every tool in the [active comparison](community.csv) needs at least one measured result in A. Comparisons outside A are optional. NoFake replaces statcheck in the active roster. The [archived results](../v0.13/README.md) still include statcheck's 8/8 on D17. The Audit Science and PubBug scores cover a different set of eligible targets from the new NoFake score, so these rows cannot rank the tools.

## Western blot development replay

The v0.16 scanner found 5/10 pairs (50%) and v0.15 found 3/10 (30%). Both runs used the same 14 unmarked figures. One pair per correction counted. Each reported region had to cover at least half of its reference strip, with at least a quarter of the reported area inside that strip. We checked both locations visually. The new search reached a limit on four of the ten papers.

### AI-assisted review of the same ten papers

Both workflows used Codex and the same 14 unmarked figures. With up to five pairs shortlisted per paper, **PubAICheck v0.15 with Codex located 8/10 pairs (80%)** and **NoFake with Codex located 6/10 (60%)**. Three of the eight PubAICheck matches were tentative leads. The score counts correct locations, regardless of confidence.

The PubAICheck reviewer did not see the notices before recording predictions. The NoFake reviewer had already seen them and wrote an OpenCV script following NoFake’s guidance. These differences limit comparison. The AI-assisted result belongs to v0.15. The v0.16 replay above used the scanner alone.

## A1 image subset

[Results on six pairs](image-subset.csv) from the first three retractions in case ID order with verified main-figure targets. Each method received the same five full figures. This exposed replay uses the existing A1 rule. A hit must locate both regions with the reported relationship. Multiple matches receive one credit. The results do not replace the 25-pair A1 score.

PubAICheck used its scanner without AI assistance. For [NoFake v0.1.2](https://github.com/LagouSage/NoFake/tree/8b16d823d00d1d2a0130602b74bf0444f703d7e1), Codex identified the image grids and implemented a separate OpenCV comparison following the workflow. The reviewer had prior knowledge of the cases. The script compared internal texture, reflections and changes in scale. It retained up to five proposals per paper and was specific to these figures. NoFake does not ship this script.

The two methods shared one hit. PubAICheck alone located three pairs. NoFake alone found the two pairs from the second paper. These tests measure retrieval of known image pairs. They cannot establish specificity or intent.
