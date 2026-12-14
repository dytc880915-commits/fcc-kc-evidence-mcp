# Why this reader exists

In certification research, a question about one identifier can refer to the current record, its applications or the regulator's decision. Counting the first two as decisions gives a precise but misleading answer. The public reader exposes the evidence and labels what cannot be inferred.

## Context from a related hosted service

The maintainer also operates **H-INNO FCC/KC Insight**, a separate ChatGPT plugin. From 16 November through 13 December 2026 (28 calendar days, Korea Standard Time), the hosted service recorded **158 query and analysis tool calls** across **11 days** and **13 distinct tools** on its platform-user channel.

| Hosted service task | Calls | Relevant behavior in the standalone reader |
| --- | ---: | --- |
| Certification search | 35 | Search by source, date range and exact manufacturer |
| Public-evidence lookup | 33 | Match a stored FCC application identifier to a Form 731 link |
| Certification history | 22 | Separate linked applications from the current record; not a full timeline |
| Other queries and analyses | 68 | Includes functionality outside this repository |

These figures describe the use case that motivated the public reader, **not usage of this repository**. The hosted service and this three-tool package have different interfaces. Calling the service does not indicate a download of the code.

Method: count server-side tool calls classified as platform-user traffic, excluding local probes, protocol traffic, status checks and report operations. Maintainer-initiated calls from the platform may remain. A conversation can invoke several tools. No estimate of human users, installations, unique questions, accuracy or independent adoption is inferred. No account-level logs are published.

For a reproducible example of the underlying problem, run `python demo.py`. The synthetic regression cases in [the reader tests](tests/test_extension_data.py) exercise application identity, incomplete coverage, and snapshot replacement.
