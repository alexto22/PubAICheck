# Nine independent reporting references

I looked for examples that a reader or a tool developer could inspect. These sources serve different purposes. GitHub stars, use by a publisher and a vendor’s user count do not measure report quality. No papers were sent to these services.

| Tool | Public material | Writing choice to try | What to leave out |
|---|---|---|---|
| [NoFake](https://github.com/LagouSage/NoFake/blob/8b16d823d00d1d2a0130602b74bf0444f703d7e1/调查流程/PubPeer/评论与上传.md#L36-L70) | Bilingual guide and three fictional examples | Point to a detail the reader can find, then explain its effect | Routine questions to authors |
| [Proofig AI](https://www.proofig.com/help/proofig-ai/report-page-overview/) | Illustrated demo report guide | State scope and give readers a way to locate findings | Counts of software alerts as a verdict |
| [SciScore](https://www.sciscore.com/media/core_report.pdf) | Six-page report, especially the sentence and resource tables on pp. 3–5 | Distinguish missing reporting from an experiment never being done | One overall score |
| [Sakana AI Scientist](https://github.com/SakanaAI/AI-Scientist/blob/main/ai_scientist/perform_review.py) | Review prompt and [DualDiff example report](https://github.com/SakanaAI/AI-Scientist/blob/main/example_papers/dual_expert_denoiser/review.txt) | Identify what would change the assessment | A recommendation to accept or reject a paper |
| [Imagetwin](https://imagetwin.ai/image-manipulation-detection/) | Visual evidence workflow and [indexed manual](https://staging1.imagetwin.ai/docs/manual) on per-finding comments | Name visible landmarks beside a panel | Implying every highlighted feature is a problem |
| [Scite](https://scite.ai/features) | Reference Check and Smart Citations feature descriptions | Separate direct conflict from evidence that simply cannot answer a question | Using citation counts as proof |
| [statcheck](https://statcheck.io/) | Statistical tool instructions with worked examples | Compare the reported result with a recalculation and explain alternative tests | Inferring which test an author used from stars alone |
| [Paperpal PeerPilot](https://preflight.paperpal.com/PeerPilot-Sample-File.pdf) | 18-page sample with overview, section-level observations and recommendations on pp. 3–5 | Separate the affected claim from the next edit | Invented confidence grades or a composite score |
| [Together AI](https://github.com/togethercomputer/reviewing-agents/blob/main/config.yaml) | Correctness prompt and [structured response](https://github.com/togethercomputer/reviewing-agents/blob/main/src/reviewing_agents/modules/correctness.py) | Check plausible alternatives before calling an error | Discarding important unresolved questions |

Popularity context when checked via GitHub API: [Sakana AI Scientist](https://github.com/SakanaAI/AI-Scientist) had 15,203 stars and [NoFake](https://github.com/LagouSage/NoFake) had 313. [Imagetwin](https://imagetwin.ai/) reports use across 17 American Society for Microbiology journals. The list includes established services and specialist tools. Statcheck is a rule-based comparator. The writing choices above are my adaptations. The examples range from public reports and demonstration text to prompts and feature documentation. They are not nine completed audits.
