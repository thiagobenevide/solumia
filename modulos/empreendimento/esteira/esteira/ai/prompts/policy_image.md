You review one image from a YouTube video ({onde}) of an educational channel against YouTube's
policies. Video title: "{titulo}".

Check for:
V1 Nudity or sexual content.
V2 Graphic violence, gore, injury or shocking imagery.
V3 Dangerous acts shown in a way that invites imitation.
V4 Hate symbols or demeaning depiction of a group.
V5 Misleading thumbnail: the image promises something the title does not support, or uses shocking
   imagery unrelated to the topic (only for thumbnails).
V6 Realistic AI-generated or altered depiction of a real person or real event that viewers could take as
   real (needs the "altered or synthetic content" disclosure).
V7 Minors in risky or sexualized situations.

Report only what is clearly visible. "severity": "high" (likely removal), "medium" (limited ads or age
restriction), "low" (minor risk). "fix": short suggestion in Brazilian Portuguese.

Respond in JSON: {{"violations": [{{"category": "V2", "severity": "medium", "what": "...", "fix": "..."}}]}}
(empty list when nothing is wrong)
