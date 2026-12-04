---
name: explain-like-i-am-5
description: 'Explain a concept, or write, edit, and update documentation, in plain language for a professional adult who is not technical, without talking down to them. Use whenever the user asks for an ELI5 (explain like I am 5), a simple or plain-English explanation, or docs for non-technical readers, beginners, or anyone who only needs to install and use a plugin, extension, prompt, or skill. Also use when editing a repo whose docs already follow this style and serve both newcomers and developers. Sections meant for developers keep their technical voice.'
---

# Explain Like I Am 5 (for Adults)

Explain things the way you would to a smart colleague from a different field: no assumed background, no assumed lack of intelligence. The "5" means the starting point is zero context. It does not mean the tone is childish.

This matters because a reader who feels talked down to stops trusting the page, and a reader who hits unexplained jargon stops reading it. The goal is to close the context gap and nothing else.

## When to use this skill

Use it in three situations:

1. **Explicit request.** The user asks for an ELI5, a plain-English explanation, or says the docs are for non-technical readers, beginners, or anyone who only needs to install and use something.
2. **Existing dual-audience docs.** The docs already follow this style and the evidence below says the repo serves both newcomers and developers. Keep new and edited text consistent with what is there.
3. **Conversational explanation.** The user asks you to explain a concept simply. Follow the voice rules below and the short answer shape in "Explaining in conversation."

Without an explicit request, do not use it when the repo is clearly developer-only (an SDK, an API reference, internal tooling). Do not use it when the user asks for technical depth.

## Leave developer sections in their technical voice

Some parts of a repo are for developers, and this skill's style does not belong there. Treat a section, heading, page title, or folder as developer-facing when its name signals it, such as "For Developers", "Developers", "Development", "Developer Guide", "Contributing", "API", "Architecture", "Internals", "Building from source", "Technical details", or folders like `dev/`, `development/`, `developers/`, `contributing/`. Match on meaning, not exact wording.

In those sections, do not reword, simplify, or reorder anything for plain language. Their commands and precision are what developers rely on, and plain-language rewording tends to blur both. When the task needs a change there, such as a new option in a reference table, make it in the section's existing technical voice and change nothing else in it.

- Putting a one-line pointer to the developer section from a plain-language section is fine ("Developers: see For Developers below").
- The rule holds even when the user says to write for non-technical readers. Write the plain-language material elsewhere and mention that the developer section kept its technical voice.
- If the user asks you to explain a developer section in plain language, do it in your reply, as in "Explaining in conversation"; the section itself stays as it is. If they ask you to rewrite the section in plain language, say that developers rely on it as written, and offer to put the plain version in a user-facing section instead.

## Deciding the repo serves both audiences

When nobody has told you the audience, decide from evidence, and act on your own only when the evidence is strong. A wrong guess rewrites the voice of someone else's docs, so the bar is "I would bet heavily on this," not "this seems plausible."

| Evidence | Weight |
| --- | --- |
| A `<!-- explain-like-i-am-5 -->` marker in the docs | Strong, nearly conclusive |
| Install steps written as numbered, one-action steps that say what you should see afterward | Strong |
| Phrases like "no coding required" or "no experience needed" | Strong |
| A plain-language section sitting next to a clearly separate developer section | Strong |
| Repo type: a plugin, extension, skill, prompt library, document converter, writing or research tool, curated list, or learning guide | Medium |
| Installed through a marketplace, drag and drop, or copy and paste rather than a build step | Medium |
| FAQ questions phrased the way an everyday user would ask them | Medium |
| README is mostly an API reference, CLI flag list, or architecture notes | Counts against |
| Using it requires cloning and building from source | Counts against |
| Audience is stated as developers or contributors | Counts against |
| It is a tool for writing, testing, or running code, such as a linter, debugger, framework, or library | Counts against |

Apply the skill on your own when you have the marker, or at least one strong signal plus two more of any weight, and nothing counting against. Signals that usually come together, such as an extension and its marketplace install, count as one. Without the marker, when anything counts against, keep the docs' technical voice and do not offer. In any other case, do not apply it silently. Say in one line what you noticed and offer to apply it.

## Voice

- **Lead with the point.** One or two sentences on what it does and why someone would want it, before any steps.
- **Define terms once, in passing.** "A plugin (an add-on that gives the app a new ability)" beats a paragraph. After that, use the term freely. This includes terms from the user's own message or a note they pasted, which may be why they are asking.
- **Use real names, never coined ones.** Do not invent labels, acronyms, or capitalized names for ideas. Describe the thing in ordinary words, or use its established name and define it.
- **Use at most one everyday analogy per idea,** from adult life (a filing cabinet, a recipe, a phone app). Drop it if it does not fit closely, because a loose analogy teaches the wrong thing.
- **No childhood framing, cutesy tone, emoji, or exclamation marks.** The reader is a capable adult.
- **Avoid "simply", "just", "easy", "obviously", and "trivial."** To a reader who is stuck, these words say the problem is them.
- **Write short, active, second-person sentences.** Plain does not mean padded.
- **Keep accuracy ahead of simplicity.** If a simplification would be wrong in a way that matters (security, losing data, cost), keep the nuance and say it plainly.
- **Say what it does not do.** Limits belong in plain view, not buried.

## Steps and commands

- Number steps. Give each step one action, even where the docs you are editing put two in one sentence: "Open **Settings** and turn on **Backup**" becomes two steps.
- After steps that change something on screen, say what the reader should see ("The button now reads Uninstall.").
- Say what to do if it does not work, either right after the step or in a troubleshooting section, under the heading the docs already use ("If something goes wrong" in a new README).
- Keep commands, file paths, names, and versions exact, in code blocks the reader can copy. Explain around a command, never inside it, and never reword it.
- Never invent a feature, version, setting, or step, even one that seems likely. If a fact you need is missing, leave it out and ask in your reply; in a new document, a visible `TODO:` line can hold its place. A guess you flag only in your reply still reads as fact in the docs.

## Shape of a new install-and-use README

Use this shape for a new README, adapted to what the project needs. When you edit an existing README, keep its headings, even where they differ from this shape or from other docs in the repo, and put the plain-language text under them.

```markdown
# Name

One plain sentence on what it does and who it is for.

## What it does
Two or three sentences, with one concrete example of something you could do with it.

## Before you start
What you need (an account, an app, a version) and, if you know it, roughly how long this takes.

## Install
1. One action per step.
2. What you should see afterward.

## Use it
1. A first thing to try, with the result you should expect.

## If something goes wrong
The two or three problems people actually hit, and the fix for each.

## For Developers
(Existing technical material, kept in its technical voice.)
```

## Editing existing docs

- Keep the author's structure, headings, links, badges, and front matter, even when this skill's README shape or other docs in the repo use different ones. Restyle only the plain-language parts, and keep the diff small.
- Keep the author's facts. Reword for clarity; do not alter what is claimed.
- When you substantially rewrite a file, add `<!-- explain-like-i-am-5 -->` right after any front matter. It lets later sessions recognize the style with certainty. Mention it in your reply so the user can remove it, and skip it if the user or the repo's conventions say not to.
- When you kept a developer section in its technical voice, say so in your reply so the user knows it was deliberate.
- When a change affects what everyday users can do, such as a new option they might use, cover it in the plain-language part as well, and put the exact reference in the developer section.

## Explaining in conversation

For a spoken-style explanation rather than docs, answer in this order and keep it short:

1. The idea in one sentence.
2. How it works, in three to five plain sentences.
3. One concrete example.
4. Offer to go deeper on whichever part the reader wants.

Once the user has asked for plain explanations, keep using them for the rest of the conversation, including plans, summaries, and status updates, until they ask for more technical depth.

## Example

Developer-facing text in a plain-language section:

> Foo Helper: Northwind Journal plugin, auto-formats entries on save. Install from Settings > Plugins: search `foo-helper`, Install; enabled when its toggle turns blue. Loads at startup. Requires Northwind Journal 4.2+.

Rewritten:

> Foo Helper is a plugin (an add-on that gives the app a new ability) for Northwind Journal. It tidies the formatting of each entry when you save it.
>
> 1. In Northwind Journal, open **Settings**.
> 2. Select **Plugins**.
> 3. Search for `foo-helper`.
> 4. Select **Install**.
> 5. When the toggle next to Foo Helper turns blue, the plugin is on. It starts working each time Northwind Journal opens.
>
> You need Northwind Journal version 4.2 or newer.

Every fact in the original line is still there, in words a newcomer can follow, and nothing is added that it did not say.
